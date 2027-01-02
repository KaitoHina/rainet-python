"""Search decision policy used by the recursive AI player."""

import random
import threading
import timeit
from itertools import combinations
from math import copysign, isinf
from weakref import ref

from modules.core.const import EXITPOS, PIECEVALUE, WINNINGSCORE
from modules.core.move import Move
from modules.core.piece import Link, Virus
from modules.core.utils import distance_to_exit, score_board
from modules.tactics.server import (server_entry_pressure,
                                    server_gate_control)
from .belief import FormationBelief
from .outcome_calibration import OutcomeCalibration
from .selection import choose_piece
from .skill_belief import create_skill, skill_posterior
from .skill_tactics import SkillTactics


EXPECTED_TERMINAL_SCORE = 1_000_000


class SearchCancelled(Exception):
  """Raised inside a search when the UI cancels the in-flight decision."""


class CancelFlag:
  """Deepcopy-safe one-shot latch the UI sets to abort a running search.

  A plain attribute write is atomic under the GIL, and unlike a
  ``threading.Event`` this object survives the ``deepcopy`` the search
  performs on the game (``observe()`` copies players and their policies).
  """

  __slots__ = ('cancelled',)

  def __init__(self):
    self.cancelled = False


_search_cancel = threading.local()


def set_thread_cancel_flag(flag):
  """Attach a CancelFlag to the calling thread's in-flight search.

  The UI runs one search per worker thread; keeping the flag on the thread
  prevents a newer task (which may reuse the same policy object) from
  overwriting the flag the older search is checking.
  """
  _search_cancel.flag = flag


def clear_thread_cancel_flag():
  """Detach the calling thread's cancel flag after a search finishes."""
  _search_cancel.flag = None


def set_thread_report_sink(sink):
  """Buffer a search report until the UI knows the decision will be used."""
  _search_cancel.report_sink = sink


def clear_thread_report_sink():
  _search_cancel.report_sink = None


class SearchPolicy:
  """Negamax alpha-beta policy with the legacy search behaviour."""

  ACTION_LIMITS = {'move': 4, 'lb': 3, 'fw': 2, 'vc': 2,
                   '404': 2, 'sb': 2, 'za': 3, 'rv': 2}

  # 步数理论（docs/步数理论-枫毓霜.docx）：棋子「走出又回到原地」Slose = -2，
  # 即浪費兩步；同一文檔以 ΔS ≈ 24 作為勝勢判定，由 0 差距到必勝約等於由
  # 和局效用 0 到勝局效用 1，所以一步 ≈ 1/24 的效用，反走 = 2/24。
  REVERSAL_STEPS = 2
  DECISIVE_STEP_MARGIN = 24

  SKILL_SCOPES = ('all', 'reply')

  def __init__(self, depth=7, skill_scope='all'):
    self.depth = depth
    self.skill_scope = skill_scope
    self.best_move = None
    self.counter = 0
    self.belief = None
    self._belief_game_ref = None
    self.outcome_calibration = OutcomeCalibration.load()
    # Optional CancelFlag owned by the UI: when set, the running search
    # aborts at its next node instead of hogging the game loop until done.
    self.cancel_flag = None

  def _cancel_requested(self):
    flag = getattr(_search_cancel, 'flag', None)
    if flag is None:
      flag = self.cancel_flag
    return flag is not None and flag.cancelled

  @staticmethod
  def _emit_report(lines):
    sink = getattr(_search_cancel, 'report_sink', None)
    if sink is not None:
      sink.extend(lines)
      return
    for line in lines:
      print(line)

  @property
  def depth(self):
    return self._depth

  @depth.setter
  def depth(self, value):
    self._validate_depth(value, allow_zero=False)
    self._depth = value

  @property
  def skill_scope(self):
    return self._skill_scope

  @skill_scope.setter
  def skill_scope(self, value):
    if value not in self.SKILL_SCOPES:
      raise ValueError(f'Unknown skill search scope: {value}')
    self._skill_scope = value

  @staticmethod
  def _validate_depth(value, allow_zero=True):
    minimum = 0 if allow_zero else 1
    if type(value) is not int or value < minimum:
      qualifier = 'non-negative' if allow_zero else 'positive'
      raise ValueError(f'Search depth must be a {qualifier} integer')

  def random_piece(self, pieces, virus_prob):
    return choose_piece(pieces, virus_prob, 1 - virus_prob)

  @staticmethod
  def random_enemy_piece(enemy_pieces):
    return random.choice(enemy_pieces)

  @staticmethod
  def find_random_move(valid_moves):
    if not valid_moves:
      return None
    return random.choice(valid_moves)

  def decide(self, player, game):
    if self._cancel_requested():
      raise SearchCancelled()
    decisions = {'move': None, 'skill': None}
    if game.winner() is not None:
      return decisions
    observed = game.observe(player.color)
    observed._search_root_color = player.color
    self._update_belief(player, game, observed)
    actions = self._candidates(observed, self.depth)
    if not actions:
      return decisions

    # Take an immediate publicly certain win before anything else.
    winning = self._immediate_win(actions, observed)
    if winning is not None:
      if winning[0] == 'move':
        decisions['move'] = self._match_move(game, winning[1])
      else:
        decisions['skill'] = list(winning)
      self.best_move = decisions['move']
      return decisions

    # A revealed Link is a concrete objective, not a heuristic preference.
    # Resolve that capture before comparing routine progress actions such as
    # LB, unless leaving the server open lets the opponent win next turn.
    priority = self._certain_link_capture(actions, observed)
    if priority is not None:
      if priority[0] == 'move':
        decisions['move'] = self._match_move(game, priority[1])
      else:
        decisions['skill'] = list(priority)
      self.best_move = decisions['move']
      return decisions

    # If the opponent is one entry away from winning, a non-defensive action
    # loses on the spot no matter how good it looks statically. Pick the
    # action that actually removes that entry.
    defense = self._lethal_entry_defense(actions, observed)
    if defense is not None:
      if defense[0] == 'move':
        decisions['move'] = self._match_move(game, defense[1])
      else:
        decisions['skill'] = list(defense)
      self.best_move = decisions['move']
      return decisions

    # SkillTactics only admits VC/SB when they change a concrete continuation
    # such as avoiding a fourth-Virus capture or locking a checked Virus. Keep
    # those defensive resources ahead of routine movement evaluation.
    tactical_skill = next(
      (action for action in actions if action[0] == 'sb'),
      next((action for action in actions if action[0] == 'vc'), None),
    )
    if tactical_skill is not None:
      decisions['skill'] = list(tactical_skill)
      self.best_move = None
      return decisions

    self.counter = 0
    start = timeit.default_timer()
    last_own_move = self._last_own_move(game, player.color)
    best_action = None
    best_score = float('-inf')
    for action in self._root_screen(player, observed, actions, last_own_move):
      cost = self._skill_cost_utility(action, observed)
      raw_score = self._root_action_score(
        player, observed, action, self.depth)
      score = self._raw_score_to_utility(raw_score, observed) - cost
      risk_probability = self._fourth_virus_capture_probability(
        observed, action)
      if risk_probability is not None:
        # A fourth Virus capture is an immediate loss. Require a higher Link
        # probability before accepting that irreversible risk.
        loss_weight = (player.virus_eat + player.virus_enter)
        score = ((loss_weight + 1.0) * risk_probability -
                 loss_weight - cost)
      if (action[0] == 'move' and last_own_move is not None and
          action[1].start == last_own_move.end and
          action[1].end == last_own_move.start):
        score -= self._reversal_cost_utility()
      if best_action is None or score > best_score:
        best_action, best_score = action, score
    # A search cancelled after its last node must not print a report that a
    # restarted search would print again for the same turn.
    if self._cancel_requested():
      raise SearchCancelled()

    if best_action[0] == 'move':
      decisions['move'] = self._match_move(game, best_action[1])
    else:
      decisions['skill'] = list(best_action)
    self.best_move = decisions['move']
    self._emit_report([
      '-------------------------------------',
      f'Depth: {self.depth}',
      f'Skill search: {self.skill_scope}',
      f'Runtime: {timeit.default_timer() - start:.4f} s',
      f'Evaluated: {self.counter} positions',
      'bestAction: ' + str(decisions['move'].coordinate_label
                            if decisions['move'] else decisions['skill']),
      f"{player.name}'s score : {best_score}",
      '-------------------------------------',
    ])
    return decisions

  @staticmethod
  def _immediate_win(actions, game):
    """Return an action that wins immediately using only visible information."""
    actor = game.player
    for action in actions:
      if action[0] == 'move':
        game._apply_legal_move(action[1])
      elif not game.apply_skill(*action):
        continue
      try:
        if game.winner() is actor:
          return action
      finally:
        game.undo()
    return None

  def _certain_link_capture(self, actions, game):
    """Return a safe capture of a publicly revealed enemy Link."""
    for action in actions:
      target = None
      if action[0] == 'move':
        move = action[1]
        piece = game.board.squares[move.start_row][move.start_col].piece
        target = game.board._rabbit_redirect(move, piece).end
      elif action[0] == 'za':
        target = game.player.skills['za']._destination(game, action[1])
      if target is None:
        continue
      square = game.board.squares[target[0]][target[1]]
      if (square.has_enemy_piece(game.player.color) and
          square.piece.name == 'link' and square.piece.checked):
        if self._opponent_has_lethal_entry(game, action):
          continue
        return action
    return None

  def _lethal_entry_defense(self, actions, game):
    """Return an action that removes the opponent's 1-turn entry win.

    Without this the policy can spend a turn on LB or SB while the opponent
    enters a fourth Link on the very next move: the leaf score already sees
    the loss, but a large static mobility term can still make the losing
    action look better.
    """
    if not self._opponent_has_lethal_entry(game, ('noop',)):
      return None
    best_action = None
    best_remaining = None
    for action in actions:
      if action[0] == 'move':
        game._apply_legal_move(action[1])
      elif not game.apply_skill(*action):
        continue
      try:
        if self._has_lethal_entry(game, game.player):
          continue
        score = -self._position_score(game)
      finally:
        game.undo()
      if best_remaining is None or score > best_remaining:
        best_action, best_remaining = action, score
    return best_action

  def _opponent_has_lethal_entry(self, game, action):
    """Check whether taking ``action`` leaves the opponent a 1-turn entry win.

    ``action`` may be the sentinel ``('noop',)`` to ask about the position as
    it stands, i.e. whether the opponent can already win in one entry.
    """
    if action[0] == 'move':
      game._apply_legal_move(action[1])
    elif action[0] != 'noop' and not game.apply_skill(*action):
      return True
    try:
      enemy = game.enemy if action[0] == 'noop' else game.player
      return self._has_lethal_entry(game, enemy)
    finally:
      if action[0] != 'noop':
        game.undo()

  def _has_lethal_entry(self, game, attacker):
    return (self._potential_link_score(game, attacker) >= 3 and
            self._entry_pressure(game, attacker.color, horizon=1) > 0)

  @staticmethod
  def _potential_link_score(game, attacker):
    host = game.enemy if attacker is game.player else game.player
    possible_entries = sum(piece.name != 'virus' for piece in host.serverStack)
    return attacker.link_eat + max(attacker.link_enter, possible_entries)

  @staticmethod
  def _last_own_move(game, color):
    """Return this side's most recent Move, across any intervening skills.

    ``gamelog`` keys are turn numbers and ``turn % 2`` picks the actor, so a
    skill played between two moves does not hide the move we need to compare
    against. ``observe()`` clears ``gamelog``; this reads the live game.
    """
    for turn in sorted(game.gamelog, reverse=True):
      if turn >= game.turn:
        continue
      action = game.gamelog[turn]
      if (isinstance(action, Move) and
          ('yellow' if turn % 2 else 'blue') == color):
        return action
    return None

  @classmethod
  def _reversal_cost_utility(cls):
    """Utility cost of walking a piece straight back to its previous square.

    The guide puts a return trip at Slose = -2 (two wasted steps) and puts a
    winning advantage at about 24 steps. Mapping that spread onto the utility
    range [0, 1] makes one step 1/24, so the two-step return costs 2/24. This
    is derived from the same document as ``_skill_cost`` rather than tuned.
    """
    return cls.REVERSAL_STEPS / cls.DECISIVE_STEP_MARGIN

  def _update_belief(self, player, game, observed):
    """Track only public evidence from the current live match."""
    if (self.belief is None or self.belief.color != player.color or
        self._belief_game_ref is None or self._belief_game_ref() is not game):
      self.belief = FormationBelief(player.color)
      self._belief_game_ref = ref(game)
    self.belief.update(observed, game.gamelog)

  @staticmethod
  def _skill_cost(action, game=None):
    """Step cost of an action, from the guide's step-difference table.

    A move is the reference action.  Skills are priced by the step difference
    the guide gives them: installing LB is zero, removing it costs two steps,
    and the rest cost one.  One step equals three points of ``score_board``
    progress (a Link moving one square closer).

    ZA is priced by what it actually buys.  The guide says it usually gains
    a step, but that only holds when it reaches a square a normal move
    cannot: ZA stops at the first enemy piece and at three squares, so its
    destination is often just the square a normal advance would reach.  In
    that case the one-use card is spent for nothing and must cost a step.

    ``game`` is optional so callers that only need a rough ordering still
    work; without it LB is treated as an install and ZA as a gain.
    """
    kind = action[0]
    if kind == 'move':
      return 0.0
    if kind == 'lb':
      if game is not None:
        skill = game.player.skills.get('lb')
        if skill is not None and skill.used:
          return 2.0
      return 0.0
    if kind == 'za':
      if game is None:
        return -1.0
      skill = game.player.skills.get('za')
      if skill is None:
        return 1.0
      destination = skill._destination(game, action[1])
      reachable = {
        move.end for move in game.board.legal_moves_from(action[1])
      }
      return -1.0 if destination not in reachable else 1.0
    return 1.0

  def _skill_cost_utility(self, action, game):
    """Convert the guide's step cost into calibrated outcome utility."""
    cost = self._skill_cost(action, game)
    if not cost:
      return 0.0
    score = self._position_score(game, include_hidden_server=False)
    if isinf(score):
      return 0.0
    hidden_win_utility = (
      self._hidden_server_win_score(game) / EXPECTED_TERMINAL_SCORE)
    before = self.outcome_calibration.utility(
      score, hidden_win_utility=hidden_win_utility)
    after = self.outcome_calibration.utility(
      score - cost, hidden_win_utility=hidden_win_utility)
    return before - after

  def _ordered_actions(self, player, game, actions, depth):
    """Screen every legal action, then deepen the best from each action type."""
    if depth == 1:
      return actions
    ranked = []
    for index, action in enumerate(actions):
      score = self._action_score(player, game, action, 0)
      ranked.append((score - self._skill_cost(action, game),
                     -index, action))
    ranked.sort(reverse=True)
    kept = {}
    selected = []
    for _, _, action in ranked:
      kind = action[0]
      if kept.get(kind, 0) < self.ACTION_LIMITS[kind]:
        selected.append(action)
        kept[kind] = kept.get(kind, 0) + 1
    return selected

  def _root_screen(self, player, game, actions, last_own_move):
    """Order root candidates, demoting a straight return before the cut.

    The screen keeps only ``ACTION_LIMITS['move']`` moves for the deep pass.
    A straight return wastes two steps by the guide (Slose = -2); if its raw
    screening score edges a forward move it can push that move out of the
    deep pass. Demote it to the end of the ranking so the forward alternatives
    get evaluated first, while it still fills a slot if nothing else is left.
    """
    if self.depth == 1:
      return actions
    ranked = []
    for index, action in enumerate(actions):
      score = self._action_score(player, game, action, 0)
      score -= self._skill_cost(action, game)
      if (action[0] == 'move' and last_own_move is not None and
          action[1].start == last_own_move.end and
          action[1].end == last_own_move.start):
        score = float('-inf')
      ranked.append((score, -index, action))
    ranked.sort(reverse=True)
    kept = {}
    selected = []
    for _, _, action in ranked:
      kind = action[0]
      if kept.get(kind, 0) < self.ACTION_LIMITS[kind]:
        selected.append(action)
        kept[kind] = kept.get(kind, 0) + 1
    return selected

  def _root_action_score(self, player, game, action, depth=None):
    """Return the root action score at the configured search horizon."""
    depth = self.depth if depth is None else depth
    return self._action_score(player, game, action, depth - 1)

  def _raw_score_to_utility(self, score, game):
    """Map a legacy search score onto calibrated P(win)-P(loss) utility."""
    if isinf(score):
      return copysign(1.0, score)
    if abs(score) >= EXPECTED_TERMINAL_SCORE * 0.01:
      return max(-1.0, min(1.0, score / EXPECTED_TERMINAL_SCORE))
    return self.outcome_calibration.utility(score)

  def _fourth_virus_capture_probability(self, game, action):
    """Return Link probability for an uncertain capture after three Viruses."""
    if action[0] not in ('move', 'za'):
      return None
    if game.player.virus_eat + game.player.virus_enter < 3:
      return None
    if action[0] == 'move':
      move = action[1]
      piece = game.board.squares[move.start_row][move.start_col].piece
      target = game.board._rabbit_redirect(move, piece).end
    else:
      target = game.player.skills['za']._destination(game, action[1])
    square = game.board.squares[target[0]][target[1]]
    if (square.piece is None or square.piece.color == game.player.color or
        square.piece.name != 'unknown' or square.piece.checked):
      return None
    if self.belief is not None and square.piece.color == self.belief.enemy_color:
      return self.belief.link_probability(target)
    return self._enemy_link_probability(game, target)

  def _search_actions(self, player, game, depth, alpha, beta,
                      skill_plies=None):
    """Search legal actions; optionally limit skills to the next reply."""
    self.counter += 1
    if self._cancel_requested():
      raise SearchCancelled()
    if depth == 0 or game.winner() is not None:
      return self._position_score(game)
    actions = (self._candidates(game, depth) if skill_plies != 0 else
               [('move', move) for move in game.legal_moves()])
    if not actions:
      return self._position_score(game)
    best = self._search_action_list(
      game, actions, depth, alpha, beta, skill_plies)
    if skill_plies == 0 or best >= beta:
      return best
    # The opponent may hold skills that have not been revealed yet.  Their
    # action list only contains revealed skills, so evaluate each unknown
    # skill as a hypothesis and weight the opponent's best reply by the
    # public posterior over skill sets (ai/skill_belief.py).  Our own side
    # has every selected skill present, so its posterior has no unknowns.
    posterior = self._skill_posterior(game, game.player)
    unknown = [skill for skill in posterior.unknown()
               if skill not in game.player.skills]
    if not unknown:
      return best
    per_skill = self._search_hypothetical_skills(
      game, unknown, depth, best, float('inf'), skill_plies)
    return posterior.expected_max(best, per_skill)

  def _search_hypothetical_skills(self, game, skills, depth, alpha, beta,
                                  skill_plies):
    """Search each unknown skill as a public hypothesis for ``game.player``.

    Each skill is installed with a fresh unused object only while its own
    candidates and reply are evaluated, then removed.  The live opponent's
    hidden selection is never read.
    """
    actor = game.player
    per_skill = {}
    for skill in skills:
      if skill in actor.skills:
        continue
      skill_obj = create_skill(skill)
      if skill_obj is None:
        continue
      actor.skills[skill] = skill_obj
      actor.selected_skills = tuple(sorted(actor.skills))
      try:
        actions = [action for action in self._candidates(game, depth)
                   if action[0] == skill]
        if not actions:
          continue
        value = self._search_action_list(
          game, actions, depth, alpha, beta, skill_plies)
      finally:
        actor.skills.pop(skill, None)
        actor.selected_skills = tuple(sorted(actor.skills))
      if value != float('-inf'):
        per_skill[skill] = value
    return per_skill

  def _search_action_list(self, game, actions, depth, alpha, beta,
                          skill_plies):
    """Return the best value over ``actions`` for the side to move."""
    best = float('-inf')
    for action in self._ordered_actions(game.player, game, actions, depth):
      cost = self._skill_cost(action, game)
      score = self._action_score(
        game.player, game, action, depth - 1,
        alpha + cost, beta + cost,
        None if skill_plies is None else max(0, skill_plies - 1)) - cost
      best = max(best, score)
      alpha = max(alpha, score)
      if alpha >= beta:
        break
    return best

  def _skill_posterior(self, game, owner):
    """Public posterior over ``owner``'s selected skill set.

    ``owner.skills`` holds exactly the public evidence: every own skill for
    our side, and only revealed or already-used skills for the opponent.
    """
    return skill_posterior(game.ruleset.name, tuple(sorted(owner.skills)))

  def _skill_available_probability(self, game, owner, skill):
    """Probability that ``owner`` can still use ``skill`` this game."""
    skill_obj = owner.skills.get(skill)
    if skill_obj is not None:
      return 0.0 if skill_obj.used else 1.0
    return self._skill_posterior(game, owner).probability(skill)

  @staticmethod
  def _field_wind_weight(game, color):
    """The guide's capture-versus-entry weight, from public counts only.

    The step theory gives w:(1-w) = a(a+b) : x(8-a-b), where a is the enemy's
    remaining Links, x is ours, and a+b is the enemy's on-board piece count.
    Scores and piece counts reveal all three, so no hidden identity is read.
    w is the weight on capturing an enemy Link, (1-w) on entering the server.
    """
    opponent = 'blue' if color == 'yellow' else 'yellow'
    def remaining_links(owner, other):
      player = next(p for p in game.players if p.color == owner)
      enemy = next(p for p in game.players if p.color == other)
      return max(0, 4 - enemy.link_eat - player.link_enter)
    enemy_links = remaining_links(opponent, color)
    own_links = remaining_links(color, opponent)
    enemy_pieces = game.board.piece_mask(opponent).bit_count()
    capture = enemy_links * enemy_pieces
    entry = own_links * (8 - enemy_pieces)
    return capture / (capture + entry) if capture + entry else 0.5

  def _position_score(self, game, *, include_hidden_server=True):
    """Evaluate a leaf with progress, mobility and defensive pressure.

    ``score_board`` is deliberately kept as the base score.  The additional
    terms belong to the recursive player's policy rather than the game core:
    LB is a shared movement resource, Links need protection before they are
    pushed, and an open server lane can be worth more than one ordinary move.
    """
    score = score_board(game)
    if isinf(score):
      return score
    if include_hidden_server:
      score += self._hidden_server_win_score(game)
    attacker = game.player.color
    defender = game.enemy.color
    # score_board counts only Link/Virus for the side to move. On a masked
    # reply a VC would otherwise create an extra piece's worth of material.
    score += sum(PIECEVALUE['unknown']
                 for piece in game.board.pieces_for(attacker)
                 if piece.name == 'unknown')

    attacker_pressure = self._entry_pressure(game, attacker, horizon=2)
    defender_pressure = self._entry_pressure(game, defender, horizon=2)
    potential_enter = max(
      game.player.link_enter,
      sum(piece.name != 'virus' for piece in game.enemy.serverStack),
    )
    pressure_weight = (300 if (potential_enter + game.player.link_eat >= 3)
                       else 45)
    # The guide's wind: entering the server is worth (1-w), capturing an
    # enemy Link is worth w.  Early in the game the enemy has all its Links
    # and pieces, so w is near 1 and entry pressure is discounted; once the
    # enemy has lost Links and pieces, w falls and entry pressure counts.
    wind = self._field_wind_weight(game, attacker)
    score += (attacker_pressure - defender_pressure) * pressure_weight * (
      1.0 - wind)

    # A piece on the approach to the opponent's Exit can deny a route, while
    # the opponent's gate control denies ours.  This term makes the policy
    # keep a defender near the server instead of forwarding every piece.
    score += 18 * (
      server_gate_control(game, attacker)
      - server_gate_control(game, defender)
    )

    # Installing LB should have a visible long-term value even though it does
    # not change the square immediately.  The opponent's mobility is
    # subtracted because this is a negamax score from the side-to-move view.
    destinations = self._legal_destinations(game)
    score += 3.5 * (
      self._mobility_value(game, attacker, destinations)
      - self._mobility_value(game, defender, destinations)
    )

    # Penalise a Link that can be taken on the next turn.  Unknown enemy
    # identities remain probabilities from FormationBelief; no hidden piece
    # information is read here.
    score -= 24 * self._link_attack_risk(game, attacker, destinations)
    score += 24 * self._link_attack_risk(game, defender, destinations)
    score += self._virus_capture_pressure(game, destinations)
    score += (
      self._skill_option_value(game, attacker)
      - self._skill_option_value(game, defender)
    )
    return score

  def _hidden_server_win_score(self, game):
    """Estimate a hidden Link-entry win from the public formation belief."""
    if self.belief is None:
      return 0.0
    color = self.belief.enemy_color
    player = next(player for player in game.players if player.color == color)
    needed_links = 4 - player.link_eat - player.link_enter
    if needed_links <= 0:
      return 0.0
    probability = sum(
      probability for server_links, probability in
      self.belief.server_link_count_probabilities().items()
      if server_links >= needed_links
    )
    if not probability:
      return 0.0
    sign = 1 if color == game.player.color else -1
    return sign * EXPECTED_TERMINAL_SCORE * probability

  def _skill_option_value(self, game, color, skill='za'):
    """What an unused one-use skill could still earn, in score_board units.

    Using a skill early spends the option.  That cost is invisible to the
    leaf score unless it is priced, so a skill would be spent on any small
    gain.  For ZA the value is what it reaches that a normal move cannot:
    eating a piece no move reaches, or getting closer to the exit than the
    best normal move.  One step is three score_board points, as a Link
    moving one square closer.

    An opponent skill that has not been revealed yet is weighted by its
    public posterior probability, so a hidden ZA is an expected option worth
    ``P(za has it)`` times the visible value.  Our own skills are always
    known, so the weight is 1 there.
    """
    owner = next(player for player in game.players if player.color == color)
    skill_obj = owner.skills.get(skill)
    if skill_obj is not None:
      if skill_obj.used:
        return 0.0
      weight = 1.0
    else:
      weight = self._skill_available_probability(game, owner, skill)
      if not weight:
        return 0.0
      skill_obj = create_skill(skill)
      if skill_obj is None:
        return 0.0
    # ZA resolves its direction from game.player, including at opponent leaves.
    actor, opponent = game.player, game.enemy
    try:
      if owner is not actor:
        game.player, game.enemy = opponent, actor
      return weight * self._za_option(game, skill_obj)
    finally:
      game.player, game.enemy = actor, opponent

  @staticmethod
  def _za_option(game, skill_obj):
    color = game.player.color
    best = 0.0
    for row in game.board.squares:
      for square in row:
        if not square.has_ally_piece(color):
          continue
        position = (square.row, square.col)
        if not skill_obj.is_legal(game, position):
          continue
        destination = skill_obj._destination(game, position)
        if destination is None:
          continue
        normal = {game.board._rabbit_redirect(move, square.piece).end
                  for move in game.board.legal_moves_from(position)}
        if destination in normal:
          continue
        target = game.board.squares[destination[0]][destination[1]].piece
        if target is not None and target.color != color:
          if target.checked and target.name == 'link':
            best = max(best, 3.0)
          continue
        d_za = distance_to_exit(color, destination)
        d_best = min(
          (distance_to_exit(color, end) for end in normal), default=d_za)
        best = max(best, (d_best - d_za) * 3.0)
    return best

  @staticmethod
  def _legal_destinations(game):
    """Map every occupied square to the destinations its piece can reach.

    The leaf evaluation asks the same question for every target square and
    every attacker. Generating the move list once keeps that search linear in
    the number of occupied squares instead of quadratic.
    """
    return {
      (square.row, square.col): {
        game.board._rabbit_redirect(move, square.piece).end
        for move in game.board.legal_moves_from((square.row, square.col))
      }
      for row in game.board.squares for square in row
      if square.piece is not None
    }

  def _link_probability(self, game, color, position):
    """Return the public Link probability for one occupied square."""
    piece = game.board.squares[position[0]][position[1]].piece
    if piece is None:
      return 0.0
    if piece.name == 'link':
      return 1.0
    if piece.name == 'virus':
      return 0.0
    if (self.belief is not None and
        color == self.belief.enemy_color):
      return self.belief.link_probability(position)
    return 0.5

  def _entry_pressure(self, game, color, *, horizon):
    """Estimate a side's safe Link entry within ``horizon`` moves."""
    probability = lambda position: self._link_probability(game, color, position)
    return server_entry_pressure(game, color, probability, horizon=horizon)

  @staticmethod
  def _mobility_value(game, color, destinations=None):
    """Value active LB/SB movement choices for ``color``.

    A normal one-square move is not counted as boosted mobility.  Long and
    diagonal moves are, so a freshly installed LB gets credit for the options
    it creates without changing the board's legal-move rules.

    A boost is only worth what survives a capture.  Line Boost survives any
    capture, so it is credited in full.  Sand Box is consumed by the piece's
    next capture (``sb_captured``), and how much movement that leaves is a
    rule question, not a constant: a locked Virus has no ordinary move at
    all, a locked Link still walks one square.  Ask the board for that number
    instead of hardcoding a discount, so a rule change stays in step.
    """
    if destinations is None:
      destinations = SearchPolicy._legal_destinations(game)
    value = 0.0
    for row in game.board.squares:
      for square in row:
        piece = square.piece
        if piece is None or piece.color != color:
          continue
        position = (square.row, square.col)
        boosted = sum(
          abs(end[0] - position[0]) + abs(end[1] - position[1]) > 1
          for end in destinations[position]
        )
        if piece.lb:
          value += 8.0 + 2.0 * boosted
        elif piece.sb and not piece.sb_captured:
          value += SearchPolicy._sandbox_credit(
            game.board, piece, position, boosted)
        value += 0.25 * boosted
    return value

  @staticmethod
  def _sandbox_credit(board, piece, position, boosted):
    """Credit an unspent Sand Box by the moves it still leaves after use.

    The boost is spent on the piece's next capture, which sets
    ``sb_captured``.  Ask the board how many moves remain in that locked
    state and keep that fraction of the Line Boost credit.  A locked Virus
    has none, a locked Link keeps its one-square moves.
    """
    current = len(list(board.legal_moves_from(position)))
    if not current:
      return 0.0
    saved = piece.sb_captured
    piece.sb_captured = True
    try:
      locked = len(list(board.legal_moves_from(position)))
    finally:
      piece.sb_captured = saved
    return (8.0 + 2.0 * boosted) * (locked / current)

  def _link_attack_risk(self, game, color, destinations=None):
    """Estimate immediate attacks against a side's Link mass."""
    if destinations is None:
      destinations = self._legal_destinations(game)
    enemy = 'blue' if color == 'yellow' else 'yellow'
    risk = 0.0
    for row in game.board.squares:
      for target_square in row:
        target = target_square.piece
        if target is None or target.color != color:
          continue
        target_position = (target_square.row, target_square.col)
        link_probability = self._link_probability(game, color, target_position)
        if not link_probability:
          continue
        attackers = 0
        for source_row in game.board.squares:
          for source_square in source_row:
            piece = source_square.piece
            if piece is None:
              continue
            if piece.color == enemy:
              attackers += target_position in destinations[
                (source_square.row, source_square.col)]
        if attackers and not self._has_recapture_move(
            game, color, target_position):
          risk += link_probability * attackers
    return risk

  @staticmethod
  def _piece_attack_count(game, color, target_position, destinations):
    enemy = 'blue' if color == 'yellow' else 'yellow'
    attackers = sum(
      target_position in destinations[(square.row, square.col)]
      for row in game.board.squares for square in row
      if square.piece is not None and square.piece.color == enemy)
    if attackers and SearchPolicy._has_recapture_move(
        game, color, target_position):
      return 0
    return attackers

  @staticmethod
  def _has_recapture_move(game, color, target_position):
    """Whether an ally can take the target square after an enemy captures it."""
    board = game.board
    target_square = board.squares[target_position[0]][target_position[1]]
    target_piece = target_square.piece
    target_square.piece = None
    try:
      for row in board.squares:
        for square in row:
          piece = square.piece
          if piece is None or piece.color != color:
            continue
          start = (square.row, square.col)
          for move in board.legal_moves_from(start):
            if board._rabbit_redirect(move, piece).end == target_position:
              return True
      return False
    finally:
      target_square.piece = target_piece

  def _virus_capture_pressure(self, game, destinations=None):
    """Value Virus captures and their fourth-capture loss condition."""
    if destinations is None:
      destinations = self._legal_destinations(game)
    return (self._virus_side_pressure(game, game.player, destinations) -
            self._virus_side_pressure(game, game.enemy, destinations))

  def _virus_side_pressure(self, game, owner, destinations):
    """Score attacks on ``owner``'s Viruses from that owner's perspective."""
    captor = game.enemy if owner is game.player else game.player
    captor_has_three_virus_losses = (
      captor.virus_eat + captor.virus_enter >= 3)
    counter = owner.skills.get('404')
    if game.ruleset.name != 'modern':
      can_clear_probability = 1.0
    elif counter is None:
      # A hidden 404 is an expected defence, not a certainty.
      can_clear_probability = self._skill_available_probability(
        game, owner, '404')
    else:
      can_clear_probability = 0.0 if counter.used else 1.0
    value = 0
    for row in game.board.squares:
      for square in row:
        piece = square.piece
        if piece is None or piece.color != owner.color or piece.name != 'virus':
          continue
        position = (square.row, square.col)
        attackers = self._piece_attack_count(
          game, owner.color, position, destinations)
        if not attackers:
          continue
        if captor_has_three_virus_losses:
          # A boosted Virus needs a 404 to clear its reveal; an unboosted
          # one is safe from the fourth-capture loss regardless.
          protected = 1.0 if not piece.lb else can_clear_probability
          value += (300 * protected - 24 * (1 - protected)) * attackers
        else:
          value -= 24 * attackers
    return value

  def _candidates(self, game, depth):
    """Apply the same tactical tests before shortcuts and at every skill ply."""
    actions = self._legal_actions(game, depth)
    if not any(action[0] == 'move' for action in actions):
      return [action for action in actions if action[0] == 'za']
    tactics = SkillTactics(self, game, depth)
    return [action for action in actions if tactics.useful(action)]

  @staticmethod
  def _legal_actions(game, depth=0):
    """Enumerate legal moves and every selected skill, including removals.

    ZA is a one-use card.  Its rush is worth spending only when it changes
    what the piece can do: enter the server within the search horizon, leave
    a threat while preserving a safe entry route, or eat a Link no normal
    move reaches. A plain three row advance or non-scoring escape is not
    worth the card, so those actions are left out of the candidate list.
    """
    actions = [('move', move) for move in game.legal_moves()]
    positions = [(square.row, square.col)
                 for row in game.board.squares for square in row]
    for skill in game.player.skills:
      if skill == '404':
        allies = [position for position in positions
                  if game.board.squares[position[0]][position[1]].has_ally_piece(
                    game.player.color)]
        for first, second in combinations(allies, 2):
          for swap in (False, True):
            if game.is_skill_legal(skill, first, second, swap):
              actions.append((skill, first, second, swap))
      elif skill == 'za':
        actions.extend(
          (skill, position) for position in positions
          if game.is_skill_legal(skill, position)
          and SearchPolicy._za_is_tactical(game, position, depth))
      else:
        actions.extend((skill, position) for position in positions
                       if game.is_skill_legal(skill, position))
    return actions

  @staticmethod
  def _za_is_tactical(game, position, depth=0):
    """Whether a ZA from ``position`` has a purpose worth the one-use card.

    See ``_legal_actions`` for the criteria.  All four read only the
    observed board, never a hidden piece kind.
    """
    skill = game.player.skills.get('za')
    if skill is None:
      return False
    destination = skill._destination(game, position)
    if destination is None:
      return False
    color = game.player.color
    enemy = game.enemy.color
    moves = game.legal_moves()
    if not moves:
      # A blocked side (Sand Box locked) has nothing else to do: any ZA
      # that keeps the piece acting is a candidate.
      return True
    def reaches(move):
      mover = game.board.squares[move.start_row][move.start_col].piece
      return game.board._rabbit_redirect(move, mover).end == destination

    if any(reaches(move) for move in moves if move.start == position):
      return False
    target = game.board.squares[destination[0]][destination[1]].piece
    if target is not None and target.color != color:
      # ZA's payoff is eating a Link, and only a Link no normal move can
      # reach (behind a firewall or three squares away).  An unrevealed
      # target may be a Virus, so it does not qualify: the card is worth
      # more than a guess.
      if not (target.checked and target.name == 'link'):
        return False
      return not any(reaches(move) for move in moves)
    piece = game.board.squares[position[0]][position[1]].piece
    if not game.apply_skill('za', position):
      return False
    try:
      landed = game.board.squares[destination[0]][destination[1]].piece
      if landed is not piece:
        # ZA can enter the server immediately; only a Link gains a point.
        return piece.name == 'link' and destination in EXITPOS[color]
      safe = not SearchPolicy._threatened(game, enemy, destination)
      # An escape alone does not justify ZA. The rushed Link must remain safe
      # and have an entry route within the continuation horizon. This keeps
      # defensive-looking but non-scoring rushes out of the candidate set.
      # The first ply spends ZA; two more plies allow one further own move.
      return (piece.name == 'link' and safe and
              SearchPolicy._can_enter_within(
                game, color, destination, max(0, (depth - 1) // 2)))
    finally:
      game.undo()

  @staticmethod
  def _can_enter_within(game, color, start, turns):
    """Find an entry route that survives every ordinary chasing reply.

    Only this Link advances on our turns; the enemy may move any piece.
    The board supplies walls, LB/SB, RV and entry transitions. Known ZA
    captures are threats too. Other skill replies remain in the main search.
    """
    if turns <= 0:
      return False
    board = game.board
    piece = board.squares[start[0]][start[1]].piece
    if piece is None or piece.color != color or piece.name != 'link':
      return False
    if not SkillTactics.in_range(start, piece, turns):
      return False
    enemy = 'blue' if color == 'yellow' else 'yellow'
    actor, opponent = game.player, game.enemy
    owner = next(player for player in game.players if player.color == color)
    other = next(player for player in game.players if player.color == enemy)
    cache = {}

    def state_key(position, remaining, defending):
      pieces = tuple(
        (square.row, square.col, id(square.piece), square.piece.lb,
         square.piece.sb, square.piece.sb_captured, square.piece.checked,
         square.piece.rv_unlocked)
        for row in board.squares for square in row if square.piece is not None)
      traps = tuple((square.row, square.col, square.rv.color)
                    for row in board.squares for square in row
                    if square.rv is not None)
      scores = tuple((p.link_eat, p.virus_eat, p.link_enter, p.virus_enter,
                      tuple((name, s.used) for name, s in p.skills.items()))
                     for p in game.players)
      return position, remaining, defending, pieces, traps, scores

    def visit(position, remaining, defending):
      flag = getattr(_search_cancel, 'flag', None)
      if flag is not None and flag.cancelled:
        raise SearchCancelled()
      key = state_key(position, remaining, defending)
      if key in cache:
        return cache[key]
      result = resolve(position, remaining, defending)
      cache[key] = result
      return result

    def resolve(position, remaining, defending):
      winner = game.winner()
      if winner is not None:
        return winner is owner
      if defending:
        if SearchPolicy._threatened(game, enemy, position):
          return False
        # A route is safe only if an entry continuation exists after each
        # ordinary enemy reply, not just with the defenders left stationary.
        for reply in game.legal_moves():
          record = board._apply_move(game, reply)
          game.player, game.enemy = owner, other
          try:
            if not visit(position, remaining, False):
              return False
          finally:
            game.player, game.enemy = other, owner
            board._undo_move(game, record)
        return True

      for move in board.legal_moves_from(position):
        actual = board._rabbit_redirect(move, piece)
        if not SkillTactics.in_range(actual.end, piece, remaining - 1):
          continue
        target = board.squares[actual.end_row][actual.end_col].piece
        # An entry route must not depend on guessing an unknown capture.
        if target is not None and (not target.checked or
                                   target.name != 'link'):
          continue
        record = board._apply_move(game, move)
        try:
          if record.entered_server:
            return True
          if remaining > 1:
            game.player, game.enemy = other, owner
            if visit(record.move.end, remaining - 1, True):
              return True
        finally:
          game.player, game.enemy = owner, other
          board._undo_move(game, record)
      return False

    try:
      game.player, game.enemy = other, owner
      return visit(start, turns, True)
    finally:
      game.player, game.enemy = actor, opponent

  @staticmethod
  def _threatened(game, enemy_color, position):
    """Whether a visible move or a possible ZA can capture here.

    A ZA that has been revealed and used is gone.  A ZA that is still hidden
    is only possible when the public skill posterior allows it
    (ai/skill_belief.py); classic has no ZA, and modern may or may not have
    chosen it.
    """
    starts = [
      (square.row, square.col)
      for row in game.board.squares for square in row
      if square.piece is not None and square.piece.color == enemy_color
    ]
    if any(game.board._rabbit_redirect(move,
               game.board.squares[start[0]][start[1]].piece).end == position
           for start in starts for move in game.board.legal_moves_from(start)):
      return True
    owner = next(player for player in game.players
                 if player.color == enemy_color)
    za = owner.skills.get('za')
    if za is not None:
      if za.used:
        return False
    else:
      posterior = skill_posterior(
        game.ruleset.name, tuple(sorted(owner.skills)))
      if not posterior.probability('za'):
        return False
      za = create_skill('za')
    actor, opponent = game.player, game.enemy
    try:
      game.player = owner
      game.enemy = next(player for player in game.players
                        if player.color != enemy_color)
      return any(za.is_legal(game, start) and
                 za._destination(game, start) == position for start in starts)
    finally:
      game.player, game.enemy = actor, opponent

  def _enemy_link_probability(self, game, position=None):
    """Estimate an unseen enemy identity from public captures and checks."""
    if (position is not None and self.belief is not None and
        game.player.color == self.belief.color):
      return self.belief.link_probability(position)
    enemy = game.enemy
    known = [piece for piece in game.board.pieces_for(enemy.color)
             if piece.checked and piece.name != 'unknown']
    remaining_links = 4 - game.player.link_eat - enemy.link_enter - sum(
      piece.name == 'link' for piece in known)
    remaining_viruses = 4 - game.player.virus_eat - enemy.virus_enter - sum(
      piece.name == 'virus' for piece in known)
    remaining_links = max(0, remaining_links)
    remaining_viruses = max(0, remaining_viruses)
    total = remaining_links + remaining_viruses
    return remaining_links / total if total else 0.5

  def _action_score(self, player, game, action, depth=None,
                    alpha=float('-inf'), beta=float('inf'),
                    skill_plies='root'):
    """Search the same move horizon after a move or a skill."""
    if depth is None:
      depth = self.depth - 1
    if skill_plies == 'root':
      skill_plies = None if self.skill_scope == 'all' else 1
    name = action[0]
    target = None
    entry_source = None
    entry_start = None
    if name == 'vc':
      target = action[1]
    elif name == 'move':
      move = action[1]
      mover = game.board.squares[move.start_row][move.start_col].piece
      target = game.board._rabbit_redirect(move, mover).end
      if mover.name == 'unknown' and target in EXITPOS[mover.color]:
        entry_source = game.board.squares[move.start_row][move.start_col]
        entry_start = move.start
    elif name == 'za':
      entry_start = action[1]
      entry_source = game.board.squares[entry_start[0]][entry_start[1]]
      target = game.player.skills['za']._destination(game, entry_start)
      if (entry_source.piece.name != 'unknown' or
          target not in EXITPOS[entry_source.piece.color]):
        entry_source = None
        entry_start = None
    if entry_source is not None:
      return self._expected_action_score(
        player, game, action, entry_source, entry_start, depth, skill_plies)
    if target is not None:
      square = game.board.squares[target[0]][target[1]]
      hidden = square.piece
      # SB and RV reveal the attacker on contact. Sample its public
      # distribution only when the rules actually expose its identity.
      if name in ('move', 'za'):
        start = action[1].start if name == 'move' else action[1]
        source = game.board.squares[start[0]][start[1]]
        if source.piece.name == 'unknown' and (
            square.rv or (source.piece.sb and hidden is not None)):
          return self._expected_action_score(
            player, game, action, source, start, depth, skill_plies)
      unseen = (hidden is not None and hidden.color != game.player.color
                and not hidden.checked)
      root_color = getattr(game, '_search_root_color', None)
      opponent_targets_root_piece = (
        root_color is not None and game.player.color != root_color and
        hidden is not None and hidden.color == root_color)
      if unseen and not opponent_targets_root_piece:
        return self._expected_action_score(
          player, game, action, square, target, depth, skill_plies)
    return self._apply_and_score(player, game, action, depth, alpha, beta,
                                 skill_plies)

  def _expected_action_score(self, player, game, action, square, position,
                             depth, skill_plies):
    hidden = square.piece
    if (self.belief is not None and
        hidden.color == self.belief.enemy_color):
      link_probability = self.belief.link_probability(position)
    else:
      link_probability = self._enemy_link_probability(game, position)
    expected = 0.0
    try:
      for probability, kind in ((link_probability, Link),
                                (1 - link_probability, Virus)):
        if probability == 0:
          continue
        square.piece = kind(hidden.color, lb=hidden.lb,
                            checked=hidden.checked, sb=hidden.sb,
                            sb_captured=hidden.sb_captured,
                            rv_unlocked=hidden.rv_unlocked)
        score = self._apply_and_score(
          player, game, action, depth, float('-inf'), float('inf'),
          skill_plies)
        if isinf(score):
          score = copysign(EXPECTED_TERMINAL_SCORE, score)
        expected += probability * score
    finally:
      square.piece = hidden
    return expected

  def _apply_and_score(self, player, game, action, depth, alpha, beta,
                       skill_plies):
    if action[0] == 'move':
      game._apply_legal_move(action[1])
    elif not game.apply_skill(*action):
      return float('-inf')
    original = self.belief
    concealed = []
    try:
      if original is not None:
        if action[0] == '404' and game.enemy.color == original.enemy_color:
          for row, col in action[1:3]:
            square = game.board.squares[row][col]
            concealed.append((square, square.piece))
            square.piece = game._hidden_piece(square.piece)
        self.belief = original.after_action(game, action)
      return -self._search_actions(player, game, depth, -beta, -alpha,
                                   skill_plies)
    finally:
      self.belief = original
      for square, piece in concealed:
        square.piece = piece
      game.undo()

  def find_best_move(self, player, game):
    self.counter = 0
    observed_game = game.observe(player.color)
    self._update_belief(player, game, observed_game)
    self.best_move = next(iter(observed_game.legal_moves()), None)
    if self.best_move is None:
      return -WINNINGSCORE

    start = timeit.default_timer()
    score = self.search_alpha_beta(
      player, observed_game, self.depth,
      alpha=float('-inf'), beta=float('inf'))
    stop = timeit.default_timer()
    searched_move = self.best_move
    self.best_move = self._match_move(game, searched_move)
    self._emit_report([
      '-------------------------------------',
      f'Depth: {self.depth}',
      f'Runtime: {round(stop - start, 4)} s',
      f'Evaluated: {self.counter} moves',
      'bestMove: ' + str(self.best_move.coordinate_label if self.best_move else None),
      f"{player.name}'s score : {score}",
      '-------------------------------------',
    ])
    return score

  @staticmethod
  def _match_move(game, move):
    """Map a move from an observed copy back to the live game."""
    if move is None:
      return None
    return next((candidate for candidate in game.legal_moves()
                 if candidate == move), None)

  def self_to_move(self, player, game):
    return player.color == game.player.color

  def search(self, player, game, depth):
    self._validate_depth(depth)
    self.counter += 1
    valid_moves = game.legal_moves()
    winner = game.winner(valid_moves)
    if winner is not None:
      return WINNINGSCORE if winner is game.player else -WINNINGSCORE
    if depth == 0:
      return score_board(game, valid_moves)
    max_score = float('-inf')

    random.shuffle(valid_moves)
    for move in valid_moves:
      game._apply_legal_move(move)
      score = -self.search(player, game, depth - 1)
      game.undo()

      if score > max_score:
        max_score = score
        if depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
    return max_score

  def search_alpha_beta(self, player, game, depth, alpha, beta,
                        *, record_root=True):
    self._validate_depth(depth)
    self.counter += 1
    valid_moves = game.legal_moves()
    winner = game.winner(valid_moves)
    if winner is not None:
      return WINNINGSCORE if winner is game.player else -WINNINGSCORE
    if depth == 0:
      return score_board(game, valid_moves)

    random.shuffle(valid_moves)
    for move in valid_moves:
      game._apply_legal_move(move)
      score = -self.search_alpha_beta(
        player, game, depth - 1, -beta, -alpha,
        record_root=record_root)
      game.undo()

      if score >= beta:
        if record_root and depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
        return score
      if score > alpha:
        alpha = score
        if record_root and depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
    return alpha

"""Search decision policy used by the recursive AI player."""

import random
import threading
import timeit
from itertools import combinations
from math import copysign, isinf

from modules.core.const import WINNINGSCORE
from modules.core.piece import Link, Virus
from modules.core.utils import score_board
from .selection import choose_piece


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

  SKILL_SCOPES = ('all', 'reply')

  def __init__(self, depth=7, skill_scope='all'):
    self.depth = depth
    self.skill_scope = skill_scope
    self.best_move = None
    self.counter = 0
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
    actions = self._legal_actions(observed)
    if not actions:
      return decisions

    self.counter = 0
    start = timeit.default_timer()
    best_action = None
    best_score = float('-inf')
    for action in self._ordered_actions(player, observed, actions, self.depth):
      cost = self._skill_cost(action)
      score = self._action_score(
        player, observed, action, self.depth - 1,
        best_score + cost) - cost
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
  def _skill_cost(action):
    # On an equal evaluation, keep the reusable skill available.
    return 0.0 if action[0] == 'move' else 0.5

  def _ordered_actions(self, player, game, actions, depth):
    """Screen every legal action, then deepen the best from each action type."""
    if depth == 1:
      return actions
    ranked = []
    for index, action in enumerate(actions):
      score = self._action_score(player, game, action, 0)
      ranked.append((score - self._skill_cost(action), -index, action))
    ranked.sort(reverse=True)
    kept = {}
    selected = []
    for _, _, action in ranked:
      kind = action[0]
      if kept.get(kind, 0) < self.ACTION_LIMITS[kind]:
        selected.append(action)
        kept[kind] = kept.get(kind, 0) + 1
    return selected

  def _search_actions(self, player, game, depth, alpha, beta,
                      skill_plies=None):
    """Search legal actions; optionally limit skills to the next reply."""
    self.counter += 1
    if self._cancel_requested():
      raise SearchCancelled()
    if depth == 0 or game.winner() is not None:
      return score_board(game)
    actions = (self._legal_actions(game) if skill_plies != 0 else
               [('move', move) for move in game.legal_moves()])
    if not actions:
      return score_board(game)
    best = float('-inf')
    for action in self._ordered_actions(game.player, game, actions, depth):
      cost = self._skill_cost(action)
      score = self._action_score(
        game.player, game, action, depth - 1,
        alpha + cost, beta + cost,
        None if skill_plies is None else max(0, skill_plies - 1)) - cost
      best = max(best, score)
      alpha = max(alpha, score)
      if alpha >= beta:
        break
    return best

  @staticmethod
  def _legal_actions(game):
    """Enumerate legal moves and every selected skill, including removals."""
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
      else:
        actions.extend((skill, position) for position in positions
                       if game.is_skill_legal(skill, position))
    return actions

  @staticmethod
  def _enemy_link_probability(game):
    """Estimate an unseen enemy identity from public captures and checks."""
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
    if name == 'vc':
      target = action[1]
    elif name == 'move':
      move = action[1]
      target = move.end
    elif name == 'za':
      target = game.player.skills['za']._destination(game, action[1])
    if target is not None:
      square = game.board.squares[target[0]][target[1]]
      hidden = square.piece
      unseen = (hidden is not None and hidden.color != game.player.color
                and not hidden.checked)
      if unseen and name in ('vc', 'move', 'za'):
        link_probability = self._enemy_link_probability(game)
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
            # Infinite win/loss values cannot be averaged across hypotheses.
            if isinf(score):
              score = copysign(1_000_000, score)
            expected += probability * score
        finally:
          square.piece = hidden
        return expected
    return self._apply_and_score(player, game, action, depth, alpha, beta,
                                 skill_plies)

  def _apply_and_score(self, player, game, action, depth, alpha, beta,
                       skill_plies):
    if action[0] == 'move':
      game._apply_legal_move(action[1])
    elif not game.apply_skill(*action):
      return float('-inf')
    try:
      return -self._search_actions(player, game, depth, -beta, -alpha,
                                   skill_plies)
    finally:
      game.undo()

  def find_best_move(self, player, game):
    self.counter = 0
    observed_game = game.observe(player.color)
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

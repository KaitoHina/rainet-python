"""Beliefs about hidden enemy identities derived from public information."""

from __future__ import annotations

from copy import copy
from itertools import combinations
from math import exp

from modules.core.const import POS_INIT
from modules.core.move import Move
from modules.core.utils import distance_to_exit


# Moving an unknown piece into a capturable square after the opponent has
# three Virus captures is modest Virus evidence. A Link can still bluff, so
# this is a 2:1 likelihood shift rather than a hard identity deduction.
LATE_GAME_BAIT_LOG_EVIDENCE = 0.35
MOVEMENT_EVIDENCE_SCALE = 0.2


class FormationBelief:
  """Track plausible Link/Virus assignments for the opponent's pieces.

  Every balanced four-Link/four-Virus assignment is equally likely at the
  start, so no opening position carries information on its own.  Public
  movement supplies likelihood evidence; reveals and scores constrain the
  remaining count exactly.  Nothing here reads an opponent's pieceInit.
  """

  def __init__(self, color):
    self.color = color
    self.enemy_color = 'blue' if color == 'yellow' else 'yellow'
    self._positions = {}
    self._evidence = {}
    self._probabilities = {}
    self._server_link_count_probabilities = {0: 1.0}
    self._seen_actions = ()
    self._last_turn = None

  def reset(self):
    self._positions = {}
    self._evidence = {}
    self._probabilities = {}
    self._server_link_count_probabilities = {0: 1.0}
    self._seen_actions = ()
    self._last_turn = None

  def update(self, view, public_history):
    """Consume the visible board, public action log and public score counts."""
    actions = tuple(sorted(public_history.items()))
    if (self._last_turn is None or view.turn < self._last_turn or
        actions[:len(self._seen_actions)] != self._seen_actions):
      initial_positions = (POS_INIT[self.enemy_color] if actions
                           else [(square.row, square.col)
                                 for row in view.board.squares for square in row
                                 if square.has_ally_piece(self.enemy_color)])
      self._positions = {
        position: position for position in initial_positions
      }
      self._evidence = {identity: 0.0 for identity in self._positions.values()}
      self._seen_actions = ()

    new_actions = actions[len(self._seen_actions):]
    for turn, action in new_actions:
      actor = 'yellow' if turn % 2 else 'blue'
      if action == '404' and actor == self.enemy_color:
        # The two targets and swap decision are secret.  All surviving pieces
        # are exchangeable until new public evidence is observed.
        self._evidence = {identity: 0.0 for identity in self._positions.values()}
      elif isinstance(action, Move) and actor == self.enemy_color:
        self._record_enemy_move(action)
      elif isinstance(action, Move):
        self._positions.pop(action.end, None)

    current = {
      (square.row, square.col)
      for row in view.board.squares for square in row
      if square.has_ally_piece(self.enemy_color)
    }
    disappeared = set(self._positions) - current
    appeared = current - set(self._positions)
    # ZA logs only its name.  A one-piece position change is still public.
    if len(disappeared) == len(appeared) == 1:
      start = next(iter(disappeared))
      end = next(iter(appeared))
      self._record_enemy_move(Move(start, end))
    for position in set(self._positions) - current:
      self._positions.pop(position)
    for position in current - set(self._positions):
      self._positions[position] = position
      self._evidence[position] = 0.0

    # Public behavior can add weak evidence after 404. If the opponent moves
    # an unknown piece into an available capture while three Viruses have
    # already been eaten, it may be bait. Keep the Link-bluff possibility by
    # using a likelihood update, never a forced classification.
    if new_actions:
      turn, action = new_actions[-1]
      actor = 'yellow' if turn % 2 else 'blue'
      if actor == self.enemy_color and isinstance(action, Move):
        observer = next(player for player in view.players
                        if player.color == self.color)
        enemy = next(player for player in view.players
                     if player.color == self.enemy_color)
        target = view.board.squares[action.end[0]][action.end[1]].piece
        if (target is not None and target.name == 'unknown' and
            observer.virus_eat + enemy.virus_enter >= 3 and
            self._is_capturable(view, action.end)):
          identity = self._positions.get(action.end, action.end)
          self._evidence[identity] = (
            self._evidence.get(identity, 0.0) -
            LATE_GAME_BAIT_LOG_EVIDENCE)

    self._seen_actions = actions
    self._last_turn = view.turn
    self._update_probabilities(view)

  def _is_capturable(self, view, position):
    board = view.board
    for row in board.squares:
      for square in row:
        piece = square.piece
        if piece is None or piece.color != self.color:
          continue
        if any(board._rabbit_redirect(move, piece).end == position
               for move in board.legal_moves_from((square.row, square.col))):
          return True
    return False

  def after_action(self, view, action):
    """Branch the public belief after a simulated action, without replaying
    the live game's history. The actor is now view.enemy.
    """
    kind = action[0]
    by_enemy = view.enemy.color == self.enemy_color
    if kind in ('move', 'za'):
      record = (view._move_history[-1] if kind == 'move'
                else view.enemy.skills['za'].log[-1])
      if not by_enemy and record.captured_piece is None:
        return self
      child = copy(self)
      child._positions = self._positions.copy()
      child._probabilities = self._probabilities.copy()
      child._server_link_count_probabilities = (
        self._server_link_count_probabilities.copy())
      start, end = record.move.start, record.move.end
      if by_enemy:
        identity = child._positions.pop(start, start)
        probability = child._probabilities.pop(start, 0.5)
        if not record.entered_server:
          child._positions[end] = identity
          child._probabilities[end] = probability
          if not record.moved_piece.checked:
            return child
      else:
        child._positions.pop(end, None)
    elif kind == 'vc' and not by_enemy:
      child = copy(self)
      child._server_link_count_probabilities = (
        self._server_link_count_probabilities.copy())
    elif kind == '404' and by_enemy:
      child = copy(self)
      child._evidence = {}
      child._server_link_count_probabilities = (
        self._server_link_count_probabilities.copy())
    else:
      return self
    child._update_probabilities(view)
    return child

  def _record_enemy_move(self, move):
    identity = self._positions.pop(move.start, None)
    if identity is None:
      return
    self._positions[move.end] = identity
    progress = (distance_to_exit(self.enemy_color, move.start) -
                distance_to_exit(self.enemy_color, move.end))
    # A move toward the scoring exits is weak Link evidence.  Deception is
    # possible, so these likelihoods never become hard certainty.
    self._evidence[identity] += max(-0.7, min(0.7, 0.25 * progress))

  def _update_probabilities(self, view):
    visible = {
      (square.row, square.col): square.piece
      for row in view.board.squares for square in row
      if square.has_ally_piece(self.enemy_color)
    }
    enemy = next(player for player in view.players
                 if player.color == self.enemy_color)
    observer = next(player for player in view.players
                    if player.color == self.color)
    remaining_links = max(0, 4 - observer.link_eat - enemy.link_enter)
    known_links = {position for position, piece in visible.items()
                   if piece.checked and piece.name == 'link'}
    known_viruses = {position for position, piece in visible.items()
                     if piece.checked and piece.name == 'virus'}
    unknown = sorted(set(visible) - known_links - known_viruses)
    unknown_server = sum(
      piece.color == self.enemy_color and piece.name == 'unknown'
      for piece in observer.serverStack)
    required_links = remaining_links - len(known_links)
    unknown_slots = len(unknown) + unknown_server

    if not 0 <= required_links <= unknown_slots:
      # Some manually constructed positions may not match public scores.
      required_links = max(0, min(unknown_slots, required_links))

    weights = []
    for link_indices in combinations(range(unknown_slots), required_links):
      link_indices = set(link_indices)
      link_positions = {position for index, position in enumerate(unknown)
                        if index in link_indices}
      server_links = sum(index >= len(unknown) for index in link_indices)
      log_weight = sum(
        (MOVEMENT_EVIDENCE_SCALE *
         self._evidence.get(self._positions[position], 0.0) +
         (0.15 if visible[position].lb else 0.0)) *
        (1 if position in link_positions else -1)
        for position in unknown
      )
      weights.append((link_positions, server_links, exp(log_weight)))
    total_weight = sum(weight for _, _, weight in weights)
    self._probabilities = {position: 1.0 for position in known_links}
    self._probabilities.update({position: 0.0 for position in known_viruses})
    for position in unknown:
      self._probabilities[position] = (
        sum(weight for links, _, weight in weights if position in links) /
        total_weight if total_weight else 0.5
      )
    self._server_link_count_probabilities = {}
    for _, server_links, weight in weights:
      self._server_link_count_probabilities[server_links] = (
        self._server_link_count_probabilities.get(server_links, 0.0) +
        weight / total_weight if total_weight else 0.0)

  def link_probability(self, position):
    return self._probabilities.get(tuple(position), 0.5)

  def probabilities(self):
    return dict(self._probabilities)

  def server_link_count_probabilities(self):
    """Probability distribution for Link identities in hidden server slots."""
    return dict(self._server_link_count_probabilities)

"""Beliefs about hidden enemy identities derived from public information."""

from __future__ import annotations

from copy import copy
from itertools import combinations
from math import exp

from modules.core.const import POS_INIT
from modules.core.move import Move
from modules.core.utils import distance_to_exit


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
    self._seen_actions = ()
    self._last_turn = None

  def reset(self):
    self._positions = {}
    self._evidence = {}
    self._probabilities = {}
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

    for turn, action in actions[len(self._seen_actions):]:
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

    self._seen_actions = actions
    self._last_turn = view.turn
    self._update_probabilities(view)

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
    elif kind == '404' and by_enemy:
      child = copy(self)
      child._evidence = {}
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
    required_links = remaining_links - len(known_links)

    if not 0 <= required_links <= len(unknown):
      # Some manually constructed positions may not match public scores.
      required_links = max(0, min(len(unknown), required_links))

    weights = []
    for link_positions in combinations(unknown, required_links):
      link_set = set(link_positions)
      log_weight = sum(
        (self._evidence.get(self._positions[position], 0.0) +
         (0.15 if visible[position].lb else 0.0)) *
        (1 if position in link_set else -1)
        for position in unknown
      )
      weights.append((link_set, exp(log_weight)))
    total_weight = sum(weight for _, weight in weights)
    self._probabilities = {position: 1.0 for position in known_links}
    self._probabilities.update({position: 0.0 for position in known_viruses})
    for position in unknown:
      self._probabilities[position] = (
        sum(weight for links, weight in weights if position in links) /
        total_weight if total_weight else 0.5
      )

  def link_probability(self, position):
    return self._probabilities.get(tuple(position), 0.5)

  def probabilities(self):
    return dict(self._probabilities)

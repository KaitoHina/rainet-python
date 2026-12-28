"""Decision policy used by the random AI player.

The policy owns move selection rules while ``RamdomMove`` keeps the player
state and the compatibility methods used by the rest of the application.
"""

import random

from modules.core.utils import distance_to_exit
from .selection import choose_piece


class RandomPolicy:
  """Choose a skill or move using the configured random strategy."""

  def __init__(self, mode='Exit', virus_prob=0.3):
    if mode not in ('Exit', 'Random'):
      raise ValueError("mode must be 'Exit' or 'Random'")
    self.mode = mode
    self.set_virus_prob(virus_prob)

  @property
  def virus_prob(self):
    return self._virus_prob

  @property
  def link_prob(self):
    return self._link_prob

  def set_virus_prob(self, virus_prob):
    if not 0 <= virus_prob <= 1:
      raise ValueError('virusProb must be between 0 and 1')
    self._virus_prob = virus_prob
    self._link_prob = 1 - virus_prob

  def set_link_prob(self, link_prob):
    if not 0 <= link_prob <= 1:
      raise ValueError('linkProb must be between 0 and 1')
    self._virus_prob = 1 - link_prob
    self._link_prob = link_prob

  def decide(self, player, game):
    decisions = {'move': None, 'skill': None}
    ally_pieces = game.board.pieces_for(game.player.color)
    valid_moves = game.legal_moves()

    lb = player.skills.get('lb')
    lb_candidates = [piece for piece in ally_pieces if not piece.sb]
    if lb is not None and not lb.used and lb_candidates:
      piece = self.random_piece(lb_candidates)
      decisions['skill'] = ['lb', piece]
    elif self.mode == 'Exit':
      decisions['move'] = self.find_move_to_exit(
        player, game, valid_moves, ally_pieces)
    else:
      decisions['move'] = self.find_random_move(valid_moves)

    return decisions

  def random_piece(self, pieces, virus_prob=None, link_prob=None):
    return choose_piece(
      pieces,
      self.virus_prob if virus_prob is None else virus_prob,
      self.link_prob if link_prob is None else link_prob,
    )

  @staticmethod
  def find_random_move(valid_moves):
    if not valid_moves:
      return None
    return random.choice(valid_moves)

  def find_move_to_exit(self, player, game, valid_moves, ally_pieces):
    """Select a move that advances a piece toward its exit."""
    board = game.board
    for move in valid_moves:
      piece = board.squares[move.start_row][move.start_col].piece
      end_square = board.squares[move.end_row][move.end_col]
      if (end_square.is_ally_exit(player.color) and
          piece.name == 'link'):
        return move

    moves_by_start = {}
    for move in valid_moves:
      moves_by_start.setdefault(move.start, []).append(move)
    movable = [board.squares[row][col].piece
               for row, col in moves_by_start]
    if not movable:
      return None
    piece = self.random_piece(movable)
    start = board.position_of(piece)
    piece_moves = moves_by_start[start]
    candidates = [
      move for move in piece_moves
      if not (board.squares[move.end_row][move.end_col].is_ally_exit(player.color) and
              piece.name == 'virus')
    ] or piece_moves

    return min(candidates, key=lambda move: distance_to_exit(
      player.color, move.end))

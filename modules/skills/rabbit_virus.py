"""The one-use hidden rabbit trap."""

from dataclasses import dataclass

from .base import Skill


@dataclass(frozen=True)
class RabbitTrap:
  color: str


class RabbitVirus(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    if self.used or not self.valid_position(game, target0):
      return False
    square = game.board.squares[target0[0]][target0[1]]
    return square.has_ally_piece(game.player.color) and square.rv is None

  def _apply(self, game, target0, target1=None, swap=None):
    board = game.board
    square = board.squares[target0[0]][target0[1]]
    board.rv_candidates[game.player.color] = tuple(
      (candidate.row, candidate.col)
      for row in board.squares for candidate in row
      if candidate.has_ally_piece(game.player.color))
    square.rv = RabbitTrap(game.player.color)
    self.used = True
    self.log.append(target0)

  def undo(self, game):
    position = self.log.pop()
    game.board.squares[position[0]][position[1]].rv = None
    game.board.rv_candidates[game.player.color] = ()
    self.used = False
    game.message = game.player.name + ' undo RV'

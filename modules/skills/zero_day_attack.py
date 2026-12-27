"""One-use forward rush, stopping at the first enemy piece."""

from .base import Skill


class ZeroDayAttack(Skill):
  def _destination(self, game, start):
    board = game.board
    row, col = start
    direction = -1 if game.player.color == 'yellow' else 1
    destination = None
    for distance in range(1, 4):
      next_row = row + direction * distance
      if not board.on_board(next_row, col):
        break
      square = board.squares[next_row][col]
      if square.boundary or square.is_enemy_exit(game.player.color):
        break
      if square.has_ally_piece(game.player.color):
        break
      destination = (next_row, col)
      if square.has_enemy_piece(game.player.color) or square.is_ally_exit(game.player.color):
        break
    return destination

  def is_legal(self, game, target0, target1=None, swap=None):
    if self.used or not self.valid_position(game, target0):
      return False
    square = game.board.squares[target0[0]][target0[1]]
    destination = self._destination(game, target0)
    return (square.has_ally_piece(game.player.color) and
            destination is not None and
            (target1 is None or
             (self.valid_position(game, target1) and
              tuple(target1) == destination)))

  def _apply(self, game, target0, target1=None, swap=None):
    from ..core.move import Move

    destination = self._destination(game, target0)
    record = game.board._apply_move(
      game, Move(target0, destination), rabbit_absorb=False)
    self.log.append(record)
    self.used = True

  def undo(self, game):
    record = self.log.pop()
    game.board._undo_move(game, record)
    self.used = False
    game.message = game.player.name + ' undo ZA'

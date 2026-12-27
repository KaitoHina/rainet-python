"""One-use forward rush, stopping at the first enemy piece."""

from .base import Skill


class ZeroDayAttack(Skill):
  def _destination(self, game, start, target=None):
    board = game.board
    row, col = start
    direction = -1 if game.player.color == 'yellow' else 1
    if target is not None:
      if (not self.valid_position(game, target) or target[1] != col or
          not 1 <= (target[0] - row) * direction <= 3):
        return None
      limit = (target[0] - row) * direction
    else:
      limit = 3
    destination = None
    for distance in range(1, limit + 1):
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
    return destination if target is None or destination == tuple(target) else None

  def is_legal(self, game, target0, target1=None, swap=None):
    if self.used or not self.valid_position(game, target0):
      return False
    square = game.board.squares[target0[0]][target0[1]]
    return (square.has_ally_piece(game.player.color) and
            self._destination(game, target0, target1) is not None)

  def _apply(self, game, target0, target1=None, swap=None):
    from ..core.move import Move

    destination = self._destination(game, target0, target1)
    record = game.board._apply_move(
      game, Move(target0, destination), rabbit_absorb=False)
    self.log.append(record)
    self.used = True

  def undo(self, game):
    record = self.log.pop()
    game.board._undo_move(game, record)
    self.used = False
    game.message = game.player.name + ' undo ZA'

from .base import Skill


class VirusCheck(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    if not self.valid_position(game, target0) or self.used:
      return False
    row, col = target0
    square = game.board.squares[row][col]
    return (square.has_enemy_piece(game.player.color) and
            not square.piece.checked and not square.piece.sb)

  def _apply(self, game, target0, target1=None, swap=None):
    row, col = target0
    square = game.board.squares[row][col]
    square.piece.checked = True
    self.used = True
    self.log.append((row, col))

  def undo(self, game):
    game.message = game.player.name + ' undo VC'
    row, col = self.log.pop()
    game.board.squares[row][col].piece.checked = False
    self.used = False

from .base import Skill


class LineBoost(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    player = game.player
    board = game.board
    if not self.valid_position(game, target0):
      return False
    if self.used:
      return board.line_boost_position(player.color) == target0
    row, col = target0
    square = board.squares[row][col]
    return square.has_ally_piece(player.color) and not square.piece.sb

  def _apply(self, game, target0, target1=None, swap=None):
    player = game.player
    board = game.board
    if self.used:
      row, col = board.line_boost_position(player.color)
      board.squares[row][col].piece.lb = False
      self.used = False
      self.log.append((row, col))
      return

    row, col = target0
    board.squares[row][col].piece.lb = True
    self.used = True
    self.log.append((row, col))

  def undo(self, game):
    player = game.player
    game.message = player.name + ' undo LB'
    row, col = self.log.pop()
    if self.used:
      game.board.squares[row][col].piece.lb = False
      self.used = False
    else:
      game.board.squares[row][col].piece.lb = True
      self.used = True

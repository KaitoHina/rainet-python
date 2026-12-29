"""Sand Box converts an existing Line Boost into a capture-limited boost."""

from .base import Skill


class SandBox(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    if self.used or not self.valid_position(game, target0):
      return False
    piece = game.board.squares[target0[0]][target0[1]].piece
    return piece is not None and piece.lb and not piece.sb

  def _apply(self, game, target0, target1=None, swap=None):
    piece = game.board.squares[target0[0]][target0[1]].piece
    owner = next(player for player in game.players if player.color == piece.color)
    lb = owner.skills.get('lb')
    self.log.append((piece, lb.used if lb is not None else None,
                     piece.sb_captured, piece.rv_unlocked))
    piece.lb = False
    piece.sb = True
    # A revealed identity is already subject to SB's movement restriction.
    # An unrevealed piece becomes restricted when it captures and is revealed.
    piece.sb_captured = piece.checked
    piece.rv_unlocked = False
    if lb is not None:
      lb.used = False
    self.used = True

  def undo(self, game):
    piece, lb_used, sb_captured, rv_unlocked = self.log.pop()
    piece.lb = True
    piece.sb = False
    piece.sb_captured = sb_captured
    piece.rv_unlocked = rv_unlocked
    owner = next(player for player in game.players if player.color == piece.color)
    if lb_used is not None:
      owner.skills['lb'].used = lb_used
    self.used = False
    game.message = game.player.name + ' undo SB'

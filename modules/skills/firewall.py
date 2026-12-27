import os

from ..core.const import NONFWPOS
from .base import Skill


class FireWall:
  def __init__(self, color: str, used=False, texture=None) -> None:
    self.name = 'fw'
    self.color = color
    self.used = used
    self.texture = texture
    self.set_texture()

  def set_texture(self):
    self.texture = os.path.join(
      f'assets/images/{self.color}_{self.name}.png')


class FirewallSkill(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    player = game.player
    board = game.board
    if not self.valid_position(game, target0):
      return False
    row, col = target0
    if self.used:
      return board.squares[row][col].has_ally_fw(player.color)
    return (not self.used and target0 not in NONFWPOS and
            not board.squares[row][col].has_fw() and
            not board.squares[row][col].has_enemy_piece(player.color) and
            (game.ruleset.firewall_on_piece or
             not board.squares[row][col].has_piece()))

  def _apply(self, game, target0, target1=None, swap=None):
    player = game.player
    board = game.board
    row, col = target0
    if self.used:
      board.squares[row][col].fw = None
      self.used = False
      self.log.append((row, col))
      return
    board.squares[row][col].fw = FireWall(player.color)
    self.used = True
    self.log.append((row, col))

  def undo(self, game):
    player = game.player
    game.message = player.name + ' undo FW'
    row, col = self.log.pop()
    if self.used:
      game.board.squares[row][col].fw = None
      self.used = False
    else:
      game.board.squares[row][col].fw = FireWall(player.color)
      self.used = True

import os
from .const import *
class Piece:

  def __init__(self, name:str, color:str, value:float, lb=False, checked=False, texture=None, texture_rect=None, sb=False, sb_captured=False, rv_unlocked=False) -> None:
    self.name = name
    self.color = color
    # value_sign = 1 if color == 'yellow' else -1
    # self.value = value * value_sign
    self.value = value
    self.lb = lb
    self.sb = sb
    self.sb_captured = sb_captured
    self.rv_unlocked = rv_unlocked
    self.checked = checked
    # self.moved = False
    self.texture = texture
    self.set_texture()
    self.texture_rect = texture_rect

  def set_texture(self):
    self.texture = os.path.join(
      f'assets/images/{self.color}_{self.name}.png')

class Link(Piece):

  def __init__(self, color:str, lb=False, checked=False, sb=False,
               sb_captured=False, rv_unlocked=False) -> None:
    super().__init__('link', color, PIECEVALUE['link'], lb, checked, sb=sb,
                     sb_captured=sb_captured, rv_unlocked=rv_unlocked)

class Virus(Piece):

  def __init__(self, color:str, lb=False, checked=False, sb=False,
               sb_captured=False, rv_unlocked=False) -> None:
    super().__init__('virus', color, PIECEVALUE['virus'], lb, checked, sb=sb,
                     sb_captured=sb_captured, rv_unlocked=rv_unlocked)

class Unknown(Piece):

  def __init__(self, color:str, lb=False, checked=False, sb=False,
               sb_captured=False, rv_unlocked=False) -> None:
    super().__init__('unknown', color, PIECEVALUE['unknown'], lb, checked, sb=sb,
                     sb_captured=sb_captured, rv_unlocked=rv_unlocked)

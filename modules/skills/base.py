from abc import ABC, abstractmethod


class Skill(ABC):
  """State and operations shared by a player's skills."""

  def __init__(self):
    self.used = False
    self.log = []

  @abstractmethod
  def is_legal(self, game, target0, target1=None, swap=None):
    raise NotImplementedError

  @abstractmethod
  def _apply(self, game, target0, target1=None, swap=None):
    raise NotImplementedError

  def use(self, game, target0, target1=None, swap=None):
    if not self.valid_position(game, target0):
      return False
    if target1 is not None and not self.valid_position(game, target1):
      return False
    target0 = tuple(target0)
    target1 = None if target1 is None else tuple(target1)
    if not self.is_legal(game, target0, target1, swap):
      return False
    self._apply(game, target0, target1, swap)
    return True

  @staticmethod
  def valid_position(game, position):
    return (isinstance(position, (tuple, list)) and len(position) == 2 and
            all(type(value) is int for value in position) and
            game.board.on_board(*position))

  @abstractmethod
  def undo(self, game):
    raise NotImplementedError

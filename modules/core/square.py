class Square:

  def __init__(self, row:int, col:int, piece:object=None, fw:object=None,
               exit:object=None, board:object=None, rv:object=None) -> None:
    self.row = row
    self.col = col
    self._board = board
    self._piece = None
    # fire wall
    self._fw = None

    # Use properties so Board's bitboard index stays in sync even when a
    # rule handler assigns directly to ``square.piece`` or ``square.fw``.
    self.piece = piece
    self.fw = fw

    self.exit = exit
    self.rv = rv
    self.boundary = False

  @property
  def piece(self):
    return self._piece

  @piece.setter
  def piece(self, value):
    previous = self._piece
    self._piece = value
    if self._board is not None:
      self._board._on_piece_change(self, previous, value)

  @property
  def fw(self):
    return self._fw

  @fw.setter
  def fw(self, value):
    previous = self._fw
    self._fw = value
    if self._board is not None:
      self._board._on_firewall_change(self, previous, value)

  # square
  def has_piece(self) -> bool:
    return self.piece != None

  def has_fw(self) -> bool:
    return self.fw != None

  # piece
  def has_ally_piece(self, color:str) -> bool:
    return self.has_piece() and self.piece.color == color

  def has_enemy_piece(self, color:str) -> bool:
    return self.has_piece() and self.piece.color != color

  # fire wall
  def has_ally_fw(self, color:str) -> bool:
    return self.has_fw() and self.fw.color == color

  def has_enemy_fw(self, color:str) -> bool:
    return self.has_fw() and self.fw.color != color

  # exit
  def is_ally_exit(self, color:str) -> bool:
    return self.exit is not None and self.exit.color == color

  def is_enemy_exit(self, color:str) -> bool:
    return self.exit is not None and self.exit.color != color

  def can_pass(self, color) -> bool:
    return (not self.has_ally_piece(color) and
            not self.has_enemy_fw(color) and
            not self.is_enemy_exit(color) and
            not self.boundary)

  def isBlocked(self, color) -> bool:
    return self.has_enemy_fw(color) or self.has_piece() or self.boundary == True or self.is_enemy_exit(color)

class Exit:
  def __init__(self, color:str) -> None:
    self.color = color

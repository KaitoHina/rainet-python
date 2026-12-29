from __future__ import annotations

from .move import Move, MoveUndo
from .const import BOUNDARY_POS, COLS, EXITPOS, POS_INIT, ROWS
from .piece import Unknown
from .square import Exit, Square


class Board:

  def __init__(self) -> None:
    # The square objects remain the source of truth for rules and rendering.
    # These masks are an index for constant-time occupancy/color queries.
    self._piece_masks = {'yellow': 0, 'blue': 0}
    self._firewall_masks = {'yellow': 0, 'blue': 0}
    # Public RV hints stay at their placement coordinates until triggered.
    # The real trap remains private on Square.rv.
    self.rv_candidates = {'yellow': (), 'blue': ()}
    self.squares = [[0, 0, 0, 0, 0, 0, 0, 0] for row in range(ROWS)]
    self._create()
    self._add_Piece('yellow')
    self._add_Piece('blue')

  @staticmethod
  def _bit(row: int, col: int) -> int:
    return 1 << (row * COLS + col)

  def _on_piece_change(self, square: object, previous: object,
                       current: object):
    """Keep the color masks synchronized with a square assignment."""
    bit = self._bit(square.row, square.col)
    for color in self._piece_masks:
      if previous is not None and previous.color == color:
        self._piece_masks[color] &= ~bit
      if current is not None and current.color == color:
        self._piece_masks[color] |= bit

  def _on_firewall_change(self, square: object, previous: object,
                          current: object):
    """Keep firewall masks synchronized with a square assignment."""
    bit = self._bit(square.row, square.col)
    for color in self._firewall_masks:
      if previous is not None and previous.color == color:
        self._firewall_masks[color] &= ~bit
      if current is not None and current.color == color:
        self._firewall_masks[color] |= bit

  @property
  def occupied_mask(self) -> int:
    """Bit mask of every square currently containing a piece."""
    return self._piece_masks['yellow'] | self._piece_masks['blue']

  @property
  def yellow_mask(self) -> int:
    """Bit mask of squares containing yellow pieces."""
    return self._piece_masks['yellow']

  @property
  def blue_mask(self) -> int:
    """Bit mask of squares containing blue pieces."""
    return self._piece_masks['blue']

  @property
  def firewall_mask(self) -> int:
    """Bit mask of every square containing a firewall."""
    return self._firewall_masks['yellow'] | self._firewall_masks['blue']

  def piece_mask(self, color: str) -> int:
    """Return the piece mask for ``color``."""
    try:
      return self._piece_masks[color]
    except KeyError as error:
      raise ValueError('Piece color must be yellow or blue') from error

  def firewall_color_mask(self, color: str) -> int:
    """Return the firewall mask for ``color``."""
    try:
      return self._firewall_masks[color]
    except KeyError as error:
      raise ValueError('Firewall color must be yellow or blue') from error

  def bit_at(self, row: int, col: int) -> int:
    """Return the single bit corresponding to a board coordinate."""
    if not self.on_board(row, col):
      raise ValueError('Board coordinate is outside the board')
    return self._bit(row, col)

  def _is_enter_server(self, player: object, end_square: object):
    return end_square.is_ally_exit(player.color)

  def _enter_server(self, player: object, enemy: object, piece: object):
    if piece.lb and 'lb' in player.skills:
      player.skills['lb'].used = False

    # non lb piece
    if piece.name == 'link':  player.link_enter += 1
    elif piece.name == 'virus': player.virus_enter += 1

    enemy.serverStack.append(piece)

  def _capture_piece(self, player: object, enemy: object, enemy_piece: object):
    if enemy_piece.lb and 'lb' in enemy.skills:
      enemy.skills['lb'].used = False

    if enemy_piece.name == 'link': player.link_eat += 1
    elif enemy_piece.name == 'virus': player.virus_eat += 1

  def _apply_move(self, game: object, move: Move,
                  *, rabbit_absorb: bool = True) -> MoveUndo:
    """Apply a legal move and return the exact state needed to reverse it."""
    player = game.player
    enemy = game.enemy
    start_square = self.squares[move.start_row][move.start_col]
    piece = start_square.piece
    if piece is None:
      raise ValueError('Cannot apply a move from an empty square')
    if rabbit_absorb:
      move = self._rabbit_redirect(move, piece)
    end_square = self.squares[move.end_row][move.end_col]

    enters_server = self._is_enter_server(player, end_square)
    record = MoveUndo(
      move=move,
      moved_piece=piece,
      captured_piece=end_square.piece,
      entered_server=enters_server,
      player_link_enter=player.link_enter,
      player_virus_enter=player.virus_enter,
      player_link_eat=player.link_eat,
      player_virus_eat=player.virus_eat,
      player_lb_used=player.skills['lb'].used if 'lb' in player.skills else False,
      enemy_lb_used=enemy.skills['lb'].used if 'lb' in enemy.skills else False,
      moved_piece_lb=piece.lb,
      moved_piece_sb=piece.sb,
      moved_piece_sb_captured=piece.sb_captured,
      moved_piece_checked=piece.checked,
      moved_piece_rv_unlocked=piece.rv_unlocked,
      consumed_rabbit_trap=end_square.rv if not enters_server else None,
      consumed_rabbit_candidates=(self.rv_candidates[end_square.rv.color]
                                  if not enters_server and end_square.rv is not None
                                  else ()),
    )
    if enters_server:
      self._enter_server(player, enemy, piece)
    if end_square.has_enemy_piece(player.color):
      self._capture_piece(player, enemy, end_square.piece)

    start_square.piece = None
    end_square.piece = None if enters_server else piece
    if not enters_server and end_square.rv is not None:
      self.rv_candidates[end_square.rv.color] = ()
      end_square.rv = None
      piece.checked = True
      piece.lb = False
      if piece.sb:
        piece.rv_unlocked = True
      piece.sb = False
      piece.sb_captured = False
      if record.moved_piece_lb and 'lb' in player.skills:
        player.skills['lb'].used = False
    elif not enters_server and record.captured_piece is not None and piece.sb:
      piece.checked = True
      piece.sb_captured = True
    return record

  def _rabbit_redirect(self, move: Move, piece: object) -> Move:
    """Resolve hidden RV absorption only when a boosted move is executed."""
    if not (piece.lb or (piece.sb and not piece.sb_captured)):
      return move
    row_delta = move.end_row - move.start_row
    col_delta = move.end_col - move.start_col
    crossed = ()
    if abs(row_delta) + abs(col_delta) == 2 and (
        row_delta == 0 or col_delta == 0):
      crossed = ((move.start_row + row_delta // 2,
                  move.start_col + col_delta // 2),)
    elif abs(row_delta) == abs(col_delta) == 1:
      crossed = ((move.end_row, move.start_col),
                 (move.start_row, move.end_col))
    for row, col in crossed:
      square = self.squares[row][col]
      if square.rv is not None and square.can_pass(piece.color):
        return Move(move.start, (row, col))
    return move

  def _undo_move(self, game: object, record: MoveUndo) -> None:
    """Restore the state captured by :meth:`apply_move`."""
    player = game.player
    enemy = game.enemy
    move = record.move
    if record.entered_server:
      if (not enemy.serverStack or
          enemy.serverStack[-1] is not record.moved_piece):
        raise RuntimeError('Server stack does not match the move being undone')
      enemy.serverStack.pop()

    self.squares[move.start_row][move.start_col].piece = record.moved_piece
    self.squares[move.end_row][move.end_col].piece = record.captured_piece
    if record.consumed_rabbit_trap is not None:
      self.squares[move.end_row][move.end_col].rv = record.consumed_rabbit_trap
      self.rv_candidates[record.consumed_rabbit_trap.color] = (
        record.consumed_rabbit_candidates)
    player.link_enter = record.player_link_enter
    player.virus_enter = record.player_virus_enter
    player.link_eat = record.player_link_eat
    player.virus_eat = record.player_virus_eat
    if 'lb' in player.skills:
      player.skills['lb'].used = record.player_lb_used
    if 'lb' in enemy.skills:
      enemy.skills['lb'].used = record.enemy_lb_used
    record.moved_piece.lb = record.moved_piece_lb
    record.moved_piece.sb = record.moved_piece_sb
    record.moved_piece.sb_captured = record.moved_piece_sb_captured
    record.moved_piece.checked = record.moved_piece_checked
    record.moved_piece.rv_unlocked = record.moved_piece_rv_unlocked

  def legal_moves_from(self, start: tuple[int, int]) -> list[Move]:
    """Return legal moves from one occupied square without changing state."""
    if (not isinstance(start, (tuple, list)) or len(start) != 2 or
        not all(type(value) is int for value in start)):
      return []
    row, col = start
    if not self.on_board(row, col):
      return []
    piece = self.squares[row][col].piece
    if piece is None:
      return []
    return [Move((row, col), (end_row, end_col))
            for end_row, end_col in self._legal_targets(piece, row, col)]

  def _can_enter(self, color: str, row: int, col: int) -> bool:
    return self.on_board(row, col) and self.squares[row][col].can_pass(color)

  def _legal_targets(self, piece: object, row: int, col: int):
    if piece.sb and piece.sb_captured and piece.name == 'virus':
      return
    boosted = piece.lb or (piece.sb and not piece.sb_captured)
    for dRow, dCol in ((-1, 0), (1, 0), (0, -1), (0, 1)):
      nearRow, nearCol = row + dRow, col + dCol
      if not self._can_enter(piece.color, nearRow, nearCol):
        continue
      yield nearRow, nearCol
      if boosted and not self.squares[nearRow][nearCol].isBlocked(piece.color):
        farRow, farCol = row + 2 * dRow, col + 2 * dCol
        if self._can_enter(piece.color, farRow, farCol):
          yield farRow, farCol

    if not boosted:
      return
    for dRow, dCol in ((-1, 1), (1, 1), (1, -1), (-1, -1)):
      endRow, endCol = row + dRow, col + dCol
      if not self._can_enter(piece.color, endRow, endCol):
        continue
      sides = ((row + dRow, col), (row, col + dCol))
      blocked = sum(self.on_board(r, c) and self.squares[r][c].isBlocked(piece.color)
                    for r, c in sides)
      if blocked <= 1:
        yield endRow, endCol

  # other method
  def on_board(self, row, col) -> bool:
    """Return whether a coordinate belongs to the configured board."""
    return 0 <= row < ROWS and 0 <= col < COLS

  def line_boost_position(self, color: str):
    for row in range(ROWS):
      for col in range(COLS):
        if (self.squares[row][col].piece is not None and
            self.squares[row][col].piece.lb and
            self.squares[row][col].piece.color == color):
          return row, col

  def pieces_for(self, color: str):
    pieces = []
    for row in range(ROWS):
      for col in range(COLS):
        if (self.squares[row][col].has_ally_piece(color)): pieces.append(self.squares[row][col].piece)
    return pieces

  def position_of(self, piece: object):
    for row in range(ROWS):
      for col in range(COLS):
        if (self.squares[row][col].piece is not None and self.squares[row][col].piece == piece):
          return row, col

  # private method (_methodName)
  def _create(self):
    # board
    for row in range(ROWS):
      for col in range(COLS):
        self.squares[row][col] = Square(row, col, board=self)

    # Exit
    for color in EXITPOS:
      for row, col in EXITPOS[color]:
        self.squares[row][col] = Square(row, col, exit=Exit(color), board=self)

    # Boundary
    for row, col in BOUNDARY_POS:
      self.squares[row][col].boundary = True

  def _add_Piece(self, color: str):
    for row, col in POS_INIT[color]:
      # init all pieces to unknown first
      self.squares[row][col] = Square(row, col, Unknown(color), board=self)

"""Immutable move commands and the state needed to reverse them."""

from dataclasses import dataclass
from typing import Optional, Tuple

from .const import COL2FILE, ROW2RANK

Position = Tuple[int, int]


@dataclass(frozen=True)
class Move:
  """A move intent containing only its start and end coordinates."""

  start: Position
  end: Position

  def __post_init__(self):
    for field_name in ('start', 'end'):
      position = getattr(self, field_name)
      if (not isinstance(position, (tuple, list)) or len(position) != 2 or
          any(type(value) is not int for value in position)):
        raise ValueError('Move positions must contain two integer coordinates')
      object.__setattr__(self, field_name, tuple(position))

  @property
  def start_row(self) -> int:
    return self.start[0]

  @property
  def start_col(self) -> int:
    return self.start[1]

  @property
  def end_row(self) -> int:
    return self.end[0]

  @property
  def end_col(self) -> int:
    return self.end[1]

  @property
  def move_id(self) -> int:
    return (self.start_row * 1000 + self.start_col * 100 +
            self.end_row * 10 + self.end_col)

  @property
  def notation(self) -> str:
    start = COL2FILE[self.start_col] + ROW2RANK[self.start_row]
    end = COL2FILE[self.end_col] + ROW2RANK[self.end_row]
    return start + end

  @property
  def coordinate_label(self) -> str:
    """Human-readable, fixed-board coordinates for the UI and game log."""
    return f'{self.notation[:2]} → {self.notation[2:]}'

  @property
  def row_col_label(self) -> str:
    """Show the core's fixed (row, col) coordinates to players."""
    return f'{self.start} → {self.end}'


@dataclass(frozen=True)
class MoveUndo:
  """Snapshot of the state changed by one applied move."""

  move: Move
  moved_piece: object
  captured_piece: Optional[object]
  entered_server: bool
  player_link_enter: int
  player_virus_enter: int
  player_link_eat: int
  player_virus_eat: int
  player_lb_used: bool
  enemy_lb_used: bool
  moved_piece_lb: bool = False
  moved_piece_sb: bool = False
  moved_piece_sb_captured: bool = False
  moved_piece_checked: bool = False
  moved_piece_rv_unlocked: bool = False
  consumed_rabbit_trap: Optional[object] = None
  consumed_rabbit_candidates: tuple[Position, ...] = ()

"""Visible estimates of Link pressure on the server lanes."""

from math import ceil

from ..core.const import EXITPOS
from ..core.piece import Unknown


def _entry_moves(board, start, exits):
  return any(move.end in exits for move in board.legal_moves_from(start))


def _covered(board, color, target):
  """Whether a defender can recapture on the approach square next turn."""
  for row in board.squares:
    for square in row:
      if (square.piece is not None and square.piece.color != color and
          (square.row, square.col) != target and
          any(move.end == target for move in board.legal_moves_from(
            (square.row, square.col)))):
        return True
  return False


def server_gate_control(view, defender_color):
  """Count protected approach squares; pieces never occupy an enemy EXIT."""
  attacker_color = 'blue' if defender_color == 'yellow' else 'yellow'
  gate_row = 8 if attacker_color == 'blue' else 1
  control = 0.0
  for _, col in EXITPOS[attacker_color]:
    square = view.board.squares[gate_row][col]
    if square.has_ally_piece(defender_color):
      target = (gate_row, col)
      threatened = any(
        move.end == target
        for row in view.board.squares for attacker in row
        if attacker.has_ally_piece(attacker_color)
        for move in view.board.legal_moves_from((attacker.row, attacker.col))
      )
      if threatened:
        defender = square.piece
        square.piece = Unknown(attacker_color)
        try:
          if not _covered(view.board, attacker_color, target):
            continue
        finally:
          square.piece = defender
      control += 1.0 if square.piece.name == 'virus' else 0.7
    elif square.has_ally_fw(defender_color):
      control += 1.0
  return control


def server_approach_urgency(view, attacker_color, link_probability):
  """Geometric urgency that remains stable while a defender fills a lane."""
  exit_row = EXITPOS[attacker_color][0][0]
  urgency = 0.0
  for row in view.board.squares:
    for square in row:
      piece = square.piece
      if piece is None or piece.color != attacker_color:
        continue
      boosted = piece.lb or (piece.sb and not piece.sb_captured)
      moves = ceil(abs(exit_row - square.row) / (2 if boosted else 1))
      urgency += link_probability((square.row, square.col)) * {
        0: 1.0, 1: 1.0, 2: 0.65, 3: 0.3,
      }.get(moves, 0.0)
  return min(1.0, urgency)


def server_entry_pressure(view, attacker_color, link_probability, *, horizon=2):
  """Expected entry pressure within ``horizon`` moves on an observed board.

  A two-step route must be legal on both legs. Occupied approach squares and
  a defender able to recapture reduce its value. The caller supplies a Link
  probability for each visible attacker, never its hidden true identity.
  """
  board = view.board
  if not 1 <= horizon <= 3:
    raise ValueError('Server entry horizon must be between 1 and 3')
  exits = set(EXITPOS[attacker_color])
  attacker = next(player for player in view.players
                  if player.color == attacker_color)
  pressure = 0.0
  starts = [
    (square.row, square.col) for row in board.squares for square in row
    if square.has_ally_piece(attacker_color)
  ]
  def best_route(start, remaining):
    if _entry_moves(board, start, exits):
      return 1.0
    if remaining == 1:
      return 0.0
    source = board.squares[start[0]][start[1]]
    piece = source.piece
    # Even a boosted piece cannot close more than two rows per move.
    if min(abs(start[0] - exit_row) for exit_row, _ in exits) > 2 * remaining:
      return 0.0
    best = 0.0
    for move in board.legal_moves_from(start):
      if move.end in exits:
        continue
      target = board.squares[move.end_row][move.end_col]
      captured = target.piece
      source.piece = None
      target.piece = piece
      try:
        continuation = best_route(move.end, remaining - 1)
        if not continuation:
          continue
        # A capture takes the same move as an advance. It only delays entry
        # when the attacker can be recaptured or eating a fourth Virus loses.
        route = continuation * 0.5
        if (captured is not None and captured.name == 'virus' and
            attacker.virus_eat >= 3):
          route = 0.0
        if _covered(board, attacker_color, move.end):
          route *= 0.25
        best = max(best, route)
      finally:
        target.piece = captured
        source.piece = piece
    return best

  for start in starts:
    probability = link_probability(start)
    if probability <= 0:
      continue
    pressure += probability * best_route(start, horizon)
  return pressure

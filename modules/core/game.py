from __future__ import annotations

from copy import deepcopy
from .board import Board
from .const import POS_INIT
from .move import Move
from .piece import Link, Unknown, Virus

class Game:
  # init
  def __init__(self, yellow: object, blue: object) -> None:
    if yellow is None or blue is None or yellow.color == blue.color:
      raise ValueError('Expected one yellow and one blue player')

    self.board = Board()

    # game init
    self.message = ''
    self.gameOver = False
    self.turn = 1
    self.gamelog = {}
    self._move_history = []
    self._action_history = []
    self._redo_stack = []
    self._replaying_redo = False
    self.revealed_skills = {'yellow': set(), 'blue': set()}

    self.Yellow, self.Blue = ((yellow, blue) if yellow.color == 'yellow'
                              else (blue, yellow))
    if self.Yellow.ruleset != self.Blue.ruleset:
      raise ValueError('Players must use the same ruleset')
    self.ruleset = self.Yellow.ruleset
    self.players = [self.Yellow, self.Blue]
    self.player = self.players[(self.turn + 1) % 2]
    self.enemy = self.players[self.turn % 2]

    # piece init
    self._initialize_pieces(self.Yellow)
    self._initialize_pieces(self.Blue)
  # game method
  def _initialize_pieces(self, player: object):
    piece_types = {'l': Link, 'v': Virus}
    for (row, col), kind in zip(POS_INIT[player.color], player.pieceInit):
      self.board.squares[row][col].piece = piece_types[kind](player.color)

  def reset(self, yellow: object, blue: object) -> None:
    yellow.reset()
    blue.reset()
    self.__init__(yellow, blue)

  def check_game_over(self, valid_moves=None):
    winner = self.winner(valid_moves)
    return winner.name if winner is not None else None

  def winner(self, valid_moves=None):
    yLink = self.Yellow.link_eat + self.Yellow.link_enter
    yVirus = self.Yellow.virus_eat + self.Yellow.virus_enter
    bLink = self.Blue.link_eat + self.Blue.link_enter
    bVirus = self.Blue.virus_eat + self.Blue.virus_enter
    yPieces = len(self.board.pieces_for('yellow'))
    bPieces = len(self.board.pieces_for('blue'))

    if yLink >= 4 or bVirus >= 4: return self.Yellow
    elif bLink >= 4 or yVirus >= 4: return self.Blue
    elif yPieces == 0: return self.Blue
    elif bPieces == 0: return self.Yellow
    elif not (self.legal_moves() if valid_moves is None else valid_moves):
      # A captured SB Virus has no ordinary move, but modern ZA may still
      # move it. Do not end the game before that explicitly legal action.
      za = self.player.skills.get('za')
      if za is not None:
        for row in self.board.squares:
          for square in row:
            if (square.has_ally_piece(self.player.color) and
                za.is_legal(self, (square.row, square.col))):
              return None
      return self.enemy
    else: return None

  def _switch_player(self):
    self.player = self.players[(self.turn + 1) % 2]
    self.enemy = self.players[self.turn % 2]

  def next_player(self):
    self.turn += 1
    self._switch_player()
    # print(self.turn, self.player.name)

  def _revert_turn(self):
    self.turn -= 1
    self._switch_player()
    # print('revert to', self.player.name)
    # print(self.gamelog)

  def undo(self):
    if not self.gamelog:
      return
    last_turn = next(reversed(self.gamelog))
    last_action = self.gamelog[last_turn]
    self.gamelog.pop(last_turn)
    if self._action_history:
      self._redo_stack.append(self._action_history.pop())
    self._revert_turn()
    if isinstance(last_action, Move):
      record = self._move_history.pop()
      self.board._undo_move(self, record)
      self.message = self.player.name + ' Undo move'
    else:
      self.player.skills[last_action].undo(self)
      # Undoing a skill also takes back the information it made public.
      # Rebuild from the remaining history so a skill still used earlier in
      # the match stays revealed.
      self._rebuild_revealed_skills()
    self.gameOver = False

  def _rebuild_revealed_skills(self) -> None:
    """Recompute public skill knowledge from the surviving action history."""
    revealed = {'yellow': set(), 'blue': set()}
    for action in self._action_history:
      if action.get('type') == 'skill':
        revealed[action['color']].add(action['skill'])
    self.revealed_skills = revealed

  @property
  def can_redo(self) -> bool:
    return bool(self._redo_stack)

  def redo(self) -> bool:
    """Re-apply the most recently undone move or skill."""
    if self.gameOver or not self._redo_stack:
      return False
    action = self._redo_stack.pop()
    self._replaying_redo = True
    try:
      if action['type'] == 'move':
        applied = self.apply_move(
          Move(tuple(action['start']), tuple(action['end'])))
      elif action['type'] == 'skill':
        target0 = tuple(action['target0'])
        target1 = (None if action.get('target1') is None
                   else tuple(action['target1']))
        applied = self.apply_skill(
          action['skill'], target0, target1, action.get('swap'))
      else:
        applied = False
    finally:
      self._replaying_redo = False
    if not applied:
      self._redo_stack.append(action)
    return applied

  def apply_move(self, move) -> bool:
    """Validate and apply one move for the current player.

    Move objects contain coordinates only; legality is resolved against the
    current state before the Board performs the transition.
    """
    if self.gameOver or not isinstance(move, Move):
      return False

    if (not self.board.on_board(move.start_row, move.start_col) or
        not self.board.on_board(move.end_row, move.end_col)):
      return False

    valid_moves = self.legal_moves()
    if self.winner(valid_moves) is not None:
      return False

    legal_move = next((candidate for candidate in valid_moves
                       if candidate == move), None)
    if legal_move is None:
      return False

    self._apply_legal_move(legal_move)
    return True

  def _apply_legal_move(self, move: Move) -> None:
    """Apply a move already returned by :meth:`legal_moves`."""
    record = self.board._apply_move(self, move)
    self._move_history.append(record)
    if not self._replaying_redo:
      self._redo_stack.clear()
    self._action_history.append({
      'turn': self.turn,
      'color': self.player.color,
      'type': 'move',
      'start': [move.start_row, move.start_col],
      'end': [move.end_row, move.end_col],
    })
    self.message = f'{self.player.name} Moved: {record.move.row_col_label}'
    self.gamelog[self.turn] = record.move
    self.next_player()

  def apply_skill(self, which, target0, target1=None, swap=None) -> bool:
    """Validate and apply one skill for the current player."""
    if self.gameOver or not isinstance(which, str):
      return False
    if self.winner() is not None:
      return False
    skill = self.player.skills.get(which)
    if skill is None:
      return False
    removing_firewall = which == 'fw' and skill.used
    if not skill.use(self, target0, target1, swap):
      return False

    if removing_firewall:
      self.message = f'{self.player.name} Removed: fw at {target0}'
    elif which == 'rv':
      self.message = f'{self.player.name} Used: rv'
    else:
      if which == 'za':
        targets = skill.log[-1].move.row_col_label
      else:
        targets = str(target0) if target1 is None else f'{target0} and {target1}'
      self.message = f'{self.player.name} Used: {which} in {targets}'
    self.gamelog[self.turn] = which
    self.revealed_skills[self.player.color].add(which)
    if not self._replaying_redo:
      self._redo_stack.clear()
    self._action_history.append({
      'turn': self.turn,
      'color': self.player.color,
      'type': 'skill',
      'skill': which,
      'target0': [target0[0], target0[1]],
      'target1': None if target1 is None else [target1[0], target1[1]],
      'swap': swap,
    })
    self.next_player()
    return True

  @property
  def action_history(self) -> list[dict]:
    """Return a copy of the exact action sequence applied so far."""
    return [dict(action) for action in self._action_history]

  def is_skill_legal(self, which, target0, target1=None, swap=None) -> bool:
    """Check a skill action without changing game state."""
    if not isinstance(which, str):
      return False
    if not self._valid_position(target0):
      return False
    if target1 is not None and not self._valid_position(target1):
      return False

    skill = self.player.skills.get(which)
    if skill is None:
      return False
    target0 = tuple(target0)
    target1 = None if target1 is None else tuple(target1)
    return skill.is_legal(self, target0, target1, swap)

  def _valid_position(self, position) -> bool:
    if (not isinstance(position, (tuple, list)) or len(position) != 2 or
        not all(type(value) is int for value in position)):
      return False
    return self.board.on_board(*position)

  # other method
  def legal_moves(self) -> list[Move]:
    """Return all legal moves for the current player without mutating state."""
    moves = []
    for row in self.board.squares:
      for square in row:
        if square.has_ally_piece(self.player.color):
          moves.extend(self.board.legal_moves_from((square.row, square.col)))
    return moves

  def legal_moves_from(self, start: tuple[int, int]) -> list[Move]:
    """Return moves from a square if it contains the current player's piece."""
    if (not isinstance(start, (tuple, list)) or len(start) != 2 or
        not all(type(value) is int for value in start)):
      return []
    row, col = start
    if not self.board.on_board(row, col):
      return []
    square = self.board.squares[row][col]
    if not square.has_ally_piece(self.player.color):
      return []
    return self.board.legal_moves_from((row, col))

  def observe(self, color: str):
    """Return an isolated game view with hidden enemy pieces masked.

    The rules engine keeps the real piece kinds so captures and scoring remain
    correct.  An AI should receive this view instead of reading those private
    kinds directly.  The returned game is a deep copy, so searches can mutate
    it without changing the live game or its action history.
    """
    if color not in ('yellow', 'blue'):
      raise ValueError('Observation color must be yellow or blue')

    observed = deepcopy(self)
    for row in observed.board.squares:
      for square in row:
        piece = square.piece
        if (piece is not None and piece.color != color and
            not piece.checked):
          square.piece = self._hidden_piece(piece)

    for player in observed.players:
      player.serverStack = [
        (piece if piece.color == color or piece.checked
         else self._hidden_piece(piece))
        for piece in player.serverStack
      ]

    # Search only needs history created on the observation copy. Old move and
    # skill undo snapshots can retain the real kinds of now-hidden pieces.
    observed.gamelog = {}
    observed._move_history = []
    observed._action_history = []
    observed._redo_stack = []
    observer = observed.Yellow if color == 'yellow' else observed.Blue
    for player in observed.players:
      for skill in player.skills.values():
        skill.log.clear()
      if player.color != color:
        player.pieceInit = None
        player.link_enter = sum(
          piece.checked and piece.name == 'link'
          for piece in observer.serverStack
        )
        player.virus_enter = sum(
          piece.checked and piece.name == 'virus'
          for piece in observer.serverStack
        )
        if observed.ruleset.name == 'modern':
          revealed = observed.revealed_skills[player.color]
          player.skills = {
            name: skill for name, skill in player.skills.items()
            if name in revealed or skill.used
          }
          player.selected_skills = tuple(player.skills)
    for row in observed.board.squares:
      for square in row:
        if square.rv is not None and square.rv.color != color:
          square.rv = None

    return observed

  @staticmethod
  def _hidden_piece(piece):
    """Keep public status flags while removing a piece's private kind."""
    return Unknown(piece.color, lb=piece.lb, checked=piece.checked,
                   sb=piece.sb, sb_captured=piece.sb_captured,
                   rv_unlocked=piece.rv_unlocked)

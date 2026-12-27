"""Human input handling for a live game."""

from ..core.const import ROWS
from ..core.move import Move
from .skill_slots import skill_slots


class HumanInput:
  def __init__(self, game):
    self.game = game

  def handle_click(self, pos, view):
    game = self.game
    if game.gameOver or not game.player.isHuman or game.moveMade or game.skillUsed:
      return
    clicker = game.clicker
    clicker.updateMouse(pos)
    screen_row, col = clicker.getRowCol()
    row = (clicker.convertBlueRow(screen_row)
           if view == 'blue' and 0 <= screen_row < ROWS else screen_row)
    if self._handle_skill_click((row, col), (screen_row, col)):
      return
    self._handle_piece_click(row, col)

  def _cancel_skill(self):
    game = self.game
    game.message = f'{game.player.name} cancel to use {game.whichSkill}'
    game.whichSkill = None
    game.useSkill = False
    game.displayOption = False
    game.clicker.claerPlayerClicks()

  def _handle_skill_click(self, board_pos, screen_pos):
    game = self.game
    clicker = game.clicker
    row, col = board_pos
    if col > 7 and game.useSkill and not game.skillUsed:
      self._cancel_skill()
      return True

    if col == 9 and not game.moveMade and not game.useSkill:
      clicker.claerPlayerClicks()
      if clicker.selected_piece:
        clicker.unselectPiece()
      game.whichSkill = skill_slots(game.player).get(row)
      game.useSkill = game.whichSkill is not None
      if game.useSkill:
        game.message = {
          'lb': 'Select a ally piece to use LineBoost',
          'fw': 'Select a square to use FireWall',
          'vc': 'Select a enemy piece to check',
          '404': 'Select 2 ally pieces to swap',
          'rv': 'Select an ally piece to place Rabbit Virus',
          'sb': 'Select a piece with LB to use Sand Box',
          'za': 'Select your piece, then a forward destination (1-3 squares)',
        }[game.whichSkill]
      return True

    if not game.useSkill or game.moveMade:
      return False
    if not game.board.on_board(row, col):
      return True

    clicker.savePlayerClicks(row, col)
    if game.whichSkill not in ('404', 'za'):
      game.skillUsed = game.apply_skill(game.whichSkill, board_pos)
      clicker.claerPlayerClicks()
      if not game.skillUsed:
        self._cancel_skill()
      return True

    clicks = clicker.playerClicks
    if game.whichSkill == 'za':
      if len(clicks) == 1:
        if not game.board.squares[row][col].has_ally_piece(game.player.color):
          self._cancel_skill()
        return True
      game.skillUsed = game.apply_skill('za', clicks[0], clicks[1])
      clicker.claerPlayerClicks()
      if not game.skillUsed:
        self._cancel_skill()
      return True
    if len(clicks) == 1:
      return True
    if len(clicks) == 2:
      first, second = clicks
      if (first != second and
          all(game.board.squares[r][c].has_ally_piece(game.player.color)
              for r, c in (first, second))):
        game.displayOption = True
      else:
        self._cancel_skill()
      return True

    if len(clicks) == 3:
      screen_row, screen_col = screen_pos
      if screen_row != 5 or screen_col not in (3, 4):
        self._cancel_skill()
        return True
      game.displayOption = False
      game.skillUsed = game.apply_skill('404', clicks[0], clicks[1], screen_col == 3)
      clicker.claerPlayerClicks()
      if not game.skillUsed:
        self._cancel_skill()
      return True

    self._cancel_skill()
    return True

  def _handle_piece_click(self, row, col):
    game = self.game
    board = game.board
    clicker = game.clicker
    if game.useSkill or game.skillUsed or not board.on_board(row, col):
      return
    square = board.squares[row][col]

    if clicker.selected_piece:
      piece = clicker.piece
      start = (clicker.initial_row, clicker.initial_col)
      if square.has_ally_piece(game.player.color):
        clicker.unselectPiece()
        if (row, col) != start:
          clicker.saveInitial(row, col)
          clicker.selectPiece(
            square.piece, game.legal_moves_from((row, col)))
        return

      move = Move(start, (row, col))
      if game.apply_move(move):
        game.move = game.gamelog[game.turn - 1]
        game.move_piece = piece
        game.animate = True
        game.moveMade = True
      clicker.unselectPiece()
      return

    if square.has_ally_piece(game.player.color):
      clicker.saveInitial(row, col)
      clicker.selectPiece(square.piece, game.legal_moves_from((row, col)))

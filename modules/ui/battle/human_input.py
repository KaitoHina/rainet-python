"""Human input handling for a live game."""

from ...core.const import ROWS
from ...core.move import Move
from .skill_slots import skill_slots
from .swap_prompt import swap_choice_at


class HumanInput:
  def __init__(self, game):
    self.game = game

  def handle_click(self, pos, view, control_color=None):
    game = self.game
    if (game.gameOver or game.moveMade or game.skillUsed or
        (control_color is None and not game.player.isHuman) or
        (control_color is not None and game.player.color != control_color)):
      return
    clicker = game.clicker
    clicker.updateMouse(pos)
    screen_row, col = clicker.getRowCol()
    row = (clicker.convertBlueRow(screen_row)
           if view in ('blue', 'god_blue') and 0 <= screen_row < ROWS
           else screen_row)
    if self._handle_skill_click((row, col)):
      return
    self._handle_piece_click(row, col)

  def _cancel_skill(self):
    game = self.game
    game.message = f'{game.player.name} cancel to use {game.whichSkill}'
    game.whichSkill = None
    game.useSkill = False
    game.displayOption = False
    game.clicker.clearPlayerClicks()

  def _handle_skill_click(self, board_pos):
    game = self.game
    clicker = game.clicker
    row, col = board_pos
    if game.displayOption:
      choice = swap_choice_at((clicker.mouseX, clicker.mouseY))
      if choice == 'cancel':
        self._cancel_skill()
      elif choice in ('yes', 'no'):
        game.displayOption = False
        game.skillUsed = game.apply_skill(
          '404', *clicker.playerClicks[:2], choice == 'yes')
        clicker.clearPlayerClicks()
        if not game.skillUsed:
          self._cancel_skill()
      return True
    if col > 7 and game.useSkill and not game.skillUsed:
      self._cancel_skill()
      return True

    if col == 9 and not game.moveMade and not game.useSkill:
      clicker.clearPlayerClicks()
      if clicker.selected_piece:
        clicker.unselectPiece()
      chosen = skill_slots(game.player).get(row)
      skill = game.player.skills.get(chosen) if chosen is not None else None
      if skill is None or (skill.used and chosen not in ('lb', 'fw')):
        return True
      game.whichSkill = chosen
      game.useSkill = True
      game.message = {
        'lb': 'Select a ally piece to use LineBoost',
        'fw': ('Click the red FireWall square to remove it'
               if game.player.skills['fw'].used else
               'Select a square to use FireWall'),
        'vc': 'Select a enemy piece to check',
        '404': 'Select 2 ally pieces to swap',
        'rv': 'Select an ally piece to place Rabbit Virus',
        'sb': 'Select a piece with LB to use Sand Box',
        'za': 'Select your piece to rush forward up to 3 squares',
      }[game.whichSkill]
      return True

    if not game.useSkill or game.moveMade:
      return False
    if not game.board.on_board(row, col):
      return True

    clicker.savePlayerClicks(row, col)
    if game.whichSkill != '404':
      game.skillUsed = game.apply_skill(game.whichSkill, board_pos)
      clicker.clearPlayerClicks()
      if not game.skillUsed:
        self._cancel_skill()
      elif game.whichSkill == 'za':
        game.animate = True
      return True

    clicks = clicker.playerClicks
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

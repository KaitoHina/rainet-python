"""Pygame presentation for the headless game model."""

import os
import pygame as py

from ..core.const import *
from ..core.game import Game
from ..core.piece import Unknown
from .clicker import Clicker
from .skill_slots import skill_slots


class RenderGame(Game):
  """Add drawing and animation to the rules-only Game class."""

  def __init__(self, yellow, blue, view='god', cheat=False):
    super().__init__(yellow, blue)
    self.view = view
    self.clicker = Clicker()
    self.animate = False
    self.displayOption = False
    self.move = None
    self.move_piece = None
    self.moveMade = False
    self.whichSkill = None
    self.useSkill = False
    self.skillUsed = False
    self.undoSkill = False

  def reset(self, yellow, blue):
    yellow.reset()
    blue.reset()
    self.__init__(yellow, blue, self.view)

  def loadImages(self):
    IMAGES['BG'] = py.transform.scale(py.image.load("assets/images/BG.png"), (750, HEIGHT))
    IMAGES['b_board'] = py.image.load("assets/images/b_board.png")
    IMAGES['y_board'] = py.image.load("assets/images/y_board.png")
    # top
    IMAGES['b_top'] = py.image.load("assets/images/b_top.png")
    IMAGES['y_top'] = py.image.load("assets/images/y_top.png")
    # bottom
    IMAGES['b_bottom'] = py.image.load("assets/images/b_bottom.png")
    IMAGES['y_bottom'] = py.image.load("assets/images/y_bottom.png")

    # skills
    IMAGES['LB'] = py.transform.scale(py.image.load('assets/images/' + 'LB' + '.png'), (52, 52))
    IMAGES['shield'] = py.transform.scale(py.image.load('assets/images/' + 'shield' + '.png'), (80, 88))
    IMAGES['checked'] = py.transform.scale(py.image.load('assets/images/' + 'checked' + '.png'), (52, 56))
    # IMAGES['target'] = py.transform.scale(py.image.load('assets/images/' + 'target' + '.png'), (56, 56))
    IMAGES['LB'].convert()
    IMAGES['LB'].set_alpha(170)
    IMAGES['checked'].convert()
    IMAGES['checked'].set_alpha(150)

    # init skills' image
    for player in self.players:
      for skill in player.selected_skills:
        key = player.color + '_' + skill
        if key in IMAGES:
          continue
        path = f'assets/images/{key}.png'
        if os.path.exists(path):
          IMAGES[key] = py.transform.scale(py.image.load(path),
                                           (PIECE_SIZE, PIECE_SIZE))
        else:
          icon = py.Surface((PIECE_SIZE, PIECE_SIZE), py.SRCALPHA)
          icon.fill((246, 218, 118) if player.color == 'yellow'
                    else (117, 189, 249))
          label = py.font.SysFont('Arial', 26, bold=True).render(
            skill.upper(), True, (20, 27, 38))
          icon.blit(label, label.get_rect(center=icon.get_rect().center))
          IMAGES[key] = icon

  def drawText(self, surface, text:str):
    font = py.font.SysFont("font/SoukouMincho.ttf", 40, False, False)
    # font = py.font.SysFont("arial", 40, False, False)
    textObject = font.render(text, 0, py.Color('white'))
    textLocation = py.Rect(0, 0, WIDTH, 70).move(WIDTH/2 - textObject.get_width()/2, 70/2 - textObject.get_height()/2)
    surface.blit(textObject, textLocation)

  def DrawGameState(self, surface, exceptPiece:object=None, Srow=None, Scol=None):
    self.drawBoard(surface)
    self.drawGameInfo(surface, self.Yellow, self.Blue)
    self.drawSquare(surface, exceptPiece, Srow, Scol)
    self.drawSkills(surface, self.Yellow, self.Blue)
    self.showMoves(surface)

  def drawBoard(self, surface):
    surface.blit(IMAGES['BG'], (0, 0))
    if self.view == 'god'or self.view == 'yellow':
      surface.blit(IMAGES['y_top'], (0, 0))
      surface.blit(IMAGES['y_board'], (0, 72))
      surface.blit(IMAGES['y_bottom'], (0, 817))
    elif self.view == 'blue':
      surface.blit(IMAGES['b_top'], (0, 0))
      surface.blit(IMAGES['b_board'], (0, 71))
      surface.blit(IMAGES['b_bottom'], (0, 817))

  def drawGameInfo(self, surface, Yellow:object, Blue:object):
    if self.view == 'god' or self.view == 'yellow':
      # name
      font = py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'), 45, True, False)

      text = 'yellow' if Yellow.name is None else Yellow.name
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(20, 837, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

      text = 'blue' if Blue.name is None else Blue.name
      blueInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(450, 837, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

      # score
      font = py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'), 40, True, False)

      text = 'link: ' + str(Yellow.link_eat)
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(190, 825, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

      text = 'virus: ' + str(Yellow.virus_eat)
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(190, 855, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

      text = 'link: ' + str(Blue.link_eat)
      blueInfo = font.render(text, 0, py.Color('black'))
      textLocation = py.Rect(340, 825, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

      text = 'virus: ' + str(Blue.virus_eat)
      blueInfo = font.render(text, 0, py.Color('black'))
      textLocation = py.Rect(340, 855, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

    elif self.view == 'blue':
      # name
      font = py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'), 45, True, False)

      text = 'blue' if Blue.name is None else Blue.name
      blueInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(10, 837, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

      text = 'yellow' if Yellow.name is None else Yellow.name
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(450, 837, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

      # score
      font = py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'), 40, True, False)

      text = 'link: ' + str(Blue.link_eat)
      blueInfo = font.render(text, 0, py.Color('black'))
      textLocation = py.Rect(190, 825, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

      text = 'virus: ' + str(Blue.virus_eat)
      blueInfo = font.render(text, 0, py.Color('black'))
      textLocation = py.Rect(190, 855, WIDTH/5, 70)
      surface.blit(blueInfo, textLocation)

      text = 'link: ' + str(Yellow.link_eat)
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(340, 825, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

      text = 'virus: ' + str(Yellow.virus_eat)
      yellowInfo = font.render(text, 1, py.Color('black'))
      textLocation = py.Rect(340, 855, WIDTH/5, 70)
      surface.blit(yellowInfo, textLocation)

  def drawPiece(self, surface, row, col, piece, drawStatus=False):
    if self.view == 'god' or piece.checked or piece.color == self.view:
      texture = piece.texture
    else:
      texture = Unknown(piece.color).texture
    if texture not in IMAGES:
      IMAGES[texture] = py.image.load(texture)
    img = IMAGES[texture]

    img_center = 28+col*SQ_SIZE + SQ_SIZE//2, 95+row*SQ_SIZE + SQ_SIZE//2
    piece.texture_rect = img.get_rect(center=img_center)
    surface.blit(img, piece.texture_rect)

    if drawStatus:
      if piece.lb:
        surface.blit(IMAGES['LB'], (38+col*SQ_SIZE, 103.5+row*SQ_SIZE))
      if piece.sb:
        label = py.font.SysFont('Arial', 19, bold=True).render(
          'SB', True, (255, 190, 40))
        surface.blit(label, (42+col*SQ_SIZE, 109+row*SQ_SIZE))
      if piece.checked:
        surface.blit(IMAGES['checked'], (38+col*SQ_SIZE, 103.5+row*SQ_SIZE))

  def drawFW(self, surface, row, col, fw):
    if fw.texture not in IMAGES:
      IMAGES[fw.texture] = py.image.load(fw.texture)
    surface.blit(IMAGES[fw.texture], (32.5+col*SQ_SIZE, 100+row*SQ_SIZE))
    surface.blit(IMAGES['shield'], (23+col*SQ_SIZE, 86+row*SQ_SIZE))

  def drawSquare(self, surface, exceptPiece: object=None, Srow=None, Scol=None):
    if self.view == 'god' or self.view == 'yellow':
      board = self.board.squares
      bServerRow = YSERVERROL
      yServerRow = BSERVERROL
    elif self.view == 'blue':
      board = list(reversed(self.board.squares))
      bServerRow = BSERVERROL
      yServerRow = YSERVERROL

    # draw yellow pieces in blue server
    if len(self.Blue.serverStack) != 0:
      for y in range(len(self.Blue.serverStack)):
        piece = self.Blue.serverStack[y]
        if piece is not exceptPiece:
          self.drawPiece(surface, bServerRow, y, piece)

    # draw blue pieces in yellow server
    if len(self.Yellow.serverStack) != 0:
      for b in range(len(self.Yellow.serverStack)):
        piece = self.Yellow.serverStack[b]
        if piece is not exceptPiece:
          self.drawPiece(surface, yServerRow, b, piece)

    # draw board
    for row in range(ROWS):
      for col in range(COLS):
        square = board[row][col]
        if (square.rv is not None and
            (self.view == 'god' or square.rv.color == self.view)):
          marker = py.font.SysFont('Arial', 18, bold=True).render(
            'RV', True, (238, 65, 92))
          surface.blit(marker, (37+col*SQ_SIZE, 101+row*SQ_SIZE))
        # draw fire wall
        if board[row][col].has_fw():
          fw = board[row][col].fw
          self.drawFW(surface, row, col, fw)

        # draw piece
        if board[row][col].has_piece():
          piece = board[row][col].piece
          if piece is not exceptPiece:
            self.drawPiece(surface, row, col, piece, drawStatus=True)

    if exceptPiece is not None:
      self.drawPiece(surface, Srow, Scol, exceptPiece, drawStatus=True)

  def setSkillAlpha(self):
    for player in self.players:
      for name, skill in player.skills.items():
        IMAGES[player.color + '_' + name].set_alpha(
          100 if skill.used else 255)

  def drawSkills(self, surface, Yellow:object, Blue:object):
    self.setSkillAlpha()
    for player in (Yellow, Blue):
      for board_row, name in skill_slots(player).items():
        screen_row = 9 - board_row if self.view == 'blue' else board_row
        surface.blit(IMAGES[player.color + '_' + name],
                     (38+9*SQ_SIZE, 103.5+screen_row*SQ_SIZE))

  def showMoves(self, surface):
    '''
    show valid moves of a piece when it's clicked
    '''
    if self.clicker.selected_piece:
      r = self.clicker.initial_row
      c = self.clicker.initial_col

      s = py.Surface((PIECE_SIZE, PIECE_SIZE))
      s.set_alpha(100)  # transperancy value -> 0 transparent; 255 opaque
      s.fill(py.Color('white'))
      # loop all valid moves
      for move in self.clicker.legal_moves:
        if move.start == (r, c):
          if self.view == 'blue': row = self.clicker.convertBlueRow(move.end_row)
          else: row = move.end_row
          surface.blit(s, (32.5+move.end_col*SQ_SIZE, 98+row*SQ_SIZE))

    if self.displayOption:
      font = py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'), 45, True, False)

      text = 'swap?'
      blueInfo = font.render(text, 1, py.Color('black'))
      surface.blit(blueInfo, (32.5+3.2*SQ_SIZE, 98+4*SQ_SIZE))

      text = 'Yes'
      blueInfo = font.render(text, 1, py.Color('black'))
      surface.blit(blueInfo, (32.5+3*SQ_SIZE, 98+5*SQ_SIZE))


      text = 'No'
      blueInfo = font.render(text, 1, py.Color('black'))
      surface.blit(blueInfo, (32.5+4*SQ_SIZE, 98+5*SQ_SIZE))

  def animateMove(self, surface, move, piece):

    if self.view == 'blue': dR = BROW[move.end_row] - BROW[move.start_row]
    else: dR = move.end_row - move.start_row
    dC = move.end_col - move.start_col

    framesPerSquare = 5 # frames to move one squares
    frameCount = (abs(dR) + abs(dC)) * framesPerSquare

    for frame in range(frameCount + 1):
      if self.view == 'blue':
        r, c = (BROW[move.start_row] + dR * frame/frameCount, move.start_col + dC * frame/frameCount)
      else: r, c = (move.start_row + dR * frame/frameCount, move.start_col + dC * frame/frameCount)

      # draw piece
      self.DrawGameState(surface, piece, r, c)

      py.display.flip()
      py.time.Clock().tick(60)

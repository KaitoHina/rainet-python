"""Pygame presentation for the headless game model."""

import os
import math
from copy import copy
import pygame as py

from ..core.const import *
from ..core.game import Game
from ..core.piece import Unknown
from .battle.clicker import Clicker
from .battle.battle_controls import BattleControls
from .battle.skill_slots import skill_slots
from .skill_art import skill_art_path
from .battle.swap_prompt import draw_swap_prompt
from .text import name_font, score_name_font
from .i18n import format_template, game_message, tr
from .viewport import LETTERBOX_COLOR, present


SCORE_NAME_CENTER_Y = 851
SCORE_ROW_CENTERS = (838, 864)
REUSABLE_SKILLS = ('lb', 'fw')
BOTTOM_BAR_Y = 817
BOTTOM_BAR_SIZE = (615, 70)
TURN_BORDER_WIDTH = 5
TURN_BORDER_RADIUS = 8
TURN_BORDER_COLOR = (242, 98, 104, 220)


def _rounded_polygon(points, radius=TURN_BORDER_RADIUS, segments=4):
  """Round every corner of a convex polygon with quadratic Bezier arcs."""
  rounded = []
  count = len(points)
  for index, corner in enumerate(points):
    prev_pt = points[(index - 1) % count]
    next_pt = points[(index + 1) % count]
    v1 = (prev_pt[0] - corner[0], prev_pt[1] - corner[1])
    v2 = (next_pt[0] - corner[0], next_pt[1] - corner[1])
    len1 = math.hypot(*v1)
    len2 = math.hypot(*v2)
    r = min(radius, len1 * 0.4, len2 * 0.4)
    start = (corner[0] + v1[0] / len1 * r, corner[1] + v1[1] / len1 * r)
    end = (corner[0] + v2[0] / len2 * r, corner[1] + v2[1] / len2 * r)
    for step in range(segments + 1):
      t = step / segments
      omt = 1 - t
      x = omt * omt * start[0] + 2 * omt * t * corner[0] + t * t * end[0]
      y = omt * omt * start[1] + 2 * omt * t * corner[1] + t * t * end[1]
      rounded.append((round(x), round(y)))
  return tuple(rounded)


LEFT_TURN_POLYGON = _rounded_polygon(((4, 4), (281, 4), (329, 64), (4, 64)))
RIGHT_TURN_POLYGON = _rounded_polygon(((288, 4), (610, 4), (610, 64), (336, 64)))


def _draw_score_name(surface, name, x, center_y, max_width):
  """Center visible name glyphs vertically inside the score bar."""
  text = str(name)
  for size in range(45, 9, -1):
    font = score_name_font(size)
    if font.size(text)[0] <= max_width:
      break
  image = font.render(text, True, py.Color('black'))
  ink = image.get_bounding_rect()
  return surface.blit(image, (x, center_y - ink.centery))


class RenderGame(Game):
  """Add drawing and animation to the rules-only Game class."""

  def __init__(self, yellow, blue, view='god', cheat=False, language='en'):
    super().__init__(yellow, blue)
    self.view = view
    self.language = language
    self.clicker = Clicker()
    self.controls = BattleControls()
    self.animate = False
    self.displayOption = False
    self.move = None
    self.move_piece = None
    self.moveMade = False
    self.whichSkill = None
    self.useSkill = False
    self.skillUsed = False
    self.undoSkill = False
    self.skill_404_animation = None

  def reset(self, yellow, blue):
    yellow.reset()
    blue.reset()
    self.__init__(yellow, blue, self.view, language=self.language)

  def apply_skill(self, which, target0, target1=None, swap=None):
    animation = None
    if (which == '404' and type(swap) is bool and target1 is not None and
        self._valid_position(target0) and self._valid_position(target1)):
      target0, target1 = tuple(target0), tuple(target1)
      first_piece = self.board.squares[target0[0]][target0[1]].piece
      second_piece = self.board.squares[target1[0]][target1[1]].piece
      animation = (target0, target1,
                   first_piece, second_piece, swap,
                   copy(first_piece), copy(second_piece))
    if not super().apply_skill(which, target0, target1, swap):
      return False
    if animation is not None:
      self.skill_404_animation = animation
      self.animate = True
    return True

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
    for color, prefix in (('yellow', 'G'), ('blue', 'B')):
      IMAGES[color + '_skill_back'] = py.transform.scale(
        py.image.load(f'assets/reference_apk/{prefix}unknown.png').convert_alpha(),
        (PIECE_SIZE, PIECE_SIZE))
    for state, filename in (('locked', 'sandboxLock'),
                            ('unlocked', 'sandboxUnlock2')):
      IMAGES['sandbox_' + state] = py.transform.scale(
        py.image.load(f'assets/reference_apk/{filename}.png').convert_alpha(),
        (36, 45))
      IMAGES['sandbox_' + state].set_alpha(140)
    IMAGES['za_particle'] = py.image.load(
      'assets/reference_apk/particle_zda.png').convert_alpha()
    IMAGES['rv_marker'] = py.transform.smoothscale(
      py.image.load('assets/reference_apk/RandomValication-2.png').convert_alpha(),
      (20, 28))
    IMAGES['rv_frame'] = py.transform.smoothscale(
      py.image.load('assets/reference_apk/RandomValication-3.png').convert_alpha(),
      (68, 68))

    # init skills' image
    for player in self.players:
      for skill in player.selected_skills:
        key = player.color + '_' + skill
        if key in IMAGES:
          continue
        path = skill_art_path(player.color, skill)
        if os.path.exists(path):
          IMAGES[key] = py.transform.scale(py.image.load(path),
                                           (PIECE_SIZE, PIECE_SIZE))
        else:
          IMAGES[key] = self._make_skill_icon(player.color, skill)

  @staticmethod
  def _make_skill_icon(color, skill):
    """Draw modern skill cards when the original art has no matching image."""
    icon = py.Surface((PIECE_SIZE, PIECE_SIZE), py.SRCALPHA)
    accent = (255, 208, 79) if color == 'yellow' else (113, 204, 255)
    icon.fill((18, 40, 65))
    py.draw.rect(icon, accent, icon.get_rect().inflate(-3, -3), 2,
                 border_radius=7)
    if skill == 'za':
      py.draw.polygon(icon, accent,
                      ((34, 7), (18, 32), (30, 32), (23, 49),
                       (47, 22), (34, 22)))
    elif skill == 'sb':
      py.draw.rect(icon, accent, (16, 14, 31, 29), 3,
                   border_radius=3)
      for x, y in ((23, 24), (36, 20), (30, 33), (41, 34)):
        py.draw.circle(icon, accent, (x, y), 2)
    elif skill == 'rv':
      py.draw.circle(icon, accent, (31, 31), 15, 3)
      py.draw.line(icon, accent, (22, 20), (19, 8), 4)
      py.draw.line(icon, accent, (39, 20), (43, 8), 4)
      py.draw.circle(icon, accent, (26, 30), 2)
      py.draw.circle(icon, accent, (36, 30), 2)
    label = py.font.Font(None, 16).render(skill.upper(), True, accent)
    icon.blit(label, label.get_rect(center=(31, 53)))
    return icon

  def drawText(self, surface, text:str):
    # The board already draws its original top artwork behind this text.
    board_width = min(WIDTH, surface.get_width())
    if not text:
      text = format_template(self.language, 'turn_line',
                             turn=tr(self.language, 'Turn'),
                             number=self.turn, name=self.player.name)
    else:
      text = game_message(self.language, text)
    size = 28
    text_width = max(1, board_width - 44)
    while size > 16:
      font = name_font(size)
      if font.size(text)[0] <= text_width:
        break
      size -= 2
    font = name_font(size)
    if font.size(text)[0] > text_width:
      while text and font.size(text + '...')[0] > text_width:
        text = text[:-1]
      text += '...' if text else ''
    rendered = font.render(text, True, (248, 247, 237))
    surface.blit(rendered, rendered.get_rect(center=(board_width // 2, 37)))

  def DrawGameState(self, surface, exceptPiece:object=None, Srow=None,
                    Scol=None, exceptPieces=()):
    self.drawBoard(surface)
    self.drawGameInfo(surface, self.Yellow, self.Blue)
    self.drawSquare(surface, exceptPiece, Srow, Scol, exceptPieces)
    if self.controls.skills_expanded:
      self.drawSkills(surface, self.Yellow, self.Blue)
    self.showMoves(surface)
    self.controls.draw(surface, cheat=is_cheat_view(self.view), view=self.view,
                       language=self.language)

  def drawBoard(self, surface):
    surface.blit(IMAGES['BG'], (0, 0))
    surface.fill(LETTERBOX_COLOR, (WIDTH, 0, surface.get_width() - WIDTH,
                                   surface.get_height()))
    if not is_blue_view(self.view):
      surface.blit(IMAGES['y_top'], (0, 0))
      surface.blit(IMAGES['y_board'], (0, 72))
      surface.blit(IMAGES['y_bottom'], (0, 817))
    else:
      surface.blit(IMAGES['b_top'], (0, 0))
      surface.blit(IMAGES['b_board'], (0, 71))
      surface.blit(IMAGES['b_bottom'], (0, 817))

  def drawGameInfo(self, surface, Yellow:object, Blue:object):
    left, right = ((Blue, Yellow) if is_blue_view(self.view)
                   else (Yellow, Blue))
    if not self.gameOver:
      self._draw_turn_border(surface, self.player is left)
    side = perspective_color(self.view)
    _draw_score_name(surface, left.name or left.color,
                     14 if side == 'blue' else 20,
                     SCORE_NAME_CENTER_Y,
                     166 if side == 'blue' else 162)
    _draw_score_name(surface, right.name or right.color,
                     450, SCORE_NAME_CENTER_Y, 152)
    font = (name_font(21) if self.language != 'en' else
            py.font.SysFont(os.path.join('assets/font/SoukouMincho.ttf'),
                            34, True, False))
    for player, x in ((left, 190), (right, 344)):
      for (label, count), center_y in zip(
        (('Link', player.link_eat), ('Virus', player.virus_eat)),
        SCORE_ROW_CENTERS,
      ):
        shown_label = tr(self.language, label) if self.language != 'en' else label.lower()
        image = font.render(format_template(self.language, 'score_row',
                                            label=shown_label, count=count),
                            True, py.Color('black'))
        ink = image.get_bounding_rect()
        surface.blit(image, (x, center_y - ink.centery))

  @staticmethod
  def _draw_turn_border(surface, active_left: bool):
    """Draw a steady soft-red rounded border around the active player's bar."""
    overlay = py.Surface(BOTTOM_BAR_SIZE, py.SRCALPHA)
    polygon = LEFT_TURN_POLYGON if active_left else RIGHT_TURN_POLYGON
    py.draw.polygon(overlay, TURN_BORDER_COLOR, polygon, TURN_BORDER_WIDTH)
    surface.blit(overlay, (0, BOTTOM_BAR_Y))

  def drawPiece(self, surface, row, col, piece, drawStatus=False):
    if is_cheat_view(self.view) or piece.checked or piece.color == perspective_color(self.view):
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
      if piece.sb or piece.rv_unlocked:
        lock = IMAGES['sandbox_unlocked' if piece.rv_unlocked
                      else 'sandbox_locked']
        surface.blit(lock, lock.get_rect(center=img_center))
      if piece.checked:
        surface.blit(IMAGES['checked'], (38+col*SQ_SIZE, 103.5+row*SQ_SIZE))

  def drawFW(self, surface, row, col, fw):
    if fw.texture not in IMAGES:
      IMAGES[fw.texture] = py.image.load(fw.texture)
    surface.blit(IMAGES[fw.texture], (32.5+col*SQ_SIZE, 100+row*SQ_SIZE))
    surface.blit(IMAGES['shield'], (23+col*SQ_SIZE, 86+row*SQ_SIZE))

  def drawSquare(self, surface, exceptPiece: object=None, Srow=None,
                 Scol=None, exceptPieces=()):
    if not is_blue_view(self.view):
      board = self.board.squares
      bServerRow = YSERVERROL
      yServerRow = BSERVERROL
    else:
      board = list(reversed(self.board.squares))
      bServerRow = BSERVERROL
      yServerRow = YSERVERROL

    # draw yellow pieces in blue server
    if len(self.Blue.serverStack) != 0:
      for y in range(len(self.Blue.serverStack)):
        piece = self.Blue.serverStack[y]
        if not self._is_excluded_piece(piece, exceptPiece, exceptPieces):
          self.drawPiece(surface, bServerRow, y, piece)

    # draw blue pieces in yellow server
    if len(self.Yellow.serverStack) != 0:
      for b in range(len(self.Yellow.serverStack)):
        piece = self.Yellow.serverStack[b]
        if not self._is_excluded_piece(piece, exceptPiece, exceptPieces):
          self.drawPiece(surface, yServerRow, b, piece)

    # Draw RV rabbit-head markers beneath board pieces so they never cover pieces.
    self._draw_rv_markers(surface, ('rv_marker',))

    # draw board
    for row in range(ROWS):
      for col in range(COLS):
        square = board[row][col]
        # draw fire wall
        if board[row][col].has_fw():
          fw = board[row][col].fw
          self.drawFW(surface, row, col, fw)

        # draw piece
        if board[row][col].has_piece():
          piece = board[row][col].piece
          if not self._is_excluded_piece(piece, exceptPiece, exceptPieces):
            self.drawPiece(surface, row, col, piece, drawStatus=True)

    # Only the RV border frame renders above pieces.
    self._draw_rv_markers(surface, ('rv_frame',))

    if exceptPiece is not None:
      self.drawPiece(surface, Srow, Scol, exceptPiece, drawStatus=True)

  def _draw_rv_markers(self, surface, keys=('rv_frame', 'rv_marker')):
    for color, candidates in self.board.rv_candidates.items():
      for board_row, col in candidates:
        square = self.board.squares[board_row][col]
        screen_row = 9 - board_row if is_blue_view(self.view) else board_row
        actual = square.rv is not None and square.rv.color == color
        alpha = (210 if actual else 65) if (is_cheat_view(self.view) or
                                             perspective_color(self.view) == color) else 191
        center = (28 + col * SQ_SIZE + SQ_SIZE // 2,
                  95 + screen_row * SQ_SIZE + SQ_SIZE // 2)
        for key in keys:
          marker = IMAGES[key].copy()
          marker.set_alpha(alpha)
          surface.blit(marker, marker.get_rect(center=center))

  @staticmethod
  def _is_excluded_piece(piece, except_piece, except_pieces):
    return (piece is except_piece or
            any(piece is excluded for excluded in except_pieces))

  def setSkillAlpha(self):
    for player in self.players:
      for name, skill in player.skills.items():
        IMAGES[player.color + '_' + name].set_alpha(
          100 if skill.used else 255)

  def drawSkills(self, surface, Yellow:object, Blue:object):
    self.setSkillAlpha()
    for player in (Yellow, Blue):
      hidden = (self.ruleset.name == 'modern' and not is_cheat_view(self.view) and
                player.color != perspective_color(self.view))
      for board_row, name in skill_slots(player).items():
        screen_row = 9 - board_row if is_blue_view(self.view) else board_row
        x, y = 38+9*SQ_SIZE, 103+screen_row*SQ_SIZE
        if hidden and name not in self.revealed_skills[player.color]:
          surface.blit(IMAGES[player.color + '_skill_back'], (x, y))
          continue
        surface.blit(IMAGES[player.color + '_' + name],
                     (x, y))
        border = (235, 53, 65) if (player is self.player and
                                    self.useSkill and self.whichSkill == name) else None
        if border:
          py.draw.rect(surface, border, (x-3, y-3, PIECE_SIZE+6,
                                         PIECE_SIZE+6), 3,
                       border_radius=8)
        if player.skills[name].used and name not in REUSABLE_SKILLS:
          py.draw.line(surface, (39, 48, 62), (x+8, y+8),
                       (x+PIECE_SIZE-8, y+PIECE_SIZE-8), 3)
          py.draw.line(surface, (39, 48, 62), (x+PIECE_SIZE-8, y+8),
                       (x+8, y+PIECE_SIZE-8), 3)

  def showMoves(self, surface):
    '''
    show valid moves of a piece when it's clicked
    '''
    if self.clicker.selected_piece:
      r = self.clicker.initial_row
      c = self.clicker.initial_col
      screen_start = 9-r if is_blue_view(self.view) else r
      py.draw.rect(surface, (235, 53, 65),
                   (29+c*SQ_SIZE, 95+screen_start*SQ_SIZE, SQ_SIZE, SQ_SIZE),
                   3, border_radius=8)
      for move in self.clicker.legal_moves:
        if move.start == (r, c):
          row = 9-move.end_row if is_blue_view(self.view) else move.end_row
          center = (64+move.end_col*SQ_SIZE, 130+row*SQ_SIZE)
          occupied = self.board.squares[move.end_row][move.end_col].has_piece()
          color = (255, 112, 92) if occupied else (126, 236, 204)
          py.draw.circle(surface, color, center, 15, 3)
          py.draw.circle(surface, color, center, 5)

    if self.useSkill and self.whichSkill == '404':
      for row, col in self.clicker.playerClicks[:2]:
        screen_row = 9 - row if is_blue_view(self.view) else row
        rect = py.Rect(29 + col * SQ_SIZE, 95 + screen_row * SQ_SIZE,
                       SQ_SIZE, SQ_SIZE)
        shade = py.Surface((SQ_SIZE, SQ_SIZE), py.SRCALPHA)
        shade.fill((235, 53, 65, 58))
        surface.blit(shade, rect.topleft)
        py.draw.rect(surface, (235, 53, 65), rect, 4, border_radius=8)

    skill = self.player.skills.get(self.whichSkill) if self.useSkill else None
    if (self.whichSkill in ('lb', 'vc', 'sb', 'rv', 'za') or
        (self.whichSkill == 'fw' and skill is not None and skill.used)) and skill:
      for row in self.board.squares:
        for square in row:
          start = (square.row, square.col)
          if not self.is_skill_legal(self.whichSkill, start):
            continue
          screen_row = 9-square.row if is_blue_view(self.view) else square.row
          py.draw.rect(surface, (235, 53, 65),
                       (29+square.col*SQ_SIZE, 95+screen_row*SQ_SIZE,
                        SQ_SIZE, SQ_SIZE), 3, border_radius=8)

    if self.displayOption:
      draw_swap_prompt(surface, self.language)

  def animateMove(self, surface, move, piece, rush=False):
    start_row = BROW[move.start_row] if is_blue_view(self.view) else move.start_row
    end_row = BROW[move.end_row] if is_blue_view(self.view) else move.end_row
    dR = end_row - start_row
    dC = move.end_col - move.start_col
    frame_count = max(1, (abs(dR) + abs(dC)) * (5 if rush else 8))
    clock = py.time.Clock()
    for frame in range(frame_count + 1):
      t = frame / frame_count
      progress = t if rush else t*t*(3-2*t)
      r = start_row + dR * progress
      c = move.start_col + dC * progress
      self.DrawGameState(surface, piece, r, c)
      if rush:
        glow = py.Surface((750, HEIGHT), py.SRCALPHA)
        center = (int(64+c*SQ_SIZE), int(130+r*SQ_SIZE))
        particle = py.transform.smoothscale(IMAGES['za_particle'], (82, 82))
        particle.set_alpha(140)
        surface.blit(particle, particle.get_rect(center=center))
        py.draw.circle(glow, (255, 197, 53, 88), center, 37, 5)
        surface.blit(glow, (0, 0))
      self.drawText(surface, self.message)
      present(surface)
      clock.tick(60)

  def _can_see_404_identity(self, piece):
    """Whether this view can tell a piece apart from the other 404 target."""
    return (is_cheat_view(self.view) or
            piece.color == perspective_color(self.view))

  def animate404(self, surface, first, second, piece0, piece1, swap,
                 shown0=None, shown1=None):
    """Shuffle selected pieces through board center and return them.

    The owner (and god view) sees the real paths, including which piece ends
    where.  A viewer who cannot tell the pieces apart (the opponent) sees both
    pieces meet at the exact same center point and separate again, so swap and
    stay produce identical pixels.
    """
    screen_row0 = 9 - first[0] if is_blue_view(self.view) else first[0]
    screen_row1 = 9 - second[0] if is_blue_view(self.view) else second[0]
    if first == second:
      return
    start0 = (screen_row0, first[1])
    start1 = (screen_row1, second[1])
    center = (4.5, 4.0)
    radius = 0.62
    stage0 = (center[0], center[1] - radius)
    stage1 = (center[0], center[1] + radius)
    visible = self._can_see_404_identity(piece0)
    motion_swap = bool(swap) if visible else False
    destination0 = start1 if motion_swap else start0
    destination1 = start0 if motion_swap else start1
    slot0, slot1 = (stage1, stage0) if motion_swap else (stage0, stage1)
    if visible:
      display0, display1 = piece0, piece1
    else:
      display0 = Unknown(piece0.color)
      display1 = Unknown(piece1.color)
    frames = 54
    hold_frames = 120  # Show both selected pieces for 2 s at 60 FPS.
    clock = py.time.Clock()

    for frame in range(-hold_frames, frames + 1):
      t = max(0, frame) / frames
      blending = 0.0
      if t < 0.3:
        progress = self._ease(t / 0.3)
        position0 = self._interpolate(start0, stage0, progress)
        position1 = self._interpolate(start1, stage1, progress)
      elif visible and t < 0.68:
        progress = self._ease((t - 0.3) / 0.38)
        angle0 = math.pi + math.pi * progress
        angle1 = math.pi * progress
        position0 = (center[0] + radius * math.sin(angle0),
                     center[1] + radius * math.cos(angle0))
        position1 = (center[0] + radius * math.sin(angle1),
                     center[1] + radius * math.cos(angle1))
        blending = math.sin(math.pi * progress)
      elif t < 0.68:
        # Opponent view: both pieces collapse onto the exact same center
        # point, linger there, then separate again, so neither path
        # identifies a piece and swap/stay look identical.
        u = (t - 0.3) / 0.38
        if u < 0.45:
          progress = self._ease(u / 0.45)
          position0 = self._interpolate(stage0, center, progress)
          position1 = self._interpolate(stage1, center, progress)
          blending = progress
        elif u < 0.55:
          position0 = position1 = center
          blending = 1.0
        else:
          progress = self._ease((u - 0.55) / 0.45)
          position0 = self._interpolate(center, slot0, progress)
          position1 = self._interpolate(center, slot1, progress)
          blending = 1.0 - progress
      else:
        progress = self._ease((t - 0.68) / 0.32)
        position0 = self._interpolate(slot0, destination0, progress)
        position1 = self._interpolate(slot1, destination1, progress)

      self.DrawGameState(surface, exceptPieces=(piece0, piece1))

      for row, col in (start0, start1):
        py.draw.rect(surface, (235, 53, 65),
                     (29 + int(col * SQ_SIZE), 95 + int(row * SQ_SIZE),
                      SQ_SIZE, SQ_SIZE), 3, border_radius=8)

      if blending > 0:
        cx = int(28 + center[1] * SQ_SIZE + SQ_SIZE // 2)
        cy = int(95 + center[0] * SQ_SIZE + SQ_SIZE // 2)
        outer = int(30 + 16 * blending)
        py.draw.circle(surface, (255, 211, 85), (cx, cy), outer, 2)
        py.draw.circle(surface, (255, 240, 180), (cx, cy),
                       max(4, int(outer * 0.45)), 3)

      if frame < 0:
        self.drawPiece(surface, *position0,
                       shown0 if shown0 is not None else piece0,
                       drawStatus=True)
        self.drawPiece(surface, *position1,
                       shown1 if shown1 is not None else piece1,
                       drawStatus=True)
      elif visible:
        self.drawPiece(surface, *position0, display0, drawStatus=True)
        self.drawPiece(surface, *position1, display1, drawStatus=True)
      else:
        self.drawPiece(surface, *position0, display0, drawStatus=False)
        self.drawPiece(surface, *position1, display1, drawStatus=False)
      self.drawText(surface, self.message)
      present(surface)
      clock.tick(60)

  @staticmethod
  def _interpolate(start, end, progress):
    return (start[0] + (end[0] - start[0]) * progress,
            start[1] + (end[1] - start[1]) * progress)

  @staticmethod
  def _ease(progress):
    return progress * progress * (3 - 2 * progress)

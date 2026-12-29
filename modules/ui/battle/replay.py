"""Step-by-step match replay viewer reusing RenderGame and animations."""

from __future__ import annotations

import pygame as py

from ...core.const import (
  MAX_FPS,
  cheat_view,
  is_cheat_view,
  perspective_color,
)
from ...core.match_log import apply_recorded_action, replay_game_from_record
from ..i18n import UISettings, tr
from ..render import RenderGame
from ..text import name_font
from ..viewport import logical_pos, present, resize_window
from .battle_controls import (
  ACCENT,
  CHEAT_CHOICES,
  CHEAT_CHOICES_RECT,
  NORMAL_VIEW_CHOICES,
  OPTION_ROW_HEIGHT,
  OPTIONS_BUTTON_RECT,
  PANEL,
  SKILLS_BUTTON_RECT,
  TEXT,
  VIEW_CHOICES,
  VIEW_CHOICES_RECT,
  BattleControls,
)


REPLAY_OPTION_ACTIONS = ('back', 'view', 'cheat')
REPLAY_OPTIONS_PANEL_RECT = py.Rect(
  486, 70, 258, len(REPLAY_OPTION_ACTIONS) * OPTION_ROW_HEIGHT + 10,
)
# Placed strictly above row-0 modern skill card (y=103) so nothing overlaps.
PREV_BUTTON_RECT = py.Rect(620, 62, 34, 34)
STEP_COUNTER_RECT = py.Rect(656, 62, 52, 34)
NEXT_BUTTON_RECT = py.Rect(710, 62, 34, 34)


class ReplayControls:
  """Compact mouse controls for step-by-step match replay."""

  def __init__(self):
    self.options_open = False
    self.skills_expanded = False
    self.view_menu_open = False
    self.cheat_menu_open = False
    self.cheat = False

  @staticmethod
  def _view_choices_rect(cheat):
    if cheat:
      return VIEW_CHOICES_RECT
    return py.Rect(VIEW_CHOICES_RECT.left, VIEW_CHOICES_RECT.top,
                   VIEW_CHOICES_RECT.width,
                   len(NORMAL_VIEW_CHOICES) * OPTION_ROW_HEIGHT + 10)

  @staticmethod
  def _view_choices(cheat):
    return VIEW_CHOICES if cheat else NORMAL_VIEW_CHOICES

  def _close_menus(self):
    self.options_open = False
    self.view_menu_open = False
    self.cheat_menu_open = False

  def click(self, pos):
    point = pos
    if self.options_open:
      if self.view_menu_open:
        panel = self._view_choices_rect(self.cheat)
        if panel.collidepoint(point):
          choices = self._view_choices(self.cheat)
          row = (point[1] - panel.top) // OPTION_ROW_HEIGHT
          if row < len(choices):
            return ('view_choice', choices[row][0])
          return 'consumed'
      if self.cheat_menu_open and CHEAT_CHOICES_RECT.collidepoint(point):
        row = (point[1] - CHEAT_CHOICES_RECT.top) // OPTION_ROW_HEIGHT
        if row < len(CHEAT_CHOICES):
          return ('cheat_choice', CHEAT_CHOICES[row][0] == 'on')
        return 'consumed'
      if REPLAY_OPTIONS_PANEL_RECT.collidepoint(point):
        row = (point[1] - REPLAY_OPTIONS_PANEL_RECT.top) // OPTION_ROW_HEIGHT
        if row < len(REPLAY_OPTION_ACTIONS):
          action = REPLAY_OPTION_ACTIONS[row]
          if action == 'back':
            self._close_menus()
            return 'back'
          if action == 'view':
            self.view_menu_open = not self.view_menu_open
            self.cheat_menu_open = False
            return 'consumed'
          if action == 'cheat':
            self.cheat_menu_open = not self.cheat_menu_open
            self.view_menu_open = False
            return 'consumed'
        return 'consumed'
      self._close_menus()
      return 'consumed'

    if OPTIONS_BUTTON_RECT.collidepoint(point):
      self.options_open = True
      return 'consumed'
    if PREV_BUTTON_RECT.collidepoint(point):
      return 'prev'
    if NEXT_BUTTON_RECT.collidepoint(point):
      return 'next'
    if SKILLS_BUTTON_RECT.collidepoint(point):
      self.skills_expanded = not self.skills_expanded
      return 'skills'
    return None

  def draw(self, surface, *, step, total, cheat=False, view='yellow',
           language='en'):
    self.cheat = cheat
    BattleControls._button(surface, OPTIONS_BUTTON_RECT, True,
                           tr(language, 'Options'))
    skills_label = tr(language, 'Hide skills' if self.skills_expanded else 'Skills')
    BattleControls._button(surface, SKILLS_BUTTON_RECT, False, skills_label)
    self._draw_step_strip(surface, step, total)

    if not self.options_open:
      return
    panel = REPLAY_OPTIONS_PANEL_RECT
    py.draw.rect(surface, PANEL, panel, border_radius=10)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=10)
    view_label = dict(VIEW_CHOICES).get(view, view)
    labels = (
      tr(language, 'Back to records'),
      f'{tr(language, "View")}: {tr(language, view_label)}',
      f'{tr(language, "Cheat")}: {tr(language, "on" if cheat else "off")}',
    )
    for row in range(1, len(labels)):
      y = panel.top + row * OPTION_ROW_HEIGHT
      py.draw.line(surface, (65, 78, 100),
                   (panel.left + 13, y), (panel.right - 14, y))
    for row, label in enumerate(labels):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      font = name_font(21) if language != 'en' else py.font.Font(None, 24)
      img = font.render(label, True, TEXT)
      surface.blit(img, img.get_rect(midleft=(rect.left + 12, rect.centery)))
      if row in (1, 2):
        BattleControls._submenu_arrow(surface, rect)
    if self.view_menu_open:
      self._draw_choices(surface, self._view_choices_rect(cheat),
                         self._view_choices(cheat), view, language)
    if self.cheat_menu_open:
      self._draw_choices(surface, CHEAT_CHOICES_RECT, CHEAT_CHOICES,
                         'on' if cheat else 'off', language)

  @staticmethod
  def _draw_step_strip(surface, step, total):
    for rect, enabled, direction in (
      (PREV_BUTTON_RECT, step > 0, -1),
      (NEXT_BUTTON_RECT, step < total, 1),
    ):
      py.draw.rect(surface, PANEL, rect, border_radius=8)
      border = ACCENT if enabled else (65, 78, 100)
      py.draw.rect(surface, border, rect, 2 if enabled else 1, border_radius=8)
      cx, cy = rect.center
      color = TEXT if enabled else (95, 110, 130)
      if direction < 0:
        pts = ((cx + 5, cy - 7), (cx + 5, cy + 7), (cx - 6, cy))
      else:
        pts = ((cx - 5, cy - 7), (cx - 5, cy + 7), (cx + 6, cy))
      py.draw.polygon(surface, color, pts)
    py.draw.rect(surface, PANEL, STEP_COUNTER_RECT, border_radius=8)
    py.draw.rect(surface, (65, 78, 100), STEP_COUNTER_RECT, 1, border_radius=8)
    font = py.font.Font(None, 22)
    label = font.render(f'{step}/{total}', True, TEXT)
    surface.blit(label, label.get_rect(center=STEP_COUNTER_RECT.center))

  @staticmethod
  def _draw_choices(surface, panel, choices, selected, language):
    py.draw.rect(surface, PANEL, panel, border_radius=9)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=9)
    for row, (value, label) in enumerate(choices):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      if value == selected:
        py.draw.rect(surface, (53, 73, 103), rect, border_radius=5)
      shown = tr(language, label)
      font = name_font(18)
      img = font.render(shown, True, TEXT)
      surface.blit(img, img.get_rect(midleft=(rect.left + 8, rect.centery)))


class ReplayViewer:
  """Read-only step-by-step replay controller over RenderGame."""

  def __init__(self, record, *, language='en'):
    self.record = record
    self.language = language
    self.view = record.initial_view
    self.cheat = False
    self.controls = ReplayControls()
    self.game = replay_game_from_record(
      record, game_cls=RenderGame, view=self.view, language=language,
    )
    self.game.loadImages()
    # Swap DrawGameState's overlay control drawing to our replay controls.
    self.step = 0
    self.total = len(record.actions)
    self._messages = ['']
    if self.total == 0 and record.message:
      self.game.message = record.message
      self._messages[0] = record.message

  def set_view(self, view):
    self.view = view
    self.cheat = is_cheat_view(view)
    self.game.view = view

  def step_forward(self, surface=None, *, animate=True) -> bool:
    if self.step >= self.total:
      return False
    action = self.record.actions[self.step]
    game = self.game
    moved_piece = None
    if action.get('type') == 'move':
      start_row, start_col = action['start']
      moved_piece = game.board.squares[start_row][start_col].piece
    applied = apply_recorded_action(game, action)
    if not applied:
      return False
    self.step += 1
    if self.step == self.total and self.record.message:
      game.message = self.record.message
    self._messages.append(game.message)

    if animate and surface is not None:
      if action.get('type') == 'move' and moved_piece is not None:
        self._animate_move(surface, game.gamelog[game.turn - 1], moved_piece)
      elif action.get('type') == 'skill':
        if action.get('skill') == '404' and game.skill_404_animation is not None:
          self._animate_404(surface, *game.skill_404_animation)
        elif action.get('skill') == 'za':
          rec = game.enemy.skills['za'].log[-1]
          self._animate_move(surface, rec.move, rec.moved_piece, rush=True)
    game.skill_404_animation = None
    game.animate = False
    return True

  def step_backward(self) -> bool:
    if self.step <= 0:
      return False
    self.game.undo()
    self.step -= 1
    if len(self._messages) > 1:
      self._messages.pop()
    self.game.message = self._messages[-1]
    self.game.revealed_skills = {'yellow': set(), 'blue': set()}
    for item in self.record.actions[:self.step]:
      if item.get('type') == 'skill':
        self.game.revealed_skills[item['color']].add(item['skill'])
    return True

  def _animate_move(self, surface, move, piece, rush=False):
    original_draw = self.game.controls.draw
    self.game.controls.draw = lambda surf, **kw: self.controls.draw(
      surf, step=self.step, total=self.total,
      cheat=self.cheat, view=self.view, language=self.language)
    self.game.controls.skills_expanded = self.controls.skills_expanded
    try:
      self.game.animateMove(surface, move, piece, rush=rush)
    finally:
      self.game.controls.draw = original_draw

  def _animate_404(self, surface, *args):
    original_draw = self.game.controls.draw
    self.game.controls.draw = lambda surf, **kw: self.controls.draw(
      surf, step=self.step, total=self.total,
      cheat=self.cheat, view=self.view, language=self.language)
    self.game.controls.skills_expanded = self.controls.skills_expanded
    try:
      self.game.animate404(surface, *args)
    finally:
      self.game.controls.draw = original_draw

  def handle_event(self, event, surface=None, *, animate=True):
    if resize_window(event):
      return None
    if event.type == py.QUIT:
      py.quit()
      raise SystemExit
    if event.type == py.KEYDOWN:
      if event.key in (py.K_q, py.K_ESCAPE):
        return 'back'
      if event.key == py.K_LEFT:
        self.step_backward()
      elif event.key == py.K_RIGHT:
        self.step_forward(surface, animate=animate)
      elif event.key == py.K_v:
        color = perspective_color(self.view)
        next_color = 'blue' if color == 'yellow' else 'yellow'
        self.set_view(cheat_view(next_color) if self.cheat else next_color)
      elif event.key == py.K_c:
        color = perspective_color(self.view)
        self.set_view(cheat_view(color) if not self.cheat else color)
      return None
    if event.type == py.MOUSEBUTTONDOWN and event.button == 1:
      pos = logical_pos(event.pos, surface) if surface is not None else event.pos
      if pos is None:
        return None
      action = self.controls.click(pos)
      if action == 'back':
        return 'back'
      if action == 'prev':
        self.step_backward()
      elif action == 'next':
        self.step_forward(surface, animate=animate)
      elif isinstance(action, tuple):
        if action[0] == 'view_choice':
          self.set_view(action[1])
        elif action[0] == 'cheat_choice':
          color = perspective_color(self.view)
          self.set_view(cheat_view(color) if action[1] else color)
    return None

  def draw(self, surface):
    game = self.game
    game.drawBoard(surface)
    game.drawGameInfo(surface, game.Yellow, game.Blue)
    game.drawSquare(surface)
    if self.controls.skills_expanded:
      game.drawSkills(surface, game.Yellow, game.Blue)
    self.controls.draw(
      surface, step=self.step, total=self.total,
      cheat=self.cheat, view=self.view, language=self.language,
    )
    game.drawText(surface, game.message)


def run_replay(screen, record, clock=None, *, settings=None):
  """Run the interactive step-by-step replay loop until returning to records."""
  language = settings.language if settings is not None else 'en'
  viewer = ReplayViewer(record, language=language)
  clock = clock or py.time.Clock()
  while True:
    for event in py.event.get():
      if viewer.handle_event(event, screen, animate=True) == 'back':
        return
    viewer.draw(screen)
    clock.tick(MAX_FPS)
    present(screen)

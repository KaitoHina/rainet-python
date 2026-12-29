"""Small, mouse friendly controls drawn over the battle view."""

import pygame as py
from ...core.const import cheat_view, perspective_color
from ..i18n import format_template, tr
from ..model_labels import opponent_label
from ..text import name_font
from ..opening.dropdown import _fit_label


PANEL = (14, 25, 45)
TEXT = (243, 246, 250)
ACCENT = (244, 193, 72)

OPTIONS_BUTTON_RECT = py.Rect(646, 8, 98, 48)
SKILLS_BUTTON_RECT = py.Rect(632, 836, 112, 44)
OPTION_ROW_HEIGHT = 42
OPTION_ACTIONS = ('menu', 'view', 'cheat', 'undo', 'redo', 'restart',
                  'give_up', 'model_config')
OPTIONS_PANEL_RECT = py.Rect(486, 70, 258,
                             len(OPTION_ACTIONS) * OPTION_ROW_HEIGHT + 10)
# Submenus open to the left aligned with the Options row that owns them.
MODEL_CONFIG_ROW = OPTION_ACTIONS.index('model_config')
MODEL_PANEL_RECT = py.Rect(
  214, OPTIONS_PANEL_RECT.top + MODEL_CONFIG_ROW * OPTION_ROW_HEIGHT, 260, 178)
DEPTH_MINUS_RECT = py.Rect(MODEL_PANEL_RECT.left + 12,
                           MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT + 6,
                           36, OPTION_ROW_HEIGHT - 12)
DEPTH_PLUS_RECT = py.Rect(MODEL_PANEL_RECT.right - 48,
                          MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT + 6,
                          36, OPTION_ROW_HEIGHT - 12)
MODEL_CHOICES_RECT = py.Rect(8, MODEL_PANEL_RECT.top, 194, 0)
SKILL_SCOPE_CHOICES_RECT = py.Rect(
  8, MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT * 2, 194, 94)
SKILL_SCOPE_CHOICES = (('all', 'All plies'), ('reply', 'Next reply only'))
VIEW_CHOICES_RECT = py.Rect(214, 112, 260, 94)
NORMAL_VIEW_CHOICES = (('yellow', 'Yellow'), ('blue', 'Blue'))
VIEW_CHOICES = NORMAL_VIEW_CHOICES
CHEAT_CHOICES_RECT = py.Rect(214, 154, 260, 94)
CHEAT_CHOICES = (('off', 'off'), ('on', 'on'))


def view_choice_result(value, cheat):
  """Resolve a View submenu pick: side changes, cheat state stays.

  The View submenu lists the two sides only.  Picking a side moves the
  view to that side while keeping 透視 as it was, so turning cheat on/off
  stays the job of the Cheat option only.
  """
  if value in ('yellow', 'blue') and cheat:
    return cheat_view(value)
  return value


def view_side_label(language, view):
  """Side name for the View row (Yellow/Blue), ignoring the cheat state."""
  side = perspective_color(view)
  return tr(language, 'Yellow' if side == 'yellow' else 'Blue')


def _fitted_font(language, text, max_width, start_size):
  """Pick the largest label font that keeps the whole text visible."""
  size = start_size
  font = py.font.Font(None, size) if language == 'en' else name_font(size)
  while size > 14 and font.size(text)[0] > max_width:
    size -= 1
    font = py.font.Font(None, size) if language == 'en' else name_font(size)
  return font


MODEL_VISIBLE_ROWS = 8


class BattleControls:
  """Own the battle overlay's hit boxes and presentation state.

  The interface is deliberately small: callers pass a logical click and get
  one action name back.  Main remains responsible for changing the game state.
  """

  def __init__(self):
    self.options_open = False
    self.skills_expanded = False
    self.model_config_open = False
    self.model_picker_open = False
    self.skill_scope_open = False
    self.view_menu_open = False
    self.cheat_menu_open = False
    self.model_kind = None
    self.model_depth = 4
    self.skill_scope = 'all'
    self.model_paths = ()
    self.model_path = None
    self.model_first_visible = 0
    self.cheat = False
    self.view = 'yellow'
    self.ai_color = None
    # Set by Main while the AI decision runs on its worker thread.
    self.ai_thinking = False

  def view_choice_locked(self, value, view):
    """Whether a view choice would switch sides while the AI is searching."""
    return (self.ai_thinking and
            perspective_color(value) != perspective_color(view))

  def view_option_label(self, language, view):
    """Label for the View row; names the AI's side while side changes lock."""
    label = format_template(language, 'view_label',
                            view=tr(language, 'View'),
                            side=view_side_label(language, view))
    if self.ai_thinking and self.ai_color is not None:
      ai_label = view_side_label(language, self.ai_color)
      label += format_template(language, 'ai_uses',
                               ai_uses=tr(language, 'AI uses'), side=ai_label)
    return label

  @staticmethod
  def _view_choices_rect(cheat=None):
    return py.Rect(VIEW_CHOICES_RECT.left, VIEW_CHOICES_RECT.top,
                   VIEW_CHOICES_RECT.width,
                   len(VIEW_CHOICES) * OPTION_ROW_HEIGHT + 10)

  @staticmethod
  def _view_choices(cheat=None):
    return VIEW_CHOICES

  def configure_model(self, kind, *, depth=4, skill_scope='all',
                      model_paths=(), model_path=None, ai_color=None):
    self.model_kind = kind
    self.model_depth = depth
    self.skill_scope = skill_scope
    self.model_paths = tuple(model_paths)
    self.model_path = model_path
    self.ai_color = ai_color
    self.model_first_visible = 0
    if kind != 'recursion':
      self.skill_scope_open = False

  @property
  def model_entries(self):
    entries = [('random', None, 'Random'),
               ('recursion', None, 'Recursion')]
    entries.extend(('model', path, path.name) for path in self.model_paths)
    return entries

  @property
  def model_choices_rect(self):
    return py.Rect(MODEL_CHOICES_RECT.left, MODEL_CHOICES_RECT.top,
                   MODEL_CHOICES_RECT.width,
                   min(len(self.model_entries), MODEL_VISIBLE_ROWS)
                   * OPTION_ROW_HEIGHT + 10)

  def wheel(self, direction):
    if not self.model_picker_open:
      return False
    self.model_first_visible = max(0, min(
      self.model_first_visible - direction,
      len(self.model_entries) - MODEL_VISIBLE_ROWS))
    return True

  def click(self, pos):
    """Return an action for a click, or ``None`` when it belongs to the board."""
    point = pos
    if self.options_open:
      if self.model_config_open and self.skill_scope_open:
        if SKILL_SCOPE_CHOICES_RECT.collidepoint(point):
          row = (point[1] - SKILL_SCOPE_CHOICES_RECT.top) // OPTION_ROW_HEIGHT
          if row < len(SKILL_SCOPE_CHOICES):
            return ('skill_scope', SKILL_SCOPE_CHOICES[row][0])
          return 'consumed'
      if self.view_menu_open:
        panel = self._view_choices_rect(self.cheat)
        if panel.collidepoint(point):
          choices = self._view_choices(self.cheat)
          row = (point[1] - panel.top) // OPTION_ROW_HEIGHT
          if row < len(choices):
            value = choices[row][0]
            if self.view_choice_locked(value, self.view):
              return 'consumed'
            return ('view_choice', value)
          return 'consumed'
      if self.cheat_menu_open and CHEAT_CHOICES_RECT.collidepoint(point):
        row = (point[1] - CHEAT_CHOICES_RECT.top) // OPTION_ROW_HEIGHT
        if row < len(CHEAT_CHOICES):
          return ('cheat_choice', CHEAT_CHOICES[row][0] == 'on')
        return 'consumed'
      if self.model_config_open and self.model_picker_open:
        picker = self.model_choices_rect
        if picker.collidepoint(point):
          row = (point[1] - picker.top) // OPTION_ROW_HEIGHT
          index = self.model_first_visible + row
          if index < len(self.model_entries):
            kind, path, _ = self.model_entries[index]
            return ('switch_model', kind, path)
          return 'consumed'
      if self.model_config_open and MODEL_PANEL_RECT.collidepoint(point):
        row = (point[1] - MODEL_PANEL_RECT.top) // OPTION_ROW_HEIGHT
        if row == 0 and self.model_kind is not None:
          self.model_picker_open = not self.model_picker_open
          self.skill_scope_open = False
          return 'consumed'
        if row == 1 and self.model_kind == 'recursion':
          if DEPTH_MINUS_RECT.collidepoint(point):
            return ('model_depth', -1)
          if DEPTH_PLUS_RECT.collidepoint(point):
            return ('model_depth', 1)
          return 'consumed'
        if row == 2 and self.model_kind == 'recursion':
          self.skill_scope_open = not self.skill_scope_open
          self.model_picker_open = False
          return 'consumed'
        return 'consumed'
      if OPTIONS_PANEL_RECT.collidepoint(point):
        row = (point[1] - OPTIONS_PANEL_RECT.top) // OPTION_ROW_HEIGHT
        if row < len(OPTION_ACTIONS):
          action = OPTION_ACTIONS[row]
          if action == 'menu':
            self.options_open = False
            self.model_config_open = self.model_picker_open = False
            self.skill_scope_open = self.view_menu_open = False
            self.cheat_menu_open = False
            return action
          if action == 'view':
            self.view_menu_open = not self.view_menu_open
            self.cheat_menu_open = self.model_config_open = False
            self.model_picker_open = self.skill_scope_open = False
            return 'consumed'
          if action == 'cheat':
            self.cheat_menu_open = not self.cheat_menu_open
            self.view_menu_open = self.model_config_open = False
            self.model_picker_open = self.skill_scope_open = False
            return 'consumed'
          if action == 'model_config':
            self.model_config_open = not self.model_config_open
            self.view_menu_open = self.cheat_menu_open = False
            self.model_picker_open = self.skill_scope_open = False
            return 'consumed'
          return action
        return 'consumed'
      if OPTIONS_BUTTON_RECT.collidepoint(point):
        self.options_open = False
        self.model_config_open = self.model_picker_open = False
        self.skill_scope_open = False
        self.view_menu_open = self.cheat_menu_open = False
        return 'consumed'
      self.options_open = False
      self.model_config_open = self.model_picker_open = False
      self.skill_scope_open = False
      self.view_menu_open = self.cheat_menu_open = False
      return 'consumed'

    if OPTIONS_BUTTON_RECT.collidepoint(point):
      self.options_open = True
      return 'consumed'
    if SKILLS_BUTTON_RECT.collidepoint(point):
      self.skills_expanded = not self.skills_expanded
      return 'skills'
    return None

  def draw(self, surface, *, cheat=False, view='yellow', language='en'):
    """Draw the two compact buttons and an open options panel."""
    self.cheat = cheat
    self.view = view
    self._button(surface, OPTIONS_BUTTON_RECT, True,
                 tr(language, 'Options'))
    skills_label = tr(language, 'Hide skills' if self.skills_expanded else 'Skills')
    self._button(surface, SKILLS_BUTTON_RECT, False, skills_label)
    if not self.options_open:
      return

    panel = OPTIONS_PANEL_RECT
    py.draw.rect(surface, PANEL, panel, border_radius=10)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=10)
    view_label = self.view_option_label(language, view)
    labels = (tr(language, 'Main menu'),
              view_label,
              format_template(language, 'cheat_label',
                              cheat=tr(language, 'Cheat'),
                              state=tr(language,
                                       'on' if cheat else 'off')),
              tr(language, 'Undo last action'),
              tr(language, 'Redo last action'),
              tr(language, 'Restart game'), tr(language, 'Give up'),
              tr(language, 'Model config'))
    for row in range(1, len(labels)):
      y = panel.top + row * OPTION_ROW_HEIGHT
      py.draw.line(surface, (65, 78, 100),
                   (panel.left + 13, y), (panel.right - 14, y))
    for row, label in enumerate(labels):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      has_arrow = row in (1, 2, len(labels) - 1)
      max_width = rect.width - (42 if has_arrow else 24)
      font = _fitted_font(language, label, max_width, 24 if language == 'en' else 21)
      image = font.render(label, True, TEXT)
      surface.blit(image, image.get_rect(midleft=(rect.left + 12, rect.centery)))
      if has_arrow:
        self._submenu_arrow(surface, rect)
    if self.model_config_open:
      self._draw_model_panel(surface, language)
    if self.view_menu_open:
      self._draw_choices(surface, self._view_choices_rect(cheat),
                         self._view_choices(cheat),
                         perspective_color(view), language,
                         locked=lambda value: self.view_choice_locked(value, view),
                         locked_suffix=format_template(
                           language, 'ai_thinking_suffix',
                           thinking=tr(language, 'AI is thinking')))
    if self.cheat_menu_open:
      self._draw_choices(surface, CHEAT_CHOICES_RECT, CHEAT_CHOICES,
                         'on' if cheat else 'off', language)

  def _draw_model_panel(self, surface, language):
    panel = MODEL_PANEL_RECT
    py.draw.rect(surface, PANEL, panel, border_radius=10)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=10)
    if self.model_kind is None:
      rows = (tr(language, 'No AI opponent'),)
    elif self.model_kind == 'recursion':
      rows = (tr(language, 'Switch model'),
              format_template(language, 'depth_label',
                              depth=tr(language, 'Depth'),
                              number=self.model_depth),
              tr(language, 'Skill search'))
    else:
      rows = (tr(language, 'Switch model'),
              tr(language, 'No settings yet'))
    font = name_font(18) if language != 'en' else py.font.Font(None, 23)
    for row, label in enumerate(rows):
      rect = py.Rect(panel.left + 7, panel.top + row * OPTION_ROW_HEIGHT + 4,
                     panel.width - 14, OPTION_ROW_HEIGHT - 8)
      if row == 1 and self.model_kind == 'recursion':
        self._draw_depth_row(surface, rect, label, font)
      else:
        image = font.render(_fit_label(label, font, rect.width - 16), True, TEXT)
        surface.blit(image, image.get_rect(midleft=(rect.left + 8, rect.centery)))
      if ((row == 0 and self.model_kind is not None) or
          (row == 2 and self.model_kind == 'recursion')):
        self._submenu_arrow(surface, rect)
      if row:
        py.draw.line(surface, (65, 78, 100),
                     (rect.left + 3, rect.top - 4),
                     (rect.right - 3, rect.top - 4))
    if self.skill_scope_open:
      self._draw_skill_scope_choices(surface, language)
    if not self.model_picker_open:
      return
    picker = self.model_choices_rect
    py.draw.rect(surface, PANEL, picker, border_radius=9)
    py.draw.rect(surface, ACCENT, picker, 2, border_radius=9)
    for row, (kind, path, label) in enumerate(self.model_entries[
        self.model_first_visible:self.model_first_visible + MODEL_VISIBLE_ROWS]):
      rect = py.Rect(picker.left + 5, picker.top + row * OPTION_ROW_HEIGHT + 3,
                     picker.width - 10, OPTION_ROW_HEIGHT - 6)
      selected = kind == self.model_kind and path == self.model_path
      if selected:
        py.draw.rect(surface, (53, 73, 103), rect, border_radius=5)
      shown = opponent_label(language, kind, model_name=label if path else None)
      choice_font = name_font(18)
      for size in range(17, 13, -1):
        if choice_font.size(shown)[0] <= rect.width - 12:
          break
        choice_font = name_font(size)
      image = choice_font.render(_fit_label(shown, choice_font, rect.width - 12),
                                 True, TEXT)
      surface.blit(image, image.get_rect(midleft=(rect.left + 6, rect.centery)))

  def _draw_depth_row(self, surface, rect, label, font):
    image = font.render(label, True, TEXT)
    surface.blit(image, image.get_rect(center=rect.center))
    for button, enabled, symbol in (
      (DEPTH_MINUS_RECT, self.model_depth > 1, '-'),
      (DEPTH_PLUS_RECT, self.model_depth < 8, '+'),
    ):
      py.draw.rect(surface, (27, 44, 69), button, border_radius=6)
      border = ACCENT if enabled else (65, 78, 100)
      color = TEXT if enabled else (110, 125, 145)
      py.draw.rect(surface, border, button, 1, border_radius=6)
      cx, cy = button.center
      py.draw.line(surface, color, (cx - 5, cy), (cx + 5, cy), 2)
      if symbol == '+':
        py.draw.line(surface, color, (cx, cy - 5), (cx, cy + 5), 2)

  def _draw_skill_scope_choices(self, surface, language):
    panel = SKILL_SCOPE_CHOICES_RECT
    py.draw.rect(surface, PANEL, panel, border_radius=9)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=9)
    for row, (value, label) in enumerate(SKILL_SCOPE_CHOICES):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      if value == self.skill_scope:
        py.draw.rect(surface, (53, 73, 103), rect, border_radius=5)
      shown = tr(language, label)
      font = name_font(18)
      for size in range(17, 13, -1):
        if font.size(shown)[0] <= rect.width - 12:
          break
        font = name_font(size)
      image = font.render(shown, True, TEXT)
      surface.blit(image, image.get_rect(midleft=(rect.left + 6, rect.centery)))

  def _draw_choices(self, surface, panel, choices, selected, language,
                    locked=None, locked_suffix=''):
    py.draw.rect(surface, PANEL, panel, border_radius=9)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=9)
    for row, (value, label) in enumerate(choices):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      if value == selected:
        py.draw.rect(surface, (53, 73, 103), rect, border_radius=5)
      shown = tr(language, label)
      is_locked = locked is not None and locked(value)
      if is_locked:
        shown = f'{shown}{locked_suffix}'
        color = (110, 125, 145)
      else:
        color = TEXT
      font = name_font(18)
      size = 18
      while size > 13 and font.size(shown)[0] > rect.width - 16:
        size -= 1
        font = name_font(size)
      image = font.render(shown, True, color)
      surface.blit(image, image.get_rect(midleft=(rect.left + 8, rect.centery)))

  @staticmethod
  def _submenu_arrow(surface, rect):
    x, y = rect.right - 20, rect.centery
    py.draw.polygon(surface, TEXT,
                    ((x + 4, y - 6), (x + 4, y + 6), (x - 4, y)))

  @staticmethod
  def _button(surface, rect, options_icon, label):
    py.draw.rect(surface, PANEL, rect, border_radius=9)
    py.draw.rect(surface, ACCENT, rect, 2, border_radius=9)
    center_y = rect.centery
    if options_icon:
      for offset in (-7, 0, 7):
        py.draw.line(surface, TEXT, (rect.left + 12, center_y + offset),
                     (rect.left + 27, center_y + offset), 3)
    else:
      py.draw.line(surface, TEXT, (rect.left + 12, center_y - 5),
                   (rect.left + 27, center_y - 5), 3)
      py.draw.line(surface, TEXT, (rect.left + 12, center_y + 5),
                   (rect.left + 27, center_y + 5), 3)
    font = (name_font(16) if any(ord(char) > 127 for char in label)
            else py.font.Font(None, 20))
    image = font.render(label, True, TEXT)
    surface.blit(image, image.get_rect(midleft=(rect.left + 34, center_y)))

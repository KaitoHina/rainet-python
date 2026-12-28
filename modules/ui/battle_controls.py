"""Small, mouse friendly controls drawn over the battle view."""

import pygame as py
from .i18n import tr
from .text import name_font


PANEL = (14, 25, 45)
TEXT = (243, 246, 250)
ACCENT = (244, 193, 72)

OPTIONS_BUTTON_RECT = py.Rect(646, 8, 98, 48)
SKILLS_BUTTON_RECT = py.Rect(632, 836, 112, 44)
OPTION_ROW_HEIGHT = 42
OPTION_ACTIONS = ('menu', 'view', 'cheat', 'undo', 'restart', 'give_up')
OPTIONS_PANEL_RECT = py.Rect(486, 70, 258,
                             len(OPTION_ACTIONS) * OPTION_ROW_HEIGHT + 10)


class BattleControls:
  """Own the battle overlay's hit boxes and presentation state.

  The interface is deliberately small: callers pass a logical click and get
  one action name back.  Main remains responsible for changing the game state.
  """

  def __init__(self):
    self.options_open = False
    self.skills_expanded = False

  def click(self, pos):
    """Return an action for a click, or ``None`` when it belongs to the board."""
    point = pos
    if self.options_open:
      if OPTIONS_PANEL_RECT.collidepoint(point):
        row = (point[1] - OPTIONS_PANEL_RECT.top) // OPTION_ROW_HEIGHT
        if row < len(OPTION_ACTIONS):
          self.options_open = False
          return OPTION_ACTIONS[row]
        return 'consumed'
      if OPTIONS_BUTTON_RECT.collidepoint(point):
        self.options_open = False
        return 'consumed'
      self.options_open = False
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
    self._button(surface, OPTIONS_BUTTON_RECT, True,
                 tr(language, 'Options'))
    skills_label = tr(language, 'Hide skills' if self.skills_expanded else 'Skills')
    self._button(surface, SKILLS_BUTTON_RECT, False, skills_label)
    if not self.options_open:
      return

    panel = OPTIONS_PANEL_RECT
    py.draw.rect(surface, PANEL, panel, border_radius=10)
    py.draw.rect(surface, ACCENT, panel, 2, border_radius=10)
    labels = (tr(language, 'Main menu'),
              f'{tr(language, "View")}: {tr(language, view.title())}',
              f'{tr(language, "Cheat")}: {tr(language, "on" if cheat else "off")}',
              tr(language, 'Undo last action'),
              tr(language, 'Restart game'), tr(language, 'Give up'))
    for row in range(1, len(labels)):
      y = panel.top + row * OPTION_ROW_HEIGHT
      py.draw.line(surface, (65, 78, 100),
                   (panel.left + 13, y), (panel.right - 14, y))
    for row, label in enumerate(labels):
      rect = py.Rect(panel.left + 5, panel.top + row * OPTION_ROW_HEIGHT + 3,
                     panel.width - 10, OPTION_ROW_HEIGHT - 6)
      font = name_font(21) if language != 'en' else py.font.Font(None, 24)
      image = font.render(label, True, TEXT)
      surface.blit(image, image.get_rect(midleft=(rect.left + 12, rect.centery)))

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

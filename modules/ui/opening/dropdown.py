"""Small pygame dropdown used by the opening menu."""

import pygame as py
from ..text import name_font


PANEL = (27, 44, 69)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
RED = (235, 53, 65)
ROW_HEIGHT = 46
MAX_VISIBLE = 5


def _fit_label(label, font, width):
  """Keep both ends of long model names visible inside the field."""
  if font.size(label)[0] <= width:
    return label
  left, right = len(label) // 2, len(label) - len(label) // 2
  def shortened():
    return label[:left] + '…' + (label[-right:] if right else '')

  while left + right and font.size(shortened())[0] > width:
    if left >= right:
      left -= 1
    else:
      right -= 1
  return shortened()


class Dropdown:
  """A single choice field whose popup opens upward above the Start button."""

  def __init__(self, rect, options=(), selected=None, *, max_visible=MAX_VISIBLE,
               open_down=False):
    self.rect = py.Rect(rect)
    self.max_visible = max_visible
    self.open_down = open_down
    self.configure(options, selected)

  def configure(self, options, selected=None):
    self.options = tuple(options)
    values = [value for value, _ in self.options]
    self.selected = selected if selected in values else values[0] if values else None
    self.open = False
    self.first_visible = (min(values.index(self.selected),
                              max(0, len(values) - self.max_visible))
                          if values else 0)

  @property
  def visible_count(self):
    return min(len(self.options), self.max_visible)

  def _row_rect(self, row):
    top = (self.rect.bottom + row * ROW_HEIGHT if self.open_down else
           self.rect.top - (self.visible_count - row) * ROW_HEIGHT)
    return py.Rect(self.rect.left, top, self.rect.width, ROW_HEIGHT)

  def click(self, pos):
    """Return whether this click was consumed by the field or its popup."""
    if self.open:
      for row in range(self.visible_count):
        if self._row_rect(row).collidepoint(pos):
          self.selected = self.options[self.first_visible + row][0]
          self.open = False
          return True
      if self.rect.collidepoint(pos):
        self.open = False
        return True
      self.open = False
      return False
    if self.rect.collidepoint(pos):
      self.open = bool(self.options)
      return True
    return False

  def wheel(self, direction):
    if not self.open:
      return False
    self.first_visible = max(0, min(self.first_visible - direction,
                                     len(self.options) - self.visible_count))
    return True

  def draw(self, screen):
    py.draw.rect(screen, PANEL, self.rect, border_radius=9)
    py.draw.rect(screen, RED if self.open else MUTED, self.rect,
                 2 if self.open else 1, border_radius=9)
    if not self.options:
      return
    font = (name_font(24) if any(ord(char) > 127 for _, label in self.options
                                 for char in label)
            else py.font.Font(None, 27))
    label = next(label for value, label in self.options
                 if value == self.selected)
    for size in range(23, 19, -1):
      if font.size(label)[0] <= self.rect.width - 62:
        break
      font = name_font(size)
    image = font.render(_fit_label(label, font, self.rect.width - 62),
                        True, TEXT)
    screen.blit(image, (self.rect.left + 14,
                        self.rect.centery - image.get_height() // 2))
    center_x, center_y = self.rect.right - 27, self.rect.centery
    pointing_up = self.open != self.open_down
    tip_y = center_y - 4 if pointing_up else center_y + 4
    base_y = center_y + 4 if pointing_up else center_y - 4
    py.draw.polygon(screen, MUTED,
                    ((center_x - 6, base_y), (center_x + 6, base_y),
                     (center_x, tip_y)))
    if not self.open:
      return
    for row in range(self.visible_count):
      value, label = self.options[self.first_visible + row]
      rect = self._row_rect(row)
      py.draw.rect(screen, (53, 73, 103) if value == self.selected else PANEL,
                   rect)
      py.draw.rect(screen, MUTED, rect, 1)
      image = font.render(_fit_label(label, font, rect.width - 36), True, TEXT)
      screen.blit(image, (rect.left + 14,
                          rect.centery - image.get_height() // 2))
    if len(self.options) > self.visible_count:
      track = py.Rect(self.rect.right - 7,
                      self._row_rect(0).top,
                      4, self.visible_count * ROW_HEIGHT)
      thumb_height = max(16, track.height * self.visible_count // len(self.options))
      travel = track.height - thumb_height
      offset = (travel * self.first_visible //
                (len(self.options) - self.visible_count))
      py.draw.rect(screen, MUTED,
                   (track.x, track.y + offset, track.width, thumb_height),
                   border_radius=2)

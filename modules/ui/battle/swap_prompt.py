"""Shared drawing and hit testing for the 404 swap confirmation."""

import pygame as py

from ...core.const import SQ_SIZE
from ..i18n import tr
from ..text import name_font


PROMPT_RECT = py.Rect(31 + (8 * SQ_SIZE - 360) // 2,
                      98 + 4 * SQ_SIZE - 10, 360, 138)
TITLE_HEIGHT = 60
OPTIONS = (('yes', 'Yes'), ('no', 'No'), ('cancel', 'Cancel'))


def option_rect(index):
  """Return a choice rectangle in logical canvas coordinates."""
  width = PROMPT_RECT.width // len(OPTIONS)
  return py.Rect(PROMPT_RECT.x + index * width,
                 PROMPT_RECT.y + TITLE_HEIGHT,
                 width, PROMPT_RECT.height - TITLE_HEIGHT)


def swap_choice_at(pos):
  """Return the clicked choice, or None outside the three buttons."""
  return next((choice for index, (choice, _) in enumerate(OPTIONS)
               if option_rect(index).collidepoint(pos)), None)


def draw_swap_prompt(surface, language='en'):
  """Draw a translucent panel over the board with separated choices."""
  panel = py.Surface(PROMPT_RECT.size, py.SRCALPHA)
  py.draw.rect(panel, (18, 29, 45, 202), panel.get_rect(),
               border_radius=14)
  py.draw.rect(panel, (235, 242, 250, 205), panel.get_rect(), 2,
               border_radius=14)
  py.draw.line(panel, (235, 242, 250, 145),
               (12, TITLE_HEIGHT),
               (PROMPT_RECT.width - 12, TITLE_HEIGHT), 2)

  title_font = name_font(34) if language != 'en' else py.font.Font(None, 42)
  title = title_font.render(tr(language, 'Swap?'), True, (248, 250, 255))
  panel.blit(title, title.get_rect(center=(PROMPT_RECT.width // 2,
                                          TITLE_HEIGHT // 2)))
  width = PROMPT_RECT.width // len(OPTIONS)
  for index, (_, label) in enumerate(OPTIONS):
    if index:
      x = index * width
      py.draw.line(panel, (235, 242, 250, 145),
                   (x, TITLE_HEIGHT + 10),
                   (x, PROMPT_RECT.height - 10), 2)
    font = name_font(29) if language != 'en' else py.font.Font(None, 36)
    image = font.render(tr(language, label), True, (248, 250, 255))
    panel.blit(image, image.get_rect(center=(index * width + width // 2,
                                             TITLE_HEIGHT +
                                             (PROMPT_RECT.height - TITLE_HEIGHT) // 2)))
  surface.blit(panel, PROMPT_RECT.topleft)

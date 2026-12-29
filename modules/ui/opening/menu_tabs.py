"""Bottom navigation shared by the opening and guide menu pages."""

import pygame as py
from ..i18n import tr
from ..text import name_font


BAR_RECT = py.Rect(0, 838, 750, 52)
PAGE_RECTS = {
  'play': py.Rect(0, 838, 150, 52),
  'guide': py.Rect(150, 838, 150, 52),
  'records': py.Rect(300, 838, 150, 52),
  'profile': py.Rect(450, 838, 150, 52),
  'settings': py.Rect(600, 838, 150, 52),
}
PAGE_LABELS = {'play': 'Play', 'guide': 'Player Guide',
               'records': 'Match Records', 'profile': 'Profile',
               'settings': 'Settings'}


def page_at(pos):
  """Return the selected page for a logical menu click, if any."""
  return next((page for page, rect in PAGE_RECTS.items()
               if rect.collidepoint(pos)), None)


def draw_menu_tabs(surface, current_page, language='en'):
  """Keep every destination visible on each main-menu page."""
  py.draw.rect(surface, (27, 44, 69), BAR_RECT)
  py.draw.line(surface, (99, 208, 236), BAR_RECT.topleft,
               BAR_RECT.topright, 2)
  for page, rect in PAGE_RECTS.items():
    selected = page == current_page
    if selected:
      py.draw.rect(surface, (42, 67, 96), rect.inflate(-6, -8),
                   border_radius=8)
    font = name_font(20) if language != 'en' else py.font.Font(None, 23)
    image = font.render(
      tr(language, PAGE_LABELS[page]), True,
      (243, 246, 250) if selected else (157, 174, 196))
    surface.blit(image, image.get_rect(center=rect.center))

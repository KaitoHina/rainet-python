"""Bottom navigation shared by the opening and guide menu pages."""

import pygame as py


BAR_RECT = py.Rect(0, 838, 750, 52)
PAGE_RECTS = {
  'play': py.Rect(0, 838, 375, 52),
  'guide': py.Rect(375, 838, 375, 52),
}
PAGE_LABELS = {'play': 'Play', 'guide': 'Player Guide'}


def page_at(pos):
  """Return the selected page for a logical menu click, if any."""
  return next((page for page, rect in PAGE_RECTS.items()
               if rect.collidepoint(pos)), None)


def draw_menu_tabs(surface, current_page):
  """Keep both destinations visible on every main-menu page."""
  py.draw.rect(surface, (27, 44, 69), BAR_RECT)
  py.draw.line(surface, (99, 208, 236), BAR_RECT.topleft,
               BAR_RECT.topright, 2)
  for page, rect in PAGE_RECTS.items():
    selected = page == current_page
    if selected:
      py.draw.rect(surface, (42, 67, 96), rect.inflate(-6, -8),
                   border_radius=8)
    image = py.font.Font(None, 27).render(
      PAGE_LABELS[page], True,
      (243, 246, 250) if selected else (157, 174, 196))
    surface.blit(image, image.get_rect(center=rect.center))

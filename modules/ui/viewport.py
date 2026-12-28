"""Draw the fixed game layout at any window size without changing hit boxes."""

import pygame as py
from pygame._sdl2.video import Window


LAYOUT_SIZE = (750, 960)
MIN_WINDOW_SIZE = (525, 672)
LETTERBOX_COLOR = (14, 25, 45)


def canvas():
  """Create a logical drawing surface and preserve an existing resized window."""
  if py.display.get_surface() is None:
    py.display.set_mode(LAYOUT_SIZE, py.RESIZABLE)
  enforce_minimum_size()
  return py.Surface(LAYOUT_SIZE)


def enforce_minimum_size():
  """Restore the smallest usable window size after a resize event."""
  surface = py.display.get_surface()
  if surface is None:
    return
  current = surface.get_size()
  minimum = (max(current[0], MIN_WINDOW_SIZE[0]),
             max(current[1], MIN_WINDOW_SIZE[1]))
  if minimum != current:
    Window.from_display_module().size = minimum


def content_rect(window_size):
  """Fit the full layout inside the window while preserving its aspect ratio."""
  width, height = window_size
  if width <= 0 or height <= 0:
    return py.Rect(0, 0, 0, 0)
  scale = min(width / LAYOUT_SIZE[0], height / LAYOUT_SIZE[1])
  fitted_width = max(1, min(width, round(LAYOUT_SIZE[0] * scale)))
  fitted_height = max(1, min(height, round(LAYOUT_SIZE[1] * scale)))
  return py.Rect((width - fitted_width) // 2,
                 (height - fitted_height) // 2,
                 fitted_width, fitted_height)


def logical_pos(pos, surface):
  """Translate window clicks to layout coordinates; ignore letterbox clicks."""
  window = py.display.get_surface()
  if window is None or surface is window:
    return pos
  rect = content_rect(window.get_size())
  if not rect.collidepoint(pos):
    return None
  return ((pos[0] - rect.left) * LAYOUT_SIZE[0] // rect.width,
          (pos[1] - rect.top) * LAYOUT_SIZE[1] // rect.height)


def present(surface):
  """Scale the logical frame and display it, including animation frames."""
  enforce_minimum_size()
  window = py.display.get_surface()
  if window is None:
    return
  if surface is not window:
    rect = content_rect(window.get_size())
    window.fill(LETTERBOX_COLOR)
    if rect.width and rect.height:
      frame = (surface if rect.size == surface.get_size() else
               py.transform.smoothscale(surface, rect.size))
      window.blit(frame, rect.topleft)
  py.display.flip()

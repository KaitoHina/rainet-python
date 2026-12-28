"""Draw the fixed game layout at any window size without changing hit boxes."""

import pygame as py


LAYOUT_SIZE = (750, 890)
MIN_WINDOW_SIZE = (525, 623)
LETTERBOX_COLOR = (14, 25, 45)
RESIZE_EVENTS = (py.VIDEORESIZE, py.WINDOWRESIZED, py.WINDOWSIZECHANGED)
_window_size = None


def canvas():
  """Create a logical drawing surface and preserve an existing resized window."""
  global _window_size
  if py.display.get_surface() is None:
    py.display.set_mode(LAYOUT_SIZE, py.RESIZABLE)
  current = py.display.get_surface().get_size()
  if current[0] < MIN_WINDOW_SIZE[0] or current[1] < MIN_WINDOW_SIZE[1]:
    py.display.set_mode(MIN_WINDOW_SIZE, py.RESIZABLE)
  _window_size = py.display.get_surface().get_size()
  return py.Surface(LAYOUT_SIZE)


def resize_window(event):
  """Keep the native window's aspect ratio when a user resizes either edge."""
  if event.type not in RESIZE_EVENTS:
    return False
  window = py.display.get_surface()
  if window is None:
    return False
  global _window_size
  previous = _window_size or window.get_size()
  requested = (getattr(event, 'w', getattr(event, 'x', window.get_width())),
               getattr(event, 'h', getattr(event, 'y', window.get_height())))
  if requested[0] <= 0 or requested[1] <= 0:
    return True
  if requested[0] != previous[0]:
    width = max(requested[0], MIN_WINDOW_SIZE[0])
    target = (width, round(width * LAYOUT_SIZE[1] / LAYOUT_SIZE[0]))
  else:
    height = max(requested[1], MIN_WINDOW_SIZE[1])
    target = (round(height * LAYOUT_SIZE[0] / LAYOUT_SIZE[1]), height)
  if window.get_size() != target:
    py.display.set_mode(target, py.RESIZABLE)
  _window_size = target
  return True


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
  window = py.display.get_surface()
  if window is None:
    return
  if window.get_width() <= 0 or window.get_height() <= 0:
    return
  if surface is not window:
    rect = content_rect(window.get_size())
    window.fill(LETTERBOX_COLOR)
    if rect.width and rect.height:
      frame = (surface if rect.size == surface.get_size() else
               py.transform.smoothscale(surface, rect.size))
      window.blit(frame, rect.topleft)
  py.display.flip()

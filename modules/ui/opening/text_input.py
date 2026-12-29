"""Reusable single-line text input with cursor, selection, clipboard, and undo/redo."""

from __future__ import annotations

import pygame as py

from ..text import name_font


_fallback_clipboard = ''


def clipboard_set(text: str) -> None:
  """Copy UTF-8 text to SDL clipboard with an in-process fallback."""
  global _fallback_clipboard
  _fallback_clipboard = text
  try:
    if not py.scrap.get_init():
      py.scrap.init()
    py.scrap.put(py.SCRAP_TEXT, text.encode('utf-8'))
  except Exception:
    pass


def clipboard_get() -> str:
  """Read UTF-8 text from SDL clipboard, falling back when unavailable."""
  try:
    if not py.scrap.get_init():
      py.scrap.init()
    raw = py.scrap.get(py.SCRAP_TEXT)
    if raw:
      return raw.decode('utf-8', errors='ignore').rstrip('\x00')
  except Exception:
    pass
  return _fallback_clipboard


class TextInputState:
  """Single-line editable text state shared by menu and profile inputs."""

  def __init__(self, initial_text: str = '', *, max_length: int = 10):
    self.max_length = max_length
    self.text = str(initial_text)[:max_length]
    self.focused = False
    self.cursor = len(self.text)
    self.anchor = len(self.text)
    self._undo_stack: list[tuple[str, int, int]] = []
    self._redo_stack: list[tuple[str, int, int]] = []

  @property
  def has_selection(self) -> bool:
    return self.cursor != self.anchor

  @property
  def selection_range(self) -> tuple[int, int]:
    return (min(self.cursor, self.anchor), max(self.cursor, self.anchor))

  @property
  def selected_text(self) -> str:
    start, end = self.selection_range
    return self.text[start:end]

  def set_text(self, value: str, *, clear_history: bool = False) -> None:
    self.text = str(value)[:self.max_length]
    self.cursor = min(self.cursor, len(self.text))
    self.anchor = self.cursor
    if clear_history:
      self._undo_stack.clear()
      self._redo_stack.clear()

  def focus(self, focused: bool) -> None:
    self.focused = bool(focused)
    if self.focused:
      self.anchor = 0
      self.cursor = len(self.text)
      py.key.start_text_input()
    else:
      self.anchor = self.cursor
      py.key.stop_text_input()

  def _push_undo(self) -> None:
    self._undo_stack.append((self.text, self.cursor, self.anchor))
    self._redo_stack.clear()

  def insert_text(self, incoming: str) -> bool:
    if not self.focused or not incoming:
      return False
    filtered = ''.join(char for char in incoming
                       if char.isprintable() and char not in '\r\n\t')
    if not filtered:
      return False
    start, end = self.selection_range
    remaining = self.max_length - (len(self.text) - (end - start))
    if remaining <= 0:
      return False
    to_insert = filtered[:remaining]
    if not to_insert:
      return False
    self._push_undo()
    self.text = self.text[:start] + to_insert + self.text[end:]
    self.cursor = self.anchor = start + len(to_insert)
    return True

  def backspace(self) -> bool:
    if not self.focused:
      return False
    if self.has_selection:
      start, end = self.selection_range
      self._push_undo()
      self.text = self.text[:start] + self.text[end:]
      self.cursor = self.anchor = start
      return True
    if self.cursor <= 0:
      return False
    self._push_undo()
    self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
    self.cursor = self.anchor = self.cursor - 1
    return True

  def delete(self) -> bool:
    if not self.focused:
      return False
    if self.has_selection:
      start, end = self.selection_range
      self._push_undo()
      self.text = self.text[:start] + self.text[end:]
      self.cursor = self.anchor = start
      return True
    if self.cursor >= len(self.text):
      return False
    self._push_undo()
    self.text = self.text[:self.cursor] + self.text[self.cursor + 1:]
    self.anchor = self.cursor
    return True

  def move_cursor(self, position: int, *, select: bool = False) -> None:
    self.cursor = max(0, min(len(self.text), position))
    if not select:
      self.anchor = self.cursor

  def move_left(self, *, select: bool = False) -> None:
    if not select and self.has_selection:
      start, _ = self.selection_range
      self.cursor = self.anchor = start
    else:
      self.move_cursor(self.cursor - 1, select=select)

  def move_right(self, *, select: bool = False) -> None:
    if not select and self.has_selection:
      _, end = self.selection_range
      self.cursor = self.anchor = end
    else:
      self.move_cursor(self.cursor + 1, select=select)

  def select_all(self) -> None:
    self.anchor = 0
    self.cursor = len(self.text)

  def copy(self) -> str:
    if not self.has_selection:
      return ''
    copied = self.selected_text
    clipboard_set(copied)
    return copied

  def cut(self) -> str:
    if not self.focused or not self.has_selection:
      return ''
    copied = self.copy()
    start, end = self.selection_range
    self._push_undo()
    self.text = self.text[:start] + self.text[end:]
    self.cursor = self.anchor = start
    return copied

  def paste(self) -> bool:
    if not self.focused:
      return False
    return self.insert_text(clipboard_get())

  def undo(self) -> bool:
    if not self.focused or not self._undo_stack:
      return False
    self._redo_stack.append((self.text, self.cursor, self.anchor))
    self.text, self.cursor, self.anchor = self._undo_stack.pop()
    return True

  def redo(self) -> bool:
    if not self.focused or not self._redo_stack:
      return False
    self._undo_stack.append((self.text, self.cursor, self.anchor))
    self.text, self.cursor, self.anchor = self._redo_stack.pop()
    return True

  def handle_keydown(self, key: int, mod: int = 0) -> str | None:
    """Process one KEYDOWN while focused.

    Returns ``'edited'``, ``'consumed'``, ``'submit'``, ``'cancel'``, or ``None``.
    """
    if not self.focused:
      return None
    cmd = bool(mod & (py.KMOD_CTRL | py.KMOD_META))
    shift = bool(mod & py.KMOD_SHIFT)
    if cmd:
      if key == py.K_a:
        self.select_all()
        return 'consumed'
      if key == py.K_c:
        self.copy()
        return 'consumed'
      if key == py.K_x:
        return 'edited' if self.cut() else 'consumed'
      if key == py.K_v:
        return 'edited' if self.paste() else 'consumed'
      if key == py.K_z:
        changed = self.redo() if shift else self.undo()
        return 'edited' if changed else 'consumed'
      if key == py.K_y:
        return 'edited' if self.redo() else 'consumed'
      if key == py.K_LEFT:
        self.move_cursor(0, select=shift)
        return 'consumed'
      if key == py.K_RIGHT:
        self.move_cursor(len(self.text), select=shift)
        return 'consumed'
    if key == py.K_LEFT:
      self.move_left(select=shift)
      return 'consumed'
    if key == py.K_RIGHT:
      self.move_right(select=shift)
      return 'consumed'
    if key in (py.K_HOME, py.K_UP):
      self.move_cursor(0, select=shift)
      return 'consumed'
    if key in (py.K_END, py.K_DOWN):
      self.move_cursor(len(self.text), select=shift)
      return 'consumed'
    if key == py.K_BACKSPACE:
      return 'edited' if self.backspace() else 'consumed'
    if key == py.K_DELETE:
      return 'edited' if self.delete() else 'consumed'
    if key == py.K_RETURN:
      return 'submit'
    if key == py.K_ESCAPE:
      return 'cancel'
    return None

  def _fitted_font(self, text: str, max_width: int, max_size: int, min_size: int):
    font = name_font(max_size)
    for size in range(max_size, min_size - 1, -1):
      font = name_font(size)
      if font.size(text)[0] <= max_width:
        break
    return font

  def index_at_pos(self, pos: tuple[int, int], rect: py.Rect, *,
                   max_font_size: int = 26, min_font_size: int = 12,
                   padding: int = 14) -> int:
    """Return the character boundary index closest to the clicked x position."""
    font = self._fitted_font(self.text or ' ', rect.width - padding,
                             max_font_size, min_font_size)
    total_w = font.size(self.text)[0]
    start_x = rect.centerx - total_w // 2
    best_index = 0
    best_dist = abs(pos[0] - start_x)
    for idx in range(1, len(self.text) + 1):
      cx = start_x + font.size(self.text[:idx])[0]
      dist = abs(pos[0] - cx)
      if dist < best_dist:
        best_dist = dist
        best_index = idx
    return best_index

  def click_in_rect(self, pos: tuple[int, int], rect: py.Rect, *,
                    max_font_size: int = 26, min_font_size: int = 12,
                    padding: int = 14, select: bool = False) -> None:
    """Focus on first click; reposition caret (or extend selection) when focused."""
    if not self.focused:
      self.focus(True)
      return
    idx = self.index_at_pos(pos, rect, max_font_size=max_font_size,
                            min_font_size=min_font_size, padding=padding)
    self.cursor = idx
    if not select:
      self.anchor = idx

  def drag_in_rect(self, pos: tuple[int, int], rect: py.Rect, *,
                   max_font_size: int = 26, min_font_size: int = 12,
                   padding: int = 14) -> None:
    """Extend text selection while dragging the mouse inside a focused field."""
    if not self.focused:
      return
    self.cursor = self.index_at_pos(pos, rect, max_font_size=max_font_size,
                                    min_font_size=min_font_size,
                                    padding=padding)

  def draw(self, surface, rect: py.Rect, placeholder: str, *,
           max_font_size: int = 26, min_font_size: int = 12,
           padding: int = 14,
           text_color=(243, 246, 250), muted_color=(157, 174, 196),
           selection_color=(64, 126, 198), caret_color=(99, 208, 236)) -> None:
    if not self.text and not self.focused:
      font = self._fitted_font(placeholder, rect.width - padding,
                               max_font_size, min_font_size)
      img = font.render(placeholder, True, muted_color)
      surface.blit(img, img.get_rect(center=rect.center))
      return

    font = self._fitted_font(self.text or ' ', rect.width - padding,
                             max_font_size, min_font_size)
    total_w, total_h = font.size(self.text)
    text_x = rect.centerx - total_w // 2
    text_y = rect.centery - total_h // 2

    if self.focused and self.has_selection:
      sel_start, sel_end = self.selection_range
      x0 = text_x + font.size(self.text[:sel_start])[0]
      x1 = text_x + font.size(self.text[:sel_end])[0]
      sel_rect = py.Rect(x0, text_y + 1, max(2, x1 - x0), total_h - 2)
      py.draw.rect(surface, selection_color, sel_rect, border_radius=4)

    if self.text:
      img = font.render(self.text, True, text_color)
      surface.blit(img, (text_x, text_y))

    if self.focused:
      caret_x = text_x + font.size(self.text[:self.cursor])[0]
      py.draw.line(surface, caret_color,
                   (caret_x, rect.top + 8), (caret_x, rect.bottom - 8), 2)

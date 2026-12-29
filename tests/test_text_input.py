"""Tests for single-line text editing (cursor, selection, clipboard, undo/redo)."""

import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.ui.opening.menu_tabs import PAGE_RECTS
from modules.ui.opening.profile_page import (
  PROFILE_NAME_RECT,
  PROFILE_SAVE_RECT,
  ProfilePage,
)
from modules.ui.opening.setup import (
  MATCH_NAME_RECT,
  OpeningSelection,
  choose_human_opening,
  choose_match_opening,
  name_rect,
  slot_rects,
)
from modules.ui.opening.text_input import TextInputState
from modules.ui.preferences import UserProfile


class TextInputStateTests(unittest.TestCase):
  def setUp(self):
    py.init()
    self.screen = py.display.set_mode((750, 890))

  def test_arrow_keys_move_cursor_and_edit_in_middle(self):
    field = TextInputState('abcde', max_length=10)
    field.focus(True)
    # First focus selects all; pressing Right collapses to end.
    self.assertEqual(field.selection_range, (0, 5))
    self.assertEqual(field.handle_keydown(py.K_RIGHT), 'consumed')
    self.assertEqual((field.cursor, field.anchor), (5, 5))

    field.handle_keydown(py.K_LEFT)
    field.handle_keydown(py.K_LEFT)
    self.assertEqual(field.cursor, 3)

    self.assertTrue(field.insert_text('XY'))
    self.assertEqual(field.text, 'abcXYde')
    self.assertEqual(field.cursor, 5)

    self.assertEqual(field.handle_keydown(py.K_BACKSPACE), 'edited')
    self.assertEqual(field.text, 'abcXde')
    self.assertEqual(field.handle_keydown(py.K_DELETE), 'edited')
    self.assertEqual(field.text, 'abcXe')

    field.handle_keydown(py.K_HOME)
    self.assertEqual(field.cursor, 0)
    field.handle_keydown(py.K_END)
    self.assertEqual(field.cursor, 5)
    field.handle_keydown(py.K_LEFT, py.KMOD_META)
    self.assertEqual(field.cursor, 0)
    field.handle_keydown(py.K_RIGHT, py.KMOD_CTRL)
    self.assertEqual(field.cursor, 5)

  def test_selection_copy_cut_paste_and_max_length(self):
    field = TextInputState('Okabe', max_length=10)
    field.focus(True)
    field.handle_keydown(py.K_RIGHT)  # collapse to end
    field.handle_keydown(py.K_LEFT, py.KMOD_SHIFT)
    field.handle_keydown(py.K_LEFT, py.KMOD_SHIFT)
    self.assertEqual(field.selected_text, 'be')

    # Copy 'be'
    self.assertEqual(field.handle_keydown(py.K_c, py.KMOD_CTRL), 'consumed')
    field.handle_keydown(py.K_END)
    # Paste 'be' -> 'Okabebe'
    self.assertEqual(field.handle_keydown(py.K_v, py.KMOD_CTRL), 'edited')
    self.assertEqual(field.text, 'Okabebe')

    # Select all + Cut
    self.assertEqual(field.handle_keydown(py.K_a, py.KMOD_META), 'consumed')
    self.assertEqual(field.selected_text, 'Okabebe')
    self.assertEqual(field.handle_keydown(py.K_x, py.KMOD_META), 'edited')
    self.assertEqual(field.text, '')

    # Paste twice -> truncated to 10 chars ('OkabebeOka')
    self.assertEqual(field.handle_keydown(py.K_v, py.KMOD_META), 'edited')
    self.assertEqual(field.handle_keydown(py.K_v, py.KMOD_META), 'edited')
    self.assertEqual(field.text, 'OkabebeOka')
    self.assertEqual(len(field.text), 10)

  def test_undo_and_redo_shortcuts(self):
    field = TextInputState('Hi', max_length=10)
    field.focus(True)
    field.handle_keydown(py.K_RIGHT)
    field.insert_text('!')
    field.insert_text('?')
    self.assertEqual(field.text, 'Hi!?')

    # Undo twice with Ctrl+Z and Cmd+Z
    self.assertEqual(field.handle_keydown(py.K_z, py.KMOD_CTRL), 'edited')
    self.assertEqual(field.text, 'Hi!')
    self.assertEqual(field.handle_keydown(py.K_z, py.KMOD_META), 'edited')
    self.assertEqual(field.text, 'Hi')

    # Redo with Cmd+Shift+Z and Ctrl+Y
    self.assertEqual(
      field.handle_keydown(py.K_z, py.KMOD_META | py.KMOD_SHIFT), 'edited',
    )
    self.assertEqual(field.text, 'Hi!')
    self.assertEqual(field.handle_keydown(py.K_y, py.KMOD_CTRL), 'edited')
    self.assertEqual(field.text, 'Hi!?')

    # New edit clears redo stack
    field.handle_keydown(py.K_z, py.KMOD_CTRL)
    field.insert_text('Z')
    self.assertEqual(field.text, 'Hi!Z')
    self.assertFalse(field.redo())

  def test_click_drag_and_draw_selection(self):
    field = TextInputState('Player', max_length=10)
    rect = py.Rect(100, 100, 200, 44)
    field.draw(self.screen, rect, 'Name')

    # First click focuses and selects all.
    field.click_in_rect(rect.center, rect)
    self.assertTrue(field.focused)
    self.assertEqual(field.selected_text, 'Player')
    field.draw(self.screen, rect, 'Name')

    # Second click near left edge moves caret to index 0; dragging to right selects all.
    field.click_in_rect((rect.left + 2, rect.centery), rect)
    self.assertEqual((field.cursor, field.anchor), (0, 0))
    field.drag_in_rect((rect.right - 2, rect.centery), rect)
    self.assertEqual(field.selected_text, 'Player')
    field.draw(self.screen, rect, 'Name')


class MenuAndProfileTextInputTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.settings_path = Path(temp.name) / 'user_settings.json'
    self.profile_path = Path(temp.name) / 'user_profile.json'
    for target, value in (
      ('modules.ui.preferences.SETTINGS_PATH', self.settings_path),
      ('modules.ui.preferences.PROFILE_PATH', self.profile_path),
    ):
      patcher = patch(target, value)
      patcher.start()
      self.addCleanup(patcher.stop)
    py.init()
    self.screen = py.display.set_mode((750, 890))

  def test_main_menu_name_box_supports_arrows_copy_paste_undo_redo(self):
    player = Player('classic', 'Alice', 'yellow')
    events = [
      py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=MATCH_NAME_RECT.center),
      py.event.Event(py.KEYDOWN, key=py.K_RIGHT, mod=0),
      py.event.Event(py.KEYDOWN, key=py.K_LEFT, mod=py.KMOD_SHIFT),
      py.event.Event(py.KEYDOWN, key=py.K_LEFT, mod=py.KMOD_SHIFT),
      py.event.Event(py.KEYDOWN, key=py.K_c, mod=py.KMOD_CTRL),
      py.event.Event(py.KEYDOWN, key=py.K_END, mod=0),
      py.event.Event(py.KEYDOWN, key=py.K_v, mod=py.KMOD_CTRL),  # 'Alicece'
      py.event.Event(py.KEYDOWN, key=py.K_z, mod=py.KMOD_CTRL),  # 'Alice'
      py.event.Event(py.KEYDOWN, key=py.K_y, mod=py.KMOD_CTRL),  # 'Alicece'
      py.event.Event(py.KEYDOWN, key=py.K_RETURN, mod=0),  # unfocus
      *[py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=py.Rect(r).center)
        for r in slot_rects('yellow')],
      py.event.Event(py.KEYDOWN, key=py.K_RETURN, mod=0),  # start
    ]
    with patch('pygame.event.get', return_value=events):
      choose_match_opening(self.screen, player)
    self.assertEqual(player.name, 'Alicece')

  def test_pvp_human_opening_name_box_supports_cursor_and_undo(self):
    player = Player('classic', 'Blue', 'blue')
    field = name_rect('blue')
    events = [
      py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=field.center),
      py.event.Event(py.KEYDOWN, key=py.K_RIGHT, mod=0),
      py.event.Event(py.KEYDOWN, key=py.K_LEFT, mod=0),
      py.event.Event(py.TEXTINPUT, text='X'),  # 'BluXe'
      py.event.Event(py.KEYDOWN, key=py.K_z, mod=py.KMOD_META),  # 'Blue'
      py.event.Event(py.KEYDOWN, key=py.K_z,
                     mod=py.KMOD_META | py.KMOD_SHIFT),  # 'BluXe'
      py.event.Event(py.KEYDOWN, key=py.K_RETURN, mod=0),
      *[py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=py.Rect(r).center)
        for r in slot_rects('blue')],
      py.event.Event(py.KEYDOWN, key=py.K_RETURN, mod=0),
    ]
    with patch('pygame.event.get', return_value=events):
      choose_human_opening(self.screen, player)
    self.assertEqual(player.name, 'BluXe')

  def test_profile_page_name_box_supports_selection_and_shortcuts(self):
    page = ProfilePage(UserProfile(name='Mayuri'), path=self.profile_path)
    page.click(PROFILE_NAME_RECT.center)
    page.handle_key(py.K_RIGHT, 0)
    page.handle_key(py.K_LEFT, py.KMOD_SHIFT)
    page.handle_key(py.K_LEFT, py.KMOD_SHIFT)
    page.handle_key(py.K_x, py.KMOD_CTRL)  # 'Mayu'
    self.assertEqual(page.draft_name, 'Mayu')
    page.handle_key(py.K_z, py.KMOD_CTRL)  # 'Mayuri'
    self.assertEqual(page.draft_name, 'Mayuri')
    page.handle_key(py.K_y, py.KMOD_CTRL)  # 'Mayu'
    self.assertEqual(page.draft_name, 'Mayu')

    # Verify through choose_match_opening event loop too
    player = Player('classic', 'Yellow', 'yellow')
    events = [
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['profile'].center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PROFILE_NAME_RECT.center),
      py.event.Event(py.TEXTINPUT, text='Kurisu'),
      py.event.Event(py.KEYDOWN, key=py.K_LEFT, mod=0),
      py.event.Event(py.TEXTINPUT, text='1'),  # 'Kuris1u'
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PROFILE_SAVE_RECT.center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['play'].center),
      *[py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=py.Rect(r).center)
        for r in slot_rects('yellow')],
      py.event.Event(py.KEYDOWN, key=py.K_RETURN, mod=0),
    ]
    with patch('pygame.event.get', return_value=events):
      choose_match_opening(self.screen, player)
    self.assertEqual(player.name, 'Kuris1u')


if __name__ == '__main__':
  unittest.main()

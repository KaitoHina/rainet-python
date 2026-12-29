"""UI tests for the Player Profile menu page and default player name persistence."""

import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.ui.menu import run_menu
from modules.ui.opening.menu_tabs import PAGE_RECTS
from modules.ui.opening.profile_page import (
  PROFILE_NAME_RECT,
  PROFILE_SAVE_RECT,
  ProfilePage,
)
from modules.ui.opening.setup import choose_match_opening, slot_rects
from modules.ui.preferences import UserProfile, load_profile


class ProfileUiTests(unittest.TestCase):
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

  def test_profile_tab_saves_name_syncs_play_page_and_loads_on_next_launch(self):
    player = Player('classic', 'Yellow', 'yellow')
    events = [
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['profile'].center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PROFILE_NAME_RECT.center),
      py.event.Event(py.TEXTINPUT, text='Okabe'),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PROFILE_SAVE_RECT.center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['play'].center),
      *[py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=py.Rect(r).center)
        for r in slot_rects('yellow')],
      py.event.Event(py.KEYDOWN, key=py.K_RETURN),
    ]
    with patch('pygame.event.get', return_value=events):
      choose_match_opening(self.screen, player)

    self.assertEqual(player.name, 'Okabe')
    self.assertEqual(load_profile(self.profile_path), UserProfile(name='Okabe'))

    # Next run_menu() launch uses the saved profile name automatically.
    with patch('modules.ui.menu.choose_match_opening',
               side_effect=SystemExit) as choose:
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(choose.call_args.args[1].name, 'Okabe')

  def test_profile_page_escape_unfocuses_without_quitting_and_renders(self):
    page = ProfilePage(UserProfile(name='Old'), path=self.profile_path)
    self.assertEqual(page.click(PROFILE_NAME_RECT.center), 'focus')
    self.assertTrue(page.focused)
    self.assertEqual(page.handle_key(py.K_ESCAPE), 'consumed')
    self.assertFalse(page.focused)

    page.click(PROFILE_NAME_RECT.center)
    page.type_text('Daru')
    self.assertEqual(page.handle_key(py.K_RETURN), ('saved', 'Daru'))
    self.assertTrue(page.saved_notice)
    page.draw(self.screen, 'cht')
    page.draw(self.screen, 'chs')
    page.draw(self.screen, 'en')


if __name__ == '__main__':
  unittest.main()

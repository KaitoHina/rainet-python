"""UI tests for the Player Profile menu page and default player name persistence."""

import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.match_log import (
  MatchRecord,
  opponent_win_stats,
  save_match_record,
)
from modules.core.player import Player
from modules.ui.menu import run_menu
from modules.ui.opening.menu_tabs import PAGE_RECTS
from modules.ui.opening.profile_page import (
  PROFILE_NAME_RECT,
  PROFILE_SAVE_RECT,
  ProfilePage,
  _format_win_rate,
)
from modules.ui.opening.setup import choose_match_opening, slot_rects
from modules.ui.preferences import UserProfile, load_profile


class ProfileUiTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.settings_path = Path(temp.name) / 'user_settings.json'
    self.profile_path = Path(temp.name) / 'user_profile.json'
    self.logs_dir = Path(temp.name) / 'match_logs'
    for target, value in (
      ('modules.ui.preferences.SETTINGS_PATH', self.settings_path),
      ('modules.ui.preferences.PROFILE_PATH', self.profile_path),
      ('modules.core.match_log.MATCH_LOGS_DIR', self.logs_dir),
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

  def test_profile_page_calculates_and_renders_win_rates_against_random_and_recursion(self):
    def make_record(rec_id, *, y_kind, b_kind, winner_color, parent_id=None):
      skills = ['lb', 'fw', 'vc', '404']
      return MatchRecord(
        id=rec_id,
        created_at='2026-12-29 10:00:00',
        ruleset='classic',
        initial_view='yellow',
        yellow={
          'name': 'Y', 'is_human': y_kind == 'human', 'kind': y_kind,
          'piece_init': 'llllvvvv', 'selected_skills': skills,
        },
        blue={
          'name': 'B', 'is_human': b_kind == 'human', 'kind': b_kind,
          'piece_init': 'vvvvllll', 'selected_skills': skills,
        },
        actions=(),
        winner_color=winner_color,
        winner_name='Y' if winner_color == 'yellow' else 'B',
        reason='win',
        resigned_color=None,
        message='',
        parent_id=parent_id,
      )

    # Human vs Random: 2 wins (1 as yellow, 1 as blue), 1 loss -> 2/3 (66.7%)
    save_match_record(make_record('r1', y_kind='human', b_kind='random', winner_color='yellow'), self.logs_dir)
    save_match_record(make_record('r2', y_kind='random', b_kind='human', winner_color='blue'), self.logs_dir)
    save_match_record(make_record('r3', y_kind='human', b_kind='random', winner_color='blue'), self.logs_dir)
    # Undo branch sub-log should NOT inflate win rate.
    save_match_record(make_record('r3_sub', y_kind='human', b_kind='random', winner_color='yellow', parent_id='r3'), self.logs_dir)
    # Human vs Recursion: 1 win, 1 loss -> 1/2 (50%)
    save_match_record(make_record('rec1', y_kind='human', b_kind='recursion', winner_color='yellow'), self.logs_dir)
    save_match_record(make_record('rec2', y_kind='recursion', b_kind='human', winner_color='yellow'), self.logs_dir)
    # PvP match should be ignored.
    save_match_record(make_record('pvp1', y_kind='human', b_kind='human', winner_color='yellow'), self.logs_dir)

    page = ProfilePage(UserProfile(name='KaitoHina'),
                       path=self.profile_path, records_dir=self.logs_dir)
    self.assertEqual(page.stats, {'random': (2, 3), 'recursion': (1, 2)})
    self.assertEqual(_format_win_rate(2, 3), '66.7%')
    self.assertEqual(_format_win_rate(1, 2), '50%')
    self.assertEqual(_format_win_rate(0, 0), '—')

    # Verify rendering across all languages with populated stats.
    page.draw(self.screen, 'cht')
    page.draw(self.screen, 'chs')
    page.draw(self.screen, 'en')

    # Adding another win updates stats upon reload_stats().
    save_match_record(make_record('rec3', y_kind='human', b_kind='recursion', winner_color='yellow'), self.logs_dir)
    page.reload_stats()
    self.assertEqual(page.stats['recursion'], (2, 3))
    self.assertEqual(
      opponent_win_stats([make_record('a', y_kind='random', b_kind='recursion', winner_color='yellow')]),
      {'random': (0, 0), 'recursion': (0, 0)},
    )


if __name__ == '__main__':
  unittest.main()

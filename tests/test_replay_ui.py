"""UI tests for the Match Records menu page and step-by-step Replay viewer."""

import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.game import Game
from modules.core.match_log import (
  build_match_record,
  load_match_records,
  save_match_record,
)
from modules.core.move import Move
from modules.core.player import Player
from modules.ui.battle.battle_controls import (OPTIONS_BUTTON_RECT,
                                        OPTION_ROW_HEIGHT,
                                        SKILLS_BUTTON_RECT,
                                        VIEW_CHOICES_RECT)
from modules.ui.battle.replay import (
  NEXT_BUTTON_RECT,
  PREV_BUTTON_RECT,
  REPLAY_OPTIONS_PANEL_RECT,
  ReplayViewer,
)
from modules.ui.opening.menu_tabs import PAGE_RECTS
from modules.ui.opening.records_page import FILTER_RECTS, RecordsPage
from modules.ui.opening.setup import choose_match_opening, slot_rects


class ReplayUiTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.logs_dir = Path(temp.name) / 'match_logs'
    self.settings_path = Path(temp.name) / 'user_settings.json'
    self.profile_path = Path(temp.name) / 'user_profile.json'
    for target, value in (
      ('modules.core.match_log.MATCH_LOGS_DIR', self.logs_dir),
      ('modules.ui.preferences.SETTINGS_PATH', self.settings_path),
      ('modules.ui.preferences.PROFILE_PATH', self.profile_path),
    ):
      patcher = patch(target, value)
      patcher.start()
      self.addCleanup(patcher.stop)
    py.init()
    self.screen = py.display.set_mode((750, 890))

  def _make_sample_records(self):
    modern = Game(
      Player('modern', 'Alice', 'yellow', 'llllvvvv', ('lb', 'fw', 'sb', 'za', '404')),
      Player('modern', 'CPU', 'blue', 'vvvvllll', ('lb', 'fw', 'sb', 'za', '404')),
    )
    modern.apply_move(Move((8, 0), (7, 0)))
    modern.apply_skill('za', (1, 0))
    modern.apply_skill('404', (8, 1), (8, 2), True)
    main_rec = build_match_record(
      modern, initial_view='yellow', winner_color='yellow',
      winner_name='Alice', reason='give_up', resigned_color='blue',
      message='Alice wins (CPU gave up)',
      match_id='20261229_091000_main01', created_at='2026-12-29 09:10:00',
    )
    sub_rec = build_match_record(
      modern, initial_view='yellow', winner_color='blue',
      winner_name='CPU', reason='win',
      message='CPU wins', parent_id=main_rec.id, branch_from_turn=2,
      match_id='20261229_091100_sub001', created_at='2026-12-29 09:11:00',
    )
    classic = Game(
      Player('classic', 'P1', 'yellow', 'llllvvvv'),
      Player('classic', 'P2', 'blue', 'vvvvllll'),
    )
    classic.apply_move(Move((8, 0), (7, 0)))
    classic_rec = build_match_record(
      classic, initial_view='blue', winner_color='blue',
      winner_name='P2', reason='win', message='P2 wins',
      match_id='20261229_091500_clas01', created_at='2026-12-29 09:15:00',
    )
    for rec in (main_rec, sub_rec, classic_rec):
      save_match_record(rec, self.logs_dir)
    return main_rec, sub_rec, classic_rec

  def test_records_page_filters_expands_sublogs_and_deletes(self):
    main_rec, sub_rec, classic_rec = self._make_sample_records()
    page = RecordsPage(self.logs_dir)

    # Sub-logs start collapsed under their parent.
    rows = page.visible_rows()
    self.assertEqual([(kind, rec.id, count) for kind, rec, count in rows], [
      ('main', classic_rec.id, 0),
      ('main', main_rec.id, 1),
    ])

    # Expand modern main record's sub-logs via its branch toggle button.
    main_card = page._card_rect(1, 'main')
    toggle_result = page.click(page._toggle_rect(main_card).center)
    self.assertEqual(toggle_result, ('toggle', main_rec.id))
    self.assertEqual([rec.id for _, rec, _ in page.visible_rows()],
                     [classic_rec.id, main_rec.id, sub_rec.id])

    # Filter to classic, then modern.
    page.click(FILTER_RECTS['classic'].center)
    self.assertEqual([rec.id for _, rec, _ in page.visible_rows()],
                     [classic_rec.id])
    page.click(FILTER_RECTS['modern'].center)
    self.assertEqual([rec.id for _, rec, _ in page.visible_rows()],
                     [main_rec.id, sub_rec.id])

    # Clicking the body of a sub-log returns ('replay', sub_rec).
    sub_card = page._card_rect(1, 'sub')
    replay_action = page.click((sub_card.left + 40, sub_card.centery))
    self.assertEqual(replay_action[0], 'replay')
    self.assertEqual(replay_action[1].id, sub_rec.id)

    # Deleting the main log removes both the main log and its sub-log.
    modern_main_card = page._card_rect(0, 'main')
    deleted = page.click(page._delete_rect(modern_main_card).center)
    self.assertEqual(deleted, ('deleted', main_rec.id))
    self.assertEqual([rec.id for rec in load_match_records(self.logs_dir)],
                     [classic_rec.id])
    page.draw(self.screen, 'cht')

  def test_records_tab_launches_replay_and_returns_to_records_tab(self):
    _, _, classic_rec = self._make_sample_records()
    card = RecordsPage._card_rect(0, 'main')
    events = [
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['records'].center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=(card.left + 40, card.centery)),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['play'].center),
      *[py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=py.Rect(r).center)
        for r in slot_rects('yellow')],
      py.event.Event(py.KEYDOWN, key=py.K_RETURN),
    ]
    with patch('pygame.event.get', return_value=events), \
         patch('modules.ui.opening.setup.run_replay') as replay_mock:
      choose_match_opening(self.screen, Player('classic', 'Yellow', 'yellow'))
    replay_mock.assert_called_once()
    self.assertEqual(replay_mock.call_args.args[1].id, classic_rec.id)

  def test_replay_viewer_preserves_initial_view_animates_forward_and_rewinds_skills(self):
    main_rec, _, _ = self._make_sample_records()
    viewer = ReplayViewer(main_rec, language='cht')

    # Starts in original human view (yellow), non-cheat, skills collapsed.
    self.assertEqual((viewer.view, viewer.cheat, viewer.controls.skills_expanded),
                     ('yellow', False, False))
    self.assertEqual((viewer.step, viewer.total), (0, 3))
    self.assertLess(NEXT_BUTTON_RECT.bottom, 103)  # Clear of row-0 modern skill card.

    # Step 1: ordinary move triggers animateMove.
    with patch.object(viewer.game, 'animateMove') as anim_move:
      self.assertTrue(viewer.step_forward(self.screen, animate=True))
    anim_move.assert_called_once()
    self.assertEqual(viewer.step, 1)

    # Step 2: blue ZA triggers rush animateMove and reveals blue's ZA.
    with patch.object(viewer.game, 'animateMove') as anim_move:
      self.assertTrue(viewer.step_forward(self.screen, animate=True))
    self.assertTrue(anim_move.call_args.kwargs.get('rush'))
    self.assertIn('za', viewer.game.revealed_skills['blue'])

    # Step 3: yellow 404 triggers animate404 and displays final give-up result.
    with patch.object(viewer.game, 'animate404') as anim_404:
      self.assertTrue(viewer.step_forward(self.screen, animate=True))
    anim_404.assert_called_once()
    self.assertEqual(viewer.step, 3)
    self.assertEqual(viewer.game.message, main_rec.message)
    self.assertFalse(viewer.step_forward(self.screen, animate=False))

    # Rewinding before blue's ZA hides blue's ZA again.
    self.assertTrue(viewer.step_backward())
    self.assertEqual(viewer.step, 2)
    self.assertTrue(viewer.step_backward())
    self.assertEqual(viewer.step, 1)
    self.assertNotIn('za', viewer.game.revealed_skills['blue'])

    # View, cheat, skills, and Options -> Back controls all respond cleanly.
    viewer.handle_event(py.event.Event(py.KEYDOWN, key=py.K_v), self.screen, animate=False)
    self.assertEqual((viewer.view, viewer.cheat), ('blue', False))
    viewer.handle_event(py.event.Event(py.KEYDOWN, key=py.K_c), self.screen, animate=False)
    self.assertEqual((viewer.view, viewer.cheat), ('god_blue', True))
    # A View submenu side pick keeps 透視 on instead of silently turning it off.
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=OPTIONS_BUTTON_RECT.center),
                        self.screen, animate=False)
    viewer.draw(self.screen)  # sync controls.cheat before clicking the submenu
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=(REPLAY_OPTIONS_PANEL_RECT.centerx,
                                            REPLAY_OPTIONS_PANEL_RECT.top +
                                            OPTION_ROW_HEIGHT + 21)),
                        self.screen, animate=False)
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=(VIEW_CHOICES_RECT.centerx,
                                            VIEW_CHOICES_RECT.top +
                                            OPTION_ROW_HEIGHT // 2)),
                        self.screen, animate=False)
    # Picking Yellow's normal row keeps the view and 透視 as they are;
    # the cheat rows are what switch sides while 透視 is on.
    self.assertEqual((viewer.view, viewer.cheat), ('god_blue', True))
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=(VIEW_CHOICES_RECT.centerx,
                                            VIEW_CHOICES_RECT.top +
                                            OPTION_ROW_HEIGHT * 2 + 21)),
                        self.screen, animate=False)
    self.assertEqual((viewer.view, viewer.cheat), ('god', True))
    viewer.handle_event(py.event.Event(py.KEYDOWN, key=py.K_c), self.screen, animate=False)
    self.assertEqual((viewer.view, viewer.cheat), ('yellow', False))
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=OPTIONS_BUTTON_RECT.center),
                        self.screen, animate=False)  # close Options again
    self.assertFalse(viewer.controls.options_open)
    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=SKILLS_BUTTON_RECT.center),
                        self.screen, animate=False)
    self.assertTrue(viewer.controls.skills_expanded)
    viewer.draw(self.screen)

    viewer.handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                       pos=OPTIONS_BUTTON_RECT.center),
                        self.screen, animate=False)
    self.assertTrue(viewer.controls.options_open)
    back = viewer.handle_event(
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=(REPLAY_OPTIONS_PANEL_RECT.centerx,
                          REPLAY_OPTIONS_PANEL_RECT.top + 20)),
      self.screen, animate=False,
    )
    self.assertEqual(back, 'back')
    self.assertEqual(
      viewer.handle_event(py.event.Event(py.KEYDOWN, key=py.K_q),
                          self.screen, animate=False),
      'back',
    )


if __name__ == '__main__':
  unittest.main()

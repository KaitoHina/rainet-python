"""Keyboard controls and shared presentation state in a headless display."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.match_log import group_match_records, load_match_records
from modules.core.move import Move
from modules.core.player import Player
from modules.ui.main import Main
from modules.ui.i18n import UISettings
from modules.ui.battle.battle_controls import (OPTIONS_BUTTON_RECT,
                                        OPTIONS_PANEL_RECT, OPTION_ROW_HEIGHT,
                                        SKILLS_BUTTON_RECT, MODEL_PANEL_RECT,
                                        DEPTH_MINUS_RECT, DEPTH_PLUS_RECT,
                                        MODEL_CHOICES_RECT,
                                        SKILL_SCOPE_CHOICES_RECT,
                                        VIEW_CHOICES_RECT,
                                        CHEAT_CHOICES_RECT)
from ai.recursion import Recursion
from ai.randomAI import RamdomMove
from ai.rl_player import TrainedPlayer
from modules.rl.action_codec import ModernActionCodec
from modules.ui.opening.setup import BACKGROUND


class KeyboardTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self._match_logs_dir = Path(temp.name) / 'match_logs'
    patcher = patch('modules.core.match_log.MATCH_LOGS_DIR',
                    self._match_logs_dir)
    patcher.start()
    self.addCleanup(patcher.stop)
    py.init()
    py.display.set_mode((750, 890))
    self.main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                     Player('classic', 'Other', 'blue', 'vvvvllll'),
                     view='yellow')

  def test_view_keys_sync_renderer_and_clear_old_selection(self):
    game = self.main.game
    game.clicker.selectPiece(game.board.squares[8][0].piece, [])
    game.clicker.savePlayerClicks(8, 0)
    game.displayOption = True

    self.main._handle_event(py.event.Event(py.KEYDOWN, key=py.K_v))
    self.assertEqual((self.main.view, game.view), ('blue', 'blue'))
    self.assertFalse(game.clicker.selected_piece)
    self.assertEqual(game.clicker.playerClicks, [])
    self.assertFalse(game.displayOption)

    self.main._handle_key(py.K_c)
    self.assertEqual((self.main.view, game.view), ('god_blue', 'god_blue'))
    self.main._handle_key(py.K_c)
    self.assertEqual((self.main.view, game.view), ('blue', 'blue'))

  def test_undo_and_reset_keys_restore_the_visible_game(self):
    game = self.main.game
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    self.main._handle_key(py.K_z)
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)
    self.main._handle_key(py.K_x)
    self.assertEqual(game.turn, 2)
    self.assertIsNotNone(game.board.squares[7][0].piece)
    self.main._handle_key(py.K_z)
    self.assertEqual(game.turn, 1)

    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    with patch('modules.ui.main.os.system') as system:
      reset = self.main._handle_event(py.event.Event(py.KEYDOWN, key=py.K_r))
      with patch('modules.ui.main.os.name', 'nt'):
        self.main._handle_key(py.K_BACKSPACE)
    self.assertTrue(reset)
    self.assertEqual(system.call_args_list[-1].args, ('cls',))
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)

  def test_skills_panel_starts_hidden_and_toggles_from_bottom_button(self):
    game = self.main.game
    self.assertGreaterEqual(SKILLS_BUTTON_RECT.left, 615)
    self.assertLessEqual(SKILLS_BUTTON_RECT.right, 750)
    self.assertLessEqual(py.font.Font(None, 20).size('Hide skills')[0],
                         SKILLS_BUTTON_RECT.width - 42)
    with patch.object(game, 'drawSkills') as draw_skills:
      game.DrawGameState(self.main.screen)
      draw_skills.assert_not_called()
      self.assertEqual(self.main.screen.get_at((700, 400))[:3], BACKGROUND)
      self.main._handle_event(py.event.Event(
        py.MOUSEBUTTONDOWN, button=1, pos=SKILLS_BUTTON_RECT.center))
      game.DrawGameState(self.main.screen)
      draw_skills.assert_called_once()
    self.assertTrue(game.controls.skills_expanded)
    self.main._handle_event(py.event.Event(
      py.MOUSEBUTTONDOWN, button=1, pos=SKILLS_BUTTON_RECT.center))
    self.assertFalse(game.controls.skills_expanded)

  def test_skill_targets_highlight_only_legal_squares_in_either_view(self):
    skills = ('lb', 'fw', 'vc', 'sb', 'rv')
    game = Main(Player('modern', 'Human', 'yellow', 'llllvvvv', skills),
                Player('modern', 'Other', 'blue', 'vvvvllll', skills),
                view='yellow').game
    surface = py.Surface((750, 890))

    def outlined(skill, row, col, view='yellow'):
      game.view = view
      game.useSkill = True
      game.whichSkill = skill
      surface.fill((0, 0, 0))
      game.showMoves(surface)
      screen_row = 9 - row if view == 'blue' else row
      return surface.get_at((64 + col * 70, 95 + screen_row * 70))[:3] == (235, 53, 65)

    self.assertTrue(outlined('lb', 8, 0))
    self.assertFalse(outlined('lb', 1, 0))
    self.assertTrue(outlined('vc', 1, 0))
    self.assertFalse(outlined('vc', 8, 0))
    game.board.squares[1][0].piece.checked = True
    self.assertFalse(outlined('vc', 1, 0))
    self.assertTrue(outlined('rv', 8, 0, 'blue'))
    self.assertFalse(outlined('rv', 1, 0))
    self.assertFalse(outlined('sb', 8, 0))
    game.board.squares[8][0].piece.lb = True
    self.assertTrue(outlined('sb', 8, 0))
    self.assertFalse(outlined('sb', 8, 1))
    game.board.squares[1][0].piece.lb = True
    self.assertTrue(outlined('sb', 1, 0))

  def test_placed_firewall_is_highlighted_and_can_be_cancelled(self):
    game = self.main.game
    self.main.human_input.handle_click((670, 558), 'yellow')
    self.main.human_input.handle_click((64, 620), 'yellow')
    self.assertTrue(game.board.squares[7][0].has_ally_fw('yellow'))
    self.main._finish_action()
    game.next_player()  # Return to yellow after the other player's turn.

    self.main.human_input.handle_click((670, 558), 'yellow')
    self.assertEqual(game.message, 'Click the red FireWall square to remove it')
    surface = py.Surface((750, 890))
    surface.fill((0, 0, 0))
    game.showMoves(surface)
    self.assertEqual(surface.get_at((64, 585))[:3], (235, 53, 65))
    self.assertEqual(surface.get_at((134, 585))[:3], (0, 0, 0))

    self.main.human_input.handle_click((64, 620), 'yellow')
    self.assertFalse(game.board.squares[7][0].has_fw())
    self.assertFalse(game.Yellow.skills['fw'].used)
    self.assertEqual(game.message, 'Human Removed: fw at (7, 0)')

  def test_spent_one_shot_skill_click_does_not_enter_skill_mode(self):
    game = self.main.game
    game.Yellow.skills['vc'].used = True
    game.message = 'ready'
    # Row 7, col 9 is Yellow's VC slot in classic mode: x=31+9*70+10=671, y=98+7*70+10=598
    self.main.human_input.handle_click((671, 598), 'yellow')
    self.assertFalse(game.useSkill)
    self.assertIsNone(game.whichSkill)
    self.assertEqual(game.message, 'ready')

  def test_options_control_actions_and_reset_use_current_controls(self):
    game = self.main.game
    def choose(row):
      if not game.controls.options_open:
        self.main._handle_event(py.event.Event(
          py.MOUSEBUTTONDOWN, button=1, pos=OPTIONS_BUTTON_RECT.center))
      return self.main._handle_event(py.event.Event(
        py.MOUSEBUTTONDOWN, button=1,
        pos=(OPTIONS_PANEL_RECT.centerx, OPTIONS_PANEL_RECT.top + 21 +
             OPTION_ROW_HEIGHT * row)))

    choose(1)
    self.assertTrue(game.controls.view_menu_open)
    self.main._handle_event(py.event.Event(
      py.MOUSEBUTTONDOWN, button=1,
      pos=(VIEW_CHOICES_RECT.centerx,
           VIEW_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21)))
    self.assertEqual(game.view, 'blue')
    self.assertTrue(game.controls.options_open)
    self.assertTrue(game.controls.view_menu_open)
    choose(2)
    self.assertTrue(game.controls.cheat_menu_open)
    self.main._handle_event(py.event.Event(
      py.MOUSEBUTTONDOWN, button=1,
      pos=(CHEAT_CHOICES_RECT.centerx,
           CHEAT_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21)))
    self.assertTrue(self.main.cheat)
    self.assertEqual(game.view, 'god_blue')
    self.assertTrue(game.controls.options_open)
    self.assertTrue(game.controls.cheat_menu_open)
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    choose(3)
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)
    choose(4)  # redo right below undo
    self.assertEqual(game.turn, 2)
    self.assertIsNotNone(game.board.squares[7][0].piece)
    with patch('modules.ui.main.os.system'):
      self.assertTrue(choose(5))
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)
    self.assertFalse(game.gameOver)
    choose(6)
    self.assertTrue(game.gameOver)
    self.assertIn('gave up', game.message)
    self.assertTrue(game.controls.skills_expanded)
    self.assertEqual((self.main.view, game.view), ('god', 'god'))
    with patch('modules.ui.main.os.system'):
      self.main._handle_key(py.K_r)
    self.assertTrue(game.controls.options_open)
    choose(0)
    self.assertTrue(self.main._return_to_menu)

  def test_view_submenu_switches_side_and_keeps_cheat(self):
    main = self.main
    # Cheat off: the two rows are plain sides.
    self.assertFalse(main._handle_control_action(('view_choice', 'blue')))
    self.assertEqual((main.view, main.cheat), ('blue', False))
    self.assertFalse(main._handle_control_action(('view_choice', 'yellow')))
    self.assertEqual((main.view, main.cheat), ('yellow', False))

    # Cheat on: picking a side moves that side's cheat view and keeps 透視.
    main._handle_key(py.K_c)
    self.assertEqual((main.view, main.cheat), ('god', True))
    self.assertFalse(main._handle_control_action(('view_choice', 'blue')))
    self.assertEqual((main.view, main.cheat), ('god_blue', True))
    self.assertFalse(main._handle_control_action(('view_choice', 'yellow')))
    self.assertEqual((main.view, main.cheat), ('god', True))

    # Only the Cheat toggle turns 透視 off, on the current side.
    main._handle_key(py.K_c)
    self.assertEqual((main.view, main.cheat), ('yellow', False))
    main._handle_control_action(('view_choice', 'blue'))
    main._handle_key(py.K_c)
    self.assertEqual((main.view, main.cheat), ('god_blue', True))
    main._handle_key(py.K_c)
    self.assertEqual((main.view, main.cheat), ('blue', False))

    # The View row only names the side; 透視 has its own row.
    self.assertEqual(main.game.controls.view_option_label('en', 'god_blue'),
                     'View: Blue')
    self.assertEqual(main.game.controls.view_option_label('cht', 'god_blue'),
                     '視角: 藍方')

  def test_view_submenu_lists_only_the_two_sides(self):
    controls = self.main.game.controls
    controls.options_open = True
    controls.view_menu_open = True
    surface = py.Surface((750, 890))
    for cheat in (False, True):
      controls.draw(surface, cheat=cheat, view='yellow')
      self.assertEqual(
        controls.click((VIEW_CHOICES_RECT.centerx,
                        VIEW_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21)),
        ('view_choice', 'blue'))
      controls.options_open = True
      controls.view_menu_open = True
    # Third row no longer exists: the click closes the panel.
    controls.draw(surface, cheat=True, view='yellow')
    self.assertEqual(
      controls.click((VIEW_CHOICES_RECT.centerx,
                      VIEW_CHOICES_RECT.top + OPTION_ROW_HEIGHT * 2 + 21)),
      'consumed')
    self.assertFalse(controls.options_open)
    self.assertFalse(controls.view_menu_open)

  def test_model_submenu_changes_recursion_settings_and_switches_ai(self):
    main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                Recursion('classic', 'AI', 'blue', 'vvvvllll', depth=2),
                view='yellow')
    game = main.game
    opponent = game.Blue
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    def press(point):
      main._handle_event(py.event.Event(py.MOUSEBUTTONDOWN,
                                       button=1, pos=point))
    press(OPTIONS_BUTTON_RECT.center)
    press((OPTIONS_PANEL_RECT.centerx,
           OPTIONS_PANEL_RECT.top + OPTION_ROW_HEIGHT * 7 + 21))
    self.assertTrue(game.controls.model_config_open)
    # Clicking the center label leaves depth unchanged; + increases and - decreases.
    press((MODEL_PANEL_RECT.centerx,
           MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT + 21))
    self.assertEqual(opponent.DEPTH, 2)
    press(DEPTH_PLUS_RECT.center)
    self.assertEqual(opponent.DEPTH, 3)
    press(DEPTH_MINUS_RECT.center)
    self.assertEqual(opponent.DEPTH, 2)
    press(DEPTH_PLUS_RECT.center)
    self.assertEqual(opponent.DEPTH, 3)
    press((MODEL_PANEL_RECT.centerx,
           MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT * 2 + 21))
    self.assertTrue(game.controls.skill_scope_open)
    self.assertEqual(opponent.skill_scope, 'all')
    press((SKILL_SCOPE_CHOICES_RECT.centerx,
           SKILL_SCOPE_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21))
    self.assertEqual(opponent.skill_scope, 'reply')
    self.assertTrue(game.controls.options_open)
    self.assertTrue(game.controls.model_config_open)
    self.assertTrue(game.controls.skill_scope_open)
    press((SKILL_SCOPE_CHOICES_RECT.centerx,
           SKILL_SCOPE_CHOICES_RECT.top + 21))
    self.assertEqual(opponent.skill_scope, 'all')
    press((SKILL_SCOPE_CHOICES_RECT.centerx,
           SKILL_SCOPE_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21))
    press((MODEL_PANEL_RECT.centerx, MODEL_PANEL_RECT.top + 21))
    self.assertTrue(game.controls.model_picker_open)
    self.assertFalse(game.controls.skill_scope_open)
    press((MODEL_CHOICES_RECT.centerx, MODEL_CHOICES_RECT.top + 21))
    self.assertIs(game.Blue, opponent)
    self.assertIsInstance(opponent, RamdomMove)
    self.assertTrue(game.controls.options_open)
    self.assertTrue(game.controls.model_config_open)
    self.assertTrue(game.controls.model_picker_open)
    self.assertEqual(game.turn, 2)
    self.assertIsNotNone(game.board.squares[7][0].piece)
    old_environment = Mock()
    opponent._env = old_environment
    press(OPTIONS_BUTTON_RECT.center)  # close the persistent panel
    press(OPTIONS_BUTTON_RECT.center)  # reopen it for the next selection
    press((OPTIONS_PANEL_RECT.centerx,
           OPTIONS_PANEL_RECT.top + OPTION_ROW_HEIGHT * 7 + 21))
    press((MODEL_PANEL_RECT.centerx, MODEL_PANEL_RECT.top + 21))
    press((MODEL_CHOICES_RECT.centerx,
           MODEL_CHOICES_RECT.top + OPTION_ROW_HEIGHT + 21))
    self.assertIs(game.Blue, opponent)
    self.assertIsInstance(opponent, Recursion)
    self.assertEqual((opponent.DEPTH, opponent.skill_scope), (3, 'reply'))
    old_environment.close.assert_called_once_with()
    main._handle_key(py.K_z)
    self.assertEqual(game.turn, 1)
    main._handle_key(py.K_x)
    self.assertEqual(game.turn, 2)

  def test_switching_pve_perspective_moves_ai_policy_to_the_other_side(self):
    main = Main(Recursion('classic', 'AI', 'yellow', 'vvvvllll', depth=1),
                Player('classic', 'Human', 'blue', 'llllvvvv'),
                view='blue')
    game = main.game
    self.assertEqual(main._control_color, 'blue')
    self.assertFalse(game.Yellow.isHuman)

    self.assertTrue(main._set_view('god'))
    self.assertEqual((main.view, game.view, main._control_color),
                     ('god', 'god', 'yellow'))
    self.assertTrue(game.Yellow.isHuman)
    self.assertFalse(game.Blue.isHuman)
    self.assertEqual((game.Yellow.name, game.Blue.name), ('Human', 'AI'))
    self.assertIsInstance(game.Blue, Recursion)
    self.assertTrue(main._turn_is_human())

    self.assertTrue(main._set_view('god_blue'))
    self.assertEqual((main.view, game.view, main._control_color),
                     ('god_blue', 'god_blue', 'blue'))
    self.assertFalse(game.Yellow.isHuman)
    self.assertTrue(game.Blue.isHuman)
    self.assertEqual((game.Yellow.name, game.Blue.name), ('AI', 'Human'))
    self.assertTrue(main._turn_is_human() if game.player.color == 'blue'
                    else not main._turn_is_human())

  def test_in_match_model_tuning_does_not_persist_preferences(self):
    settings = UISettings(recursion_depth=4, skill_scope='all')
    main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                Recursion('classic', 'AI', 'blue', 'vvvvllll', depth=2),
                view='yellow', settings=settings)
    with patch('pathlib.Path.write_text') as write_text:
      main._handle_control_action(('model_depth', 1))
      main._handle_control_action(('skill_scope', 'reply'))
      self.assertEqual((main.game.Blue.DEPTH, main.game.Blue.skill_scope),
                       (3, 'reply'))
      self.assertEqual((settings.recursion_depth, settings.skill_scope),
                       (4, 'all'))
      write_text.assert_not_called()

  def test_model_submenu_opens_beside_its_options_row(self):
    controls = self.main.game.controls
    controls.configure_model('recursion')
    controls.options_open = controls.model_config_open = True
    self.assertEqual(
      MODEL_PANEL_RECT.top,
      OPTIONS_PANEL_RECT.top + OPTION_ROW_HEIGHT * 7)
    # It must not extend above the Options row it belongs to or off-screen.
    self.assertGreaterEqual(MODEL_PANEL_RECT.bottom, MODEL_PANEL_RECT.top)
    self.assertLessEqual(MODEL_PANEL_RECT.bottom, 890)
    controls.model_picker_open = True
    self.assertEqual(controls.model_choices_rect.top, MODEL_PANEL_RECT.top)
    controls.skill_scope_open = True
    self.assertEqual(
      SKILL_SCOPE_CHOICES_RECT.top,
      MODEL_PANEL_RECT.top + OPTION_ROW_HEIGHT * 2)
    self.assertGreaterEqual(SKILL_SCOPE_CHOICES_RECT.bottom,
                            SKILL_SCOPE_CHOICES_RECT.top)

  def test_model_submenu_arrow_is_drawn_without_a_missing_glyph(self):
    controls = self.main.game.controls
    controls.configure_model('recursion')
    controls.options_open = controls.model_config_open = True
    surface = py.Surface((750, 890))
    surface.fill(BACKGROUND)
    controls.draw(surface)
    self.assertEqual(surface.get_at((MODEL_PANEL_RECT.right - 27,
                                     MODEL_PANEL_RECT.top + 21))[:3],
                     (243, 246, 250))

  def test_model_switch_error_preserves_current_opponent_and_match(self):
    main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                Recursion('classic', 'AI', 'blue', 'vvvvllll', depth=2),
                view='yellow')
    game = main.game
    opponent = game.Blue
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    with patch('modules.ui.main.make_opponent',
               side_effect=ValueError('Model uses modern rules')):
      main._switch_model('model', 'bad.zip')
    self.assertIs(game.Blue, opponent)
    self.assertIsInstance(opponent, Recursion)
    self.assertEqual(game.turn, 2)
    self.assertIsNotNone(game.board.squares[7][0].piece)
    self.assertEqual(game.message, 'Model uses modern rules')

  def test_switch_to_ppo_and_back_keeps_match_state(self):
    skills = ('lb', 'fw', 'sb', 'za', '404')
    main = Main(Player('modern', 'Human', 'yellow', 'vvvvllll', skills),
                Recursion('modern', 'AI', 'blue', 'vvvvllll', skills, depth=1),
                view='yellow')
    game = main.game
    opponent = game.Blue
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    model = Mock()
    model.action_space.n = ModernActionCodec.size
    model.rainet_selected_skills = skills
    model.predict.side_effect = lambda observation, action_masks, deterministic: (
      next(index for index, legal in enumerate(action_masks) if legal), None)
    replacement = TrainedPlayer('modern', 'Model', 'blue',
                                selected_skills=skills, model=model)
    path = Path('ai/models/test.zip')
    with patch('ai.rl_player.TrainedPlayer.load', return_value=replacement):
      main._switch_model('model', path)
    self.assertIs(game.Blue, opponent)
    self.assertIsInstance(opponent, TrainedPlayer)
    self.assertEqual(game.turn, 2)
    self.assertIsNotNone(game.board.squares[7][0].piece)
    self.assertTrue(any(opponent.decision(game).values()))
    with patch.object(opponent._env, 'close') as close:
      main._switch_model('recursion', None)
    close.assert_called_once_with()
    self.assertIs(game.Blue, opponent)
    self.assertIsInstance(opponent, Recursion)
    self.assertEqual(game.turn, 2)

  def test_finished_match_stays_visible_and_reveals_both_sides(self):
    game = self.main.game
    self.main._handle_control_action('give_up')
    self.assertFalse(self.main._return_to_menu)
    self.assertTrue(game.gameOver)
    self.assertTrue(self.main.cheat)
    self.assertEqual((self.main.view, game.view), ('god', 'god'))
    with patch.object(game, 'drawSkills') as draw_skills:
      game.DrawGameState(self.main.screen)
      draw_skills.assert_called_once()

  def test_finished_blue_pve_match_keeps_sides_names_and_result_message(self):
    main = Main(Recursion('classic', 'AI', 'yellow', 'vvvvllll', depth=1),
                Player('classic', 'Human', 'blue', 'llllvvvv'),
                view='blue')
    game = main.game
    with patch('modules.ui.main.make_opponent',
               side_effect=ValueError('Incompatible PPO skills')) as factory:
      main._finish_game('Human wins')
    factory.assert_not_called()
    self.assertTrue(game.gameOver)
    self.assertEqual((main.view, game.view), ('god', 'god'))
    self.assertEqual(game.message, 'Human wins')
    self.assertFalse(game.Yellow.isHuman)
    self.assertTrue(game.Blue.isHuman)
    self.assertEqual((game.Yellow.name, game.Blue.name), ('AI', 'Human'))

  def test_winning_move_enters_result_view_and_undo_restores_view(self):
    game = self.main.game
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    game.Yellow.link_eat = 4
    with patch('modules.ui.main.os.system'), \
         patch('pygame.event.get', side_effect=[[], SystemExit]):
      with self.assertRaises(SystemExit):
        self.main.Gback()
    self.assertTrue(game.gameOver)
    self.assertIn('wins', game.message)
    self.assertEqual((self.main.view, game.view), ('god', 'god'))
    self.assertTrue(game.controls.skills_expanded)
    game.Yellow.link_eat = 0
    self.main._handle_key(py.K_z)
    self.assertFalse(game.gameOver)
    self.assertEqual((self.main.view, game.view), ('yellow', 'yellow'))
    self.assertFalse(game.controls.skills_expanded)
    self.assertFalse(self.main.cheat)

  def test_match_log_saves_on_finish_skips_early_quit_and_branches_on_undo(self):
    game = self.main.game
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    # Quitting before match end does not save a log.
    self.main._handle_key(py.K_q)
    self.assertEqual(load_match_records(self._match_logs_dir), [])
    self.main._return_to_menu = False

    # Finishing saves the main log.
    self.main._handle_control_action('give_up')
    records = load_match_records(self._match_logs_dir)
    self.assertEqual(len(records), 1)
    main_record = records[0]
    self.assertIsNone(main_record.parent_id)
    self.assertEqual(main_record.reason, 'give_up')
    self.assertEqual(main_record.resigned_color, 'yellow')

    # Undoing from the finished board and finishing again creates a sub-log.
    self.main._handle_key(py.K_z)
    self.assertFalse(game.gameOver)
    self.assertTrue(game.apply_move(Move((8, 1), (7, 1))))
    self.main._handle_control_action('give_up')
    grouped = group_match_records(load_match_records(self._match_logs_dir))
    self.assertEqual(len(grouped), 1)
    root, children = grouped[0]
    self.assertEqual(root.id, main_record.id)
    self.assertEqual(len(children), 1)
    self.assertEqual(children[0].parent_id, main_record.id)
    self.assertEqual(children[0].branch_from_turn, 1)
    self.assertEqual(children[0].actions[0]['start'], [8, 1])

    # Restarting starts a separate main match.
    with patch('modules.ui.main.os.system'):
      self.main._handle_key(py.K_r)
    self.main._handle_control_action('give_up')
    grouped_after_restart = group_match_records(
      load_match_records(self._match_logs_dir))
    self.assertEqual(len(grouped_after_restart), 2)

if __name__ == '__main__':
  unittest.main()

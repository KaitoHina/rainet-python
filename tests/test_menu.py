"""Opening menu and in-game return controls."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.core.rules import CLASSIC, MODERN
from modules.ui.dropdown import Dropdown, ROW_HEIGHT
from modules.ui.main import Main
from modules.ui.menu import run_menu
from modules.ui.setup import (GAME_MODE_DROPDOWN_RECT,
                              OPPONENT_DROPDOWN_RECT, SETTING_DROPDOWN_RECT,
                              OpeningSelection, SKILL_RECTS,
                              choose_human_opening, choose_match_opening,
                              random_rect, slot_rects)


def dropdown_clicks(rect, row, visible):
  field = py.Rect(rect)
  item = py.Rect(field.left, field.top - (visible - row) * ROW_HEIGHT,
                 field.width, ROW_HEIGHT)
  return [py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=field.center),
          py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=item.center)]


class MenuTests(unittest.TestCase):
  def test_random_formation_button_for_both_players(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    skills = ('lb', 'fw', 'sb', 'za', '404')
    modern = OpeningSelection('modern', skills)
    with patch('modules.ui.setup.random.sample', return_value=(0, 2, 4, 6)):
      modern.randomize_pieces()
    self.assertEqual(modern.result(), ('lvlvlvlv', skills))
    for color in ('yellow', 'blue'):
      with self.subTest(color=color):
        button = random_rect(color)
        b_card = py.Rect(slot_rects(color)[1])
        if color == 'yellow':
          self.assertEqual(button.top, 167)
          self.assertLess(button.bottom, b_card.top)
        else:
          self.assertEqual(button.bottom, 356)
          self.assertGreater(button.top, b_card.bottom)
        self.assertFalse(any(button.colliderect(py.Rect(card))
                             for card in slot_rects(color)))
        clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                 pos=button.center),
                  py.event.Event(py.KEYDOWN, key=py.K_RETURN)]
        with patch('modules.ui.setup.random.sample',
                   return_value=(0, 2, 4, 6)), \
             patch('pygame.event.get', return_value=clicks):
          player = Player('classic', color.title(), color)
          result = (choose_match_opening(screen, player)
                    if color == 'yellow' else
                    choose_human_opening(screen, player))
        self.assertEqual(result[0], 'lvlvlvlv')

  def test_q_returns_from_active_or_finished_match(self):
    for finished in (False, True):
      game = Main(Player('classic', 'Human', 'yellow'),
                  Player('classic', 'Other', 'blue'), view='yellow')
      game.game.gameOver = finished
      with patch('pygame.event.get', return_value=[
          py.event.Event(py.KEYDOWN, key=py.K_q)]):
        self.assertEqual(game.Gback(), 'menu')

  def test_opening_and_opponent_are_selected_on_same_screen(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    for rect in SKILL_RECTS[:5]:
      clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                    pos=py.Rect(rect).center))
    clicks += dropdown_clicks(OPPONENT_DROPDOWN_RECT, 1, 3)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion'))
    self.assertEqual(result, ('llllvvvv',
                              ('lb', 'fw', 'vc', '404', 'rv'),
                              'random', None, MODERN))

  def test_mode_switch_preserves_formation_and_previous_skill_choice(self):
    selection = OpeningSelection('modern')
    for index in range(8):
      selection.click_piece(index)
    for name in ('lb', 'fw', 'sb', 'za', '404'):
      selection.click_skill(name)
    selection.choose_ruleset('classic')
    self.assertEqual(selection.result(),
                     ('llllvvvv', ('lb', 'fw', 'vc', '404')))
    selection.choose_ruleset('modern')
    self.assertEqual(selection.result(),
                     ('llllvvvv', ('lb', 'fw', 'sb', 'za', '404')))

  def test_game_mode_dropdown_changes_the_rules_returned_by_menu(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(GAME_MODE_DROPDOWN_RECT, 0, 2)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'))
    self.assertEqual(result, ('llllvvvv', ('lb', 'fw', 'vc', '404'),
                              'recursion', 4, CLASSIC))

  def test_skill_cards_use_match_artwork(self):
    from modules.ui import setup
    from modules.ui.skill_art import skill_art_path
    py.init()
    py.display.set_mode((750, 960))
    self.assertEqual(skill_art_path('yellow', 'lb'),
                     Path('assets/images/yellow_lb.png'))
    self.assertEqual(skill_art_path('yellow', 'rv'),
                     Path('assets/reference_apk/Grandomverification.png'))
    self.assertEqual(setup.SKILL_ICON_SIZE, (48, 48))
    for name in ('lb', 'fw', 'vc', '404', 'rv', 'za', 'sb'):
      self.assertEqual(setup._skill_icon(name, 'yellow').get_size(),
                       setup.SKILL_ICON_SIZE)

  def test_recursion_depth_is_selected_in_second_dropdown(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(SETTING_DROPDOWN_RECT, 5, 8)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'), initial_depth=4)
    self.assertEqual(result[-3:], ('recursion', 6, CLASSIC))

  def test_model_dropdown_scrolls_to_available_files(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(OPPONENT_DROPDOWN_RECT, 3, 4)
    clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=py.Rect(SETTING_DROPDOWN_RECT).center))
    clicks.append(py.event.Event(py.MOUSEWHEEL, y=-2))
    model_row = py.Rect(SETTING_DROPDOWN_RECT)
    clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=(model_row.centerx,
                                       model_row.top - ROW_HEIGHT // 2)))
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    models = tuple(Path(f'model_{index}.zip') for index in range(7))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion', 'model'),
        model_paths=models)
    self.assertEqual(result[-3:], ('model', models[6], CLASSIC))

  def test_empty_setting_field_stays_closed(self):
    menu = Dropdown(SETTING_DROPDOWN_RECT)
    self.assertTrue(menu.click(py.Rect(SETTING_DROPDOWN_RECT).center))
    self.assertFalse(menu.open)
    self.assertIsNone(menu.selected)

  def test_return_to_menu_can_choose_a_new_opponent(self):
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'random', None, CLASSIC),
        ('vvvvllll', ('lb', 'fw', 'vc', '404'), 'human', None, CLASSIC),
        SystemExit]), patch('modules.ui.menu.Main') as game, \
        patch('modules.ui.menu.wait_for_player'), \
        patch('modules.ui.menu.choose_human_opening',
              return_value=('llllvvvv', ('lb', 'fw', 'vc', '404'))):
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(game.call_count, 2)
    self.assertFalse(game.call_args_list[0].args[1].isHuman)
    self.assertTrue(game.call_args_list[1].args[1].isHuman)

  def test_selected_depth_reaches_recursion_and_is_kept_after_q(self):
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'recursion', 6, CLASSIC),
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'recursion', 6, CLASSIC),
        SystemExit]) as choose, \
        patch('modules.ui.menu.make_opponent') as opponent, \
        patch('modules.ui.menu.Main') as game:
      opponent.return_value.isHuman = False
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual([call.kwargs['depth'] for call in opponent.call_args_list],
                     [6, 6])
    self.assertEqual(choose.call_args_list[1].kwargs['initial_depth'], 6)

  def test_switched_mode_reaches_both_players_and_survives_q(self):
    modern_skills = ('lb', 'fw', 'sb', 'za', '404')
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', CLASSIC.available_skills, 'random', None, CLASSIC),
        ('llllvvvv', CLASSIC.available_skills, 'random', None, CLASSIC),
        SystemExit]) as choose, \
        patch('modules.ui.menu.Main') as game:
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('modern', selected_skills=modern_skills)
    for call in game.call_args_list:
      self.assertEqual(call.args[0].ruleset, CLASSIC)
      self.assertEqual(call.args[1].ruleset, CLASSIC)
    self.assertEqual(choose.call_args_list[1].args[1].ruleset, CLASSIC)
    self.assertIsNone(choose.call_args_list[1].kwargs['initial_skills'])


if __name__ == '__main__':
  unittest.main()

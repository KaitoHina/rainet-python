"""Opening menu and in-game return controls."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.ui.main import Main
from modules.ui.menu import run_menu
from modules.ui.setup import (OPPONENT_RECTS, SKILL_RECTS,
                              choose_match_opening, slot_rects)


class MenuTests(unittest.TestCase):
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
      if index >= 4:
        clicks.append(event)
    for rect in SKILL_RECTS[:5]:
      clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                    pos=py.Rect(rect).center))
    clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=py.Rect(OPPONENT_RECTS[1]).center))
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion'))
    self.assertEqual(result, ('llllvvvv',
                              ('lb', 'fw', 'vc', '404', 'rv'), 'random', None))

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

  def test_model_card_cycles_available_files(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
      if index >= 4:
        clicks.append(event)
    model_card = py.Rect(OPPONENT_RECTS[3]).center
    clicks.extend([py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                   pos=model_card) for _ in range(2)])
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion', 'model'),
        model_paths=(Path('one.zip'), Path('two.zip')))
    self.assertEqual(result[-2:], ('model', Path('two.zip')))

  def test_return_to_menu_can_choose_a_new_opponent(self):
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'random', None),
        ('vvvvllll', ('lb', 'fw', 'vc', '404'), 'human', None),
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


if __name__ == '__main__':
  unittest.main()

import unittest
from unittest.mock import patch
import pygame as py

from ai.recursion import Recursion
from modules.ui.battle.clicker import Clicker
from modules.core.game import Game
from modules.ui.battle.human_input import HumanInput
from modules.ui.battle.swap_prompt import option_rect, swap_choice_at
from modules.core.player import Player


def make_input(yellow, blue, view='yellow'):
  game = Game(yellow, blue)
  game.clicker = Clicker()
  game.moveMade = False
  game.skillUsed = False
  game.useSkill = False
  game.whichSkill = None
  game.displayOption = False
  game.animate = False
  game.move = None
  return HumanInput(game)


class HumanInputTests(unittest.TestCase):
  def test_piece_click_uses_game_move_entrypoint(self):
    controller = make_input(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'vvvvllll'))

    controller.handle_click((40, 663), 'yellow')
    with patch.object(controller.game, 'apply_move',
                      wraps=controller.game.apply_move) as apply_move:
      controller.handle_click((40, 593), 'yellow')

    apply_move.assert_called_once()
    self.assertTrue(controller.game.moveMade)
    self.assertEqual(controller.game.turn, 2)

  def test_pvp_does_not_call_ai_after_yellow_move(self):
    from modules.ui.main import Main

    yellow = Player('classic', 'Yellow', 'yellow', 'vvvvllll')
    blue = Player('classic', 'Blue', 'blue', 'llllvvvv')
    main = Main(yellow, blue, view='yellow')

    main.human_input.handle_click((40, 663), 'yellow')
    main.human_input.handle_click((40, 593), 'yellow')

    self.assertEqual(main.game.turn, 2)
    self.assertTrue(main.game.player.isHuman)
    quit_event = py.event.Event(py.KEYDOWN, key=py.K_q)
    with patch('modules.ui.main.py.event.get', side_effect=[[], [quit_event]]), \
         patch('modules.ui.main.present'):
      self.assertEqual(main.Gback(), 'menu')
    self.assertEqual(main.game.turn, 2)

  def test_mouse_input_stops_when_turn_passes_to_ai(self):
    controller = make_input(Player('classic', None, 'yellow', 'vvvvllll'),
                            Recursion('classic', 'Null', 'blue', 'vvvvllll', depth=1))
    controller.handle_click((40, 663), 'yellow')  # yellow piece at (8, 0)
    controller.handle_click((40, 593), 'yellow')  # legal move to (7, 0)
    self.assertEqual(controller.game.turn, 2)
    controller.game.moveMade = False  # emulate end-of-frame action completion
    controller.handle_click((40, 173), 'yellow')  # blue piece at (1, 0)
    self.assertFalse(controller.game.clicker.selected_piece)
    self.assertEqual(controller.game.turn, 2)

  def test_blue_view_404_uses_screen_choice(self):
    controller = make_input(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'vvvvllll'), view='blue')
    controller.game.next_player()
    controller.game.useSkill = True
    controller.game.whichSkill = '404'
    controller.handle_click((40, 663), 'blue')   # blue piece at board (1, 0)
    controller.handle_click((110, 663), 'blue')  # blue piece at board (1, 1)
    self.assertTrue(controller.game.displayOption)
    with patch.object(controller.game, 'apply_skill',
                      wraps=controller.game.apply_skill) as apply_skill:
      controller.handle_click((250, 453), 'blue')  # Yes on screen row 5, col 3
    apply_skill.assert_called_once_with('404', (1, 0), (1, 1), True)
    self.assertTrue(controller.game.Blue.skills['404'].used)
    self.assertEqual(controller.game.turn, 3)

  def test_404_cancel_keeps_the_skill_and_turn(self):
    controller = make_input(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'vvvvllll'))
    game = controller.game
    game.useSkill = True
    game.whichSkill = '404'
    controller.handle_click((40, 663), 'yellow')
    controller.handle_click((110, 663), 'yellow')
    self.assertTrue(game.displayOption)

    controller.handle_click((500, 500), 'yellow')
    self.assertTrue(game.displayOption)
    with patch.object(game, 'apply_skill', wraps=game.apply_skill) as apply_skill:
      controller.handle_click(option_rect(2).center, 'yellow')
    apply_skill.assert_not_called()
    self.assertFalse(game.displayOption)
    self.assertFalse(game.useSkill)
    self.assertIsNone(game.whichSkill)
    self.assertEqual(game.clicker.playerClicks, [])
    self.assertFalse(game.Yellow.skills['404'].used)
    self.assertEqual(game.turn, 1)

  def test_404_no_choice_consumes_skill_without_swapping(self):
    controller = make_input(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'vvvvllll'))
    game = controller.game
    first = game.board.squares[8][0].piece
    second = game.board.squares[8][1].piece
    game.useSkill = True
    game.whichSkill = '404'
    controller.handle_click((40, 663), 'yellow')
    controller.handle_click((110, 663), 'yellow')

    with patch.object(game, 'apply_skill', wraps=game.apply_skill) as apply_skill:
      controller.handle_click(option_rect(1).center, 'yellow')
    apply_skill.assert_called_once_with('404', (8, 0), (8, 1), False)
    self.assertIs(first, game.board.squares[8][0].piece)
    self.assertIs(second, game.board.squares[8][1].piece)
    self.assertTrue(game.Yellow.skills['404'].used)
    self.assertEqual(game.turn, 2)

  def test_404_prompt_hit_areas_match_all_three_choices(self):
    for index, choice in enumerate(('yes', 'no', 'cancel')):
      self.assertEqual(swap_choice_at(option_rect(index).center), choice)

import unittest
from unittest.mock import patch

from modules.AI.recursion import Recursion
from modules.ui.clicker import Clicker
from modules.core.game import Game
from modules.ui.human_input import HumanInput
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

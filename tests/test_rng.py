import random
import sys
import types
import unittest
from unittest.mock import patch

from modules.core.player import Player
from modules.core.utils import score_board


class RandomStateTests(unittest.TestCase):
  def test_evaluation_and_action_completion_leave_rng_unchanged(self):
    fake_pygame = types.ModuleType('pygame')
    with patch.dict(sys.modules, {'pygame': fake_pygame,
                                  'pygame.locals': types.ModuleType('pygame.locals')}):
      from modules.ui.main import Main
      from modules.ui.render import RenderGame

    game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    original_state = random.getstate()
    self.addCleanup(random.setstate, original_state)
    random.seed(12345)
    before = random.getstate()
    score_board(game)
    self.assertEqual(random.getstate(), before)

    main = Main.__new__(Main)
    main.game = game
    game.moveMade = True
    game.animate = False
    main._finish_action()
    self.assertEqual(random.getstate(), before)

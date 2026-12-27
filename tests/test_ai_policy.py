import unittest
from unittest.mock import Mock

from modules.AI.randomAI import RamdomMove, RandomMove
from modules.AI.random_policy import RandomPolicy
from modules.AI.recursion import Recursion
from modules.AI.search_policy import SearchPolicy
from modules.core.game import Game
from modules.core.player import Player
from modules.core.piece import Virus


class AiPolicyTests(unittest.TestCase):
  def test_search_depth_must_be_a_positive_integer(self):
    for depth in (0, -1, 1.5, True):
      with self.subTest(depth=depth), self.assertRaises(ValueError):
        SearchPolicy(depth=depth)

    policy = SearchPolicy(depth=2)
    with self.assertRaises(ValueError):
      policy.depth = 1.5
    game = Game(Player('yellow', 'vvvvllll'), Player('blue', 'llllvvvv'))
    with self.assertRaises(ValueError):
      policy.search_alpha_beta('yellow', game, 1.5, float('-inf'), float('inf'))

  def test_ai_players_compose_their_decision_policy(self):
    random_ai = RamdomMove('yellow', 'vvvvllll')
    search_ai = Recursion('blue', 'vvvvllll', depth=1)

    self.assertIsInstance(random_ai.policy, RandomPolicy)
    self.assertIsInstance(search_ai.policy, SearchPolicy)
    self.assertIs(RandomMove, RamdomMove)

  def test_decision_delegates_to_policy(self):
    game = Mock()
    random_ai = RamdomMove('yellow', 'vvvvllll')
    random_result = {'move': None, 'skill': None}
    random_ai.policy.decide = Mock(return_value=random_result)
    self.assertIs(random_ai.decision(game), random_result)
    random_ai.policy.decide.assert_called_once_with(random_ai, game)

    search_ai = Recursion('blue', 'vvvvllll', depth=1)
    search_result = {'move': None, 'skill': None}
    search_ai.policy.decide = Mock(return_value=search_result)
    self.assertIs(search_ai.decision(game), search_result)
    search_ai.policy.decide.assert_called_once_with(search_ai, game)

  def test_empty_move_selection_returns_no_action(self):
    self.assertIsNone(RamdomMove('yellow', 'vvvvllll').findRandomMove([]))
    self.assertIsNone(Recursion('blue', 'vvvvllll').findRandomMove([]))

  def test_modern_recursion_uses_za_when_sandbox_blocks_all_moves(self):
    ai = Recursion('yellow', 'llllvvvv', depth=1, ruleset='modern')
    game = Game(ai, Player('blue', 'vvvvllll', ruleset='modern'))
    for row in game.board.squares:
      for square in row:
        if square.has_ally_piece('yellow'):
          square.piece = None
    game.board.squares[8][0].piece = Virus('yellow', sb=True,
                                           sb_captured=True)
    game.board.squares[6][0].piece = Virus('blue')

    self.assertEqual(game.legal_moves(), [])
    self.assertIsNone(game.winner())
    decision = ai.decision(game)
    self.assertEqual(decision['skill'], ['za', (8, 0), (6, 0)])
    self.assertTrue(game.apply_skill(*decision['skill']))
    self.assertTrue(game.Yellow.skills['za'].used)

  def test_modern_recursion_can_capture_a_checked_link_with_za(self):
    ai = Recursion('yellow', 'llllvvvv', depth=1, ruleset='modern')
    game = Game(ai, Player('blue', 'llllvvvv', ruleset='modern'))
    target = game.board.squares[1][0].piece
    game.board.squares[1][0].piece = None
    target.checked = True
    game.board.squares[6][0].piece = target

    self.assertTrue(game.legal_moves())
    decision = ai.decision(game)
    self.assertEqual(decision['skill'], ['za', (8, 0), (6, 0)])
    self.assertTrue(game.apply_skill(*decision['skill']))
    self.assertEqual(game.Yellow.link_eat, 1)


if __name__ == '__main__':
  unittest.main()

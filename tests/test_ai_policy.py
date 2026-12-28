import random
import unittest
from unittest.mock import Mock, patch

from ai.BattleArray import battleArraies, random_formation
from ai.randomAI import RamdomMove, RandomMove
from ai.random_policy import RandomPolicy
from ai.recursion import Recursion
from ai.search_policy import SearchPolicy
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
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv'))
    with self.assertRaises(ValueError):
      policy.search_alpha_beta('yellow', game, 1.5, float('-inf'), float('inf'))

  def test_ai_opening_selects_legal_pieces_and_skills(self):
    ai = Recursion('modern', 'AI', 'blue', depth=2)
    pieces, skills = ai.choose_opening(rng=random.Random(7))
    self.assertEqual(pieces, random.Random(7).choice(battleArraies))
    self.assertEqual(pieces.count('l'), 4)
    self.assertEqual(pieces.count('v'), 4)
    self.assertEqual(len(skills), 5)
    self.assertEqual(skills[:2], ('lb', 'fw'))
    self.assertEqual(tuple(ai.skills), skills)
    self.assertEqual(ai.DEPTH, 2)

    fixed = ('lb', 'fw', 'vc', 'rv', 'za')
    ai = RamdomMove('modern', 'Random', 'blue', selected_skills=fixed)
    pieces, skills = ai.choose_opening(
      choose_skills=False, rng=random.Random(8))
    self.assertEqual(skills, fixed)
    self.assertEqual(pieces.count('v'), 4)

  def test_recursion_opening_keeps_base_skills_without_changing_fixed_choices(self):
    for seed in range(20):
      ai = Recursion('modern', 'AI', 'blue', depth=1)
      _, skills = ai.choose_opening(rng=random.Random(seed))
      self.assertEqual(skills[:2], ('lb', 'fw'))
      self.assertEqual(len(set(skills)), 5)

    fixed = ('vc', 'rv', 'za', 'sb', '404')
    ai = Recursion('modern', 'AI', 'blue', selected_skills=fixed, depth=1)
    _, skills = ai.choose_opening(choose_skills=False, rng=random.Random(7))
    self.assertEqual(skills, fixed)

  def test_ai_defaults_use_catalog_formation_and_explicit_setup_stays_fixed(self):
    expected = random.Random(17).choice(battleArraies)
    self.assertEqual(random_formation(random.Random(17)), expected)
    with patch('ai.recursion.random_formation', return_value=expected):
      search = Recursion('classic', 'Search', 'blue', depth=1)
    with patch('ai.randomAI.random_formation', return_value=expected):
      random_ai = RamdomMove('classic', 'Random', 'yellow')
    self.assertEqual(search.pieceInit, expected)
    self.assertEqual(random_ai.pieceInit, expected)
    self.assertEqual(Recursion('classic', None, 'blue', 'vvvvllll', depth=1).pieceInit,
                     'vvvvllll')
    self.assertEqual(RamdomMove('classic', None, 'yellow', 'vvvvllll').pieceInit,
                     'vvvvllll')

  def test_ai_players_compose_their_decision_policy(self):
    random_ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll')
    search_ai = Recursion('classic', 'Null', 'blue', 'vvvvllll', depth=1)

    self.assertIsInstance(random_ai.policy, RandomPolicy)
    self.assertIsInstance(search_ai.policy, SearchPolicy)
    self.assertIs(RandomMove, RamdomMove)

  def test_decision_delegates_to_policy(self):
    game = Mock()
    random_ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll')
    random_result = {'move': None, 'skill': None}
    random_ai.policy.decide = Mock(return_value=random_result)
    self.assertIs(random_ai.decision(game), random_result)
    random_ai.policy.decide.assert_called_once_with(random_ai, game)

    search_ai = Recursion('classic', 'Null', 'blue', 'vvvvllll', depth=1)
    search_result = {'move': None, 'skill': None}
    search_ai.policy.decide = Mock(return_value=search_result)
    self.assertIs(search_ai.decision(game), search_result)
    search_ai.policy.decide.assert_called_once_with(search_ai, game)

  def test_empty_move_selection_returns_no_action(self):
    self.assertIsNone(RamdomMove('classic', 'Random', 'yellow', 'vvvvllll').findRandomMove([]))
    self.assertIsNone(Recursion('classic', 'Null', 'blue', 'vvvvllll').findRandomMove([]))

  def test_modern_recursion_uses_za_when_sandbox_blocks_all_moves(self):
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', None, 'blue', 'vvvvllll'))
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
    self.assertEqual(decision['skill'], ['za', (8, 0)])
    self.assertTrue(game.apply_skill(*decision['skill']))
    self.assertTrue(game.Yellow.skills['za'].used)

  def test_modern_recursion_can_capture_a_checked_link_with_za(self):
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv'))
    target = game.board.squares[1][0].piece
    game.board.squares[1][0].piece = None
    target.checked = True
    game.board.squares[6][0].piece = target

    self.assertTrue(game.legal_moves())
    decision = ai.decision(game)
    self.assertEqual(decision['skill'], ['za', (8, 0)])
    self.assertTrue(game.apply_skill(*decision['skill']))
    self.assertEqual(game.Yellow.link_eat, 1)


if __name__ == '__main__':
  unittest.main()

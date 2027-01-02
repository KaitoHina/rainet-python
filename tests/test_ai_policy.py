import contextlib
import io
import random
import unittest
from unittest.mock import Mock, patch

from ai.BattleArray import battleArraies, random_formation
from ai.randomAI import RamdomMove, RandomMove
from ai.random_policy import RandomPolicy
from ai.recursion import Recursion
from ai.search_policy import SearchPolicy
from modules.core.game import Game
from modules.core.move import Move
from modules.core.const import WINNINGSCORE
from modules.core.player import Player
from modules.core.piece import Link, Virus
from modules.skills.firewall import FireWall


class AiPolicyTests(unittest.TestCase):
  @staticmethod
  def put_piece(game, position, kind, color, *, lb=False):
    piece_type = Link if kind == 'link' else Virus
    game.board.squares[position[0]][position[1]].piece = piece_type(
      color, lb=lb)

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

  def test_skill_search_scope_limits_skills_after_opponent_reply(self):
    ai = Recursion('classic', 'AI', 'yellow', 'llllvvvv', depth=3,
                   skill_scope='reply')
    game = Game(ai, Player('classic', 'Opp', 'blue', 'vvvvllll'))
    game._apply_legal_move(Move((8, 0), (7, 0)))
    # A fourth Virus would lose. Blue can check before deciding to take.
    game.Blue.virus_eat = 3
    for col in (5, 6, 7):
      game.board.squares[8][col].piece = None
    game.board.squares[3][3].piece = game.board.squares[7][3].piece
    game.board.squares[7][3].piece = None
    observed = game.observe('yellow')
    policy = ai.policy
    self.assertEqual(policy.skill_scope, 'reply')
    with self.assertRaises(ValueError):
      policy.skill_scope = 'invalid'
    policy.skill_scope = 'reply'
    with patch.object(policy, '_action_score', return_value=0) as scores:
      policy._search_actions(ai, observed, 1, float('-inf'), float('inf'), 1)
      reply_kinds = {call.args[2][0] for call in scores.call_args_list}
      self.assertIn('vc', reply_kinds)
      scores.reset_mock()
      policy._search_actions(ai, observed, 1, float('-inf'), float('inf'), 0)
      self.assertEqual({call.args[2][0] for call in scores.call_args_list},
                       {'move'})
    ai.reset()
    self.assertEqual(ai.skill_scope, 'reply')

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

  def test_recursion_compares_all_selected_skills_with_moves(self):
    # ZA is a one-use card: its rush is only a candidate when it has a
    # purpose (enter within the horizon, escape, or eat a Link no move
    # reaches).  An ordinary three-row advance is left out.
    first = Recursion('modern', 'AI', 'yellow', 'llllvvvv',
                      ('lb', 'fw', 'vc', 'rv', 'za'), depth=2)
    game = Game(first, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    first_actions = SearchPolicy._legal_actions(game.observe('yellow'), 2)
    self.assertEqual({action[0] for action in first_actions},
                     {'move', 'lb', 'fw', 'vc', 'rv'})

    second = Recursion('modern', 'AI', 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404'), depth=2)
    game = Game(second, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    game.board.squares[1][0].piece.lb = True
    second_actions = SearchPolicy._legal_actions(game.observe('yellow'), 2)
    self.assertEqual({action[0] for action in second_actions},
                     {'move', 'lb', 'fw', 'sb', '404'})
    self.assertIn(('sb', (1, 0)), second_actions)
    self.assertIn(('404', (8, 0), (8, 1), False), second_actions)
    self.assertIn(('404', (8, 0), (8, 1), True), second_actions)

  def test_za_is_a_candidate_when_it_reaches_the_exit(self):
    from modules.core.piece import Link as L
    ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'sb', 'za', '404'), depth=2)
    game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[3][3].piece = L('yellow')
    game.board.squares[1][7].piece = L('blue')
    # ZA from (3,3) lands next to the exit -> a purpose worth the card.
    acts = SearchPolicy._legal_actions(game.observe('yellow'), 2)
    self.assertIn(('za', (3, 3)), acts)

  def test_za_entry_route_uses_legal_moves_and_own_turns(self):
    ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv', depth=4)
    game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[5][3].piece = Link('yellow')
    game.board.squares[8][7].piece = Virus('blue')
    observed = game.observe('yellow')
    original = observed.board.squares[5][3].piece

    # ZA lands at (2, 3). The Link needs two more own moves to enter.
    self.assertFalse(SearchPolicy._za_is_tactical(observed, (5, 3), 2))
    self.assertFalse(SearchPolicy._za_is_tactical(observed, (5, 3), 4))
    self.assertTrue(SearchPolicy._za_is_tactical(observed, (5, 3), 5))
    self.assertIs(observed.board.squares[5][3].piece, original)
    self.assertFalse(observed.Yellow.skills['za'].used)

    # A wall blocks the two-move route, although the row distance is the
    # same. A longer search may find the detour through the other exit.
    observed.board.squares[1][3].fw = FireWall('blue')
    self.assertFalse(SearchPolicy._za_is_tactical(observed, (5, 3), 5))
    self.assertTrue(SearchPolicy._za_is_tactical(observed, (5, 3), 7))

  def test_za_escape_checks_the_board_after_the_rush(self):
    game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                Player('modern', 'B', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[7][0].piece = Link('yellow')
    game.board.squares[7][1].piece = Virus('blue')
    # A safe rush that only escapes capture has no server continuation here.
    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (7, 0), 1))
    game.board.squares[4][1].piece = Virus('blue')
    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (7, 0), 1))

  def test_za_capture_requires_a_revealed_link_unreachable_by_move(self):
    game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                Player('modern', 'B', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[6][3].piece = Virus('yellow', lb=True)
    target = Link('blue', checked=True)
    game.board.squares[3][3].piece = target
    self.assertTrue(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                 (6, 3), 1))
    game.board.squares[3][3].piece = None
    game.board.squares[5][3].piece = target
    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (6, 3), 1))
    game.board.squares[5][3].fw = FireWall('blue')
    self.assertTrue(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                 (6, 3), 1))
    target.checked = False
    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (6, 3), 1))

  def test_za_safety_accounts_for_revealed_enemy_za(self):
    game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                Player('modern', 'B', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[7][3].piece = Link('yellow')
    game.board.squares[7][4].piece = Virus('blue', checked=True)
    game.board.squares[1][3].piece = Virus('blue', checked=True)
    game.revealed_skills['blue'].add('za')
    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (7, 3), 5))

  def test_za_entry_route_rejects_a_defender_that_can_chase(self):
    game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                Player('modern', 'B', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[6][3].piece = Link('yellow')
    game.board.squares[1][3].piece = Virus('blue')
    game.board.squares[1][4].piece = Virus('blue')
    observed = game.observe('yellow')
    before = observed.board.occupied_mask
    # The landing (3,3) is not attacked now. Both exits are defended,
    # and the defenders can chase before the Link reaches either gate.
    self.assertFalse(SearchPolicy._za_is_tactical(observed, (6, 3), 7))
    self.assertEqual(observed.board.occupied_mask, before)
    self.assertEqual(observed.turn, 1)
    self.assertFalse(observed.Yellow.skills['za'].used)

  def test_za_entry_route_rejects_an_attacked_landing(self):
    ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv', depth=4)
    game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[5][3].piece = Link('yellow')
    game.board.squares[2][4].piece = Virus('blue')

    self.assertFalse(SearchPolicy._za_is_tactical(game.observe('yellow'),
                                                  (5, 3), 6))

  def test_za_route_uses_the_rushing_pieces_boost_in_both_colors(self):
    for color, source, defender in (
        ('yellow', (5, 3), (8, 7)), ('blue', (4, 4), (1, 0))):
      with self.subTest(color=color):
        game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                    Player('modern', 'B', 'blue', 'vvvvllll'))
        for row in game.board.squares:
          for square in row:
            square.piece = None
        piece = Link(color, lb=True)
        game.board.squares[source[0]][source[1]].piece = piece
        enemy = 'blue' if color == 'yellow' else 'yellow'
        game.board.squares[defender[0]][defender[1]].piece = Virus(enemy)
        if color == 'blue':
          game.next_player()
        observed = game.observe(color)
        before = observed.board.occupied_mask
        # ZA leaves two rows to the server. LB needs only one own move.
        self.assertTrue(SearchPolicy._za_is_tactical(observed, source, 3))
        self.assertEqual(observed.board.occupied_mask, before)
        self.assertTrue(observed.board.squares[source[0]][source[1]].piece.lb)

  def test_recursion_does_not_install_lb_on_immediately_exposed_link(self):
    ai = Recursion('classic', 'AI', 'yellow', 'llllvvvv', depth=2)
    game = Game(ai, Player('classic', 'Opp', 'blue', 'vvvvllll'))
    exposed = game.board.squares[8][0].piece
    game.board.squares[7][0].piece = game.board.squares[1][0].piece
    game.board.squares[1][0].piece = None

    decision = ai.decision(game)
    if decision['skill'] and decision['skill'][0] == 'lb':
      target = decision['skill'][1]
      self.assertIsNot(game.board.squares[target[0]][target[1]].piece,
                       exposed)
    self.assertIs(game.board.squares[8][0].piece, exposed)
    self.assertFalse(exposed.lb)
    self.assertEqual(game.turn, 1)

  def test_recursion_uses_lb_when_the_opening_link_is_not_exposed(self):
    ai = Recursion('classic', 'AI', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('classic', 'Opp', 'blue', 'vvvvllll'))

    decision = ai.decision(game)

    self.assertEqual(decision['skill'][0], 'lb')
    target = decision['skill'][1]
    self.assertEqual(game.board.squares[target[0]][target[1]].piece.name,
                     'link')

  def test_link_attack_risk_uses_public_board_pressure(self):
    ai = Recursion('classic', 'AI', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('classic', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (6, 3), 'link', 'yellow')
    self.put_piece(game, (5, 3), 'virus', 'blue')

    self.assertEqual(ai.policy._link_attack_risk(game, 'yellow'), 1.0)
    game.board.squares[5][3].piece = None
    self.assertEqual(ai.policy._link_attack_risk(game, 'yellow'), 0.0)

  def test_adjacent_link_protection_counts_a_recapture_after_capture(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=2)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv')
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (1, 6), 'link', 'blue')
    self.put_piece(game, (1, 7), 'link', 'blue')
    self.put_piece(game, (1, 5), 'link', 'yellow', lb=True)

    self.assertEqual(ai.policy._link_attack_risk(game, 'blue'), 0.0)
    protector = game.board.squares[1][7].piece
    game.board.squares[1][7].piece = None
    game.board.squares[2][7].piece = protector
    self.assertEqual(ai.policy._link_attack_risk(game, 'blue'), 1.0)

  def test_opponent_capture_of_root_piece_uses_actual_piece_identity(self):
    for target_kind in ('link', 'virus'):
      with self.subTest(target_kind=target_kind):
        ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=2)
        human = Player('modern', 'Human', 'yellow', 'llllvvvv')
        game = Game(human, ai)
        for row in game.board.squares:
          for square in row:
            square.piece = None
        self.put_piece(game, (1, 6), target_kind, 'blue')
        self.put_piece(game, (1, 7), 'link', 'blue')
        self.put_piece(game, (1, 5), 'link', 'yellow', lb=True)
        game.Yellow.virus_eat = 3
        game.next_player()
        self.assertTrue(game.apply_move(Move((1, 7), (2, 7))))
        observed = game.observe('blue')
        observed._search_root_color = 'blue'
        capture = next(move for move in observed.legal_moves()
                       if move.start == (1, 5) and move.end == (1, 6))
        capture_action = ('move', capture)
        for remaining_depth in range(4):
          with self.subTest(remaining_depth=remaining_depth):
            expected_method = ai.policy._expected_action_score
            with patch.object(ai.policy, '_expected_action_score',
                              wraps=expected_method) as expected:
              score = ai.policy._action_score(
                human, observed, capture_action, depth=remaining_depth)

            self.assertFalse(any(call.args[2] == capture_action
                                 for call in expected.call_args_list))
            if target_kind == 'virus':
              self.assertLess(score, 0)
            else:
              self.assertNotEqual(score, -WINNINGSCORE)

  def test_three_virus_capture_branches_over_unknown_piece_identity(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=2)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv')
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (6, 3), 'link', 'blue', lb=True)
    for position, kind in (
        ((6, 5), 'virus'), ((7, 0), 'link'), ((7, 1), 'virus'),
        ((7, 2), 'link'), ((7, 3), 'virus'), ((8, 0), 'link'),
        ((8, 1), 'virus'), ((8, 2), 'link')):
      self.put_piece(game, position, kind, 'yellow')
    game.Blue.virus_eat = 3
    game.Blue.skills['lb'].used = True
    game.next_player()
    observed = game.observe('blue')
    ai.policy._update_belief(ai, game, observed)
    risky_capture = Move((6, 3), (6, 5))
    self.assertIn(risky_capture, observed.legal_moves())

    expected_method = ai.policy._expected_action_score
    with patch.object(ai.policy, '_expected_action_score',
                      wraps=expected_method) as expected:
      score = ai.policy._action_score(
        ai, observed, ('move', risky_capture), depth=1)
    self.assertTrue(any(call.args[4] == (6, 5)
                        for call in expected.call_args_list))
    self.assertLess(score, 0)
    self.assertNotEqual(score, -WINNINGSCORE)

    observed.board.squares[6][5].piece = Link('yellow', checked=True)
    safe_capture = ai.policy._action_score(
      ai, observed, ('move', risky_capture), depth=1)
    self.assertNotEqual(safe_capture, -WINNINGSCORE)

  def test_hidden_server_piece_prevents_false_certain_link_capture(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv',
                   ('lb', 'fw', 'vc', 'sb', '404'), depth=2)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'za', 'sb', '404'))
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (6, 3), 'link', 'blue', lb=True)
    self.put_piece(game, (6, 5), 'virus', 'yellow')
    self.put_piece(game, (8, 3), 'link', 'yellow')
    self.put_piece(game, (8, 4), 'virus', 'yellow')
    game.Blue.virus_eat = 3
    game.Blue.link_eat = 1
    game.Blue.skills['lb'].used = True
    game.Blue.serverStack.append(Link('yellow'))
    game.next_player()

    observed = game.observe('blue')
    ai.policy._update_belief(ai, game, observed)
    self.assertAlmostEqual(
      ai.policy.belief.link_probability((6, 5)), 0.75)
    capture = Move((6, 3), (6, 5))
    self.assertIn(capture, observed.legal_moves())

    score = ai.policy._action_score(ai, observed,
                                    ('move', capture), depth=1)
    self.assertLess(score, 0)
    self.assertNotEqual(score, -WINNINGSCORE)

  def test_hidden_link_entry_is_simulated_as_a_possible_server_win(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv',
                   ('lb', 'fw', 'vc', 'sb', '404'), depth=2)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'za', 'sb', '404'))
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (1, 5), 'link', 'yellow', lb=True)
    self.put_piece(game, (8, 3), 'virus', 'blue')
    game.Yellow.link_eat = 3
    game.Blue.link_eat = 3
    game.Yellow.skills['lb'].used = True
    game.next_player()

    observed = game.observe('blue')
    ai.policy._update_belief(ai, game, observed)
    observed.next_player()
    observed._search_root_color = 'blue'
    self.assertEqual(ai.policy.belief.link_probability((1, 5)), 1.0)
    entry = Move((1, 5), (0, 4))
    self.assertIn(entry, observed.legal_moves())

    for remaining_depth in range(4):
      with self.subTest(remaining_depth=remaining_depth):
        score = ai.policy._action_score(
          observed.player, observed, ('move', entry),
          depth=remaining_depth)
        self.assertGreater(score, 0)

  def test_capture_can_complete_a_win_with_a_hidden_link_server_entry(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv',
                   ('lb', 'fw', 'vc', 'sb', '404'), depth=2)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'za', 'sb', '404'))
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (3, 7), 'link', 'blue')
    self.put_piece(game, (4, 6), 'link', 'yellow', lb=True)
    self.put_piece(game, (8, 3), 'link', 'yellow')
    self.put_piece(game, (8, 4), 'virus', 'yellow')
    game.Blue.link_eat = 1
    game.Yellow.link_eat = 2
    game.Blue.serverStack.append(Virus('yellow'))
    game.next_player()

    observed = game.observe('blue')
    ai.policy._update_belief(ai, game, observed)
    observed.next_player()
    observed._search_root_color = 'blue'
    server_link_probability = (
      ai.policy.belief.server_link_count_probabilities()[1])
    self.assertGreater(server_link_probability, 0.7)
    self.assertLess(server_link_probability, 0.8)
    capture = Move((4, 6), (3, 7))
    self.assertIn(capture, observed.legal_moves())

    for remaining_depth in range(4):
      with self.subTest(remaining_depth=remaining_depth):
        score = ai.policy._action_score(
          observed.player, observed, ('move', capture),
          depth=remaining_depth)
        self.assertGreater(score, 0.5)

  def test_recursion_does_not_move_h8_piece_into_adjacent_virus_capture(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=4)
    human = Player('modern', 'Human', 'yellow', 'llllvvvv')
    game = Game(human, ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    for position in ((1, 4), (1, 5), (1, 6), (2, 2)):
      self.put_piece(game, position, 'link', 'blue')
    for position in ((1, 3), (2, 0), (1, 7), (4, 4)):
      self.put_piece(game, position, 'virus', 'blue')
    for position in ((8, 0), (8, 3), (8, 4), (8, 6)):
      self.put_piece(game, position, 'link', 'yellow')
    for position in ((8, 1), (8, 2), (8, 5)):
      self.put_piece(game, position, 'virus', 'yellow')
    game.board.squares[3][7].piece = Virus('yellow', lb=True)
    game.Yellow.skills['lb'].used = True
    game.next_player()

    with contextlib.redirect_stdout(io.StringIO()):
      decision = ai.decision(game)

    self.assertNotEqual(decision['move'], Move((1, 7), (2, 7)))

  def test_exposed_virus_becomes_a_winning_deterrent_at_three_virus_losses(self):
    ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (6, 3), 'virus', 'yellow')
    self.put_piece(game, (5, 3), 'link', 'blue')

    game.Blue.virus_eat = 2
    self.assertLess(ai.policy._virus_capture_pressure(game), 0)
    game.Blue.virus_eat = 2
    game.Blue.virus_enter = 1
    self.assertGreater(ai.policy._virus_capture_pressure(game), 250)

  def test_fourth_virus_capture_is_penalized_and_exposed_enemy_virus_is_valued(self):
    ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (6, 3), 'link', 'yellow')
    self.put_piece(game, (5, 3), 'virus', 'blue')

    game.Yellow.virus_eat = 2
    self.assertGreater(ai.policy._virus_capture_pressure(game), 0)
    game.Yellow.virus_eat = 3
    self.assertLess(ai.policy._virus_capture_pressure(game), -250)

  def test_recursion_cannot_see_unchecked_enemy_formation(self):
    def decision_against(formation):
      ai = Recursion('classic', 'AI', 'yellow', 'llllvvvv', depth=2)
      game = Game(ai, Player('classic', 'Opp', 'blue', formation))
      random.seed(13)
      return ai.decision(game)

    self.assertEqual(decision_against('llllvvvv'),
                     decision_against('vvvvllll'))

  def test_skill_search_restores_board_and_turn_for_every_candidate(self):
    def snapshot(game):
      return (
        game.turn, game.player.color, len(game.gamelog),
        game.board.occupied_mask, game.board.firewall_mask,
        tuple((id(square.piece),
               None if square.piece is None else (
                 square.piece.name, square.piece.lb, square.piece.checked,
                 square.piece.sb, square.piece.sb_captured),
               None if square.fw is None else square.fw.color,
               None if square.rv is None else square.rv.color)
              for row in game.board.squares for square in row),
        tuple((name, skill.used, len(skill.log))
              for name, skill in game.player.skills.items()),
      )

    for skills in (('lb', 'fw', 'vc', 'rv', 'za'),
                   ('lb', 'fw', 'sb', 'za', '404')):
      ai = Recursion('modern', 'AI', 'yellow', 'llllvvvv', skills, depth=1)
      game = Game(ai, Player('modern', 'Opp', 'blue', 'vvvvllll'))
      if 'sb' in skills:
        game.board.squares[1][0].piece.lb = True
      observed = game.observe('yellow')
      before = snapshot(observed)
      for action in SearchPolicy._legal_actions(observed):
        with self.subTest(skill=action[0], action=action):
          ai.policy._action_score(ai, observed, action)
          self.assertEqual(snapshot(observed), before)

    observed.board.squares[8][0].piece.lb = True
    observed.player.skills['lb'].used = True
    observed.board.squares[5][0].fw = FireWall('yellow')
    observed.player.skills['fw'].used = True
    actions = SearchPolicy._legal_actions(observed)
    self.assertIn(('lb', (8, 0)), actions)
    self.assertIn(('fw', (5, 0)), actions)
    before = snapshot(observed)
    for action in (('lb', (8, 0)), ('fw', (5, 0))):
      ai.policy._action_score(ai, observed, action)
      self.assertEqual(snapshot(observed), before)

  def test_recursion_blocks_a_boosted_server_entry_before_using_skills(self):
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (8, 2), 'virus', 'yellow')
    self.put_piece(game, (6, 7), 'link', 'yellow')
    self.put_piece(game, (7, 3), 'link', 'blue', lb=True)
    game.Blue.skills['lb'].used = True
    game.Blue.link_enter = 3
    game.Yellow.serverStack = [Link('blue', checked=True) for _ in range(3)]

    decision = ai.decision(game)

    self.assertEqual(decision['move'], Move((8, 2), (8, 3)))
    self.assertIsNone(decision['skill'])
    self.assertTrue(game.apply_move(decision['move']))

  def test_defense_counts_the_opponents_hidden_server_entry(self):
    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv',
                   ('lb', 'fw', 'za', 'sb', '404'), depth=2)
    game = Game(Player('modern', 'Human', 'yellow', 'llllvvvv'), ai)
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (1, 4), 'link', 'yellow', lb=True)
    self.put_piece(game, (2, 4), 'virus', 'blue')
    self.put_piece(game, (6, 3), 'link', 'blue')
    game.Yellow.link_eat = 2
    game.Yellow.link_enter = 1
    game.Blue.serverStack = [Link('yellow')]
    game.next_player()

    observed = game.observe('blue')
    observed._search_root_color = 'blue'
    ai.policy._update_belief(ai, game, observed)
    self.assertEqual(observed.Blue.serverStack[0].name, 'unknown')
    self.assertTrue(ai.policy._opponent_has_lethal_entry(observed, ('noop',)))
    self.assertTrue(ai.policy._opponent_has_lethal_entry(
      observed, ('move', Move((6, 3), (5, 3)))))
    self.assertFalse(ai.policy._opponent_has_lethal_entry(
      observed, ('move', Move((2, 4), (1, 4)))))
    self.assertEqual(ai.decision(game)['move'], Move((2, 4), (1, 4)))

  def test_recursion_takes_immediate_win_before_guarding_server(self):
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (8, 2), 'virus', 'yellow')
    self.put_piece(game, (1, 3), 'link', 'yellow')
    self.put_piece(game, (7, 3), 'link', 'blue', lb=True)
    game.Blue.skills['lb'].used = True
    game.Blue.link_enter = 3
    game.Blue.serverStack = [Link('blue') for _ in range(3)]
    game.Yellow.link_enter = 3

    decision = ai.decision(game)

    self.assertEqual(decision['move'], Move((1, 3), (0, 3)))
    self.assertIsNone(decision['skill'])

  def test_recursion_defends_a_lethal_entry_instead_of_sand_boxing_the_attacker(self):
    # Sand Box is legal on an enemy Link and removes its LB, but an
    # unrevealed SB piece still moves two squares, so it does not stop the
    # entry. The policy must pick an action that actually removes it.
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'sb', 'za', '404'), depth=2)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv',
                           ('lb', 'fw', 'sb', 'za', '404')))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (8, 2), 'virus', 'yellow')
    self.put_piece(game, (7, 0), 'link', 'yellow')
    self.put_piece(game, (7, 1), 'link', 'yellow')
    self.put_piece(game, (7, 3), 'link', 'blue', lb=True)
    game.Blue.skills['lb'].used = True
    game.Blue.link_enter = 3
    game.Yellow.serverStack = [Link('blue', checked=True) for _ in range(3)]

    decision = ai.decision(game)

    self.assertEqual(decision['move'], Move((8, 2), (8, 3)))
    self.assertIsNone(decision['skill'])

  def test_recursion_blocks_lethal_server_entry_instead_of_greedy_link_capture(self):
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    self.put_piece(game, (8, 2), 'virus', 'yellow')
    self.put_piece(game, (6, 7), 'link', 'yellow')
    self.put_piece(game, (5, 7), 'link', 'blue')
    game.board.squares[5][7].piece.checked = True
    self.put_piece(game, (7, 3), 'link', 'blue', lb=True)
    game.Blue.skills['lb'].used = True
    game.Blue.link_enter = 3
    game.Blue.serverStack = [Link('blue') for _ in range(3)]

    decision = ai.decision(game)

    # Three entered Links plus the publicly checked Link leave the hidden
    # boosted piece as a Virus by formation count, so taking the checked Link
    # is safe. The old fixture treated that inconsistent position as an
    # uncertain fifth Link and expected an unnecessary server block.
    self.assertEqual(decision['move'], Move((6, 7), (5, 7)))
    self.assertIsNone(decision['skill'])

  def test_recursion_does_not_sand_box_its_own_boosted_virus(self):
    # SB on own LB Virus keeps the two-square move while unrevealed and
    # releases LB, so it looked like a free second Line Boost. But the next
    # capture locks the Virus for good, which is the opposite of what the
    # same card does to an enemy Virus.
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'sb', 'za', '404'), depth=2)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv',
                           ('lb', 'fw', 'sb', 'za', '404')))
    own = (8, 0)
    virus = Virus('yellow', lb=True, checked=False)
    game.board.squares[own[0]][own[1]].piece = virus
    game.Yellow.skills['lb'].used = True

    decision = ai.decision(game)

    self.assertNotEqual(decision['skill'], ['sb', own])

  def test_recursion_sand_boxes_a_revealed_enemy_virus_to_lock_it(self):
    # The same card is a weapon in reverse: a revealed enemy Virus that is
    # SB'd can no longer move at all, so it can never capture again.
    ai = Recursion('modern', 'Null', 'yellow', 'llllvvvv',
                   ('lb', 'fw', 'sb', 'vc', '404'), depth=2)
    game = Game(ai, Player('modern', None, 'blue', 'llllvvvv',
                           ('lb', 'fw', 'sb', 'vc', '404')))
    target = (5, 4)
    game.board.squares[target[0]][target[1]].piece = Virus(
      'blue', lb=True, checked=True)

    decision = ai.decision(game)

    self.assertEqual(decision['skill'], ['sb', target])

  def test_sand_box_credit_follows_what_survives_a_capture(self):
    # SB is spent on the piece's next capture; LB is not. How much movement
    # that leaves is a rule fact, so the credit must follow it: a locked
    # Virus has no ordinary move, a locked Link still walks one square.
    from modules.core.game import Game as G
    from ai.search_policy import SearchPolicy
    from modules.core.piece import Link as L, Virus as V

    def credit(piece):
      game = G(Player('modern', None, 'yellow', 'llllvvvv',
                      ('lb', 'fw', 'sb', 'za', '404')),
               Player('modern', None, 'blue', 'llllvvvv',
                      ('lb', 'fw', 'sb', 'za', '404')))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[5][4].piece = piece
      destinations = SearchPolicy._legal_destinations(game)
      return SearchPolicy._mobility_value(game, 'yellow', destinations)

    lb_link, sb_link = credit(L('yellow', lb=True)), credit(L('yellow', sb=True))
    lb_virus, sb_virus = credit(V('yellow', lb=True)), credit(V('yellow', sb=True))

    # LB survives any capture, so it is credited in full.
    self.assertEqual(lb_link, lb_virus)
    # SB on a Virus loses every move after it captures, so it is worth least.
    self.assertLess(sb_virus, sb_link)
    self.assertLess(sb_link, lb_link)
    # A locked Virus keeps nothing, so its SB credit is only the unboosted part.
    self.assertGreater(sb_virus, 0)

  def test_skill_cost_follows_the_guide_step_table(self):
    from ai.search_policy import SearchPolicy
    game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', None, 'blue', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')))
    cost = SearchPolicy._skill_cost
    self.assertEqual(cost(('move',), game), 0.0)
    # Installing LB is a zero-step action in the guide.
    self.assertEqual(cost(('lb', (8, 0)), game), 0.0)
    game.Yellow.skills['lb'].used = True
    # Removing it costs two steps.
    self.assertEqual(cost(('lb', (8, 0)), game), 2.0)
    self.assertEqual(cost(('fw', (8, 0)), game), 1.0)
    self.assertEqual(cost(('vc', (1, 0)), game), 1.0)

  def test_za_cost_depends_on_what_it_reaches(self):
    # The guide says ZA usually gains a step, but only when it reaches a
    # square a normal move cannot: ZA stops at the first enemy piece and at
    # three squares, so its destination is often just the normal advance.
    from ai.search_policy import SearchPolicy
    from modules.core.piece import Link as L, Virus as V
    from copy import deepcopy

    def game_with(enemy_at):
      game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')),
                  Player('modern', None, 'blue', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[2][2].piece = L('yellow', lb=True)
      game.board.squares[8][7].piece = V('yellow')
      game.board.squares[1][7].piece = V('blue')
      if enemy_at is not None:
        game.board.squares[enemy_at[0]][enemy_at[1]].piece = L('blue', lb=True)
      return game

    # (2,2) with LB: ZA goes to (1,2), which a normal move also reaches.
    blocked = game_with((2, 4))
    self.assertEqual(
      SearchPolicy._skill_cost(('za', (2, 2)), blocked), 1.0)
    # Without the blocker ZA still lands on (1,2) -> still a normal move.
    open_board = game_with(None)
    self.assertEqual(
      SearchPolicy._skill_cost(('za', (2, 2)), open_board), 1.0)
    # From (8,7) ZA jumps to (5,7), which no normal move reaches.
    self.assertEqual(
      SearchPolicy._skill_cost(('za', (8, 7)), open_board), -1.0)

  def test_field_wind_weight_uses_public_counts_only(self):
    from ai.search_policy import SearchPolicy
    game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', None, 'blue', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')))
    # Opening: a=4, x=4, enemy pieces=8 -> capture dominates.
    self.assertAlmostEqual(
      SearchPolicy._field_wind_weight(game, 'yellow'), 1.0)
    # Enemy loses Links and pieces -> entry weight grows.
    game.Blue.link_enter = 2
    for row in game.board.squares:
      for square in row:
        if square.piece is not None and square.piece.color == 'blue':
          square.piece = None
    game.board.squares[1][0].piece = Link('blue')
    w = SearchPolicy._field_wind_weight(game, 'yellow')
    self.assertLess(w, 1.0)
    self.assertGreater(w, 0.0)

  def test_field_wind_weight_does_not_read_hidden_identity(self):
    from ai.search_policy import SearchPolicy
    weights = []
    for kind in (Link, Virus):
      game = Game(Player('modern', None, 'yellow', 'llllvvvv'),
                  Player('modern', None, 'blue', 'llllvvvv'))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[5][4].piece = kind('blue', checked=False)
      game.board.squares[8][0].piece = Virus('yellow')
      weights.append(SearchPolicy._field_wind_weight(game, 'yellow'))
    self.assertEqual(weights[0], weights[1])

  def test_unused_za_has_option_value(self):
    # ZA is one-use: using it early spends the option. Without a price for
    # that, the policy spends it on any small gain and loses the two ZA-only
    # uses (eating behind a firewall, escaping a chaser).
    from ai.search_policy import SearchPolicy
    from modules.core.piece import Link as L, Virus as V

    game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', None, 'blue', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')))
    policy = SearchPolicy(depth=1)
    before = policy._skill_option_value(game, 'yellow')

    game.Yellow.skills['za'].used = True
    after = policy._skill_option_value(game, 'yellow')

    self.assertGreater(before, 0.0)
    self.assertEqual(after, 0.0)

  def test_za_option_value_needs_a_new_square(self):
    # If every ZA destination is also a normal move, the option is worth
    # nothing: there is no future use that a normal move cannot do.
    from ai.search_policy import SearchPolicy
    from modules.core.piece import Link as L, Virus as V

    game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', None, 'blue', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    # A Link at (1,3) right below the exit: ZA lands on (0,3), which a normal
    # move also reaches, so ZA adds nothing.
    game.board.squares[1][3].piece = L('yellow')
    game.board.squares[1][7].piece = V('blue')
    self.assertEqual(
      SearchPolicy(depth=1)._skill_option_value(game, 'yellow'), 0.0)

  def test_za_option_value_counts_a_reachable_capture(self):
    # An enemy piece behind a firewall can only be reached by ZA.
    from ai.search_policy import SearchPolicy
    from modules.core.piece import Link as L, Virus as V
    from modules.skills.firewall import FireWall

    game = Game(Player('modern', None, 'yellow', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', None, 'blue', 'llllvvvv',
                       ('lb', 'fw', 'sb', 'za', '404')))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[5][3].piece = L('yellow')
    game.board.squares[4][3].fw = FireWall('blue')
    game.board.squares[3][3].piece = L('blue', checked=True)
    game.board.squares[8][7].piece = V('yellow')
    game.board.squares[1][7].piece = V('blue')
    self.assertGreater(
      SearchPolicy(depth=1)._skill_option_value(game, 'yellow'), 0.0)

  def test_reversal_penalty_crosses_intervening_skills(self):
    # A piece walked out and back wastes two steps (Slose = -2). The previous
    # move may be separated from this turn by a skill and an enemy reply,
    # which is exactly what happened in a real match. The helper must find it
    # from the live gamelog and price the return on the utility scale.
    from ai.search_policy import SearchPolicy

    policy = SearchPolicy(depth=1)
    game = Game(Player('modern', None, 'yellow', 'llllvvvv'),
                Player('modern', None, 'blue', 'llllvvvv'))
    # Odd turns are Yellow, even turns are Blue. Blue's move at turn 2 is
    # followed by its own skill (turn 4) and Yellow replies in between.
    game.gamelog = {2: Move((6, 3), (6, 4)), 3: 'lb', 4: 'fw',
                    5: Move((8, 7), (6, 7))}
    game.turn = 6
    self.assertEqual(policy._last_own_move(game, 'blue'),
                     Move((6, 3), (6, 4)))
    self.assertEqual(policy._last_own_move(game, 'yellow'),
                     Move((8, 7), (6, 7)))

    # One step is 1/DECISIVE_STEP_MARGIN of the win-loss utility; the guide
    # puts a return trip at two wasted steps.
    self.assertEqual(policy.REVERSAL_STEPS, 2)
    self.assertEqual(policy.DECISIVE_STEP_MARGIN, 24)
    self.assertAlmostEqual(policy._reversal_cost_utility(), 2 / 24)

  def test_root_screen_demotes_a_reversal_out_of_the_deep_pass(self):
    # The deep pass keeps ACTION_LIMITS['move'] moves. A straight return that
    # screens first must not push the forward alternatives out of that pass.
    from ai.search_policy import SearchPolicy

    policy = SearchPolicy(depth=2)
    forward = [('move', Move((6, 4), (6, 5))),
               ('move', Move((6, 4), (7, 4))),
               ('move', Move((6, 4), (5, 4))),
               ('move', Move((6, 4), (7, 3))),
               ('move', Move((6, 4), (5, 3)))]
    reversal = ('move', Move((6, 4), (6, 3)))
    actions = [reversal] + forward
    # The reversal screens first on the raw static score; every other move
    # scores lower and would be cut after the first slot.
    scores = {reversal: 100.0,
              forward[0]: 50.0, forward[1]: 40.0, forward[2]: 30.0,
              forward[3]: 20.0, forward[4]: 10.0}
    with patch.object(policy, '_action_score',
                      side_effect=lambda player, game, action, *a:
                      scores[action]):
      kept = policy._root_screen(
        None, None, actions, Move((6, 3), (6, 4)))
    self.assertEqual(len([a for a in kept if a[0] == 'move']),
                     policy.ACTION_LIMITS['move'])
    self.assertNotIn(reversal, kept)
    self.assertEqual(kept, forward[:policy.ACTION_LIMITS['move']])

  def test_reversal_penalty_avoids_walking_back_across_a_skill(self):
    # A piece walked (6,3)->(6,4), then skills and a reply happened. With the
    # reversal priced on the utility scale and every move equal on its own
    # search score, the return must lose to a forward move.
    from ai.search_policy import SearchPolicy

    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=2)
    game = Game(Player('modern', 'Human', 'yellow', 'llllvvvv'), ai)
    for move in (Move((8, 0), (7, 0)), Move((2, 3), (3, 3)),
                 Move((7, 0), (6, 0)), Move((3, 3), (4, 3)),
                 Move((8, 2), (7, 2)), Move((4, 3), (5, 3)),
                 Move((6, 0), (5, 0)), Move((5, 3), (6, 3)),
                 Move((5, 0), (4, 0)), Move((6, 3), (6, 4)),
                 Move((7, 2), (6, 2))):
      self.assertTrue(game.apply_move(move))
    for player in game.players:
      player.skills.clear()
    self.assertEqual(game.player.color, 'blue')
    self.assertEqual(game.turn, 12)
    self.assertIn(Move((6, 4), (6, 3)), game.legal_moves())
    self.assertEqual(ai.policy._last_own_move(game, 'blue'),
                     Move((6, 3), (6, 4)))

    with patch.object(SearchPolicy, '_root_action_score', return_value=0.0):
      decision = ai.decision(game)
    self.assertIsNotNone(decision['move'])
    self.assertNotEqual(decision['move'], Move((6, 4), (6, 3)))

  def test_reversal_penalty_accepts_the_return_when_no_other_move_exists(self):
    # The penalty is a preference, not a ban: with only the return left, the
    # policy still plays it instead of stalling.
    from ai.search_policy import SearchPolicy

    ai = Recursion('modern', 'AI', 'blue', 'llllvvvv', depth=2)
    game = Game(Player('modern', 'Human', 'yellow', 'llllvvvv'), ai)
    for move in (Move((8, 0), (7, 0)), Move((2, 3), (3, 3)),
                 Move((7, 0), (6, 0)), Move((3, 3), (4, 3)),
                 Move((8, 2), (7, 2)), Move((4, 3), (5, 3)),
                 Move((6, 0), (5, 0)), Move((5, 3), (6, 3)),
                 Move((5, 0), (4, 0)), Move((6, 3), (6, 4)),
                 Move((7, 2), (6, 2))):
      self.assertTrue(game.apply_move(move))
    for player in game.players:
      player.skills.clear()
    # Leave only the Blue Link at (6,4) and wall its three forward neighbours
    # so the return to (6,3) is the only move available.
    for row in game.board.squares:
      for square in row:
        square.piece = None
        square.fw = None
    game.board.squares[6][4].piece = Link('blue', checked=True)
    game.board.squares[8][0].piece = Virus('yellow')
    for row, col in ((5, 4), (7, 4), (6, 5)):
      game.board.squares[row][col].fw = FireWall('yellow')

    decision = ai.decision(game)
    self.assertEqual(decision['move'], Move((6, 4), (6, 3)))

  def test_hidden_za_option_is_weighted_by_public_skill_posterior(self):
    # Blue's ZA reach from (0,7) is worth 3 score_board points; when ZA is
    # hidden, only its posterior probability (5/7) should count.
    def build(blue_skills, revealed):
      game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')),
                  Player('modern', 'B', 'blue', 'llllvvvv', blue_skills))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[7][3].piece = Link('blue')
      game.board.squares[0][7].piece = Virus('yellow')
      game.revealed_skills['blue'] = set(revealed)
      return game

    policy = SearchPolicy(depth=1)
    hidden = build(('lb', 'fw', 'sb', 'za', '404'), ())
    view = hidden.observe('yellow')
    self.assertAlmostEqual(
      policy._skill_option_value(view, 'blue'), 3.0 * 5 / 7)
    ruled_out = build(('lb', 'fw', 'vc', 'sb', '404'),
                      ('lb', 'fw', 'vc', 'sb', '404'))
    self.assertEqual(
      policy._skill_option_value(ruled_out.observe('yellow'), 'blue'), 0.0)
    revealed = build(('lb', 'fw', 'sb', 'za', '404'), ('za',))
    self.assertEqual(
      policy._skill_option_value(revealed.observe('yellow'), 'blue'), 3.0)

  def test_hidden_404_is_an_expected_defence_not_a_certainty(self):
    def build(blue_skills, revealed=()):
      game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')),
                  Player('modern', 'B', 'blue', 'llllvvvv', blue_skills))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[5][4].piece = Virus('blue', lb=True, checked=True)
      game.board.squares[5][5].piece = Link('yellow')
      game.Yellow.virus_eat = 3
      game.revealed_skills['blue'] = set(revealed)
      return game

    policy = SearchPolicy(depth=1)
    hidden = build(('lb', 'fw', 'vc', 'sb', '404'))
    view = hidden.observe('yellow')
    pressure = policy._virus_side_pressure(
      view, view.Blue, policy._legal_destinations(view))
    probability = 5 / 7
    self.assertAlmostEqual(
      pressure, 300 * probability - 24 * (1 - probability))
    revealed = build(('lb', 'fw', 'vc', 'sb', '404'), ('404',))
    view = revealed.observe('yellow')
    self.assertEqual(policy._virus_side_pressure(
      view, view.Blue, policy._legal_destinations(view)), 300.0)
    ruled_out = build(('lb', 'fw', 'vc', 'sb', 'za'),
                      ('lb', 'fw', 'vc', 'sb', 'za'))
    view = ruled_out.observe('yellow')
    self.assertEqual(policy._virus_side_pressure(
      view, view.Blue, policy._legal_destinations(view)), -24.0)

  def test_hidden_za_is_a_possible_threat_only_when_the_posterior_allows(self):
    def build(ruleset, revealed=(), blue_skills=None):
      game = Game(Player(ruleset, 'Y', 'yellow', 'llllvvvv'),
                  Player(ruleset, 'B', 'blue', 'vvvvllll',
                         blue_skills))
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[6][3].piece = Link('yellow')
      game.board.squares[3][3].piece = Virus('blue')
      if revealed:
        game.revealed_skills['blue'] = set(revealed)
      return game

    modern = build('modern')
    view = modern.observe('yellow')
    self.assertTrue(SearchPolicy._threatened(view, 'blue', (6, 3)))
    # 5 revealed skills can exclude ZA: the Virus at (3,3) cannot reach (6,3).
    ruled_out = build('modern', ('lb', 'fw', 'vc', 'sb', '404'),
                      ('lb', 'fw', 'vc', 'sb', '404'))
    self.assertFalse(SearchPolicy._threatened(
      ruled_out.observe('yellow'), 'blue', (6, 3)))
    used = build('modern', ('za',), ('lb', 'fw', 'sb', 'za', '404'))
    used.Blue.skills['za'].used = True
    self.assertFalse(SearchPolicy._threatened(
      used.observe('yellow'), 'blue', (6, 3)))
    classic = build('classic')
    self.assertFalse(SearchPolicy._threatened(
      classic.observe('yellow'), 'blue', (6, 3)))

  def test_skill_posterior_only_reads_revealed_enemy_skills(self):
    first = Game(Player('modern', 'Y', 'yellow', 'llllvvvv',
                        ('lb', 'fw', 'vc', 'sb', '404')),
                 Player('modern', 'B', 'blue', 'vvvvllll',
                        ('lb', 'fw', 'rv', 'za', '404')))
    second = Game(Player('modern', 'Y', 'yellow', 'llllvvvv',
                         ('lb', 'fw', 'vc', 'sb', '404')),
                  Player('modern', 'B', 'blue', 'vvvvllll',
                         ('lb', 'fw', 'vc', 'sb', '404')))
    policy = SearchPolicy(depth=2)
    for game in (first, second):
      view = game.observe('yellow')
      posterior = policy._skill_posterior(view, view.Blue)
      self.assertEqual(len(posterior.hypotheses), 21)
      self.assertEqual(posterior.unknown(), tuple(sorted(
        ('lb', 'fw', 'vc', 'sb', '404', 'rv', 'za'))))
      self.assertAlmostEqual(policy._skill_available_probability(
        view, view.Blue, 'za'), 5 / 7)

  def test_recursion_keeps_lb_off_the_checked_virus_while_sb_may_answer(self):
    def build(revealed_set):
      ai = Recursion('modern', 'B', 'blue', 'vllvvllv',
                     ('lb', 'fw', 'vc', 'sb', 'rv'), depth=4)
      rest = [skill for skill in
              ('lb', 'fw', 'vc', 'sb', '404', 'rv', 'za')
              if skill not in revealed_set]
      actual = tuple(list(revealed_set) + rest[:5 - len(revealed_set)])
      human = Player('modern', 'Y', 'yellow', 'lvvllvvl', actual)
      game = Game(human, ai)
      for row in game.board.squares:
        for square in row:
          square.piece = None
      board = game.board.squares
      board[6][3].piece = Virus('blue', lb=True)
      board[8][1].piece = Virus('blue')
      board[8][6].piece = Link('blue')
      board[1][2].piece = Link('yellow')
      board[0][4].piece = Virus('yellow')
      ai.skills['lb'].used = True
      human.virus_eat = 3
      game.revealed_skills['yellow'] = set(revealed_set)
      self.assertTrue(game.apply_skill('vc', (6, 3)))
      return ai, game

    # SB hidden: Blue cannot know SB is absent, so it moves the checked Virus
    # out of Sand Box range instead of installing LB on it.
    ai, game = build(('vc',))
    with contextlib.redirect_stdout(io.StringIO()):
      hidden = ai.decision(game)
    self.assertIsNotNone(hidden['move'])
    self.assertIsNone(hidden['skill'])

    # SB revealed: the one-use Sand Box is certain, so LB (6,3) is chosen.
    ai, game = build(('vc', 'sb'))
    with contextlib.redirect_stdout(io.StringIO()):
      known = ai.decision(game)
    self.assertEqual(known['skill'], ['lb', (6, 3)])


if __name__ == '__main__':
  unittest.main()

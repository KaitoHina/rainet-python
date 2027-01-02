"""Recursion should retain a card until it changes a concrete continuation."""

import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ai.belief import FormationBelief
from ai.recursion import Recursion
from ai.search_policy import SearchPolicy
from ai.skill_tactics import SkillTactics
from modules.core.game import Game
from modules.core.move import Move
from modules.core.piece import Link, Virus
from modules.core.player import Player


class SkillTacticsTests(unittest.TestCase):
  def game(self, skills=('lb', 'fw', 'vc', 'sb', '404'), depth=3):
    ai = Recursion('modern', 'Y', 'yellow', 'lvvllvvl', skills, depth=depth)
    game = Game(ai, Player('modern', 'B', 'blue', 'vllvvllv'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    return game

  def options(self, game):
    ai = game.Yellow
    view = game.observe(ai.color)
    ai.policy._update_belief(ai, game, view)
    return ai.policy._candidates(view, ai.DEPTH)

  def choose(self, game):
    with contextlib.redirect_stdout(io.StringIO()):
      return game.Yellow.decision(game)

  def test_quiet_baselines_save_cards_even_with_a_boost(self):
    for mode in ('classic', 'modern'):
      for color in ('yellow', 'blue'):
        with self.subTest(mode=mode, color=color):
          ai = Recursion(mode, 'AI', color, 'lvvllvvl', depth=3)
          enemy = 'blue' if color == 'yellow' else 'yellow'
          g = Game(ai, Player(mode, 'B', enemy, 'vllvvllv'))
          if color == 'blue':
            g.next_player()
          row = 1 if color == 'blue' else 8
          g.board.squares[row][0].piece.lb = True
          ai.skills['lb'].used = True
          ai.policy._update_belief(ai, g, g.observe(color))
          self.assertEqual({a[0] for a in ai.policy._candidates(
            g.observe(color), 3)}, {'move'})

  def test_404_transfers_link_for_fourth_point_only_if_safe(self):
    g = self.game()
    b = g.board.squares
    b[1][3].piece = Virus('yellow')
    b[8][1].piece = Link('yellow')
    b[2][7].piece = Virus('blue')
    b[4][7].piece = Link('blue')
    g.Yellow.link_eat = 3
    self.assertEqual(self.choose(g)['skill'], ['404', (1, 3), (8, 1), True])
    self.assertFalse(g.Yellow.skills['404'].used)
    b[1][2].piece = Virus('blue')
    self.assertNotIn('404', {a[0] for a in self.options(g)})

  def test_404_concealment_and_rescue_are_distinct(self):
    g = self.game()
    b = g.board.squares
    b[6][2].piece = Link('yellow')
    b[8][0].piece = Virus('yellow')
    b[6][3].piece = Virus('blue')
    action = ('404', (6, 2), (8, 0))
    self.assertNotIn((*action, True), self.options(g))
    for r, c in ((5, 2), (6, 1), (7, 2)):
      b[r][c].piece = Virus('yellow')
    self.assertIn((*action, True), self.options(g))
    self.assertNotIn((*action, False), self.options(g))
    b[6][2].piece.checked = True
    self.assertIn((*action, False), self.options(g))
    b[6][2].piece.sb = True
    self.assertNotIn('404', {a[0] for a in self.options(g)})

  def test_check_changes_a_fourth_virus_capture_decision(self):
    g = self.game()
    b = g.board.squares
    b[6][3].piece = Virus('yellow', lb=True)
    g.Yellow.skills['lb'].used = True
    b[8][1].piece = Link('yellow')
    b[4][3].piece = Virus('blue')
    for r, c in ((4, 7), (1, 2), (1, 0)):
      b[r][c].piece = Link('blue')
    g.Yellow.link_eat, g.Yellow.virus_eat = 1, 3
    self.assertEqual(self.choose(g)['skill'], ['vc', (4, 3)])
    self.assertFalse(b[4][3].piece.checked)
    self.assertAlmostEqual(g.Yellow.policy.belief.link_probability((4, 3)), 3/4)

  def test_simulated_move_then_check_updates_only_that_branch(self):
    g = self.game()
    b = g.board.squares
    b[6][3].piece = Link('yellow')
    b[8][1].piece = Virus('yellow', lb=True)
    g.Yellow.skills['lb'].used = True
    b[5][4].piece = Virus('blue', lb=True)
    g.Blue.skills['lb'].used = True
    for r, c in ((4, 7), (1, 2), (1, 0)):
      b[r][c].piece = Link('blue')
    g.Yellow.link_eat, g.Yellow.virus_eat = 1, 3
    self.choose(g)
    original = g.Yellow.policy.belief
    view = g.observe('yellow')
    view.next_player()
    move = Move((1, 2), (1, 3))
    self.assertTrue(view.apply_move(move))
    child = original.after_action(view, ('move', move))
    self.assertTrue(view.apply_skill('vc', (5, 4)))
    view.board.squares[5][4].piece = Virus('blue', lb=True, checked=True)
    checked = child.after_action(view, ('vc', (5, 4)))
    self.assertEqual(checked.link_probability((1, 3)), 1)
    self.assertNotIn((1, 3), original.probabilities())
    self.assertIn((1, 2), original.probabilities())

  def test_vc_lock_depends_on_the_actual_reply(self):
    for reply in ('move', 'lb', '404'):
      with self.subTest(reply=reply):
        g = self.game(depth=2)
        b = g.board.squares
        b[6][3].piece = Link('yellow')
        b[8][1].piece = Virus('yellow', lb=True)
        g.Yellow.skills['lb'].used = True
        b[4][3].piece = Virus('blue', lb=True)
        g.Blue.skills['lb'].used = True
        for r, c in ((4, 7), (1, 2), (1, 0)):
          b[r][c].piece = Link('blue', checked=True)
        g.Yellow.link_eat, g.Yellow.virus_eat = 1, 3
        self.assertIn(('vc', (4, 3)), self.options(g))
        self.assertTrue(g.apply_skill('vc', (4, 3)))
        if reply == 'move':
          self.assertTrue(g.apply_move(Move((1, 0), (2, 0))))
          self.assertEqual(self.choose(g)['skill'], ['sb', (4, 3)])
        else:
          if reply == 'lb':
            self.assertTrue(g.apply_skill('lb', (4, 3)))
          else:
            self.assertTrue(g.apply_skill('404', (4, 3), (1, 0), False))
          self.assertNotIn(('sb', (4, 3)), self.options(g))

  def test_sandbox_unchecked_target_needs_evidence_and_pressure(self):
    g = self.game()
    b = g.board.squares
    b[6][3].piece = Link('yellow')
    b[4][3].piece = Virus('blue', lb=True)
    g.Blue.skills['lb'].used = True
    for r, c in ((1, 2), (1, 0), (1, 5)):
      b[r][c].piece = Virus('blue')
    self.assertNotIn(('sb', (4, 3)), self.options(g))
    g.Yellow.link_eat = 3
    g.Yellow.policy.belief = None
    self.assertIn(('sb', (4, 3)), self.options(g))
    b[6][3].piece = None
    b[8][0].piece = Link('yellow')
    self.assertNotIn(('sb', (4, 3)), self.options(g))

  def test_fw_must_remove_a_threat_or_delay_a_route(self):
    g = self.game()
    b = g.board.squares
    b[6][3].piece = Link('yellow')
    b[4][3].piece = Virus('blue', lb=True)
    options = self.options(g)
    self.assertIn(('fw', (5, 3)), options)
    self.assertIn(('fw', (6, 3)), options)
    self.assertNotIn(('fw', (3, 7)), options)
    self.assertTrue(g.apply_skill('fw', (5, 3)))
    g.next_player()
    self.assertNotIn(('fw', (5, 3)), self.options(g))
    self.assertIsNotNone(b[5][3].fw)

  def test_fw_delays_an_actual_two_move_route_only_without_a_detour(self):
    g = self.game()
    b = g.board.squares
    b[8][0].piece = Virus('yellow')
    b[5][3].piece = Link('blue', lb=True, checked=True)
    self.assertIn(('fw', (6, 3)), self.options(g))
    b[6][2].piece, b[5][3].piece = b[5][3].piece, None
    self.assertNotIn(('fw', (6, 3)), self.options(g))

  def test_za_reserve_uses_the_owners_direction_on_both_turns(self):
    g = self.game(('lb', 'fw', 'za', 'sb', '404'))
    g.board.squares[6][3].piece = Link('yellow')
    g.board.squares[3][3].piece = Link('blue', checked=True)
    p = g.Yellow.policy
    value = p._skill_option_value(g, 'yellow')
    self.assertGreater(value, 0)
    g.next_player()
    self.assertEqual(p._skill_option_value(g, 'yellow'), value)
    self.assertIs(g.player, g.Blue)

  def test_rv_targets_sb_unlock_not_generic_piece_protection(self):
    g = self.game(('lb', 'fw', 'rv', 'sb', 'za'))
    b = g.board.squares
    b[6][3].piece = Virus('yellow')
    b[8][1].piece = Link('yellow')
    b[4][3].piece = Virus('blue', lb=True)
    g.Blue.skills['lb'].used = True
    for r, c in ((4, 7), (1, 2), (1, 0)):
      b[r][c].piece = Link('blue')
    # RV does not protect a Virus that an ordinary enemy piece can take.
    self.assertNotIn('rv', {a[0] for a in self.options(g)})
    # A reachable enemy SB is a concrete RV interaction.
    b[4][3].piece = Virus('blue', sb=True)
    self.assertIn(('rv', (6, 3)), self.options(g))

  def test_rv_exit_trap_is_candidate_for_last_virus_against_link_entry(self):
    g = self.game(('lb', 'fw', 'rv', 'sb', 'za'))
    b = g.board.squares
    # Blue's exit is an ordinary square for Yellow, so a Yellow Virus can
    # occupy it. The last Virus makes a capture there lose immediately.
    b[9][3].piece = Virus('yellow')
    b[8][3].piece = Link('blue')
    g.Blue.virus_eat = 3
    self.assertIn(('rv', (9, 3)), self.options(g))

  def test_rv_can_prepare_to_unlock_own_unrevealed_sandbox_piece(self):
    g = self.game(('lb', 'fw', 'rv', 'sb', 'za'), depth=4)
    g.board.squares[6][3].piece = Virus('yellow', sb=True)
    g.board.squares[8][0].piece = Link('yellow')
    g.board.squares[1][7].piece = Link('blue')

    self.assertIn(('rv', (6, 3)), self.options(g))
    self.assertTrue(g.apply_skill('rv', (6, 3)))
    self.assertTrue(g.apply_move(Move((1, 7), (2, 7))))
    self.assertTrue(g.apply_move(Move((6, 3), (5, 3))))
    self.assertTrue(g.apply_move(Move((2, 7), (1, 7))))
    self.assertTrue(g.apply_move(Move((5, 3), (6, 3))))
    piece = g.board.squares[6][3].piece
    self.assertFalse(piece.sb)
    self.assertTrue(piece.rv_unlocked)
    self.assertTrue(piece.checked)

  def test_rv_does_not_assume_a_locked_virus_can_leave_its_square(self):
    g = self.game(('lb', 'fw', 'rv', 'sb', 'za'), depth=4)
    g.board.squares[6][3].piece = Virus(
      'yellow', sb=True, checked=True, sb_captured=True)
    g.board.squares[8][0].piece = Link('yellow')
    g.board.squares[1][7].piece = Link('blue')

    self.assertNotIn(('rv', (6, 3)), self.options(g))

  def test_za_kept_if_another_piece_can_take_the_checked_link(self):
    g = self.game(('lb', 'fw', 'za', 'sb', '404'))
    b = g.board.squares
    b[6][3].piece = Virus('yellow')
    b[3][2].piece = Virus('yellow')
    b[3][3].piece = Link('blue', checked=True)
    b[1][7].piece = Virus('blue')
    self.assertNotIn(('za', (6, 3)), self.options(g))
    self.assertEqual(self.choose(g)['move'], Move((3, 2), (3, 3)))

  def test_za_escape_requires_a_safe_server_route(self):
    g = self.game(('lb', 'fw', 'za', 'sb', '404'), depth=5)
    b = g.board.squares
    b[6][3].piece = Link('yellow', lb=True)
    b[6][4].piece = Virus('blue')
    # The Link is under attack and ZA moves it to a safe square. A safe
    # square alone is not enough to spend the one-use skill.
    with patch.object(SearchPolicy, '_can_enter_within', return_value=False):
      self.assertFalse(SearchPolicy._za_is_tactical(g, (6, 3), 5))
    with patch.object(SearchPolicy, '_can_enter_within', return_value=True):
      self.assertTrue(SearchPolicy._za_is_tactical(g, (6, 3), 5))

  def test_vc_to_sb_requires_three_to_one_virus_odds(self):
    g = self.game()
    b = g.board.squares
    b[5][3].piece = Link('yellow')
    b[4][3].piece = Virus('blue', lb=True)
    policy = SimpleNamespace(_enemy_link_probability=lambda game, pos: 0.4)
    tactics = SkillTactics(policy, g, 4)
    self.assertFalse(tactics.useful(('vc', (4, 3))))
    policy._enemy_link_probability = lambda game, pos: 0.25
    tactics = SkillTactics(policy, g, 4)
    self.assertTrue(tactics.useful(('vc', (4, 3))))

  def test_last_boosted_virus_is_unboosted_if_no_404_can_clear_vc(self):
    g = self.game(('lb', 'fw', 'vc', 'sb', 'rv'))
    piece = Virus('yellow', lb=True)
    g.board.squares[6][3].piece = piece
    g.board.squares[5][3].piece = Link('blue')
    g.Yellow.skills['lb'].used = True
    g.Blue.virus_eat = 3
    self.assertIn(('lb', (6, 3)), self.options(g))
    self.assertLess(g.Yellow.policy._virus_capture_pressure(g), 0)

    piece.lb = False
    g.Yellow.skills['lb'].used = False
    self.assertGreater(g.Yellow.policy._virus_capture_pressure(g), 250)

  def test_404_allows_boosted_last_virus_to_remain_a_capture_deterrent(self):
    g = self.game(('lb', 'fw', 'vc', 'sb', '404'))
    g.board.squares[6][3].piece = Virus('yellow', lb=True)
    g.board.squares[5][3].piece = Link('blue')
    g.Yellow.skills['lb'].used = True
    g.Blue.virus_eat = 3
    self.assertNotIn(('lb', (6, 3)), self.options(g))
    self.assertGreater(g.Yellow.policy._virus_capture_pressure(g), 250)

  def test_last_virus_keeps_lb_when_sb_is_ruled_out_by_the_posterior(self):
    ai = Recursion('modern', 'Y', 'yellow', 'lvvllvvl',
                   ('lb', 'fw', 'vc', 'sb', 'rv'), depth=3)
    g = Game(ai, Player('modern', 'B', 'blue', 'vllvvllv',
                        ('lb', 'fw', 'vc', '404', 'za')))
    for row in g.board.squares:
      for square in row:
        square.piece = None
    g.board.squares[6][3].piece = Virus('yellow', lb=True)
    g.board.squares[5][3].piece = Link('blue')
    g.Yellow.skills['lb'].used = True
    g.Blue.virus_eat = 3
    # Five revealed skills leave no room for SB: VC->SB is impossible, so the
    # LB on the last Virus is not a liability and stays.
    g.revealed_skills['blue'] = {'lb', 'fw', 'vc', '404', 'za'}
    self.assertNotIn(('lb', (6, 3)), self.options(g))
    self.assertTrue(g.board.squares[6][3].piece.lb)
    # With SB back in the possible pool, the same position exposes the Virus.
    g.revealed_skills['blue'] = set()
    self.assertIn(('lb', (6, 3)), self.options(g))

  def test_late_game_bait_is_weak_virus_evidence_after_404(self):
    g = self.game()
    b = g.board.squares
    b[4][3].piece = Link('yellow')
    b[3][3].piece = Virus('blue')
    b[2][5].piece = Virus('blue')
    # Publicly record a recent 404 and a move that places an unknown enemy
    # piece in a capturable square while Virus capture would end the game.
    g.Yellow.virus_eat = 3
    g.Yellow.link_eat = 3
    g.gamelog = {2: '404', 4: Move((4, 4), (3, 3))}
    view = g.observe('yellow')
    view.board.squares[3][3].piece.name = 'unknown'
    belief = FormationBelief('yellow')
    belief.update(view, g.gamelog)
    self.assertLess(belief.link_probability((3, 3)), 0.5)
    self.assertGreater(belief.link_probability((3, 3)), 0.0)

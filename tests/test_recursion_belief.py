"""Public-information identity inference for the recursive opponent."""

import contextlib
import io
import unittest

from ai.belief import FormationBelief
from ai.recursion import Recursion
from modules.core.game import Game
from modules.core.move import Move
from modules.core.piece import Link, Virus
from modules.core.player import Player


class FormationBeliefTests(unittest.TestCase):
  def game(self, setup='llllvvvv'):
    ai = Recursion('classic', 'CPU', 'yellow', 'vvvvllll', depth=1)
    return Game(ai, Player('classic', 'Human', 'blue', setup))

  def test_starting_formation_is_uniform_and_does_not_read_hidden_setup(self):
    first = self.game('llllvvvv')
    second = self.game('vvvvllll')
    first_belief = FormationBelief('yellow')
    second_belief = FormationBelief('yellow')

    first_belief.update(first.observe('yellow'), first.gamelog)
    second_belief.update(second.observe('yellow'), second.gamelog)

    for position in ((1, 0), (1, 1), (2, 3)):
      self.assertAlmostEqual(first_belief.link_probability(position), 0.5)
      self.assertAlmostEqual(second_belief.link_probability(position), 0.5)

  def test_public_forward_move_changes_the_moved_pieces_probability(self):
    game = self.game()
    belief = FormationBelief('yellow')
    belief.update(game.observe('yellow'), game.gamelog)
    game.next_player()
    self.assertTrue(game.apply_move(Move((1, 0), (2, 0))))

    belief.update(game.observe('yellow'), game.gamelog)

    self.assertGreater(belief.link_probability((2, 0)), 0.5)
    self.assertLess(belief.link_probability((1, 1)), 0.5)
    self.assertAlmostEqual(sum(belief.probabilities().values()), 4)

  def test_accumulated_forward_evidence_is_calibrated(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[2][2].piece = Virus('blue')
    game.board.squares[8][4].piece = Link('blue')
    game.Yellow.link_eat = 3
    belief = FormationBelief('yellow')
    view = game.observe('yellow')
    belief.update(view, game.gamelog)
    belief._evidence = {(2, 2): 1.5, (8, 4): 0.0}

    belief._update_probabilities(view)

    probability = belief.link_probability((2, 2))
    self.assertGreater(probability, 0.6)
    self.assertLess(probability, 0.7)

  def test_reveal_and_public_score_constrain_all_unknown_pieces(self):
    game = self.game()
    belief = FormationBelief('yellow')
    game.board.squares[1][0].piece.checked = True
    game.Yellow.virus_eat = 3
    for position in ((1, 5), (1, 6), (1, 7)):
      game.board.squares[position[0]][position[1]].piece = None
    belief.update(game.observe('yellow'), game.gamelog)

    self.assertEqual(belief.link_probability((1, 0)), 1)
    self.assertAlmostEqual(sum(belief.probabilities().values()), 4)

  def test_hidden_server_piece_remains_in_the_formation_probability_pool(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        if square.piece is not None and square.piece.color == 'blue':
          square.piece = None
    game.board.squares[2][4].piece = Virus('blue')
    game.board.squares[3][4].piece = Link('blue')
    game.board.squares[4][4].piece = Virus('blue')
    game.Yellow.serverStack.append(Link('blue'))
    game.Yellow.link_eat = 1
    belief = FormationBelief('yellow')

    belief.update(game.observe('yellow'), game.gamelog)

    # Three of the four unaccounted identities are Links. The hidden server
    # entry remains the fourth formation slot instead of forcing each board
    # Unknown to be a Link.
    self.assertAlmostEqual(belief.link_probability((2, 4)), 0.75)
    self.assertAlmostEqual(belief.link_probability((3, 4)), 0.75)
    self.assertAlmostEqual(belief.link_probability((4, 4)), 0.75)
    self.assertEqual(belief.server_link_count_probabilities(),
                     {0: 0.25, 1: 0.75})

  def test_404_hides_previous_identity_evidence(self):
    game = self.game()
    belief = FormationBelief('yellow')
    game.board.squares[1][0].piece.checked = True
    belief.update(game.observe('yellow'), game.gamelog)
    self.assertEqual(belief.link_probability((1, 0)), 1)
    game.next_player()
    self.assertTrue(game.apply_skill('404', (1, 0), (1, 1), False))

    belief.update(game.observe('yellow'), game.gamelog)

    self.assertAlmostEqual(belief.link_probability((1, 0)), 0.5)

  def test_last_virus_risk_makes_recursion_decline_unknown_capture(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[5][4].piece = Link('yellow')
    game.board.squares[4][4].piece = Virus('blue')
    game.board.squares[1][0].piece = Link('blue')
    game.Yellow.link_eat = 3
    game.Yellow.virus_eat = 3
    for skill in game.Yellow.skills.values():
      skill.used = True

    with contextlib.redirect_stdout(io.StringIO()):
      decision = game.Yellow.decision(game)

    self.assertIsNotNone(decision['move'])
    self.assertNotEqual(decision['move'].end, (4, 4))
    self.assertTrue(game.apply_move(decision['move']))

  def test_known_link_is_still_captured_at_three_viruses(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[5][4].piece = Link('yellow')
    game.board.squares[4][4].piece = Link('blue', checked=True)
    game.board.squares[1][0].piece = Virus('blue')
    game.Yellow.link_eat = 3
    game.Yellow.virus_eat = 3
    for skill in game.Yellow.skills.values():
      skill.used = True

    with contextlib.redirect_stdout(io.StringIO()):
      decision = game.Yellow.decision(game)

    self.assertEqual(decision['move'].end, (4, 4))

  def test_uncertain_likely_link_is_not_captured_at_three_viruses(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[7][4].piece = Link('yellow')
    game.board.squares[2][4].piece = Link('blue')
    game.board.squares[1][0].piece = Virus('blue')
    game.Yellow.link_eat = game.Yellow.virus_eat = 3
    for skill in game.Yellow.skills.values():
      skill.used = True
    game.next_player()
    for start, end in (((2, 4), (3, 4)), ((3, 4), (4, 4)),
                       ((4, 4), (5, 4)), ((5, 4), (6, 4))):
      self.assertTrue(game.apply_move(Move(start, end)))
      if end != (6, 4):
        game.next_player()

    with contextlib.redirect_stdout(io.StringIO()):
      decision = game.Yellow.decision(game)

    probability = game.Yellow.policy.belief.link_probability((6, 4))
    self.assertGreater(probability, 0.5)
    self.assertLess(probability, 1.0)
    self.assertNotEqual(decision['move'].end, (6, 4))

  def test_same_public_actions_yield_same_belief_for_different_secrets(self):
    beliefs = []
    for setup in ('llllvvvv', 'vvvvllll'):
      game = self.game(setup)
      belief = FormationBelief('yellow')
      belief.update(game.observe('yellow'), game.gamelog)
      game.next_player()
      self.assertTrue(game.apply_move(Move((1, 0), (2, 0))))
      belief.update(game.observe('yellow'), game.gamelog)
      beliefs.append(belief.probabilities())
    self.assertEqual(beliefs[0], beliefs[1])

  def test_hidden_identity_does_not_change_capture_decision(self):
    decisions = []
    for target_kind in (Virus, Link):
      game = self.game()
      for row in game.board.squares:
        for square in row:
          square.piece = None
      game.board.squares[5][4].piece = Link('yellow')
      game.board.squares[4][4].piece = target_kind('blue')
      game.board.squares[1][0].piece = (
        Link('blue') if target_kind is Virus else Virus('blue'))
      game.Yellow.link_eat = game.Yellow.virus_eat = 3
      for skill in game.Yellow.skills.values():
        skill.used = True
      with contextlib.redirect_stdout(io.StringIO()):
        decisions.append(game.Yellow.decision(game)['move'])

    self.assertEqual(decisions[0], decisions[1])

  def test_modern_za_avoids_uncertain_fourth_virus(self):
    skills = ('lb', 'fw', 'sb', 'za', '404')
    ai = Recursion('modern', 'CPU', 'yellow', 'vvvvllll',
                   selected_skills=skills, depth=1)
    game = Game(ai, Player('modern', 'Human', 'blue', 'llllvvvv',
                           selected_skills=skills))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[8][0].piece = Link('yellow')
    game.board.squares[6][0].piece = Virus('blue')
    game.board.squares[1][7].piece = Link('blue')
    ai.link_eat = ai.virus_eat = 3

    with contextlib.redirect_stdout(io.StringIO()):
      decision = ai.decision(game)

    self.assertNotEqual(decision['skill'], ['za', (8, 0)])

  def test_new_game_resets_previous_public_evidence(self):
    first = self.game()
    second = self.game()
    policy = first.Yellow.policy
    policy._update_belief(first.Yellow, first, first.observe('yellow'))
    first.next_player()
    self.assertTrue(first.apply_move(Move((1, 0), (2, 0))))
    policy._update_belief(first.Yellow, first, first.observe('yellow'))
    self.assertGreater(policy.belief.link_probability((2, 0)), 0.5)

    policy._update_belief(second.Yellow, second, second.observe('yellow'))

    self.assertAlmostEqual(policy.belief.link_probability((1, 0)), 0.5)


if __name__ == '__main__':
  unittest.main()

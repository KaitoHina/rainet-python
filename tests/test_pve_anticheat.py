"""Verify no PvE model can inspect hidden opponent pieces, skills, traps, or entries."""

import contextlib
import io
import random
import unittest

from ai.randomAI import RamdomMove
from ai.recursion import Recursion
from modules.core.game import Game
from modules.core.piece import Link, Virus
from modules.core.player import Player
from modules.skills.rabbit_virus import RabbitTrap


class PvEAntiCheatTests(unittest.TestCase):
  def _setup_hidden_variants(self, ruleset, opponent_factory):
    """Build two games identical in public state but opposite in all hidden info."""
    y_skills_a = ('lb', 'fw', 'rv', 'za', '404') if ruleset == 'modern' else None
    y_skills_b = ('lb', 'fw', 'vc', 'sb', '404') if ruleset == 'modern' else None
    games = []
    for formation, skills, server_kind, rv_pos in (
      ('llllvvvv', y_skills_a, Link, (8, 0)),
      ('vvvvllll', y_skills_b, Virus, (8, 7)),
    ):
      human = Player(ruleset, 'Human', 'yellow', formation, skills)
      ai = opponent_factory()
      game = Game(human, ai)
      # Place one unchecked enemy piece in Blue's server with opposite kind.
      hidden_entry = server_kind('yellow', checked=False)
      game.Blue.serverStack.append(hidden_entry)
      if server_kind is Link:
        human.link_enter = 1
      else:
        human.virus_enter = 1
      if ruleset == 'modern':
        game.board.squares[rv_pos[0]][rv_pos[1]].rv = RabbitTrap('yellow')
      game.next_player()  # AI (blue) to move
      games.append((game, ai))
    return games

  def test_random_ai_decision_is_invariant_to_all_hidden_human_state(self):
    games = self._setup_hidden_variants(
      'modern',
      lambda: RamdomMove('modern', 'Random', 'blue', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')),
    )
    decisions = []
    for game, ai in games:
      random.seed(42)
      decisions.append(ai.decision(game))
    self.assertEqual(decisions[0]['move'], decisions[1]['move'])
    self.assertEqual(
      None if decisions[0]['skill'] is None else decisions[0]['skill'][0],
      None if decisions[1]['skill'] is None else decisions[1]['skill'][0],
    )

  def test_recursion_search_and_node_count_are_invariant_to_all_hidden_state(self):
    for ruleset in ('classic', 'modern'):
      with self.subTest(ruleset=ruleset):
        skills = ('lb', 'fw', 'sb', 'za', '404') if ruleset == 'modern' else None
        games = self._setup_hidden_variants(
          ruleset,
          lambda s=skills, r=ruleset: Recursion(r, 'AI', 'blue', 'llllvvvv', s, depth=2),
        )
        results = []
        for game, ai in games:
          random.seed(13)
          with contextlib.redirect_stdout(io.StringIO()):
            decision = ai.decision(game)
          results.append((decision, ai.counter))
        self.assertEqual(results[0], results[1])

  def test_skill_posterior_is_invariant_to_hidden_opponent_skills(self):
    """Hidden skill selection must not change the posterior or own decision."""
    results = []
    for skills in (
      ('lb', 'fw', 'rv', 'za', '404'),
      ('lb', 'fw', 'vc', 'sb', '404'),
    ):
      human = Player('modern', 'Human', 'yellow', 'llllvvvv', skills)
      ai = Recursion('modern', 'AI', 'blue', 'vvvvllll',
                     ('lb', 'fw', 'vc', 'sb', 'rv'), depth=2)
      game = Game(human, ai)
      game.revealed_skills['yellow'] = {'fw'}
      observed = game.observe('blue')
      posterior = ai.policy._skill_posterior(observed, observed.Yellow)
      random.seed(21)
      with contextlib.redirect_stdout(io.StringIO()):
        decision = ai.decision(game)
      results.append((
        tuple(posterior.hypotheses),
        posterior.unknown(),
        [(skill, posterior.probability(skill))
         for skill in ('lb', 'fw', 'vc', 'sb', '404', 'rv', 'za')],
        ai.counter,
        decision,
      ))
    self.assertEqual(results[0], results[1])
    # One revealed skill (fw) in modern: choose 4 of the remaining 6 => 15
    # hypotheses, each unknown skill has marginal probability 4/6 = 2/3.
    self.assertEqual(len(results[0][0]), 15)
    self.assertAlmostEqual(results[0][2][2][1], 4 / 6)


if __name__ == '__main__':
  unittest.main()

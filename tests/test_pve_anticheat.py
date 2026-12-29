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


if __name__ == '__main__':
  unittest.main()

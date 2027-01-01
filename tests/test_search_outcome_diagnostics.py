"""Opt-in outcome diagnostics for a saved Recursion match."""

from pathlib import Path
import unittest

from ai.outcome_diagnostics import estimate_candidate_outcomes
from ai.recursion import Recursion
from modules.core.game import Game
from modules.core.match_log import apply_recorded_action, load_match_record
from modules.core.move import Move
from modules.core.player import Player


MATCH_PATH = (Path(__file__).resolve().parents[1] / 'match_logs' /
              '20261231_153119_ca5a57.json')
MATCH_TURN = 88


class SearchOutcomeDiagnosticsTests(unittest.TestCase):
  @unittest.skipUnless(MATCH_PATH.is_file(),
                       'requires the local 20261231_153119 match log')
  def test_print_candidate_outcomes_for_logged_turn(self):
    record = load_match_record(MATCH_PATH)
    yellow = Player(
      record.ruleset, record.yellow['name'], 'yellow',
      record.yellow['piece_init'], record.yellow['selected_skills'],
    )
    blue = Recursion(
      record.ruleset, record.blue['name'], 'blue',
      record.blue['piece_init'], record.blue['selected_skills'], depth=4,
    )
    game = Game(yellow, blue)

    for action in record.actions:
      if action['turn'] >= MATCH_TURN:
        break
      self.assertTrue(apply_recorded_action(game, action), action)

    self.assertEqual(game.turn, MATCH_TURN)
    self.assertIs(game.player, blue)
    observed = game.observe('blue')
    observed._search_root_color = 'blue'
    blue.policy._update_belief(blue, game, observed)

    estimates = estimate_candidate_outcomes(blue, observed)
    self.assertTrue(estimates)
    print('\nCandidate outcomes within search depth 4')
    for estimate in estimates:
      score = estimate.search_score
      score_text = ('+inf' if score == float('inf') else
                    '-inf' if score == float('-inf') else f'{score:+.1f}')
      outcome = estimate.outcomes
      print(
        f'{estimate.action!s:50} score={score_text:>12}  '
        f'win={outcome.win:.1%} draw={outcome.draw:.1%} '
        f'loss={outcome.loss:.1%} unresolved={outcome.unresolved:.1%}'
      )
      self.assertAlmostEqual(
        outcome.win + outcome.draw + outcome.loss + outcome.unresolved, 1.0)

    capture = next(
      estimate for estimate in estimates
      if estimate.action == ('move', Move((1, 2), (2, 2)))
    )
    self.assertAlmostEqual(capture.outcomes.win, 0.6456563062)
    self.assertAlmostEqual(capture.outcomes.loss, 0.3543436938)
    self.assertEqual(capture.outcomes.draw, 0)
    self.assertEqual(capture.outcomes.unresolved, 0)

    sandbox = next(
      estimate for estimate in estimates
      if estimate.action == ('sb', (8, 3))
    )
    self.assertGreater(sandbox.outcomes.win, 0)
    self.assertGreater(sandbox.outcomes.loss, 0)
    self.assertAlmostEqual(
      sandbox.outcomes.draw, blue.policy.outcome_calibration.draw_probability)
    self.assertEqual(sandbox.outcomes.unresolved, 0)
    self.assertGreater(
      sandbox.outcomes.win - sandbox.outcomes.loss,
      capture.outcomes.win - capture.outcomes.loss,
    )

    safest_move = estimates[0]
    self.assertEqual(safest_move.action, ('sb', (8, 3)))
    self.assertGreaterEqual(
      safest_move.outcomes.win - safest_move.outcomes.loss,
      sandbox.outcomes.win - sandbox.outcomes.loss,
    )
    decision = blue.decision(game)
    self.assertEqual(decision['skill'], ['sb', (8, 3)])
    self.assertIsNone(decision['move'])


if __name__ == '__main__':
  unittest.main(verbosity=2)

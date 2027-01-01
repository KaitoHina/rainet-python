import math
import unittest

from ai.outcome_calibration import OutcomeCalibration


class OutcomeCalibrationTests(unittest.TestCase):
  def setUp(self):
    self.calibration = OutcomeCalibration(
      temperature=100.0, draw_probability=0.2)

  def test_finite_scores_produce_symmetric_probabilities(self):
    positive = self.calibration.probabilities(75.0)
    negative = self.calibration.probabilities(-75.0)

    self.assertAlmostEqual(positive.win, negative.loss)
    self.assertAlmostEqual(positive.loss, negative.win)
    self.assertEqual(positive.draw, 0.2)
    self.assertAlmostEqual(positive.win + positive.draw + positive.loss, 1.0)

  def test_terminal_scores_have_exact_outcomes(self):
    self.assertEqual(
      self.calibration.probabilities(math.inf).win, 1.0)
    self.assertEqual(
      self.calibration.probabilities(-math.inf).loss, 1.0)

  def test_utility_mixes_hidden_server_win_probability(self):
    base = self.calibration.probabilities(30.0)
    base_utility = base.win - base.loss

    utility = self.calibration.utility(30.0, hidden_win_utility=-0.25)

    self.assertAlmostEqual(utility, -0.25 + 0.75 * base_utility)

  def test_utility_round_trips_to_calibrated_probabilities(self):
    expected = self.calibration.probabilities(75.0)
    actual = self.calibration.probabilities_from_utility(
      expected.win - expected.loss)

    self.assertAlmostEqual(actual.win, expected.win)
    self.assertAlmostEqual(actual.draw, expected.draw)
    self.assertAlmostEqual(actual.loss, expected.loss)


if __name__ == '__main__':
  unittest.main()

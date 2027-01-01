"""Outcome probabilities calibrated from complete game results."""

from __future__ import annotations

from dataclasses import dataclass
import json
from math import exp, inf, isfinite
from pathlib import Path


@dataclass(frozen=True)
class OutcomeProbabilities:
  """Win, draw, and loss probabilities from the current player's view."""

  win: float
  draw: float
  loss: float
  unresolved: float = 0.0


@dataclass(frozen=True)
class OutcomeCalibration:
  """Symmetric score-to-outcome calibration fitted from match results."""

  temperature: float
  draw_probability: float

  def __post_init__(self):
    if not isfinite(self.temperature) or self.temperature <= 0:
      raise ValueError('Outcome temperature must be a finite positive number')
    if not 0 <= self.draw_probability < 1:
      raise ValueError('Draw probability must be in [0, 1)')

  @classmethod
  def load(cls, path=None):
    source = (Path(__file__).with_name('outcome_calibration.json')
              if path is None else Path(path))
    data = json.loads(source.read_text(encoding='utf-8'))
    if data.get('version') != 1:
      raise ValueError(f'Unsupported outcome calibration version in {source}')
    return cls(data['temperature'], data['draw_probability'])

  def probabilities(self, score):
    if score == inf:
      return OutcomeProbabilities(1.0, 0.0, 0.0)
    if score == -inf:
      return OutcomeProbabilities(0.0, 0.0, 1.0)
    if not isfinite(score):
      raise ValueError('Outcome score must be finite or signed infinity')

    decided_probability = self._sigmoid(score / self.temperature)
    decided_mass = 1.0 - self.draw_probability
    return OutcomeProbabilities(
      decided_mass * decided_probability,
      self.draw_probability,
      decided_mass * (1.0 - decided_probability),
    )

  def utility(self, score, *, hidden_win_utility=0.0):
    """Return calibrated P(win)-P(loss), mixing hidden server wins exactly."""
    probabilities = self.probabilities(score)
    base_utility = probabilities.win - probabilities.loss
    hidden_win_utility = max(-1.0, min(1.0, hidden_win_utility))
    return (hidden_win_utility +
            (1.0 - abs(hidden_win_utility)) * base_utility)

  def probabilities_from_utility(self, utility):
    """Recover the calibrated outcome probabilities for a search value."""
    if utility >= 1.0:
      return OutcomeProbabilities(1.0, 0.0, 0.0)
    if utility <= -1.0:
      return OutcomeProbabilities(0.0, 0.0, 1.0)
    decided_mass = 1.0 - self.draw_probability
    utility = max(-decided_mass, min(decided_mass, utility))
    return OutcomeProbabilities(
      (decided_mass + utility) / 2.0,
      self.draw_probability,
      (decided_mass - utility) / 2.0,
    )

  @staticmethod
  def _sigmoid(value):
    if value >= 0:
      return 1.0 / (1.0 + exp(-min(value, 60.0)))
    exponential = exp(max(value, -60.0))
    return exponential / (1.0 + exponential)

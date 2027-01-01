"""Depth-limited terminal outcome diagnostics for Recursion candidates."""

from dataclasses import dataclass

from .outcome_calibration import OutcomeProbabilities
from modules.core.piece import Link, Virus


@dataclass(frozen=True)
class CandidateOutcomeEstimate:
  """Search value and calibrated outcome probabilities for one action."""

  action: tuple
  search_score: float
  outcomes: OutcomeProbabilities


def estimate_candidate_outcomes(player, game, *, depth=None):
  """Estimate match outcomes for each action using the policy calibration.

  Unknown enemy pieces directly targeted by a move, ZA, or VC are branched
  over the policy's public Link/Virus belief. Non-terminal search leaves use
  the calibrated outcome model stored on the policy.
  """
  policy = player.policy
  search_depth = policy.depth if depth is None else depth
  actions = policy._candidates(game, search_depth)
  estimates = []

  for action in actions:
    raw_score = policy._root_action_score(player, game, action, search_depth)
    search_score = policy._raw_score_to_utility(raw_score, game)
    scenarios = _hidden_target_scenarios(policy, game, action)
    if scenarios:
      outcomes = _score_scenarios(
        policy, player, game, action, search_depth, scenarios)
    else:
      outcomes = _single_outcome(policy, search_score)
    estimates.append(CandidateOutcomeEstimate(action, search_score, outcomes))

  return sorted(estimates, key=lambda item: item.search_score, reverse=True)


def _hidden_target_scenarios(policy, game, action):
  target = _direct_target(game, action)
  if target is None:
    return ()
  square = game.board.squares[target[0]][target[1]]
  hidden = square.piece
  if (hidden is None or hidden.name != 'unknown' or
      hidden.color == game.player.color):
    return ()

  if (policy.belief is not None and
      hidden.color == policy.belief.enemy_color):
    link_probability = policy.belief.link_probability(target)
  else:
    link_probability = policy._enemy_link_probability(game, target)
  return ((link_probability, Link), (1 - link_probability, Virus))


def _direct_target(game, action):
  name = action[0]
  if name == 'move':
    move = action[1]
    mover = game.board.squares[move.start_row][move.start_col].piece
    return game.board._rabbit_redirect(move, mover).end
  if name == 'za':
    skill = game.player.skills.get('za')
    return None if skill is None else skill._destination(game, action[1])
  if name == 'vc':
    return action[1]
  return None


def _score_scenarios(policy, player, game, action, depth, scenarios):
  target = _direct_target(game, action)
  square = game.board.squares[target[0]][target[1]]
  hidden = square.piece
  totals = {'win': 0.0, 'draw': 0.0, 'loss': 0.0, 'unresolved': 0.0}

  try:
    for probability, piece_type in scenarios:
      if probability <= 0:
        continue
      square.piece = piece_type(
        hidden.color, lb=hidden.lb, checked=hidden.checked, sb=hidden.sb,
        sb_captured=hidden.sb_captured, rv_unlocked=hidden.rv_unlocked,
      )
      raw_score = policy._root_action_score(player, game, action, depth)
      score = policy._raw_score_to_utility(raw_score, game)
      outcome = _single_outcome(policy, score)
      for name in totals:
        totals[name] += probability * getattr(outcome, name)
  finally:
    square.piece = hidden

  return OutcomeProbabilities(**totals)


def _single_outcome(policy, score):
  if score >= 1.0:
    return OutcomeProbabilities(1.0, 0.0, 0.0)
  if score <= -1.0:
    return OutcomeProbabilities(0.0, 0.0, 1.0)
  return policy.outcome_calibration.probabilities_from_utility(score)

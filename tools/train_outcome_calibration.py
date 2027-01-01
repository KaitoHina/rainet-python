"""Fit Recursion's outcome scale from complete matches and self-play."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random

from ai.randomAI import RandomMove
from ai.recursion import Recursion
from ai.search_policy import SearchPolicy
from ai.search_policy import clear_thread_report_sink, set_thread_report_sink
from modules.core.game import Game
from modules.core.match_log import MATCH_LOGS_DIR, apply_recorded_action
from modules.core.match_log import load_match_records
from modules.core.player import Player


@dataclass(frozen=True)
class GameSamples:
  """Public evaluator samples labeled by the completed match result."""

  winner_color: str | None
  values: tuple[tuple[str, float], ...]


def _state_key(game):
  pieces = tuple(
    (square.row, square.col, piece.color, piece.name, piece.lb,
     piece.checked, piece.sb, piece.sb_captured, piece.rv_unlocked)
    for row in game.board.squares for square in row
    if (piece := square.piece) is not None
  )
  players = tuple(
    (player.color, player.link_eat, player.link_enter, player.virus_eat,
     player.virus_enter,
     tuple(sorted((name, skill.used) for name, skill in player.skills.items())))
    for player in game.players
  )
  return (
    game.player.color,
    pieces,
    game.board.firewall_mask,
    tuple(sorted(game.board.rv_candidates['yellow'])),
    tuple(sorted(game.board.rv_candidates['blue'])),
    players,
  )


def _evaluate_state(game, evaluators):
  player = game.player
  observed = game.observe(player.color)
  policy = evaluators[player.color]
  policy._update_belief(player, game, observed)
  return policy._position_score(observed, include_hidden_server=False)


def _apply_decision(game, player, decision):
  skill = decision['skill']
  if skill is not None:
    kind, target0, *remaining = skill
    if not isinstance(target0, tuple):
      target0 = game.board.position_of(target0)
    return game.apply_skill(kind, target0, *remaining)
  move = decision['move']
  return move is not None and game.apply_move(move)


def collect_logged_games(log_directory=MATCH_LOGS_DIR):
  """Read finished modern match records without accessing hidden identities."""
  games = []
  for record in load_match_records(log_directory):
    if (record.ruleset != 'modern' or record.reason != 'win' or
        record.parent_id is not None or
        record.winner_color not in ('yellow', 'blue')):
      continue
    yellow = Player(
      record.ruleset, record.yellow['name'], 'yellow',
      record.yellow['piece_init'], record.yellow['selected_skills'],
    )
    blue = Player(
      record.ruleset, record.blue['name'], 'blue',
      record.blue['piece_init'], record.blue['selected_skills'],
    )
    game = Game(yellow, blue)
    evaluators = {'yellow': SearchPolicy(1), 'blue': SearchPolicy(1)}
    values = []
    for action in record.actions:
      score = _evaluate_state(game, evaluators)
      if math.isfinite(score):
        values.append((game.player.color, score))
      if not apply_recorded_action(game, action):
        raise ValueError(f'Could not replay {record.id} at turn {action["turn"]}')
    games.append(GameSamples(record.winner_color, tuple(values)))
  return games


def play_calibration_game(seed, *, depth=2, max_actions=180):
  """Generate one varied Recursion-versus-Random calibration match."""
  rng = random.Random(seed)
  random.seed(seed)
  recursion_color = 'blue' if seed % 2 else 'yellow'
  random_color = 'yellow' if recursion_color == 'blue' else 'blue'
  recursion = Recursion('modern', 'Recursion', recursion_color, depth=depth)
  random_player = RandomMove(
    'modern', 'Random', random_color,
    mode=rng.choice(('Exit', 'Random')),
    virusProb=rng.choice((0.25, 0.35, 0.5)),
  )
  recursion.choose_opening(rng=rng)
  random_player.choose_opening(rng=rng)
  yellow, blue = ((recursion, random_player) if recursion_color == 'yellow'
                  else (random_player, recursion))
  game = Game(yellow, blue)
  evaluators = {
    'yellow': recursion.policy if recursion_color == 'yellow'
    else SearchPolicy(depth),
    'blue': recursion.policy if recursion_color == 'blue'
    else SearchPolicy(depth),
  }
  seen = Counter()
  values = []
  winner = None
  report_lines = []
  set_thread_report_sink(report_lines)
  try:
    for _ in range(max_actions):
      key = _state_key(game)
      seen[key] += 1
      if seen[key] >= 3:
        break
      score = _evaluate_state(game, evaluators)
      if math.isfinite(score):
        values.append((game.player.color, score))
      if not _apply_decision(game, game.player, game.player.decision(game)):
        raise RuntimeError('A calibration player returned an invalid action')
      winner = game.winner()
      if winner is not None:
        break
  finally:
    clear_thread_report_sink()
  return GameSamples(None if winner is None else winner.color, tuple(values))


def _split_games(games, seed, holdout_fraction):
  rng = random.Random(seed)
  shuffled = list(games)
  rng.shuffle(shuffled)
  holdout_count = max(1, round(len(shuffled) * holdout_fraction))
  return shuffled[holdout_count:], shuffled[:holdout_count]


def _weighted_samples(games):
  decisive = [game for game in games
              if game.winner_color in ('yellow', 'blue') and game.values]
  if not decisive:
    return []
  rows = []
  for game in decisive:
    sample_weight = 1.0 / (len(decisive) * len(game.values))
    for color, score in game.values:
      target = float(color == game.winner_color)
      rows.append((score, target, sample_weight))
  return rows


def _fit_temperature(games):
  samples = _weighted_samples(games)
  if not samples:
    raise ValueError('Need decisive match samples to fit the temperature')

  def log_loss(log_temperature):
    temperature = math.exp(log_temperature)
    total = 0.0
    for score, target, weight in samples:
      value = max(-60.0, min(60.0, score / temperature))
      total += weight * (
        max(value, 0.0) - target * value + math.log1p(math.exp(-abs(value)))
      )
    return total

  left = math.log(0.01)
  right = math.log(100_000.0)
  ratio = 0.38196601125
  for _ in range(100):
    first = left + (right - left) * ratio
    second = right - (right - left) * ratio
    if log_loss(first) < log_loss(second):
      right = second
    else:
      left = first
  return math.exp((left + right) / 2.0)


def _draw_probability(games):
  # The game core has no draw result. Repeated or capped self-play games are
  # censored samples and are excluded before calibration.
  return 0.0


def _validation_metrics(games, temperature, draw_probability,
                        decided_win_probability):
  games = [game for game in games
           if game.winner_color in ('yellow', 'blue') and game.values]
  if not games:
    return {'calibrated': None, 'baseline': None}
  metrics = {
    name: {'brier': 0.0, 'log_loss': 0.0}
    for name in ('calibrated', 'baseline')
  }
  for game in games:
    if not game.values:
      continue
    weight = 1.0 / (len(games) * len(game.values))
    for color, score in game.values:
      decided = 1.0 / (1.0 + math.exp(-max(-60, min(60, score / temperature))))
      probability_sets = {
        'calibrated': (
          (1 - draw_probability) * decided,
          draw_probability,
          (1 - draw_probability) * (1 - decided),
        ),
        'baseline': (
          (1 - draw_probability) * decided_win_probability,
          draw_probability,
          (1 - draw_probability) * (1 - decided_win_probability),
        ),
      }
      target_index = (
        1 if game.winner_color is None
        else 0 if color == game.winner_color
        else 2
      )
      target = tuple(float(index == target_index) for index in range(3))
      for name, probabilities in probability_sets.items():
        metrics[name]['brier'] += weight * sum(
          (probability - expected) ** 2
          for probability, expected in zip(probabilities, target)
        )
        metrics[name]['log_loss'] -= weight * math.log(
          max(probabilities[target_index], 1e-12))
  return metrics


def train(*, games_count=40, depth=1, seed=20261231,
          max_actions=180, holdout_fraction=0.2,
          include_match_logs=True, output=None):
  games = (collect_logged_games() if include_match_logs else [])
  logged_count = len(games)
  for index in range(games_count):
    games.append(play_calibration_game(
      seed + index, depth=depth, max_actions=max_actions))
    print(f'Generated {index + 1}/{games_count} self-play calibration games',
          flush=True)

  attempted_games = len(games)
  games = [game for game in games
           if game.winner_color in ('yellow', 'blue') and game.values]
  if len(games) < 5:
    raise ValueError('Need at least five completed calibration games')
  training, validation = _split_games(
    games, seed + games_count, holdout_fraction)
  temperature = _fit_temperature(training)
  draw_probability = _draw_probability(training)
  decisive_rows = _weighted_samples(training)
  decided_win_probability = (
    sum(weight * target for _, target, weight in decisive_rows)
    / sum(weight for _, _, weight in decisive_rows)
  )
  metrics = _validation_metrics(
    validation, temperature, draw_probability, decided_win_probability)
  result = {
    'version': 1,
    'temperature': temperature,
    'draw_probability': draw_probability,
    'games_total': len(games),
    'games_attempted': attempted_games,
    'games_training': len(training),
    'games_validation': len(validation),
    'logged_games': logged_count,
    'selfplay_games_attempted': games_count,
    'selfplay_games_completed': max(0, len(games) - logged_count),
    'censored_games': attempted_games - len(games),
    'depth': depth,
    'seed': seed,
    'max_actions': max_actions,
    'holdout_fraction': holdout_fraction,
    'baseline_decided_win_probability': decided_win_probability,
    'validation_metrics': metrics,
  }
  destination = (Path(__file__).resolve().parents[1] /
                 'ai' / 'outcome_calibration.json'
                 if output is None else Path(output))
  destination.parent.mkdir(parents=True, exist_ok=True)
  destination.write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
  print(f'Outcome temperature: {temperature:.3f}')
  print(f'Draw probability: {draw_probability:.1%}')
  print(f'Validation metrics: {metrics}')
  print(f'Saved calibration to {destination}')
  return result


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--games', type=int, default=40)
  parser.add_argument('--depth', type=int, default=1)
  parser.add_argument('--seed', type=int, default=20261231)
  parser.add_argument('--max-actions', type=int, default=180)
  parser.add_argument('--holdout-fraction', type=float, default=0.2)
  parser.add_argument('--without-match-logs', action='store_true')
  parser.add_argument('--output', type=Path)
  args = parser.parse_args()
  train(
    games_count=args.games,
    depth=args.depth,
    seed=args.seed,
    max_actions=args.max_actions,
    holdout_fraction=args.holdout_fraction,
    include_match_logs=not args.without_match_logs,
    output=args.output,
  )


if __name__ == '__main__':
  main()

"""Evaluate an existing modern PPO model without starting another training run."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.rl_player import TrainedPlayer
from tools.train_rl import evaluate_modern, format_action_counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('--opponent', choices=(
        'recursion', 'self-play', 'recursion-self-play', 'random',
    ), default='recursion')
    parser.add_argument('--recursion-depth', type=int, default=2)
    parser.add_argument('--episodes', type=int, default=60)
    parser.add_argument('--tactical-episodes', type=int, default=24)
    parser.add_argument('--seed', type=int, default=100007)
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args()
    if args.recursion_depth < 1 or args.episodes < 1 or args.tactical_episodes < 0:
        parser.error('depth and episodes must be positive; tactical episodes may be zero')

    player = TrainedPlayer.load(
        'modern', 'RL Agent', 'yellow', 'vvvvllll',
        model_path=args.model, device=args.device)
    model, selected_skills = player.model, player.selected_skills
    player.close()
    for label, count, seed, tactical in (
        ('正常開局', args.episodes, args.seed, 0.0),
        ('戰術局面', args.tactical_episodes, args.seed + 100000, 1.0),
    ):
        if not count:
            continue
        result, average_steps = evaluate_modern(
            model, count, seed, selected_skills,
            opponent=args.opponent,
            recursion_depth=args.recursion_depth,
            tactical_starts=tactical,
        )
        print(f'{label}：{result["win"]} 勝、{result["loss"]} 負、'
              f'{result["draw"]} 和、{result["truncated"]} 截斷；'
              f'平均 {average_steps:.1f} 次決策')
        print(f'首手：{format_action_counts(result["first_action_counts"])}')
        print(f'全部行動：{format_action_counts(result["action_counts"])}')


if __name__ == '__main__':
    main()

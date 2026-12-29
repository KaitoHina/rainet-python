"""Evaluate an existing PPO model without starting another training run."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.rl_player import TrainedPlayer
from tools.train_rl import evaluate, format_action_counts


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
    parser.add_argument('--exposure-cost', type=float, default=0.15,
                        help='enable Link exposure diagnostics during evaluation')
    args = parser.parse_args()
    if args.recursion_depth < 1 or args.episodes < 1 or args.tactical_episodes < 0:
        parser.error('depth and episodes must be positive; tactical episodes may be zero')
    if args.exposure_cost < 0:
        parser.error('--exposure-cost must not be negative')

    player = TrainedPlayer.load(
        'classic', 'RL Agent', 'yellow', 'vvvvllll',
        model_path=args.model, device=args.device)
    model, env = player.model, player._env
    if args.opponent == 'random':
        env.close()
        parser.error("classic models support --opponent recursion, self-play, or recursion-self-play")

    settings = {
        'recursion_depth': args.recursion_depth,
        'compact_actions': env.compact_actions,
        'history_length': env.history_length,
        'action_context': env.action_context,
        'move_context': env.move_context,
        'lb_context': env.lb_context,
        'skill_context': env.skill_context,
        'legacy_move_context': env.legacy_move_context,
        'exposure_cost': args.exposure_cost,
    }
    env.close()
    for label, count, seed, tactical in (
        ('正常開局', args.episodes, args.seed, 0.0),
        ('戰術局面', args.tactical_episodes, args.seed + 100000, 1.0),
    ):
        if not count:
            continue
        result, average_steps = evaluate(
            model, args.opponent, count, seed,
            tactical_starts=tactical, **settings,
        )
        print(f'{label}：{result["win"]} 勝、{result["loss"]} 負、'
              f'{result["draw"]} 和、{result["truncated"]} 截斷；'
              f'平均 {average_steps:.1f} 次決策')
        print(f'首手：{format_action_counts(result["first_action_counts"])}')
        print(f'全部行動：{format_action_counts(result["action_counts"])}')
        print('安全吃 L：'
              f'{result["safe_link_captures_taken"]} / '
              f'{result["safe_link_capture_opportunities"]}；'
              '其中已知 L：'
              f'{result["known_link_captures_taken"]} / '
              f'{result["known_link_capture_opportunities"]}')
        print(f'己方失子：{result["own_piece_losses"]}；'
              f'其中 Link：{result["own_link_losses"]}；'
              f'少子決策：{result["material_deficit_decisions"]}；'
              f'撤銷上一手：{result["reversals"]}')
        print(f'Link 受攻決策：{result["threatened_link_decisions"]}；'
              f'降低威脅：{result["link_threat_reductions"]}；'
              f'增加威脅：{result["link_threat_increases"]}')


if __name__ == '__main__':
    main()

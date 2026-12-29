"""Train and evaluate modern (choose 5 of 7) masked PPO models."""

from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from sb3_contrib import MaskablePPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.env_util import make_vec_env
    import torch
except ImportError as error:
    raise SystemExit(
        'Missing RL training packages. In Conda run: '
        'python -m pip install -r requirements.txt'
    ) from error

from modules.core.rules import MODERN
from modules.rl.modern_env import ModernDuelEnv
from modules.rl.policy import ModernBalancedMaskablePolicy

_ACTION_TYPES = ('move', 'lb', 'fw', 'vc', '404')
_MODERN_ACTION_TYPES = ('rv', 'sb', 'za')


class TimestepProgressCallback(BaseCallback):
    """Show and persist training progress and time estimates per rollout."""

    def __init__(self, total_timesteps: int, log_file: Path,
                 start_timesteps: int = 0):
        super().__init__()
        self.total_timesteps = total_timesteps
        self.start_timesteps = start_timesteps
        self.log_file = log_file
        self.action_counts = Counter()
        self.opening_skill_counts = Counter()
        self.action_margin_totals = Counter()
        self.cycles = 0
        self.material_deficit = 0
        self._started_at = None

    def _on_training_start(self) -> None:
        self._started_at = time.monotonic()

    def _on_step(self) -> bool:
        for info in self.locals.get('infos', ()):
            action_type = info.get('action_type')
            if action_type is not None:
                self.action_counts[action_type] += 1
                if (action_type != 'move' and
                        info.get('agent_decision', 5) <= 4):
                    self.opening_skill_counts[action_type] += 1
                self.action_margin_totals[action_type] += info.get(
                    'action_margin_delta', 0.0
                )
            self.cycles += bool(
                info.get('cycle_detected') and info.get('winner') is None
            )
            own = info.get('own_piece_count')
            enemy = info.get('enemy_piece_count')
            if own is not None and enemy is not None and own < enemy:
                self.material_deficit += 1
        return True

    def _on_rollout_end(self) -> None:
        remaining = max(0, self.total_timesteps - self.num_timesteps)
        elapsed = time.monotonic() - self._started_at
        eta_seconds = (
            elapsed * remaining / (self.num_timesteps - self.start_timesteps)
            if self.num_timesteps > self.start_timesteps else None
        )
        progress = (
            f'已完成 {self.num_timesteps:,} / {self.total_timesteps:,}；'
            f'剩餘 {remaining:,}；預估剩餘時間 {format_eta(eta_seconds)}；本批行動：'
            f'{format_action_counts(self.action_counts)}'
        )
        action_margins = (
            '各行動平均局面收益變化：'
            + format_action_margins(self.action_counts, self.action_margin_totals)
        )
        opening_summary = (
            '前四次決策使用技能：'
            + format_action_counts(self.opening_skill_counts)
        )
        cycle_summary = f'本批重複局面：{self.cycles}'
        material_summary = f'少子決策：{self.material_deficit}'
        for line in (progress, action_margins, opening_summary,
                     cycle_summary, material_summary):
            self.logger.info(line)
        write_training_log(self.log_file, (
            progress, action_margins, opening_summary,
            cycle_summary, material_summary,
        ))
        self.action_counts.clear()
        self.opening_skill_counts.clear()
        self.action_margin_totals.clear()
        self.cycles = 0
        self.material_deficit = 0


def format_action_counts(counts) -> str:
    """Format action frequencies in a stable, easy-to-scan order."""
    kinds = _ACTION_TYPES + tuple(
        kind for kind in _MODERN_ACTION_TYPES if kind in counts)
    return ', '.join(f'{kind}={counts.get(kind, 0)}' for kind in kinds)


def format_eta(seconds: float | None) -> str:
    """Format a non-negative training-time estimate as hours:minutes:seconds."""
    if seconds is None:
        return '計算中'
    hours, remainder = divmod(math.ceil(max(0.0, seconds)), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d}'


def format_action_margins(counts, totals) -> str:
    """Format observed one-action score changes without fixed skill values."""
    return ', '.join(
        f'{kind}={totals.get(kind, 0.0) / counts[kind]:+.2f}'
        if counts.get(kind, 0) else f'{kind}=—'
        for kind in (_ACTION_TYPES + tuple(
            kind for kind in _MODERN_ACTION_TYPES if kind in counts))
    )


def default_training_log_path(model_path: Path) -> Path:
    """Return a readable log filename next to the model output."""
    return model_path.with_name(f'{model_path.stem}_training_log.txt')


def write_training_log(path: Path, lines, *, append: bool = True) -> None:
    """Write plain text log lines and create their parent directory."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = 'a' if append else 'w'
    with path.open(mode, encoding='utf-8') as log_file:
        for line in lines:
            log_file.write(f'{line}\n')


def resolve_device(requested: str) -> str:
    """Resolve the friendly GPU alias to an accelerator PyTorch can use."""
    if requested == 'gpu':
        if torch.backends.mps.is_available():
            return 'mps'
        if torch.cuda.is_available():
            return 'cuda'
        raise ValueError(
            "GPU requested, but PyTorch reports neither MPS nor CUDA as "
            "available. On Apple Silicon, install a PyTorch build that "
            "supports the current macOS version."
        )
    if requested == 'mps' and not torch.backends.mps.is_available():
        raise ValueError(
            'MPS was requested, but torch.backends.mps.is_available() is false.'
        )
    if requested == 'cuda' and not torch.cuda.is_available():
        raise ValueError('CUDA was requested, but no CUDA device is available.')
    return requested


def evaluate_modern(model, episodes, seed, selected_skills, *,
                    opponent='self-play', recursion_depth=2,
                    tactical_starts=0.0):
    env = ModernDuelEnv(
        selected_skills=selected_skills,
        opponent=opponent,
        recursion_depth=recursion_depth,
        tactical_starts=tactical_starts,
    )
    if opponent in ('self-play', 'recursion-self-play'):
        env.set_self_play_model(model, deterministic=True)
    counts = Counter()
    first_counts = Counter()
    outcomes = Counter()
    decisions = 0
    for episode in range(episodes):
        observation, _ = env.reset(seed=seed + episode)
        first = True
        while True:
            action, _ = model.predict(
                observation, action_masks=env.action_masks(),
                deterministic=True)
            observation, _, terminated, truncated, info = env.step(action)
            decisions += 1
            counts[info['action_type']] += 1
            if first:
                first_counts[info['action_type']] += 1
                first = False
            if terminated or truncated:
                if truncated:
                    outcomes['truncated'] += 1
                elif info['winner'] is None:
                    outcomes['draw'] += 1
                elif info['winner'] == info['agent_color']:
                    outcomes['win'] += 1
                else:
                    outcomes['loss'] += 1
                break
    env.close()
    return ({**{key: outcomes[key] for key in
                ('win', 'loss', 'draw', 'truncated')},
             'first_action_counts': dict(first_counts),
             'action_counts': dict(counts)}, decisions / max(1, episodes))


def train_modern(args, selected_skills):
    model_path = (args.output if args.output.suffix == '.zip'
                  else Path(f'{args.output}.zip'))
    log_file = args.log_file or default_training_log_path(args.output)
    write_training_log(log_file, (
        'Rai-Net 新版 PPO 自我對弈訓練紀錄',
        f'模型：{model_path}',
        f'五技能：{", ".join(selected_skills)}',
        f'裝置：{args.device}',
        f'目標 timestep：{args.timesteps:,}',
        f'對手：{args.opponent}（搜尋深度 {args.recursion_depth}）',
        '獎勵：勝負、雙方進分／物資／伺服器走廊勢能、每步成本與重複局面',
        '',
    ), append=False)
    env = make_vec_env(
        ModernDuelEnv, n_envs=1, seed=args.seed,
        env_kwargs={'selected_skills': selected_skills,
                    'opponent': args.opponent,
                    'recursion_depth': args.recursion_depth,
                    'tactical_starts': args.tactical_starts},
    )
    if args.resume_model:
        model = MaskablePPO.load(args.resume_model, env=env,
                                 device=args.device)
        previous_skills = getattr(model, 'rainet_selected_skills', None)
        if (getattr(model, 'rainet_ruleset', None) != 'modern' or
                tuple(previous_skills or ()) != selected_skills):
            env.close()
            raise ValueError(
                'The resume model must use modern rules and the same five skills'
            )
    else:
        model = MaskablePPO(
            ModernBalancedMaskablePolicy, env,
            learning_rate=3e-4, n_steps=512, batch_size=64,
            n_epochs=5, gamma=0.995, gae_lambda=0.95,
            ent_coef=0.015,
            policy_kwargs={'net_arch': {'pi': [128, 128], 'vf': [128, 128]}},
            seed=args.seed, device=args.device, verbose=1,
        )
    model.rainet_ruleset = 'modern'
    model.rainet_selected_skills = selected_skills
    env.env_method('set_self_play_model', model, deterministic=False)
    start_timesteps = model.num_timesteps if args.resume_model else 0
    start = time.perf_counter()
    interrupted = False
    try:
        try:
            model.learn(
                total_timesteps=args.timesteps,
                callback=TimestepProgressCallback(
                    start_timesteps + args.timesteps, log_file,
                    start_timesteps),
                reset_num_timesteps=not bool(args.resume_model),
                progress_bar=False,
            )
        except KeyboardInterrupt:
            interrupted = True
            print('\n收到 Ctrl+C，正在儲存模型，請稍候。', flush=True)
        elapsed = time.perf_counter() - start
        model_path.parent.mkdir(parents=True, exist_ok=True)
        model.save(str(model_path))
    finally:
        env.close()
    summary = (
        '訓練已中止，跳過評估。' if interrupted else '訓練完成。',
        f'已儲存模型：{model_path}',
        f'已完成 timestep：{model.num_timesteps:,}',
        f'訓練時間：{elapsed:.1f} 秒',
    )
    print('\n' + '\n'.join(summary))
    write_training_log(log_file, summary)
    if not interrupted:
        result, average = evaluate_modern(
            model, args.eval_episodes, args.seed + 100000,
            selected_skills, opponent=args.opponent,
            recursion_depth=args.recursion_depth)
        evaluation = (
            f'對戰 {args.opponent} 評估：{result}',
            f'平均每局 agent 決策數：{average:.1f}',
            f'勝率：{result["win"] / args.eval_episodes:.1%}',
        )
        print('\n' + '\n'.join(evaluation))
        write_training_log(log_file, evaluation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timesteps', type=int, default=200000)
    parser.add_argument('--ruleset', choices=('modern',),
                        default='modern', help='game rules used for training')
    parser.add_argument('--skills',
                        help='five comma-separated skills for modern rules')
    parser.add_argument('--eval-episodes', type=int, default=60)
    parser.add_argument(
        '--opponent',
        choices=('self-play', 'recursion', 'recursion-self-play', 'random'),
        default='recursion-self-play',
        help='training opponent; the mixed mode samples one per episode',
    )
    parser.add_argument('--recursion-depth', type=int, default=2,
                        help='search depth of the Recursion opponent')
    parser.add_argument('--tactical-starts', type=float, default=0.6,
                        help='fraction of training games beginning at tactical positions')
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--output', type=Path,
                        default=ROOT / 'ai' / 'models' / 'rainet_modern_ppo')
    parser.add_argument('--resume-model', type=Path, default=None,
                        help='continue training from an existing modern PPO zip')
    parser.add_argument(
        '--log-file', type=Path, default=None,
        help='plain text training log (defaults to a file next to the model)',
    )
    parser.add_argument(
        '--device', choices=('auto', 'cpu', 'gpu', 'mps', 'cuda'),
        default='auto',
        help="PPO device; 'gpu' selects MPS on Apple Silicon or CUDA when available",
    )
    args = parser.parse_args()
    try:
        selected_skills = MODERN.select_skills(
            args.skills.lower().split(',') if args.skills else None)
    except ValueError as error:
        parser.error(str(error))
    if args.timesteps < 1 or args.eval_episodes < 1:
        parser.error('--timesteps and --eval-episodes must be positive')
    if args.recursion_depth < 1:
        parser.error('--recursion-depth must be positive')
    if not 0 <= args.tactical_starts <= 1:
        parser.error('--tactical-starts must be between zero and one')
    try:
        args.device = resolve_device(args.device)
    except ValueError as error:
        parser.error(str(error))
    train_modern(args, selected_skills)


if __name__ == '__main__':
    main()

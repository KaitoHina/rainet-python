"""Train masked PPO against Recursion, by self-play, or using both."""

from __future__ import annotations

import argparse
import math
import random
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

from modules.rl.gym_env import RaiNetDuelEnv
from modules.rl.policy import ContextGuideMaskablePolicy

_ACTION_TYPES = ('move', 'lb', 'fw', 'vc', '404')
_MODERN_ACTION_TYPES = ('rv', 'sb', 'za')
_DIAGNOSTICS = {
    'safe_capture_available': 'safe_capture_opportunities',
    'safe_capture_taken': 'safe_captures_taken',
    'safe_link_capture_available': 'safe_link_capture_opportunities',
    'safe_link_capture_taken': 'safe_link_captures_taken',
    'known_link_capture_available': 'known_link_capture_opportunities',
    'known_link_capture_taken': 'known_link_captures_taken',
    'own_piece_lost': 'own_piece_losses',
    'own_link_lost': 'own_link_losses',
    'reversal_streak': 'reversals',
    'link_exposure_present': 'threatened_link_decisions',
    'link_exposure_reduced': 'link_threat_reductions',
    'link_exposure_increased': 'link_threat_increases',
}


def count_diagnostics(counts, info):
    """Count comparable per-decision events without using hidden roles for rewards."""
    for source, target in _DIAGNOSTICS.items():
        counts[target] += bool(info.get(source))
    own = info.get('own_piece_count')
    enemy = info.get('enemy_piece_count')
    counts['material_deficit_decisions'] += (
        own is not None and enemy is not None and own < enemy
    )


class TimestepProgressCallback(BaseCallback):
    """Show and persist training progress and time estimates per rollout."""

    def __init__(self, total_timesteps: int, log_file: Path,
                 start_timesteps: int = 0, modern: bool = False):
        super().__init__()
        self.total_timesteps = total_timesteps
        self.start_timesteps = start_timesteps
        self.log_file = log_file
        self.modern = modern
        self.action_counts = Counter()
        self.no_effect_counts = Counter()
        self.opening_skill_counts = Counter()
        self.action_margin_totals = Counter()
        self.cycles = 0
        self.diagnostics = Counter()
        self._started_at = None

    def _on_training_start(self) -> None:
        self._started_at = time.monotonic()

    def _on_step(self) -> bool:
        for info in self.locals.get('infos', ()):
            action_type = info.get('action_type')
            if action_type is not None:
                self.action_counts[action_type] += 1
                if info.get('no_effect_action'):
                    self.no_effect_counts[action_type] += 1
                if (action_type != 'move' and
                        info.get('agent_decision', 5) <= 4):
                    self.opening_skill_counts[action_type] += 1
                self.action_margin_totals[action_type] += info.get(
                    'action_margin_delta', 0.0
                )
            self.cycles += bool(
                info.get('cycle_detected') and info.get('winner') is None
            )
            count_diagnostics(self.diagnostics, info)
        return True

    def _on_rollout_end(self) -> None:
        remaining = max(0, self.total_timesteps - self.num_timesteps)
        elapsed = time.monotonic() - self._started_at
        eta_seconds = (
            elapsed * remaining / (self.num_timesteps - self.start_timesteps)
            if self.num_timesteps > self.start_timesteps else None
        )
        eta = format_eta(eta_seconds)
        progress = (
            f'已完成 {self.num_timesteps:,} / {self.total_timesteps:,}；'
            f'剩餘 {remaining:,}；預估剩餘時間 {eta}；本批行動：'
            f'{format_action_counts(self.action_counts)}'
        )
        action_margins = (
            ('各行動平均局面收益變化：' if self.modern else
             '各行動平均即時淨收益：')
            +
            f'{format_action_margins(self.action_counts, self.action_margin_totals)}'
        )
        self.logger.info(progress)
        self.logger.info(action_margins)
        if self.modern:
            opening_summary = (
                '前四次決策使用技能：'
                + format_action_counts(self.opening_skill_counts)
            )
            cycle_summary = f'本批重複局面：{self.cycles}'
            material_summary = (
                f'少子決策：{self.diagnostics["material_deficit_decisions"]}'
            )
            for line in (opening_summary, cycle_summary, material_summary):
                self.logger.info(line)
            write_training_log(self.log_file, (
                progress, action_margins, opening_summary,
                cycle_summary, material_summary,
            ))
            self.action_counts.clear()
            self.opening_skill_counts.clear()
            self.action_margin_totals.clear()
            self.cycles = 0
            self.diagnostics.clear()
            return
        no_effect_summary = (
            '本批無可見效果行動：'
            + format_action_counts(self.no_effect_counts)
        )
        self.logger.info(no_effect_summary)
        opening_summary = (
            '前四次決策使用技能：'
            + format_action_counts(self.opening_skill_counts)
        )
        self.logger.info(opening_summary)
        cycle_summary = f'本批重複局面：{self.cycles}'
        self.logger.info(cycle_summary)
        capture_summary = (
            '安全吃 L：'
            f'{self.diagnostics["safe_link_captures_taken"]} / '
            f'{self.diagnostics["safe_link_capture_opportunities"]}；'
            '其中已知 L：'
            f'{self.diagnostics["known_link_captures_taken"]} / '
            f'{self.diagnostics["known_link_capture_opportunities"]}'
        )
        self.logger.info(capture_summary)
        material_summary = (
            f'己方失子：{self.diagnostics["own_piece_losses"]}；'
            f'其中 Link：{self.diagnostics["own_link_losses"]}；'
            f'少子決策：{self.diagnostics["material_deficit_decisions"]}'
        )
        self.logger.info(material_summary)
        reversal_summary = f'撤銷上一手：{self.diagnostics["reversals"]}'
        self.logger.info(reversal_summary)
        threat_summary = (
            f'Link 受攻決策：{self.diagnostics["threatened_link_decisions"]}；'
            f'降低威脅：{self.diagnostics["link_threat_reductions"]}；'
            f'增加威脅：{self.diagnostics["link_threat_increases"]}'
        )
        self.logger.info(threat_summary)
        write_training_log(
            self.log_file, (
                progress, action_margins, no_effect_summary,
                opening_summary, cycle_summary, capture_summary,
                material_summary,
                reversal_summary,
                threat_summary,
            )
        )
        self.action_counts.clear()
        self.no_effect_counts.clear()
        self.opening_skill_counts.clear()
        self.action_margin_totals.clear()
        self.cycles = 0
        self.diagnostics.clear()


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


def evaluate(model, opponent: str, episodes: int, seed: int,
             recursion_depth: int = 2, shaping: float = 0.25,
             decision_cost: float = 0.005, compact_actions: bool = False,
             cycle_penalty: float = 1.0, history_length: int = 0,
             step_reward: float = 0.0,
             no_effect_penalty: float = 0.35,
             reversal_penalty: float = 0.5,
             exposure_cost: float = 0.0,
             action_context: bool = False,
             tactical_starts: float = 0.0,
             move_context: bool = False,
             lb_context: bool = False,
             skill_context: bool = False,
             legacy_move_context: bool = False):
    env = RaiNetDuelEnv(
        opponent=opponent,
        recursion_depth=recursion_depth,
        shaping=shaping,
        decision_cost=decision_cost,
        compact_actions=compact_actions,
        cycle_penalty=cycle_penalty,
        history_length=history_length,
        step_reward=step_reward,
        no_effect_penalty=no_effect_penalty,
        reversal_penalty=reversal_penalty,
        exposure_cost=exposure_cost,
        action_context=action_context,
        tactical_starts=tactical_starts,
        move_context=move_context,
        lb_context=lb_context,
        skill_context=skill_context,
        legacy_move_context=legacy_move_context,
    )
    if opponent in ('self-play', 'recursion-self-play'):
        env.set_self_play_model(model, deterministic=True)
    results = {
        'win': 0,
        'loss': 0,
        'draw': 0,
        'truncated': 0,
        'cycles': 0,
        'action_counts': {},
        'no_effect_action_counts': {},
        'first_action_counts': {},
        'opening_skill_counts': {},
        **{key: 0 for key in _DIAGNOSTICS.values()},
        'material_deficit_decisions': 0,
        'action_margin_totals': {},
        'by_opponent': {},
    }
    lengths = []
    for episode in range(episodes):
        # Recursion samples some skill choices with Python's global RNG.
        # Reset it per episode so evaluations with the same seed can compare
        # policies against the same opponent decisions.
        random.seed(seed + episode)
        observation, _ = env.reset(seed=seed + episode)
        done = False
        steps = 0
        episode_action_counts = Counter()
        episode_no_effect_counts = Counter()
        episode_opening_skills = Counter()
        episode_diagnostics = Counter()
        first_action_type = None
        episode_action_margin_totals = Counter()
        while not done:
            action, _ = model.predict(
                observation,
                action_masks=env.action_masks(),
                deterministic=True,
            )
            observation, reward, terminated, truncated, info = env.step(action)
            count_diagnostics(episode_diagnostics, info)
            action_type = info.get('action_type')
            if action_type is not None:
                if steps == 0:
                    first_action_type = action_type
                episode_action_counts[action_type] += 1
                if info.get('no_effect_action'):
                    episode_no_effect_counts[action_type] += 1
                if steps < 4 and action_type != 'move':
                    episode_opening_skills[action_type] += 1
                episode_action_margin_totals[action_type] += info.get(
                    'action_margin_delta', 0.0
                )
            done = terminated or truncated
            steps += 1
        lengths.append(steps)
        opponent_results = results['by_opponent'].setdefault(
            info['opponent'], {
                'win': 0, 'loss': 0, 'draw': 0,
                'truncated': 0, 'cycles': 0,
                'action_counts': {}, 'action_margin_totals': {},
                'no_effect_action_counts': {},
                'first_action_counts': {},
                'opening_skill_counts': {},
                **{key: 0 for key in _DIAGNOSTICS.values()},
                'material_deficit_decisions': 0,
            }
        )
        for outcome in (results, opponent_results):
            for key in (*_DIAGNOSTICS.values(), 'material_deficit_decisions'):
                outcome[key] += episode_diagnostics[key]
        if first_action_type is not None:
            for counts in (results['first_action_counts'],
                           opponent_results['first_action_counts']):
                counts[first_action_type] = (
                    counts.get(first_action_type, 0) + 1
                )
        for action_type, count in episode_opening_skills.items():
            for counts in (results['opening_skill_counts'],
                           opponent_results['opening_skill_counts']):
                counts[action_type] = counts.get(action_type, 0) + count
        for action_type, count in episode_no_effect_counts.items():
            for counts in (results['no_effect_action_counts'],
                           opponent_results['no_effect_action_counts']):
                counts[action_type] = counts.get(action_type, 0) + count
        for action_type, count in episode_action_counts.items():
            for counts in (results['action_counts'],
                           opponent_results['action_counts']):
                counts[action_type] = counts.get(action_type, 0) + count
            for totals in (results['action_margin_totals'],
                           opponent_results['action_margin_totals']):
                totals[action_type] = (
                    totals.get(action_type, 0.0)
                    + episode_action_margin_totals[action_type]
                )
        if info.get('cycle_detected') and info.get('winner') is None:
            results['cycles'] += 1
            opponent_results['cycles'] += 1
        if terminated and info['winner'] == info['agent_color']:
            results['win'] += 1
            opponent_results['win'] += 1
        elif terminated and info['winner'] is None:
            results['draw'] += 1
            opponent_results['draw'] += 1
        elif terminated:
            results['loss'] += 1
            opponent_results['loss'] += 1
        else:
            results['truncated'] += 1
            opponent_results['truncated'] += 1
    env.close()
    for outcome in (results, *results['by_opponent'].values()):
        totals = outcome.pop('action_margin_totals')
        outcome['action_mean_margins'] = {
            kind: round(total / outcome['action_counts'][kind], 2)
            for kind, total in totals.items()
        }
    return results, sum(lengths) / max(1, len(lengths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timesteps', type=int, default=50000)
    parser.add_argument('--ruleset', choices=('classic',),
                        default='classic', help='game rules used for training')
    opponents = ('recursion', 'self-play', 'recursion-self-play')
    parser.add_argument('--opponent', choices=opponents,
                        default=None,
                        help='opponent: Recursion, current PPO, or both per episode')
    parser.add_argument('--eval-opponent', choices=opponents,
                        default=None,
                        help='opponent used for the final evaluation')
    parser.add_argument('--recursion-depth', type=int, default=2,
                        help='search depth used by Recursion opponents')
    parser.add_argument('--eval-recursion-depth', type=int, default=None,
                        help='search depth for evaluation; defaults to training depth')
    parser.add_argument('--eval-episodes', type=int, default=20)
    parser.add_argument('--tactical-eval-episodes', type=int, default=24,
                        help='additional games starting from tactical positions')
    parser.add_argument('--shaping', type=float, default=0.25,
                        help='strength of the strategy potential reward')
    parser.add_argument('--step-reward', type=float, default=0.1,
                        help='reward for guide progress versus wasting a turn')
    parser.add_argument('--no-effect-penalty', type=float, default=0.35,
                        help='cost for an action with no visible board or information effect')
    parser.add_argument('--reversal-penalty', type=float, default=0.5,
                        help='cost for directly undoing the preceding agent action')
    parser.add_argument('--exposure-cost', type=float, default=0.15,
                        help='cost per turn for leaving own Links open to immediate capture')
    parser.add_argument('--tactical-starts', type=float, default=0.4,
                        help='fraction of training games beginning at tactical positions')
    parser.add_argument('--decision-cost', type=float, default=0.005,
                        help='small cost for each agent decision')
    parser.add_argument('--cycle-penalty', type=float, default=1.0,
                        help='penalty for returning to an earlier game state')
    parser.add_argument('--legacy-actions', action='store_true',
                        help='use the original 12880-action encoding')
    parser.add_argument('--history-length', type=int, default=16,
                        help='number of recent public actions in the observation')
    parser.add_argument('--one-shot-prior', type=float, default=1 / 16,
                        help='initial exploration mass for VC and 404 each')
    parser.add_argument('--repeatable-prior-weights', type=float, nargs=3,
                        default=(3.0, 2.0, 1.0),
                        metavar=('MOVE', 'LB', 'FW'),
                        help='initial relative exploration weights for move, LB, and FW')
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--output', type=Path,
                        default=ROOT / 'ai' / 'models' / 'rainet_maskable_ppo')
    parser.add_argument('--resume-model', type=Path, default=None,
                        help='continue training from an existing PPO zip')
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
    args.opponent = args.opponent or 'recursion-self-play'
    args.eval_opponent = args.eval_opponent or 'recursion-self-play'
    if (args.timesteps < 1 or args.eval_episodes < 1 or
            args.tactical_eval_episodes < 0 or
            args.recursion_depth < 1 or args.shaping < 0 or
            args.decision_cost < 0 or args.cycle_penalty < 0):
        parser.error('--timesteps, --eval-episodes and --recursion-depth '
                     'must be positive; --shaping and --decision-cost '
                     'and --cycle-penalty must not be negative')
    if args.eval_recursion_depth is not None and args.eval_recursion_depth < 1:
        parser.error('--eval-recursion-depth must be positive')
    eval_recursion_depth = args.eval_recursion_depth or args.recursion_depth
    if args.step_reward < 0:
        parser.error('--step-reward must not be negative')
    if args.no_effect_penalty < 0:
        parser.error('--no-effect-penalty must not be negative')
    if args.reversal_penalty < 0:
        parser.error('--reversal-penalty must not be negative')
    if args.exposure_cost < 0:
        parser.error('--exposure-cost must not be negative')
    if not 0 <= args.tactical_starts <= 1:
        parser.error('--tactical-starts must be between zero and one')
    if args.history_length < 0:
        parser.error('--history-length must not be negative')
    if not 0 < args.one_shot_prior < 0.5:
        parser.error('--one-shot-prior must be between zero and 0.5')
    if any(weight <= 0 for weight in args.repeatable_prior_weights):
        parser.error('--repeatable-prior-weights must be positive')
    try:
        args.device = resolve_device(args.device)
    except ValueError as error:
        parser.error(str(error))
    model_path = (args.output if args.output.suffix == '.zip'
                  else Path(f'{args.output}.zip'))
    log_file = args.log_file or default_training_log_path(args.output)
    write_training_log(log_file, (
        'Rai-Net PPO 訓練紀錄',
        f'模型：{model_path}',
        f'續訓來源：{args.resume_model or "無"}',
        f'訓練對手：{args.opponent}',
        f'評估對手：{args.eval_opponent}',
        f'訓練／評估 Recursion 深度：{args.recursion_depth} / '
        f'{eval_recursion_depth}',
        f'裝置：{args.device}',
        f'目標 timestep：{args.timesteps:,}',
        f'評估對局：{args.eval_episodes}',
        f'戰術評估對局：{args.tactical_eval_episodes}',
        f'策略回饋強度：{args.shaping}',
        f'即時步數回饋：{args.step_reward}',
        f'無可見效果行動成本：{args.no_effect_penalty}',
        f'撤銷上一手成本：{args.reversal_penalty}',
        f'Link 持續受攻成本：{args.exposure_cost}',
        f'戰術起始局面比例：{args.tactical_starts}',
        f'每次決策成本：{args.decision_cost}',
        f'循環局面成本：{args.cycle_penalty}',
        f'動作編碼：{"legacy" if args.legacy_actions else "compact"}',
        f'404 候選特徵：{not args.legacy_actions}',
        f'公開行動記憶：{args.history_length}',
        f'一次性技能初始探索機率：{args.one_shot_prior}',
        f'一般行動初始探索比例：{args.repeatable_prior_weights}',
        f'隨機種子：{args.seed}',
        '',
    ), append=False)
    print(f'Training device: {args.device}')
    print(f'Training log: {log_file}')

    env = make_vec_env(
        RaiNetDuelEnv,
        n_envs=1,
        seed=args.seed,
        env_kwargs={
            'opponent': args.opponent,
            'recursion_depth': args.recursion_depth,
            'shaping': args.shaping,
            'decision_cost': args.decision_cost,
            'compact_actions': not args.legacy_actions,
            'cycle_penalty': args.cycle_penalty,
            'history_length': args.history_length,
            'step_reward': args.step_reward,
            'no_effect_penalty': args.no_effect_penalty,
            'reversal_penalty': args.reversal_penalty,
            'exposure_cost': args.exposure_cost,
            'action_context': not args.legacy_actions,
            'tactical_starts': args.tactical_starts,
            'move_context': not args.legacy_actions,
            'lb_context': not args.legacy_actions,
            'skill_context': not args.legacy_actions,
        },
    )
    if args.resume_model:
        model = MaskablePPO.load(args.resume_model, env=env,
                                 device=args.device)
    else:
        model = MaskablePPO(
            'MlpPolicy' if args.legacy_actions else ContextGuideMaskablePolicy,
            env,
            learning_rate=3e-4,
            n_steps=512,
            batch_size=64,
            n_epochs=5,
            gamma=0.995,
            gae_lambda=0.95,
            ent_coef=0.015,
            policy_kwargs={
                'net_arch': {'pi': [128, 128], 'vf': [128, 128]},
                **({} if args.legacy_actions else
                   {'one_shot_prior': args.one_shot_prior,
                    'repeatable_prior_weights':
                        tuple(args.repeatable_prior_weights)}),
            },
            seed=args.seed,
            device=args.device,
            verbose=1,
        )
    if args.opponent in ('self-play', 'recursion-self-play'):
        # make_vec_env uses an in-process DummyVecEnv here. The environment
        # holds the same model object and queries it only for opponent turns.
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
                    start_timesteps,
                ),
                reset_num_timesteps=not bool(args.resume_model),
                progress_bar=False,
            )
        except KeyboardInterrupt:
            interrupted = True
            print('\n收到 Ctrl+C，正在儲存模型，請稍候。', flush=True)
        training_elapsed = time.perf_counter() - start
        model_path.parent.mkdir(parents=True, exist_ok=True)
        model.save(str(model_path))
    finally:
        env.close()

    training_summary = (
        '',
        '訓練已中止，跳過評估。' if interrupted else '訓練完成。',
        f'已儲存模型：{model_path}',
        f'已完成 timestep：{model.num_timesteps:,}',
        f'訓練時間：{training_elapsed:.1f} 秒',
    )
    print('\n'.join(training_summary))
    write_training_log(log_file, training_summary)
    if interrupted:
        return

    result, average_steps = evaluate(
        model, args.eval_opponent, args.eval_episodes, args.seed + 100000,
        recursion_depth=eval_recursion_depth,
        shaping=args.shaping,
        decision_cost=args.decision_cost,
        compact_actions=not args.legacy_actions,
        cycle_penalty=args.cycle_penalty,
        history_length=args.history_length,
        step_reward=args.step_reward,
        no_effect_penalty=args.no_effect_penalty,
        reversal_penalty=args.reversal_penalty,
        exposure_cost=args.exposure_cost,
        action_context=not args.legacy_actions,
        move_context=not args.legacy_actions,
        lb_context=not args.legacy_actions,
        skill_context=not args.legacy_actions,
    )
    summary = (
        '',
        f'對戰 {args.eval_opponent} 評估：{result}',
        f'平均每局 agent 決策數：{average_steps:.1f}',
        f'勝率：{result["win"] / args.eval_episodes:.1%}',
        f'Link 受攻決策：{result.get("threatened_link_decisions", 0)}；'
        f'降低威脅：{result.get("link_threat_reductions", 0)}；'
        f'增加威脅：{result.get("link_threat_increases", 0)}',
    )
    print('\n' + '\n'.join(summary[1:]))
    write_training_log(log_file, summary)
    if args.tactical_eval_episodes:
        tactical_result, tactical_steps = evaluate(
            model, args.eval_opponent, args.tactical_eval_episodes,
            args.seed + 200000,
            recursion_depth=eval_recursion_depth,
            shaping=args.shaping,
            decision_cost=args.decision_cost,
            compact_actions=not args.legacy_actions,
            cycle_penalty=args.cycle_penalty,
            history_length=args.history_length,
            step_reward=args.step_reward,
            no_effect_penalty=args.no_effect_penalty,
            reversal_penalty=args.reversal_penalty,
            exposure_cost=args.exposure_cost,
            action_context=not args.legacy_actions,
            move_context=not args.legacy_actions,
            lb_context=not args.legacy_actions,
            skill_context=not args.legacy_actions,
            tactical_starts=1.0,
        )
        tactical_summary = (
            '',
            f'戰術局面對戰 {args.eval_opponent} 評估：{tactical_result}',
            f'戰術局面平均決策數：{tactical_steps:.1f}',
            '安全吃 L：'
            f'{tactical_result.get("safe_link_captures_taken", 0)} / '
            f'{tactical_result.get("safe_link_capture_opportunities", 0)}；'
            '其中已知 L：'
            f'{tactical_result.get("known_link_captures_taken", 0)} / '
            f'{tactical_result.get("known_link_capture_opportunities", 0)}',
            f'己方失子：{tactical_result.get("own_piece_losses", 0)}；'
            f'其中 Link：{tactical_result.get("own_link_losses", 0)}；'
            f'少子決策：{tactical_result.get("material_deficit_decisions", 0)}',
            f'Link 受攻決策：{tactical_result.get("threatened_link_decisions", 0)}；'
            f'降低威脅：{tactical_result.get("link_threat_reductions", 0)}；'
            f'增加威脅：{tactical_result.get("link_threat_increases", 0)}',
        )
        print('\n' + '\n'.join(tactical_summary[1:]))
        write_training_log(log_file, tactical_summary)


if __name__ == '__main__':
    main()

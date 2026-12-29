import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from tools.train_rl import (
    TimestepProgressCallback,
    default_training_log_path,
    evaluate,
    format_action_counts,
    format_action_margins,
    main,
    resolve_device,
    write_training_log,
)


class TrainingDeviceTests(unittest.TestCase):
    def test_gpu_alias_prefers_mps_for_apple_silicon(self):
        with patch('tools.train_rl.torch.backends.mps.is_available',
                   return_value=True), patch(
                       'tools.train_rl.torch.cuda.is_available',
                       return_value=False):
            self.assertEqual(resolve_device('gpu'), 'mps')

    def test_gpu_alias_uses_cuda_when_mps_is_unavailable(self):
        with patch('tools.train_rl.torch.backends.mps.is_available',
                   return_value=False), patch(
                       'tools.train_rl.torch.cuda.is_available',
                       return_value=True):
            self.assertEqual(resolve_device('gpu'), 'cuda')

    def test_evaluation_groups_results_by_sampled_opponent(self):
        class EpisodeEnv:
            def __init__(self, **kwargs):
                self.episodes = 0

            def set_self_play_model(self, model, deterministic=False):
                pass

            def reset(self, seed):
                return object(), {}

            def action_masks(self):
                return [True]

            def step(self, action):
                opponent = ('recursion' if self.episodes == 0 else 'self-play')
                action_type = 'fw' if self.episodes == 0 else 'move'
                capture_taken = self.episodes == 1
                self.episodes += 1
                return object(), 0.0, False, True, {
                    'opponent': opponent,
                    'winner': None,
                    'agent_color': 'yellow',
                    'action_type': action_type,
                    'safe_capture_available': True,
                    'safe_capture_taken': capture_taken,
                    'safe_link_capture_available': True,
                    'safe_link_capture_taken': capture_taken,
                    'known_link_capture_available': capture_taken,
                    'known_link_capture_taken': capture_taken,
                    'own_piece_lost': capture_taken,
                    'own_link_lost': capture_taken,
                    'own_piece_count': 7 if capture_taken else 8,
                    'enemy_piece_count': 8,
                    'action_margin_delta': 1.0 if action_type == 'move' else -0.5,
                }

            def close(self):
                pass

        class FirstActionModel:
            def predict(self, observation, action_masks, deterministic=True):
                return 0, None

        with patch('tools.train_rl.RaiNetDuelEnv', EpisodeEnv):
            result, average_length = evaluate(
                FirstActionModel(), 'recursion-self-play', 2, seed=10
            )

        self.assertEqual(result['truncated'], 2)
        self.assertEqual(result['cycles'], 0)
        self.assertEqual(result['draw'], 0)
        self.assertEqual(result['action_counts'], {'fw': 1, 'move': 1})
        self.assertEqual(result['safe_capture_opportunities'], 2)
        self.assertEqual(result['safe_captures_taken'], 1)
        self.assertEqual(result['safe_link_capture_opportunities'], 2)
        self.assertEqual(result['safe_link_captures_taken'], 1)
        self.assertEqual(result['known_link_capture_opportunities'], 1)
        self.assertEqual(result['known_link_captures_taken'], 1)
        self.assertEqual(result['own_piece_losses'], 1)
        self.assertEqual(result['own_link_losses'], 1)
        self.assertEqual(result['material_deficit_decisions'], 1)
        self.assertEqual(result['reversals'], 0)
        self.assertEqual(result['no_effect_action_counts'], {})
        self.assertEqual(result['first_action_counts'], {'fw': 1, 'move': 1})
        self.assertEqual(result['opening_skill_counts'], {'fw': 1})
        self.assertEqual(
            result['action_mean_margins'], {'fw': -0.5, 'move': 1.0}
        )
        self.assertEqual(result['by_opponent']['recursion']['action_counts'],
                         {'fw': 1})
        self.assertEqual(result['by_opponent']['recursion']['own_piece_losses'], 0)
        self.assertEqual(result['by_opponent']['self-play']['action_counts'],
                         {'move': 1})
        self.assertEqual(result['by_opponent']['self-play']['own_piece_losses'], 1)
        self.assertEqual(result['by_opponent']['self-play'][
            'material_deficit_decisions'], 1)
        self.assertEqual(average_length, 1)

    def test_evaluation_counts_repeated_state_as_draw(self):
        class CyclingEnv:
            def __init__(self, **kwargs):
                pass

            def reset(self, seed):
                return object(), {}

            def action_masks(self):
                return [True]

            def step(self, action):
                return object(), -1.0, True, False, {
                    'opponent': 'recursion',
                    'winner': None,
                    'agent_color': 'yellow',
                    'cycle_detected': True,
                    'action_type': 'fw',
                    'action_margin_delta': 0.0,
                }

            def close(self):
                pass

        class FirstActionModel:
            def predict(self, observation, action_masks, deterministic=True):
                return 0, None

        with patch('tools.train_rl.RaiNetDuelEnv', CyclingEnv):
            result, average_length = evaluate(
                FirstActionModel(), 'recursion', 1, seed=10
            )

        self.assertEqual(result['draw'], 1)
        self.assertEqual(result['cycles'], 1)
        self.assertEqual(result['loss'], 0)
        self.assertEqual(average_length, 1)

    def test_gpu_alias_explains_when_no_accelerator_is_available(self):
        with patch('tools.train_rl.torch.backends.mps.is_available',
                   return_value=False), patch(
                       'tools.train_rl.torch.cuda.is_available',
                       return_value=False):
            with self.assertRaisesRegex(ValueError, 'neither MPS nor CUDA'):
                resolve_device('gpu')

    def test_explicit_unavailable_mps_is_reported(self):
        with patch('tools.train_rl.torch.backends.mps.is_available',
                   return_value=False):
            with self.assertRaisesRegex(ValueError, 'MPS was requested'):
                resolve_device('mps')


class TrainingLogTests(unittest.TestCase):
    def test_resume_eta_uses_only_new_training_steps(self):
        with TemporaryDirectory() as directory:
            callback = TimestepProgressCallback(
                110_000, Path(directory) / 'run.txt', 100_000
            )
            callback.model = Mock()
            with patch('tools.train_rl.time.monotonic',
                       side_effect=(100.0, 140.0)):
                callback._on_training_start()
                callback.num_timesteps = 102_000
                callback._on_rollout_end()
            self.assertIn(
                '預估剩餘時間 00:02:40',
                (Path(directory) / 'run.txt').read_text(encoding='utf-8'),
            )

    def test_rollout_progress_reports_training_eta_in_console_and_log(self):
        with TemporaryDirectory() as directory:
            log_path = Path(directory) / 'run.txt'
            callback = TimestepProgressCallback(100_000, log_path)
            callback.model = Mock()
            with patch('tools.train_rl.time.monotonic',
                       side_effect=(100.0, 140.0, 200.0)):
                callback._on_training_start()
                callback.num_timesteps = 4_096
                callback._on_rollout_end()
                callback.num_timesteps = 100_352
                callback._on_rollout_end()

            progress = log_path.read_text(encoding='utf-8')
            self.assertIn(
                '已完成 4,096 / 100,000；剩餘 95,904；'
                '預估剩餘時間 00:15:37', progress,
            )
            self.assertIn(
                '已完成 100,352 / 100,000；剩餘 0；'
                '預估剩餘時間 00:00:00', progress,
            )
            self.assertIn(
                '預估剩餘時間 00:15:37',
                callback.model.logger.info.call_args_list[0].args[0],
            )

    def test_default_log_path_is_next_to_model_and_uses_txt(self):
        model_path = Path('ai/models/ppo-run.zip')

        self.assertEqual(
            default_training_log_path(model_path),
            Path('ai/models/ppo-run_training_log.txt'),
        )

    def test_training_log_creates_parent_and_appends_plain_text(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'logs' / 'run.txt'

            write_training_log(path, ('start',), append=False)
            write_training_log(path, ('progress', 'finished'))

            self.assertEqual(
                path.read_text(encoding='utf-8'),
                'start\nprogress\nfinished\n',
            )

    def test_action_count_summary_has_stable_skill_order(self):
        self.assertEqual(
            format_action_counts({'fw': 3, 'move': 4}),
            'move=4, lb=0, fw=3, vc=0, 404=0',
        )
        self.assertEqual(
            format_action_margins(
                {'move': 4, 'fw': 2}, {'move': 2.0, 'fw': -1.0}
            ),
            'move=+0.50, lb=—, fw=-0.50, vc=—, 404=—',
        )

    def test_rollout_log_separates_link_captures_from_material_losses(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'run.txt'
            callback = TimestepProgressCallback(512, path)
            callback.model = Mock()
            callback.locals = {'infos': [{
                'action_type': 'move',
                'safe_capture_available': True,
                'safe_link_capture_available': True,
                'safe_link_capture_taken': False,
                'known_link_capture_available': True,
                'own_piece_lost': True,
                'own_link_lost': True,
                'own_piece_count': 6,
                'enemy_piece_count': 7,
            }]}
            with patch('tools.train_rl.time.monotonic',
                       side_effect=(100.0, 110.0)):
                callback._on_training_start()
                callback._on_step()
                callback.num_timesteps = 512
                callback._on_rollout_end()
            log = path.read_text(encoding='utf-8')
            self.assertIn('安全吃 L：0 / 1；其中已知 L：0 / 1', log)
            self.assertIn('己方失子：1；其中 Link：1；少子決策：1', log)

    def test_balanced_policy_does_not_favor_larger_action_groups(self):
        import torch
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.policy import BalancedActionDistribution

        distribution = BalancedActionDistribution(
            CompactActionCodec.size
        ).proba_distribution(
            torch.zeros(1, CompactActionCodec.size)
        )
        mask = torch.zeros(1, CompactActionCodec.size, dtype=torch.bool)
        mask[:, :14] = True
        mask[:, CompactActionCodec.lb_start:
             CompactActionCodec.lb_start + 8] = True
        mask[:, CompactActionCodec.fw_start:
             CompactActionCodec.fw_start + 52] = True
        mask[:, CompactActionCodec.vc_start:
             CompactActionCodec.vc_start + 8] = True
        mask[:, CompactActionCodec.swap_start:] = True
        distribution.apply_masking(mask)

        boundaries = (
            0, CompactActionCodec.lb_start, CompactActionCodec.fw_start,
            CompactActionCodec.vc_start, CompactActionCodec.swap_start,
            CompactActionCodec.size,
        )
        for start, end in zip(boundaries, boundaries[1:]):
            self.assertAlmostEqual(
                distribution.distribution.probs[0, start:end].sum().item(),
                0.2, places=5,
            )

    def test_guide_policy_starts_with_trainable_one_use_exploration(self):
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import (
            BalancedActionDistribution, GuideMaskablePolicy,
        )

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1, compact_actions=True,
        )
        try:
            model = MaskablePPO(
                GuideMaskablePolicy, env, n_steps=8, batch_size=8,
                n_epochs=1, device='cpu', verbose=0,
                policy_kwargs={
                    'one_shot_prior': 1 / 32,
                    'repeatable_prior_weights': (1, 1, 1),
                },
            )
            observation, _ = env.reset(seed=7)
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                tensor, _ = model.policy.obs_to_tensor(observation)
                distribution = model.policy.get_distribution(
                    tensor, action_masks=env.action_masks()
                )
                probabilities = distribution.distribution.probs[0]
            masses = [
                probabilities[start:end].sum().item()
                for start, end in BalancedActionDistribution._GROUPS
            ]
            self.assertAlmostEqual(masses[3], 1 / 32, places=5)
            self.assertAlmostEqual(masses[4], 1 / 32, places=5)
            self.assertAlmostEqual(masses[0], masses[1], places=5)
            self.assertAlmostEqual(masses[1], masses[2], places=5)
            self.assertTrue(model.policy.action_type_net.bias.requires_grad)
            self.assertTrue(env.action_masks()[
                BalancedActionDistribution._GROUPS[4][0]:
                BalancedActionDistribution._GROUPS[4][1]
            ].any())
        finally:
            env.close()

    def test_guide_default_balances_move_lb_and_keeps_404_legal(self):
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import GuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1, compact_actions=True,
        )
        try:
            model = MaskablePPO(
                GuideMaskablePolicy, env, n_steps=8, batch_size=8,
                n_epochs=1, device='cpu', verbose=0,
            )
            with torch.no_grad():
                priors = model.policy.action_type_net.bias.exp().tolist()
            self.assertAlmostEqual(priors[1] / priors[0], 2 / 3)
            self.assertAlmostEqual(priors[1] / priors[2], 2)
            self.assertAlmostEqual(priors[3], 1 / 16)
            self.assertAlmostEqual(priors[4], 1 / 16)
            env.reset(seed=7)
            self.assertTrue(env.action_masks()[
                model.policy.action_dist._GROUPS[4][0]:
                model.policy.action_dist._GROUPS[4][1]
            ].any())
            observation = env._observation()
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                tensor, _ = model.policy.obs_to_tensor(observation)
                distribution = model.policy.get_distribution(
                    tensor, action_masks=env.action_masks()
                )
            lb_start, lb_end = model.policy.action_dist._GROUPS[1]
            self.assertGreater(distribution.distribution.probs[
                0, lb_start:lb_end].sum().item(), 0)
        finally:
            env.close()

    def test_context_policy_shares_checked_target_weight(self):
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import ContextGuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1,
            compact_actions=True, action_context=True, move_context=True,
        )
        env._forced_agent_color = 'yellow'
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8,
                batch_size=8, n_epochs=1, device='cpu', verbose=0,
            )
            env.reset(seed=7)
            game = env._core.game
            game.board.squares[8][0].piece.checked = True
            observation = env._observation()
            no_swap = CompactActionCodec.encode(
                ('404', (8, 0), (8, 5), False), game, 'yellow'
            )
            swap = no_swap + 1
            unmarked = CompactActionCodec.encode(
                ('404', (8, 1), (8, 5), False), game, 'yellow'
            )
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                model.policy.target_feature_net.bias.zero_()
                model.policy.target_feature_net.bias[0] = 5.0
                tensor, _ = model.policy.obs_to_tensor(observation)
                distribution = model.policy.get_distribution(
                    tensor, action_masks=env.action_masks()
                )
                probabilities = distribution.distribution.probs[0]
            self.assertGreater(
                probabilities[no_swap].item(),
                10 * probabilities[unmarked].item(),
            )
            self.assertTrue(env.action_masks()[no_swap])
            self.assertGreater(probabilities[swap].item(), 0)
            with torch.no_grad():
                model.policy.target_feature_net.bias.zero_()
                model.policy.action_net.bias[swap] = 100.0
                distribution = model.policy.get_distribution(
                    tensor, action_masks=env.action_masks()
                )
                probabilities = distribution.distribution.probs[0]
            self.assertAlmostEqual(
                probabilities[swap].item(),
                probabilities[no_swap].item(), places=6,
            )
        finally:
            env.close()

    def test_move_policy_uses_candidate_features_not_fixed_action_slots(self):
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            ACTION_CONTEXT_SIZE, FEATURES_PER_MOVE,
            MOVE_ACTION_CONTEXT_SIZE,
        )
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import ContextGuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            action_context=True, move_context=True,
        )
        env._forced_agent_color = 'yellow'
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8,
                batch_size=8, n_epochs=1, device='cpu', verbose=0,
            )
            observation, _ = env.reset(seed=19)
            moves = env._core.game.legal_moves()[:2]
            first, second = (
                CompactActionCodec.encode(
                    ('move', move.start, move.end), env._core.game, 'yellow'
                )
                for move in moves
            )
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                model.policy.action_net.bias[first] = 100.0
                model.policy.move_feature_net.weight.zero_()
                model.policy.move_feature_net.bias.zero_()
                model.policy.move_feature_net.bias[0] = 1.0
            move_start = observation.size - ACTION_CONTEXT_SIZE - MOVE_ACTION_CONTEXT_SIZE
            contextual = observation.copy()
            contextual[move_start + first * FEATURES_PER_MOVE] = 1.0
            tensor, _ = model.policy.obs_to_tensor(contextual)
            with torch.no_grad():
                distribution = model.policy.get_distribution(
                    tensor, action_masks=env.action_masks()
                )
                probabilities = distribution.distribution.probs[0]
            self.assertGreater(probabilities[first], probabilities[second])
        finally:
            env.close()

    def test_lb_policy_uses_route_gain_to_choose_a_piece(self):
        import numpy as np
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            ACTION_CONTEXT_SIZE, FEATURES_PER_LB, LB_ACTION_CONTEXT_SIZE,
        )
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import ContextGuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            action_context=True, move_context=True, lb_context=True,
        )
        env._forced_agent_color = 'yellow'
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8,
                batch_size=8, n_epochs=1, device='cpu', verbose=0,
            )
            observation, _ = env.reset(seed=31)
            contextual = observation.copy()
            lb_start = contextual.size - ACTION_CONTEXT_SIZE - LB_ACTION_CONTEXT_SIZE
            contextual[lb_start:lb_start + LB_ACTION_CONTEXT_SIZE - 1] = 0
            contextual[lb_start] = 1
            tensor, _ = model.policy.obs_to_tensor(contextual)
            first = CompactActionCodec.lb_start
            second = CompactActionCodec.lb_start + 1
            mask = np.zeros(CompactActionCodec.size, dtype=np.bool_)
            mask[first] = True
            mask[second] = True
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                model.policy.action_type_net.weight.zero_()
                model.policy.action_type_net.bias.zero_()
                model.policy.lb_feature_net.weight.zero_()
                model.policy.lb_feature_net.bias.copy_(torch.tensor(
                    (2.0, 0.0, 0.0)
                ))
                distribution = model.policy.get_distribution(
                    tensor, action_masks=mask
                )
            probabilities = distribution.distribution.probs[0]
            self.assertGreater(probabilities[first], probabilities[second])
            self.assertEqual(model.policy.lb_feature_net.out_features,
                             FEATURES_PER_LB)
        finally:
            env.close()

    def test_strong_404_target_raises_action_type_probability(self):
        import torch
        from sb3_contrib import MaskablePPO
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import (
            BalancedActionDistribution, ContextGuideMaskablePolicy,
        )
        from modules.rl.tactical_starts import prepare_tactical_start

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            action_context=True,
        )
        env._forced_agent_color = 'yellow'
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8,
                batch_size=8, n_epochs=1, device='cpu', verbose=0,
            )
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.zero_()
                model.policy.target_feature_net.weight.zero_()

            def four04_mass():
                obs = env._observation()
                tensor, _ = model.policy.obs_to_tensor(obs)
                with torch.no_grad():
                    dist = model.policy.get_distribution(
                        tensor, action_masks=env.action_masks()
                    )
                start, end = BalancedActionDistribution._GROUPS[4]
                return dist.distribution.probs[0, start:end].sum().item()

            env.reset(seed=7)
            opening_mass = four04_mass()
            prepare_tactical_start(env._core.game, 'yellow', 'entry')
            entry_mass = four04_mass()
            self.assertGreater(entry_mass, opening_mass)
        finally:
            env.close()

    def test_skill_context_policy_checkpoint_loads_in_ui(self):
        from sb3_contrib import MaskablePPO
        from ai.rl_player import TrainedPlayer
        from modules.rl.gym_env import RaiNetDuelEnv
        from modules.rl.policy import ContextGuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            history_length=2, action_context=True,
            move_context=True, lb_context=True, skill_context=True,
        )
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8,
                batch_size=8, n_epochs=1, device='cpu', verbose=0,
                policy_kwargs={'net_arch': {'pi': [16], 'vf': [16]}},
            )
            with TemporaryDirectory() as directory:
                path = Path(directory) / 'skill_context.zip'
                model.save(path)
                player = TrainedPlayer.load(
                    None, 'RL Agent', 'yellow', 'vvvvllll',
                    model_path=path, device='cpu')
                try:
                    self.assertTrue(player._env.skill_context)
                    self.assertEqual(player._env.history_length, 2)
                    self.assertEqual(
                        player._env.observation_space.shape,
                        model.observation_space.shape,
                    )
                    observation, _ = player._env.reset(seed=5)
                    action, _ = player.model.predict(
                        observation,
                        action_masks=player._env.action_masks(),
                        deterministic=True,
                    )
                    self.assertIsNotNone(player._env.game_action(action))
                finally:
                    player._env.close()
        finally:
            env.close()

    def test_deterministic_choice_uses_group_mass_before_slot_peak(self):
        import torch
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.policy import BalancedActionDistribution

        logits = torch.zeros(1, CompactActionCodec.size)
        # The first move has a larger individual probability, while the two
        # LB actions together have more probability than all move actions.
        logits[0, 0] = 0.5
        logits[0, CompactActionCodec.lb_start] = 0.4
        logits[0, CompactActionCodec.lb_start + 1] = 0.4
        distribution = BalancedActionDistribution(
            CompactActionCodec.size
        ).proba_distribution(logits)
        mask = torch.zeros(1, CompactActionCodec.size, dtype=torch.bool)
        mask[0, 0] = True
        mask[0, 1] = True
        mask[0, CompactActionCodec.lb_start] = True
        mask[0, CompactActionCodec.lb_start + 1] = True
        distribution.apply_masking(mask)

        self.assertEqual(
            distribution.distribution.probs.argmax().item(), 0
        )
        self.assertEqual(
            distribution.mode().item(), CompactActionCodec.lb_start
        )


class TrainingInterruptionTests(unittest.TestCase):
    def test_resume_keeps_saved_timesteps_and_weights(self):
        model = Mock(num_timesteps=100_352)
        env = Mock()
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'continued.zip'
            source = Path(directory) / 'previous.zip'
            argv = [
                'train_rl.py', '--device', 'cpu', '--timesteps', '2048',
                '--resume-model', str(source), '--output', str(output),
                '--tactical-eval-episodes', '0',
            ]
            with patch('tools.train_rl.sys.argv', argv), patch(
                'tools.train_rl.make_vec_env', return_value=env
            ), patch('tools.train_rl.MaskablePPO') as factory, patch(
                'tools.train_rl.evaluate', return_value=({
                    'win': 0, 'safe_captures_taken': 0,
                    'safe_capture_opportunities': 0,
                }, 1.0)
            ) as evaluation, redirect_stdout(StringIO()):
                factory.load.return_value = model
                main()

            factory.assert_not_called()
            factory.load.assert_called_once_with(
                source, env=env, device='cpu'
            )
            learn_args = model.learn.call_args.kwargs
            self.assertEqual(learn_args['total_timesteps'], 2048)
            self.assertFalse(learn_args['reset_num_timesteps'])
            self.assertEqual(
                learn_args['callback'].total_timesteps, 102_400
            )
            evaluation.assert_called_once()

    def test_interrupted_training_saves_a_reloadable_model_and_skips_evaluation(self):
        from sb3_contrib import MaskablePPO
        from stable_baselines3.common.env_util import make_vec_env
        from modules.rl.gym_env import RaiNetDuelEnv

        class InterruptedPPO(MaskablePPO):
            def learn(self, **kwargs):
                super().learn(**{**kwargs, 'total_timesteps': 8})
                raise KeyboardInterrupt

        env = make_vec_env(
            RaiNetDuelEnv, n_envs=1, seed=9,
            env_kwargs={'opponent': 'self-play', 'max_steps': 4},
        )
        model = InterruptedPPO(
            'MlpPolicy', env, n_steps=8, batch_size=8, n_epochs=1,
            policy_kwargs={'net_arch': {'pi': [16], 'vf': [16]}},
            device='cpu', seed=9, verbose=0,
        )
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'nested' / 'interrupted'
            argv = ['train_rl.py', '--opponent', 'self-play', '--device', 'cpu',
                    '--timesteps', '100', '--output', str(output)]
            stdout = StringIO()
            with patch('tools.train_rl.sys.argv', argv), patch(
                'tools.train_rl.make_vec_env', return_value=env
            ), patch('tools.train_rl.MaskablePPO', return_value=model), patch(
                'tools.train_rl.evaluate'
            ) as evaluation, patch.object(env, 'close', wraps=env.close) as close:
                with redirect_stdout(stdout):
                    main()

            saved_path = output.with_suffix('.zip')
            self.assertTrue(saved_path.is_file())
            saved_model = MaskablePPO.load(saved_path, device='cpu')
            self.assertEqual(saved_model.num_timesteps, 8)
            self.assertEqual(saved_model._n_updates, model._n_updates)
            for name, value in model.policy.state_dict().items():
                self.assertTrue(value.equal(saved_model.policy.state_dict()[name]))
            log = default_training_log_path(output).read_text(encoding='utf-8')
            self.assertIn('已完成 timestep：8', log)
            self.assertIn('訓練已中止，跳過評估。', log)
            self.assertIn(str(saved_path), stdout.getvalue())
            evaluation.assert_not_called()
            close.assert_called_once()

    def test_save_failure_closes_environment_without_reporting_success(self):
        model = Mock()
        model.learn.side_effect = KeyboardInterrupt
        model.save.side_effect = OSError('disk full')
        env = Mock()
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'interrupted.zip'
            argv = ['train_rl.py', '--device', 'cpu', '--output', str(output)]
            stdout = StringIO()
            with patch('tools.train_rl.sys.argv', argv), patch(
                'tools.train_rl.make_vec_env', return_value=env
            ), patch('tools.train_rl.MaskablePPO', return_value=model), patch(
                'tools.train_rl.evaluate'
            ) as evaluation, redirect_stdout(stdout):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    main()

            model.save.assert_called_once_with(str(output))
            self.assertNotIn('已儲存模型', stdout.getvalue())
            evaluation.assert_not_called()
            env.close.assert_called_once()

    def test_completed_training_saves_and_evaluates(self):
        model = Mock(num_timesteps=512)
        env = Mock()
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'completed.zip'
            argv = [
                'train_rl.py', '--device', 'cpu', '--output', str(output),
                '--eval-recursion-depth', '4',
            ]
            with patch('tools.train_rl.sys.argv', argv), patch(
                'tools.train_rl.make_vec_env', return_value=env
            ), patch('tools.train_rl.MaskablePPO', return_value=model), patch(
                'tools.train_rl.evaluate', return_value=({
                    'win': 1,
                    'safe_link_captures_taken': 2,
                    'safe_link_capture_opportunities': 3,
                }, 12.0)
            ) as evaluation, redirect_stdout(StringIO()):
                main()

            model.save.assert_called_once_with(str(output))
            self.assertEqual(evaluation.call_count, 2)
            self.assertTrue(all(
                call.kwargs['recursion_depth'] == 4
                for call in evaluation.call_args_list
            ))
            env.close.assert_called_once()
            log = default_training_log_path(output).read_text(encoding='utf-8')
            self.assertIn('訓練完成。', log)
            self.assertIn('勝率：5.0%', log)
            self.assertIn('安全吃 L：2 / 3', log)


if __name__ == '__main__':
    unittest.main()

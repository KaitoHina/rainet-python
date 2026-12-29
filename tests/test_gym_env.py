import unittest
from pathlib import Path
import tempfile
from unittest.mock import Mock

try:
    import gymnasium
    from modules.rl.gym_env import RaiNetDuelEnv, RaiNetGymEnv
except ImportError:
    gymnasium = None


@unittest.skipIf(gymnasium is None, 'Optional RL training dependencies are absent')
class GymEnvironmentTests(unittest.TestCase):
    def test_recursion_opponent_accepts_coordinate_skill_target(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=11)
            game = env._core.game
            game.next_player()
            target = next(
                (square.row, square.col)
                for row in game.board.squares for square in row
                if square.has_ally_piece('blue')
                and game.is_skill_legal('lb', (square.row, square.col))
            )
            env._opponent_policy.decide = Mock(return_value={
                'move': None, 'skill': ['lb', target]
            })

            action = env._opponent_step()

            self.assertEqual(action, ('lb', target))
            self.assertTrue(game.board.squares[target[0]][target[1]].piece.lb)
        finally:
            env.close()

    def test_reversal_penalty_catches_toggle_loops(self):
        from modules.rl.action_codec import CompactActionCodec

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            shaping=0, decision_cost=0, cycle_penalty=0,
            step_reward=0, no_effect_penalty=0, reversal_penalty=0.5,
        )
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=13)
            def pass_opponent_turn():
                env._core.game.next_player()
                return ('none',)
            env._opponent_step = pass_opponent_turn
            rewards = []
            for _ in range(3):
                action = CompactActionCodec.encode(
                    ('fw', (4, 0)), env._core.game, 'yellow'
                )
                _, reward, _, _, info = env.step(action)
                rewards.append(reward)
            self.assertEqual(rewards, [0, -0.5, -1.0])
            self.assertEqual(info['reversal_streak'], 2)
            self.assertTrue(env._is_reversal(
                ('move', (3, 3), (4, 3)),
                ('move', (4, 3), (3, 3)),
            ))
        finally:
            env.close()

    def test_safe_capture_diagnostic_tracks_chosen_move(self):
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.strategy import StepRaceEvaluator
        from modules.rl.tactical_starts import prepare_tactical_start

        for color in ('yellow', 'blue'):
            with self.subTest(color=color):
                env = RaiNetDuelEnv(
                    opponent='recursion', compact_actions=True,
                    recursion_depth=1,
                )
                env._forced_agent_color = color
                try:
                    env.reset(seed=17)
                    game = env._core.game
                    prepare_tactical_start(game, color, 'capture')
                    env._strategy = StepRaceEvaluator(game, color)
                    source, target = (
                        ((5, 3), (4, 3)) if color == 'yellow'
                        else ((4, 3), (5, 3))
                    )
                    capture = ('move', source, target)
                    self.assertIn(capture, env._safe_capture_actions(game, color))
                    action = CompactActionCodec.encode(capture, game, color)
                    self.assertTrue(env.action_masks()[action])
                    _, _, _, _, info = env.step(action)
                    self.assertTrue(info['safe_capture_available'])
                    self.assertTrue(info['safe_capture_taken'])
                finally:
                    env.close()

    def test_tactical_capture_start_varies_positions(self):
        import numpy as np
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.tactical_starts import prepare_tactical_start

        for color in ('yellow', 'blue'):
            destinations = set()
            for seed in range(8):
                game = Game(
                    Player('classic', None, 'yellow', 'vvvvllll'),
                    Player('classic', None, 'blue', 'llllvvvv'),
                )
                prepare_tactical_start(
                    game, color, 'capture',
                    rng=np.random.default_rng(seed),
                )
                captures = RaiNetDuelEnv._safe_capture_actions(game, color)
                self.assertTrue(captures)
                destinations.update(action[2] for action in captures)
            self.assertGreater(len(destinations), 1)

    def test_skill_context_exposes_public_material_counts(self):
        from modules.rl.action_features import (
            MATERIAL_CONTEXT_SIZE, SKILL_ACTION_CONTEXT_SIZE,
            skill_action_context,
        )

        env = RaiNetDuelEnv(
            opponent='self-play', compact_actions=True,
            action_context=True, move_context=True, lb_context=True,
            skill_context=True,
        )
        env._forced_agent_color = 'yellow'
        try:
            observation, _ = env.reset(seed=23)
            game = env._core.game
            original = skill_action_context(game, 'yellow')
            self.assertEqual(original.size, SKILL_ACTION_CONTEXT_SIZE)
            self.assertTrue(env.observation_space.contains(observation))
            self.assertEqual(original[-MATERIAL_CONTEXT_SIZE - 1:-1].tolist(),
                             [1.0, 1.0, 0.0])

            game.board.squares[1][0].piece = None
            changed = skill_action_context(game, 'yellow')
            self.assertEqual(changed[-MATERIAL_CONTEXT_SIZE - 1:-1].tolist(),
                             [1.0, 0.875, 0.125])
            self.assertTrue(env.observation_space.contains(env._observation()))
        finally:
            env.close()

    def test_skill_context_does_not_expose_hidden_enemy_roles(self):
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.action_features import skill_action_context

        first = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                     Player('classic', None, 'blue', 'llllvvvv'))
        second = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                      Player('classic', None, 'blue', 'vvvvllll'))
        self.assertEqual(
            skill_action_context(first, 'yellow').tolist(),
            skill_action_context(second, 'yellow').tolist(),
        )

    def test_skill_context_marks_fw_rescue_and_vc_capture_targets(self):
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            FEATURES_PER_FW, FEATURES_PER_VC, skill_action_context,
        )
        from modules.rl.tactical_starts import prepare_tactical_start

        for color in ('yellow', 'blue'):
            with self.subTest(color=color):
                game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'llllvvvv'))
                prepare_tactical_start(game, color, 'rescue')
                link = next(
                    (square.row, square.col)
                    for row in game.board.squares for square in row
                    if square.piece is not None
                    and square.piece.color == color
                    and square.piece.name == 'link'
                    and square.piece.checked
                )
                row, col = CompactActionCodec._oriented(link, color)
                fw_index = (row * 8 + col) * FEATURES_PER_FW
                rescue_features = skill_action_context(game, color)
                self.assertGreater(rescue_features[fw_index], 0)

                game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'llllvvvv'))
                prepare_tactical_start(game, color, 'capture')
                vc_start = CompactActionCodec.square_count * FEATURES_PER_FW
                vc_features = skill_action_context(game, color)[
                    vc_start:vc_start + CompactActionCodec.piece_slots
                    * FEATURES_PER_VC
                ].reshape(CompactActionCodec.piece_slots, FEATURES_PER_VC)
                self.assertEqual(vc_features[:, 1].max(), 1.0)

    def test_link_loss_diagnostic_tracks_opponent_capture(self):
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.strategy import StepRaceEvaluator
        from modules.rl.tactical_starts import prepare_tactical_start

        for color in ('yellow', 'blue'):
            with self.subTest(color=color):
                env = RaiNetDuelEnv(
                    opponent='recursion', compact_actions=True,
                    recursion_depth=1,
                )
                env._forced_agent_color = color
                try:
                    env.reset(seed=17)
                    game = env._core.game
                    prepare_tactical_start(game, color, 'rescue')
                    env._strategy = StepRaceEvaluator(game, color)
                    link = next(
                        (square.row, square.col)
                        for row in game.board.squares for square in row
                        if square.piece is not None
                        and square.piece.color == color
                        and square.piece.name == 'link'
                        and square.piece.checked
                    )

                    def capture_link():
                        move = next(
                            move for move in game.legal_moves()
                            if move.end == link
                        )
                        self.assertTrue(game.apply_move(move))
                        return ('move', move.start, move.end)

                    env._opponent_step = capture_link
                    action = CompactActionCodec.encode(
                        ('fw', (4, 0)), game, color
                    )
                    _, _, _, _, info = env.step(action)
                    self.assertTrue(info['own_piece_lost'])
                    self.assertTrue(info['own_link_lost'])
                    self.assertEqual(info['own_piece_count'], 7)
                    self.assertEqual(info['enemy_piece_count'], 8)
                finally:
                    env.close()

    def test_missing_ui_model_path_reports_expected_zip_file(self):
        from ai.rl_player import TrainedPlayer

        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / 'missing_model.zip'
            with self.assertRaisesRegex(
                FileNotFoundError, 'missing_model\\.zip'
            ):
                TrainedPlayer.load(
                    None, 'RL Agent', 'yellow', 'vvvvllll',
                    model_path=model_path, device='cpu')

    def test_tactical_starts_keep_404_optional_and_core_state_valid(self):
        from modules.rl.tactical_starts import prepare_tactical_start
        from modules.core.game import Game
        from modules.core.player import Player

        for color in ('yellow', 'blue'):
            for scenario in ('entry', 'rescue', 'capture', 'known_capture'):
                with self.subTest(color=color, scenario=scenario):
                    game = Game(
                        Player('classic', None, 'yellow', 'vvvvllll'),
                        Player('classic', None, 'blue', 'llllvvvv'),
                    )
                    prepare_tactical_start(game, color, scenario)
                    self.assertEqual(game.player.color, color)
                    self.assertIsNone(game.winner())
                    self.assertTrue(game.legal_moves())
                    self.assertFalse(game.player.skills['404'].used)
                    if scenario == 'entry':
                        gate = (1, 3) if color == 'yellow' else (8, 3)
                        self.assertEqual(
                            game.board.squares[gate[0]][gate[1]].piece.name,
                            'virus',
                        )
                        self.assertEqual(game.player.link_eat, 3)
                        home_link = next(
                            square for row in game.board.squares
                            for square in row
                            if square.piece is not None
                            and square.piece.color == color
                            and square.piece.name == 'link'
                        )
                        self.assertTrue(game.apply_skill(
                            '404', gate, (home_link.row, home_link.col), True
                        ))
                        self.assertEqual(
                            game.board.squares[gate[0]][gate[1]].piece.name,
                            'link',
                        )
                        game.next_player()
                        entry = next(
                            move for move in game.legal_moves_from(gate)
                            if move.end[0] == (0 if color == 'yellow' else 9)
                        )
                        self.assertTrue(game.apply_move(entry))
                        self.assertEqual(game.winner().color, color)
                    elif scenario == 'rescue':
                        self.assertTrue(any(
                            square.piece is not None
                            and square.piece.color == color
                            and square.piece.checked
                            for row in game.board.squares for square in row
                        ))
                    else:
                        source, target = (
                            ((5, 3), (4, 3)) if color == 'yellow'
                            else ((4, 3), (5, 3))
                        )
                        self.assertIn(target, {
                            move.end for move in game.legal_moves_from(source)
                        })
                        self.assertEqual(
                            game.board.squares[target[0]][target[1]].piece.color,
                            'blue' if color == 'yellow' else 'yellow',
                        )
                        self.assertEqual(
                            game.board.squares[target[0]][target[1]].piece.checked,
                            scenario == 'known_capture',
                        )

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            tactical_starts=1.0, action_context=True,
        )
        try:
            _, info = env.reset(seed=7)
            self.assertIn(info['start_scenario'],
                          ('entry', 'rescue', 'capture', 'known_capture',
                           'defense'))
            self.assertEqual(env._core.game.player.color, env.agent_color)
            self.assertTrue(env.action_masks().any())
        finally:
            env.close()

    def test_compact_actions_cover_every_legal_core_action(self):
        from modules.rl.action_codec import CompactActionCodec

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1, compact_actions=True,
        )
        try:
            self.assertEqual(env.action_space.n, 248)
            for color in ('yellow', 'blue'):
                env._forced_agent_color = color
                env.reset(seed=45)
                legal_core = {
                    action for action, allowed in zip(
                        env._core.actions, env._core.action_mask()
                    ) if allowed
                }
                mask = env.action_masks()
                decoded = {
                    env.game_action(int(index))
                    for index in mask.nonzero()[0]
                }
                self.assertEqual(decoded, legal_core)
                for action in decoded:
                    index = CompactActionCodec.encode(
                        action, env._core.game, color
                    )
                    self.assertEqual(env.game_action(index), action)
        finally:
            env.close()

    def test_repeated_game_state_ends_episode_with_penalty(self):
        from modules.rl.action_codec import CompactActionCodec

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1,
            compact_actions=True, shaping=0.0, decision_cost=0.0,
            cycle_penalty=0.25, reversal_penalty=0.0,
        )
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=46)
            def pass_opponent_turn():
                env._core.game.next_player()
                return ('none',)

            env._opponent_step = pass_opponent_turn
            initial = env._state_key()
            target = (4, 0)
            first = CompactActionCodec.encode(
                ('fw', target), env._core.game, 'yellow'
            )
            _, reward, terminated, truncated, info = env.step(first)
            self.assertFalse(terminated)
            self.assertFalse(truncated)
            self.assertFalse(info['cycle_detected'])
            self.assertEqual(reward, 0.0)
            self.assertAlmostEqual(info['action_margin_delta'], -1.0)
            second = CompactActionCodec.encode(
                ('fw', target), env._core.game, 'yellow'
            )
            _, reward, terminated, truncated, info = env.step(second)
            self.assertEqual(env._state_key(), initial)
            self.assertTrue(terminated)
            self.assertFalse(truncated)
            self.assertTrue(info['cycle_detected'])
            self.assertAlmostEqual(reward, -0.25)
            self.assertFalse(env.action_masks().any())
        finally:
            env.close()

    def test_guide_step_reward_charges_a_wasted_turn(self):
        from modules.rl.action_codec import CompactActionCodec

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            shaping=0.0, decision_cost=0.0, cycle_penalty=0.0,
            step_reward=0.1, no_effect_penalty=0.0,
        )
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=52)
            def pass_opponent_turn():
                env._core.game.next_player()
                return ('none',)
            env._opponent_step = pass_opponent_turn
            action = CompactActionCodec.encode(
                ('404', (8, 0), (8, 1), False),
                env._core.game, 'yellow',
            )
            self.assertTrue(env.action_masks()[action])

            _, reward, terminated, truncated, info = env.step(action)

            self.assertFalse(terminated)
            self.assertFalse(truncated)
            self.assertAlmostEqual(info['action_margin_delta'], -1.0)
            self.assertAlmostEqual(reward, -0.1)

            env.reset(seed=52)
            moves = env._core.game.legal_moves()
            baseline = env._strategy.margin(env._core.game)
            scored_moves = []
            for move in moves:
                self.assertTrue(env._core.game.apply_move(move))
                scored_moves.append((
                    env._strategy.margin(env._core.game) - baseline,
                    move,
                ))
                env._core.game.undo()
            best_delta, best_move = max(scored_moves, key=lambda pair: pair[0])
            self.assertGreater(best_delta, -1.0)
            action = CompactActionCodec.encode(
                ('move', best_move.start, best_move.end),
                env._core.game, 'yellow',
            )
            _, reward, _, _, info = env.step(action)
            self.assertAlmostEqual(info['action_margin_delta'], best_delta)
            self.assertAlmostEqual(reward, 0.1 * min(6, max(-6, best_delta)))
            self.assertGreater(reward, -0.1)
        finally:
            env.close()

    def test_no_effect_penalty_leaves_valuable_404_choices_available(self):
        from modules.rl.action_codec import CompactActionCodec

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            shaping=0.0, decision_cost=0.0, cycle_penalty=0.0,
            no_effect_penalty=0.35,
        )
        env._forced_agent_color = 'yellow'
        try:
            def pass_opponent_turn():
                env._core.game.next_player()
                return ('none',)
            env._opponent_step = pass_opponent_turn

            env.reset(seed=52)
            game = env._core.game
            action = CompactActionCodec.encode(
                ('404', (8, 0), (8, 1), False), game, 'yellow'
            )
            self.assertTrue(env.action_masks()[action])
            _, reward, _, _, info = env.step(action)
            self.assertTrue(info['no_effect_action'])
            self.assertAlmostEqual(reward, -0.35)

            env.reset(seed=52)
            game = env._core.game
            game.board.squares[8][0].piece.checked = True
            action = CompactActionCodec.encode(
                ('404', (8, 0), (8, 1), False), game, 'yellow'
            )
            _, reward, _, _, info = env.step(action)
            self.assertFalse(info['no_effect_action'])
            self.assertAlmostEqual(reward, 0.0)

            env.reset(seed=52)
            game = env._core.game
            game.board.squares[1][0].piece.checked = True
            action = CompactActionCodec.encode(
                ('vc', (1, 0)), game, 'yellow'
            )
            self.assertFalse(env.action_masks()[action])

            env.reset(seed=52)
            game = env._core.game
            action = CompactActionCodec.encode(
                ('404', (8, 0), (8, 5), True), game, 'yellow'
            )
            _, reward, _, _, info = env.step(action)
            self.assertFalse(info['no_effect_action'])
            self.assertAlmostEqual(reward, 0.0)
        finally:
            env.close()

    def test_compact_policy_trains_saves_and_loads_in_ui_player(self):
        from sb3_contrib import MaskablePPO
        from ai.rl_player import TrainedPlayer
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.policy import ContextGuideMaskablePolicy

        env = RaiNetDuelEnv(
            opponent='self-play', compact_actions=True, max_steps=4,
            history_length=2, action_context=True, move_context=True,
            lb_context=True,
        )
        try:
            model = MaskablePPO(
                ContextGuideMaskablePolicy, env, n_steps=8, batch_size=8,
                n_epochs=1,
                policy_kwargs={'net_arch': {'pi': [16], 'vf': [16]}},
                device='cpu', seed=13, verbose=0,
            )
            env.set_self_play_model(model)
            model.learn(total_timesteps=8)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'compact_policy'
                model.save(path)
                player = TrainedPlayer.load(
                    None, 'RL Agent', 'yellow', 'vvvvllll',
                    model_path=path.with_suffix('.zip'), device='cpu')
                try:
                    self.assertTrue(player._env.compact_actions)
                    self.assertEqual(player._env.history_length, 2)
                    self.assertTrue(player._env.action_context)
                    self.assertTrue(player._env.move_context)
                    self.assertTrue(player._env.lb_context)
                    game = Game(player, Player('classic', None, 'blue', 'llllvvvv'))
                    action = player.decision(game)
                    if action['move'] is not None:
                        self.assertIn(action['move'], game.legal_moves())
                    else:
                        skill = action['skill']
                        self.assertIsNotNone(skill)
                        if skill[0] == '404':
                            self.assertTrue(game.is_skill_legal(
                                skill[0], skill[1], skill[2], skill[3]
                            ))
                        else:
                            self.assertTrue(game.is_skill_legal(
                                skill[0], skill[1]
                            ))
                finally:
                    player.close()
        finally:
            env.close()

    def test_404_candidate_features_are_public_and_target_specific(self):
        from copy import deepcopy
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            ACTION_CONTEXT_SIZE, FEATURES_PER_404, action_context,
        )

        game = Game(
            Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv')
        )
        features = action_context(game, 'yellow')
        self.assertEqual(features.shape, (ACTION_CONTEXT_SIZE,))
        self.assertEqual(features[-1], 1.0)
        first = CompactActionCodec.encode(
            ('404', (8, 0), (8, 5), False), game, 'yellow'
        ) - CompactActionCodec.swap_start
        second = first + 1
        pairs = features[:-1].reshape(-1, FEATURES_PER_404)
        self.assertEqual(pairs[first, 0], 0)
        self.assertEqual(pairs[second, 0], 0)
        self.assertNotEqual(pairs[second, 2], 0)

        game.board.squares[8][0].piece.checked = True
        checked = action_context(game, 'yellow')[:-1].reshape(
            -1, FEATURES_PER_404
        )
        self.assertEqual(checked[first, 0], 0.5)

        alternate = deepcopy(game)
        a = alternate.board.squares[1][0]
        b = alternate.board.squares[1][5]
        a.piece, b.piece = b.piece, a.piece
        self.assertTrue((
            action_context(game, 'yellow')
            == action_context(alternate, 'yellow')
        ).all())

    def test_404_features_identify_near_exit_entry_and_link_rescue(self):
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import FEATURES_PER_404, action_context

        game = Game(
            Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv')
        )
        virus = game.board.squares[8][0].piece
        game.board.squares[8][0].piece = None
        game.board.squares[1][3].piece = virus
        index = CompactActionCodec.encode(
            ('404', (1, 3), (8, 5), True), game, 'yellow'
        ) - CompactActionCodec.swap_start
        features = action_context(game, 'yellow')[:-1].reshape(
            -1, FEATURES_PER_404
        )
        self.assertEqual(features[index - 1, 3], 0)
        self.assertEqual(features[index, 3], 1)

        game.board.squares[1][3].piece = None
        game.board.squares[8][0].piece = virus
        attacker = game.board.squares[1][0].piece
        game.board.squares[1][0].piece = None
        game.board.squares[7][5].piece = attacker
        index = CompactActionCodec.encode(
            ('404', (8, 0), (8, 5), True), game, 'yellow'
        ) - CompactActionCodec.swap_start
        features = action_context(game, 'yellow')[:-1].reshape(
            -1, FEATURES_PER_404
        )
        self.assertGreater(features[index, 5], 0)

    def test_move_features_cover_link_progress_capture_and_safety(self):
        from modules.core.game import Game
        from modules.core.piece import Virus
        from modules.core.player import Player
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            FEATURES_PER_MOVE, move_action_context,
        )

        game = Game(
            Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv')
        )
        link = game.board.squares[7][4].piece
        link_index = CompactActionCodec.encode(
            ('move', (7, 4), (6, 4)), game, 'yellow'
        )
        features = move_action_context(game, 'yellow').reshape(
            -1, FEATURES_PER_MOVE
        )
        self.assertGreater(features[link_index, 0], 0)

        # A legal capture slot should describe both the capture and the
        # estimated Link probability without revealing the hidden identity.
        game.board.squares[6][4].piece = Virus('blue')
        game.board.squares[6][4].piece.checked = False
        capture = next(
            move for move in game.board.legal_moves_from((7, 4))
            if move.end == (6, 4)
        )
        capture_index = CompactActionCodec.encode(
            ('move', capture.start, capture.end), game, 'yellow'
        )
        features = move_action_context(game, 'yellow').reshape(
            -1, FEATURES_PER_MOVE
        )
        self.assertEqual(features[capture_index, 2], 1)
        self.assertGreater(features[capture_index, 3], 0)
        self.assertEqual(features[capture_index, 6], 1)
        self.assertGreater(features[capture_index, 7], 0)

    def test_lb_context_scores_route_value_for_each_piece(self):
        from modules.core.game import Game
        from modules.core.player import Player
        from modules.rl.action_features import (
            FEATURES_PER_LB, LB_ACTION_CONTEXT_SIZE, lb_action_context,
        )

        game = Game(
            Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv')
        )
        original_lb = tuple(
            square.piece.lb
            for row in game.board.squares for square in row
            if square.piece is not None and square.piece.color == 'yellow'
        )
        context = lb_action_context(game, 'yellow')
        features = context[:-1].reshape(-1, FEATURES_PER_LB)
        self.assertEqual(context.size, LB_ACTION_CONTEXT_SIZE)
        self.assertGreater(features[:, 0].max(), 0)
        self.assertEqual(set(features[:, 1]), {0.0, 1.0})
        self.assertTrue((features[:, 2] == 0).all())
        self.assertEqual(context[-1], 1.0)
        self.assertEqual(original_lb, tuple(
            square.piece.lb
            for row in game.board.squares for square in row
            if square.piece is not None and square.piece.color == 'yellow'
        ))

    def test_move_features_reward_escaping_or_supporting_a_threatened_link(self):
        from modules.core.game import Game
        from modules.core.piece import Link, Virus
        from modules.core.player import Player
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            FEATURES_PER_MOVE, move_action_context,
        )

        game = Game(
            Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv')
        )
        for row in game.board.squares:
            for square in row:
                square.piece = None
        game.board.squares[5][4].piece = Link('yellow')
        game.board.squares[4][4].piece = Virus('blue')
        game.board.squares[7][4].piece = Virus('yellow')

        escape_index = CompactActionCodec.encode(
            ('move', (5, 4), (5, 5)), game, 'yellow'
        )
        support_index = CompactActionCodec.encode(
            ('move', (7, 4), (6, 4)), game, 'yellow'
        )
        features = move_action_context(game, 'yellow').reshape(
            -1, FEATURES_PER_MOVE
        )
        self.assertGreater(features[escape_index, 4], 0)
        self.assertGreater(features[support_index, 5], 0)

    def test_move_context_is_appended_in_policy_slot_order(self):
        from modules.rl.action_codec import CompactActionCodec
        from modules.rl.action_features import (
            ACTION_CONTEXT_SIZE, FEATURES_PER_MOVE,
            MOVE_ACTION_CONTEXT_SIZE,
        )

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            action_context=True, move_context=True, history_length=2,
        )
        env._forced_agent_color = 'yellow'
        try:
            observation, _ = env.reset(seed=27)
            self.assertEqual(observation.shape, env.observation_space.shape)
            self.assertEqual(
                observation.shape[0], 355 + 20 + MOVE_ACTION_CONTEXT_SIZE
                + ACTION_CONTEXT_SIZE,
            )
            move = env._core.game.legal_moves()[0]
            index = CompactActionCodec.encode(
                ('move', move.start, move.end), env._core.game, 'yellow'
            )
            move_context = observation[-ACTION_CONTEXT_SIZE-MOVE_ACTION_CONTEXT_SIZE:
                                       -ACTION_CONTEXT_SIZE].reshape(
                                           -1, FEATURES_PER_MOVE
                                       )
            self.assertTrue((move_context[index] != 0).any())
        finally:
            env.close()

    def test_lb_context_is_appended_to_observation(self):
        from modules.rl.action_features import (
            ACTION_CONTEXT_SIZE, LB_ACTION_CONTEXT_SIZE,
            MOVE_ACTION_CONTEXT_SIZE,
        )

        env = RaiNetDuelEnv(
            opponent='recursion', compact_actions=True,
            action_context=True, move_context=True, lb_context=True,
            history_length=2,
        )
        env._forced_agent_color = 'yellow'
        try:
            observation, _ = env.reset(seed=21)
            self.assertEqual(observation.shape, env.observation_space.shape)
            self.assertEqual(
                observation.size,
                355 + 20 + MOVE_ACTION_CONTEXT_SIZE
                + LB_ACTION_CONTEXT_SIZE + ACTION_CONTEXT_SIZE,
            )
            self.assertEqual(observation[-ACTION_CONTEXT_SIZE - 1], 1.0)
        finally:
            env.close()

    def test_public_action_history_exposes_moves_but_not_404_swap(self):
        from modules.core.move import Move

        history = {1: Move((8, 3), (7, 3)), 2: '404'}
        yellow = RaiNetDuelEnv._history_features(history, 'yellow', 2)
        blue = RaiNetDuelEnv._history_features(history, 'blue', 2)
        self.assertEqual(yellow.shape, (20,))
        self.assertEqual(yellow[0], 1.0)
        self.assertEqual(yellow[1], 1.0)
        self.assertEqual(yellow[6], 8 / 9)
        self.assertEqual(blue[6], 1 / 9)
        self.assertEqual(yellow[14], 0.0)
        self.assertEqual(yellow[15], 1.0)
        self.assertTrue((yellow[16:] == 0).all())

        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1, history_length=2,
        )
        env._forced_agent_color = 'yellow'
        try:
            initial, _ = env.reset(seed=51)
            self.assertEqual(initial.shape, env.observation_space.shape)
            self.assertTrue((initial[-20:] == 0).all())
            env._public_history = history
            self.assertTrue((env._observation()[-20:] == yellow).all())
        finally:
            env.close()

    def test_404_remains_learnable_but_checked_vc_is_illegal(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=41)
            actions = env._core.actions
            initial_mask = env.action_masks()
            self.assertTrue(any(
                initial_mask[index]
                for index, action in enumerate(actions)
                if action[0] == '404'
            ))

            own_piece = next(
                square.piece
                for row in env._core.game.board.squares for square in row
                if square.piece is not None and square.piece.color == 'yellow'
            )
            own_piece.checked = True
            checked_ally_mask = env.action_masks()
            self.assertTrue(any(
                checked_ally_mask[index]
                for index, action in enumerate(actions)
                if action[0] == '404'
            ))

            enemy_square = next(
                square
                for row in env._core.game.board.squares for square in row
                if square.piece is not None and square.piece.color == 'blue'
            )
            enemy_square.piece.checked = True
            vc_index = actions.index(('vc', (enemy_square.row, enemy_square.col)))
            self.assertFalse(env.action_masks()[vc_index])
        finally:
            env.close()

    def test_action_mask_preserves_core_legal_skill_choices(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        env._forced_agent_color = 'yellow'
        try:
            env.reset(seed=42)
            game = env._core.game
            link_position = game.board.line_boost_position('yellow')
            self.assertIsNone(link_position)

            piece_position = next(
                (square.row, square.col)
                for row in game.board.squares for square in row
                if square.piece is not None and square.piece.color == 'yellow'
            )
            self.assertTrue(game.apply_skill('lb', piece_position))
            env._opponent_step()
            link_position = game.board.line_boost_position('yellow')
            remove_lb = env._core.actions.index(('lb', link_position))
            self.assertTrue(env.action_masks()[remove_lb])

            enemy_square = next(
                square for row in game.board.squares for square in row
                if square.piece is not None and square.piece.color == 'blue'
            )
            enemy_square.piece.checked = True
            vc_index = env._core.actions.index(
                ('vc', (enemy_square.row, enemy_square.col))
            )
            self.assertFalse(env.action_masks()[vc_index])

            four04_indices = [
                index for index, action in enumerate(env._core.actions)
                if action[0] == '404' and env._core.action_mask()[index]
            ]
            self.assertTrue(four04_indices)
        finally:
            env.close()

    def test_step_returns_strategy_margin_for_review(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        try:
            _, reset_info = env.reset(seed=43)
            action = int(env.action_masks().nonzero()[0][0])
            _, _, terminated, truncated, info = env.step(action)

            self.assertIn('strategy_margin', reset_info)
            self.assertIn('strategy_margin', info)
            self.assertIsInstance(info['strategy_margin'], float)
            self.assertFalse(terminated)
            self.assertFalse(truncated)
        finally:
            env.close()

    def test_each_agent_decision_has_a_small_cost(self):
        env = RaiNetDuelEnv(
            opponent='recursion', recursion_depth=1,
            shaping=0.0, decision_cost=0.02,
        )
        try:
            env.reset(seed=43)
            action = int(env.action_masks().nonzero()[0][0])

            _, reward, terminated, truncated, info = env.step(action)

            self.assertTrue(info['valid_action'])
            self.assertFalse(terminated)
            self.assertFalse(truncated)
            self.assertAlmostEqual(reward, -0.02)
        finally:
            env.close()

    def test_recursion_self_play_mode_samples_both_and_runs_ppo_reply(self):
        class FirstLegalModel:
            def __init__(self):
                self.calls = 0

            def predict(self, observation, action_masks, deterministic=False):
                self.calls += 1
                return int(action_masks.nonzero()[0][0]), None

        env = RaiNetDuelEnv(
            opponent='recursion-self-play', recursion_depth=1
        )
        model = FirstLegalModel()
        env.set_self_play_model(model)
        env._forced_agent_color = 'yellow'
        try:
            selected = set()
            for seed in range(32):
                _, info = env.reset(seed=seed)
                selected.add(info['opponent'])
            self.assertEqual(selected, {'recursion', 'self-play'})

            env.opponent = 'self-play'
            env.reset(seed=33)
            action = int(env.action_masks().nonzero()[0][0])
            _, _, terminated, truncated, step_info = env.step(action)
            self.assertEqual(step_info['opponent'], 'self-play')
            self.assertGreaterEqual(model.calls, 1)
            self.assertFalse(terminated)
            self.assertFalse(truncated)
        finally:
            env.close()

    def test_duel_reset_always_starts_on_agent_turn(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        try:
            for seed in range(8):
                observation, info = env.reset(seed=seed)
                self.assertEqual(env._core.game.player.color, info['agent_color'])
                self.assertTrue(env.action_masks().any())
                self.assertEqual(observation.shape, env.observation_space.shape)
        finally:
            env.close()

    def test_duel_step_runs_opponent_reply_and_returns_agent_turn(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        try:
            env.reset(seed=3)
            action = int(env.action_masks().nonzero()[0][0])

            observation, reward, terminated, truncated, info = env.step(action)

            self.assertTrue(info['valid_action'])
            self.assertIsNotNone(info['opponent_action'])
            self.assertFalse(terminated)
            self.assertFalse(truncated)
            self.assertEqual(env._core.game.player.color, env.agent_color)
            self.assertEqual(observation.shape, env.observation_space.shape)
            self.assertLessEqual(abs(reward), 1.0)
        finally:
            env.close()

    def test_blue_uses_mirrored_observation_and_action_coordinates(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        try:
            env._forced_agent_color = 'blue'
            env._core.control_color = 'blue'
            observation, info = env.reset(seed=4)
            self.assertEqual(info['agent_color'], 'blue')
            self.assertEqual(env._core.game.player.color, 'blue')

            legal = env.action_masks().nonzero()[0]
            self.assertGreater(len(legal), 0)
            for index in legal:
                action = env.game_action(index)
                if action[0] == 'move':
                    from modules.core.move import Move
                    self.assertIn(Move(action[1], action[2]),
                                  env._core.game.legal_moves())
            action_index = int(legal[0])
            next_observation, _, terminated, truncated, info = env.step(action_index)

            self.assertTrue(info['valid_action'])
            self.assertEqual(env._core.game.player.color, 'blue')
            self.assertEqual(next_observation.shape, observation.shape)
            self.assertFalse(terminated)
            self.assertFalse(truncated)
        finally:
            env.close()

    def test_single_agent_adapter_passes_gymnasium_api(self):
        env = RaiNetGymEnv()
        try:
            observation, _ = env.reset(seed=5)
            action = int(env.action_masks().nonzero()[0][0])
            next_observation, reward, terminated, truncated, _ = env.step(action)

            self.assertEqual(observation.shape, next_observation.shape)
            self.assertEqual(reward, 0.0)
            self.assertFalse(terminated)
            self.assertFalse(truncated)
        finally:
            env.close()

    def test_maskable_ppo_can_train_save_reload_and_play(self):
        from sb3_contrib import MaskablePPO
        from ai.rl_player import TrainedPlayer
        from modules.core.game import Game
        from modules.core.player import Player

        env = RaiNetDuelEnv(opponent='self-play', max_steps=4)
        try:
            model = MaskablePPO(
                'MlpPolicy', env, n_steps=8, batch_size=8, n_epochs=1,
                policy_kwargs={'net_arch': {'pi': [16], 'vf': [16]}},
                device='cpu', seed=9, verbose=0,
            )
            env.set_self_play_model(model)
            model.learn(total_timesteps=8)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'policy'
                model.save(path)
                player = TrainedPlayer.load(
                    None, 'RL Agent', 'yellow', 'vvvvllll',
                    model_path=path, device='cpu')
                game = Game(player, Player('classic', None, 'blue', 'llllvvvv'))
                action = player.decision(game)

                self.assertTrue(
                    (action['move'] is not None) != (action['skill'] is not None)
                )
                if action['move'] is not None:
                    self.assertIn(action['move'], game.legal_moves())
                else:
                    skill = action['skill']
                    first = skill[1]
                    if skill[0] == '404':
                        second = skill[2]
                        self.assertTrue(game.is_skill_legal(
                            skill[0], first, second, skill[3]
                        ))
                    else:
                        self.assertTrue(game.is_skill_legal(skill[0], first))
                player.close()
        finally:
            env.close()

    def test_every_legal_mask_action_maps_to_a_legal_core_action(self):
        env = RaiNetDuelEnv(opponent='recursion', recursion_depth=1)
        try:
            for seed in range(6):
                env.reset(seed=seed)
                mask = env.action_masks()
                legal = mask.nonzero()[0]
                self.assertGreater(len(legal), 0)
                for index in legal:
                    encoded = env.game_action(index)
                    if encoded[0] == 'move':
                        from modules.core.move import Move
                        self.assertIn(Move(encoded[1], encoded[2]),
                                      env._core.game.legal_moves())
                    elif encoded[0] == '404':
                        self.assertTrue(env._core.game.is_skill_legal(
                            '404', encoded[1], encoded[2], encoded[3]
                        ))
                    else:
                        self.assertTrue(env._core.game.is_skill_legal(
                            encoded[0], encoded[1]
                        ))
        finally:
            env.close()


if __name__ == '__main__':
    unittest.main()

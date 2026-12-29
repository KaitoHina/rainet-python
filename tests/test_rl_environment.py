import sys
import subprocess
import unittest

from ai.randomAI import RamdomMove
from modules.core.player import Player
from modules.rl import RaiNetEnv


class RaiNetEnvironmentTests(unittest.TestCase):
    def test_headless_import_does_not_load_pygame(self):
        check = subprocess.run(
            [sys.executable, '-c',
             "import sys; from modules.rl import RaiNetEnv; "
             "from ai.randomAI import RamdomMove; "
             "assert 'pygame' not in sys.modules"],
            text=True, capture_output=True, check=False)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_reset_observation_and_action_mask_are_fixed_shape(self):
        env = RaiNetEnv()
        observation, info = env.reset(seed=7)

        self.assertEqual(len(observation), env.observation_shape[0])
        self.assertEqual(len(env.action_mask()), env.action_space.n)
        self.assertEqual(info['seed'], 7)
        self.assertTrue(any(env.action_mask()))

    def test_skill_mask_uses_core_legality_without_mutating_game(self):
        env = RaiNetEnv()
        env.reset(seed=7)
        before = env.observation()
        legal_action = env.actions.index(('lb', (8, 0)))
        enemy_target = env.actions.index(('lb', (1, 0)))
        mask = env.action_mask()

        self.assertTrue(mask[legal_action])
        self.assertFalse(mask[enemy_target])
        self.assertTrue(env.game.is_skill_legal('lb', (8, 0)))
        self.assertFalse(env.game.is_skill_legal('lb', (1, 0)))
        self.assertEqual(env.observation(), before)

    def test_line_boost_toggle_has_one_canonical_mask_target(self):
        env = RaiNetEnv()
        env.reset(seed=7)
        env.game.Yellow.skills['lb'].used = True
        env.game.board.squares[8][0].piece.lb = True

        mask = env.action_mask()
        legal_lb_actions = [
            action for action, enabled in zip(env.actions, mask)
            if enabled and action[0] == 'lb'
        ]

        self.assertEqual(legal_lb_actions, [('lb', (8, 0))])

    def test_terminal_core_state_masks_actions_and_ends_episode(self):
        env = RaiNetEnv()
        env.reset(seed=7)
        env.game.Yellow.link_enter = 4

        self.assertFalse(any(env.action_mask()))
        _, reward, terminated, truncated, info = env.step(0)

        self.assertEqual(reward, 0.0)
        self.assertTrue(terminated)
        self.assertFalse(truncated)
        self.assertEqual(info['winner'], 'yellow')

    def test_legal_move_step_changes_turn_and_observation(self):
        env = RaiNetEnv()
        first, _ = env.reset(seed=1)
        action = env.action_mask().index(1)

        second, reward, terminated, truncated, info = env.step(action)

        self.assertNotEqual(first, second)
        self.assertEqual(reward, 0.0)
        self.assertFalse(terminated)
        self.assertFalse(truncated)
        self.assertTrue(info['valid_action'])
        self.assertEqual(env.game.turn, 2)

    def test_invalid_action_does_not_mutate_core_state(self):
        env = RaiNetEnv()
        env.reset(seed=2)
        before = env.observation()
        invalid = env.action_space.n - 1
        while env.action_mask()[invalid]:
            invalid -= 1

        observation, reward, terminated, truncated, info = env.step(invalid)

        self.assertEqual(observation, before)
        self.assertEqual(reward, -0.1)
        self.assertFalse(terminated)
        self.assertFalse(truncated)
        self.assertFalse(info['valid_action'])
        self.assertEqual(env.game.turn, 1)

    def test_repeated_invalid_actions_eventually_truncate(self):
        env = RaiNetEnv(max_steps=2)
        before = env.reset(seed=2)[0]

        first = env.step(-1)
        second = env.step(-1)

        self.assertFalse(first[3])
        self.assertTrue(second[3])
        self.assertEqual(second[0], before)
        self.assertEqual(env.game.turn, 1)
        self.assertEqual(env.action_mask(), (0,) * env.action_space.n)

    def test_discrete_space_accepts_index_protocol_but_not_bool(self):
        class IndexValue:
            def __index__(self):
                return 2

        env = RaiNetEnv()

        self.assertTrue(env.action_space.contains(IndexValue()))
        self.assertFalse(env.action_space.contains(True))

    def test_seeded_resets_are_reproducible(self):
        env = RaiNetEnv()
        first, _ = env.reset(seed=123)
        env.step(env.action_mask().index(1))
        second, _ = env.reset(seed=123)
        self.assertEqual(first, second)

    def test_environment_accepts_ai_player_without_importing_ui(self):
        env = RaiNetEnv(
            yellow=RamdomMove('classic', 'Random', 'yellow', 'vvvvllll'),
            blue=Player('classic', None, 'blue', 'llllvvvv'),
        )
        observation, _ = env.reset()
        self.assertEqual(len(observation), env.observation_shape[0])


if __name__ == '__main__':
    unittest.main()

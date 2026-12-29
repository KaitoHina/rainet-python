import unittest

import numpy as np

from modules.core.game import Game
from modules.core.piece import Link, Virus
from modules.core.player import Player
from modules.rl.action_codec import CompactActionCodec
from modules.rl.gym_env import RaiNetDuelEnv
from modules.rl.strategy import _side_capture_risk
from modules.rl.tactical_starts import prepare_tactical_start


class ClassicTrainingTacticsTests(unittest.TestCase):
    def test_link_only_exposure_excludes_virus_threats(self):
        game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                    Player('classic', None, 'blue', 'llllvvvv'))
        for row in game.board.squares:
            for square in row:
                square.piece = None
        game.board.squares[5][4].piece = Virus('yellow')
        game.board.squares[4][4].piece = Virus('blue')
        view = game.observe('yellow')
        self.assertEqual(_side_capture_risk(
            view, 'yellow', 'yellow', link_only=True), 0)
        game.board.squares[5][4].piece = Link('yellow')
        view = game.observe('yellow')
        self.assertGreater(_side_capture_risk(
            view, 'yellow', 'yellow', link_only=True), 0)

    def test_random_rescue_starts_move_threatened_link_across_board(self):
        positions = set()
        for seed in range(12):
            game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                        Player('classic', None, 'blue', 'llllvvvv'))
            prepare_tactical_start(
                game, 'yellow', 'rescue', rng=np.random.default_rng(seed))
            checked = [(square.row, square.col)
                       for row in game.board.squares for square in row
                       if square.piece is not None
                       and square.piece.color == 'yellow'
                       and square.piece.checked]
            self.assertEqual(len(checked), 1)
            self.assertIsNone(game.winner())
            positions.add(checked[0])
        self.assertGreater(len(positions), 4)

    def test_exposure_cost_distinguishes_rescue_from_hanging_link(self):
        def one_step(kind):
            env = RaiNetDuelEnv(
                opponent='recursion', compact_actions=True,
                shaping=0, step_reward=0, decision_cost=0,
                no_effect_penalty=0, reversal_penalty=0,
                cycle_penalty=0, exposure_cost=0.2)
            env._forced_agent_color = 'yellow'
            env.reset(seed=1)
            env._core.game = Game(
                Player('classic', None, 'yellow', 'vvvvllll'),
                Player('classic', None, 'blue', 'llllvvvv'))
            prepare_tactical_start(env._core.game, 'yellow', 'rescue')
            checked = next((square.row, square.col)
                           for row in env._core.game.board.squares
                           for square in row
                           if square.piece is not None
                           and square.piece.color == 'yellow'
                           and square.piece.checked)
            action = (('lb', checked) if kind == 'lb' else
                      ('404', (8, 0), checked, True))
            env._opponent_step = lambda: None
            index = CompactActionCodec.encode(
                action, env._core.game, 'yellow')
            _, reward, _, _, info = env.step(index)
            env.close()
            return reward, info

        hanging_reward, hanging = one_step('lb')
        rescue_reward, rescue = one_step('404')
        self.assertTrue(hanging['link_exposure_present'])
        self.assertGreater(hanging['link_exposure_after'], 0)
        self.assertTrue(rescue['link_exposure_reduced'])
        self.assertLess(rescue['link_exposure_after'],
                        hanging['link_exposure_after'])
        self.assertGreater(rescue_reward, hanging_reward)

    def test_tactical_starts_support_every_legal_skill_selection(self):
        # A modern player may pick any five of the seven skills. A tactical
        # start must not assume that LB or VC is among them.
        from modules.core.rules import MODERN, MODERN_SKILLS
        from itertools import combinations

        scenarios = ('entry', 'rescue', 'capture', 'known_capture', 'defense')
        for selected in combinations(MODERN_SKILLS, MODERN.selected_count):
            if 'vc' in selected and 'lb' in selected:
                continue
            with self.subTest(skills=selected):
                for scenario in scenarios:
                    game = Game(
                        Player('modern', None, 'yellow', 'llllvvvv', selected),
                        Player('modern', None, 'blue', 'llllvvvv', selected),
                    )
                    prepare_tactical_start(game, 'yellow', scenario)
                    self.assertIsNone(game.winner())


if __name__ == '__main__':
    unittest.main()

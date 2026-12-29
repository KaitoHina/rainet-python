import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from ai.BattleArray import battleArraies
from ai.rl_player import TrainedPlayer
from modules.core.game import Game
from modules.core.move import Move
from modules.core.player import Player
from modules.core.piece import Virus
from modules.rl.action_codec import ModernActionCodec
from modules.rl.modern_env import ModernDuelEnv
from modules.rl.tactical_starts import prepare_tactical_start
from modules.skills.rabbit_virus import RabbitTrap


class FirstLegalModel:
  action_space = SimpleNamespace(n=ModernActionCodec.size)
  rainet_selected_skills = ('lb', 'fw', 'rv', 'za', 'sb')

  def predict(self, observation, *, action_masks, deterministic):
    return int(np.flatnonzero(action_masks)[0]), None


class ModernRLTests(unittest.TestCase):
  def test_modern_training_exposes_a_defendable_server_lane(self):
    env = ModernDuelEnv(tactical_starts=1)
    try:
      for seed in range(20):
        _, info = env.reset(seed=seed)
        if info['tactical_start'] == 'defense':
          break
      else:
        self.fail('No defensive tactical start was sampled')
      gate_row = 8 if env.agent_color == 'yellow' else 1
      action = ('move', (gate_row, 2), (gate_row, 3))
      index = ModernActionCodec.encode(action, env.game, env.agent_color)
      self.assertTrue(env.action_masks()[index])
      before = env._score()
      self.assertTrue(env._apply(action))
      self.assertGreater(env._score(), before)
    finally:
      env.close()

  def test_model_rejects_incompatible_rules_and_skills(self):
    with self.assertRaisesRegex(ValueError, 'modern rules.*classic rules'):
      TrainedPlayer('classic', 'RL Agent', 'blue', 'vvvvllll', model=FirstLegalModel())
    classic_model = SimpleNamespace(action_space=SimpleNamespace(n=248))
    with self.assertRaisesRegex(ValueError, 'classic rules.*modern rules'):
      TrainedPlayer('modern', 'RL Agent', 'blue', 'vvvvllll', model=classic_model)
    with self.assertRaisesRegex(ValueError, 'skill selection'):
      TrainedPlayer('modern', 'RL Agent', 'blue', 'vvvvllll',
                    ('lb', 'fw', 'sb', 'za', '404'), model=FirstLegalModel())

  def test_tactical_starts_support_every_legal_skill_selection(self):
    # A modern player may pick any five of the seven skills. A tactical start
    # must not assume that LB or VC is among them.
    from itertools import combinations
    from modules.core.rules import MODERN, MODERN_SKILLS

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

  def test_locked_virus_keeps_zero_day_action_available(self):
    env = ModernDuelEnv()
    env.reset(seed=7)
    env.game = Game(
      Player('modern', None, 'yellow', 'llllvvvv'),
      Player('modern', None, 'blue', 'vvvvllll'))
    env.agent_color = 'yellow'
    for row in env.game.board.squares:
      for square in row:
        if square.has_ally_piece('yellow'):
          square.piece = None
    locked = Virus('yellow', sb=True, sb_captured=True)
    env.game.board.squares[8][0].piece = locked
    env.game.board.squares[6][0].piece = Virus('blue')

    self.assertEqual(env.game.legal_moves(), [])
    self.assertIsNone(env.game.winner())
    action = ('za', (8, 0), (6, 0))
    index = ModernActionCodec.encode(action, env.game, 'yellow')
    self.assertTrue(env.action_masks()[index])
    self.assertEqual(ModernActionCodec.decode(index, env.game, 'yellow'), action)
    self.assertTrue(env._apply(action))
    self.assertIs(env.game.board.squares[6][0].piece, locked)
    env.close()

  def test_zero_day_mask_only_offers_automatic_destination(self):
    env = ModernDuelEnv()
    env.reset(seed=13)
    env.game = Game(
      Player('modern', None, 'yellow', 'llllvvvv'),
      Player('modern', None, 'blue', 'vvvvllll'))
    env.agent_color = 'yellow'
    start = (8, 0)
    enabled = [
      end for end in ((7, 0), (6, 0), (5, 0))
      if env.action_masks()[ModernActionCodec.encode(
        ('za', start, end), env.game, 'yellow')]
    ]
    self.assertEqual(enabled, [(5, 0)])
    env.close()

  def test_codec_round_trips_every_legal_modern_action(self):
    env = ModernDuelEnv(selected_skills=('lb', 'fw', 'rv', 'za', 'sb'))
    env.reset(seed=11)
    for color in ('yellow', 'blue'):
      env.game.player = env.game.Yellow if color == 'yellow' else env.game.Blue
      env.game.enemy = env.game.Blue if color == 'yellow' else env.game.Yellow
      for index in np.flatnonzero(env._action_mask(color)):
        action = ModernActionCodec.decode(int(index), env.game, color)
        self.assertEqual(ModernActionCodec.encode(
          action, env.game, color), index)
    env.close()

  def test_hidden_rabbit_does_not_change_enemy_mask_or_observation(self):
    env = ModernDuelEnv(selected_skills=('lb', 'fw', 'rv', 'za', 'sb'))
    game = Game(
      Player('modern', None, 'yellow', 'llllvvvv', selected_skills=env.selected_skills),
      Player('modern', None, 'blue', 'vvvvllll', selected_skills=env.selected_skills))
    board = game.board
    board.squares[8][0].piece = board.squares[1][0].piece
    board.squares[1][0].piece = None
    board.squares[8][0].piece.lb = True
    board.squares[7][0].piece = None
    game.next_player()
    env.game = game
    env.agent_color = 'blue'
    before_observation = env._observation('blue')
    before_mask = env.action_masks()
    board.squares[7][0].rv = RabbitTrap('yellow')
    np.testing.assert_array_equal(env._observation('blue'), before_observation)
    np.testing.assert_array_equal(env.action_masks(), before_mask)
    self.assertIn(Move((8, 0), (6, 0)), game.legal_moves())
    self.assertTrue(game.apply_move(Move((8, 0), (6, 0))))
    self.assertEqual(game.gamelog[2], Move((8, 0), (7, 0)))
    env.close()

  def test_trained_player_uses_random_default_and_preserves_explicit_formation(self):
    expected = random.Random(29).choice(battleArraies)
    with patch('ai.rl_player.random_formation', return_value=expected) as pick:
      player = TrainedPlayer(None, 'RL Agent', 'blue', model=FirstLegalModel())
    try:
      pick.assert_called_once_with()
      self.assertEqual(player.pieceInit, expected)
      self.assertEqual(tuple(player.skills), FirstLegalModel.rainet_selected_skills)
      initial_env = player._env
      player.reset()
      initial_env.close()
      self.assertEqual(player.pieceInit, expected)
    finally:
      player.close()

    with patch('ai.rl_player.random_formation') as pick:
      fixed = TrainedPlayer(None, 'RL Agent', 'blue', 'vvvvllll',
                            model=FirstLegalModel())
    try:
      pick.assert_not_called()
      self.assertEqual(fixed.pieceInit, 'vvvvllll')
    finally:
      fixed.close()

  def test_trained_player_opening_keeps_model_skill_selection(self):
    player = TrainedPlayer(None, 'RL Agent', 'blue', 'vvvvllll',
                           model=FirstLegalModel())
    try:
      pieces, skills = player.choose_opening(rng=random.Random(11))
      self.assertEqual(pieces.count('l'), 4)
      self.assertEqual(pieces.count('v'), 4)
      self.assertEqual(skills, FirstLegalModel.rainet_selected_skills)
      self.assertEqual(tuple(player.skills), skills)
    finally:
      player.close()

  def test_trained_player_uses_modern_selection(self):
    player = TrainedPlayer(None, 'RL Agent', 'blue', 'vvvvllll', model=FirstLegalModel())
    self.assertEqual(player.ruleset.name, 'modern')
    self.assertEqual(player.selected_skills, FirstLegalModel.rainet_selected_skills)
    game = Game(
      Player('modern', None, 'yellow', 'llllvvvv', selected_skills=player.selected_skills), player)
    game.next_player()
    decision = player.decision(game)
    self.assertTrue(decision['move'] is not None or
                    decision['skill'] is not None)
    player.close()

  def test_modern_duel_env_supports_recursion_and_random_opponents(self):
    for opponent in ('recursion', 'random'):
      with self.subTest(opponent=opponent):
        env = ModernDuelEnv(
          selected_skills=('lb', 'fw', 'sb', 'za', '404'),
          opponent=opponent, recursion_depth=1, max_steps=6,
        )
        try:
          obs, info = env.reset(seed=5)
          self.assertEqual(obs.shape, env.observation_space.shape)
          self.assertEqual(info['opponent'], opponent)
          action = int(np.flatnonzero(env.action_masks())[0])
          next_obs, _, _, _, step_info = env.step(action)
          self.assertEqual(next_obs.shape, env.observation_space.shape)
          self.assertEqual(step_info['opponent'], opponent)
        finally:
          env.close()

  def test_evaluate_rl_dispatches_modern_models_to_evaluate_modern(self):
    import contextlib
    import io
    import sys
    from tools import evaluate_rl

    model = FirstLegalModel()
    player = TrainedPlayer(None, 'RL Agent', 'yellow', 'vvvvllll', model=model)
    argv = ['evaluate_rl.py', 'dummy.zip', '--opponent', 'recursion',
            '--recursion-depth', '1', '--episodes', '1',
            '--tactical-episodes', '1']
    stdout = io.StringIO()
    with patch.object(sys, 'argv', argv), \
         patch.object(evaluate_rl.TrainedPlayer, 'load', return_value=player), \
         contextlib.redirect_stdout(stdout):
      evaluate_rl.main()
    output = stdout.getvalue()
    self.assertIn('正常開局：', output)
    self.assertIn('戰術局面：', output)
    self.assertIn('首手：', output)


if __name__ == '__main__':
  unittest.main()

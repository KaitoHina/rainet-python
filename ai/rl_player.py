"""Adapter that lets a trained MaskablePPO model play in the pygame UI."""

from __future__ import annotations

from pathlib import Path

from modules.core.move import Move
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from .BattleArray import random_formation
from .opening import choose_ai_opening
from modules.rl.action_codec import CompactActionCodec, ModernActionCodec
from modules.rl.action_features import (
  ACTION_CONTEXT_SIZE,
  LB_ACTION_CONTEXT_SIZE,
  LEGACY_MOVE_ACTION_CONTEXT_SIZE,
  MOVE_ACTION_CONTEXT_SIZE,
  SKILL_ACTION_CONTEXT_SIZE,
)
from modules.rl.environment import RaiNetEnv
from modules.rl.gym_env import RaiNetDuelEnv


class TrainedPlayer(Player):
  """Use a saved MaskablePPO policy for one side of an existing Game.

  The UI still applies returned moves and skills through ``Game``. The policy
  was trained with the opponent's move between decisions, so this adapter
  replays that reply on an isolated training environment to construct the
  model's next observation.
  """

  def __init__(self, ruleset, name, color, pieceInit=None,
               selected_skills=None, *, model):
    action_count = getattr(getattr(model, 'action_space', None), 'n', None)
    modern = action_count == ModernActionCodec.size
    ruleset = resolve_ruleset(ruleset or ('modern' if modern else 'classic'))
    if modern != (ruleset.name == 'modern'):
      model_ruleset = 'modern' if modern else 'classic'
      raise ValueError(
        f'Model uses {model_ruleset} rules, but the game uses '
        f'{ruleset.name} rules')
    model_skills = getattr(model, 'rainet_selected_skills', None)
    selected_skills = (selected_skills if selected_skills is not None else
                       model_skills)
    super().__init__(ruleset, name, color,
                     random_formation() if pieceInit is None else pieceInit,
                     selected_skills)
    if modern and model_skills is not None and tuple(model_skills) != self.selected_skills:
      raise ValueError('Model skill selection does not match the game')
    self.isHuman = False
    self.model = model
    if modern:
      raise ValueError('Modern PPO models require the modern-rl branch')
    compact_actions = (
      getattr(getattr(model, 'action_space', None), 'n', None)
      == CompactActionCodec.size
    )
    history_features = RaiNetDuelEnv._HISTORY_FEATURES
    extra_features = model.observation_space.shape[0] - RaiNetEnv._OBSERVATION_SIZE
    context_extra = extra_features - ACTION_CONTEXT_SIZE
    skill_context = (
      context_extra >= SKILL_ACTION_CONTEXT_SIZE + LB_ACTION_CONTEXT_SIZE
      + MOVE_ACTION_CONTEXT_SIZE and
      (context_extra - SKILL_ACTION_CONTEXT_SIZE - LB_ACTION_CONTEXT_SIZE
       - MOVE_ACTION_CONTEXT_SIZE) % history_features == 0
    )
    if skill_context:
      context_extra -= SKILL_ACTION_CONTEXT_SIZE
    lb_context = (
      context_extra >= LB_ACTION_CONTEXT_SIZE + MOVE_ACTION_CONTEXT_SIZE and
      (context_extra - LB_ACTION_CONTEXT_SIZE - MOVE_ACTION_CONTEXT_SIZE)
      % history_features == 0
    )
    current_move_context = (
      context_extra >= MOVE_ACTION_CONTEXT_SIZE and
      (context_extra - MOVE_ACTION_CONTEXT_SIZE) % history_features == 0
    )
    legacy_move_context = (
      context_extra >= LEGACY_MOVE_ACTION_CONTEXT_SIZE and
      (context_extra - LEGACY_MOVE_ACTION_CONTEXT_SIZE)
      % history_features == 0
    )
    move_context = lb_context or current_move_context or legacy_move_context
    action_context = (
      skill_context or lb_context or current_move_context
      or legacy_move_context or (
      extra_features >= ACTION_CONTEXT_SIZE + MOVE_ACTION_CONTEXT_SIZE and
      (extra_features - ACTION_CONTEXT_SIZE - MOVE_ACTION_CONTEXT_SIZE)
      % history_features == 0
      )
      or (
        extra_features >= ACTION_CONTEXT_SIZE and
        (extra_features - ACTION_CONTEXT_SIZE) % history_features == 0
      )
    )
    history_extra = (
      context_extra
      - (LB_ACTION_CONTEXT_SIZE if lb_context else 0)
      - (MOVE_ACTION_CONTEXT_SIZE if current_move_context or lb_context
         else LEGACY_MOVE_ACTION_CONTEXT_SIZE if legacy_move_context else 0)
      if action_context else extra_features
    )
    if history_extra < 0 or history_extra % history_features:
      raise ValueError('The model observation size is incompatible with RaiNet')
    self._env = RaiNetDuelEnv(
      opponent='recursion', compact_actions=compact_actions,
      history_length=history_extra // history_features,
      action_context=action_context,
      move_context=move_context,
      lb_context=lb_context,
      skill_context=skill_context,
      legacy_move_context=(legacy_move_context and not current_move_context
                           and not lb_context),
    )
    self._env.agent_color = color
    self._env._core.control_color = color
    self._env._core.game = None

  def choose_opening(self, *, choose_skills=True, rng=None):
    """Choose a legal formation while keeping the model's skill set fixed."""
    # TODO: Add a pregame action and training phase so PPO can select formations.
    return choose_ai_opening(self, choose_skills=False, rng=rng)

  def reset(self):
    previous_env = getattr(self, '_env', None)
    if previous_env is not None:
      previous_env.close()
    self.__init__(self.ruleset, self.name, self.color, self.pieceInit,
                  self.selected_skills, model=self.model)
  @classmethod
  def load(cls, ruleset, name, color, pieceInit=None, selected_skills=None, *,
           model_path, device='auto'):
    try:
      from sb3_contrib import MaskablePPO
    except ImportError as error:
      raise ImportError('Loading this player requires sb3-contrib') from error
    model_path = Path(model_path)
    if model_path.suffix.lower() != '.zip':
      model_path = Path(f'{model_path}.zip')
    if not model_path.is_file():
      raise FileNotFoundError(
        f'RL model not found: {model_path}. Check the path and .zip filename.'
      )
    model = MaskablePPO.load(model_path, device=device)
    return cls(ruleset, name, color, pieceInit, selected_skills, model=model)

  def decision(self, game):
    if game.player.color != self.color:
      return {'move': None, 'skill': None}

    if self.ruleset.name == 'modern':
      self._env.game = game.observe(self.color)
      self._env.agent_color = self.color
      action, _ = self.model.predict(
        self._env._observation(self.color),
        action_masks=self._env.action_masks(), deterministic=True)
      encoded = ModernActionCodec.decode(
        int(action), self._env.game, self.color)
      return self._decision_from_action(encoded)

    self._env.agent_color = self.color
    self._env._core.control_color = self.color
    self._env._core.game = game.observe(self.color)
    self._env._core._terminated = False
    self._env._core._truncated = False
    self._env._core._steps = 0
    # observe() clears undo snapshots, including game.gamelog. The live game
    # action log contains only public Move coordinates and skill names.
    self._env._public_history = game.gamelog
    observation = self._env._observation()

    action, _ = self.model.predict(
      observation, action_masks=self._env.action_masks(), deterministic=True
    )
    index = int(action)
    encoded = self._env.game_action(index)
    return self._decision_from_action(encoded)

  @staticmethod
  def _decision_from_action(encoded):
    if encoded[0] == 'move':
      move = Move(encoded[1], encoded[2])
      return {'move': move, 'skill': None}
    if encoded[0] == '404':
      return {'move': None, 'skill': [
        '404', encoded[1], encoded[2], encoded[3]
      ]}
    if encoded[0] == 'za':
      return {'move': None, 'skill': ['za', encoded[1], encoded[2]]}
    return {'move': None, 'skill': [
      encoded[0], encoded[1]
    ]}

  def close(self):
    self._env.close()

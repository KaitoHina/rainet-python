"""Adapter that lets a trained modern MaskablePPO model play in the pygame UI."""

from __future__ import annotations

from pathlib import Path

from modules.core.move import Move
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from .BattleArray import random_formation
from .opening import choose_ai_opening
from modules.rl.action_codec import ModernActionCodec
from modules.rl.modern_env import ModernDuelEnv


class TrainedPlayer(Player):
  """Use a saved modern MaskablePPO policy for one side of an existing Game."""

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
    if not modern:
      raise ValueError('Classic PPO models require the classic-rl branch')
    model_skills = getattr(model, 'rainet_selected_skills', None)
    selected_skills = (selected_skills if selected_skills is not None else
                       model_skills)
    super().__init__(ruleset, name, color,
                     random_formation() if pieceInit is None else pieceInit,
                     selected_skills)
    if model_skills is not None and tuple(model_skills) != self.selected_skills:
      raise ValueError('Model skill selection does not match the game')
    self.isHuman = False
    self.model = model
    self._env = ModernDuelEnv(selected_skills=self.selected_skills)

  def choose_opening(self, *, choose_skills=True, rng=None):
    """Choose a legal formation while keeping the model's skill set fixed."""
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

    self._env.game = game.observe(self.color)
    self._env.agent_color = self.color
    action, _ = self.model.predict(
      self._env._observation(self.color),
      action_masks=self._env.action_masks(), deterministic=True)
    encoded = ModernActionCodec.decode(
      int(action), self._env.game, self.color)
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

"""Available PvP/PvE opponents and saved model discovery."""

from importlib.util import find_spec
from pathlib import Path

from modules.core.player import Player
from .randomAI import RamdomMove
from .recursion import Recursion


MODELS_DIR = Path(__file__).resolve().parent / 'models'


def available_models():
  """Only offer PPO when its player adapter and model files are present."""
  if find_spec('ai.rl_player') is None:
    return ()
  return tuple(sorted(MODELS_DIR.glob('*.zip')))


def make_opponent(ruleset, kind, *, depth=4, selected_skills=None,
                  model_path=None):
  """Construct one blue player without exposing AI classes to the UI."""
  if kind == 'human':
    return Player(ruleset, 'Blue', 'blue', selected_skills=selected_skills)
  if kind == 'random':
    return RamdomMove(ruleset, 'Random', 'blue', selected_skills=selected_skills)
  if kind == 'recursion':
    return Recursion(ruleset, 'Recursion', 'blue',
                     selected_skills=selected_skills, depth=depth)
  if kind == 'model' and model_path is not None:
    from .rl_player import TrainedPlayer
    return TrainedPlayer.load(ruleset, 'RL Agent', 'blue',
                              selected_skills=selected_skills,
                              model_path=model_path)
  raise ValueError(f'Unknown opponent: {kind}')

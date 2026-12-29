"""Available PvP/PvE opponents and saved model discovery."""

from importlib.util import find_spec
from pathlib import Path

from modules.core.player import Player
from .randomAI import RamdomMove
from .recursion import Recursion


MODELS_DIR = Path(__file__).resolve().parent / 'models'
OPPONENT_NAMES = {
  'en': {'random': 'Okabe', 'recursion': 'Daru', 'model': 'Faris'},
  'cht': {'random': '鳳凰院凶真', 'recursion': '超級嗨客', 'model': '菲利斯喵喵'},
  'chs': {'random': '鳳凰院凶真', 'recursion': '超級嗨客', 'model': '菲利斯喵喵'},
}


def opponent_name(kind, language='en'):
  """AI opponent's player name for the active UI language."""
  return OPPONENT_NAMES.get(language, OPPONENT_NAMES['en']).get(kind)


def available_models():
  """Only offer PPO when its player adapter and model files are present."""
  if find_spec('ai.rl_player') is None:
    return ()
  return tuple(sorted(MODELS_DIR.glob('*.zip')))


def make_opponent(ruleset, kind, *, color='blue', depth=4, selected_skills=None,
                  model_path=None, skill_scope='all', language='en'):
  """Construct the selected opponent on either side of the board."""
  if kind == 'human':
    return Player(ruleset, color.title(), color,
                  selected_skills=selected_skills)
  name = opponent_name(kind, language)
  if kind == 'random':
    return RamdomMove(ruleset, name, color,
                      selected_skills=selected_skills)
  if kind == 'recursion':
    return Recursion(ruleset, name, color,
                     selected_skills=selected_skills, depth=depth,
                     skill_scope=skill_scope)
  if kind == 'model' and model_path is not None:
    from .rl_player import TrainedPlayer
    player = TrainedPlayer.load(ruleset, name, color,
                                selected_skills=selected_skills,
                                model_path=model_path)
    player.model_path = Path(model_path)
    return player
  raise ValueError(f'Unknown opponent: {kind}')

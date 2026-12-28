"""Launch matches from the shared opening and opponent menu."""

from importlib.util import find_spec
from pathlib import Path

import pygame as py

from modules.AI.randomAI import RamdomMove
from modules.AI.recursion import Recursion
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from .main import Main
from .setup import choose_human_opening, choose_match_opening, wait_for_player


MODELS_DIR = Path(__file__).resolve().parents[2] / 'ai' / 'models'


def available_models():
  if find_spec('modules.AI.rl_player') is None:
    return ()
  return tuple(sorted(MODELS_DIR.glob('*.zip')))


def make_opponent(ruleset, kind, *, depth=4, selected_skills=None,
                  model_path=None):
  if kind == 'human':
    return Player(ruleset, 'Blue', 'blue', selected_skills=selected_skills)
  if kind == 'random':
    return RamdomMove(ruleset, 'Random', 'blue', selected_skills=selected_skills)
  if kind == 'recursion':
    return Recursion(ruleset, 'Recursion', 'blue',
                     selected_skills=selected_skills, depth=depth)
  if kind == 'model' and model_path is not None:
    from modules.AI.rl_player import TrainedPlayer
    return TrainedPlayer.load(ruleset, 'RL Agent', 'blue',
                              selected_skills=selected_skills,
                              model_path=model_path)
  raise ValueError(f'Unknown opponent: {kind}')


def run_menu(ruleset='modern', *, initial_opponent='recursion', depth=4,
             selected_skills=None, model_path=None):
  """Keep returning to opening setup after Q, with a new game each time."""
  ruleset = resolve_ruleset(ruleset)
  py.init()
  screen = py.display.set_mode((750, 960), py.RESIZABLE)
  py.display.set_caption('Rai-Net')
  clock = py.time.Clock()
  preferred_opponent = initial_opponent
  error = None
  while True:
    screen = py.display.get_surface()
    models = available_models()
    if model_path is not None:
      models = (Path(model_path),) + tuple(
        path for path in models if path != Path(model_path))
    options = ('human', 'random', 'recursion')
    if models:
      options += ('model',)
    yellow = Player(ruleset, 'Yellow', 'yellow', selected_skills=selected_skills)
    pieces, skills, kind, selected_model = choose_match_opening(
      screen, yellow, clock, initial_skills=selected_skills,
      opponents=options, initial_opponent=preferred_opponent,
      model_paths=models, error=error)
    error = None
    yellow.configure_opening(pieces, skills)
    try:
      blue = make_opponent(
        ruleset, kind, depth=depth,
        selected_skills=selected_skills if selected_skills is not None else None,
        model_path=selected_model)
    except (ImportError, FileNotFoundError, ValueError) as exc:
      error = str(exc)[:76]
      continue
    if blue.isHuman:
      wait_for_player(screen, blue, clock)
      pieces, skills = choose_human_opening(
        screen, blue, clock, initial_skills=selected_skills)
      blue.configure_opening(pieces, skills)
    else:
      blue.choose_opening(choose_skills=selected_skills is None)
    preferred_opponent = kind
    Main(yellow, blue, view='yellow').Gback()

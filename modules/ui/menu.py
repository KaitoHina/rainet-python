"""Launch matches from the shared opening and opponent menu."""

from pathlib import Path

import pygame as py

from ai.catalog import available_models, make_opponent
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from .main import Main
from .setup import choose_human_opening, choose_match_opening, wait_for_player


def run_menu(ruleset='modern', *, initial_opponent='recursion', depth=4,
             selected_skills=None, model_path=None):
  """Keep returning to opening setup after Q, with a new game each time."""
  ruleset = resolve_ruleset(ruleset)
  py.init()
  screen = py.display.set_mode((750, 960), py.RESIZABLE)
  py.display.set_caption('Rai-Net')
  clock = py.time.Clock()
  preferred_opponent = initial_opponent
  preferred_depth = depth
  preferred_model = Path(model_path) if model_path is not None else None
  error = None
  while True:
    screen = py.display.get_surface()
    models = available_models()
    if preferred_model is not None:
      models = (preferred_model,) + tuple(
        path for path in models if path != preferred_model)
    options = ('human', 'random', 'recursion')
    if models:
      options += ('model',)
    yellow = Player(ruleset, 'Yellow', 'yellow', selected_skills=selected_skills)
    pieces, skills, kind, setting = choose_match_opening(
      screen, yellow, clock, initial_skills=selected_skills,
      opponents=options, initial_opponent=preferred_opponent,
      initial_depth=preferred_depth, model_paths=models, error=error)
    error = None
    yellow.configure_opening(pieces, skills)
    preferred_opponent = kind
    if kind == 'recursion':
      preferred_depth = setting
    elif kind == 'model':
      preferred_model = setting
    try:
      blue = make_opponent(
        ruleset, kind, depth=preferred_depth,
        selected_skills=selected_skills if selected_skills is not None else None,
        model_path=preferred_model if kind == 'model' else None)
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
    Main(yellow, blue, view='yellow').Gback()

"""Launch matches from the shared opening and opponent menu."""

from pathlib import Path
import random

import pygame as py

from ai.catalog import available_models, make_opponent
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from .main import Main
from .preferences import load_profile, load_settings
from .opening.setup import choose_human_opening, choose_match_opening, wait_for_player
from .viewport import canvas


def _compatible_skills(ruleset, selected_skills):
  """A command line skill preset only applies to its matching rule mode."""
  if selected_skills is None:
    return None
  try:
    return ruleset.select_skills(selected_skills)
  except ValueError:
    return None


def run_menu(ruleset='modern', *, initial_opponent='recursion', depth=None,
             selected_skills=None, model_path=None, language=None,
             skill_scope=None):
  """Keep returning to opening setup after Q, with a new game each time."""
  ruleset = resolve_ruleset(ruleset)
  py.init()
  screen = canvas()
  py.display.set_caption('RaiNet AccessBattlers')
  clock = py.time.Clock()
  preferred_opponent = initial_opponent
  settings = load_settings()
  profile = load_profile()
  if language is not None:
    settings.language = language
  if skill_scope is not None:
    settings.skill_scope = skill_scope
  preferred_depth = depth if depth is not None else settings.recursion_depth
  preferred_model = Path(model_path) if model_path is not None else None
  preferred_name = profile.name or 'Yellow'
  preferred_color = 'yellow'
  error = None
  while True:
    preset_skills = _compatible_skills(ruleset, selected_skills)
    models = available_models()
    if preferred_model is not None:
      models = (preferred_model,) + tuple(
        path for path in models if path != preferred_model)
    options = ('human', 'random', 'recursion')
    if models:
      options += ('model',)
    yellow = Player(ruleset, preferred_name, 'yellow', selected_skills=preset_skills)
    saved_depth_before = settings.recursion_depth
    pieces, skills, kind, setting, ruleset, color_choice = choose_match_opening(
      screen, yellow, clock, initial_skills=preset_skills,
      opponents=options, initial_opponent=preferred_opponent,
      initial_depth=preferred_depth, model_paths=models,
      initial_color=preferred_color, error=error, settings=settings,
      profile=profile)
    error = None
    preset_skills = _compatible_skills(ruleset, selected_skills)
    preferred_name = yellow.name
    preferred_color = color_choice
    random_pvp = kind == 'human' and color_choice == 'random'
    human_color = 'yellow' if random_pvp else color_choice
    if color_choice == 'random' and not random_pvp:
      human_color = random.choice(('yellow', 'blue'))
    opponent_color = 'blue' if human_color == 'yellow' else 'yellow'
    human = Player(ruleset, preferred_name, human_color,
                   selected_skills=preset_skills)
    human.configure_opening(pieces, skills)
    preferred_opponent = kind
    if kind == 'recursion':
      preferred_depth = setting
    else:
      if settings.recursion_depth != saved_depth_before:
        preferred_depth = settings.recursion_depth
      if kind == 'model':
        preferred_model = setting
    try:
      opponent = make_opponent(
        ruleset, kind, color=opponent_color, depth=preferred_depth,
        selected_skills=preset_skills,
        model_path=preferred_model if kind == 'model' else None,
        skill_scope=settings.skill_scope, language=settings.language)
    except (ImportError, FileNotFoundError, ValueError) as exc:
      error = str(exc)[:76]
      continue
    if opponent.isHuman:
      if random_pvp:
        opponent.name = 'Player2'
      wait_for_player(screen, opponent, clock, settings=settings)
      opening = choose_human_opening(
        screen, opponent, clock, initial_skills=preset_skills,
        random_side=random_pvp, settings=settings)
      if opening is None:
        continue
      pieces, skills = opening
      opponent.configure_opening(pieces, skills)
      if random_pvp:
        # Both players finish their hidden openings before either side is drawn.
        human_color = random.choice(('yellow', 'blue'))
        opponent_color = 'blue' if human_color == 'yellow' else 'yellow'
        human = Player(ruleset, human.name, human_color,
                       human.pieceInit, human.selected_skills)
        opponent = Player(ruleset, opponent.name, opponent_color,
                          opponent.pieceInit, opponent.selected_skills)
    else:
      opponent.choose_opening(choose_skills=preset_skills is None)
    yellow, blue = ((human, opponent) if human_color == 'yellow' else
                    (opponent, human))
    Main(yellow, blue, view=human_color, settings=settings).Gback()

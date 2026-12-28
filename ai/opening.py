"""Opening choices made by automated players before a new match."""

import random

from .BattleArray import random_formation


def choose_ai_opening(player, *, choose_skills=True, rng=None,
                      required_skills=()):
  """Pick a legal formation and, unless fixed, a legal skill set."""
  rng = rng or random
  pieces = random_formation(rng)
  skills = player.selected_skills
  if choose_skills and player.ruleset.name == 'modern':
    choices = tuple(skill for skill in player.ruleset.available_skills
                    if skill not in required_skills)
    skills = (*required_skills,
              *rng.sample(choices,
                          player.ruleset.selected_count - len(required_skills)))
  player.configure_opening(pieces, skills)
  return player.pieceInit, player.selected_skills

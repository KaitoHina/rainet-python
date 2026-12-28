"""Opening choices made by automated players before a new match."""

import random

from .BattleArray import random_formation


def choose_ai_opening(player, *, choose_skills=True, rng=None):
  """Pick a legal formation and, unless fixed, a legal skill set."""
  rng = rng or random
  pieces = random_formation(rng)
  skills = player.selected_skills
  if choose_skills and player.ruleset.name == 'modern':
    skills = tuple(rng.sample(player.ruleset.available_skills,
                              player.ruleset.selected_count))
  player.configure_opening(pieces, skills)
  return player.pieceInit, player.selected_skills

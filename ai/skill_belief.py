"""Public posterior over the opponent's selected skill set.

Only public information is used: the ruleset's available skills and selected
count, plus the skills the opponent has revealed or is assumed to have along
a simulated branch.  Classic selects all four of its skills, so the posterior
collapses to one certain set.  Modern selects five of seven, so every
consistent set is equally likely until a skill is revealed.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations

from modules.core.rules import RULESETS
from modules.skills import (FirewallSkill, LineBoost, RabbitVirus, SandBox,
                            Skill404, VirusCheck, ZeroDayAttack)


SKILL_FACTORIES = {
  'lb': LineBoost,
  'fw': FirewallSkill,
  'vc': VirusCheck,
  '404': Skill404,
  'rv': RabbitVirus,
  'za': ZeroDayAttack,
  'sb': SandBox,
}


def create_skill(name):
  """Return a fresh, unused skill object for ``name``."""
  factory = SKILL_FACTORIES.get(name)
  return None if factory is None else factory()


class SkillBelief:
  """Uniform posterior over skill sets consistent with known skills."""

  def __init__(self, ruleset, present=()):
    available = tuple(ruleset.available_skills)
    count = ruleset.selected_count
    known = frozenset(skill for skill in present if skill in available)
    pool = tuple(skill for skill in available if skill not in known)
    missing = max(0, count - len(known))
    if missing == 0:
      hypotheses = ((1.0, known),)
    elif missing > len(pool):
      hypotheses = ((1.0, known | frozenset(pool)),)
    else:
      options = tuple(combinations(pool, missing))
      weight = 1.0 / len(options)
      hypotheses = tuple(
        (weight, known | frozenset(option)) for option in options)
    self.hypotheses = hypotheses
    self._pool = frozenset(pool)
    self._known = known
    self._marginal = {}
    for skill in pool:
      self._marginal[skill] = sum(
        probability for probability, hypothesis in hypotheses
        if skill in hypothesis)
    for skill in known:
      self._marginal[skill] = 1.0

  def probability(self, skill):
    """Marginal probability that the opponent selected ``skill``."""
    return self._marginal.get(skill, 0.0)

  def unknown(self):
    """Skills not yet revealed and not yet ruled out."""
    return tuple(sorted(
      skill for skill, probability in self._marginal.items()
      if 0.0 < probability < 1.0))

  def probability_all(self, skills):
    """Probability that the opponent selected every skill in ``skills``."""
    required = frozenset(skills)
    if not required:
      return 1.0
    if not required.issubset(self._pool | self._known):
      return 0.0
    return sum(
      probability for probability, hypothesis in self.hypotheses
      if required.issubset(hypothesis))

  def expected_max(self, base, per_skill):
    """Expected opponent best value over the posterior skill sets.

    ``base`` is the best value among actions available under every
    hypothesis (moves and known skills).  ``per_skill`` maps each unknown
    skill to the best value of the actions that require it.
    """
    total = 0.0
    for probability, hypothesis in self.hypotheses:
      best = base
      for skill, value in per_skill.items():
        if skill in hypothesis and value > best:
          best = value
      total += probability * best
    return total


@lru_cache(maxsize=256)
def skill_posterior(ruleset_name, present):
  """Cached posterior for ``present`` known skill names."""
  return SkillBelief(RULESETS[ruleset_name], present)

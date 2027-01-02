"""Public posterior over the opponent's selected skill set."""

import unittest

from ai.skill_belief import (SkillBelief, create_skill, skill_posterior)
from modules.core.rules import RULESETS


class SkillBeliefTests(unittest.TestCase):
  def test_modern_with_no_revealed_skill_has_21_uniform_hypotheses(self):
    belief = skill_posterior('modern', ())
    self.assertEqual(len(belief.hypotheses), 21)
    for probability, hypothesis in belief.hypotheses:
      self.assertAlmostEqual(probability, 1 / 21)
      self.assertEqual(len(hypothesis), 5)
    for skill in RULESETS['modern'].available_skills:
      self.assertAlmostEqual(belief.probability(skill), 5 / 7)
      self.assertTrue(0.0 < belief.probability(skill) < 1.0)
    self.assertEqual(belief.unknown(), tuple(sorted(belief.unknown())))
    self.assertEqual(set(belief.unknown()),
                     set(RULESETS['modern'].available_skills))

  def test_modern_with_revealed_skills_halves_the_pool(self):
    belief = skill_posterior('modern', ('fw', 'lb'))
    self.assertEqual(len(belief.hypotheses), 10)
    for skill in ('fw', 'lb'):
      self.assertEqual(belief.probability(skill), 1.0)
      self.assertNotIn(skill, belief.unknown())
    for skill in ('vc', '404', 'rv', 'za', 'sb'):
      self.assertAlmostEqual(belief.probability(skill), 3 / 5)
      self.assertIn(skill, belief.unknown())

  def test_five_revealed_skills_collapse_to_one_hypothesis(self):
    belief = skill_posterior('modern', ('lb', 'fw', 'vc', 'sb', '404'))
    self.assertEqual(len(belief.hypotheses), 1)
    self.assertEqual(belief.hypotheses[0][0], 1.0)
    self.assertEqual(belief.unknown(), ())
    for skill in ('rv', 'za'):
      self.assertEqual(belief.probability(skill), 0.0)
    for skill in ('lb', 'fw', 'vc', 'sb', '404'):
      self.assertEqual(belief.probability(skill), 1.0)

  def test_classic_selects_all_four_skills_certainly(self):
    belief = skill_posterior('classic', ())
    self.assertEqual(len(belief.hypotheses), 1)
    self.assertEqual(belief.hypotheses[0],
                     (1.0, frozenset(('lb', 'fw', 'vc', '404'))))
    self.assertEqual(belief.unknown(), ())
    self.assertEqual(belief.probability('lb'), 1.0)
    self.assertEqual(belief.probability('za'), 0.0)

  def test_unknown_names_are_ignored_and_duplicates_collapse(self):
    belief = SkillBelief(RULESETS['modern'], ('lb', 'lb', 'nope'))
    self.assertEqual(len(belief.hypotheses), 15)
    self.assertEqual(belief.probability('nope'), 0.0)

  def test_probability_all_joins_the_selected_set(self):
    belief = skill_posterior('modern', ('lb',))
    self.assertAlmostEqual(belief.probability_all(('lb', 'fw')), 10 / 15)
    self.assertAlmostEqual(
      belief.probability_all(('lb', 'fw', 'vc', 'sb', '404')), 1 / 15)
    self.assertAlmostEqual(belief.probability_all(('lb', 'za')), 2 / 3)
    self.assertEqual(belief.probability_all(()), 1.0)
    self.assertEqual(skill_posterior('classic', ()).probability_all(
      ('lb', 'fw', 'vc', '404')), 1.0)
    self.assertEqual(skill_posterior('classic', ()).probability_all(
      ('za',)), 0.0)

  def test_expected_max_weights_the_opponent_best_reply_per_hypothesis(self):
    belief = skill_posterior('modern', ('lb', 'fw', 'vc', 'sb'))
    unknown = belief.unknown()
    self.assertEqual(set(unknown), {'404', 'rv', 'za'})
    # Four revealed leaves one of {404, rv, za} in each of three hypotheses.
    for skill in ('404', 'rv', 'za'):
      self.assertAlmostEqual(belief.probability(skill), 1 / 3)
    per_skill = {'rv': 10.0, 'za': 4.0}
    expected = belief.expected_max(2.0, per_skill)
    # Hypotheses (p=1/3 each): {404}, {rv}, {za}.
    self.assertAlmostEqual(expected, (2.0 + 10.0 + 4.0) / 3)

  def test_expected_max_without_unknown_skills_returns_base(self):
    belief = skill_posterior('modern', ('lb', 'fw', 'vc', 'sb', '404'))
    self.assertEqual(belief.expected_max(-3.0, {}), -3.0)

  def test_expected_max_never_goes_below_base(self):
    belief = skill_posterior('modern', ())
    self.assertEqual(belief.expected_max(5.0, {'rv': 1.0, 'za': 2.0}), 5.0)

  def test_posterior_is_cached_per_ruleset_and_present_set(self):
    self.assertIs(skill_posterior('modern', ('lb',)),
                  skill_posterior('modern', ('lb',)))
    self.assertIsNot(skill_posterior('modern', ('lb',)),
                     skill_posterior('modern', ('fw',)))

  def test_create_skill_returns_fresh_unused_instances(self):
    first = create_skill('za')
    second = create_skill('za')
    self.assertIsNot(first, second)
    self.assertFalse(first.used)
    first.used = True
    self.assertFalse(second.used)
    self.assertIsNone(create_skill('nope'))


if __name__ == '__main__':
  unittest.main()

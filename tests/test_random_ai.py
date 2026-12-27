import unittest

from modules.AI.randomAI import RamdomMove
from modules.AI.selection import choose_piece
from modules.core.piece import Link, Virus


class RandomAIProbabilityTests(unittest.TestCase):
  def test_probability_setters_update_both_weights(self):
    ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll', virusProb=0)
    self.assertEqual((ai.virusProb, ai.linkProb), (0, 1))

    ai.setVirusProb(1)
    self.assertEqual((ai.virusProb, ai.linkProb), (1, 0))
    ai.setLinkProb(1)
    self.assertEqual((ai.virusProb, ai.linkProb), (0, 1))
    ai.setLinkProb(0.25)
    self.assertEqual((ai.virusProb, ai.linkProb), (0.75, 0.25))

  def test_invalid_probabilities_leave_existing_weights_unchanged(self):
    ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll', virusProb=0.3)
    for value in (-0.1, 1.1, float('nan')):
      with self.subTest(value=value):
        with self.assertRaises(ValueError):
          RamdomMove('classic', 'Random', 'yellow', 'vvvvllll', virusProb=value)
        for setter in (ai.setVirusProb, ai.setLinkProb):
          original = (ai.virusProb, ai.linkProb)
          with self.assertRaises(ValueError):
            setter(value)
          self.assertEqual((ai.virusProb, ai.linkProb), original)

  def test_sampling_uses_available_type_when_its_weight_is_zero(self):
    ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll')
    links = [Link('yellow'), Link('yellow')]
    viruses = [Virus('yellow'), Virus('yellow')]

    ai.setVirusProb(1)
    self.assertIn(ai.randomPiece(links, ai.virusProb, ai.linkProb), links)
    ai.setLinkProb(1)
    self.assertIn(ai.randomPiece(viruses, ai.virusProb, ai.linkProb), viruses)

    mixed = [links[0], viruses[0]]
    self.assertIs(choose_piece(mixed, 1, 0), viruses[0])
    self.assertIs(choose_piece(mixed, 0, 1), links[0])


if __name__ == '__main__':
  unittest.main()

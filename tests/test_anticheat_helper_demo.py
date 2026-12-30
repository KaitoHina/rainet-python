"""Demonstrate the generic anticheat helper on the existing AIs."""

import contextlib
import io
import random
import unittest

from ai.randomAI import RamdomMove
from ai.recursion import Recursion
from modules.core.piece import Link, Virus
from tests.anticheat_helper import (assert_no_hidden_leak,
                                    assert_no_hidden_read)


def _opposite_hidden(game, index):
    """Two games: the same public state, one hidden Link vs one hidden Virus."""
    # Take one visitor square and place either kind there.
    square = game.board.squares[2][3]
    square.piece = (Link if index == 0 else Virus)('blue', checked=False)


class AnticheatHelperTests(unittest.TestCase):
  def _fixture(self, ruleset, opponent_factory):
    def builder(game, index):
      _opposite_hidden(game, index)
    return builder, opponent_factory

  def test_random_ai_is_public_only(self):
    builder, factory = self._fixture(
      'modern',
      lambda: RamdomMove('modern', 'Random', 'yellow', 'llllvvvv',
                         ('lb', 'fw', 'sb', 'za', '404')),
    )
    assert_no_hidden_leak(self, builder, factory, color='yellow', seed=42)
    assert_no_hidden_read(self, factory, color='yellow')

  def test_recursion_is_public_only(self):
    builder, factory = self._fixture(
      'modern',
      lambda: Recursion('modern', 'AI', 'yellow', 'llllvvvv',
                        ('lb', 'fw', 'sb', 'za', '404'), depth=2),
    )
    assert_no_hidden_leak(self, builder, factory, color='yellow', seed=13)
    assert_no_hidden_read(self, factory, color='yellow')


if __name__ == '__main__':
  unittest.main()

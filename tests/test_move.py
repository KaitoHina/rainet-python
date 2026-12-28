import unittest
from dataclasses import FrozenInstanceError

from modules.core.move import Move


class MoveValueTests(unittest.TestCase):
  def test_move_is_an_immutable_coordinate_value(self):
    start = [8, 0]
    move = Move(start, [7, 0])
    start[0] = 2

    self.assertEqual(move.start, (8, 0))
    self.assertEqual(move.end, (7, 0))
    self.assertEqual(move.move_id, 8070)
    self.assertEqual(move.notation, 'a1a2')
    self.assertEqual(move.coordinate_label, 'a1 → a2')
    self.assertEqual(move.row_col_label, '(8, 0) → (7, 0)')
    self.assertEqual(Move((2, 4), (4, 4)).coordinate_label, 'e7 → e5')
    self.assertEqual(move, Move((8, 0), (7, 0)))
    with self.assertRaises(FrozenInstanceError):
      move.start = (1, 0)

  def test_move_rejects_malformed_positions(self):
    for start, end in (
        ((8,), (7, 0)),
        ((8, 0), (7, '0')),
        ((True, 0), (7, 0)),
    ):
      with self.subTest(start=start, end=end), self.assertRaises(ValueError):
        Move(start, end)


if __name__ == '__main__':
  unittest.main()

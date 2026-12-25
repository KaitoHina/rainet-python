import unittest

from modules.core.const import BCOL, BROW, COL, ROW, COLS, ROWS


class CoordinateConstantsTests(unittest.TestCase):
  def test_screen_coordinate_sequences_are_independent(self):
    self.assertEqual(ROW, list(range(ROWS)))
    self.assertEqual(COL, list(range(COLS)))
    self.assertEqual(BROW, list(reversed(ROW)))
    self.assertEqual(BCOL, list(reversed(COL)))
    self.assertIsNot(ROW, BROW)
    self.assertIsNot(COL, BCOL)

    original_row = ROW[:]
    original_col = COL[:]
    BROW.append(-1)
    BCOL.append(-1)
    self.assertEqual(ROW, original_row)
    self.assertEqual(COL, original_col)
    BROW.pop()
    BCOL.pop()


if __name__ == '__main__':
  unittest.main()

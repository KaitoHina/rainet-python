import unittest

from modules.core.board import Board
from modules.core.const import COLS, ROWS


class BoardCoordinateTests(unittest.TestCase):
  def test_on_board_uses_configured_dimensions(self):
    board = Board()

    for row, col in ((0, 0), (ROWS - 1, COLS - 1)):
      with self.subTest(row=row, col=col):
        self.assertTrue(board.on_board(row, col))

    for row, col in ((-1, 0), (ROWS, 0), (0, -1), (0, COLS)):
      with self.subTest(row=row, col=col):
        self.assertFalse(board.on_board(row, col))


if __name__ == '__main__':
  unittest.main()

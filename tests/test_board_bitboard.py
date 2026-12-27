import unittest

from modules.core.game import Game
from modules.core.player import Player
from modules.core.piece import Link


class BoardBitboardTests(unittest.TestCase):
  def test_initial_masks_index_piece_locations(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv'))
    board = game.board

    self.assertEqual(bin(board.occupied_mask).count('1'), 16)
    self.assertEqual(bin(board.yellow_mask).count('1'), 8)
    self.assertEqual(bin(board.blue_mask).count('1'), 8)
    self.assertTrue(board.yellow_mask & board.bit_at(8, 0))
    self.assertTrue(board.blue_mask & board.bit_at(1, 0))
    self.assertEqual(board.occupied_mask,
                     board.yellow_mask | board.blue_mask)

  def test_square_assignments_keep_masks_in_sync(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    board = game.board
    square = board.squares[5][5]
    bit = board.bit_at(5, 5)

    square.piece = Link('yellow')
    self.assertTrue(board.yellow_mask & bit)
    self.assertTrue(board.occupied_mask & bit)

    square.piece = None
    self.assertFalse(board.yellow_mask & bit)
    self.assertFalse(board.occupied_mask & bit)

  def test_move_and_undo_update_masks(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    board = game.board
    move = game.legal_moves()[0]
    start_bit = board.bit_at(move.start_row, move.start_col)
    end_bit = board.bit_at(move.end_row, move.end_col)

    self.assertTrue(game.apply_move(move))
    self.assertFalse(board.yellow_mask & start_bit)
    self.assertTrue(board.yellow_mask & end_bit)
    game.undo()
    self.assertTrue(board.yellow_mask & start_bit)
    self.assertFalse(board.yellow_mask & end_bit)

  def test_firewall_masks_follow_skill_and_undo(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    board = game.board
    bit = board.bit_at(5, 0)

    self.assertTrue(game.apply_skill('fw', (5, 0)))
    self.assertTrue(board.firewall_mask & bit)
    self.assertTrue(board.firewall_color_mask('yellow') & bit)
    game.undo()
    self.assertFalse(board.firewall_mask & bit)

  def test_invalid_color_is_rejected(self):
    board = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                 Player('classic', None, 'blue', 'vvvvllll')).board
    with self.assertRaises(ValueError):
      board.piece_mask('red')
    with self.assertRaises(ValueError):
      board.firewall_color_mask('red')
    with self.assertRaises(ValueError):
      board.bit_at(-1, 0)


if __name__ == '__main__':
  unittest.main()

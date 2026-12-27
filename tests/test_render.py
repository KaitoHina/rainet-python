import sys
import types
import unittest
from unittest.mock import patch

from modules.core.move import Move
from modules.core.piece import Link
from modules.core.player import Player


class RenderTests(unittest.TestCase):
  def test_animation_draws_moving_piece_once_at_interpolated_position(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      from modules.ui.render import RenderGame

    for entering_server in (False, True):
      with self.subTest(entering_server=entering_server):
        game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
        if entering_server:
          piece = Link('yellow')
          start = game.board.squares[1][3]
          start.piece = piece
          end = game.board.squares[0][3]
        else:
          start = game.board.squares[8][0]
          piece = start.piece
          end = game.board.squares[7][0]
        move = Move((start.row, start.col), (end.row, end.col))
        self.assertTrue(game.apply_move(move))
        with patch.object(game, 'drawPiece') as draw_piece:
          game.drawSquare(object(), piece, 4.5, 2.5)

        moving_calls = [call for call in draw_piece.call_args_list
                        if call.args[3] is piece]
        self.assertEqual(len(moving_calls), 1)
        self.assertEqual(moving_calls[0].args[1:3], (4.5, 2.5))

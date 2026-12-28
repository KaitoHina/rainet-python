"""RV public hints and persistent SB icon rendering."""

import os
import unittest
from unittest.mock import MagicMock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.const import IMAGES, SQ_SIZE
from modules.core.player import Player
from modules.ui.render import RenderGame


class RabbitRenderTests(unittest.TestCase):
  def setUp(self):
    py.init()
    py.display.set_mode((750, 960))
    skills = ('lb', 'fw', 'rv', '404', 'sb')
    self.game = RenderGame(
      Player('modern', None, 'yellow', 'llllvvvv', selected_skills=skills),
      Player('modern', None, 'blue', 'vvvvllll', selected_skills=skills),
      view='yellow')
    self.game.loadImages()

  def test_rabbit_head_and_frame_share_center_with_view_specific_opacity(self):
    game = self.game
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertEqual(len(game.board.rv_candidates['yellow']), 8)

    def marker_layers(view, position):
      game.view = view
      surface = MagicMock()
      game._draw_rv_markers(surface)
      row, col = position
      screen_row = 9-row if view == 'blue' else row
      center = (28 + col*SQ_SIZE + SQ_SIZE//2,
                95 + screen_row*SQ_SIZE + SQ_SIZE//2)
      return [call.args[0] for call in surface.blit.call_args_list
              if call.args[1].center == center]

    for position, expected_alpha in (((8, 0), 210), ((8, 1), 65)):
      layers = marker_layers('yellow', position)
      self.assertEqual([layer.get_size() for layer in layers],
                       [(68, 68), (20, 28)])
      self.assertEqual([layer.get_alpha() for layer in layers],
                       [expected_alpha, expected_alpha])
    for position in ((8, 0), (8, 1)):
      self.assertEqual([layer.get_alpha() for layer in
                        marker_layers('blue', position)], [255, 255])

  def test_rabbit_frame_is_drawn_over_occupied_square(self):
    game = self.game
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    piece = game.board.squares[8][0].piece
    surface = MagicMock()
    game.drawSquare(surface)
    calls = surface.blit.call_args_list
    center = (28 + SQ_SIZE//2, 95 + 8*SQ_SIZE + SQ_SIZE//2)
    piece_index = next(index for index, call in enumerate(calls)
                       if call.args[0] is IMAGES[piece.texture] and
                       call.args[1].center == center)
    frame_index = next(index for index, call in enumerate(calls)
                       if call.args[0].get_size() == (68, 68) and
                       call.args[1].center == center)
    self.assertLess(piece_index, frame_index)
    frame = calls[frame_index].args[0]
    self.assertGreater(frame.get_at((2, 2)).a, 0)
    self.assertEqual(frame.get_at((34, 34)).a, 0)

  def test_rabbit_unlock_uses_unlock2_icon_without_sandbox(self):
    game = self.game
    piece = game.board.squares[8][0].piece
    piece.sb = False
    piece.rv_unlocked = True
    surface = MagicMock()
    game.drawPiece(surface, 8, 0, piece, drawStatus=True)
    self.assertTrue(any(call.args[0] is IMAGES['sandbox_unlocked']
                        for call in surface.blit.call_args_list))


if __name__ == '__main__':
  unittest.main()

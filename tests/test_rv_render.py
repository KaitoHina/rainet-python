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

  def test_owner_sees_actual_marker_bright_but_opponent_sees_equal_hints(self):
    game = self.game
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertEqual(len(game.board.rv_candidates['yellow']), 8)
    white_marker = py.Surface((20, 28), py.SRCALPHA)
    white_marker.fill((255, 255, 255, 255))
    IMAGES['rv_marker'] = white_marker

    def marker_brightness(view, position):
      game.view = view
      surface = py.Surface((750, 960))
      surface.fill((0, 0, 0))
      game._draw_rv_markers(surface)
      row, col = position
      screen_row = 9-row if view == 'blue' else row
      return surface.get_at((45 + col*SQ_SIZE,
                             105 + screen_row*SQ_SIZE)).r

    self.assertGreater(marker_brightness('yellow', (8, 0)),
                       marker_brightness('yellow', (8, 1)))
    self.assertEqual(marker_brightness('blue', (8, 0)),
                     marker_brightness('blue', (8, 1)))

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

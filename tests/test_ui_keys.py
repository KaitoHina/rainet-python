"""Keyboard controls and shared presentation state in a headless display."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.move import Move
from modules.core.player import Player
from modules.ui.main import Main


class KeyboardTests(unittest.TestCase):
  def setUp(self):
    self.main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                     Player('classic', 'Other', 'blue', 'vvvvllll'),
                     view='yellow')

  def test_view_keys_sync_renderer_and_clear_old_selection(self):
    game = self.main.game
    game.clicker.selectPiece(game.board.squares[8][0].piece, [])
    game.clicker.savePlayerClicks(8, 0)
    game.displayOption = True

    self.main._handle_event(py.event.Event(py.KEYDOWN, key=py.K_v))
    self.assertEqual((self.main.view, game.view), ('blue', 'blue'))
    self.assertFalse(game.clicker.selected_piece)
    self.assertEqual(game.clicker.playerClicks, [])
    self.assertFalse(game.displayOption)

    self.main._handle_key(py.K_c)
    self.assertEqual((self.main.view, game.view), ('god', 'god'))
    self.main._handle_key(py.K_c)
    self.assertEqual((self.main.view, game.view), ('yellow', 'yellow'))

  def test_undo_and_reset_keys_restore_the_visible_game(self):
    game = self.main.game
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    self.main._handle_key(py.K_z)
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)

    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    with patch('modules.ui.main.os.system'):
      reset = self.main._handle_event(py.event.Event(py.KEYDOWN, key=py.K_r))
    self.assertTrue(reset)
    self.assertEqual(game.turn, 1)
    self.assertIsNotNone(game.board.squares[8][0].piece)


if __name__ == '__main__':
  unittest.main()

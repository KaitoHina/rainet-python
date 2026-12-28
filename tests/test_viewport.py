"""Window resizing must keep artwork and clicks in the same layout."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.ui.main import Main
from modules.ui.opening.setup import choose_match_opening, slot_rects
from modules.ui.viewport import (LAYOUT_SIZE, canvas, content_rect,
                                 logical_pos, MIN_WINDOW_SIZE, present,
                                 resize_window)


def window_point(pos, rect):
  """Map the center of a logical hit box into the fitted window image."""
  return (rect.left + pos[0] * rect.width // LAYOUT_SIZE[0],
          rect.top + pos[1] * rect.height // LAYOUT_SIZE[1])


class ViewportTests(unittest.TestCase):
  def setUp(self):
    py.init()

  def test_fit_and_click_mapping_at_wide_and_small_sizes(self):
    py.display.set_mode(LAYOUT_SIZE, py.RESIZABLE)
    surface = canvas()
    for size in (LAYOUT_SIZE, (1200, 900), (500, 800), (300, 300)):
      with self.subTest(size=size):
        py.display.set_mode(size, py.RESIZABLE)
        rect = content_rect(size)
        self.assertEqual(surface.get_size(), LAYOUT_SIZE)
        self.assertLessEqual(rect.right, size[0])
        self.assertLessEqual(rect.bottom, size[1])
        self.assertAlmostEqual(rect.width / rect.height,
                               LAYOUT_SIZE[0] / LAYOUT_SIZE[1], delta=0.01)
        for point in ((50, 250), (400, 760), (375, 850)):
          mapped = logical_pos(window_point(point, rect), surface)
          self.assertLessEqual(abs(mapped[0] - point[0]), 3)
          self.assertLessEqual(abs(mapped[1] - point[1]), 3)
        if rect.left:
          self.assertIsNone(logical_pos((0, rect.centery), surface))
        if rect.top:
          self.assertIsNone(logical_pos((rect.centerx, 0), surface))

  def test_present_scales_content_and_draws_side_bars(self):
    window = py.display.set_mode((1200, 900), py.RESIZABLE)
    surface = canvas()
    surface.fill((200, 35, 25))
    present(surface)
    rect = content_rect(window.get_size())
    for actual, expected in zip(window.get_at(rect.center)[:3],
                                (200, 35, 25)):
      self.assertLessEqual(abs(actual - expected), 4)
    self.assertEqual(window.get_at((0, 450))[:3], (14, 25, 45))

  def test_window_resize_keeps_window_and_content_in_proportion(self):
    py.display.set_mode(LAYOUT_SIZE, py.RESIZABLE)
    surface = canvas()
    for requested, expected in (((600, 890), (600, 712)),
                                ((600, 800), (674, 800)),
                                ((400, 800), MIN_WINDOW_SIZE)):
      with self.subTest(requested=requested):
        py.display.set_mode(requested, py.RESIZABLE)
        event = py.event.Event(py.VIDEORESIZE, w=requested[0],
                               h=requested[1])
        self.assertTrue(resize_window(event))
        window = py.display.get_surface()
        self.assertEqual(window.get_size(), expected)
        self.assertEqual(content_rect(expected).size, expected)
        present(surface)
        self.assertEqual(window.get_size(), expected)

  def test_programmatic_resize_event_does_not_trigger_another_resize(self):
    py.display.set_mode(LAYOUT_SIZE, py.RESIZABLE)
    canvas()
    py.display.set_mode((600, 890), py.RESIZABLE)
    resize_window(py.event.Event(py.VIDEORESIZE, w=600, h=890))
    with patch('pygame.display.set_mode') as set_mode:
      resize_window(py.event.Event(py.WINDOWRESIZED, x=600, y=712))
    set_mode.assert_not_called()

  def test_menu_and_match_receive_scaled_clicks(self):
    window = py.display.set_mode((1200, 900), py.RESIZABLE)
    surface = canvas()
    rect = content_rect(window.get_size())
    events = []
    for index, slot in enumerate(slot_rects('yellow')):
      point = window_point(py.Rect(slot).center, rect)
      click = py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=point)
      events.append(click)
    events.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=events):
      result = choose_match_opening(
        surface, Player('classic', 'Yellow', 'yellow'))
    self.assertEqual(result[:3], ('llllvvvv', ('lb', 'fw', 'vc', '404'),
                                  'recursion'))

    main = Main(Player('classic', 'Yellow', 'yellow', 'llllvvvv'),
                Player('classic', 'Blue', 'blue', 'vvvvllll'), view='yellow')
    self.assertEqual(py.display.get_surface().get_size(), (1200, 900))
    piece = window_point((40, 663), rect)
    main._handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                      pos=piece))
    self.assertTrue(main.game.clicker.selected_piece)
    main._handle_event(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                      pos=(0, 450)))
    self.assertTrue(main.game.clicker.selected_piece)

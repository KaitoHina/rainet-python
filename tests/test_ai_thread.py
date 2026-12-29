"""AI decisions run on a background thread while the game loop stays alive."""

import os
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from ai.recursion import Recursion
from modules.core.move import Move
from modules.core.player import Player
from modules.ui.main import Main


class AiThreadTests(unittest.TestCase):
  def setUp(self):
    py.init()
    py.display.set_mode((750, 890))

  def make_pve_on_ai_turn(self):
    """Human yellow vs Recursion blue with Blue's turn already active."""
    main = Main(Player('classic', 'Human', 'yellow', 'vvvvllll'),
                Recursion('classic', 'AI', 'blue', 'vvvvllll', depth=1),
                view='yellow')
    self.assertTrue(main.game.apply_move(Move((8, 0), (7, 0))))
    self.assertFalse(main.game.player.isHuman)
    return main

  @staticmethod
  def gate_decision(main, release, started):
    """Swap Blue.decision for one that blocks until ``release`` is set."""
    state = {'thread': None}
    real = main.game.Blue.decision

    def gated(game):
      state['thread'] = threading.current_thread()
      started.set()
      release.wait(5)
      return real(game)

    main.game.Blue.decision = gated
    return state

  def reap_worker(self, main, release):
    """Let a gated decision finish and join its daemon thread."""
    task = main._ai_task
    self.assertIsNotNone(task)
    release.set()
    self.assertTrue(task['done'].wait(5))
    task['thread'].join(5)
    self.assertFalse(task['thread'].is_alive())

  def test_decision_runs_on_worker_thread_and_applies_when_ready(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    state = self.gate_decision(main, release, started)

    main._poll_ai_turn()
    task = main._ai_task
    self.assertIsNotNone(task)
    self.assertTrue(started.wait(5))
    self.assertIsNot(state['thread'], threading.current_thread())
    self.assertIsNone(task['result'])
    self.assertEqual(main.game.turn, 2)  # decision not applied yet

    release.set()
    self.assertTrue(task['done'].wait(5))
    main._poll_ai_turn()
    self.assertIsNone(main._ai_task)
    self.assertEqual(main.game.turn, 3)
    self.assertTrue(main.game.moveMade)

  def test_thinking_notice_shows_after_delay_and_locks_mutating_input(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)

    with patch('modules.ui.main.AI_THINKING_DELAY', 0):
      main._poll_ai_turn()
      self.assertTrue(started.wait(5))
      main._poll_ai_turn()  # still searching -> notice shown
      self.assertIn('is thinking', main.game.message)
      # Mutating input is ignored while the worker reads the live game.
      self.assertFalse(main._handle_key(py.K_z))
      self.assertFalse(main._handle_control_action('give_up'))
      self.assertFalse(main._handle_control_action(('model_depth', 1)))
      self.assertEqual(main.game.turn, 2)
      self.assertFalse(main.game.gameOver)
      self.assertEqual(main.game.Blue.DEPTH, 1)
      # Quitting still works while the search runs.
      self.assertTrue(main._handle_key(py.K_q))

    self.reap_worker(main, release)

  def test_no_thinking_notice_below_delay_threshold(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    main.game.message = ''

    with patch('modules.ui.main.AI_THINKING_DELAY', 30):
      main._poll_ai_turn()
      self.assertTrue(started.wait(5))
      main._poll_ai_turn()
      self.assertEqual(main.game.message, '')

    self.reap_worker(main, release)

  def test_quit_during_thinking_returns_to_menu_without_applying(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    quit_event = py.event.Event(py.KEYDOWN, key=py.K_q)

    with patch('modules.ui.main.py.event.get',
               side_effect=[[], [quit_event]]), \
         patch('modules.ui.main.present'):
      self.assertEqual(main.Gback(), 'menu')

    self.assertTrue(main._return_to_menu)
    self.assertEqual(main.game.turn, 2)  # AI move never applied
    task = main._ai_task
    self.assertIsNotNone(task)
    self.assertTrue(started.wait(5))
    self.reap_worker(main, release)
    self.assertEqual(main.game.turn, 2)

  def test_gback_applies_worker_decision_between_frames(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    quit_event = py.event.Event(py.KEYDOWN, key=py.K_q)
    calls = {'n': 0}

    def scripted_events():
      calls['n'] += 1
      if calls['n'] == 2:
        # Deterministic handoff: let the worker finish before the poll
        # that runs later in this same frame picks the result up.
        release.set()
        task = main._ai_task
        self.assertIsNotNone(task)
        self.assertTrue(task['done'].wait(5))
        return []
      if calls['n'] == 3:
        return [quit_event]
      return []

    with patch('modules.ui.main.py.event.get', side_effect=scripted_events), \
         patch('modules.ui.main.present'):
      self.assertEqual(main.Gback(), 'menu')

    self.assertEqual(main.game.turn, 3)  # human move + AI move
    self.assertEqual(len(main.game.gamelog), 2)
    self.assertIsNone(main._ai_task)


if __name__ == '__main__':
  unittest.main()
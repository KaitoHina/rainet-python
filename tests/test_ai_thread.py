"""AI decisions run on a background thread while the game loop stays alive."""

import contextlib
import io
import os
import tempfile
import threading
import traceback
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from ai.recursion import Recursion
from ai.search_policy import CancelFlag, SearchCancelled, SearchPolicy
from modules.core.game import Game
from modules.core.move import Move
from modules.core.player import Player
from modules.ui.battle.battle_controls import (
  OPTION_ROW_HEIGHT,
  VIEW_CHOICES_RECT,
)
from modules.ui.main import Main


class AiThreadTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    patcher = patch('modules.core.match_log.MATCH_LOGS_DIR',
                    Path(temp.name) / 'match_logs')
    patcher.start()
    self.addCleanup(patcher.stop)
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

  def reap_worker(self, main, release, task=None):
    """Let a gated decision finish and join its daemon thread."""
    if task is None:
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

  def test_thinking_notice_shows_after_delay_while_options_stay_usable(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)

    with patch('modules.ui.main.AI_THINKING_DELAY', 0):
      main._poll_ai_turn()
      task = main._ai_task
      self.assertTrue(started.wait(5))
      main._poll_ai_turn()  # still searching -> notice shown
      self.assertIn('is thinking', main.game.message)
      self.assertTrue(main.game.controls.ai_thinking)
      # Model tuning, undo, restart and cheat all stay usable while the
      # worker is searching: each cancels the search before touching state.
      self.assertFalse(main._handle_control_action(('model_depth', 1)))
      self.assertEqual(main.game.Blue.DEPTH, 2)
      self.assertFalse(main.game.controls.ai_thinking)
      self.assertTrue(task['cancel'].cancelled)
      self.assertIsNone(main._ai_task)
      self.assertFalse(main._handle_key(py.K_z))
      self.assertEqual(main.game.turn, 1)  # human move undone with the cancel
      self.assertFalse(main._handle_key(py.K_c))
      self.assertTrue(main.cheat)
      self.assertEqual(main.view, 'god')
      self.assertTrue(main._handle_control_action('restart'))
      self.assertEqual(main.game.turn, 1)
      self.assertFalse(main.game.gameOver)

    self.reap_worker(main, release, task)

  def test_options_cancel_inflight_search_and_apply_actions(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    main._poll_ai_turn()
    task = main._ai_task
    self.assertTrue(started.wait(5))

    self.assertFalse(main._handle_control_action('undo'))
    self.assertTrue(task['cancel'].cancelled)
    self.assertIsNone(main._ai_task)
    self.assertEqual(main.game.turn, 1)  # human move taken back
    self.assertTrue(main.game.Yellow.isHuman)

    self.reap_worker(main, release, task)

  def test_search_report_prints_once_per_applied_decision(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    main._poll_ai_turn()
    task = main._ai_task
    self.assertTrue(started.wait(5))
    # Cancelling before the worker finishes drops its buffered report.
    main._cancel_ai_task()
    self.reap_worker(main, release, task)

    output = io.StringIO()
    with patch('modules.ui.main.AI_THINKING_DELAY', 30):
      with contextlib.redirect_stdout(output):
        main._poll_ai_turn()  # starts a fresh search for the same turn
        next_task = main._ai_task
        self.assertTrue(next_task['done'].wait(10))
        main._poll_ai_turn()
    report = output.getvalue()
    self.assertEqual(report.count('Depth:'), 1)
    self.assertIn('bestAction:', report)
    self.assertEqual(main.game.turn, 3)
    self.assertIsNone(main._ai_task)

  def test_view_side_switch_is_locked_while_thinking_but_cheat_toggles(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    main._set_view('blue')  # blue is the AI side; human sees from yellow
    self.gate_decision(main, release, started)
    main._poll_ai_turn()
    task = main._ai_task
    self.assertTrue(started.wait(5))
    controls = main.game.controls
    main._poll_ai_turn()  # refresh the thinking flag after the gate
    self.assertTrue(controls.ai_thinking)
    self.assertEqual(controls.ai_color, 'yellow')

    # Same-side cheat toggle works; side change is ignored.
    self.assertFalse(main._handle_control_action(('view_choice', 'god_blue')))
    self.assertEqual(main.view, 'god_blue')
    self.assertFalse(main._handle_control_action(('view_choice', 'yellow')))
    self.assertEqual(main.view, 'god_blue')
    self.assertFalse(main._handle_key(py.K_v))
    self.assertEqual(main.view, 'god_blue')
    # The Options panel marks the side changes as locked and names the AI.
    surface = py.Surface((750, 890))
    controls.options_open = controls.view_menu_open = True
    controls.draw(surface, cheat=True, view='god_blue', language='en')
    self.assertIn('AI uses', controls.view_option_label('en', 'god_blue'))
    self.assertEqual(
      controls.click((VIEW_CHOICES_RECT.centerx,
                      VIEW_CHOICES_RECT.top + OPTION_ROW_HEIGHT * 2 + 21)),
      'consumed')

    # Once the search stops, side switching works again but plain rows keep
    # the cheat view; only the cheat row or C changes cheat.
    self.reap_worker(main, release, task)
    main._poll_ai_turn()
    self.assertFalse(controls.ai_thinking)
    self.assertFalse(main._handle_control_action(('view_choice', 'yellow')))
    self.assertEqual((main.view, main.cheat), ('god_blue', True))
    self.assertFalse(main._handle_control_action(('view_choice', 'god')))
    self.assertEqual((main.view, main.cheat), ('god', True))
    main._handle_key(py.K_c)
    self.assertEqual((main.view, main.cheat), ('yellow', False))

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

  def test_quit_during_thinking_cancels_search_without_applying(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    quit_event = py.event.Event(py.KEYDOWN, key=py.K_q)
    captured = {}
    calls = {'n': 0}

    def scripted_events():
      calls['n'] += 1
      if calls['n'] == 2:
        # Events run before the poll, so the task is still attached here.
        captured['task'] = main._ai_task
        return [quit_event]
      return []

    with patch('modules.ui.main.py.event.get', side_effect=scripted_events), \
         patch('modules.ui.main.present'):
      self.assertEqual(main.Gback(), 'menu')

    self.assertTrue(main._return_to_menu)
    self.assertEqual(main.game.turn, 2)  # AI move never applied
    task = captured['task']
    self.assertIsNotNone(task)
    self.assertTrue(task['cancel'].cancelled)  # search asked to stop
    self.assertIsNone(main._ai_task)
    release.set()
    self.assertTrue(task['done'].wait(5))
    task['thread'].join(5)
    self.assertFalse(task['thread'].is_alive())
    self.assertEqual(main.game.turn, 2)

  def test_give_up_during_thinking_cancels_and_finishes_match(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)

    main._poll_ai_turn()
    task = main._ai_task
    self.assertTrue(started.wait(5))
    self.assertIsNotNone(task)

    self.assertFalse(main._handle_control_action('give_up'))
    self.assertTrue(main.game.gameOver)
    self.assertIn('gave up', main.game.message)
    self.assertTrue(task['cancel'].cancelled)
    self.assertIsNone(main._ai_task)

    release.set()
    self.assertTrue(task['done'].wait(5))
    task['thread'].join(5)
    self.assertFalse(task['thread'].is_alive())

  def test_search_policy_aborts_when_cancel_flag_set(self):
    game = Game(Player('classic', 'Yellow', 'yellow', 'vvvvllll'),
                Player('classic', 'AI', 'blue', 'llllvvvv'))
    policy = SearchPolicy(depth=1)
    cancel = CancelFlag()
    cancel.cancelled = True
    policy.cancel_flag = cancel
    with self.assertRaises(SearchCancelled):
      policy.decide(game.Yellow, game)
    # Without a cancel flag the same search completes normally.
    policy.cancel_flag = None
    decisions = policy.decide(game.Yellow, game)
    self.assertTrue(decisions['move'] is not None or
                    decisions['skill'] is not None)

  def test_thinking_notice_is_cleared_when_decision_is_noop(self):
    release, started = threading.Event(), threading.Event()

    def decide_nothing(game):
      started.set()
      release.wait(5)
      return {'move': None, 'skill': None}

    main = self.make_pve_on_ai_turn()
    main.game.Blue.decision = decide_nothing
    with patch('modules.ui.main.AI_THINKING_DELAY', 0):
      main._poll_ai_turn()
      self.assertTrue(started.wait(5))
      main._poll_ai_turn()
      self.assertIn('is thinking', main.game.message)
      release.set()
      task = main._ai_task
      self.assertTrue(task['done'].wait(5))
      main._poll_ai_turn()
    self.assertEqual(main.game.message, '')

  def test_worker_exception_is_re_raised_on_the_main_thread(self):
    release, started = threading.Event(), threading.Event()

    def exploding(game):
      started.set()
      release.wait(5)
      raise ValueError('search boom')

    main = self.make_pve_on_ai_turn()
    main.game.Blue.decision = exploding
    main._poll_ai_turn()
    self.assertTrue(started.wait(5))
    release.set()
    task = main._ai_task
    self.assertTrue(task['done'].wait(5))
    try:
      main._poll_ai_turn()
    except ValueError as error:
      self.assertIn('search boom', str(error))
      frames = [frame.name for frame in traceback.extract_tb(error.__traceback__)]
      self.assertIn('exploding', frames)
    else:
      self.fail('worker exception was not re-raised')
    self.assertIsNone(main._ai_task)

  def test_board_click_is_ignored_while_thinking(self):
    release, started = threading.Event(), threading.Event()
    main = self.make_pve_on_ai_turn()
    self.gate_decision(main, release, started)
    main._poll_ai_turn()
    task = main._ai_task
    self.assertTrue(started.wait(5))

    click = py.event.Event(py.MOUSEBUTTONDOWN, pos=(40, 663), button=1)
    with patch.object(main.human_input, 'handle_click') as handle_click:
      self.assertFalse(main._handle_event(click))
    handle_click.assert_not_called()
    self.assertEqual(main.game.turn, 2)

    self.reap_worker(main, release, task)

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
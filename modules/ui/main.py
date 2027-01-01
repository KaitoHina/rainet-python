import sys, os
import threading
import time
import pygame as py
from typing import Literal
from pygame.locals import *

from ai.catalog import available_models, make_opponent
from ai.recursion import Recursion
from ai.search_policy import (
  CancelFlag,
  SearchCancelled,
  clear_thread_cancel_flag,
  clear_thread_report_sink,
  set_thread_cancel_flag,
  set_thread_report_sink,
)
from ..core.const import *
from ..core.match_log import build_match_record, save_match_record
from ..core.move import Move
from .console import print_board
from .render import RenderGame
from .battle.human_input import HumanInput
from .battle.battle_controls import view_choice_result
from .opening.setup import choose_human_opening, wait_for_player
from .i18n import UISettings
from .viewport import canvas, logical_pos, present, resize_window


# Seconds an AI search may run before the UI shows a "thinking" notice.
AI_THINKING_DELAY = 0.25


def _clear_terminal():
  os.system('cls' if os.name == 'nt' else 'clear')


class Main:
  def __init__(self, yellow: object, blue: object,
               view: Literal['god', 'god_blue', 'yellow', 'blue']='god', cheat=False,
               *, setup=False, auto_ai_skills=True, settings=None) -> None:
    if yellow is None or blue is None or yellow.color == blue.color:
      raise ValueError('Invalid Player, please try again')

    py.init()
    self.screen = canvas()
    py.display.set_caption('RaiNet AccessBattlers')
    self.clock = py.time.Clock()
    self.settings = settings if settings is not None else UISettings()

    self.view = view
    self.cheat = bool(cheat or is_cheat_view(view))
    self._initial_view = perspective_color(view)
    self._control_color = perspective_color(view)
    self._match_pvp = bool(yellow.isHuman and blue.isHuman)
    self._return_to_menu = False
    self._pre_result_display = None
    self._root_match_id = None
    self._branch_from_turn = None
    self._undo_batches = []
    self._model_log = {}
    self._ai_task = None
    if setup:
      if not self._choose_openings(yellow, blue, auto_ai_skills):
        self._return_to_menu = True
        return

    self.game = RenderGame(yellow, blue, view, language=self.settings.language)
    human_player = next((player for player in self.game.players
                         if player.isHuman), None)
    self._human_name = human_player.name if human_player is not None else None
    self.human_input = HumanInput(self.game)
    opponent = next((player for player in self.game.players
                     if not player.isHuman), None)
    self._model_color = opponent.color if opponent is not None else None
    self._model_depth = (opponent.DEPTH if isinstance(opponent, Recursion)
                         else self.settings.recursion_depth)
    self._model_skill_scope = (opponent.skill_scope
                               if isinstance(opponent, Recursion)
                               else self.settings.skill_scope)
    self._model_path = getattr(opponent, 'model_path', None)
    if not self._match_pvp:
      self._set_control_color(self._control_color)
    self._sync_model_controls()

    # only do this once, before the while loop
    self.game.loadImages()

  def _choose_openings(self, yellow, blue, auto_ai_skills):
    for player in (yellow, blue):
      if player.isHuman:
        if player is blue and yellow.isHuman:
          wait_for_player(self.screen, player, self.clock, settings=self.settings)
        preset = player.selected_skills if not auto_ai_skills else None
        opening = choose_human_opening(
          self.screen, player, self.clock, initial_skills=preset,
          settings=self.settings)
        if opening is None:
          return False
        pieces, skills = opening
        player.configure_opening(pieces, skills)
      else:
        player.choose_opening(choose_skills=auto_ai_skills)
    return True

  def Gback(self):
    if self._return_to_menu:
      return 'menu'
    _clear_terminal()
    while True:
      game = self.game
      # PvP has two plain ``Player`` objects.  The perspective may belong to
      # Yellow while the current turn is Blue, but that does not make Blue an
      # AI turn.  Use the player's capability rather than the view colour.
      ai_at_start = not game.player.isHuman
      turn_at_start = game.turn
      reset_this_frame = False
      for event in py.event.get():
        if self._handle_event(event):
          reset_this_frame = True
      if self._return_to_menu:
        return 'menu'

      if not game.gameOver:
        if (ai_at_start and not reset_this_frame and game.turn == turn_at_start
            and not game.player.isHuman and not game.moveMade
            and not game.skillUsed):
          self._poll_ai_turn()
        self._finish_action()
        if not game.gameOver:
          winner = game.winner()
          if winner is not None:
            self._finish_game(winner.name + ' wins', winner=winner)

      game.DrawGameState(self.screen)
      game.drawText(self.screen, game.message)
      self.clock.tick(MAX_FPS)
      present(self.screen)

  def _handle_event(self, event):
    if resize_window(event):
      return False
    if event.type == py.QUIT:
      py.quit()
      sys.exit()
    if event.type == py.MOUSEWHEEL and self.game.controls.wheel(event.y):
      return False
    if event.type == py.MOUSEBUTTONDOWN:
      pos = logical_pos(event.pos, self.screen)
      if pos is not None:
        action = self.game.controls.click(pos)
        if action is not None:
          return self._handle_control_action(action)
        if pos[0] >= 615 and not self.game.controls.skills_expanded:
          return False
        if self._ai_thinking():
          # The worker may be reading the live game: board input waits.
          return False
        self.human_input.handle_click(pos, self.view, self._control_color)
    elif event.type == py.KEYDOWN:
      return self._handle_key(event.key)
    return False

  def _handle_control_action(self, action):
    if isinstance(action, tuple):
      if action[0] == 'view_choice':
        # Switching sides would move the AI policy while the worker is
        # reading it; toggling cheat on the same side is safe.
        if (self._ai_thinking() and
            perspective_color(action[1]) != perspective_color(self.view)):
          return False
        self._set_view(view_choice_result(action[1], self.cheat))
      elif action[0] == 'cheat_choice':
        if bool(action[1]) != self.cheat:
          self._handle_key(py.K_c)
      elif action[0] == 'switch_model':
        self._cancel_ai_task()
        self._switch_model(action[1], action[2])
      elif action[0] == 'model_depth':
        self._cancel_ai_task()
        self._model_depth = max(1, min(8, self._model_depth + action[1]))
        opponent = self._configured_opponent()
        if isinstance(opponent, Recursion):
          opponent.DEPTH = self._model_depth
        self._sync_model_controls()
      elif action[0] == 'skill_scope':
        self._cancel_ai_task()
        self._model_skill_scope = action[1]
        opponent = self._configured_opponent()
        if isinstance(opponent, Recursion):
          opponent.skill_scope = action[1]
        self._sync_model_controls()
      return False
    if action == 'menu':
      return self._handle_key(py.K_q)
    if action == 'view':
      return self._handle_key(py.K_v)
    if action == 'cheat':
      return self._handle_key(py.K_c)
    if action in ('undo', 'redo', 'restart'):
      # These change the live game the worker is reading: stop the search
      # first, then let the normal key handler perform the action.
      self._cancel_ai_task()
    if action == 'undo':
      return self._handle_key(py.K_z)
    if action == 'redo':
      return self._handle_key(py.K_x)
    if action == 'restart':
      return self._handle_key(py.K_r)
    if action == 'give_up' and not self.game.gameOver:
      # Resigning mid-search is safe: the worker aborts on its private
      # observation copy before the live game changes underneath it.
      self._cancel_ai_task()
      resigning = next(player for player in self.game.players
                       if player.color == self._control_color)
      winner = next(player for player in self.game.players if player is not resigning)
      self._finish_game(
        f'{winner.name} wins ({resigning.name} gave up)',
        winner=winner, reason='give_up', resigned_color=resigning.color,
      )
    return False

  def _configured_opponent(self):
    return next((player for player in self.game.players
                 if player.color == self._model_color), None)

  @staticmethod
  def _model_log_snapshot(opponent):
    if isinstance(opponent, Recursion):
      return {
        'type': 'recursion',
        'color': opponent.color,
        'options': {
          'depth': int(opponent.DEPTH),
          'skill_deduction': 1 if opponent.skill_scope == 'all' else 0,
        },
      }
    kind = 'model' if hasattr(opponent, 'model') else 'random'
    return {'type': kind, 'color': opponent.color, 'options': {}}

  def _record_current_model_config(self):
    opponent = self._configured_opponent()
    if opponent is not None and not opponent.isHuman and not self.game.gameOver:
      self._model_log[self.game.turn] = self._model_log_snapshot(opponent)

  def _turn_is_human(self):
    """Whether the selected perspective controls the current turn."""
    return self.game.player.color == self._control_color

  def _set_view(self, view):
    """Set view, cheat state and the side controlled by the local player."""
    if view not in VIEWS and view not in AVIEWS:
      return False
    old_view = self.view
    old_control = self._control_color
    self.view = view
    self.cheat = is_cheat_view(view)
    if not self.game.gameOver:
      self._control_color = perspective_color(view)
      if not self._match_pvp and not self._set_control_color(self._control_color):
        self.view = old_view
        self.cheat = is_cheat_view(old_view)
        self._control_color = old_control
        return False
    self.game.view = view
    self._clear_board_selection()
    self._sync_model_controls()
    return True

  def _set_control_color(self, color):
    """Move the current AI policy to the other side when control changes.

    The board keeps its existing pieces and scores.  Only the policy adapter
    moves between the two player objects, so changing perspective never turns
    a plain human ``Player`` into an object without ``decision()``.
    """
    if self._match_pvp:
      return True
    desired_ai = next(player for player in self.game.players
                      if player.color != color)
    current_ai = next((player for player in self.game.players
                       if not player.isHuman), None)
    if current_ai is desired_ai:
      self._model_color = desired_ai.color
      return True
    if current_ai is None:
      return False

    kind = ('recursion' if isinstance(current_ai, Recursion)
            else 'model' if hasattr(current_ai, 'model') else 'random')
    model_path = getattr(current_ai, 'model_path', self._model_path)
    ai_name = current_ai.name
    try:
      replacement = make_opponent(
        self.game.ruleset, kind, color=desired_ai.color,
        depth=self._model_depth, skill_scope=self._model_skill_scope,
        selected_skills=desired_ai.selected_skills,
        model_path=model_path if kind == 'model' else None,
        language=self.settings.language)
    except (ImportError, FileNotFoundError, ValueError) as error:
      self.game.message = str(error)
      return False

    old_environment = getattr(current_ai, '_env', None)
    if old_environment is not None:
      old_environment.close()
      current_ai.__dict__.pop('_env', None)
    current_ai.isHuman = True
    current_ai.name = self._human_name or current_ai.color.title()
    self._install_policy(desired_ai, replacement)
    desired_ai.isHuman = False
    desired_ai.name = ai_name
    self._model_color = desired_ai.color
    self._model_path = model_path if kind == 'model' else None
    return True

  @staticmethod
  def _install_policy(target, replacement):
    """Keep a live player's board state while replacing its AI adapter."""
    core_fields = {'color', 'pieceInit', 'ruleset', 'selected_skills',
                   'link_eat', 'link_enter', 'virus_eat', 'virus_enter',
                   'skills', 'serverStack', 'isHuman', 'name'}
    target.__class__ = replacement.__class__
    for key in ('policy', 'model', '_env', 'model_path'):
      target.__dict__.pop(key, None)
    target.__dict__.update((key, value) for key, value in
                           replacement.__dict__.items()
                           if key not in core_fields)
    target.__dict__['_env'] = getattr(replacement, '_env', None)

  def _sync_model_controls(self):
    opponent = self._configured_opponent()
    kind = (None if opponent is None else
            'recursion' if isinstance(opponent, Recursion) else
            'model' if hasattr(opponent, 'model') else 'random')
    self.game.controls.configure_model(
      kind, depth=self._model_depth,
      skill_scope=self._model_skill_scope,
      model_paths=available_models(), model_path=self._model_path,
      ai_color=self._model_color)
    self._record_current_model_config()

  def _switch_model(self, kind, model_path):
    """Replace the AI policy while retaining the current match state."""
    current = self._configured_opponent()
    if current is None:
      return
    if kind == 'model' and model_path is None:
      return
    try:
      replacement = make_opponent(
        self.game.ruleset, kind, color=current.color,
        depth=self._model_depth, skill_scope=self._model_skill_scope,
        selected_skills=current.selected_skills, model_path=model_path,
        language=self.settings.language)
    except (ImportError, FileNotFoundError, ValueError) as error:
      self.game.message = str(error)
      return
    previous_environment = getattr(current, '_env', None)
    # Keep the Player instance: move/skill undo logs and Game player pointers
    # continue to refer to it after the policy class changes.
    core_fields = {'color', 'pieceInit', 'ruleset', 'selected_skills',
                   'link_eat', 'link_enter', 'virus_eat', 'virus_enter',
                   'skills', 'serverStack', 'isHuman'}
    current.__class__ = replacement.__class__
    for key in ('policy', 'model', '_env', 'model_path'):
      current.__dict__.pop(key, None)
    current.__dict__.update((key, value) for key, value in
                            replacement.__dict__.items()
                            if key not in core_fields)
    if previous_environment is not None:
      previous_environment.close()
    self._model_path = model_path if kind == 'model' else None
    self._clear_board_selection()
    self.game.message = f'{current.name}: {kind}'
    self._sync_model_controls()

  def _finish_game(self, message, *, winner=None, reason='win',
                   resigned_color=None):
    """Leave the final board visible with both sides' pieces and skills."""
    game = self.game
    self._pre_result_display = (self.cheat, self.view,
                                game.controls.skills_expanded,
                                self._control_color)
    game.message = message
    game.gameOver = True
    self._save_match_log(message, winner=winner, reason=reason,
                         resigned_color=resigned_color)
    self._set_view('god')
    game.controls.skills_expanded = True
    self._clear_board_selection()

  def _save_match_log(self, message, *, winner=None, reason='win',
                      resigned_color=None):
    winner_player = winner if winner is not None else self.game.winner()
    winner_color = winner_player.color if winner_player is not None else ''
    winner_name = winner_player.name if winner_player is not None else ''
    parent_id = self._root_match_id
    branch_turn = self._branch_from_turn if parent_id is not None else None
    record = build_match_record(
      self.game,
      initial_view=self._initial_view,
      winner_color=winner_color,
      winner_name=winner_name,
      reason=reason,
      message=message,
      resigned_color=resigned_color,
      parent_id=parent_id,
      branch_from_turn=branch_turn,
      model_configs=self._model_log,
    )
    save_match_record(record)
    if self._root_match_id is None:
      self._root_match_id = record.id

  def _handle_key(self, key):
    if key == py.K_q:
      self._cancel_ai_task()
      self._return_to_menu = True
      return True
    if key in (py.K_b, py.K_i, py.K_BACKSPACE):
      # Read-only diagnostics stay usable while a decision is in flight.
      game = self.game
      if key == py.K_BACKSPACE:
        _clear_terminal()
      elif key == py.K_b:
        print_board(game, self.view)
      else:
        self._print_game_info()
      return False
    if self._ai_thinking() and key in (py.K_z, py.K_x, py.K_r):
      # Undo, redo and restart change the live game the worker is reading:
      # stop the search before applying them.
      self._cancel_ai_task()
    game = self.game
    if key == py.K_z:
      was_finished = game.gameOver
      original_turn = game.turn
      if not game.can_redo:
        self._undo_batches.clear()
      for _ in range(2 if not self._match_pvp else 1):
        game.undo()
      undone = original_turn - game.turn
      if undone > 0:
        self._undo_batches.append(undone)
        game.gameOver = False
        if was_finished and self._pre_result_display is not None:
          self.cheat, self.view, game.controls.skills_expanded, self._control_color = (
            self._pre_result_display)
          self._set_view(self.view)
          self._pre_result_display = None
          if self._root_match_id is not None:
            self._branch_from_turn = game.turn
        elif self._root_match_id is not None and self._branch_from_turn is not None:
          self._branch_from_turn = min(self._branch_from_turn, game.turn)
        self._model_log = {turn: model for turn, model in self._model_log.items()
                           if turn < game.turn}
        self._record_current_model_config()
      self._reset_transient_action_state()
      return False
    if key == py.K_x:
      if not game.can_redo:
        self._undo_batches.clear()
        return False
      steps = (self._undo_batches.pop() if self._undo_batches
               else (2 if not self._match_pvp else 1))
      for _ in range(steps):
        if not game.redo():
          break
      self._reset_transient_action_state()
      return False
    if key == py.K_r:
      control_state = {
        name: getattr(game.controls, name)
        for name in ('options_open', 'model_config_open',
                     'model_picker_open', 'skill_scope_open',
                     'view_menu_open', 'cheat_menu_open')}
      if self._pre_result_display is not None:
        _, view, _, _ = self._pre_result_display
        self._set_view(view)
        self._pre_result_display = None
      game.reset(game.Yellow, game.Blue)
      self._model_log.clear()
      self._root_match_id = None
      self._branch_from_turn = None
      self._undo_batches.clear()
      self._sync_model_controls()
      for name, value in control_state.items():
        setattr(game.controls, name, value)
      self.game.controls.ai_thinking = False
      _clear_terminal()
      return True
    if key == py.K_c:
      color = perspective_color(self.view)
      self._set_view(cheat_view(color) if not self.cheat else color)
      print('Game mode ->', 'cheat' if self.cheat else 'normal')
      return False
    if key == py.K_v:
      if self._ai_thinking():
        # Swapping sides would move the AI policy while the worker reads it.
        return False
      color = perspective_color(self.view)
      next_color = 'blue' if color == 'yellow' else 'yellow'
      self._set_view(cheat_view(next_color) if self.cheat else next_color)
      return False
    return False

  def _reset_transient_action_state(self):
    game = self.game
    game.animate = False
    game.move = None
    game.moveMade = False
    game.skillUsed = False
    game.useSkill = False
    game.whichSkill = None
    game.displayOption = False
    game.skill_404_animation = None
    if game.clicker.selected_piece:
      game.clicker.unselectPiece()
    game.clicker.clearPlayerClicks()

  def _clear_board_selection(self):
    """A selected board square belongs to the view it was clicked in."""
    game = self.game
    if game.clicker.selected_piece:
      game.clicker.unselectPiece()
    game.clicker.clearPlayerClicks()
    game.displayOption = False

  def _next_view(self, views):
    return views[(views.index(self.view) + 1) % len(views)]

  def _print_game_info(self):
    game = self.game
    print('-------------------------------------')
    print('Turn', game.turn, '| player:', game.player.name, '| enemy:', game.enemy.name)
    print('Game log:')
    for turn, action in game.gamelog.items():
      entry = action.row_col_label if isinstance(action, Move) else action
      print(f'{turn}.{entry}', end='\n' if turn % 5 == 0 else ' ')
    print()
    for player in game.players:
      if (game.ruleset.name == 'modern' and not is_cheat_view(self.view) and
          player.color != perspective_color(self.view)):
        print(player.name, ':', '[hidden skills]')
      else:
        print(player.name, ':',
              {name: skill.log for name, skill in player.skills.items()})
    print('-------------------------------------')

  def _ai_thinking(self):
    """Whether a background AI decision is still in flight."""
    return self._ai_task is not None

  def _sync_thinking_controls(self):
    """Keep the Options panel's view lock in step with the worker."""
    self.game.controls.ai_thinking = self._ai_thinking()

  def _start_ai_task(self):
    """Compute the AI decision on a daemon thread so frames keep rendering.

    ``decision()`` only reads the live game (the search deep-copies it via
    ``observe()``), so gameplay-mutating input is ignored while the task
    runs instead of being allowed to race the worker.  The decision itself
    is applied back on the main thread by :meth:`_poll_ai_turn`.

    The task carries a cancel flag handed to the search policy: setting
    it aborts a runaway search (quit to menu, resign) within a node or two
    instead of leaving the worker consuming CPU until it finishes.
    """
    player = self.game.player
    task = {'done': threading.Event(), 'result': None, 'error': None,
            'cancel': CancelFlag(), 'report': [],
            'started': time.monotonic()}

    def worker():
      policy = getattr(player, 'policy', None)
      if policy is not None:
        policy.cancel_flag = task['cancel']
      set_thread_cancel_flag(task['cancel'])
      set_thread_report_sink(task['report'])
      try:
        task['result'] = player.decision(self.game)
      except SearchCancelled:
        print(f'{player.name}: search cancelled', flush=True)
      except BaseException as error:  # re-raised on the main thread
        task['error'] = error
      finally:
        clear_thread_cancel_flag()
        clear_thread_report_sink()
        if (policy is not None
            and getattr(policy, 'cancel_flag', None) is task['cancel']):
          policy.cancel_flag = None
        task['done'].set()

    task['thread'] = threading.Thread(target=worker, name='ai-decision',
                                      daemon=True)
    task['thread'].start()
    return task

  def _cancel_ai_task(self):
    """Ask an in-flight search to stop and detach it from this match.

    After cancellation the worker only unwinds its private observation
    copy, so the live game may change again (menu, resign) without racing
    it.  A pending-but-unapplied decision is dropped with the task.
    """
    task = self._ai_task
    if task is None:
      return
    self._ai_task = None
    task['cancel'].cancelled = True
    self._sync_thinking_controls()

  def _poll_ai_turn(self):
    """Advance the AI turn from its background task without freezing the UI.

    Fast decisions (random AI, shallow searches) finish before this notice
    threshold; slow searches keep event handling, rendering and the window
    responsive while the worker computes, and show a thinking message once
    :data:`AI_THINKING_DELAY` has passed.
    """
    task = self._ai_task
    if task is None:
      task = self._ai_task = self._start_ai_task()
    if task['done'].is_set():
      self._ai_task = None
      self._sync_thinking_controls()
      if task['error'] is not None:
        raise task['error']
      # Print the buffered search report only for the decision that is
      # actually applied, so a cancelled or restarted search never prints
      # the same turn's report twice.
      if task['report']:
        sys.stdout.write('\n'.join(task['report']) + '\n')
        sys.stdout.flush()
      self._apply_ai_decision(task['result'])
    elif time.monotonic() - task['started'] >= AI_THINKING_DELAY:
      self.game.message = f'{self.game.player.name} is thinking'
    self._sync_thinking_controls()

  def _run_ai_turn(self):
    """Compute and apply the AI decision synchronously."""
    self._apply_ai_decision(self.game.player.decision(self.game))

  def _apply_ai_decision(self, decisions):
    game = self.game
    if game.message.endswith(' is thinking'):
      # Drop a stale notice even when the decision below turns out to be
      # a no-op and never writes a new message.
      game.message = ''
    winner = game.winner()
    if winner is not None:
      self._finish_game(winner.name + ' wins', winner=winner)
      return
    game.animate = True
    skill_choice = decisions['skill']
    if skill_choice is not None:
      game.whichSkill = skill_choice[0]
      target0 = self._skill_target_position(skill_choice[1])
      if game.whichSkill == '404':
        target1 = self._skill_target_position(skill_choice[2])
        game.skillUsed = game.apply_skill('404', target0, target1, skill_choice[3])
      else:
        game.skillUsed = game.apply_skill(game.whichSkill, target0)
      game.whichSkill = None
      if game.skillUsed:
        print(game.message, flush=True)
      else:
        game.animate = False
      return

    move = decisions['move']
    if move is None:
      game.animate = False
      return
    piece = game.board.squares[move.start_row][move.start_col].piece
    if game.apply_move(move):
      game.move = game.gamelog[game.turn - 1]
      game.move_piece = piece
      game.moveMade = True
      print(game.message, flush=True)
    else:
      game.animate = False

  def _skill_target_position(self, target):
    if (isinstance(target, (tuple, list)) and len(target) == 2 and
        all(type(value) is int for value in target)):
      return tuple(target)
    return self.game.board.position_of(target)

  def _finish_action(self):
    game = self.game
    if game.moveMade:
      if game.animate:
        game.animateMove(self.screen, game.move, game.move_piece)
      game.move = None
      game.move_piece = None
      game.animate = False
      game.moveMade = False
    elif game.skillUsed:
      # apply_skill advances the turn; the player who just used ZA is enemy.
      if game.animate and game.skill_404_animation is not None:
        game.animate404(self.screen, *game.skill_404_animation)
      elif game.animate and game.gamelog.get(game.turn - 1) == 'za':
        record = game.enemy.skills['za'].log[-1]
        game.animateMove(self.screen, record.move, record.moved_piece,
                         rush=True)
      game.skill_404_animation = None
      game.whichSkill = None
      game.useSkill = False
      game.undoSkill = False
      game.skillUsed = False
      game.animate = False

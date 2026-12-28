"""Headless pygame checks kept isolated from headless core import tests."""

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest


def exercise_launcher():
  import runpy
  from unittest.mock import patch
  from tools import play

  def human_setup(screen, player, clock, *, initial_skills=None):
    skills = initial_skills or player.ruleset.select_skills()
    return 'vvvvllll', skills

  for argv, ruleset, skills in (
      (['play', '--ruleset', 'classic', '--opponent', 'human'],
       'classic', ('lb', 'fw', 'vc', '404')),
      (['play', '--ruleset', 'modern', '--opponent', 'human'],
       'modern', ('lb', 'fw', 'sb', 'za', '404')),
      (['play', '--ruleset', 'modern', '--opponent', 'recursion',
        '--skills', 'lb,fw,rv,za,sb'],
       'modern', ('lb', 'fw', 'rv', 'za', 'sb')),
  ):
    def check_game(main):
      assert main.game.ruleset.name == ruleset
      assert main.game.Yellow.selected_skills == skills
      assert main.game.Yellow.pieceInit == 'vvvvllll'
      assert len(main.game.Blue.selected_skills) == main.game.ruleset.selected_count
      if '--skills' in argv or ruleset == 'classic' or '--opponent' in argv and argv[-1] == 'human':
        assert main.game.Blue.selected_skills == skills
      main.game.DrawGameState(main.screen)

    with patch.object(sys, 'argv', argv), \
         patch.object(play.Main, 'Gback', check_game), \
         patch('modules.ui.main.choose_human_opening', side_effect=human_setup), \
         patch('modules.ui.main.wait_for_player'):
      play.main()

  def check_entry(main):
    assert main.game.ruleset.name == 'modern'
    assert main.game.Yellow.ruleset == main.game.Blue.ruleset
    assert main.game.Yellow.pieceInit == 'vvvvllll'
    assert len(main.game.Blue.selected_skills) == 5
    main.game.DrawGameState(main.screen)

  with patch.object(play.Main, 'Gback', check_entry), \
       patch('modules.ui.main.choose_human_opening', side_effect=human_setup):
    runpy.run_path('Rai-Net.py', run_name='__main__')


def exercise_opening_setup():
  from unittest.mock import patch
  import pygame as py
  from modules.core.player import Player
  from modules.ui.main import Main
  from modules.ui.setup import (OpeningSelection, SKILL_RECTS, SLOT_RECTS,
                                choose_human_opening, slot_rects)

  state = OpeningSelection('modern')
  state.click_piece(0)
  assert state.pieces[0] == 'l'
  state.click_piece(0)
  assert state.pieces[0] == 'v'
  state.click_piece(0)
  assert state.pieces[0] is None
  for index in range(4):
    state.click_piece(index)
  state.click_piece(4)
  assert state.pieces[4] == 'v'  # four Links are already selected
  for index in range(5, 8):
    state.click_piece(index)
  state.click_piece(0)
  assert state.pieces[0] is None  # a fifth Virus is unavailable
  state.click_piece(0)
  assert state.pieces[0] == 'l'
  for name in ('lb', 'fw', 'sb', 'za', '404'):
    state.click_skill(name)
  assert state.ready
  assert state.result() == ('llllvvvv', ('lb', 'fw', 'sb', 'za', '404'))

  assert [rect[1] for rect in SLOT_RECTS] == [300, 300, 300, 205, 205, 300, 300, 300]
  assert [rect[1] for rect in slot_rects('blue')] == [205, 205, 205, 300, 300, 205, 205, 205]
  assert [rect[0] for rect in SLOT_RECTS] == [38 + index * 84 for index in range(8)]
  assert all(not py.Rect(slot).colliderect(py.Rect(skill))
             for color in ('yellow', 'blue')
             for slot in slot_rects(color) for skill in SKILL_RECTS)

  py.init()
  screen = py.display.set_mode((750, 960))
  clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                           pos=py.Rect(rect).center) for rect in SLOT_RECTS]
  clicks += [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(SKILL_RECTS[index]).center)
             for index in range(5)]
  clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
  with patch('pygame.event.get', return_value=clicks):
    pieces, skills = choose_human_opening(
      screen, Player('modern', 'Yellow', 'yellow'))
  assert pieces == 'llllvvvv'
  assert skills == ('lb', 'fw', 'vc', '404', 'rv')

  blue_clicks = []
  for index, rect in enumerate(slot_rects('blue')):
    click = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                           pos=py.Rect(rect).center)
    blue_clicks.append(click)
    if index >= 4:
      blue_clicks.append(click)
  blue_clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
  with patch('pygame.event.get', return_value=blue_clicks):
    pieces, skills = choose_human_opening(
      screen, Player('classic', 'Blue', 'blue'))
  assert pieces == 'llllvvvv'
  assert skills == ('lb', 'fw', 'vc', '404')

  with patch('modules.ui.main.choose_human_opening',
             side_effect=[('vvvvllll', ('lb', 'fw', 'vc', '404', 'rv')),
                          ('llllvvvv', ('lb', 'fw', 'sb', 'za', '404'))]), \
       patch('modules.ui.main.wait_for_player') as handoff:
    main = Main(Player('modern', 'Yellow', 'yellow'),
                Player('modern', 'Blue', 'blue'), setup=True)
  handoff.assert_called_once()
  assert main.game.Yellow.pieceInit == 'vvvvllll'
  assert main.game.Blue.pieceInit == 'llllvvvv'
  assert tuple(main.game.Yellow.skills) == ('lb', 'fw', 'vc', '404', 'rv')


def exercise_skill_bar():
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('modern', None, 'yellow', 'llllvvvv'),
              Player('modern', None, 'blue', 'vvvvllll'),
              view='yellow')
  game = main.game
  main.human_input.handle_click((670, 488), 'yellow')  # LB
  main.human_input.handle_click((40, 663), 'yellow')   # a1
  assert game.board.squares[8][0].piece.lb
  main._finish_action()
  game.next_player()  # skip the other player for this input check

  main.human_input.handle_click((670, 628), 'yellow')  # SB
  main.human_input.handle_click((40, 663), 'yellow')
  assert game.board.squares[8][0].piece.sb
  assert not game.board.squares[8][0].piece.lb
  main._finish_action()
  game.next_player()

  main.human_input.handle_click((670, 698), 'yellow')  # ZA
  main.human_input.handle_click((40, 663), 'yellow')   # a1
  assert game.board.squares[5][0].piece is not None
  assert game.Yellow.skills['za'].used
  main._finish_action()
  assert not game.animate
  game.DrawGameState(main.screen)


def exercise_wall_and_log():
  from modules.core.move import Move
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('modern', None, 'yellow', 'llllvvvv'),
              Player('modern', None, 'blue', 'vvvvllll'),
              view='yellow')
  game = main.game
  game.DrawGameState(main.screen)
  game.drawText(main.screen, game.message)

  main.human_input.handle_click((670, 558), 'yellow')  # FW
  assert game.whichSkill == 'fw'
  main.human_input.handle_click((40, 663), 'yellow')  # own piece at a1
  assert game.board.squares[8][0].has_ally_fw('yellow')
  assert game.board.squares[8][0].has_ally_piece('yellow')
  main._finish_action()
  game.DrawGameState(main.screen)

  assert game.apply_move(Move((1, 0), (2, 0)))
  assert game.message == 'blue Moved: a8 → a7'
  output = io.StringIO()
  with contextlib.redirect_stdout(output):
    main._print_game_info()
  assert '1.fw' in output.getvalue()
  assert '2.a8 → a7' in output.getvalue()


def exercise_ai_zero_day():
  from modules.AI.recursion import Recursion
  from modules.core.piece import Virus
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Recursion('modern', 'Null', 'yellow', 'llllvvvv', depth=1),
              Player('modern', None, 'blue', 'vvvvllll'), view='yellow')
  game = main.game
  for row in game.board.squares:
    for square in row:
      if square.has_ally_piece('yellow'):
        square.piece = None
  game.board.squares[8][0].piece = Virus('yellow', sb=True, sb_captured=True)
  game.board.squares[6][0].piece = Virus('blue')

  main._run_ai_turn()
  assert game.skillUsed
  assert game.Yellow.skills['za'].used
  assert game.turn == 2


class ModernUiTests(unittest.TestCase):
  def _run_case(self, name):
    env = os.environ.copy()
    env['SDL_VIDEODRIVER'] = 'dummy'
    env['SDL_AUDIODRIVER'] = 'dummy'
    result = subprocess.run([sys.executable, __file__, name],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, check=False)
    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

  def test_modern_skill_bar_routes_lb_sandbox_and_zero_day(self):
    self._run_case('skills')

  def test_opening_setup_uses_legal_core_configuration(self):
    self._run_case('opening')

  def test_versioned_launcher_constructs_pvp_and_pve(self):
    self._run_case('launcher')

  def test_modern_wall_click_render_and_coordinate_log(self):
    self._run_case('wall')

  def test_modern_recursion_zero_day_reaches_game_core(self):
    self._run_case('ai-za')


if __name__ == '__main__':
  sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
  if len(sys.argv) == 2 and sys.argv[1] == 'opening':
    exercise_opening_setup()
  elif len(sys.argv) == 2 and sys.argv[1] == 'skills':
    exercise_skill_bar()
  elif len(sys.argv) == 2 and sys.argv[1] == 'wall':
    exercise_wall_and_log()
  elif len(sys.argv) == 2 and sys.argv[1] == 'launcher':
    exercise_launcher()
  elif len(sys.argv) == 2 and sys.argv[1] == 'ai-za':
    exercise_ai_zero_day()
  else:
    unittest.main()

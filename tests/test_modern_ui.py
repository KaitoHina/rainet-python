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
      assert main.game.Blue.selected_skills == skills
      main.game.DrawGameState(main.screen)

    with patch.object(sys, 'argv', argv), patch.object(play.Main, 'Gback', check_game):
      play.main()

  def check_entry(main):
    assert main.game.ruleset.name == 'modern'
    assert main.game.Yellow.ruleset == main.game.Blue.ruleset
    main.game.DrawGameState(main.screen)

  with patch.object(play.Main, 'Gback', check_entry):
    runpy.run_path('Rai-Net.py', run_name='__main__')


def exercise_skill_bar():
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('yellow', 'llllvvvv', ruleset='modern'),
              Player('blue', 'vvvvllll', ruleset='modern'),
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
  main.human_input.handle_click((40, 523), 'yellow')   # a3
  assert game.board.squares[6][0].piece is not None
  assert game.Yellow.skills['za'].used
  game.DrawGameState(main.screen)


def exercise_wall_and_log():
  from modules.core.move import Move
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('yellow', 'llllvvvv', ruleset='modern'),
              Player('blue', 'vvvvllll', ruleset='modern'),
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

  main = Main(Recursion('yellow', 'llllvvvv', depth=1, ruleset='modern'),
              Player('blue', 'vvvvllll', ruleset='modern'), view='yellow')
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

  def test_versioned_launcher_constructs_pvp_and_pve(self):
    self._run_case('launcher')

  def test_modern_wall_click_render_and_coordinate_log(self):
    self._run_case('wall')

  def test_modern_recursion_zero_day_reaches_game_core(self):
    self._run_case('ai-za')


if __name__ == '__main__':
  sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
  if len(sys.argv) == 2 and sys.argv[1] == 'skills':
    exercise_skill_bar()
  elif len(sys.argv) == 2 and sys.argv[1] == 'wall':
    exercise_wall_and_log()
  elif len(sys.argv) == 2 and sys.argv[1] == 'launcher':
    exercise_launcher()
  elif len(sys.argv) == 2 and sys.argv[1] == 'ai-za':
    exercise_ai_zero_day()
  else:
    unittest.main()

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

  for argv, ruleset, skills, opponent in (
      (['play', '--ruleset', 'classic', '--opponent', 'human'],
       'classic', None, 'human'),
      (['play', '--ruleset', 'modern', '--opponent', 'recursion',
        '--skills', 'lb,fw,rv,za,sb'],
       'modern', ('lb', 'fw', 'rv', 'za', 'sb'), 'recursion'),
  ):
    with patch.object(sys, 'argv', argv), patch.object(play, 'run_menu') as run:
      play.main()
    args, kwargs = run.call_args
    assert args[0].name == ruleset
    assert kwargs['selected_skills'] == skills
    assert kwargs['initial_opponent'] == opponent

  with patch('modules.ui.menu.run_menu') as run:
    runpy.run_path('Rai-Net.py', run_name='__main__')
  # The launcher may rely on run_menu's modern default or pass it explicitly.
  run.assert_called_once()


def exercise_opening_setup():
  from unittest.mock import patch
  import pygame as py
  from modules.core.player import Player
  from modules.ui.main import Main
  from modules.ui.opening.setup import (OpeningSelection, SKILL_RECTS, SLOT_RECTS,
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

  assert [rect[1] for rect in SLOT_RECTS] == [269, 269, 269, 174, 174, 269, 269, 269]
  assert [rect[1] for rect in slot_rects('blue')] == [174, 174, 174, 269, 269, 174, 174, 174]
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
  assert game.message == 'blue Moved: (1, 0) → (2, 0)'
  output = io.StringIO()
  with contextlib.redirect_stdout(output):
    main._print_game_info()
  assert '1.fw' in output.getvalue()
  assert '2.(1, 0) → (2, 0)' in output.getvalue()


def exercise_ai_zero_day():
  from ai.recursion import Recursion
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


def exercise_hidden_cards_status_and_keys():
  from unittest.mock import patch

  import pygame as py

  from modules.core.const import IMAGES
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('modern', 'Yellow', 'yellow', 'llllvvvv',
                     ('lb', 'fw', 'sb', 'za', '404')),
              Player('modern', 'Blue', 'blue', 'vvvvllll',
                     ('lb', 'fw', 'vc', 'rv', 'za')),
              view='yellow')
  game = main.game

  class SpySurface:
    def __init__(self):
      self.images = []

    def blit(self, image, destination):
      self.images.append(image)

  piece = game.board.squares[8][0].piece
  piece.sb = True
  assert IMAGES['sandbox_unlocked'].get_alpha() == 140
  assert IMAGES['sandbox_locked'].get_alpha() == 140
  spy = SpySurface()
  game.drawPiece(spy, 8, 0, piece, drawStatus=True)
  assert any(image is IMAGES['sandbox_locked'] for image in spy.images)
  piece.sb_captured = True
  spy = SpySurface()
  game.drawPiece(spy, 8, 0, piece, drawStatus=True)
  assert any(image is IMAGES['sandbox_locked'] for image in spy.images)
  piece.sb = False
  piece.rv_unlocked = True
  spy = SpySurface()
  game.drawPiece(spy, 8, 0, piece, drawStatus=True)
  assert any(image is IMAGES['sandbox_unlocked'] for image in spy.images)

  spy = SpySurface()
  game.drawSkills(spy, game.Yellow, game.Blue)
  assert sum(image is IMAGES['blue_skill_back'] for image in spy.images) == 5
  assert not any(image is IMAGES['blue_vc'] for image in spy.images)

  assert main._handle_event(py.event.Event(py.KEYDOWN, key=py.K_v)) is False
  assert main.view == game.view == 'blue'
  spy = SpySurface()
  game.drawSkills(spy, game.Yellow, game.Blue)
  assert sum(image is IMAGES['yellow_skill_back'] for image in spy.images) == 5
  assert main._handle_key(py.K_c) is False
  assert main.cheat and main.view == game.view == 'god_blue'
  assert main._handle_key(py.K_c) is False
  assert not main.cheat and main.view == game.view == 'blue'

  canvas = py.Surface((750, 960))
  canvas.fill((7, 8, 9))
  game.drawText(canvas, 'A very long notification ' * 30)
  assert canvas.get_at((700, 37))[:3] == (7, 8, 9)
  assert canvas.get_at((14, 37))[:3] == (7, 8, 9)
  canvas.set_colorkey((7, 8, 9))
  assert canvas.get_bounding_rect().width > 0

  with patch('modules.ui.main.print_board') as print_board:
    main._handle_key(py.K_b)
    print_board.assert_called_once_with(game, 'blue')
  with contextlib.redirect_stdout(io.StringIO()) as output:
    main._handle_key(py.K_i)
  assert '[hidden skills]' in output.getvalue()

  piece.sb = False
  piece.sb_captured = False
  assert game.apply_skill('lb', (8, 0))
  main._handle_key(py.K_z)
  assert game.turn == 1
  with patch('modules.ui.main.os.system'):
    assert main._handle_key(py.K_r)
  assert game.turn == 1


def exercise_revealed_enemy_skills():
  from unittest.mock import patch
  from modules.core.const import IMAGES
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('modern', 'Yellow', 'yellow', 'llllvvvv'),
              Player('modern', 'Blue', 'blue', 'vvvvllll'), view='yellow')
  game = main.game

  class SpySurface:
    def __init__(self):
      self.images = []

    def blit(self, image, destination):
      self.images.append(image)

  def drawn_images():
    surface = SpySurface()
    with patch('modules.ui.render.py.draw.line'):
      game.drawSkills(surface, game.Yellow, game.Blue)
    return surface.images

  assert sum(image is IMAGES['blue_skill_back'] for image in drawn_images()) == 5
  assert game.apply_skill('lb', (8, 0))
  assert not game.apply_skill('lb', (8, 0))  # blue cannot target yellow
  assert sum(image is IMAGES['blue_skill_back'] for image in drawn_images()) == 5
  assert game.apply_skill('lb', (1, 0))
  images = drawn_images()
  assert any(image is IMAGES['blue_lb'] for image in images)
  assert sum(image is IMAGES['blue_skill_back'] for image in images) == 4
  assert game.apply_move(game.legal_moves()[0])
  assert game.apply_skill('lb', (1, 0))  # remove LB
  assert not game.Blue.skills['lb'].used
  assert any(image is IMAGES['blue_lb'] for image in drawn_images())
  game.undo()
  game.undo()
  game.undo()  # undo the first use; the reveal is taken back too
  assert sum(image is IMAGES['blue_skill_back'] for image in drawn_images()) == 5

  game.view = 'blue'
  images = drawn_images()
  assert any(image is IMAGES['yellow_lb'] for image in images)
  assert sum(image is IMAGES['yellow_skill_back'] for image in images) == 4
  game.reset(game.Yellow, game.Blue)
  assert sum(image is IMAGES['yellow_skill_back'] for image in drawn_images()) == 5

def exercise_selection_and_404_preview():
  from unittest.mock import Mock, patch
  import pygame as py
  from modules.core.player import Player
  from modules.ui.main import Main

  main = Main(Player('modern', None, 'yellow', 'llllvvvv'),
              Player('modern', None, 'blue', 'llllvvvv'), view='yellow')
  game = main.game
  game.clicker.saveInitial(8, 0)
  game.clicker.selectPiece(game.board.squares[8][0].piece, [])
  canvas = py.Surface((750, 960))
  game.showMoves(canvas)
  assert canvas.get_at((64, 655))[:3] == (235, 53, 65)
  game.clicker.unselectPiece()

  game.next_player()
  first = game.board.squares[1][0].piece
  first.checked = True
  assert game.apply_skill('404', (1, 0), (1, 1), False)
  preview = game.skill_404_animation
  assert not first.checked
  assert preview[5].checked
  draw_piece = Mock()
  with patch.object(game, 'DrawGameState'), patch.object(game, 'drawPiece', draw_piece), \
       patch.object(game, 'drawText'), patch('modules.ui.render.py.display.flip'), \
       patch('modules.ui.render.py.time.Clock'):
    game.animate404(canvas, *preview)
  assert draw_piece.call_args_list[0].args[3].checked
  assert not draw_piece.call_args_list[240].args[3].checked


def exercise_rv_art_and_red_selection():
  import pygame as py
  from modules.core.const import IMAGES, PIECE_SIZE
  from modules.core.player import Player
  from modules.ui.main import Main

  skills = ('rv', 'lb', 'fw', 'za', '404')
  main = Main(Player('modern', 'Yellow', 'yellow', 'llllvvvv', skills),
              Player('modern', 'Blue', 'blue', 'vvvvllll', skills),
              view='yellow')
  game = main.game
  for color, prefix in (('yellow', 'G'), ('blue', 'B')):
    source = py.image.load(
      f'assets/reference_apk/{prefix}randomverification.png')
    expected = py.transform.scale(source, (PIECE_SIZE, PIECE_SIZE))
    assert py.image.tobytes(IMAGES[color + '_rv'], 'RGBA') == \
           py.image.tobytes(expected, 'RGBA')

  class SpySurface:
    def __init__(self):
      self.images = []

    def blit(self, image, destination):
      self.images.append(image)

  assert game.apply_skill('rv', (8, 0))
  spy = SpySurface()
  game.drawSquare(spy)
  owner_markers = [image for image in spy.images
                   if image.get_size() == IMAGES['rv_marker'].get_size()]
  assert len(owner_markers) == 8
  assert sorted(image.get_alpha() for image in owner_markers) == [65] * 7 + [210]
  # Rabbit head renders beneath pieces; only the RV border renders above pieces.
  marker_indices = [i for i, image in enumerate(spy.images)
                    if image.get_size() == IMAGES['rv_marker'].get_size()]
  frame_indices = [i for i, image in enumerate(spy.images)
                   if image.get_size() == IMAGES['rv_frame'].get_size()]
  piece_indices = [i for i, image in enumerate(spy.images)
                   if image.get_size() == (63, 63)]
  assert len(frame_indices) == 8
  assert len(piece_indices) == 16
  assert max(marker_indices) < min(piece_indices)
  assert max(piece_indices) < min(frame_indices)
  game.view = 'blue'
  spy = SpySurface()
  game.drawSquare(spy)
  enemy_markers = [image for image in spy.images
                   if image.get_size() == IMAGES['rv_marker'].get_size()]
  assert len(enemy_markers) == 8
  assert {image.get_alpha() for image in enemy_markers} == {191}
  game.view = 'yellow'
  game.next_player()  # Return to yellow for the selected-skill border check.

  canvas = py.Surface((750, 960))
  game.useSkill = True
  game.whichSkill = 'rv'
  game.drawSkills(canvas, game.Yellow, game.Blue)
  assert canvas.get_at((690, 450))[:3] == (235, 53, 65)

  game.useSkill = False
  game.clicker.saveInitial(8, 0)
  game.clicker.selectPiece(game.board.squares[8][0].piece, [])
  canvas.fill((0, 0, 0))
  game.showMoves(canvas)
  assert canvas.get_at((64, 655))[:3] == (235, 53, 65)
  game.clicker.unselectPiece()

  game.useSkill = True
  game.whichSkill = 'za'
  canvas.fill((0, 0, 0))
  game.showMoves(canvas)
  assert canvas.get_at((64, 655))[:3] == (235, 53, 65)

  game.whichSkill = '404'
  game.clicker.savePlayerClicks(8, 0)
  canvas.fill((0, 0, 0))
  game.showMoves(canvas)
  assert canvas.get_at((64, 655))[:3] == (235, 53, 65)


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

  def test_modern_status_hidden_cards_notification_and_keys(self):
    self._run_case('visual-status-keys')

  def test_used_enemy_skills_remain_revealed_until_reset(self):
    self._run_case('revealed-skills')

  def test_red_selection_and_404_preserves_reveal_during_preview(self):
    self._run_case('selection-404')

  def test_rv_art_and_red_selection(self):
    self._run_case('rv-art-red-selection')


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
  elif len(sys.argv) == 2 and sys.argv[1] == 'visual-status-keys':
    exercise_hidden_cards_status_and_keys()
  elif len(sys.argv) == 2 and sys.argv[1] == 'revealed-skills':
    exercise_revealed_enemy_skills()
  elif len(sys.argv) == 2 and sys.argv[1] == 'selection-404':
    exercise_selection_and_404_preview()
  elif len(sys.argv) == 2 and sys.argv[1] == 'rv-art-red-selection':
    exercise_rv_art_and_red_selection()
  else:
    unittest.main()

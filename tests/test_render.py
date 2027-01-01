import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from modules.core.move import Move
from modules.core.piece import Link
from modules.core.player import Player


class RenderTests(unittest.TestCase):
  def test_404_skill_border_stays_with_actor_after_turn_changes(self):
    render = importlib.import_module('modules.ui.render')
    from modules.core.const import IMAGES, PIECE_SIZE, SQ_SIZE
    from modules.ui.battle.skill_slots import skill_slots

    for ruleset in ('classic', 'modern'):
      for color in ('yellow', 'blue'):
        for view in ('yellow', 'blue', 'god', 'god_blue'):
          for swap in (False, True):
            with self.subTest(ruleset=ruleset, color=color, view=view, swap=swap):
              yellow_skills = ('lb', 'fw', 'sb', 'za', '404')
              blue_skills = ('404', 'vc', 'fw', 'lb', 'rv')
              game = render.RenderGame(
                Player(ruleset, 'Yellow', 'yellow', 'vvvvllll',
                       yellow_skills if ruleset == 'modern' else None),
                Player(ruleset, 'Blue', 'blue', 'vvvvllll',
                       blue_skills if ruleset == 'modern' else None), view=view)
              if color == 'blue':
                game.next_player()
              actor, opponent = game.player, game.enemy
              # Reproduce the screenshot with the opponent's 404 visible.
              opponent.skills['404'].used = True
              game.revealed_skills[opponent.color].add('404')
              game.whichSkill, game.useSkill = '404', True
              row = next(row for row, name in skill_slots(actor).items()
                         if name == '404')
              screen_row = 9 - row if view in ('blue', 'god_blue') else row
              expected = (38 + 9 * SQ_SIZE - 3,
                          103 + screen_row * SQ_SIZE - 3,
                          PIECE_SIZE + 6, PIECE_SIZE + 6)
              fake_images = {
                f'{p.color}_{name}': MagicMock()
                for p in game.players for name in (*p.skills, 'skill_back')}
              pygame_stub, surface = MagicMock(), MagicMock()
              with patch.dict(IMAGES, fake_images), \
                   patch.object(render, 'py', pygame_stub):
                game.drawSkills(surface, game.Yellow, game.Blue)
                if ruleset == 'modern' and view in ('yellow', 'blue') and color != view:
                  pygame_stub.draw.rect.assert_not_called()
                else:
                  pygame_stub.draw.rect.assert_called_once()
                  self.assertEqual(pygame_stub.draw.rect.call_args.args[2], expected)
                start_row = 8 if color == 'yellow' else 1
                game.skillUsed = game.apply_skill(
                  '404', (start_row, 0), (start_row, 1), swap)
                self.assertTrue(game.skillUsed)
                self.assertIs(game.player, opponent)
                pygame_stub.draw.rect.reset_mock()
                game.drawSkills(surface, game.Yellow, game.Blue)
                pygame_stub.draw.rect.assert_called_once()
                self.assertEqual(pygame_stub.draw.rect.call_args.args[2], expected)
                game.useSkill = False
                pygame_stub.draw.rect.reset_mock()
                game.drawSkills(surface, game.Yellow, game.Blue)
                pygame_stub.draw.rect.assert_not_called()

  def test_404_swap_records_piece_paths_for_animation(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      from modules.ui.render import RenderGame

    game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'),
                      Player('classic', None, 'blue', 'vvvvllll'))
    piece0 = game.board.squares[8][0].piece
    piece1 = game.board.squares[8][1].piece

    self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), True))

    self.assertIs(game.board.squares[8][0].piece, piece1)
    self.assertIs(game.board.squares[8][1].piece, piece0)
    self.assertEqual(game.skill_404_animation[:2], ((8, 0), (8, 1)))
    self.assertIs(game.skill_404_animation[2], piece0)
    self.assertIs(game.skill_404_animation[3], piece1)
    self.assertTrue(game.skill_404_animation[4])
    self.assertTrue(game.animate)

  def test_404_no_swap_still_shuffles_animation_and_keeps_positions(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      from modules.ui.render import RenderGame

    game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'),
                      Player('classic', None, 'blue', 'vvvvllll'))
    piece0 = game.board.squares[8][0].piece
    piece1 = game.board.squares[8][1].piece
    piece0.checked = True
    piece1.lb = True

    self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), False))

    self.assertIs(game.board.squares[8][0].piece, piece0)
    self.assertIs(game.board.squares[8][1].piece, piece1)
    self.assertFalse(piece0.checked)
    self.assertTrue(piece1.lb)
    self.assertFalse(game.skill_404_animation[4])
    self.assertTrue(game.animate)

  def test_404_animation_holds_selected_pieces_before_shuffling(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      render = importlib.import_module('modules.ui.render')
    RenderGame = render.RenderGame

    for swap in (False, True):
      with self.subTest(swap=swap):
        game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'),
                          Player('classic', None, 'blue', 'vvvvllll'))
        self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), swap))
        pygame_stub = MagicMock()
        with (patch.object(game, 'DrawGameState'),
              patch.object(game, 'drawPiece') as draw_piece,
              patch.object(game, 'drawText'),
              patch.object(render, 'present'),
              patch.object(render, 'py', pygame_stub)):
          game.animate404(object(), *game.skill_404_animation)

        positions = [call.args[1:3] for call in draw_piece.call_args_list]
        self.assertEqual(positions[:242], [(8, 0), (8, 1)] * 121)
        self.assertNotEqual(positions[242:244], [(8, 0), (8, 1)])
        self.assertEqual(pygame_stub.time.Clock.return_value.tick.call_count,
                         175)
        pygame_stub.time.Clock.return_value.tick.assert_called_with(60)

  def test_404_animation_hides_swap_choice_from_every_view(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      render = importlib.import_module('modules.ui.render')
    RenderGame = render.RenderGame

    for view in ('yellow', 'blue', 'god', 'god_blue'):
      with self.subTest(view=view):
        traces = {}
        for swap in (False, True):
          game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'),
                            Player('classic', None, 'blue', 'vvvvllll'),
                            view=view)
          piece0 = game.board.squares[8][0].piece
          piece0.checked = True
          self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), swap))
          pygame_stub = MagicMock()
          with (patch.object(game, 'DrawGameState'),
                patch.object(game, 'drawPiece') as draw_piece,
                patch.object(game, 'drawText'),
                patch.object(render, 'present'),
                patch.object(render, 'py', pygame_stub)):
            game.animate404(object(), *game.skill_404_animation)
          moving = draw_piece.call_args_list[240:]
          pair_positions = [tuple(sorted((moving[i].args[1:3],
                                          moving[i + 1].args[1:3])))
                            for i in range(0, len(moving), 2)]
          traces[swap] = (
            pair_positions,
            sorted(call.args[3].texture for call in moving),
            [call.kwargs.get('drawStatus', False) for call in moving],
            [call.args[1:] for call in pygame_stub.draw.circle.call_args_list],
          )

        self.assertEqual(traces[False], traces[True])
        positions, textures, draw_status, circles = traces[False]
        # Moving pieces are card backs with no status badges in every view.
        self.assertTrue(all('unknown' in texture for texture in textures))
        self.assertFalse(any(draw_status))
        # Both pieces collapse onto the exact same center point and hold.
        for frame in range(13, 20):
          self.assertEqual(positions[frame],
                           ((4.5, 4.0), (4.5, 4.0)))
        # A short card shuffle orbits around the center, then they separate.
        for frame in range(21, 34):
          self.assertTrue(all(position != (4.5, 4.0)
                              for position in positions[frame]))
        row = 1 if view in ('blue', 'god_blue') else 8
        self.assertEqual(positions[-1], ((row, 0), (row, 1)))

  def test_animation_draws_moving_piece_once_at_interpolated_position(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      from modules.ui.render import RenderGame

    for entering_server in (False, True):
      with self.subTest(entering_server=entering_server):
        game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
        if entering_server:
          piece = Link('yellow')
          start = game.board.squares[1][3]
          start.piece = piece
          end = game.board.squares[0][3]
        else:
          start = game.board.squares[8][0]
          piece = start.piece
          end = game.board.squares[7][0]
        move = Move((start.row, start.col), (end.row, end.col))
        self.assertTrue(game.apply_move(move))
        with patch.object(game, 'drawPiece') as draw_piece:
          game.drawSquare(object(), piece, 4.5, 2.5)

        moving_calls = [call for call in draw_piece.call_args_list
                        if call.args[3] is piece]
        self.assertEqual(len(moving_calls), 1)
        self.assertEqual(moving_calls[0].args[1:3], (4.5, 2.5))

  def test_reusable_skills_darken_without_cross_while_one_shot_skills_cross_out(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      render = importlib.import_module('modules.ui.render')
    RenderGame = render.RenderGame
    from modules.core.const import IMAGES

    game = RenderGame(Player('classic', None, 'yellow', 'vvvvllll'),
                      Player('classic', None, 'blue', 'vvvvllll'))
    fake_images = {}
    for player in game.players:
      for name in player.skills:
        fake_images[f'{player.color}_{name}'] = MagicMock()

    game.Yellow.skills['lb'].used = True
    game.Yellow.skills['fw'].used = True
    pygame_stub = MagicMock()
    surface = MagicMock()
    with patch.dict(IMAGES, fake_images, clear=False), \
         patch.object(render, 'py', pygame_stub):
      game.drawSkills(surface, game.Yellow, game.Blue)
    fake_images['yellow_lb'].set_alpha.assert_called_with(100)
    fake_images['yellow_fw'].set_alpha.assert_called_with(100)
    pygame_stub.draw.line.assert_not_called()

    game.Yellow.skills['vc'].used = True
    with patch.dict(IMAGES, fake_images, clear=False), \
         patch.object(render, 'py', pygame_stub):
      game.drawSkills(surface, game.Yellow, game.Blue)
    fake_images['yellow_vc'].set_alpha.assert_called_with(100)
    self.assertEqual(pygame_stub.draw.line.call_count, 2)

  def test_bottom_bar_highlights_active_turn_border_and_stops_on_game_over(self):
    with patch.dict(sys.modules, {'pygame': types.ModuleType('pygame')}):
      render = importlib.import_module('modules.ui.render')
    RenderGame = render.RenderGame

    game = RenderGame(Player('classic', 'Yellow', 'yellow', 'vvvvllll'),
                      Player('classic', 'Blue', 'blue', 'vvvvllll'),
                      view='yellow')
    pygame_stub = MagicMock()
    surface = MagicMock()
    with patch.object(render, 'py', pygame_stub), \
         patch.object(render, '_draw_score_name'):
      game.drawGameInfo(surface, game.Yellow, game.Blue)
      self.assertEqual(pygame_stub.draw.polygon.call_count, 1)
      self.assertEqual(pygame_stub.draw.polygon.call_args.args[1:],
                       (render.TURN_BORDER_COLOR,
                        render.LEFT_TURN_POLYGON,
                        render.TURN_BORDER_WIDTH))

      # Switching to Blue's turn moves the border to the right half.
      pygame_stub.draw.polygon.reset_mock()
      game.next_player()
      game.drawGameInfo(surface, game.Yellow, game.Blue)
      self.assertEqual(pygame_stub.draw.polygon.call_args_list[-1].args[2],
                       render.RIGHT_TURN_POLYGON)

      # Blue view puts Blue on the left, so Blue's turn highlights the left half.
      game.view = 'blue'
      game.drawGameInfo(surface, game.Yellow, game.Blue)
      self.assertEqual(pygame_stub.draw.polygon.call_args_list[-1].args[2],
                       render.LEFT_TURN_POLYGON)

      # Game over stops drawing the turn border.
      pygame_stub.draw.polygon.reset_mock()
      game.gameOver = True
      game.drawGameInfo(surface, game.Yellow, game.Blue)
      pygame_stub.draw.polygon.assert_not_called()

"""Headless pygame checks for the modern rules in the real input/render path."""

import contextlib
import io
import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from modules.core.move import Move
from modules.core.player import Player
from modules.ui.main import Main


class ModernUiTests(unittest.TestCase):
  def test_modern_skill_bar_routes_lb_sandbox_and_zero_day(self):
    main = Main(Player('yellow', 'llllvvvv', ruleset='modern'),
                Player('blue', 'vvvvllll', ruleset='modern'),
                view='yellow')
    game = main.game
    main.human_input.handle_click((670, 488), 'yellow')  # LB
    main.human_input.handle_click((40, 663), 'yellow')   # a1
    self.assertTrue(game.board.squares[8][0].piece.lb)
    main._finish_action()
    game.next_player()  # skip the other player for this input check

    main.human_input.handle_click((670, 628), 'yellow')  # SB
    main.human_input.handle_click((40, 663), 'yellow')
    self.assertTrue(game.board.squares[8][0].piece.sb)
    self.assertFalse(game.board.squares[8][0].piece.lb)
    main._finish_action()
    game.next_player()

    main.human_input.handle_click((670, 698), 'yellow')  # ZA
    main.human_input.handle_click((40, 663), 'yellow')   # a1
    main.human_input.handle_click((40, 523), 'yellow')   # a3
    self.assertIsNotNone(game.board.squares[6][0].piece)
    self.assertTrue(game.Yellow.skills['za'].used)
    game.DrawGameState(main.screen)

  def test_modern_wall_click_render_and_coordinate_log(self):
    main = Main(Player('yellow', 'llllvvvv', ruleset='modern'),
                Player('blue', 'vvvvllll', ruleset='modern'),
                view='yellow')
    game = main.game
    game.DrawGameState(main.screen)
    game.drawText(main.screen, game.message)

    main.human_input.handle_click((670, 558), 'yellow')  # FW in fifth-skill bar
    self.assertEqual(game.whichSkill, 'fw')
    main.human_input.handle_click((40, 663), 'yellow')  # own piece at a1
    self.assertTrue(game.board.squares[8][0].has_ally_fw('yellow'))
    self.assertTrue(game.board.squares[8][0].has_ally_piece('yellow'))
    main._finish_action()
    game.DrawGameState(main.screen)

    self.assertTrue(game.apply_move(Move((1, 0), (2, 0))))
    self.assertEqual(game.message, 'blue Moved: a8 → a7')
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
      main._print_game_info()
    self.assertIn('1.fw', output.getvalue())
    self.assertIn('2.a8 → a7', output.getvalue())


if __name__ == '__main__':
  unittest.main()

import unittest
from unittest.mock import patch

from modules.core.game import Game
from modules.core.move import Move
from modules.core.piece import Link
from modules.core.player import Player


class GameApiTests(unittest.TestCase):
  def make_game(self):
    return Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))

  def test_player_default_opening_is_valid_until_ui_configures_it(self):
    yellow = Player('modern', 'Yellow', 'yellow')
    self.assertEqual(yellow.pieceInit, 'llllvvvv')
    self.assertEqual(yellow.pieceInit.count('l'), 4)

  def test_configure_opening_validates_before_rebuilding_player(self):
    yellow = Player('modern', 'Yellow', 'yellow', 'llllvvvv')
    old_skills = yellow.selected_skills
    with self.assertRaises(ValueError):
      yellow.configure_opening('llllllvv')
    with self.assertRaises(ValueError):
      yellow.configure_opening('vvvvllll', ('lb', 'fw', 'vc', 'rv'))
    self.assertEqual(yellow.pieceInit, 'llllvvvv')
    self.assertEqual(yellow.selected_skills, old_skills)

    yellow.configure_opening('vvvvllll', ('lb', 'fw', 'vc', 'rv', 'za'))
    game = Game(yellow, Player('modern', 'Blue', 'blue', 'llllvvvv'))
    self.assertEqual(yellow.selected_skills, ('lb', 'fw', 'vc', 'rv', 'za'))
    self.assertEqual(tuple(yellow.skills), yellow.selected_skills)
    self.assertEqual(game.board.squares[8][0].piece.name, 'virus')

  def test_apply_move_accepts_legal_current_player_move(self):
    game = self.make_game()
    move = game.legal_moves()[0]

    self.assertTrue(game.apply_move(move))
    self.assertEqual(game.turn, 2)
    logged_move = game.gamelog[1]
    self.assertEqual(
        (logged_move.start, logged_move.end),
        (move.start, move.end),
    )

  def test_apply_move_rejects_empty_enemy_and_illegal_moves(self):
    game = self.make_game()
    self.assertFalse(game.apply_move(None))

    enemy_move = Move((1, 0), (2, 0))
    self.assertFalse(game.apply_move(enemy_move))

    illegal_move = Move((8, 0), (8, 2))
    self.assertFalse(game.apply_move(illegal_move))
    self.assertEqual(game.turn, 1)

  def test_apply_move_rejects_move_after_source_piece_is_removed(self):
    game = self.make_game()
    move = game.legal_moves()[0]
    game.board.squares[move.start_row][move.start_col].piece = None

    self.assertFalse(game.apply_move(move))
    self.assertEqual(game.turn, 1)

  def test_core_rejects_actions_after_a_win(self):
    game = self.make_game()
    piece = Link('yellow')
    game.board.squares[1][3].piece = piece
    game.Yellow.link_enter = 3

    self.assertTrue(game.apply_move(Move((1, 3), (0, 3))))
    self.assertIs(game.winner(), game.Yellow)
    self.assertGreaterEqual(game.Yellow.link_enter, 4)
    self.assertFalse(game.apply_move(game.legal_moves()[0]))
    self.assertFalse(game.apply_skill('lb', (8, 0)))

  def test_counter_threshold_stays_won_after_overshooting(self):
    game = self.make_game()
    game.Yellow.link_enter = 5

    self.assertIs(game.winner(), game.Yellow)

  def test_skill_is_rejected_when_player_has_no_legal_moves(self):
    game = self.make_game()
    with patch.object(game, 'legal_moves', return_value=[]):
      self.assertFalse(game.apply_skill('lb', (8, 0)))

  def test_apply_skill_is_public(self):
    game = self.make_game()
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(game.Yellow.skills['lb'].used)
    self.assertEqual(game.turn, 2)

    game = self.make_game()
    self.assertTrue(game.apply_skill('fw', (5, 0)))
    self.assertTrue(game.Yellow.skills['fw'].used)

  def test_apply_skill_rejects_invalid_targets(self):
    game = self.make_game()
    for args in (
        ('lb', None),
        ('lb', (8, 0, 1)),
        ('lb', ('8', 0)),
        ('unknown', (8, 0)),
        (['lb'], (8, 0)),
    ):
      with self.subTest(args=args):
        self.assertFalse(game.apply_skill(*args))
    self.assertEqual(game.turn, 1)


if __name__ == '__main__':
  unittest.main()

import unittest
from unittest.mock import patch

from ai.randomAI import RamdomMove
from ai.recursion import Recursion
from ai.BattleArray import battleArraies
from modules.core.board import Board
from modules.core.game import Game
from modules.core.move import Move
from modules.core.piece import Link, Unknown, Virus
from modules.core.player import Player
from modules.core.utils import score_board


class CoreTests(unittest.TestCase):
  def test_player_setup_and_default_name(self):
    player = Player('classic', None, 'yellow', 'vvvvllll')
    self.assertEqual(player.name, 'yellow')
    for setup in ('xvvvvllll', 'vvvvllllx', 'vvvlllll', 'VVVVllll'):
      with self.subTest(setup=setup), self.assertRaises(ValueError):
        Player('classic', None, 'yellow', setup)
    with self.assertRaises(ValueError):
      Player('classic', None, 'red', 'vvvvllll')

  def test_game_initializes_players_by_color(self):
    yellow = Player('classic', None, 'yellow', 'vvvvllll')
    blue = Player('classic', None, 'blue', 'llllvvvv')
    game = Game(blue, yellow)
    self.assertIs(game.Yellow, yellow)
    self.assertIs(game.Blue, blue)
    self.assertEqual(game.board.squares[8][0].piece.name, 'virus')
    self.assertEqual(game.board.squares[1][0].piece.name, 'link')
    with self.assertRaises(ValueError):
      Game(yellow, Player('classic', None, 'yellow', 'llllvvvv'))

  def test_move_generation_undo_and_no_move_outcome(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    moves = game.legal_moves()
    piece = game.board.squares[moves[0].start_row][moves[0].start_col].piece
    self.assertFalse(hasattr(piece, 'moves'))
    self.assertEqual([move.move_id for move in moves],
                     [move.move_id for move in game.legal_moves()])
    move = moves[0]
    piece = game.board.squares[move.start_row][move.start_col].piece
    self.assertTrue(game.apply_move(move))
    game.undo()
    self.assertIs(game.board.squares[move.start_row][move.start_col].piece, piece)
    self.assertEqual(game.turn, 1)
    with patch.object(game, 'legal_moves', return_value=[]):
      self.assertEqual(game.check_game_over(), game.enemy.name)

  def test_line_boost_paths_and_blockers(self):
    board = Board()
    for row in board.squares:
      for square in row:
        square.piece = None
    piece = Link('yellow')
    board.squares[5][3].piece = piece
    targets = {(move.end_row, move.end_col)
               for move in board.legal_moves_from((5, 3))}
    self.assertEqual(targets, {(4, 3), (5, 2), (5, 4), (6, 3)})

    piece.lb = True
    targets = {(move.end_row, move.end_col)
               for move in board.legal_moves_from((5, 3))}
    self.assertEqual(targets, {(3, 3), (4, 2), (4, 3), (4, 4),
                               (5, 1), (5, 2), (5, 4), (5, 5),
                               (6, 2), (6, 3), (6, 4), (7, 3)})
    board.squares[4][3].piece = Link('blue')
    targets = {(move.end_row, move.end_col)
               for move in board.legal_moves_from((5, 3))}
    self.assertIn((4, 3), targets)
    self.assertIn((4, 4), targets)
    self.assertNotIn((3, 3), targets)
    board.squares[5][4].piece = Link('blue')
    targets = {(move.end_row, move.end_col)
               for move in board.legal_moves_from((5, 3))}
    self.assertNotIn((4, 4), targets)

  def test_skill_actions_and_undo(self):
    actions = (('lb', ((8, 0),)), ('fw', ((5, 0),)),
               ('vc', ((1, 0),)), ('404', ((8, 0), (8, 1), True)))
    for skill, targets in actions:
      with self.subTest(skill=skill):
        game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
        self.assertTrue(game.apply_skill(skill, *targets))
        game.undo()
        self.assertEqual(game.turn, 1)
        self.assertFalse(game.Yellow.skills[skill].used)
        self.assertFalse(game.gamelog)
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    self.assertTrue(game.apply_skill('fw', (5, 0)))
    self.assertFalse(game.apply_skill('fw', (5, 0)))
    self.assertEqual(game.board.squares[5][0].fw.color, 'yellow')
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    self.assertFalse(game.apply_skill('404', (8, 0), (8, 0), True))
    self.assertFalse(game.apply_skill('404', (8, 0)))

  def test_skills_belong_to_each_player_and_reset(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    yellow_lb = game.Yellow.skills['lb']
    self.assertIsNot(yellow_lb, game.Blue.skills['lb'])
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(yellow_lb.used)
    self.assertEqual(yellow_lb.log, [(8, 0)])
    game.undo()
    self.assertFalse(yellow_lb.used)
    self.assertEqual(yellow_lb.log, [])
    game.reset(game.Yellow, game.Blue)
    self.assertIsNot(game.Yellow.skills['lb'], yellow_lb)
    self.assertFalse(game.Yellow.skills['lb'].used)

  def test_line_boost_state_survives_capture_and_server_undo(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    yellow_piece = game.board.squares[8][0].piece
    blue_piece = game.board.squares[1][0].piece
    game.board.squares[8][0].piece = None
    game.board.squares[1][0].piece = None
    game.board.squares[5][3].piece = yellow_piece
    game.board.squares[4][3].piece = blue_piece
    yellow_piece.lb = True
    game.Yellow.skills['lb'].used = True
    game.next_player()
    capture = Move((4, 3), (5, 3))
    self.assertIn(capture, game.legal_moves())
    self.assertTrue(game.apply_move(capture))
    self.assertFalse(game.Yellow.skills['lb'].used)
    game.undo()
    self.assertTrue(game.Yellow.skills['lb'].used)
    self.assertTrue(game.board.squares[5][3].piece.lb)

    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    piece = game.board.squares[8][0].piece
    game.board.squares[8][0].piece = None
    game.board.squares[1][3].piece = piece
    piece.lb = True
    game.Yellow.skills['lb'].used = True
    exit_move = Move((1, 3), (0, 3))
    self.assertTrue(game.apply_move(exit_move))
    self.assertFalse(game.Yellow.skills['lb'].used)
    game.undo()
    self.assertTrue(game.Yellow.skills['lb'].used)
    self.assertIs(game.board.squares[1][3].piece, piece)

  def test_firewall_toggle_and_undo(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    self.assertTrue(game.apply_skill('fw', (5, 0)))
    self.assertEqual(game.message, 'yellow Used: fw in (5, 0)')
    self.assertTrue(game.apply_skill('lb', (1, 0)))
    self.assertTrue(game.apply_skill('fw', (5, 0)))
    self.assertEqual(game.message, 'yellow Removed: fw at (5, 0)')
    self.assertIsNone(game.board.squares[5][0].fw)
    game.undo()
    self.assertTrue(game.Yellow.skills['fw'].used)
    self.assertEqual(game.board.squares[5][0].fw.color, 'yellow')
    game.undo()
    game.undo()
    self.assertFalse(game.Yellow.skills['fw'].used)
    self.assertIsNone(game.board.squares[5][0].fw)
    self.assertFalse(game.gamelog)

  def test_404_undo_restores_piece_status(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    first = game.board.squares[8][0].piece
    second = game.board.squares[8][5].piece
    first.lb = True
    second.checked = True
    game.Yellow.skills['lb'].used = True
    self.assertTrue(game.apply_skill('404', (8, 0), (8, 5), True))
    self.assertEqual(game.board.squares[8][0].piece.name, 'link')
    self.assertTrue(game.board.squares[8][0].piece.lb)
    game.undo()
    restored_first = game.board.squares[8][0].piece
    restored_second = game.board.squares[8][5].piece
    self.assertEqual(restored_first.name, 'virus')
    self.assertTrue(restored_first.lb)
    self.assertEqual(restored_second.name, 'link')
    self.assertTrue(restored_second.checked)

    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    original_first = game.board.squares[8][0].piece
    original_second = game.board.squares[8][5].piece
    original_second.checked = True
    self.assertTrue(game.apply_skill('404', (8, 0), (8, 5), False))
    self.assertIs(game.board.squares[8][0].piece, original_first)
    self.assertIs(game.board.squares[8][5].piece, original_second)
    self.assertFalse(original_second.checked)
    game.undo()
    self.assertTrue(game.board.squares[8][5].piece.checked)

  def test_ai_handles_immobile_pieces_and_terminal_positions(self):
    ai = RamdomMove('classic', 'Random', 'yellow', 'vvvvllll')
    immobile, mobile = Link('yellow'), Virus('yellow')
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    for row in game.board.squares:
      for square in row:
        square.piece = None
    game.board.squares[4][4].piece = mobile
    valid_moves = game.board.legal_moves_from((4, 4))
    self.assertIs(ai.findMoveToExit(game, valid_moves, [immobile, mobile]),
                  valid_moves[0])
    self.assertIsNone(ai.findMoveToExit(game, [], [immobile]))

    search = Recursion('classic', 'Null', 'yellow', 'vvvvllll', depth=1)
    game = Game(search, Player('classic', None, 'blue', 'vvvvllll'))
    with patch.object(game, 'legal_moves', return_value=[]):
      self.assertEqual(search.findBestMove(game), float('-inf'))

  def test_board_score_is_repeatable_without_changing_state(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv'))
    next(piece for piece in game.board.pieces_for('blue')
         if piece.name == 'link').checked = True
    before = (game.board.occupied_mask, game.turn, game.player.color)
    first_score = score_board(game)
    self.assertEqual(score_board(game), first_score)
    self.assertEqual((game.board.occupied_mask, game.turn, game.player.color),
                     before)

  def test_unknown_server_piece_uses_neutral_expected_score(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv'))
    baseline = score_board(game)
    game.player.serverStack.append(Unknown('blue'))

    self.assertEqual(score_board(game) - baseline, -7.5)

  def test_score_board_returns_terminal_score_for_server_win(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'llllvvvv'))
    game.Yellow.link_enter = 4

    self.assertEqual(score_board(game), float('inf'))

  def test_score_board_scores_both_players_captures_symmetrically(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                Player('classic', None, 'blue', 'llllvvvv'))
    baseline = score_board(game)

    game.Yellow.link_eat = 1
    link_capture_delta = score_board(game) - baseline
    game.Yellow.link_eat = 0
    game.Yellow.virus_eat = 1
    virus_capture_delta = score_board(game) - baseline
    self.assertEqual(link_capture_delta, 30)
    self.assertEqual(virus_capture_delta, -10)

    game.Yellow.virus_eat = 0
    game.Blue.link_eat = 1
    self.assertEqual(score_board(game) - baseline, -link_capture_delta)
    game.Blue.link_eat = 0
    game.Blue.virus_eat = 1
    self.assertEqual(score_board(game) - baseline, -virus_capture_delta)

  def test_redo_restores_undone_moves_and_skills_and_clears_on_new_branch(self):
    game = Game(Player('modern', 'Y', 'yellow', 'llllvvvv', ('lb', 'fw', 'sb', 'za', '404')),
                Player('modern', 'B', 'blue', 'vvvvllll', ('lb', 'fw', 'sb', 'za', '404')))
    self.assertFalse(game.can_redo)
    self.assertFalse(game.redo())

    piece = game.board.squares[8][0].piece
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    self.assertTrue(game.apply_skill('404', (1, 0), (1, 1), True))
    swapped_first = game.board.squares[1][0].piece

    game.undo()
    game.undo()
    self.assertEqual(game.turn, 1)
    self.assertTrue(game.can_redo)
    self.assertIs(game.board.squares[8][0].piece, piece)

    self.assertTrue(game.redo())
    self.assertEqual(game.turn, 2)
    self.assertIs(game.board.squares[7][0].piece, piece)

    self.assertTrue(game.redo())
    self.assertEqual(game.turn, 3)
    self.assertIs(game.board.squares[1][0].piece, swapped_first)
    self.assertFalse(game.can_redo)

    # Making a new move after undo clears the old redo stack.
    game.undo()
    self.assertTrue(game.can_redo)
    self.assertTrue(game.apply_move(Move((1, 0), (2, 0))))
    self.assertFalse(game.can_redo)
    self.assertFalse(game.redo())

  def test_formations_are_valid_and_unique(self):
    self.assertEqual(len(battleArraies), 70)
    self.assertEqual(len(set(battleArraies)), len(battleArraies))
    for formation in battleArraies:
      with self.subTest(formation=formation):
        self.assertEqual(len(formation), 8)
        self.assertEqual(formation.count('v'), 4)
        self.assertEqual(formation.count('l'), 4)

  def test_search_scores_winner_by_identity(self):
    search = Recursion('classic', 'same', 'yellow', 'vvvvllll', depth=1)
    game = Game(search, Player('classic', 'same', 'blue', 'vvvvllll'))
    game.Yellow.virus_eat = 4
    self.assertIs(game.winner(), game.Blue)
    self.assertEqual(game.check_game_over(), 'same')
    self.assertEqual(search.SearchAlphaBeta(game, 1, float('-inf'), float('inf')),
                     float('-inf'))

    search = Recursion('classic', 'AI', 'yellow', 'vvvvllll', depth=1)
    game = Game(search, Player('classic', 'Human', 'blue', 'vvvvllll'))
    game.Yellow.link_eat = 4
    self.assertIs(game.winner(), game.Yellow)
    self.assertEqual(game.check_game_over(), 'AI')
    self.assertEqual(search.SearchAlphaBeta(game, 1, float('-inf'), float('inf')),
                     float('inf'))

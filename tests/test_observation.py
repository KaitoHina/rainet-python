import unittest

from ai.recursion import Recursion
from modules.core.game import Game
from modules.core.move import Move
from modules.core.piece import Unknown
from modules.core.player import Player


class ObservationTests(unittest.TestCase):
  def make_game(self):
    return Game(Player('classic', None, 'yellow', 'vvvvllll'),
                Player('classic', None, 'blue', 'llllvvvv'))

  def test_observe_masks_unchecked_enemy_pieces_and_server_stack(self):
    game = self.make_game()
    enemy_piece = game.board.squares[1][0].piece
    own_piece = game.board.squares[8][0].piece
    enemy_piece.lb = True
    game.Yellow.serverStack.append(enemy_piece)
    game.Blue.serverStack.append(own_piece)

    observed = game.observe('yellow')
    board_piece = observed.board.squares[1][0].piece
    server_piece = observed.Yellow.serverStack[-1]
    own_server_piece = observed.Blue.serverStack[-1]

    self.assertIsInstance(board_piece, Unknown)
    self.assertEqual((board_piece.color, board_piece.lb), ('blue', True))
    self.assertIsInstance(server_piece, Unknown)
    self.assertEqual(server_piece.color, 'blue')
    self.assertEqual(own_server_piece.name, 'virus')
    self.assertEqual(own_server_piece.color, 'yellow')
    self.assertEqual(observed.board.squares[8][0].piece.name, 'virus')
    self.assertIsNot(observed.board.squares[8][0].piece,
                     game.board.squares[8][0].piece)

  def test_observe_keeps_checked_enemy_kind(self):
    game = self.make_game()
    enemy_piece = game.board.squares[1][0].piece
    enemy_piece.checked = True

    observed = game.observe('yellow')

    self.assertEqual(observed.board.squares[1][0].piece.name,
                     enemy_piece.name)
    self.assertTrue(observed.board.squares[1][0].piece.checked)

  def test_observe_masks_unchecked_enemy_server_entry_counts(self):
    game = self.make_game()
    hidden_link = game.board.squares[1][0].piece
    revealed_virus = game.board.squares[1][5].piece
    revealed_virus.checked = True
    game.board.squares[1][0].piece = None
    game.board.squares[1][5].piece = None
    game.board.squares[8][3].piece = hidden_link
    game.board.squares[8][4].piece = revealed_virus

    game.next_player()  # blue to move
    self.assertTrue(game.apply_move(Move((8, 3), (9, 3))))
    game.next_player()  # blue to move
    self.assertTrue(game.apply_move(Move((8, 4), (9, 4))))
    self.assertEqual((game.Blue.link_enter, game.Blue.virus_enter), (1, 1))

    yellow_view = game.observe('yellow')
    self.assertEqual((yellow_view.Blue.link_enter, yellow_view.Blue.virus_enter),
                     (0, 1))
    self.assertIsInstance(yellow_view.Yellow.serverStack[0], Unknown)
    self.assertEqual(yellow_view.Yellow.serverStack[1].name, 'virus')

    blue_view = game.observe('blue')
    self.assertEqual((blue_view.Blue.link_enter, blue_view.Blue.virus_enter),
                     (1, 1))

  def test_observe_drops_history_that_could_reveal_hidden_piece_kinds(self):
    game = self.make_game()
    yellow_first = game.board.squares[8][0].piece
    yellow_second = game.board.squares[8][1].piece
    self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), True))
    self.assertTrue(game.Yellow.skills['404'].log)

    observed = game.observe('blue')

    self.assertEqual(observed.gamelog, {})
    self.assertEqual(observed._move_history, [])
    self.assertEqual(observed._redo_stack, [])
    self.assertEqual(observed.Yellow.skills['404'].log, [])
    self.assertIsNot(observed.board.squares[8][0].piece, yellow_first)
    self.assertIsNot(observed.board.squares[8][1].piece, yellow_second)
    self.assertIsInstance(observed.board.squares[8][0].piece, Unknown)

  def test_observe_drops_skill_snapshots_containing_hidden_kinds(self):
    game = Game(Player('modern', None, 'yellow', 'vvvvllll'),
                Player('modern', None, 'blue', 'llllvvvv'))
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(game.apply_skill('lb', (1, 0)))
    self.assertTrue(game.apply_skill('sb', (1, 0)))
    self.assertEqual(game.Yellow.skills['sb'].log[-1][0].name, 'link')

    observed = game.observe('yellow')
    self.assertIsInstance(observed.board.squares[1][0].piece, Unknown)
    self.assertEqual(observed.Yellow.skills['sb'].log, [])

    game = Game(Player('modern', None, 'yellow', 'vvvvllll'),
                Player('modern', None, 'blue', 'llllvvvv'))
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(game.apply_skill('za', (1, 0)))
    self.assertEqual(game.Blue.skills['za'].log[-1].moved_piece.name, 'link')
    observed = game.observe('yellow')
    self.assertEqual(observed.Blue.skills['za'].log, [])

  def test_observe_can_still_remove_an_existing_firewall(self):
    game = Game(Player('modern', None, 'yellow', 'vvvvllll'),
                Player('modern', None, 'blue', 'llllvvvv'))
    self.assertTrue(game.apply_skill('fw', (8, 0)))
    self.assertTrue(game.apply_skill('lb', (1, 0)))
    observed = game.observe('yellow')
    self.assertTrue(observed.is_skill_legal('fw', (8, 0)))
    self.assertTrue(observed.apply_skill('fw', (8, 0)))
    self.assertIsNone(observed.board.squares[8][0].fw)

  def test_observe_hides_unrevealed_modern_opponent_skills_until_used(self):
    game = Game(
      Player('modern', None, 'yellow', 'vvvvllll', ('lb', 'fw', 'rv', 'za', '404')),
      Player('modern', None, 'blue', 'llllvvvv', ('lb', 'fw', 'vc', 'sb', '404')),
    )
    yellow_view = game.observe('yellow')
    self.assertEqual(yellow_view.Blue.skills, {})
    self.assertEqual(yellow_view.Blue.selected_skills, ())
    self.assertEqual(set(yellow_view.Yellow.skills),
                     {'lb', 'fw', 'rv', 'za', '404'})

    game.next_player()
    self.assertTrue(game.apply_skill('vc', (8, 0)))
    yellow_after = game.observe('yellow')
    self.assertEqual(set(yellow_after.Blue.skills), {'vc'})
    self.assertEqual(yellow_after.Blue.selected_skills, ('vc',))

    # Classic skills are public from turn 1.
    classic = self.make_game()
    self.assertEqual(set(classic.observe('yellow').Blue.skills),
                     {'lb', 'fw', 'vc', '404'})

  def test_undo_takes_back_the_skill_reveal(self):
    game = Game(
      Player('modern', None, 'yellow', 'vvvvllll', ('lb', 'fw', 'rv', 'za', '404')),
      Player('modern', None, 'blue', 'llllvvvv', ('lb', 'fw', 'vc', 'sb', '404')),
    )
    self.assertEqual(game.observe('blue').Yellow.skills, {})

    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertEqual(set(game.observe('blue').Yellow.skills), {'lb'})

    game.undo()
    self.assertEqual(game.revealed_skills['yellow'], set())
    self.assertEqual(game.observe('blue').Yellow.skills, {})

    # Redo makes the skill public again.
    self.assertTrue(game.redo())
    self.assertEqual(set(game.observe('blue').Yellow.skills), {'lb'})

  def test_skill_still_used_earlier_stays_revealed_after_one_undo(self):
    game = Game(
      Player('modern', None, 'yellow', 'vvvvllll', ('lb', 'fw', 'rv', 'za', '404')),
      Player('modern', None, 'blue', 'llllvvvv', ('lb', 'fw', 'vc', 'sb', '404')),
    )
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(game.apply_move(game.legal_moves()[0]))
    self.assertTrue(game.apply_skill('lb', (8, 0)))  # remove the LB again

    # Only the last use is undone; the earlier use is still on record.
    game.undo()
    self.assertEqual(game.revealed_skills['yellow'], {'lb'})
    game.undo()
    self.assertEqual(game.revealed_skills['yellow'], {'lb'})
    game.undo()
    self.assertEqual(game.revealed_skills['yellow'], set())

  def test_search_uses_copy_and_returns_live_move(self):
    search = Recursion('classic', 'Null', 'yellow', 'vvvvllll', depth=1)
    game = Game(search, Player('classic', None, 'blue', 'llllvvvv'))
    before = (
      game.turn,
      dict(game.gamelog),
      [(square.piece.name if square.piece else None,
        square.piece.color if square.piece else None)
       for row in game.board.squares for square in row],
    )

    search.findBestMove(game)

    after = (
      game.turn,
      dict(game.gamelog),
      [(square.piece.name if square.piece else None,
        square.piece.color if square.piece else None)
       for row in game.board.squares for square in row],
    )
    self.assertEqual(after, before)
    self.assertIsNotNone(search.bestMove)
    self.assertIsNotNone(game.board.squares[search.bestMove.start_row]
                         [search.bestMove.start_col].piece)
    self.assertTrue(game.apply_move(search.bestMove))


if __name__ == '__main__':
  unittest.main()

import unittest

from modules.core.game import Game
from modules.core.move import Move
from modules.core.player import Player
from modules.core.piece import Virus
from modules.skills.firewall import FireWall


class ModernRulesTests(unittest.TestCase):
  def game(self, yellow_skills=None, blue_skills=None):
    return Game(
      Player('modern', None, 'yellow', 'llllvvvv', selected_skills=yellow_skills),
      Player('modern', None, 'blue', 'vvvvllll', selected_skills=blue_skills),
    )

  def test_selection_and_firewall_versions(self):
    game = self.game()
    self.assertEqual(set(game.Yellow.skills), {'lb', 'fw', 'sb', 'za', '404'})
    self.assertTrue(game.is_skill_legal('fw', (8, 0)))
    classic = Game(Player('classic', None, 'yellow', 'llllvvvv'),
                   Player('classic', None, 'blue', 'vvvvllll'))
    self.assertFalse(classic.is_skill_legal('fw', (8, 0)))
    self.assertTrue(classic.is_skill_legal('fw', (5, 0)))
    with self.assertRaises(ValueError):
      Player('modern', None, 'yellow', 'llllvvvv', selected_skills=['lb'] * 5)

  def test_sandbox_consumes_boost_and_limits_piece_after_capture(self):
    game = self.game()
    board = game.board
    board.squares[6][0].piece = board.squares[1][0].piece
    board.squares[1][0].piece = None
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    game.next_player()
    self.assertTrue(game.apply_skill('sb', (8, 0)))
    piece = board.squares[8][0].piece
    self.assertTrue(piece.sb)
    self.assertFalse(piece.lb)
    self.assertFalse(game.Yellow.skills['lb'].used)
    self.assertFalse(game.is_skill_legal('lb', (8, 0)))
    game.next_player()
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    game.next_player()
    self.assertTrue(game.apply_move(Move((7, 0), (6, 0))))
    self.assertTrue(piece.checked)
    self.assertEqual(len(game.legal_moves_from((6, 0))), 0)  # next player
    game.undo()
    self.assertFalse(piece.checked)
    self.assertIs(board.squares[7][0].piece, piece)

  def test_rabbit_trap_is_hidden_and_absorbs_two_square_move(self):
    skills = ('lb', 'fw', 'rv', 'za', 'sb')
    game = self.game(skills, skills)
    board = game.board
    board.squares[7][0].piece = board.squares[8][0].piece
    board.squares[8][0].piece = None
    self.assertTrue(game.apply_skill('rv', (7, 0)))
    self.assertIsNone(game.observe('blue').board.squares[7][0].rv)
    self.assertIsNotNone(game.observe('yellow').board.squares[7][0].rv)
    self.assertIsNone(game.observe('blue').Yellow.pieceInit)
    self.assertEqual(game.observe('blue').Yellow.skills['rv'].log, [])
    board.squares[7][0].piece = None
    board.squares[8][0].piece = board.squares[1][0].piece
    board.squares[1][0].piece = None
    enemy = board.squares[8][0].piece
    enemy.lb = True
    self.assertIn(Move((8, 0), (6, 0)), game.legal_moves_from((8, 0)))
    self.assertTrue(game.apply_move(Move((8, 0), (6, 0))))
    self.assertEqual(game.gamelog[2], Move((8, 0), (7, 0)))
    self.assertTrue(enemy.checked)
    self.assertFalse(enemy.lb)
    game.undo()
    self.assertFalse(enemy.checked)
    self.assertTrue(enemy.lb)

  def test_rabbit_trap_is_consumed_on_entry_and_restored_by_undo(self):
    skills = ('lb', 'fw', 'rv', 'za', 'sb')
    game = self.game(skills, skills)
    start = game.board.squares[8][0]
    piece = start.piece
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertTrue(game.apply_move(game.legal_moves()[0]))  # blue
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    self.assertTrue(game.apply_move(game.legal_moves()[0]))  # blue

    self.assertTrue(game.apply_move(Move((7, 0), (8, 0))))
    self.assertIs(start.piece, piece)
    self.assertTrue(piece.checked)
    self.assertIsNone(start.rv)

    game.undo()
    self.assertIsNotNone(start.rv)
    self.assertFalse(piece.checked)

  def test_rabbit_candidates_are_public_and_reversible(self):
    skills = ('lb', 'fw', 'rv', '404', 'sb')
    game = self.game(skills, skills)
    board = game.board
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    expected = board.rv_candidates['yellow']
    self.assertEqual(len(expected), 8)
    self.assertIn((8, 0), expected)
    observed = game.observe('blue')
    self.assertEqual(observed.board.rv_candidates['yellow'], expected)
    self.assertIsNone(observed.board.squares[8][0].rv)

    blue = board.squares[1][0].piece
    board.squares[1][0].piece = None
    board.squares[7][0].piece = blue
    self.assertTrue(game.apply_move(Move((7, 0), (8, 0))))
    self.assertEqual(board.rv_candidates['yellow'], ())
    game.undo()
    self.assertEqual(board.rv_candidates['yellow'], expected)
    self.assertIsNotNone(board.squares[8][0].rv)
    game.undo()
    self.assertEqual(board.rv_candidates['yellow'], ())

  def test_rabbit_unlock_icon_state_persists_until_404_and_undo_restores_it(self):
    skills = ('lb', 'fw', 'rv', '404', 'sb')
    game = self.game(skills, skills)
    board = game.board
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    blue = board.squares[1][0].piece
    board.squares[1][0].piece = None
    board.squares[7][0].piece = blue
    blue.sb = True

    self.assertTrue(game.apply_move(Move((7, 0), (8, 0))))
    self.assertFalse(blue.sb)
    self.assertTrue(blue.rv_unlocked)
    game.next_player()  # Skip yellow to exercise blue's next action.
    self.assertTrue(game.apply_skill('404', (8, 0), (1, 1), False))
    self.assertFalse(blue.rv_unlocked)
    game.undo()
    self.assertTrue(blue.rv_unlocked)
    game.undo()
    self.assertFalse(blue.rv_unlocked)
    self.assertTrue(blue.sb)

  def test_reapplying_sandbox_clears_rv_unlocked_and_undo_restores_it(self):
    skills = ('lb', 'fw', 'rv', 'za', 'sb')
    game = self.game(skills, skills)
    board = game.board
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    blue = board.squares[1][0].piece
    board.squares[1][0].piece = None
    board.squares[7][0].piece = blue
    blue.sb = True

    # RV dispels SB and sets rv_unlocked=True + checked=True.
    self.assertTrue(game.apply_move(Move((7, 0), (8, 0))))
    self.assertFalse(blue.sb)
    self.assertTrue(blue.rv_unlocked)
    self.assertTrue(blue.checked)

    # Blue re-installs LB, then Yellow applies SB again: rv_unlocked must clear.
    game.next_player()
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    self.assertTrue(game.apply_skill('sb', (8, 0)))
    self.assertTrue(blue.sb)
    self.assertTrue(blue.sb_captured)
    self.assertFalse(blue.rv_unlocked)

    game.undo()
    self.assertFalse(blue.sb)
    self.assertTrue(blue.lb)
    self.assertTrue(blue.rv_unlocked)

  def test_zero_day_attack_captures_first_enemy_through_firewall(self):
    game = self.game()
    board = game.board
    board.squares[5][0].piece = board.squares[1][0].piece
    board.squares[1][0].piece = None
    board.squares[6][0].fw = FireWall('blue')
    start = board.squares[8][0].piece
    self.assertTrue(game.apply_skill('za', (8, 0)))
    self.assertIs(board.squares[5][0].piece, start)
    self.assertEqual(game.Yellow.virus_eat, 1)
    game.undo()
    self.assertIs(board.squares[8][0].piece, start)
    self.assertEqual(game.Yellow.virus_eat, 0)
    self.assertFalse(game.Yellow.skills['za'].used)

  def test_zero_day_auto_rushes_three_squares_without_target_click(self):
    game = self.game()
    piece = game.board.squares[8][0].piece
    self.assertTrue(game.is_skill_legal('za', (8, 0)))
    self.assertFalse(game.is_skill_legal('za', (8, 0), (7, 0)))
    self.assertFalse(game.apply_skill('za', (8, 0), (7, 0)))
    self.assertTrue(game.apply_skill('za', (8, 0)))
    self.assertIs(game.board.squares[5][0].piece, piece)
    self.assertIn('(8, 0) → (5, 0)', game.message)
    game.undo()
    self.assertIs(game.board.squares[8][0].piece, piece)

  def test_sandbox_can_target_enemy_boost_and_keeps_prior_reveal(self):
    skills = ('lb', 'fw', 'sb', 'vc', '404')
    game = self.game(skills, skills)
    enemy = game.board.squares[1][0].piece
    enemy.lb = True
    enemy.checked = True
    game.Blue.skills['lb'].used = True
    self.assertTrue(game.apply_skill('sb', (1, 0)))
    self.assertTrue(enemy.sb)
    self.assertTrue(enemy.checked)
    self.assertTrue(enemy.sb_captured)
    self.assertEqual(game.board.legal_moves_from((1, 0)), [])
    self.assertFalse(game.Blue.skills['lb'].used)
    game.undo()
    self.assertTrue(enemy.lb)
    self.assertFalse(enemy.sb)
    self.assertTrue(enemy.checked)
    self.assertTrue(game.Blue.skills['lb'].used)

  def test_sandbox_immediately_restricts_checked_link_to_one_step(self):
    game = self.game()
    link = game.board.squares[8][0].piece
    link.lb = True
    link.checked = True
    game.Yellow.skills['lb'].used = True
    self.assertIn(Move((8, 0), (6, 0)),
                  game.board.legal_moves_from((8, 0)))

    self.assertTrue(game.apply_skill('sb', (8, 0)))
    self.assertTrue(link.sb_captured)
    self.assertIn(Move((8, 0), (7, 0)),
                  game.board.legal_moves_from((8, 0)))
    self.assertNotIn(Move((8, 0), (6, 0)),
                     game.board.legal_moves_from((8, 0)))

    game.undo()
    self.assertTrue(link.lb)
    self.assertFalse(link.sb)
    self.assertFalse(link.sb_captured)
    self.assertIn(Move((8, 0), (6, 0)),
                  game.board.legal_moves_from((8, 0)))

  def test_sandbox_unchecked_virus_moves_until_capture_reveals_it(self):
    game = self.game()
    virus = game.board.squares[8][5].piece
    virus.lb = True
    game.Yellow.skills['lb'].used = True

    self.assertTrue(game.apply_skill('sb', (8, 5)))
    self.assertFalse(virus.sb_captured)
    self.assertIn(Move((8, 5), (6, 5)),
                  game.board.legal_moves_from((8, 5)))

  def test_rabbit_absorbs_diagonal_boost_and_removes_sandbox(self):
    skills = ('lb', 'fw', 'rv', 'za', 'sb')
    game = self.game(skills, skills)
    board = game.board
    board.squares[6][0].piece = board.squares[8][0].piece
    board.squares[8][0].piece = None
    self.assertTrue(game.apply_skill('rv', (6, 0)))
    board.squares[6][0].piece = None
    board.squares[7][0].piece = board.squares[1][0].piece
    board.squares[1][0].piece = None
    enemy = board.squares[7][0].piece
    enemy.sb = True
    self.assertIn(Move((7, 0), (6, 0)), game.legal_moves_from((7, 0)))
    self.assertIn(Move((7, 0), (6, 1)), game.legal_moves_from((7, 0)))
    self.assertTrue(game.apply_move(Move((7, 0), (6, 1))))
    self.assertEqual(game.gamelog[2], Move((7, 0), (6, 0)))
    self.assertFalse(enemy.sb)
    self.assertTrue(enemy.checked)
    game.undo()
    self.assertTrue(enemy.sb)
    self.assertFalse(enemy.checked)

  def test_locked_sandbox_virus_can_use_zero_day_as_its_only_action(self):
    game = self.game()
    for row in game.board.squares:
      for square in row:
        if square.has_ally_piece('yellow'):
          square.piece = None
    locked = Virus('yellow', sb=True, sb_captured=True)
    game.board.squares[8][0].piece = locked
    game.board.squares[6][0].piece = Virus('blue')

    self.assertEqual(game.legal_moves(), [])
    self.assertTrue(game.is_skill_legal('za', (8, 0), (6, 0)))
    self.assertIsNone(game.winner())
    self.assertTrue(game.apply_skill('za', (8, 0)))
    self.assertIs(game.board.squares[6][0].piece, locked)
    self.assertEqual(game.Yellow.virus_eat, 1)
    game.undo()
    self.assertIs(game.board.squares[8][0].piece, locked)
    self.assertFalse(game.Yellow.skills['za'].used)

  def test_modern_wall_protects_own_piece_and_can_be_removed(self):
    game = self.game()
    start = game.board.squares[8][0]
    self.assertTrue(game.apply_skill('fw', (8, 0)))
    self.assertIsNotNone(start.fw)
    self.assertTrue(start.has_ally_piece('yellow'))
    attacker = game.board.squares[1][0].piece
    game.board.squares[1][0].piece = None
    game.board.squares[7][0].piece = attacker
    self.assertNotIn(Move((7, 0), (8, 0)), game.legal_moves_from((7, 0)))
    game.next_player()
    self.assertTrue(game.apply_skill('fw', (8, 0)))
    self.assertIsNone(start.fw)
    self.assertIn(Move((7, 0), (8, 0)), game.legal_moves_from((7, 0)))

  def test_modern_score_and_skill_selection_still_use_shared_core(self):
    game = self.game(('lb', 'fw', 'rv', 'za', 'sb'),
                     ('lb', 'fw', 'vc', '404', 'sb'))
    self.assertNotEqual(tuple(game.Yellow.skills), tuple(game.Blue.skills))
    game.Yellow.link_eat = 3
    game.Yellow.link_enter = 1
    self.assertIs(game.winner(), game.Yellow)
    game.Yellow.link_eat = game.Yellow.link_enter = 0
    game.Yellow.virus_eat = 3
    game.Yellow.virus_enter = 1
    self.assertIs(game.winner(), game.Blue)


if __name__ == '__main__':
  unittest.main()

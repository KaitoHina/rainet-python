import unittest

from modules.core.player import Player
from modules.skills import Skill
from modules.core.game import Game
from modules.core.move import Move


class SkillStructureTests(unittest.TestCase):
  def test_player_skills_implement_shared_contract(self):
    with self.assertRaises(TypeError):
      Skill()

    player = Player('classic', None, 'yellow', 'vvvvllll')
    self.assertEqual(set(player.skills), {'lb', 'fw', 'vc', '404'})
    for skill in player.skills.values():
      with self.subTest(skill=type(skill).__name__):
        self.assertIsInstance(skill, Skill)
        self.assertFalse(skill.used)
        self.assertEqual(skill.log, [])

  def test_line_boost_can_only_be_removed_from_its_piece(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    self.assertTrue(game.apply_skill('lb', (8, 0)))
    game.apply_move(game.legal_moves()[0])

    self.assertFalse(game.is_skill_legal('lb', (8, 1)))
    self.assertTrue(game.is_skill_legal('lb', (8, 0)))

  def test_404_rejects_non_boolean_swap_values(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'), Player('classic', None, 'blue', 'vvvvllll'))
    before = game.board.squares[8][0].piece

    self.assertFalse(game.is_skill_legal('404', (8, 0), (8, 1), 'false'))
    self.assertFalse(game.apply_skill('404', (8, 0), (8, 1), 'false'))
    self.assertIs(game.board.squares[8][0].piece, before)

  def test_virus_check_only_targets_unrevealed_enemy(self):
    game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                Player('classic', None, 'blue', 'llllvvvv'))
    enemy = game.board.squares[1][0].piece
    self.assertTrue(game.is_skill_legal('vc', (1, 0)))
    enemy.checked = True
    self.assertFalse(game.is_skill_legal('vc', (1, 0)))
    self.assertFalse(game.apply_skill('vc', (1, 0)))
    self.assertFalse(game.Yellow.skills['vc'].used)

  def test_404_undo_preserves_pieces_used_by_earlier_moves(self):
    for swap in (False, True):
      with self.subTest(swap=swap):
        game = Game(Player('classic', None, 'yellow', 'vvvvllll'),
                    Player('classic', None, 'blue', 'llllvvvv'))
        piece = game.board.squares[8][5].piece
        move = Move((8, 5), (8, 4))
        self.assertIn(move, game.legal_moves())
        self.assertTrue(game.apply_move(move))

        blue_move = game.legal_moves()[0]
        self.assertTrue(game.apply_move(blue_move))
        self.assertTrue(game.apply_skill('lb', (8, 4)))
        blue_move = game.legal_moves()[0]
        self.assertTrue(game.apply_move(blue_move))
        self.assertTrue(game.apply_skill('404', (8, 4), (8, 7), swap))

        for _ in range(5):
          game.undo()
        self.assertIs(game.board.squares[8][5].piece, piece)
        self.assertFalse(piece.lb)
        self.assertFalse(game.Yellow.skills['lb'].used)

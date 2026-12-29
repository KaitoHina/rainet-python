from copy import deepcopy
import unittest

from modules.core.game import Game
from modules.core.piece import Link, Virus
from modules.core.move import Move
from modules.core.player import Player
from modules.core.const import EXITPOS
from modules.rl.strategy import (
    StepRaceEvaluator,
    _material_advantage,
    _field_wind_weight,
    _field_wind_bias,
    _identity_exposure,
    _goal_step_components,
    _remaining_goal_steps,
    _piece_can_reach,
    _side_capture_risk,
    _travel_cost,
)


class StepRaceEvaluatorTests(unittest.TestCase):
    @staticmethod
    def new_game():
        return Game(
            Player('classic', None, 'yellow', 'vvvvllll'),
            Player('classic', None, 'blue', 'llllvvvv'),
        )

    def test_two_move_server_defense_improves_margin_for_both_colors(self):
        from modules.rl.tactical_starts import prepare_tactical_start
        for color in ('yellow', 'blue'):
            with self.subTest(color=color):
                game = self.new_game()
                prepare_tactical_start(game, color, 'defense')
                gate_row = 8 if color == 'yellow' else 1
                evaluator = StepRaceEvaluator(game, color)
                before = evaluator.margin(game)
                self.assertTrue(game.apply_move(Move(
                    (gate_row, 2), (gate_row, 3))))
                self.assertGreater(evaluator.margin(game), before)

    def test_opening_margin_is_calibrated_to_zero(self):
        game = self.new_game()
        evaluator = StepRaceEvaluator(game, 'yellow')

        self.assertEqual(evaluator.margin(game), 0.0)

    def test_virus_capture_scores_for_victim_side(self):
        game = self.new_game()
        evaluator = StepRaceEvaluator(game, 'yellow')
        self.assertEqual(evaluator._goal_score(game, 'yellow'), 0)
        self.assertEqual(evaluator._goal_score(game, 'blue'), 0)

        game.Yellow.virus_eat = 1

        self.assertEqual(evaluator._goal_score(game, 'yellow'), 0)
        self.assertEqual(evaluator._goal_score(game, 'blue'), 1)

    def test_opening_margin_reflects_the_agent_formation(self):
        weak_opening = Game(
            Player('classic', None, 'yellow', 'vlvllvlv'),
            Player('classic', None, 'blue', 'vvvvllll'),
        )
        strong_opening = Game(
            Player('classic', None, 'yellow', 'lvlvvlvl'),
            Player('classic', None, 'blue', 'vvvvllll'),
        )

        weak_margin = StepRaceEvaluator(weak_opening, 'yellow').margin(
            weak_opening
        )
        strong_margin = StepRaceEvaluator(strong_opening, 'yellow').margin(
            strong_opening
        )

        self.assertLess(weak_margin, strong_margin)

    def test_firewall_action_costs_one_step_when_it_does_not_change_goals(self):
        game = self.new_game()
        evaluator = StepRaceEvaluator(game, 'yellow')
        self.assertTrue(game.apply_skill('fw', (4, 0)))

        self.assertAlmostEqual(evaluator.margin(game), -1.0)

    def test_active_lb_reduces_the_projected_travel_turns(self):
        game = self.new_game()
        player = game.Yellow
        square = game.board.squares[7][4]
        piece = square.piece
        self.assertEqual(piece.name, 'link')
        ordinary_steps = _travel_cost(
            (square.row, square.col), EXITPOS['blue'], player, piece
        )

        piece.lb = True
        player.skills['lb'].used = True
        boosted_steps = _travel_cost(
            (square.row, square.col), EXITPOS['blue'], player, piece
        )

        self.assertLess(boosted_steps, ordinary_steps)

    def test_links_advance_toward_the_opposing_server(self):
        game = self.new_game()
        for color, start, forward in (
            ('yellow', (8, 5), (7, 5)),
            ('blue', (1, 0), (2, 0)),
        ):
            with self.subTest(color=color):
                view = game.observe(color)
                before = _goal_step_components(view, color, color)[0]
                piece = game.board.squares[start[0]][start[1]].piece
                self.assertEqual(piece.name, 'link')
                game.board.squares[start[0]][start[1]].piece = None
                game.board.squares[forward[0]][forward[1]].piece = piece
                after = _goal_step_components(
                    game.observe(color), color, color
                )[0]
                self.assertLess(after, before)
                game.board.squares[forward[0]][forward[1]].piece = None
                game.board.squares[start[0]][start[1]].piece = piece

    def test_shared_lb_does_not_add_transfer_cost_to_other_piece_routes(self):
        game = self.new_game()
        player = game.Yellow
        square = game.board.squares[7][4]
        piece = square.piece
        start = (5, 3)
        targets = EXITPOS['blue']

        available_lb_cost = _travel_cost(
            start, targets, player, piece
        )
        player.skills['lb'].used = True
        transferred_lb_cost = _travel_cost(
            start, targets, player, piece
        )

        self.assertEqual(available_lb_cost, transferred_lb_cost)

    def test_installing_lb_does_not_penalize_all_other_pieces(self):
        for position in ((8, 0), (8, 5), (7, 4)):
            with self.subTest(position=position):
                game = self.new_game()
                evaluator = StepRaceEvaluator(game, 'yellow')
                before = evaluator.margin(game)

                self.assertTrue(game.apply_skill('lb', position))

                self.assertAlmostEqual(evaluator.margin(game), before)
                game.undo()
                self.assertAlmostEqual(evaluator.margin(game), before)

    def test_capture_and_loss_have_correct_total_margin_direction(self):
        for color in ('yellow', 'blue'):
            for kind in ('virus', 'link'):
                with self.subTest(color=color, kind=kind):
                    game = self.new_game()
                    evaluator = StepRaceEvaluator(game, 'yellow')
                    before = evaluator.margin(game)
                    victim = next(
                        square for row in game.board.squares for square in row
                        if square.piece is not None
                        and square.piece.color == color
                        and square.piece.name == kind
                    )
                    victim.piece = None
                    captor = game.Blue if color == 'yellow' else game.Yellow
                    if kind == 'link':
                        captor.link_eat += 1
                    else:
                        captor.virus_eat += 1

                    if color == 'yellow':
                        self.assertLess(evaluator.margin(game), before)
                    else:
                        self.assertGreater(evaluator.margin(game), before)

    def test_link_entering_server_improves_total_margin(self):
        game = self.new_game()
        source = game.board.squares[8][5]
        piece = source.piece
        self.assertEqual(piece.name, 'link')
        source.piece = None
        game.board.squares[1][3].piece = piece
        evaluator = StepRaceEvaluator(game, 'yellow')
        before = evaluator.margin(game)

        self.assertTrue(game.apply_move(Move((1, 3), (0, 3))))

        self.assertGreater(evaluator.margin(game), before)

    def test_early_material_weight_rewards_captures_and_tapers_late(self):
        game = self.new_game()
        before = _material_advantage(game, 'yellow', 'blue')
        captured = next(
            square for row in game.board.squares for square in row
            if square.piece is not None and square.piece.color == 'blue'
        )
        captured.piece = None

        after_capture = _material_advantage(game, 'yellow', 'blue')
        self.assertGreater(after_capture, before)

        game.Yellow.link_enter = 3
        self.assertLess(
            _material_advantage(game, 'yellow', 'blue'), after_capture
        )

    def test_material_deficit_grows_as_more_pieces_are_lost(self):
        game = self.new_game()
        losses = [
            square for row in game.board.squares for square in row
            if square.piece is not None and square.piece.color == 'yellow'
        ]
        margins = [_material_advantage(game, 'yellow', 'blue')]
        for square in losses[:3]:
            square.piece = None
            margins.append(_material_advantage(game, 'yellow', 'blue'))
        losses_per_piece = [
            before - after for before, after in zip(margins, margins[1:])
        ]
        self.assertGreater(losses_per_piece[1], losses_per_piece[0])
        self.assertGreater(losses_per_piece[2], losses_per_piece[1])

    def test_field_wind_uses_public_counts_and_shifts_to_entry(self):
        game = self.new_game()
        self.assertEqual(_field_wind_weight(game.observe('yellow'), 'yellow'), 1.0)

        game.Yellow.link_eat = 2
        game.Blue.link_eat = 1
        own_link = next(
            square for row in game.board.squares for square in row
            if square.piece is not None
            and square.piece.color == 'yellow'
            and square.piece.name == 'link'
        )
        own_link.piece = None
        removed_blue = {'link': 0, 'virus': 0}
        for row in game.board.squares:
            for square in row:
                if square.piece is not None and square.piece.color == 'blue':
                    kind = square.piece.name
                    if removed_blue[kind] < 2:
                        square.piece = None
                        removed_blue[kind] += 1
        view = game.observe('yellow')
        # a=2, x=3, a+b=4: 2*4 : 3*4 = 2:3.
        self.assertAlmostEqual(_field_wind_weight(view, 'yellow'), 0.4)
        link_steps, virus_steps = _goal_step_components(
            view, 'yellow', 'yellow'
        )
        self.assertAlmostEqual(
            _remaining_goal_steps(view, 'yellow', 'yellow'),
            link_steps + virus_steps,
        )
        geometric_links, geometric_viruses = _goal_step_components(
            view, 'yellow', 'yellow', ignore_lb=True
        )
        from modules.rl.strategy import _GOAL_STEP_BUDGET, _role_weights
        roles = _role_weights(view, 'yellow', 'yellow', 'yellow')
        link_mass = sum(link for _, link, _ in roles)
        virus_mass = sum(virus for _, _, virus in roles)
        self.assertAlmostEqual(
            _field_wind_bias(view, 'yellow', 'yellow'),
            -0.2 * (
                _GOAL_STEP_BUDGET * (virus_mass - link_mass)
                - geometric_viruses + geometric_links
            ),
        )

    def test_field_wind_does_not_read_hidden_enemy_roles(self):
        game = self.new_game()
        alternate = deepcopy(game)
        blue_link = alternate.board.squares[1][0]
        blue_virus = alternate.board.squares[1][4]
        blue_link.piece, blue_virus.piece = (
            blue_virus.piece, blue_link.piece
        )
        self.assertEqual(
            _field_wind_weight(game.observe('yellow'), 'yellow'),
            _field_wind_weight(alternate.observe('yellow'), 'yellow'),
        )

    def test_checked_roles_have_contextual_information_value(self):
        game = self.new_game()
        evaluator = StepRaceEvaluator(game, 'yellow')
        self.assertEqual(_identity_exposure(game.observe('yellow'), 'blue'), 0)
        self.assertEqual(_identity_exposure(game.observe('yellow'), 'yellow'), 0)

        enemy = game.board.squares[1][0].piece
        enemy.checked = True
        checked_enemy_margin = evaluator.margin(game)
        self.assertGreater(
            _identity_exposure(game.observe('yellow'), 'blue'), 0
        )
        enemy.checked = False
        self.assertGreater(checked_enemy_margin, evaluator.margin(game))

        own = game.board.squares[8][0].piece
        own.checked = True
        checked_own_margin = evaluator.margin(game)
        self.assertGreater(
            _identity_exposure(game.observe('yellow'), 'yellow'), 0
        )
        own.checked = False
        self.assertLess(checked_own_margin, evaluator.margin(game))

    def test_404_clears_real_information_but_opening_decoy_does_not(self):
        game = self.new_game()
        evaluator = StepRaceEvaluator(game, 'yellow')
        before = evaluator.margin(game)
        self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), False))
        self.assertAlmostEqual(evaluator.margin(game), before - 1)
        game.undo()

        game.board.squares[8][0].piece.checked = True
        checked_margin = evaluator.margin(game)
        self.assertTrue(game.apply_skill('404', (8, 0), (8, 1), False))
        self.assertGreater(evaluator.margin(game), checked_margin - 1)

    def test_404_near_exit_values_a_link_swap_by_the_remaining_goal(self):
        def score_swap(remaining_enemy_link):
            game = self.new_game()
            virus = game.board.squares[8][0].piece
            game.board.squares[8][0].piece = None
            game.board.squares[1][3].piece = virus
            for row in game.board.squares:
                for square in row:
                    if (square.piece is not None
                            and square.piece.color == 'blue'
                            and square.piece.name == 'link'
                            and (square.row, square.col)
                            != remaining_enemy_link):
                        square.piece = None
            game.Yellow.link_eat = 3
            evaluator = StepRaceEvaluator(game, 'yellow')
            before = evaluator.margin(game)
            self.assertTrue(game.apply_skill(
                '404', (1, 3), (8, 5), True
            ))
            return evaluator.margin(game) - before

        # With the last enemy Link far away, swapping our Link next to EXIT
        # creates the faster winning route. If the Virus can capture that
        # Link next turn, preserving it near the target is better.
        self.assertGreater(score_swap((1, 0)), 0)
        self.assertLess(score_swap((2, 3)), 0)

    def test_support_reduces_the_risk_of_an_attacked_link(self):
        game = self.new_game()
        target = game.board.squares[8][5]
        self.assertEqual(target.piece.color, 'yellow')
        self.assertEqual(target.piece.name, 'link')

        attacker_source = game.board.squares[1][0]
        attacker = attacker_source.piece
        attacker_source.piece = None
        game.board.squares[7][5].piece = attacker
        view = game.observe('yellow')

        self.assertTrue(_piece_can_reach(
            view, game.board.squares[7][5].piece, (7, 5), (8, 5)
        ))
        supporter_source = game.board.squares[8][6]
        supporter = supporter_source.piece
        supporter_source.piece = None
        game.board.squares[5][4].piece = supporter
        unsupported_view = game.observe('yellow')
        unsupported_risk = _side_capture_risk(
            unsupported_view, 'yellow', 'yellow'
        )

        game.board.squares[5][4].piece = None
        game.board.squares[8][6].piece = supporter
        attacked_risk = _side_capture_risk(view, 'yellow', 'yellow')
        self.assertLess(attacked_risk, unsupported_risk)

    def test_extra_attacking_force_over_roots_raises_link_risk(self):
        game = self.new_game()
        for row in game.board.squares:
            for square in row:
                square.piece = None
        game.board.squares[5][4].piece = Link('yellow')
        game.board.squares[5][5].piece = Virus('yellow')
        game.board.squares[4][4].piece = Virus('blue')
        defended = _side_capture_risk(
            game.observe('yellow'), 'yellow', 'yellow'
        )

        game.board.squares[5][3].piece = Virus('blue')
        outnumbered = _side_capture_risk(
            game.observe('yellow'), 'yellow', 'yellow'
        )
        self.assertGreater(outnumbered, defended)

    def test_hidden_piece_identity_does_not_change_strategy_margin(self):
        game = self.new_game()
        alternate = deepcopy(game)
        evaluator = StepRaceEvaluator(game, 'yellow')

        blue_link = next(
            square for row in alternate.board.squares for square in row
            if square.piece is not None
            and square.piece.color == 'blue'
            and square.piece.name == 'link'
        )
        blue_virus = next(
            square for row in alternate.board.squares for square in row
            if square.piece is not None
            and square.piece.color == 'blue'
            and square.piece.name == 'virus'
        )
        blue_link.piece = Virus('blue')
        blue_virus.piece = Link('blue')

        move = game.legal_moves()[0]
        self.assertTrue(game.apply_move(move))
        self.assertTrue(alternate.apply_move(move))

        self.assertAlmostEqual(
            evaluator.margin(game), evaluator.margin(alternate)
        )

    def test_piece_can_reach_respects_sandbox_boost_and_lock(self):
        from modules.rl.strategy import _piece_can_reach

        game = self.new_game()
        for row in game.board.squares:
            for square in row:
                square.piece = None

        unlocked_sb = Link('yellow', sb=True, sb_captured=False)
        game.board.squares[5][3].piece = unlocked_sb
        self.assertTrue(_piece_can_reach(game, unlocked_sb, (5, 3), (3, 3)))
        self.assertTrue(_piece_can_reach(game, unlocked_sb, (5, 3), (4, 4)))

        captured_sb_link = Link('yellow', sb=True, sb_captured=True)
        game.board.squares[5][3].piece = captured_sb_link
        self.assertTrue(_piece_can_reach(game, captured_sb_link, (5, 3), (4, 3)))
        self.assertFalse(_piece_can_reach(game, captured_sb_link, (5, 3), (3, 3)))
        self.assertFalse(_piece_can_reach(game, captured_sb_link, (5, 3), (4, 4)))

        locked_sb_virus = Virus('yellow', sb=True, sb_captured=True)
        game.board.squares[5][3].piece = locked_sb_virus
        self.assertFalse(_piece_can_reach(game, locked_sb_virus, (5, 3), (4, 3)))


if __name__ == '__main__':
    unittest.main()

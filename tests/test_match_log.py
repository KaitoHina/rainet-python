"""Core action history recording, persistence, grouping, and replay tests."""

import tempfile
from pathlib import Path
import unittest

from modules.core.game import Game
from modules.core.match_log import (
  apply_recorded_action,
  build_match_record,
  delete_match_record,
  group_match_records,
  load_match_records,
  replay_game_from_record,
  save_match_record,
)
from modules.core.move import Move
from modules.core.player import Player


class MatchLogTests(unittest.TestCase):
  def test_action_history_records_moves_skills_pops_on_undo_and_hides_in_observe(self):
    skills = ('lb', 'fw', 'rv', '404', 'sb')
    game = Game(Player('modern', 'Alice', 'yellow', 'llllvvvv', skills),
                Player('modern', 'Bob', 'blue', 'vvvvllll', skills))

    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertTrue(game.apply_skill('404', (1, 0), (1, 1), True))
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))
    self.assertEqual(len(game.action_history), 3)
    self.assertEqual(game.action_history[0]['skill'], 'rv')
    self.assertEqual(game.action_history[1]['swap'], True)
    self.assertEqual(game.action_history[2]['type'], 'move')

    # observe() must clear private action history (e.g. RV / 404 targets).
    self.assertEqual(game.observe('yellow').action_history, [])
    self.assertEqual(game.observe('blue').action_history, [])

    game.undo()
    self.assertEqual(len(game.action_history), 2)
    game.undo()
    self.assertEqual(len(game.action_history), 1)

  def test_model_config_is_log_metadata_only_when_changed(self):
    skills = ('lb', 'fw', 'rv', '404', 'sb')
    game = Game(Player('modern', 'Alice', 'yellow', 'llllvvvv', skills),
                Player('modern', 'Bob', 'blue', 'vvvvllll', skills))
    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertTrue(game.apply_skill('404', (1, 0), (1, 1), True))
    self.assertTrue(game.apply_move(Move((8, 0), (7, 0))))

    initial = {'type': 'recursion', 'color': 'blue',
               'options': {'depth': 4, 'skill_deduction': 0}}
    changed = {'type': 'recursion', 'color': 'blue',
               'options': {'depth': 5, 'skill_deduction': 1}}
    record = build_match_record(
      game, winner_color='yellow', winner_name='Alice',
      model_configs={1: initial, 2: initial, 3: changed},
    )
    self.assertEqual(record.total_actions, 3)
    self.assertEqual([action['turn'] for action in record.actions], [1, 2, 3])
    self.assertEqual([action.get('model') for action in record.actions],
                     [initial, None, changed])
    self.assertTrue(all('model' not in action for action in game.action_history))
    replayed = replay_game_from_record(record)
    for action in record.actions:
      self.assertTrue(apply_recorded_action(replayed, action))
    self.assertEqual(replayed.turn, game.turn)

  def test_modern_match_replays_deterministically_including_rv_sb_za_404_fw(self):
    y_skills = ('lb', 'fw', 'rv', 'za', '404')
    b_skills = ('lb', 'fw', 'sb', 'za', '404')
    game = Game(Player('modern', 'Alice', 'yellow', 'llllvvvv', y_skills),
                Player('modern', 'Bob', 'blue', 'vvvvllll', b_skills))

    self.assertTrue(game.apply_skill('rv', (8, 0)))
    self.assertTrue(game.apply_skill('lb', (1, 0)))
    self.assertTrue(game.apply_skill('fw', (8, 1)))
    self.assertTrue(game.apply_skill('sb', (1, 0)))
    self.assertTrue(game.apply_skill('za', (8, 2)))
    self.assertTrue(game.apply_skill('404', (1, 1), (1, 2), True))
    self.assertTrue(game.apply_skill('fw', (8, 1)))  # remove FW
    self.assertTrue(game.apply_move(Move((1, 0), (3, 0))))

    record = build_match_record(
      game, initial_view='yellow', winner_color='yellow',
      winner_name='Alice', reason='give_up', resigned_color='blue',
      message='Alice wins (Bob gave up)',
    )
    replayed = replay_game_from_record(record)
    for action in record.actions:
      self.assertTrue(apply_recorded_action(replayed, action), action)

    self.assertEqual(replayed.turn, game.turn)
    self.assertEqual(replayed.board.occupied_mask, game.board.occupied_mask)
    self.assertEqual(replayed.board.firewall_mask, game.board.firewall_mask)
    self.assertEqual(replayed.board.rv_candidates, game.board.rv_candidates)
    for r in range(10):
      for c in range(8):
        p1 = game.board.squares[r][c].piece
        p2 = replayed.board.squares[r][c].piece
        self.assertEqual(p1 is None, p2 is None)
        if p1 is not None:
          self.assertEqual(
            (p1.name, p1.color, p1.lb, p1.sb, p1.sb_captured, p1.checked, p1.rv_unlocked),
            (p2.name, p2.color, p2.lb, p2.sb, p2.sb_captured, p2.checked, p2.rv_unlocked),
          )

  def test_save_load_group_filter_and_cascading_delete(self):
    game_c = Game(Player('classic', 'Y', 'yellow', 'llllvvvv'),
                  Player('classic', 'B', 'blue', 'vvvvllll'))
    game_c.apply_move(Move((8, 0), (7, 0)))
    game_m = Game(Player('modern', 'Y', 'yellow', 'llllvvvv'),
                  Player('modern', 'B', 'blue', 'vvvvllll'))
    game_m.apply_move(Move((8, 0), (7, 0)))

    with tempfile.TemporaryDirectory() as tmp:
      directory = Path(tmp)
      main_rec = build_match_record(
        game_m, initial_view='yellow', winner_color='yellow', winner_name='Y',
        message='Y wins', match_id='20261229_090000_main01',
        created_at='2026-12-29 09:00:00',
      )
      sub_1 = build_match_record(
        game_m, initial_view='yellow', winner_color='blue', winner_name='B',
        message='B wins', parent_id=main_rec.id, branch_from_turn=1,
        match_id='20261229_090100_sub001', created_at='2026-12-29 09:01:00',
      )
      sub_2 = build_match_record(
        game_m, initial_view='yellow', winner_color='yellow', winner_name='Y',
        message='Y wins', parent_id=main_rec.id, branch_from_turn=2,
        match_id='20261229_090200_sub002', created_at='2026-12-29 09:02:00',
      )
      classic_rec = build_match_record(
        game_c, initial_view='blue', winner_color='blue', winner_name='B',
        message='B wins', match_id='20261229_090500_clas01',
        created_at='2026-12-29 09:05:00',
      )
      for rec in (main_rec, sub_1, sub_2, classic_rec):
        save_match_record(rec, directory)
      (directory / 'corrupt.json').write_text('{not json', encoding='utf-8')

      loaded = load_match_records(directory)
      self.assertEqual(len(loaded), 4)

      grouped_all = group_match_records(loaded)
      self.assertEqual([root.id for root, _ in grouped_all],
                       [classic_rec.id, main_rec.id])
      self.assertEqual([child.id for child in grouped_all[1][1]],
                       [sub_1.id, sub_2.id])

      grouped_classic = group_match_records(loaded, ruleset='classic')
      self.assertEqual([root.id for root, _ in grouped_classic], [classic_rec.id])
      grouped_modern = group_match_records(loaded, ruleset='modern')
      self.assertEqual([root.id for root, _ in grouped_modern], [main_rec.id])
      self.assertEqual(len(grouped_modern[0][1]), 2)

      # Deleting one sub-log removes only that sub-log.
      self.assertEqual(delete_match_record(sub_1.id, directory), 1)
      after_sub = group_match_records(load_match_records(directory), ruleset='modern')
      self.assertEqual([child.id for child in after_sub[0][1]], [sub_2.id])

      # Deleting the main log cascades to its remaining sub-log.
      self.assertEqual(delete_match_record(main_rec.id, directory), 2)
      remaining = load_match_records(directory)
      self.assertEqual([rec.id for rec in remaining], [classic_rec.id])


if __name__ == '__main__':
  unittest.main()

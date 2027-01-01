"""Persistent completed-match logs and deterministic replay helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import uuid

from .game import Game
from .move import Move
from .player import Player
from .rules import resolve_ruleset


MATCH_LOGS_DIR = Path(__file__).resolve().parents[2] / 'match_logs'
RECORD_VERSION = 1


@dataclass(frozen=True)
class MatchRecord:
  """One completed match (or post-finish undo branch) stored on disk."""

  id: str
  created_at: str
  ruleset: str
  initial_view: str
  yellow: dict
  blue: dict
  actions: tuple[dict, ...]
  winner_color: str
  winner_name: str
  reason: str
  resigned_color: str | None
  message: str
  parent_id: str | None = None
  branch_from_turn: int | None = None
  path: Path | None = None

  @property
  def total_actions(self) -> int:
    return len(self.actions)

  def to_dict(self) -> dict:
    return {
      'version': RECORD_VERSION,
      'id': self.id,
      'parent_id': self.parent_id,
      'branch_from_turn': self.branch_from_turn,
      'created_at': self.created_at,
      'ruleset': self.ruleset,
      'initial_view': self.initial_view,
      'players': {
        'yellow': dict(self.yellow),
        'blue': dict(self.blue),
      },
      'actions': [dict(action) for action in self.actions],
      'result': {
        'winner_color': self.winner_color,
        'winner_name': self.winner_name,
        'reason': self.reason,
        'resigned_color': self.resigned_color,
        'message': self.message,
      },
    }


def _player_kind(player) -> str:
  if getattr(player, 'isHuman', True):
    return 'human'
  class_name = type(player).__name__.lower()
  if 'recursion' in class_name:
    return 'recursion'
  if hasattr(player, 'model'):
    return 'model'
  return 'random'


def _serialize_player(player) -> dict:
  return {
    'name': str(player.name),
    'is_human': bool(player.isHuman),
    'kind': _player_kind(player),
    'piece_init': str(player.pieceInit),
    'selected_skills': list(player.selected_skills),
  }


def build_match_record(game, *, initial_view: str = 'yellow',
                       winner_color: str, winner_name: str,
                       reason: str = 'win', message: str = '',
                       resigned_color: str | None = None,
                       parent_id: str | None = None,
                       branch_from_turn: int | None = None,
                       match_id: str | None = None,
                       created_at: str | None = None,
                       model_configs: dict[int, dict] | None = None) -> MatchRecord:
  """Snapshot a finished game and its exact action history."""
  now = datetime.now()
  stamp = created_at or now.strftime('%Y-%m-%d %H:%M:%S')
  record_id = match_id or f'{now.strftime("%Y%m%d_%H%M%S")}_{uuid.uuid4().hex[:6]}'
  view = 'blue' if initial_view in ('blue', 'god_blue') else 'yellow'
  actions = game.action_history
  model_configs = model_configs or {}
  previous_model = None
  for action in actions:
    model = model_configs.get(action['turn'])
    if model is not None and model != previous_model:
      action['model'] = model
      previous_model = model
  return MatchRecord(
    id=record_id,
    created_at=stamp,
    ruleset=game.ruleset.name,
    initial_view=view,
    yellow=_serialize_player(game.Yellow),
    blue=_serialize_player(game.Blue),
    actions=tuple(actions),
    winner_color=winner_color,
    winner_name=winner_name,
    reason=reason,
    resigned_color=resigned_color,
    message=message,
    parent_id=parent_id,
    branch_from_turn=branch_from_turn,
  )


def _record_from_dict(data: dict, path: Path | None = None) -> MatchRecord | None:
  if not isinstance(data, dict):
    return None
  try:
    ruleset = resolve_ruleset(data['ruleset']).name
    players = data['players']
    yellow = players['yellow']
    blue = players['blue']
    result = data['result']
    actions = data['actions']
    if (not isinstance(yellow, dict) or not isinstance(blue, dict) or
        not isinstance(result, dict) or not isinstance(actions, list)):
      return None
    for side in (yellow, blue):
      resolve_ruleset(ruleset).select_skills(side['selected_skills'])
      if not isinstance(side.get('piece_init'), str) or len(side['piece_init']) != 8:
        return None
    record_id = str(data['id'])
    created_at = str(data['created_at'])
    initial_view = 'blue' if data.get('initial_view') == 'blue' else 'yellow'
    parent_id = data.get('parent_id')
    if parent_id is not None:
      parent_id = str(parent_id)
    branch_turn = data.get('branch_from_turn')
    if branch_turn is not None and type(branch_turn) is not int:
      return None
    return MatchRecord(
      id=record_id,
      created_at=created_at,
      ruleset=ruleset,
      initial_view=initial_view,
      yellow={
        'name': str(yellow.get('name', 'Yellow')),
        'is_human': bool(yellow.get('is_human', True)),
        'kind': str(yellow.get('kind', 'human')),
        'piece_init': str(yellow['piece_init']),
        'selected_skills': list(yellow['selected_skills']),
      },
      blue={
        'name': str(blue.get('name', 'Blue')),
        'is_human': bool(blue.get('is_human', True)),
        'kind': str(blue.get('kind', 'human')),
        'piece_init': str(blue['piece_init']),
        'selected_skills': list(blue['selected_skills']),
      },
      actions=tuple(dict(item) for item in actions if isinstance(item, dict)),
      winner_color=str(result.get('winner_color', '')),
      winner_name=str(result.get('winner_name', '')),
      reason=str(result.get('reason', 'win')),
      resigned_color=(None if result.get('resigned_color') is None
                      else str(result['resigned_color'])),
      message=str(result.get('message', '')),
      parent_id=parent_id,
      branch_from_turn=branch_turn,
      path=path,
    )
  except (KeyError, TypeError, ValueError):
    return None


def save_match_record(record: MatchRecord, directory=None) -> Path:
  """Write one completed match log atomically into ``match_logs/``."""
  folder = MATCH_LOGS_DIR if directory is None else Path(directory)
  folder.mkdir(parents=True, exist_ok=True)
  destination = folder / f'{record.id}.json'
  temporary = destination.with_name(destination.name + '.tmp')
  temporary.write_text(
    json.dumps(record.to_dict(), ensure_ascii=False, indent=2) + '\n',
    encoding='utf-8',
  )
  temporary.replace(destination)
  return destination


def load_match_record(path: Path) -> MatchRecord | None:
  try:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return None
  return _record_from_dict(data, path=Path(path))


def load_match_records(directory=None) -> list[MatchRecord]:
  """Load all valid saved match records sorted newest-first."""
  folder = MATCH_LOGS_DIR if directory is None else Path(directory)
  if not folder.is_dir():
    return []
  records = []
  for file_path in folder.glob('*.json'):
    record = load_match_record(file_path)
    if record is not None:
      records.append(record)
  records.sort(key=lambda item: (item.created_at, item.id), reverse=True)
  return records


def group_match_records(
  records: list[MatchRecord], *, ruleset: str | None = None,
) -> list[tuple[MatchRecord, list[MatchRecord]]]:
  """Filter by ruleset and attach undo-branch sub-logs to their parent log."""
  if ruleset in ('classic', 'modern'):
    filtered = [record for record in records if record.ruleset == ruleset]
  else:
    filtered = list(records)
  by_id = {record.id: record for record in filtered}
  children_by_parent: dict[str, list[MatchRecord]] = {}
  roots = []
  for record in filtered:
    if record.parent_id is not None and record.parent_id in by_id:
      children_by_parent.setdefault(record.parent_id, []).append(record)
    else:
      roots.append(record)
  roots.sort(key=lambda item: (item.created_at, item.id), reverse=True)
  grouped = []
  for root in roots:
    children = sorted(
      children_by_parent.get(root.id, ()),
      key=lambda item: (item.created_at, item.id),
    )
    grouped.append((root, children))
  return grouped


def opponent_win_stats(
  records: list[MatchRecord],
  kinds: tuple[str, ...] = ('random', 'recursion'),
  *, include_branches: bool = False,
) -> dict[str, tuple[int, int]]:
  """Return ``{kind: (wins, total)}`` for completed human-vs-AI matches."""
  wins = {kind: 0 for kind in kinds}
  totals = {kind: 0 for kind in kinds}
  for record in records:
    if not include_branches and record.parent_id is not None:
      continue
    y_human = bool(record.yellow.get('is_human', True))
    b_human = bool(record.blue.get('is_human', True))
    if y_human == b_human:
      continue
    human_color = 'yellow' if y_human else 'blue'
    ai_side = record.blue if y_human else record.yellow
    kind = ai_side.get('kind', '')
    if kind not in totals:
      continue
    totals[kind] += 1
    if record.winner_color == human_color:
      wins[kind] += 1
  return {kind: (wins[kind], totals[kind]) for kind in kinds}


def delete_match_record(record_id: str, directory=None) -> int:
  """Delete a record and, if it is a main record, any sub-logs under it."""
  folder = MATCH_LOGS_DIR if directory is None else Path(directory)
  if not folder.is_dir():
    return 0
  records = load_match_records(folder)
  targets = [
    record for record in records
    if record.id == record_id or record.parent_id == record_id
  ]
  removed = 0
  for record in targets:
    if record.path is not None and record.path.exists():
      try:
        record.path.unlink()
        removed += 1
      except OSError:
        pass
  return removed


def replay_game_from_record(record: MatchRecord, *, game_cls=Game,
                            **game_kwargs):
  """Construct a fresh game at turn 1 matching a saved record's opening."""
  yellow = Player(
    record.ruleset, record.yellow['name'], 'yellow',
    record.yellow['piece_init'], record.yellow['selected_skills'],
  )
  yellow.isHuman = bool(record.yellow.get('is_human', True))
  blue = Player(
    record.ruleset, record.blue['name'], 'blue',
    record.blue['piece_init'], record.blue['selected_skills'],
  )
  blue.isHuman = bool(record.blue.get('is_human', True))
  return game_cls(yellow, blue, **game_kwargs)


def apply_recorded_action(game, action: dict) -> bool:
  """Apply one recorded move or skill action to a replay game."""
  kind = action.get('type')
  if kind == 'move':
    start = tuple(action['start'])
    end = tuple(action['end'])
    return game.apply_move(Move(start, end))
  if kind == 'skill':
    target0 = tuple(action['target0'])
    target1 = (None if action.get('target1') is None
               else tuple(action['target1']))
    return game.apply_skill(action['skill'], target0, target1,
                            action.get('swap'))
  return False

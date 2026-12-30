"""Check that an AI's decision depends only on what the rules make public.

The invariant: ``Game.observe(color)`` is the only view an AI is allowed to
use.  So if two games expose the same observed view, the AI must make the
same decision and visit the same number of search nodes.  Anything else
means the AI read hidden state (an opponent's unrevealed piece kind, an
unrevealed skill, a trap, a hidden server entry).

This is generic: a test only supplies a builder for the two games and the
AI factory.  It works for any hidden bit -- piece kind, skill choice, trap
position, server entry, skill status -- because it compares the observed
views instead of listing the hidden cases.
"""

import contextlib
import io
import random


def view_key(game, color):
  """Canonical snapshot of everything ``observe(color)`` makes public.

  Two games with the same key give the AI exactly the same information, so
  any difference in the AI's answer is a leak.  Keep this in step with
  ``Game.observe``: every field observe copies or masks must appear here.
  """
  view = game.observe(color)
  board = tuple(
    (
      square.piece.name if square.piece is not None else None,
      square.piece.color if square.piece is not None else None,
      square.piece.lb if square.piece is not None else None,
      square.piece.checked if square.piece is not None else None,
      square.piece.sb if square.piece is not None else None,
      square.piece.sb_captured if square.piece is not None else None,
      square.piece.rv_unlocked if square.piece is not None else None,
      square.fw.color if square.fw is not None else None,
      square.rv.color if square.rv is not None else None,
    )
    for row in view.board.squares for square in row
  )
  players = tuple(
    (player.color, player.link_eat, player.link_enter,
     player.virus_eat, player.virus_enter,
     tuple(sorted(player.skills)),
     tuple(piece.name for piece in player.serverStack))
    for player in view.players
  )
  return board, players, view.turn, view.player.color


def _move_key(move):
  """A comparable key for a decision's move (Move or None)."""
  if move is None:
    return None
  return (tuple(move.start), tuple(move.end))


def _skill_key(skill, game):
  """A comparable key for a decision's skill (list or None).

  Target objects may be tuples (positions) or Piece objects.  A Piece is
  keyed by the square it occupies, so two games that pick the same square
  compare equal regardless of the object identity or hidden kind.
  """
  if skill is None:
    return None
  out = [skill[0]]
  for value in skill[1:]:
    if isinstance(value, (tuple, list)):
      out.append(tuple(value))
    elif hasattr(value, 'color'):
      out.append(tuple(game.board.position_of(value) or ()))
    else:
      out.append(value)
  return tuple(out)


def assert_no_hidden_leak(test_case, builder, ai_factory, *,
                          color='yellow', seed=0):
  """Assert the AI cannot tell two games apart through hidden state.

  ``builder(game)`` sets the hidden state on one game.  It is called twice:
  once per game, so the test can give the two games opposite hidden kinds.
  The test asserts the observed views are equal first -- if they are not the
  comparison is meaningless -- and then that the decisions and node counts
  match.
  """
  from modules.core.game import Game
  from modules.core.player import Player

  games = []
  for index in range(2):
    ai = ai_factory()
    opponent_color = 'blue' if ai.color == 'yellow' else 'yellow'
    opponent = Player(ai.ruleset, 'Opponent', opponent_color,
                      'llllvvvv', tuple(ai.skills) or None)
    game = Game(ai if ai.color == 'yellow' else opponent,
                opponent if ai.color == 'yellow' else ai)
    builder(game, index)
    # Yellow moves first.  If the AI is blue, advance so it is its turn.
    if ai.color == 'blue':
      game.next_player()
    games.append((game, ai))

  first, second = games
  test_case.assertEqual(
    view_key(first[0], color), view_key(second[0], color),
    'the two games must expose the same observed view for this test to '
    'mean anything')

  results = []
  for game, ai in games:
    random.seed(seed)
    with contextlib.redirect_stdout(io.StringIO()):
      decision = ai.decision(game)
    results.append((
      _move_key(decision.get('move')),
      _skill_key(decision.get('skill'), game),
      getattr(ai, 'counter', None),
    ))
  test_case.assertEqual(
    results[0], results[1],
    'the AI answered differently for two public states that are the same: '
    'it read hidden information')


def assert_no_hidden_read(test_case, ai_factory, *, color='yellow'):
  """Assert the AI never reads an unrevealed enemy piece's kind.

  The decision-equality check above cannot catch an AI that reads hidden
  state but happens not to act on it.  This builds a tripwire piece whose
  ``name`` records reads: ``observe`` masks unchecked pieces without
  reading their name, so any read during ``decision`` came from the AI.
  """
  from modules.core.game import Game
  from modules.core.piece import Link
  from modules.core.player import Player

  reads = []

  class Tripwire(Link):
    @property
    def name(self):
      reads.append('name')
      return self.__dict__.get('_name', 'link')

    @name.setter
    def name(self, value):
      self.__dict__['_name'] = value

  ai = ai_factory()
  opponent = Player(ai.ruleset, 'Opponent', 'blue', 'llllvvvv',
                    tuple(ai.skills) or None)
  game = Game(ai, opponent)
  tripwire = Tripwire('blue')
  tripwire.checked = False
  game.board.squares[2][3].piece = tripwire

  reads.clear()
  with contextlib.redirect_stdout(io.StringIO()):
    ai.decision(game)
  test_case.assertEqual(
    reads, [],
    'the AI read the hidden kind of an unrevealed enemy piece')

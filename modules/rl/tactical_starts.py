"""Optional midgame starts that expose scarce 404 decisions during training."""

from __future__ import annotations

from ..core.const import EXITPOS
from .strategy import _piece_can_reach


def _pieces(game, color, kind):
    return [
        square for row in game.board.squares for square in row
        if square.piece is not None
        and square.piece.color == color
        and square.piece.name == kind
    ]


def _move_piece(game, source, target):
    destination = game.board.squares[target[0]][target[1]]
    if destination.piece is not None:
        raise RuntimeError('Tactical start destination is occupied')
    destination.piece = source.piece
    source.piece = None


def prepare_tactical_start(game, color, scenario, *, rng=None):
    """Set up a legal rules state with a checked piece or a near-exit Virus.

    These states provide learning examples; they do not restrict legal actions
    or prescribe a skill choice. The game core still resolves every turn.
    """
    if scenario not in ('entry', 'rescue', 'capture', 'known_capture', 'defense'):
        raise ValueError('Unknown tactical start')
    own = game.Yellow if color == 'yellow' else game.Blue
    opponent = game.Blue if color == 'yellow' else game.Yellow
    if game.player.color != color:
        game.next_player()

    if scenario == 'defense':
        # An opposing LB Link can reach the server in two moves. The learner
        # has a turn to occupy or cover the two approach squares.
        gate_row = 8 if color == 'yellow' else 1
        near = (gate_row, 2)
        attacker = (5, 3) if color == 'yellow' else (4, 3)
        corridor = (7, 3) if color == 'yellow' else (2, 3)
        near_square = game.board.squares[near[0]][near[1]]
        if near_square.piece is not None:
            reserve = next(square for row in game.board.squares
                           for square in row if 3 <= square.row <= 6
                           and square.piece is None)
            _move_piece(game, near_square, (reserve.row, reserve.col))
        corridor_square = game.board.squares[corridor[0]][corridor[1]]
        if corridor_square.piece is not None:
            reserve = next(square for row in game.board.squares
                           for square in row if 3 <= square.row <= 6
                           and square.piece is None)
            _move_piece(game, corridor_square, (reserve.row, reserve.col))
        _move_piece(game, _pieces(game, color, 'virus')[0], near)
        _move_piece(game, next(square for square in _pieces(game, color, 'virus')
                               if (square.row, square.col) != near),
                    (gate_row, 4))
        _move_piece(game, _pieces(game, opponent.color, 'link')[0], attacker)
        lb = opponent.skills.get('lb')
        if lb is not None:
            # Only a player who actually owns LB can have a boosted attacker.
            game.board.squares[attacker[0]][attacker[1]].piece.lb = True
            lb.used = True
    elif scenario == 'entry':
        gate = (1, 3) if color == 'yellow' else (8, 3)
        # Three earlier Link captures make the next entry decisive. Remove
        # those pieces before relocating nearby defenders.
        for square in _pieces(game, opponent.color, 'link')[:3]:
            square.piece = None
        own.link_eat = 3
        for square in list(_pieces(game, opponent.color, 'virus')
                           + _pieces(game, opponent.color, 'link')):
            position = square.row, square.col
            if not _piece_can_reach(game, square.piece, position, gate):
                continue
            reserve_row = 3 if color == 'yellow' else 6
            reserve = next(
                game.board.squares[reserve_row][column]
                for column in range(8)
                if game.board.squares[reserve_row][column].piece is None
            )
            _move_piece(game, square, (reserve.row, reserve.col))
        _move_piece(game, _pieces(game, color, 'virus')[0], gate)
        if not any(move.end in EXITPOS[color]
                   for move in game.board.legal_moves_from(gate)):
            raise RuntimeError('Tactical Link entry was blocked')
    elif scenario in ('capture', 'known_capture'):
        # A hanging Link is one move from a Virus, with the rest of the
        # formation left in place. Its identity is hidden in the observation.
        if rng is None:
            virus_target, link_target = (
                ((5, 3), (4, 3)) if color == 'yellow'
                else ((4, 3), (5, 3))
            )
        else:
            source_rows = (5, 6) if color == 'yellow' else (3, 4)
            source_row = source_rows[int(rng.integers(2))]
            column = int(rng.integers(1, 7))
            virus_target = (source_row, column)
            link_target = (source_row + (-1 if color == 'yellow' else 1),
                           column)
        _move_piece(game, _pieces(game, color, 'virus')[0], virus_target)
        _move_piece(game, _pieces(game, opponent.color, 'link')[0], link_target)
        if scenario == 'known_capture':
            game.board.squares[link_target[0]][link_target[1]].piece.checked = True
            vc = own.skills.get('vc')
            if vc is not None:
                vc.used = True
        if not any(move.end == link_target
                   for move in game.legal_moves_from(virus_target)):
            raise RuntimeError('Tactical capture is not legal')
    else:
        link = _pieces(game, color, 'link')[0]
        link.piece.checked = True
        vc = opponent.skills.get('vc')
        if vc is not None:
            vc.used = True
        direction = -1 if color == 'yellow' else 1
        if rng is not None:
            source_rows = (5, 6) if color == 'yellow' else (3, 4)
            target = (source_rows[int(rng.integers(2))],
                      int(rng.integers(1, 7)))
            _move_piece(game, link, target)
            threat = (target[0] + direction, target[1])
        else:
            threat = (link.row + direction, link.col)
        if game.board.squares[threat[0]][threat[1]].piece is not None:
            raise RuntimeError('Tactical rescue square is occupied')
        _move_piece(game, _pieces(game, opponent.color, 'virus')[0], threat)

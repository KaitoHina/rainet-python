"""Compact policy actions mapped to the unchanged core game commands.

Piece slots are ordered by their visible board positions from the acting
player's perspective. A move is a piece slot and a relative direction; skill
slots use the same position ordering. The rules engine remains authoritative
for which decoded actions are legal.
"""

from itertools import combinations

from ..core.const import COLS, ROWS


class CompactActionCodec:
    """Encode every core action in 248 reusable policy positions."""

    move_deltas = (
        (-2, 0), (-1, 0), (1, 0), (2, 0),
        (0, -2), (0, -1), (0, 1), (0, 2),
        (-1, -1), (-1, 1), (1, -1), (1, 1),
    )
    piece_slots = 8
    square_count = ROWS * COLS
    pairs = tuple(combinations(range(piece_slots), 2))
    lb_start = piece_slots * len(move_deltas)
    fw_start = lb_start + piece_slots
    vc_start = fw_start + square_count
    swap_start = vc_start + piece_slots
    size = swap_start + 2 * len(pairs)

    @staticmethod
    def _oriented(position, color):
        row, col = position
        return (ROWS - 1 - row, col) if color == 'blue' else (row, col)

    @classmethod
    def _positions(cls, game, color):
        positions = {'own': [], 'enemy': []}
        for row in game.board.squares:
            for square in row:
                piece = square.piece
                if piece is None:
                    continue
                key = 'own' if piece.color == color else 'enemy'
                positions[key].append((square.row, square.col))
        for group in positions.values():
            group.sort(key=lambda position: cls._oriented(position, color))
        return positions

    @classmethod
    def encode(cls, action, game, color):
        """Return the policy index for a core action on this board."""
        positions = cls._positions(game, color)
        kind = action[0]
        if kind == 'move':
            slot = positions['own'].index(action[1])
            start = cls._oriented(action[1], color)
            end = cls._oriented(action[2], color)
            delta = (end[0] - start[0], end[1] - start[1])
            return slot * len(cls.move_deltas) + cls.move_deltas.index(delta)
        if kind == 'lb':
            return cls.lb_start + positions['own'].index(action[1])
        if kind == 'fw':
            row, col = cls._oriented(action[1], color)
            return cls.fw_start + row * COLS + col
        if kind == 'vc':
            return cls.vc_start + positions['enemy'].index(action[1])
        if kind == '404':
            slots = tuple(sorted((positions['own'].index(action[1]),
                                  positions['own'].index(action[2]))))
            return cls.swap_start + 2 * cls.pairs.index(slots) + int(action[3])
        raise ValueError(f'Unsupported action kind: {kind}')

    @classmethod
    def decode(cls, index, game, color):
        """Return a core action, or ``None`` for an unused piece slot."""
        if not 0 <= index < cls.size:
            return None
        positions = cls._positions(game, color)
        own = positions['own']
        enemy = positions['enemy']
        if index < cls.lb_start:
            slot, direction = divmod(index, len(cls.move_deltas))
            if slot >= len(own):
                return None
            start = own[slot]
            row, col = cls._oriented(start, color)
            row_delta, col_delta = cls.move_deltas[direction]
            end = cls._oriented((row + row_delta, col + col_delta), color)
            if not game.board.on_board(*end):
                return None
            return 'move', start, end
        if index < cls.fw_start:
            slot = index - cls.lb_start
            return ('lb', own[slot]) if slot < len(own) else None
        if index < cls.vc_start:
            square = index - cls.fw_start
            return 'fw', cls._oriented(divmod(square, COLS), color)
        if index < cls.swap_start:
            slot = index - cls.vc_start
            return ('vc', enemy[slot]) if slot < len(enemy) else None
        pair_index, swap = divmod(index - cls.swap_start, 2)
        first, second = cls.pairs[pair_index]
        if second >= len(own):
            return None
        start, end = sorted((own[first], own[second]))
        return '404', start, end, bool(swap)


class ModernActionCodec(CompactActionCodec):
    """Keep classic slots stable and append RV, SB, and ZA actions."""

    rv_start = CompactActionCodec.size
    sb_start = rv_start + CompactActionCodec.piece_slots
    za_start = sb_start + 2 * CompactActionCodec.piece_slots
    size = za_start + 3 * CompactActionCodec.piece_slots

    @classmethod
    def encode(cls, action, game, color):
        kind = action[0]
        if kind not in ('rv', 'sb', 'za'):
            return CompactActionCodec.encode(action, game, color)
        positions = cls._positions(game, color)
        if kind == 'rv':
            return cls.rv_start + positions['own'].index(action[1])
        if kind == 'sb':
            group = ('own' if action[1] in positions['own'] else 'enemy')
            return (cls.sb_start + (0 if group == 'own' else cls.piece_slots)
                    + positions[group].index(action[1]))
        start = cls._oriented(action[1], color)
        end = cls._oriented(action[2], color)
        distance = start[0] - end[0]
        if start[1] != end[1] or not 1 <= distance <= 3:
            raise ValueError('ZA destination must be 1-3 squares forward')
        return (cls.za_start + positions['own'].index(action[1]) * 3
                + distance - 1)

    @classmethod
    def decode(cls, index, game, color):
        if not 0 <= index < cls.size:
            return None
        if index < cls.rv_start:
            return CompactActionCodec.decode(index, game, color)
        positions = cls._positions(game, color)
        own, enemy = positions['own'], positions['enemy']
        if index < cls.sb_start:
            slot = index - cls.rv_start
            return ('rv', own[slot]) if slot < len(own) else None
        if index < cls.za_start:
            slot = index - cls.sb_start
            group = own if slot < cls.piece_slots else enemy
            slot %= cls.piece_slots
            return ('sb', group[slot]) if slot < len(group) else None
        slot, distance = divmod(index - cls.za_start, 3)
        if slot >= len(own):
            return None
        start = own[slot]
        row, col = cls._oriented(start, color)
        end = cls._oriented((row - distance - 1, col), color)
        return ('za', start, end) if game.board.on_board(*end) else None

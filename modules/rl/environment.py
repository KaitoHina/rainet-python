"""A small Gymnasium-like adapter around the headless Rai-Net game core.

The environment deliberately has no pygame dependency.  ``Game`` remains the
general rules model used by the desktop UI, while :class:`RaiNetEnv` exposes a
fixed numeric observation and a fixed discrete action table for training code.
"""

from __future__ import annotations

from copy import deepcopy
import random
from operator import index as integer_index
from typing import Optional

from ..core.const import COLS, ROWS, SKILLS
from ..core.game import Game
from ..core.move import Move
from ..core.piece import Piece
from ..core.player import Player


class DiscreteSpace:
    """Minimal replacement for ``gymnasium.spaces.Discrete``.

    Keeping this tiny object local means the environment works in projects
    that do not want to install Gymnasium just to run a rules test.
    """

    def __init__(self, n: int):
        if n <= 0:
            raise ValueError('Discrete space size must be positive')
        self.n = n

    def contains(self, value) -> bool:
        if isinstance(value, bool):
            return False
        try:
            value = integer_index(value)
        except TypeError:
            return False
        return 0 <= value < self.n

    def sample(self, rng: Optional[random.Random] = None) -> int:
        source = random if rng is None else rng
        return source.randrange(self.n)


class RaiNetEnv:
    """Turn-based RL adapter that delegates all rules to :class:`Game`.

    ``control_color=None`` creates a self-play style environment: each call to
    :meth:`step` acts for whichever player owns the current turn.  Set it to
    ``'yellow'`` or ``'blue'`` to keep a fixed learning perspective.  In fixed
    mode an action is accepted only on that player's turn; callers can use an
    AI player or another environment instance to advance the other side.
    """

    _DEFAULT_FORMATIONS = {'yellow': 'vvvvllll', 'blue': 'llllvvvv'}
    _OBSERVATION_SIZE = ROWS * COLS * 4 + 2 * 8 + 2 * (4 + len(SKILLS)) + 3

    def __init__(self, yellow=None, blue=None, *, control_color=None,
                 max_steps: int = 512):
        if control_color not in (None, 'yellow', 'blue'):
            raise ValueError("control_color must be None, 'yellow', or 'blue'")
        if type(max_steps) is not int or max_steps <= 0:
            raise ValueError('max_steps must be a positive integer')

        self.control_color = control_color
        self.max_steps = max_steps
        self._yellow_template = yellow
        self._blue_template = blue
        self._rng = random.Random()
        self._steps = 0
        self._terminated = False
        self._truncated = False
        self.game = None

        self._actions = self._build_actions()
        self._action_indices = {
            action: index for index, action in enumerate(self._actions)
        }
        self.action_space = DiscreteSpace(len(self._actions))
        self.observation_shape = (self._OBSERVATION_SIZE,)
        self.observation_space = {
            'shape': self.observation_shape,
            'dtype': 'int64',
            'low': 0,
        }

    @staticmethod
    def _build_actions():
        coordinates = [(row, col) for row in range(ROWS) for col in range(COLS)]
        actions = []

        for start in coordinates:
            for end in coordinates:
                if start != end:
                    actions.append(('move', start, end))

        for skill in ('lb', 'fw', 'vc'):
            actions.extend((skill, target) for target in coordinates)

        # 404 is symmetric in its two selected squares.  Store each unordered
        # pair once and retain both possible swap choices.
        for first, start in enumerate(coordinates):
            for second in range(first + 1, len(coordinates)):
                end = coordinates[second]
                actions.append(('404', start, end, False))
                actions.append(('404', start, end, True))

        return tuple(actions)

    @property
    def actions(self):
        """Return the immutable action table used by discrete indices."""
        return self._actions

    def reset(self, seed=None, *, yellow=None, blue=None, options=None):
        """Create a fresh core game and return ``(observation, info)``.

        Player objects are deep-copied so resetting an environment never
        mutates a caller's UI player or AI policy state.  ``options`` is kept
        for Gymnasium compatibility and is currently informational.
        """
        if seed is not None:
            self._rng.seed(seed)
        if yellow is not None:
            self._yellow_template = yellow
        if blue is not None:
            self._blue_template = blue

        yellow_player = self._new_player('yellow', self._yellow_template)
        blue_player = self._new_player('blue', self._blue_template)
        self.game = Game(yellow_player, blue_player)
        self._steps = 0
        self._terminated = False
        self._truncated = False

        info = {
            'seed': seed,
            'control_color': self.control_color,
            'options': {} if options is None else dict(options),
        }
        return self.observation(), info

    def _new_player(self, color: str, template):
        if template is None:
            return Player('classic', None, color, self._DEFAULT_FORMATIONS[color])
        player = deepcopy(template)
        if player.color != color:
            raise ValueError(f'{color} environment player has color {player.color}')
        return player

    def observation(self):
        """Return a fixed-length integer tuple from the active perspective."""
        if self.game is None:
            self.reset()
        perspective = self._perspective_color()
        visible_game = self.game.observe(perspective)
        values = []

        for row in visible_game.board.squares:
            for square in row:
                piece = square.piece
                values.extend((
                    self._piece_code(piece, perspective),
                    int(piece is not None and piece.lb),
                    int(piece is not None and piece.checked),
                    self._firewall_code(square.fw, perspective),
                ))

        for player in (visible_game.Yellow, visible_game.Blue):
            for piece in player.serverStack[:8]:
                values.append(self._piece_code(piece, perspective))
            values.extend([0] * (8 - min(8, len(player.serverStack))))

        for player in (visible_game.Yellow, visible_game.Blue):
            values.extend((
                player.link_eat,
                player.link_enter,
                player.virus_eat,
                player.virus_enter,
            ))
            values.extend(int(player.skills[name].used) for name in SKILLS)

        values.extend((
            int(visible_game.player.color == perspective),
            visible_game.turn % 2,
            int(self._terminated),
        ))
        result = tuple(values)
        if len(result) != self._OBSERVATION_SIZE:
            raise RuntimeError('RaiNetEnv produced an observation with the wrong shape')
        return result

    @staticmethod
    def _piece_code(piece: Optional[Piece], perspective: str) -> int:
        if piece is None:
            return 0
        if piece.name == 'link':
            kind = 1
        elif piece.name == 'virus':
            kind = 2
        else:
            kind = 3
        return kind if piece.color == perspective else kind + 3

    @staticmethod
    def _firewall_code(firewall, perspective: str) -> int:
        if firewall is None:
            return 0
        return 1 if firewall.color == perspective else 2

    def action_mask(self):
        """Return a tuple of 0/1 values aligned with :attr:`actions`."""
        mask = [0] * self.action_space.n
        if self.game is None:
            self.reset()
        if self._terminated or self._truncated:
            return tuple(mask)
        if (self.control_color is not None and
                self.game.player.color != self.control_color):
            return tuple(mask)

        moves = self.game.legal_moves()
        if self.game.winner(moves) is not None:
            return tuple(mask)
        for move in moves:
            action = ('move', move.start, move.end)
            mask[self._action_indices[action]] = 1

        coordinates = [(row, col) for row in range(ROWS) for col in range(COLS)]
        for skill in ('lb', 'fw', 'vc'):
            for target in coordinates:
                if self.game.is_skill_legal(skill, target):
                    mask[self._action_indices[(skill, target)]] = 1

        own_positions = [
            (square.row, square.col)
            for row in self.game.board.squares
            for square in row
            if square.has_ally_piece(self.game.player.color)
        ]
        for first_index, start in enumerate(own_positions):
            for end in own_positions[first_index + 1:]:
                for swap in (False, True):
                    if self.game.is_skill_legal('404', start, end, swap):
                        mask[self._action_indices[
                            ('404', start, end, swap)]] = 1
        return tuple(mask)

    def step(self, action):
        """Apply one discrete action and return Gymnasium-style values."""
        if self.game is None:
            self.reset()
        if self._terminated or self._truncated:
            return (self.observation(), 0.0, self._terminated,
                    self._truncated, {'already_done': True})
        winner = self.game.winner()
        if winner is not None:
            self._terminated = True
            self.game.gameOver = True
            return (self.observation(), 0.0, True, False,
                    {'already_done': True, 'winner': winner.color})

        info = {'action': action, 'valid_action': False}
        if not self.action_space.contains(action):
            return self._invalid_step(info, 'action_out_of_range')
        action_index = integer_index(action)
        if (self.control_color is not None and
                self.game.player.color != self.control_color):
            return self._invalid_step(info, 'not_controlled_turn')
        if not self.action_mask()[action_index]:
            return self._invalid_step(info, 'illegal_action')

        acting_color = self.game.player.color
        encoded = self._actions[action_index]
        if not self._apply_encoded_action(encoded):
            return self._invalid_step(info, 'core_rejected_action')

        self._steps += 1
        winner = self.game.winner()
        self._terminated = winner is not None
        self._truncated = not self._terminated and self._steps >= self.max_steps
        self.game.gameOver = self._terminated
        info.update({
            'valid_action': True,
            'action_type': encoded[0],
            'turn': self.game.turn,
            'winner': None if winner is None else winner.color,
        })
        reward_color = self.control_color or acting_color
        if winner is None:
            reward = 0.0
        else:
            reward = 1.0 if winner.color == reward_color else -1.0
        return (self.observation(), reward, self._terminated,
                self._truncated, info)

    def _invalid_step(self, info, reason):
        self._steps += 1
        self._truncated = self._steps >= self.max_steps
        info['reason'] = reason
        return self.observation(), -0.1, False, self._truncated, info

    def _apply_encoded_action(self, action) -> bool:
        kind = action[0]
        if kind == 'move':
            start, end = action[1], action[2]
            return self.game.apply_move(Move(start, end))
        if kind == '404':
            return self.game.apply_skill('404', action[1], action[2], action[3])
        return self.game.apply_skill(kind, action[1])

    def _perspective_color(self) -> str:
        if self.control_color is not None:
            return self.control_color
        if self.game is None:
            return 'yellow'
        return self.game.player.color

    def close(self):
        """Match the common environment interface; no resources need closing."""
        return None

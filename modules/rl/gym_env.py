"""Gymnasium duel environment for PPO vs Recursion or PPO self-play."""

from __future__ import annotations

from typing import Optional
import contextlib
import io

try:
    import gymnasium as gym
    import numpy as np
    from gymnasium import spaces
except ImportError as error:  # pragma: no cover - depends on optional training extras
    raise ImportError(
        'RaiNetDuelEnv requires the RL training packages. Install the '
        'requirements from requirements-rl.txt in your Conda environment.'
    ) from error

from ai.search_policy import SearchPolicy
from ai.BattleArray import battleArraies
from ..core.move import Move
from ..core.player import Player
from .action_codec import CompactActionCodec
from .action_features import (
    ACTION_CONTEXT_SIZE,
    FEATURES_PER_MOVE,
    LB_ACTION_CONTEXT_SIZE,
    LEGACY_FEATURES_PER_MOVE,
    LEGACY_MOVE_ACTION_CONTEXT_SIZE,
    MOVE_ACTION_CONTEXT_SIZE,
    SKILL_ACTION_CONTEXT_SIZE,
    action_context as encode_action_context,
    lb_action_context as encode_lb_action_context,
    move_action_context as encode_move_action_context,
    skill_action_context as encode_skill_action_context,
)
from .environment import RaiNetEnv
from .strategy import StepRaceEvaluator, _side_capture_risk
from .tactical_starts import prepare_tactical_start


class RaiNetDuelEnv(gym.Env):
    """Train PPO against Recursion, itself, or both across episodes.

    The trained agent sees an observation from its own perspective and makes
    one action per turn. The opponent then replies before the next observation.
    In self-play, the same PPO instance chooses the opponent's reply. The
    ``recursion-self-play`` mode samples one of those opponents per episode.
    The learning side remains fixed for each episode, so each Gym step
    contains one learning action and (when the game continues) one opponent
    action.
    """

    metadata = {'render_modes': []}
    _POTENTIAL_GAMMA = 0.995
    _HISTORY_FEATURES = 10
    _HISTORY_TYPES = ('move', 'lb', 'fw', 'vc', '404')

    def __init__(self, *, opponent: str = 'recursion', recursion_depth: int = 2,
                 max_steps: int = 256, shaping: float = 0.25,
                 decision_cost: float = 0.005, compact_actions: bool = False,
                 cycle_penalty: float = 1.0, history_length: int = 0,
                 step_reward: float = 0.0,
                 no_effect_penalty: float = 0.35,
                 reversal_penalty: float = 0.5,
                 exposure_cost: float = 0.0,
                 action_context: bool = False,
                 tactical_starts: float = 0.0,
                 move_context: bool = False,
                 lb_context: bool = False,
                 skill_context: bool = False,
                 legacy_move_context: bool = False):
        super().__init__()
        if opponent not in ('recursion', 'self-play', 'recursion-self-play'):
            raise ValueError(
                "opponent must be 'recursion', 'self-play', or "
                "'recursion-self-play'"
            )
        if type(recursion_depth) is not int or recursion_depth < 1:
            raise ValueError('recursion_depth must be a positive integer')
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError('max_steps must be a positive integer')
        if shaping < 0:
            raise ValueError('shaping must not be negative')
        if decision_cost < 0:
            raise ValueError('decision_cost must not be negative')
        if cycle_penalty < 0:
            raise ValueError('cycle_penalty must not be negative')
        if step_reward < 0:
            raise ValueError('step_reward must not be negative')
        if no_effect_penalty < 0:
            raise ValueError('no_effect_penalty must not be negative')
        if reversal_penalty < 0:
            raise ValueError('reversal_penalty must not be negative')
        if exposure_cost < 0:
            raise ValueError('exposure_cost must not be negative')
        if not 0 <= tactical_starts <= 1:
            raise ValueError('tactical_starts must be between zero and one')
        if type(history_length) is not int or history_length < 0:
            raise ValueError('history_length must be a non-negative integer')

        self.opponent = opponent
        self.recursion_depth = recursion_depth
        self.max_steps = max_steps
        self.shaping = shaping
        self.decision_cost = decision_cost
        self.compact_actions = bool(compact_actions)
        self.cycle_penalty = cycle_penalty
        self.step_reward = step_reward
        self.no_effect_penalty = no_effect_penalty
        self.reversal_penalty = reversal_penalty
        self.exposure_cost = exposure_cost
        self.action_context = bool(action_context)
        self.tactical_starts = tactical_starts
        self.move_context = bool(move_context)
        self.lb_context = bool(lb_context)
        self.skill_context = bool(skill_context)
        self.legacy_move_context = bool(legacy_move_context)
        if self.action_context and not compact_actions:
            raise ValueError('action_context requires compact actions')
        if self.move_context and not compact_actions:
            raise ValueError('move_context requires compact actions')
        if self.lb_context and not (compact_actions and self.move_context):
            raise ValueError('lb_context requires compact move actions')
        if self.skill_context and not (self.lb_context and self.action_context):
            raise ValueError('skill_context requires compact action and LB contexts')
        if self.legacy_move_context and not self.move_context:
            raise ValueError('legacy_move_context requires move_context')
        if self.legacy_move_context and self.lb_context:
            raise ValueError('legacy_move_context cannot include lb_context')
        self.move_context_size = (
            LEGACY_MOVE_ACTION_CONTEXT_SIZE if self.legacy_move_context else
            MOVE_ACTION_CONTEXT_SIZE
        )
        self.history_length = history_length
        self._core = RaiNetEnv(max_steps=max_steps)
        if self.compact_actions:
            self.action_space = spaces.Discrete(CompactActionCodec.size)
            self._action_mirror = None
        else:
            self.action_space = spaces.Discrete(self._core.action_space.n)
            self._action_mirror = tuple(
                self._core._action_indices[self._mirror_action(action)]
                for action in self._core.actions
            )
        self.observation_space = spaces.Box(
            low=-1.0 if (self.action_context or self.move_context
                         or self.lb_context or self.skill_context) else 0.0, high=1.0,
            shape=(RaiNetEnv._OBSERVATION_SIZE
                   + history_length * self._HISTORY_FEATURES
                   + (self.move_context_size if self.move_context else 0)
                   + (LB_ACTION_CONTEXT_SIZE if self.lb_context else 0)
                   + (SKILL_ACTION_CONTEXT_SIZE if self.skill_context else 0)
                   + (ACTION_CONTEXT_SIZE if self.action_context else 0),),
            dtype=np.float32,
        )
        self._opponent_policy = SearchPolicy(depth=recursion_depth)
        self._self_play_model = None
        self._self_play_deterministic = False
        self._active_opponent = opponent
        self.agent_color = 'yellow'
        self._agent_steps = 0
        self._strategy = None
        self._seen_states = set()
        self._public_history = None
        self._previous_agent_action = None
        self._reversal_streak = 0

    def reset(self, *, seed: Optional[int] = None, options=None):
        super().reset(seed=seed)
        self._public_history = None
        forced_color = getattr(self, '_forced_agent_color', None)
        self.agent_color = forced_color or (
            'yellow' if self.np_random.integers(2) == 0 else 'blue'
        )
        self._core.control_color = self.agent_color
        yellow_formation = str(self.np_random.choice(battleArraies))
        blue_formation = str(self.np_random.choice(battleArraies))
        _, core_info = self._core.reset(
            seed=seed,
            yellow=Player('classic', None, 'yellow', yellow_formation),
            blue=Player('classic', None, 'blue', blue_formation),
            options=options,
        )
        scenario = None
        if (self.tactical_starts and
                self.np_random.random() < self.tactical_starts):
            scenario = str(self.np_random.choice(
                ('entry', 'rescue', 'rescue', 'capture',
                 'known_capture', 'known_capture', 'defense')
            ))
            prepare_tactical_start(
                self._core.game, self.agent_color, scenario,
                rng=self.np_random,
            )
        self._strategy = StepRaceEvaluator(self._core.game, self.agent_color)
        self._agent_steps = 0
        self._previous_agent_action = None
        self._reversal_streak = 0
        self._active_opponent = self._select_episode_opponent()
        if self._core.game.player.color != self.agent_color:
            self._opponent_step()
        self._seen_states = {self._state_key()}
        info = {
            **core_info,
            'agent_color': self.agent_color,
            'opponent': self._active_opponent,
            'start_scenario': scenario or 'standard',
            'strategy_margin': self._strategy.margin(self._core.game),
        }
        return self._observation(), info

    def _select_episode_opponent(self):
        """Choose the opponent for this episode, if a mixed mode was set."""
        if self.opponent == 'recursion-self-play':
            return ('recursion' if self.np_random.integers(2) == 0
                    else 'self-play')
        return self.opponent

    def action_masks(self):
        """Return the actions currently legal under the game rules."""
        if self.compact_actions:
            return self._compact_action_mask(self.agent_color)
        mask = np.asarray(self._core.action_mask(), dtype=np.bool_)
        if self.agent_color == 'blue':
            mask = mask[list(self._action_mirror)]
        return mask

    @staticmethod
    def _flip_position(position):
        return (9 - position[0], position[1])

    @classmethod
    def _mirror_action(cls, action):
        if action[0] == 'move':
            return (action[0], cls._flip_position(action[1]),
                    cls._flip_position(action[2]))
        if action[0] == '404':
            first, second = sorted((cls._flip_position(action[1]),
                                    cls._flip_position(action[2])))
            return ('404', first, second, action[3])
        return action[0], cls._flip_position(action[1])

    def game_action(self, action_index):
        """Translate a policy action into the active game's coordinates."""
        index = int(action_index)
        if self.compact_actions:
            return CompactActionCodec.decode(
                index, self._core.game, self.agent_color
            )
        if self.agent_color == 'blue':
            index = self._action_mirror[index]
        return self._core.actions[index]

    def step(self, action):
        if not self.action_space.contains(action):
            self._agent_steps += 1
            truncated = self._agent_steps >= self.max_steps
            self._core._truncated = truncated
            return self._observation(), -0.1, False, truncated, {
                'valid_action': False,
                'reason': 'action_out_of_range',
            }

        mask = self.action_masks()
        action_index = int(action)
        if not mask[action_index]:
            self._agent_steps += 1
            truncated = self._agent_steps >= self.max_steps
            self._core._truncated = truncated
            return self._observation(), -0.1, False, truncated, {
                'valid_action': False,
                'reason': 'illegal_action',
            }

        previous_effect = self._visible_effect_key(
            self._core.observation()
        )
        before_view = (self._core.game.observe(self.agent_color)
                       if self.exposure_cost else None)
        before_exposure = (
            _side_capture_risk(before_view, self.agent_color,
                               self.agent_color, link_only=True)
            if before_view is not None else 0.0
        )
        previous_margin = self._strategy.margin(
            self._core.game, view=before_view)
        previous_potential = self._strategy.potential_from_margin(
            previous_margin
        )
        game = self._core.game
        safe_captures = self._safe_capture_actions(game, self.agent_color)
        safe_links = {
            action for action in safe_captures
            if game.board.squares[action[2][0]][action[2][1]].piece.name == 'link'
        }
        known_links = {
            action for action in safe_links
            if game.board.squares[action[2][0]][action[2][1]].piece.checked
        }
        opponent_player = (
            game.Blue if self.agent_color == 'yellow' else game.Yellow
        )
        previous_own_losses = (
            opponent_player.link_eat + opponent_player.virus_eat
        )
        previous_link_losses = opponent_player.link_eat
        encoded = self.game_action(action_index)
        if encoded is None:
            self._agent_steps += 1
            truncated = self._agent_steps >= self.max_steps
            return self._observation(), -0.1, False, truncated, {
                'valid_action': False,
                'reason': 'unused_compact_action_slot',
            }
        core_index = self._core._action_indices[encoded]
        if not self._core._apply_encoded_action(self._core.actions[core_index]):
            self._agent_steps += 1
            truncated = self._agent_steps >= self.max_steps
            self._core._truncated = truncated
            return self._observation(), -0.1, False, truncated, {
                'valid_action': False,
                'reason': 'core_rejected_action',
            }

        reversed_previous = self._is_reversal(
            encoded, self._previous_agent_action
        )
        self._reversal_streak = (
            min(self._reversal_streak + 1, 4) if reversed_previous else 0
        )
        self._previous_agent_action = encoded

        after_view = (self._core.game.observe(self.agent_color)
                      if self.exposure_cost else None)
        action_margin = self._strategy.margin(
            self._core.game, view=after_view)
        after_exposure = (
            _side_capture_risk(after_view, self.agent_color,
                               self.agent_color, link_only=True)
            if after_view is not None else 0.0
        )
        no_effect = (
            self._visible_effect_key(self._core.observation())
            == previous_effect
        )
        self._agent_steps += 1
        winner = self._core.game.winner()
        opponent_action = None
        if winner is None:
            opponent_action = self._opponent_step()
            winner = self._core.game.winner()

        terminated = winner is not None
        truncated = not terminated and self._agent_steps >= self.max_steps
        self._core.game.gameOver = terminated
        self._core._terminated = terminated
        self._core._truncated = truncated

        outcome_reward = (
            0.0 if winner is None else
            1.0 if winner.color == self.agent_color else -1.0
        )
        strategy_margin = self._strategy.margin(self._core.game)
        next_potential = (
            0.0 if terminated else
            self._strategy.potential_from_margin(strategy_margin)
        )
        # The guide already charges one turn in the margin. Preserve that
        # cost so an action that spends a turn without advancing the position
        # receives negative feedback, regardless of its action type.
        reward = outcome_reward + self.shaping * (
            self._POTENTIAL_GAMMA * next_potential - previous_potential
        ) - self.decision_cost + self.step_reward * np.clip(
            action_margin - previous_margin, -6.0, 6.0
        ) - self.no_effect_penalty * no_effect - (
            self.reversal_penalty * self._reversal_streak
        ) - self.exposure_cost * after_exposure

        state_key = self._state_key()
        state_repeated = state_key in self._seen_states
        self._seen_states.add(state_key)
        if state_repeated and not terminated and self.cycle_penalty:
            terminated = True
            truncated = False
            reward -= self.cycle_penalty
            self._core._terminated = True
            self._core._truncated = False

        info = {
            'valid_action': True,
            'action_type': encoded[0],
            'agent_decision': self._agent_steps,
            'no_effect_action': no_effect,
            'agent_color': self.agent_color,
            'opponent': self._active_opponent,
            'opponent_action': opponent_action,
            'winner': None if winner is None else winner.color,
            'strategy_margin': strategy_margin,
            # The margin already includes this turn's cost. Report the
            # actual net change, including the value of an unused turn.
            'action_margin_delta': action_margin - previous_margin,
            'link_exposure_before': before_exposure,
            'link_exposure_after': after_exposure,
            'link_exposure_present': before_exposure > 0,
            'link_exposure_reduced': (
                before_exposure > 0 and after_exposure < before_exposure - 1e-9
            ),
            'link_exposure_increased': (
                after_exposure > before_exposure + 1e-9
            ),
            'cycle_detected': state_repeated,
            'reversal_streak': self._reversal_streak,
            'safe_capture_available': bool(safe_captures),
            'safe_capture_taken': encoded in safe_captures,
            'safe_link_capture_available': bool(safe_links),
            'safe_link_capture_taken': encoded in safe_links,
            'known_link_capture_available': bool(known_links),
            'known_link_capture_taken': encoded in known_links,
            'own_piece_lost': (
                opponent_player.link_eat + opponent_player.virus_eat
                > previous_own_losses
            ),
            'own_link_lost': opponent_player.link_eat > previous_link_losses,
            'own_piece_count': game.board.piece_mask(self.agent_color).bit_count(),
            'enemy_piece_count': game.board.piece_mask(
                'blue' if self.agent_color == 'yellow' else 'yellow'
            ).bit_count(),
        }
        return self._observation(), float(reward), terminated, truncated, info

    @staticmethod
    def _is_reversal(action, previous):
        """Detect a direct undo of the agent's immediately preceding turn."""
        if previous is None or action[0] != previous[0]:
            return False
        if action[0] == 'move':
            return action[1:] == (previous[2], previous[1])
        if action[0] in ('lb', 'fw'):
            return action[1] == previous[1]
        return False

    @staticmethod
    def _safe_capture_actions(game, color):
        """Find immediate captures with no visible one-move recapture.

        This is a diagnostic signal only. It neither alters the action mask
        nor adds a fixed reward to the learning objective.
        """
        from .strategy import _piece_can_reach

        opponent = 'blue' if color == 'yellow' else 'yellow'
        enemies = [
            ((square.row, square.col), square.piece)
            for row in game.board.squares for square in row
            if square.piece is not None and square.piece.color == opponent
        ]
        captures = set()
        for move in game.legal_moves():
            target = game.board.squares[move.end_row][move.end_col].piece
            if target is None or target.color != opponent:
                continue
            if any(position != move.end and _piece_can_reach(
                    game, piece, position, move.end)
                    for position, piece in enemies):
                continue
            captures.add(('move', move.start, move.end))
        return captures

    @staticmethod
    def _visible_effect_key(observation):
        """Compare public board, stack, and scores, excluding turn and skills.

        A consumed skill or advanced turn is a cost, not an effect. The same
        signature detects empty VC checks, empty 404 swaps, and any future
        action that changes no visible game or information state.
        """
        board_and_stacks_end = 80 * 4 + 2 * 8
        scores = board_and_stacks_end
        return (tuple(observation[:board_and_stacks_end])
                + tuple(observation[scores:scores + 4])
                + tuple(observation[scores + 8:scores + 12]))

    def _opponent_step(self):
        game = self._core.game
        action_taken = None
        if self._active_opponent == 'recursion':
            # SearchPolicy's compatibility diagnostics are useful in the UI,
            # but would swamp training logs for an opponent called per turn.
            with contextlib.redirect_stdout(io.StringIO()):
                decision = self._opponent_policy.decide(game.player, game)
            skill = decision['skill']
            if skill is not None:
                target0 = (tuple(skill[1]) if isinstance(skill[1], (tuple, list))
                           else game.board.position_of(skill[1]))
                if skill[0] == '404':
                    target1 = (tuple(skill[2]) if isinstance(skill[2], (tuple, list))
                               else game.board.position_of(skill[2]))
                    if game.apply_skill('404', target0, target1, skill[3]):
                        action_taken = ('404', target0, target1, skill[3])
                elif game.apply_skill(skill[0], target0):
                    action_taken = (skill[0], target0)
            move = decision['move']
            if (action_taken is None and move is not None and
                    game.apply_move(move)):
                action_taken = ('move', move.start, move.end)
        elif self._active_opponent == 'self-play':
            action_taken = self._self_play_step()
        if action_taken is not None:
            return action_taken

        # A policy can occasionally return a skill that became illegal or no
        # action at all. Keep games advancing with a deterministic legal move.
        legal = self._opponent_action_mask()
        for index in np.flatnonzero(legal):
            action = self._opponent_game_action(int(index))
            if self._core._apply_encoded_action(action):
                return action
        return None

    def set_self_play_model(self, model, *, deterministic: bool = False):
        """Set the PPO policy used to play the opponent side in self-play."""
        if self.opponent not in ('self-play', 'recursion-self-play'):
            raise ValueError(
                'A self-play model requires a self-play-capable environment'
            )
        self._self_play_model = model
        self._self_play_deterministic = bool(deterministic)

    def _opponent_action_mask(self):
        """Return legal actions in the opponent's own mirrored perspective."""
        if self.compact_actions:
            return self._compact_action_mask(self._core.game.player.color)
        old_control = self._core.control_color
        self._core.control_color = None
        try:
            mask = np.asarray(self._core.action_mask(), dtype=np.bool_)
        finally:
            self._core.control_color = old_control
        if self._core.game.player.color == 'blue':
            mask = mask[list(self._action_mirror)]
        return mask

    def _opponent_game_action(self, action_index):
        if self.compact_actions:
            return CompactActionCodec.decode(
                int(action_index), self._core.game,
                self._core.game.player.color,
            )
        if self._core.game.player.color == 'blue':
            action_index = self._action_mirror[action_index]
        return self._core.actions[action_index]

    def _compact_action_mask(self, perspective_color):
        """Map the current legal core commands onto compact policy slots."""
        mask = np.zeros(self.action_space.n, dtype=np.bool_)
        game = self._core.game
        if (game is None or self._core._terminated or
                self._core._truncated or
                game.player.color != perspective_color or
                game.winner() is not None):
            return mask

        legal_actions = [
            ('move', move.start, move.end) for move in game.legal_moves()
        ]
        coordinates = [
            (square.row, square.col)
            for row in game.board.squares for square in row
        ]
        for skill in ('lb', 'fw', 'vc'):
            legal_actions.extend(
                (skill, target) for target in coordinates
                if game.is_skill_legal(skill, target)
            )
        own_positions = [
            (square.row, square.col)
            for row in game.board.squares for square in row
            if square.has_ally_piece(game.player.color)
        ]
        for first_index, start in enumerate(own_positions):
            for end in own_positions[first_index + 1:]:
                for swap in (False, True):
                    if game.is_skill_legal('404', start, end, swap):
                        legal_actions.append(('404', start, end, swap))

        for action in legal_actions:
            index = CompactActionCodec.encode(
                action, game, perspective_color
            )
            mask[index] = True
        return mask

    def _state_key(self):
        """Return a rules-state key used only to detect non-progress cycles."""
        game = self._core.game
        board = []
        for row in game.board.squares:
            for square in row:
                piece = square.piece
                board.append((
                    None if piece is None else (
                        piece.color, piece.name, piece.lb, piece.checked
                    ),
                    None if square.fw is None else square.fw.color,
                ))
        stacks = tuple(
            tuple((piece.color, piece.name, piece.lb, piece.checked)
                  for piece in player.serverStack)
            for player in game.players
        )
        counters = tuple(
            (player.link_eat, player.link_enter,
             player.virus_eat, player.virus_enter,
             tuple(player.skills[name].used for name in ('lb', 'fw', 'vc', '404')))
            for player in game.players
        )
        return game.player.color, tuple(board), stacks, counters

    def _self_play_step(self):
        if self._self_play_model is None:
            raise RuntimeError(
                'Set the PPO model with set_self_play_model() before '
                'running a self-play environment.'
            )
        opponent_color = self._core.game.player.color
        mask = self._opponent_action_mask()
        legal = np.flatnonzero(mask)
        if not len(legal):
            return None

        old_control = self._core.control_color
        self._core.control_color = opponent_color
        try:
            observation = self._encode_observation(
                self._core.observation(), opponent_color,
                self._core.game.gamelog, self.history_length,
                (encode_action_context(self._core.game, opponent_color)
                 if self.action_context else None),
                (self._move_context(self._core.game, opponent_color)
                 if self.move_context else None),
                (encode_lb_action_context(self._core.game, opponent_color)
                 if self.lb_context else None),
                (encode_skill_action_context(self._core.game, opponent_color)
                 if self.skill_context else None),
            )
        finally:
            self._core.control_color = old_control
        action, _ = self._self_play_model.predict(
            observation,
            action_masks=mask,
            deterministic=self._self_play_deterministic,
        )
        action = self._opponent_game_action(int(np.asarray(action).item()))
        if self._core._apply_encoded_action(action):
            return action
        return None

    def _potential(self) -> float:
        """Return the strategy-guide step-race potential for this state."""
        if self._strategy is None:
            raise RuntimeError('Reset the environment before reading potential')
        return self._strategy.potential(self._core.game)

    def _observation(self):
        return self._encode_observation(
            self._core.observation(), self.agent_color,
            (self._public_history if self._public_history is not None
             else self._core.game.gamelog),
            self.history_length,
            (encode_action_context(self._core.game, self.agent_color)
             if self.action_context else None),
            (self._move_context(self._core.game, self.agent_color)
             if self.move_context else None),
            (encode_lb_action_context(self._core.game, self.agent_color)
             if self.lb_context else None),
            (encode_skill_action_context(self._core.game, self.agent_color)
             if self.skill_context else None),
        )

    def _move_context(self, game, color):
        values = encode_move_action_context(game, color)
        if not self.legacy_move_context:
            return values
        return values.reshape(
            -1, FEATURES_PER_MOVE
        )[:, :LEGACY_FEATURES_PER_MOVE].reshape(-1)

    @staticmethod
    def _history_features(history, perspective_color, length):
        """Encode only public actions; 404's secret swap choice is omitted."""
        values = np.zeros((length, RaiNetDuelEnv._HISTORY_FEATURES),
                          dtype=np.float32)
        if not length:
            return values.reshape(-1)
        recent = sorted(history.items())[-length:]
        for offset, (turn, action) in enumerate(recent, start=length-len(recent)):
            kind = 'move' if isinstance(action, Move) else action
            if kind not in RaiNetDuelEnv._HISTORY_TYPES:
                continue
            values[offset, 0] = float(
                (turn % 2 == 1) == (perspective_color == 'yellow')
            )
            values[offset, 1 + RaiNetDuelEnv._HISTORY_TYPES.index(kind)] = 1.0
            if isinstance(action, Move):
                start, end = action.start, action.end
                if perspective_color == 'blue':
                    start = (9 - start[0], start[1])
                    end = (9 - end[0], end[1])
                values[offset, 6:] = (
                    start[0] / 9, start[1] / 7,
                    end[0] / 9, end[1] / 7,
                )
        return values.reshape(-1)

    @staticmethod
    def _encode_observation(raw_observation, perspective_color,
                            history=None, history_length=0,
                            candidate_context=None, move_context=None,
                            lb_context=None, skill_context=None):
        raw = np.asarray(raw_observation, dtype=np.float32)
        values = raw.copy()
        board_end = 80 * 4
        board = values[:board_end].reshape(10, 8, 4)
        if perspective_color == 'blue':
            board = board[::-1].copy()
            values[:board_end] = board.reshape(-1)
            board = values[:board_end].reshape(10, 8, 4)
        board[:, :, 0] /= 6.0
        board[:, :, 3] /= 2.0

        stacks = values[board_end:board_end + 16].reshape(2, 8)
        counters = values[board_end + 16:board_end + 32].reshape(2, 8)
        player_order = (0, 1) if perspective_color == 'yellow' else (1, 0)
        values[board_end:board_end + 16] = stacks[list(player_order)].reshape(-1)
        values[board_end:board_end + 16] /= 6.0
        values[board_end + 16:board_end + 32] = counters[list(player_order)].reshape(-1)
        values[board_end + 16:board_end + 24] /= 4.0
        values[board_end + 24:board_end + 32] /= 4.0
        if history_length:
            values = np.concatenate((
                values,
                RaiNetDuelEnv._history_features(
                    history or {}, perspective_color, history_length
                ),
            ))
        if move_context is not None:
            values = np.concatenate((values, move_context))
        if lb_context is not None:
            values = np.concatenate((values, lb_context))
        if skill_context is not None:
            values = np.concatenate((values, skill_context))
        if candidate_context is not None:
            values = np.concatenate((values, candidate_context))
        return values.astype(np.float32, copy=False)

    def close(self):
        self._core.close()


class RaiNetGymEnv(gym.Env):
    """Single-agent Gymnasium wrapper for the dependency-free core adapter.

    This wrapper is mostly useful for API checks. Train against an opponent
    with :class:`RaiNetDuelEnv` and MaskablePPO instead.
    """

    metadata = {'render_modes': []}

    def __init__(self, *, control_color=None, max_steps=512):
        super().__init__()
        self.core = RaiNetEnv(control_color=control_color, max_steps=max_steps)
        self.action_space = spaces.Discrete(self.core.action_space.n)
        self.observation_space = spaces.Box(
            low=0.0, high=1.0, shape=self.core.observation_shape,
            dtype=np.float32,
        )

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        observation, info = self.core.reset(seed=seed, options=options)
        return RaiNetDuelEnv._encode_observation(
            observation, self.core._perspective_color()
        ), info

    def action_masks(self):
        mask = np.asarray(self.core.action_mask(), dtype=np.bool_)
        if self.core._perspective_color() == 'blue':
            # The wrapper's canonical action ordering mirrors the duel env.
            mirror = tuple(
                self.core._action_indices[RaiNetDuelEnv._mirror_action(action)]
                for action in self.core.actions
            )
            mask = mask[list(mirror)]
        return mask

    def step(self, action):
        index = int(action)
        if (self.core.control_color == 'blue' or
                (self.core.control_color is None and
                 self.core.game is not None and
                 self.core.game.player.color == 'blue')):
            mirror = tuple(
                self.core._action_indices[RaiNetDuelEnv._mirror_action(item)]
                for item in self.core.actions
            )
            index = mirror[index]
        observation, reward, terminated, truncated, info = self.core.step(index)
        return (RaiNetDuelEnv._encode_observation(
            observation, self.core._perspective_color()
        ), reward,
                terminated, truncated, info)

    def close(self):
        self.core.close()

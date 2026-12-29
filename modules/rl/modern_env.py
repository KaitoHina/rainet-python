"""Masked PPO self-play environment for the seven-skill ruleset.

This adapter depends on the ordinary Game core. It does not change the
classic policy's observation shape or action indices.
"""

import contextlib
import io
from itertools import combinations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from ai.BattleArray import battleArraies
from ai.recursion import Recursion
from ..core.game import Game
from ..core.move import Move
from ..core.player import Player
from ..core.rules import MODERN, MODERN_SKILLS
from .action_codec import ModernActionCodec
from .strategy import StepRaceEvaluator
from .tactical_starts import prepare_tactical_start


class ModernDuelEnv(gym.Env):
    metadata = {'render_modes': []}
    board_features = 7
    observation_size = 80 * board_features + 16 + 2 * (4 + 14)

    def __init__(self, *, selected_skills=None, max_steps=256,
                 tactical_starts=0.0, opponent='self-play',
                 recursion_depth=2, tactical_shaping=0.08,
                 cycle_penalty=1.0, reversal_penalty=0.5,
                 shaping=0.25, potential_gamma=0.995):
        super().__init__()
        if opponent not in ('self-play', 'recursion', 'recursion-self-play',
                            'random'):
            raise ValueError(
                "opponent must be 'self-play', 'recursion', "
                "'recursion-self-play', or 'random'"
            )
        if type(recursion_depth) is not int or recursion_depth < 1:
            raise ValueError('recursion_depth must be a positive integer')
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError('max_steps must be a positive integer')
        if not 0 <= tactical_starts <= 1:
            raise ValueError('tactical_starts must be between 0 and 1')
        if tactical_shaping < 0:
            raise ValueError('tactical_shaping must not be negative')
        if cycle_penalty < 0:
            raise ValueError('cycle_penalty must not be negative')
        if reversal_penalty < 0:
            raise ValueError('reversal_penalty must not be negative')
        if shaping < 0:
            raise ValueError('shaping must not be negative')
        self.tactical_shaping = tactical_shaping
        self.cycle_penalty = cycle_penalty
        self.reversal_penalty = reversal_penalty
        self.shaping = shaping
        self.potential_gamma = potential_gamma
        self.selected_skills = MODERN.select_skills(selected_skills)
        self.opponent = opponent
        self.recursion_depth = recursion_depth
        self.max_steps = max_steps
        self.tactical_starts = tactical_starts
        self.action_space = spaces.Discrete(ModernActionCodec.size)
        self.observation_space = spaces.Box(
            low=0.0, high=1.0, shape=(self.observation_size,),
            dtype=np.float32)
        self.game = None
        self.agent_color = 'yellow'
        self._steps = 0
        self._self_play_model = None
        self._self_play_deterministic = False
        self._episode_opponent = opponent
        self._opponent_player = None
        self._seen_states = set()
        self._strategy = None
        self._previous_action = None
        self._reversal_streak = 0

    def set_self_play_model(self, model, *, deterministic=False):
        self._self_play_model = model
        self._self_play_deterministic = bool(deterministic)

    def _select_episode_opponent(self):
        if self.opponent == 'recursion-self-play':
            return ('recursion' if self.np_random.integers(2) == 0
                    else 'self-play')
        return self.opponent

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.agent_color = ('yellow' if self.np_random.integers(2) == 0
                            else 'blue')
        self._episode_opponent = self._select_episode_opponent()
        opponent_color = 'blue' if self.agent_color == 'yellow' else 'yellow'

        def make_side(color):
            formation = str(self.np_random.choice(battleArraies))
            if color == opponent_color and self._episode_opponent == 'recursion':
                return Recursion(
                    MODERN, None, color, formation, self.selected_skills,
                    depth=self.recursion_depth,
                )
            return Player(MODERN, None, color, formation, self.selected_skills)

        yellow_player = make_side('yellow')
        blue_player = make_side('blue')
        self._opponent_player = (blue_player if opponent_color == 'blue'
                                 else yellow_player)
        self.game = Game(yellow_player, blue_player)
        self._steps = 0
        self._previous_action = None
        self._reversal_streak = 0
        tactical = self.np_random.random() < self.tactical_starts
        scenario = None
        if tactical:
            scenarios = ['entry', 'capture']
            if 'lb' in self.selected_skills:
                scenarios.append('defense')
            scenario = str(self.np_random.choice(scenarios))
            prepare_tactical_start(self.game, self.agent_color, scenario,
                                   rng=self.np_random)
        self._strategy = StepRaceEvaluator(self.game, self.agent_color)
        self._strategy.update_belief(
            self.game.observe(self.agent_color), self.game.gamelog)
        if self.agent_color == 'blue' and not tactical:
            self._opponent_step()
            self._strategy.update_belief(
                self.game.observe(self.agent_color), self.game.gamelog)
        self._seen_states = {self._state_key()}
        return self._observation(self.agent_color), {
            'agent_color': self.agent_color,
            'opponent': self._episode_opponent,
            'tactical_start': scenario,
        }

    @staticmethod
    def _piece_code(piece, color):
        if piece is None:
            return 0
        kind = {'link': 1, 'virus': 2, 'unknown': 3}[piece.name]
        return kind if piece.color == color else kind + 3

    def _observation(self, color):
        view = self.game.observe(color)
        rows = (view.board.squares if color == 'yellow'
                else reversed(view.board.squares))
        values = []
        for row in rows:
            for square in row:
                piece = square.piece
                values.extend((
                    self._piece_code(piece, color) / 6,
                    float(piece is not None and piece.lb),
                    float(piece is not None and piece.checked),
                    (0 if square.fw is None else
                     0.5 if square.fw.color == color else 1),
                    float(piece is not None and piece.sb),
                    float(piece is not None and piece.sb_captured),
                    float(square.rv is not None),
                ))
        players = (view.Yellow, view.Blue) if color == 'yellow' else (
            view.Blue, view.Yellow)
        for player in players:
            values.extend(self._piece_code(piece, color) / 6
                          for piece in player.serverStack[:8])
            values.extend([0] * (8 - min(8, len(player.serverStack))))
        for player in players:
            values.extend((player.link_eat / 4, player.link_enter / 4,
                           player.virus_eat / 4, player.virus_enter / 4))
            for name in MODERN_SKILLS:
                skill = player.skills.get(name)
                values.extend((float(skill is not None),
                               float(skill.used) if skill else 0.0))
        result = np.asarray(values, dtype=np.float32)
        if result.shape != self.observation_space.shape:
            raise RuntimeError('Modern observation shape changed unexpectedly')
        return result

    def action_masks(self):
        return self._action_mask(self.game.player.color)

    def _action_mask(self, color):
        mask = np.zeros(self.action_space.n, dtype=np.bool_)
        game = self.game
        if game is None or game.player.color != color or game.winner() is not None:
            return mask
        actions = [('move', move.start, move.end)
                   for move in game.legal_moves()]
        own = [(square.row, square.col)
               for row in game.board.squares for square in row
               if square.has_ally_piece(color)]
        enemy = [(square.row, square.col)
                 for row in game.board.squares for square in row
                 if square.has_enemy_piece(color)]
        coordinates = [(row, col) for row in range(10) for col in range(8)]
        for name, targets in (('lb', own), ('fw', coordinates),
                              ('vc', enemy), ('rv', own),
                              ('sb', own + enemy)):
            if name in game.player.skills:
                actions.extend((name, target) for target in targets
                               if game.is_skill_legal(name, target))
        if '404' in game.player.skills:
            actions.extend(('404', start, end, swap)
                           for start, end in combinations(own, 2)
                           for swap in (False, True)
                           if game.is_skill_legal('404', start, end, swap))
        if 'za' in game.player.skills:
            direction = -1 if color == 'yellow' else 1
            for row, col in own:
                for distance in range(1, 4):
                    end = (row + direction * distance, col)
                    if game.is_skill_legal('za', (row, col), end):
                        actions.append(('za', (row, col), end))
        for action in actions:
            mask[ModernActionCodec.encode(action, game, color)] = True
        return mask

    def _apply(self, action):
        if action[0] == 'move':
            return self.game.apply_move(Move(action[1], action[2]))
        if action[0] == '404':
            return self.game.apply_skill('404', action[1], action[2], action[3])
        if action[0] == 'za':
            return self.game.apply_skill('za', action[1], action[2])
        return self.game.apply_skill(action[0], action[1])

    def _opponent_step(self):
        color = self.game.player.color
        mask = self._action_mask(color)
        legal = np.flatnonzero(mask)
        if not len(legal):
            return None
        if self._episode_opponent == 'recursion':
            with contextlib.redirect_stdout(io.StringIO()):
                decision = self._opponent_player.decision(self.game)
            skill_choice = decision['skill']
            if skill_choice is not None:
                if skill_choice[0] == '404':
                    if self.game.apply_skill('404', skill_choice[1],
                                             skill_choice[2], skill_choice[3]):
                        return tuple(skill_choice)
                elif self.game.apply_skill(skill_choice[0], skill_choice[1]):
                    return tuple(skill_choice)
            elif decision['move'] is not None:
                move = decision['move']
                if self.game.apply_move(move):
                    return ('move', move.start, move.end)
            # Fall back to a legal action if search returned none.
            index = int(self.np_random.choice(legal))
        elif self._episode_opponent == 'random' or self._self_play_model is None:
            index = int(self.np_random.choice(legal))
        else:
            index, _ = self._self_play_model.predict(
                self._observation(color), action_masks=mask,
                deterministic=self._self_play_deterministic)
            index = int(np.asarray(index).item())
        action = ModernActionCodec.decode(index, self.game, color)
        if action is None or not self._apply(action):
            raise RuntimeError('Self-play policy selected an invalid action')
        return action

    @staticmethod
    def _is_reversal(action, previous):
        """Detect a direct undo of the agent's immediately preceding turn.

        The board can look new after the opponent replies, so a full-state
        repeat check misses a piece that simply walks back and forth. This
        catches that case and lets the trainer charge for it.
        """
        if previous is None or action[0] != previous[0]:
            return False
        if action[0] == 'move':
            return action[1:] == (previous[2], previous[1])
        if action[0] in ('lb', 'fw', 'sb', 'rv', 'vc', 'za'):
            return action[1] == previous[1]
        if action[0] == '404':
            return tuple(sorted(action[1:3])) == tuple(sorted(previous[1:3]))
        return False

    def _state_key(self):
        board = tuple((
            None if square.piece is None else (
                square.piece.color, square.piece.name, square.piece.lb,
                square.piece.sb, square.piece.sb_captured,
                square.piece.checked),
            None if square.fw is None else square.fw.color,
            None if square.rv is None else square.rv.color,
        ) for row in self.game.board.squares for square in row)
        players = tuple((player.link_eat, player.link_enter,
                         player.virus_eat, player.virus_enter,
                         tuple((name, skill.used) for name, skill
                               in player.skills.items()))
                        for player in self.game.players)
        return self.game.player.color, board, players

    def step(self, index):
        if not self.action_space.contains(index):
            raise ValueError('Action is outside the modern action space')
        mask = self.action_masks()
        if not mask[int(index)]:
            raise ValueError('Action is illegal in the current position')
        action = ModernActionCodec.decode(int(index), self.game,
                                          self.agent_color)
        if action is None:
            raise RuntimeError('Masked modern action did not decode')
        reversed_previous = self._is_reversal(
            action, self._previous_action)
        self._reversal_streak = (
            min(self._reversal_streak + 1, 4) if reversed_previous else 0)
        self._previous_action = action
        before = self._score()
        before_potential = self._potential_from_margin(before)
        before_tactical_potential = self._tactical_potential()
        if not self._apply(action):
            raise RuntimeError('Masked modern action was rejected by Game')
        self._steps += 1
        winner = self.game.winner()
        if winner is None:
            self._opponent_step()
            winner = self.game.winner()
        after = self._score()
        self._strategy.update_belief(
            self.game.observe(self.agent_color), self.game.gamelog)
        repeated = self._state_key() in self._seen_states
        self._seen_states.add(self._state_key())
        terminated = winner is not None or repeated
        truncated = not terminated and self._steps >= self.max_steps
        next_potential = (
            0.0 if terminated else self._potential_from_margin(after)
        )
        next_tactical_potential = (
            0.0 if terminated else self._tactical_potential()
        )
        reward = ((0 if winner is None else
                   1 if winner.color == self.agent_color else -1)
                  + self.shaping * (
                      self.potential_gamma * next_potential - before_potential)
                  + self.tactical_shaping * (
                      self.potential_gamma * next_tactical_potential
                      - before_tactical_potential)
                  - self.reversal_penalty * self._reversal_streak
                  - (self.cycle_penalty if repeated and winner is None else 0))
        info = {
            'action_type': action[0], 'agent_decision': self._steps,
            'agent_color': self.agent_color, 'opponent': self._episode_opponent,
            'winner': None if winner is None else winner.color,
            'cycle_detected': repeated,
            'reversal_streak': self._reversal_streak,
            'action_margin_delta': after - before,
            'own_piece_count': self.game.board.piece_mask(
                self.agent_color).bit_count(),
            'enemy_piece_count': self.game.board.piece_mask(
                'blue' if self.agent_color == 'yellow' else 'yellow'
            ).bit_count(),
        }
        return self._observation(self.agent_color), reward, terminated, truncated, info

    def _score(self):
        return self._strategy.margin(self.game)

    def _potential_from_margin(self, margin):
        return self._strategy.potential_from_margin(margin)

    def _tactical_score(self):
        return self._strategy.tactical_bonus(self.game)

    def _tactical_potential(self):
        return self._strategy.tactical_potential(self.game)

    def close(self):
        return None

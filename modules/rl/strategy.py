"""Step-race evaluation derived from the Rai-Net strategy guide.

The evaluator estimates the remaining turns for Links to enter and Viruses to
reach the opponent's Links. Hidden enemy pieces remain probabilistic through
the observing player's view; the real piece identities are never read.
"""

from __future__ import annotations

from collections import deque
import math

from ..core.const import COLS, EXITPOS, ROWS
from ..tactics.server import (server_approach_urgency,
                              server_entry_pressure, server_gate_control)

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_WALKABLE = frozenset(
    [(row, col) for row in range(1, ROWS - 1) for col in range(COLS)]
    + [position for exits in EXITPOS.values() for position in exits]
)
_COLORS = ('yellow', 'blue')
_EARLY_MATERIAL_WEIGHT = 3.0
_LATE_MATERIAL_WEIGHT = 1.0


def _neighbors(position: tuple[int, int], boosted: bool):
    row, col = position
    for d_row, d_col in _DIRECTIONS:
        middle = (row + d_row, col + d_col)
        if middle not in _WALKABLE:
            continue
        yield middle
        if boosted:
            destination = (row + 2 * d_row, col + 2 * d_col)
            if destination in _WALKABLE:
                yield destination

    if not boosted:
        return

    for d_row, d_col in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        destination = (row + d_row, col + d_col)
        if destination not in _WALKABLE:
            continue
        sides = ((row + d_row, col), (row, col + d_col))
        blocked_sides = sum(
            side not in _WALKABLE
            and 0 <= side[0] < ROWS
            and 0 <= side[1] < COLS
            for side in sides
        )
        if blocked_sides <= 1:
            yield destination


def _build_distance_tables():
    tables = {False: {}, True: {}}
    for boosted in tables:
        for start in _WALKABLE:
            distances = {start: 0}
            pending = deque([start])
            while pending:
                position = pending.popleft()
                for destination in _neighbors(position, boosted):
                    if destination in distances:
                        continue
                    distances[destination] = distances[position] + 1
                    pending.append(destination)
            tables[boosted][start] = distances
    return tables


_DISTANCES = _build_distance_tables()
# Every piece has the same fixed reference budget. Removing a piece must
# remove its earned progress, rather than make all its remaining work vanish.
_GOAL_STEP_BUDGET = 1 + max(
    distance for distances in _DISTANCES[True].values()
    for distance in distances.values()
)


def _player(game, color: str):
    return next(player for player in game.players if player.color == color)


def _actions_taken(game, color: str) -> int:
    """Count completed turns from the initial Yellow-first position."""
    completed = game.turn - 1
    offset = int(color == 'yellow')
    return (completed + offset) // 2


def _travel_cost(start, targets, player, piece, *, ignore_lb=False) -> float:
    """Return the guide's per-piece hypothetical LB route cost.

    Each route is evaluated in isolation, with other pieces removed. Charging
    an LB transfer to every unboosted piece would count the same shared
    resource many times and make installing it artificially disadvantageous.
    Actual install/remove turns are accounted for by completed actions.
    """
    if piece.sb and piece.sb_captured and piece.name == 'virus':
        return _GOAL_STEP_BUDGET
    normal = _DISTANCES[False][start]
    boosted = _DISTANCES[True][start]
    if (piece.lb or (piece.sb and not piece.sb_captured)) and not ignore_lb:
        return min(boosted[target] for target in targets)

    return min(
        min(normal[target] for target in targets),
        1 + min(boosted[target] for target in targets),
    )


def _piece_can_reach(game, piece, start, target) -> bool:
    """Return whether a piece could move to ``target`` in one turn.

    Treat the target as an enemy occupied destination.  This makes the same
    check useful for an attack on an occupied opposing square and for a
    defender that could recapture an attacker after it takes that square.
    Other board blockers still follow the core movement rules.
    """
    if start == target:
        return False
    if piece.sb and piece.sb_captured and piece.name == 'virus':
        return False

    board = game.board
    row, col = start
    target_row, target_col = target
    row_delta = target_row - row
    col_delta = target_col - col
    distance = abs(row_delta) + abs(col_delta)
    boosted = piece.lb or (piece.sb and not piece.sb_captured)

    def destination_is_open(position):
        dest_row, dest_col = position
        if not board.on_board(dest_row, dest_col):
            return False
        square = board.squares[dest_row][dest_col]
        return (not square.has_enemy_fw(piece.color)
                and not square.is_enemy_exit(piece.color)
                and not square.boundary)

    if distance == 1:
        return destination_is_open(target)

    if boosted and distance == 2 and (row_delta == 0 or col_delta == 0):
        middle = (row + row_delta // 2, col + col_delta // 2)
        square = board.squares[middle[0]][middle[1]]
        return (destination_is_open(target) and square.can_pass(piece.color)
                and not square.isBlocked(piece.color))

    if boosted and abs(row_delta) == abs(col_delta) == 1:
        if not destination_is_open(target):
            return False
        sides = ((row + row_delta, col), (row, col + col_delta))
        blocked = sum(
            board.squares[side_row][side_col].isBlocked(piece.color)
            for side_row, side_col in sides
        )
        return blocked <= 1

    return False


def _side_capture_risk(view, target_color: str, observer_color: str,
                       *, link_only: bool = False, belief=None) -> float:
    """Estimate attack pressure on one side using visible piece identities."""
    enemy_color = 'blue' if target_color == 'yellow' else 'yellow'
    target_roles = _role_weights(
        view, target_color, target_color, observer_color, belief
    )
    own_pieces = [
        ((square.row, square.col), square.piece)
        for row in view.board.squares for square in row
        if square.piece is not None and square.piece.color == target_color
    ]
    enemy_pieces = [
        ((square.row, square.col), square.piece)
        for row in view.board.squares for square in row
        if square.piece is not None and square.piece.color == enemy_color
    ]

    risk = 0.0
    for square, link_probability, _ in target_roles:
        target = (square.row, square.col)
        attackers = sum(
            _piece_can_reach(view, piece, position, target)
            for position, piece in enemy_pieces
        )
        if not attackers:
            continue
        supporters = sum(
            position != target
            and _piece_can_reach(view, piece, position, target)
            for position, piece in own_pieces
        )
        # A root can recapture an attacker, but the attacked piece can still
        # be lost. Extra attacking force makes the formation breakable.
        pressure = (
            attackers + max(0, attackers - supporters)
        ) / (1 + attackers + supporters)
        expected_piece_value = (
            2.5 * link_probability if link_only
            else 1.0 + 1.5 * link_probability
        )
        risk += expected_piece_value * pressure
    return risk


def _material_advantage(game, perspective: str, opponent: str) -> float:
    """Weight public piece-count advantage by the current L-score phase."""
    current_link_score = max(
        _player(game, color).link_eat + _player(game, color).link_enter
        for color in _COLORS
    )
    weight = (
        _EARLY_MATERIAL_WEIGHT if current_link_score <= 2
        else _LATE_MATERIAL_WEIGHT
    )
    piece_difference = (
        game.board.piece_mask(perspective).bit_count()
        - game.board.piece_mask(opponent).bit_count()
    )
    # Each additional missing piece reduces the remaining force's ability
    # to attack and defend. Keep this symmetric for both sides, and taper it
    # with the same game phase as the ordinary material term.
    return weight * (
        piece_difference + piece_difference * abs(piece_difference) / 4
    )


def _remaining_links(view, color: str) -> int:
    player = _player(view, color)
    opponent = _player(view, 'blue' if color == 'yellow' else 'yellow')
    return max(0, 4 - opponent.link_eat - player.link_enter)


def _role_weights(view, owner_color: str, objective_color: str,
                  observer_color: str, belief=None):
    """Estimate Link/Virus roles using only the observer's visible state.

    ``belief`` optionally supplies per-square Link probabilities derived from
    public history (movement, reveals, scores). Without it the remaining Link
    mass is spread evenly over the unknown pieces.
    """
    known_links = []
    known_viruses = []
    unknown = []
    for row in view.board.squares:
        for square in row:
            piece = square.piece
            if piece is None or piece.color != owner_color:
                continue
            role_is_known = (
                owner_color == observer_color == objective_color
                or piece.checked
            )
            if piece.name == 'link' and role_is_known:
                known_links.append((square, 1.0, 0.0))
            elif piece.name == 'virus' and role_is_known:
                known_viruses.append((square, 0.0, 1.0))
            else:
                unknown.append(square)

    if belief is not None and unknown:
        weights = known_links + known_viruses
        for square in unknown:
            probability = belief.link_probability((square.row, square.col))
            weights.append((square, probability, 1.0 - probability))
        return weights

    unknown_link_mass = max(
        0.0, float(_remaining_links(view, owner_color) - len(known_links))
    )
    unknown_link_probability = (
        min(1.0, unknown_link_mass / len(unknown)) if unknown else 0.0
    )
    weights = known_links + known_viruses
    weights.extend(
        (square, unknown_link_probability, 1.0 - unknown_link_probability)
        for square in unknown
    )
    return weights


def _expected_link_targets(view, owner_color: str, objective_color: str,
                           observer_color: str, belief=None):
    """Return expected target Links from the acting side's information."""
    targets = []
    for square, link_probability, _ in _role_weights(
        view, owner_color, objective_color, observer_color, belief
    ):
        if link_probability:
            targets.append((
                (square.row, square.col), link_probability
            ))
    return targets


def _field_wind_weight(view, color: str) -> float:
    """Public estimate of the guide's current capture-versus-entry weight.

    Chapter 5 gives w:(1-w) = a(a+b):x(8-a-b), where a is the enemy's
    remaining Links, x is ours, and a+b is the enemy's on-board piece count.
    Scores and piece counts reveal all three without exposing hidden kinds.
    """
    opponent = 'blue' if color == 'yellow' else 'yellow'
    enemy_links = _remaining_links(view, opponent)
    own_links = _remaining_links(view, color)
    enemy_pieces = view.board.piece_mask(opponent).bit_count()
    capture = enemy_links * enemy_pieces
    entry = own_links * (8 - enemy_pieces)
    return capture / (capture + entry) if capture + entry else 0.5


def _identity_exposure(view, color: str) -> float:
    """Estimate how much public checking has revealed of one side's roles.

    A role check reduces the number of possible Link/Virus assignments. Its
    information matters more near opposing pieces or the opposing EXIT. The
    calculation uses checked roles and public remaining-Link counts only.
    """
    opponent = 'blue' if color == 'yellow' else 'yellow'
    pieces = [
        square for row in view.board.squares for square in row
        if square.piece is not None and square.piece.color == color
    ]
    checked = [square for square in pieces if square.piece.checked]
    if not checked:
        return 0.0

    remaining_links = _remaining_links(view, color)
    checked_links = sum(square.piece.name == 'link' for square in checked)
    unknown_count = len(pieces) - len(checked)
    unknown_links = remaining_links - checked_links
    if not (0 <= remaining_links <= len(pieces)
            and 0 <= unknown_links <= unknown_count):
        return 0.0

    assignment_bits = (
        math.log2(math.comb(len(pieces), remaining_links))
        - math.log2(math.comb(unknown_count, unknown_links))
    )
    opposing_positions = [
        (square.row, square.col)
        for row in view.board.squares for square in row
        if square.piece is not None and square.piece.color == opponent
    ]
    targets = opposing_positions + list(EXITPOS[color])
    urgency = sum(
        0.5 + 2.0 / (1 + min(
            abs(square.row - row) + abs(square.col - col)
            for row, col in targets
        ))
        for square in checked
    ) / len(checked)
    return assignment_bits * urgency


def _goal_step_components(view, color: str, observer_color: str,
                          *, ignore_lb=False, belief=None):
    """Estimate Link entry and Virus capture routes separately."""
    player = _player(view, color)
    opponent = _player(view, 'blue' if color == 'yellow' else 'yellow')
    # EXITPOS is keyed by the side whose Links can enter it. Yellow scores
    # through row 0 and Blue through row 9.
    enemy_exit = EXITPOS[color]
    link_targets = _expected_link_targets(
        view, opponent.color, color, observer_color, belief
    )
    link_steps = 0.0
    virus_steps = 0.0
    own_roles = _role_weights(view, color, color, observer_color, belief)
    for square, link_probability, virus_probability in own_roles:
        start = (square.row, square.col)
        if link_probability:
            link_steps += link_probability * _travel_cost(
                start, enemy_exit, player, square.piece,
                ignore_lb=ignore_lb,
            )
        if virus_probability and link_targets:
            virus_steps += virus_probability * _virus_target_cost(
                start, player, square.piece, link_targets,
                ignore_lb=ignore_lb,
            )
    return link_steps, virus_steps


def _remaining_goal_steps(view, color: str, observer_color: str,
                          *, belief=None) -> float:
    """Return the guide's unweighted step account for both routes."""
    link_steps, virus_steps = _goal_step_components(
        view, color, observer_color, belief=belief
    )
    return link_steps + virus_steps


def _field_wind_bias(view, color: str, observer_color: str,
                     *, belief=None) -> float:
    """Prefer V or L movement by phase without changing the LB step account.

    Ignore whether a piece currently has LB for this extra route preference:
    installing LB must remain a zero-step action under chapter 6. Movement
    still changes the geometric route estimate and receives the field wind.
    """
    link_steps, virus_steps = _goal_step_components(
        view, color, observer_color, ignore_lb=True, belief=belief
    )
    roles = _role_weights(view, color, color, observer_color, belief)
    link_mass = sum(link_probability for _, link_probability, _ in roles)
    virus_mass = sum(virus_probability for _, _, virus_probability in roles)
    link_progress = _GOAL_STEP_BUDGET * link_mass - link_steps
    virus_progress = _GOAL_STEP_BUDGET * virus_mass - virus_steps
    capture_weight = _field_wind_weight(view, color)
    return (2 * capture_weight - 1) * (virus_progress - link_progress)


def _legal_destinations(view):
    """Map every occupied square to the destinations its piece can reach.

    Generating the move list once keeps the mobility and attack-risk terms
    linear in the number of occupied squares instead of quadratic.
    """
    return {
        (square.row, square.col): {
            move.end
            for move in view.board.legal_moves_from((square.row, square.col))
        }
        for row in view.board.squares for square in row
        if square.piece is not None
    }


def _mobility_value(view, color: str, destinations) -> float:
    """Value active LB/SB movement choices for ``color``.

    A normal one-square move is not counted as boosted mobility. Long and
    diagonal moves are, so a freshly installed LB gets credit for the options
    it creates without changing the board's legal-move rules.
    """
    value = 0.0
    for row in view.board.squares:
        for square in row:
            piece = square.piece
            if piece is None or piece.color != color:
                continue
            position = (square.row, square.col)
            boosted = sum(
                abs(end[0] - position[0]) > 1 or abs(end[1] - position[1]) > 1
                for end in destinations[position]
            )
            if piece.lb or (piece.sb and not piece.sb_captured):
                value += 8.0 + 2.0 * boosted
            value += 0.25 * boosted
    return value


def _link_attack_risk(view, color: str, observer_color: str,
                      destinations, belief=None) -> float:
    """Estimate immediate attacks against a side's Link mass."""
    enemy = 'blue' if color == 'yellow' else 'yellow'
    roles = _role_weights(view, color, color, observer_color, belief)
    risk = 0.0
    for square, link_probability, _ in roles:
        if not link_probability:
            continue
        target = (square.row, square.col)
        attackers = 0
        supporters = 0
        for row in view.board.squares:
            for source in row:
                piece = source.piece
                if piece is None:
                    continue
                position = (source.row, source.col)
                if piece.color == enemy:
                    attackers += target in destinations[position]
                elif piece.color == color and position != target:
                    supporters += target in destinations[position]
        risk += link_probability * max(0.0, attackers - 0.5 * supporters)
    return risk


def _virus_target_cost(start, player, piece, link_targets,
                       *, ignore_lb=False) -> float:
    target_mass = sum(weight for _, weight in link_targets)
    if target_mass <= 0:
        return 0.0
    return sum(
        weight * _travel_cost(
            start, (target,), player, piece, ignore_lb=ignore_lb
        )
        for target, weight in link_targets
    ) / target_mass


class StepRaceEvaluator:
    """Measure progress as documented L-score and relative step difference.

    The tutorial's approximate winning threshold is ``6 * L_score + ΔS >
    24``. Both sides use the same theoretical reference, so starting
    formations contribute their initial relative step advantage. The learner
    gets a shaped signal without assigning fixed values to individual skills.
    """

    link_score_weight = 6
    winning_step_margin = 24
    capture_risk_weight = 4.0
    server_pressure_weight = 1.5
    server_gate_weight = 3.0
    mobility_weight = 3.5
    link_risk_weight = 24.0
    def __init__(self, game, perspective: str):
        if perspective not in _COLORS:
            raise ValueError("perspective must be 'yellow' or 'blue'")
        self.perspective = perspective
        self.opponent = 'blue' if perspective == 'yellow' else 'yellow'
        self._initial_goal_scores = {
            color: self._goal_score(game, color) for color in _COLORS
        }
        self.belief = None

    def update_belief(self, view, public_history) -> None:
        """Feed public history into the opponent-identity belief tracker.

        The tracker reads only visible state and the public action log, so it
        never learns a hidden enemy identity that the rules did not reveal.
        """
        if self.belief is None:
            from ai.belief import FormationBelief
            self.belief = FormationBelief(self.perspective)
        self.belief.update(view, public_history)

    @staticmethod
    def _goal_score(game, color: str) -> int:
        player = _player(game, color)
        opponent = _player(game, 'blue' if color == 'yellow' else 'yellow')
        # Capturing/entering a Virus scores for its owner, not for the side
        # that made the capture/entry. This mirrors Game.winner().
        return (player.link_eat + player.link_enter
                + opponent.virus_eat + opponent.virus_enter)

    def margin(self, game, *, view=None) -> float:
        """Return step, score, material, and tactical advantage."""
        if view is None:
            view = game.observe(self.perspective)
        belief = self.belief
        progress = {}
        for color in _COLORS:
            side_belief = belief if color == self.opponent else None
            current_steps = _remaining_goal_steps(
                view, color, self.perspective, belief=side_belief
            )
            piece_count = (
                view.board.piece_mask(color).bit_count()
                + _player(game, color).link_enter
            )
            current_score = self._goal_score(game, color)
            progress[color] = (
                _GOAL_STEP_BUDGET * piece_count - current_steps
                - _actions_taken(game, color)
                + self.link_score_weight * (
                    current_score - self._initial_goal_scores[color]
                )
                + _field_wind_bias(
                    view, color, self.perspective, belief=side_belief)
            )
        capture_risk_advantage = (
            _side_capture_risk(
                view, self.opponent, self.perspective, belief=belief)
            - _side_capture_risk(view, self.perspective, self.perspective)
        )
        entry_pressure = {}
        approach_urgency = {}
        for color in _COLORS:
            roles = _role_weights(
                view, color, color, self.perspective,
                belief if color == self.opponent else None,
            )
            probabilities = {
                (square.row, square.col): probability
                for square, probability, _ in roles
            }
            entry_pressure[color] = server_entry_pressure(
                view, color, lambda position: probabilities.get(position, 0.0)
            )
            approach_urgency[color] = server_approach_urgency(
                view, color, lambda position: probabilities.get(position, 0.0)
            )
        gate_control = {
            color: self.server_gate_weight
            * approach_urgency[
                'blue' if color == 'yellow' else 'yellow'
            ]
            * server_gate_control(view, color)
            for color in _COLORS
        }
        return (
            progress[self.perspective] - progress[self.opponent]
            + _material_advantage(game, self.perspective, self.opponent)
            + self.capture_risk_weight * capture_risk_advantage
            + self.server_pressure_weight * (
                entry_pressure[self.perspective]
                - entry_pressure[self.opponent]
            )
            + gate_control[self.perspective] - gate_control[self.opponent]
            + _identity_exposure(view, self.opponent)
            - _identity_exposure(view, self.perspective)
        )

    def tactical_bonus(self, game, *, view=None) -> float:
        """Extra shaping for mobility and Link safety.

        Kept out of ``margin()`` so the guide's zero-step LB accounting stays
        exact; the trainer adds it as a separate, optional term.
        """
        if view is None:
            view = game.observe(self.perspective)
        destinations = _legal_destinations(view)
        mobility = (
            _mobility_value(view, self.perspective, destinations)
            - _mobility_value(view, self.opponent, destinations)
        )
        risk = (
            _link_attack_risk(
                view, self.opponent, self.perspective, destinations,
                self.belief)
            - _link_attack_risk(
                view, self.perspective, self.perspective, destinations)
        )
        return self.mobility_weight * mobility + self.link_risk_weight * risk

    def tactical_potential(self, game, *, view=None) -> float:
        """Compressed tactical bonus, for potential-based shaping.

        The raw bonus is unbounded, so adding its per-step delta can sum to
        more than the +/-1 terminal reward over a long game. The trainer uses
        this bounded form instead.
        """
        return math.tanh(self.tactical_bonus(game, view=view) / 24)

    def potential(self, game) -> float:
        """Compress the step margin smoothly around the guide's 24-step mark."""
        return self.potential_from_margin(self.margin(game))

    def potential_from_margin(self, margin: float) -> float:
        """Convert an already computed margin without inspecting game state."""
        return math.tanh(margin / self.winning_step_margin)

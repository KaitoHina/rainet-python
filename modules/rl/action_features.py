"""Public, per-target features for learning when a 404 action is useful."""

from __future__ import annotations

import numpy as np

from ..core.const import COLS, EXITPOS, NONFWPOS
from ..skills.firewall import FireWall
from .action_codec import CompactActionCodec
from .strategy import (
    _DISTANCES,
    _GOAL_STEP_BUDGET,
    _expected_link_targets,
    _piece_can_reach,
)


FEATURES_PER_404 = 6
ACTION_CONTEXT_SIZE = 2 * len(CompactActionCodec.pairs) * FEATURES_PER_404 + 1
LEGACY_FEATURES_PER_MOVE = 6
FEATURES_PER_MOVE = 8
LEGACY_MOVE_ACTION_CONTEXT_SIZE = (
    CompactActionCodec.lb_start * LEGACY_FEATURES_PER_MOVE
)
MOVE_ACTION_CONTEXT_SIZE = CompactActionCodec.lb_start * FEATURES_PER_MOVE
FEATURES_PER_LB = 3
LB_ACTION_CONTEXT_SIZE = CompactActionCodec.piece_slots * FEATURES_PER_LB + 1
FEATURES_PER_FW = 3
FEATURES_PER_VC = 4
MATERIAL_CONTEXT_SIZE = 3
SKILL_ACTION_CONTEXT_SIZE = (
    CompactActionCodec.square_count * FEATURES_PER_FW
    + CompactActionCodec.piece_slots * FEATURES_PER_VC
    + MATERIAL_CONTEXT_SIZE + 1
)


def _distance_to_links(position, targets, *, boosted=True):
    total_weight = sum(weight for _, weight in targets)
    if not total_weight:
        return 0.0
    distances = _DISTANCES[boosted][position]
    return sum(
        weight * distances[target] for target, weight in targets
    ) / total_weight


def _attackers(view, position, enemies):
    return sum(
        _piece_can_reach(view, piece, enemy_position, position)
        for enemy_position, piece in enemies
    )


def action_context(game, color):
    """Describe each 404 slot without exposing any unchecked enemy role.

    Features describe checked targets, Link exit progress and next-turn entry,
    Virus capture progress, and Link rescue. The policy learns their weights
    from returns; no skill use or target is forced by these features.
    """
    view = game.observe(color)
    positions = CompactActionCodec._positions(view, color)
    own = positions['own']
    enemy = [
        (position, view.board.squares[position[0]][position[1]].piece)
        for position in positions['enemy']
    ]
    opponent = 'blue' if color == 'yellow' else 'yellow'
    link_targets = _expected_link_targets(view, opponent, color, color)
    exits = EXITPOS[color]
    features = np.zeros(
        (2 * len(CompactActionCodec.pairs), FEATURES_PER_404),
        dtype=np.float32,
    )

    for pair_index, (first_slot, second_slot) in enumerate(
        CompactActionCodec.pairs
    ):
        if second_slot >= len(own):
            continue
        first_pos, second_pos = own[first_slot], own[second_slot]
        first = view.board.squares[first_pos[0]][first_pos[1]].piece
        second = view.board.squares[second_pos[0]][second_pos[1]].piece
        checked = (int(first.checked) + int(second.checked)) / 2
        for swap in (False, True):
            slot = 2 * pair_index + int(swap)
            features[slot, 0] = checked
            features[slot, 1] = sum(
                int(piece.checked) * min(1.0, _attackers(view, position, enemy))
                for position, piece in (
                    (first_pos, first), (second_pos, second)
                )
            ) / 2
            if not swap or first.name == second.name:
                continue

            link_before, link_after = (
                (first_pos, second_pos) if first.name == 'link'
                else (second_pos, first_pos)
            )
            virus_before, virus_after = link_after, link_before
            link_before_steps = min(
                _DISTANCES[True][link_before][exit_pos]
                for exit_pos in exits
            )
            link_after_steps = min(
                _DISTANCES[True][link_after][exit_pos]
                for exit_pos in exits
            )
            features[slot, 2] = (
                link_before_steps - link_after_steps
            ) / _GOAL_STEP_BUDGET
            features[slot, 3] = float(any(
                move.end in exits
                for move in view.board.legal_moves_from(link_after)
            ))
            features[slot, 4] = np.clip(
                _distance_to_links(virus_before, link_targets)
                - _distance_to_links(virus_after, link_targets), -3, 3
            ) / 3
            features[slot, 5] = (
                min(2, _attackers(view, link_before, enemy))
                - min(2, _attackers(view, link_after, enemy))
            ) / 2

    # The trailing marker distinguishes this observation layout from older
    # models that contain only an integer number of history features.
    return np.concatenate((features.reshape(-1), np.ones(1, np.float32)))


def _move_capture_features(view, target, enemy_link_probabilities):
    piece = view.board.squares[target[0]][target[1]].piece
    if piece is None or piece.color == view.player.color:
        return 0.0, 0.0
    return 1.0, enemy_link_probabilities.get(target, 0.0)


def _capture_safety(view, source, destination, own_pieces, enemy_pieces):
    """Estimate whether the capturing piece can survive a reply capture."""
    target = view.board.squares[destination[0]][destination[1]].piece
    if target is None or target.color == view.player.color:
        return 0.0

    attackers = sum(
        _piece_can_reach(view, piece, position, destination)
        for position, piece in enemy_pieces
        if position != destination
    )
    supporters = sum(
        _piece_can_reach(view, piece, position, destination)
        for position, piece in own_pieces
        if position != source
    )
    if not attackers:
        return 1.0
    return max(0.0, 1.0 - attackers / (1 + supporters))


def _link_support_delta(view, source, destination, moving_piece, enemies):
    """Estimate how a move changes support around currently threatened Links."""
    color = moving_piece.color
    links = [
        ((square.row, square.col), square.piece)
        for row in view.board.squares for square in row
        if square.piece is not None and square.piece.color == color
        and square.piece.name == 'link'
    ]
    threatened = [
        position for position, _ in links
        if any(_piece_can_reach(view, enemy, enemy_position, position)
               for enemy_position, enemy in enemies)
    ]
    if not threatened:
        return 0.0

    change = 0
    for link_position in threatened:
        if moving_piece.name == 'link' and link_position == source:
            continue
        before = _piece_can_reach(
            view, moving_piece, source, link_position
        )
        after = _piece_can_reach(
            view, moving_piece, destination, link_position
        )
        change += int(after) - int(before)
    return max(-1.0, min(1.0, change / len(threatened)))


def move_action_context(game, color):
    """Score move candidates from public route, capture, and safety cues.

    Candidate order matches the compact action table's 8 piece slots by 12
    relative directions. The context has no hidden identity data and is used
    by a shared trainable scorer, so moving a piece to another slot does not
    change its score by itself.
    """
    view = game.observe(color)
    positions = CompactActionCodec._positions(view, color)
    own, enemy = positions['own'], positions['enemy']
    opponent = 'blue' if color == 'yellow' else 'yellow'
    expected_links = _expected_link_targets(
        view, opponent, opponent, color
    )
    link_probabilities = dict(expected_links)
    enemy_pieces = [
        (position, view.board.squares[position[0]][position[1]].piece)
        for position in enemy
    ]
    features = np.zeros(
        (CompactActionCodec.lb_start, FEATURES_PER_MOVE),
        dtype=np.float32,
    )

    for piece_slot, source in enumerate(own):
        piece = view.board.squares[source[0]][source[1]].piece
        distances = _DISTANCES[bool(piece.lb)]
        link_before = min(
            distances[source][exit_position]
            for exit_position in EXITPOS[color]
        )
        virus_before = _distance_to_links(
            source, expected_links, boosted=bool(piece.lb)
        )
        for move in view.board.legal_moves_from(source):
            oriented_start = CompactActionCodec._oriented(move.start, color)
            oriented_end = CompactActionCodec._oriented(move.end, color)
            delta = (
                oriented_end[0] - oriented_start[0],
                oriented_end[1] - oriented_start[1],
            )
            direction = CompactActionCodec.move_deltas.index(delta)
            index = piece_slot * len(CompactActionCodec.move_deltas) + direction
            destination = move.end
            values = features[index]

            if piece.name == 'link':
                link_after = min(
                    distances[destination][exit_position]
                    for exit_position in EXITPOS[color]
                )
                values[0] = np.clip(link_before - link_after, -3, 3) / 3
            elif piece.name == 'virus':
                virus_after = _distance_to_links(
                    destination, expected_links, boosted=bool(piece.lb)
                )
                values[1] = np.clip(virus_before - virus_after, -3, 3) / 3

            values[2], values[3] = _move_capture_features(
                view, destination, link_probabilities
            )
            values[6] = _capture_safety(
                view, source, destination,
                [
                    (position, view.board.squares[position[0]][position[1]].piece)
                    for position in own
                ],
                enemy_pieces,
            )
            values[7] = values[2] * (0.25 + 0.75 * values[3])
            if piece.name == 'link':
                remaining_enemies = [
                    (position, enemy_piece)
                    for position, enemy_piece in enemy_pieces
                    if position != destination
                ]
                attackers_before = sum(
                    _piece_can_reach(view, enemy_piece, position, source)
                    for position, enemy_piece in remaining_enemies
                )
                attackers_after = sum(
                    _piece_can_reach(view, enemy_piece, position, destination)
                    for position, enemy_piece in remaining_enemies
                )
                values[4] = (
                    min(2, attackers_before) - min(2, attackers_after)
                ) / 2
            values[5] = _link_support_delta(
                view, source, destination, piece,
                [entry for entry in enemy_pieces if entry[0] != destination],
            )

    return features.reshape(-1)


def _goal_distance(position, targets, *, boosted):
    distances = _DISTANCES[boosted][position]
    target_list = tuple(targets)
    if not target_list:
        return 0.0
    if boosted:
        return sum(weight * distances[target]
                   for target, weight in target_list) / sum(
                       weight for _, weight in target_list
                   )
    normal = _DISTANCES[False][position]
    boosted_distances = _DISTANCES[True][position]
    normal_cost = sum(weight * normal[target]
                      for target, weight in target_list) / sum(
                          weight for _, weight in target_list
                      )
    boosted_cost = sum(weight * boosted_distances[target]
                       for target, weight in target_list) / sum(
                           weight for _, weight in target_list
                       )
    return min(normal_cost, 1 + boosted_cost)


def lb_action_context(game, color):
    """Describe the tutorial step savings from toggling LB on each piece.

    Features are based only on the acting player's visible state. The first
    feature estimates route turns gained or lost when toggling LB, the second
    identifies a Link, and the third marks a currently threatened Link.
    """
    view = game.observe(color)
    positions = CompactActionCodec._positions(view, color)['own']
    opponent = 'blue' if color == 'yellow' else 'yellow'
    enemy_link_targets = _expected_link_targets(
        view, opponent, color, color
    )
    enemy_pieces = [
        (position, view.board.squares[position[0]][position[1]].piece)
        for position in CompactActionCodec._positions(view, color)['enemy']
    ]
    features = np.zeros(
        (CompactActionCodec.piece_slots, FEATURES_PER_LB),
        dtype=np.float32,
    )
    for slot, position in enumerate(positions):
        piece = view.board.squares[position[0]][position[1]].piece
        targets = (
            tuple((exit_position, 1.0) for exit_position in EXITPOS[color])
            if piece.name == 'link' else enemy_link_targets
        )
        before = _goal_distance(
            position, targets, boosted=bool(piece.lb)
        )
        after = _goal_distance(
            position, targets, boosted=not bool(piece.lb)
        )
        features[slot, 0] = np.clip(before - after, -3, 3) / 3
        features[slot, 1] = float(piece.name == 'link')
        features[slot, 2] = float(
            piece.name == 'link'
            and any(
                _piece_can_reach(view, enemy, enemy_position, position)
                for enemy_position, enemy in enemy_pieces
            )
        )

    return np.concatenate((features.reshape(-1), np.ones(1, np.float32)))


def skill_action_context(game, color):
    """Public tactical effects of each FW square and VC target.

    FW features describe changes in attacks on our Links and enemy mobility
    if toggled. VC features describe the information value of checking an
    enemy near a capture or a threatened Link. No hidden enemy role is read.
    """
    view = game.observe(color)
    positions = CompactActionCodec._positions(view, color)
    own = [
        (position, view.board.squares[position[0]][position[1]].piece)
        for position in positions['own']
    ]
    enemy = [
        (position, view.board.squares[position[0]][position[1]].piece)
        for position in positions['enemy']
    ]
    links = [position for position, piece in own if piece.name == 'link']
    viruses = [(position, piece) for position, piece in own
               if piece.name == 'virus']
    before_attacks = sum(_attackers(view, position, enemy)
                         for position in links)
    before_mobility = sum(len(view.board.legal_moves_from(position))
                          for position, _ in enemy)
    fw_features = np.zeros(
        (CompactActionCodec.square_count, FEATURES_PER_FW), np.float32
    )
    current_fw = view.board.firewall_color_mask(color)
    for row in view.board.squares:
        for square in row:
            position = (square.row, square.col)
            if current_fw:
                if not current_fw & view.board.bit_at(*position):
                    continue
            elif (position in NONFWPOS or square.fw is not None
                  or square.has_enemy_piece(color)):
                continue
            old_fw = square.fw
            square.fw = None if old_fw is not None else FireWall(color)
            try:
                attack_change = before_attacks - sum(
                    _attackers(view, link, enemy) for link in links
                )
                mobility_change = before_mobility - sum(
                    len(view.board.legal_moves_from(enemy_pos))
                    for enemy_pos, _ in enemy
                )
            finally:
                square.fw = old_fw
            oriented = CompactActionCodec._oriented(position, color)
            index = oriented[0] * COLS + oriented[1]
            fw_features[index] = (
                np.clip(attack_change, -4, 4) / 4,
                np.clip(mobility_change, -8, 8) / 8,
                float(old_fw is None and square.piece is not None
                      and square.piece.color == color
                      and square.piece.name == 'link'
                      and attack_change > 0),
            )

    vc_features = np.zeros(
        (CompactActionCodec.piece_slots, FEATURES_PER_VC), np.float32
    )
    opponent = 'blue' if color == 'yellow' else 'yellow'
    link_probabilities = dict(_expected_link_targets(
        view, opponent, opponent, color
    ))
    for slot, (position, piece) in enumerate(enemy):
        if piece.checked:
            vc_features[slot, 3] = 1.0
            continue
        link_probability = link_probabilities.get(position, 0.0)
        vc_features[slot] = (
            4 * link_probability * (1 - link_probability),
            float(any(_piece_can_reach(view, virus, virus_pos, position)
                      for virus_pos, virus in viruses)),
            float(any(_piece_can_reach(view, piece, position, link)
                      for link in links)),
            0.0,
        )
    own_count = len(own)
    enemy_count = len(enemy)
    material = np.array((
        own_count / CompactActionCodec.piece_slots,
        enemy_count / CompactActionCodec.piece_slots,
        (own_count - enemy_count) / CompactActionCodec.piece_slots,
    ), dtype=np.float32)
    return np.concatenate((fw_features.reshape(-1),
                           vc_features.reshape(-1), material,
                           np.ones(1, np.float32)))

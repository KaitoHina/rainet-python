"""Stateless geometry and position-scoring helpers for the game core."""

from __future__ import annotations

import math

from .const import EXITPOS, PIECEVALUE, WINNINGSCORE


def distance(first: tuple[int, int], second: tuple[int, int]) -> int:
  return int(math.hypot(second[0] - first[0], second[1] - first[1]))


def distance_to_exit(color: str, position: tuple[int, int]) -> int:
  return int(min(math.hypot(row - position[0], col - position[1])
                 for row, col in EXITPOS[color]))


def score_board(game, valid_moves=None) -> float:
  winner = game.winner(valid_moves)
  if winner is not None:
    return WINNINGSCORE if winner is game.player else -WINNINGSCORE

  enemy_pieces = game.board.pieces_for(game.enemy.color)
  ally_pieces = game.board.pieces_for(game.player.color)
  return score_material(game, ally_pieces, enemy_pieces)


def score_material(game, ally_pieces, enemy_pieces) -> float:
  board = game.board
  yellow_won = (game.Yellow.link_eat + game.Yellow.link_enter >= 4 or
                game.Blue.virus_eat + game.Blue.virus_enter >= 4)
  blue_won = (game.Blue.link_eat + game.Blue.link_enter >= 4 or
              game.Yellow.virus_eat + game.Yellow.virus_enter >= 4)
  if yellow_won:
    return WINNINGSCORE if game.player.color == 'yellow' else -WINNINGSCORE
  if blue_won:
    return WINNINGSCORE if game.player.color == 'blue' else -WINNINGSCORE

  score = sum(PIECEVALUE[piece.name] for piece in ally_pieces
              if piece.name in ('link', 'virus'))
  for piece in enemy_pieces:
    score -= PIECEVALUE[piece.name] if piece.checked else PIECEVALUE['unknown']

  score += PIECEVALUE['link'] * game.player.link_eat * 3
  score -= PIECEVALUE['virus'] * game.player.virus_eat
  score -= PIECEVALUE['link'] * game.enemy.link_eat * 3
  score += PIECEVALUE['virus'] * game.enemy.virus_eat

  for piece in game.enemy.serverStack:
    if piece.name == 'link':
      score += PIECEVALUE['link'] * 3
    elif piece.name == 'virus':
      score -= PIECEVALUE['virus'] * 1.5

  for piece in game.player.serverStack:
    if not piece.checked or piece.name not in ('link', 'virus'):
      score += (PIECEVALUE['virus'] * 1.5 - PIECEVALUE['link'] * 3) / 2
    elif piece.name == 'virus':
      score += PIECEVALUE['virus'] * 1.5
    else:
      score -= PIECEVALUE['link'] * 3

  ally_positions = [(piece, board.position_of(piece)) for piece in ally_pieces]
  enemy_positions = [(piece, board.position_of(piece)) for piece in enemy_pieces]
  for _, position in ally_positions:
    score += (10 - distance_to_exit(game.player.color, position)) * 3
  for _, position in enemy_positions:
    score -= (10 - distance_to_exit(game.enemy.color, position)) * 3

  for _, position in ally_positions:
    nearest = min(7, min(distance(position, enemy_position)
                         for _, enemy_position in enemy_positions))
    checked_link = any(
      enemy_piece.checked and enemy_piece.name == 'link'
      for enemy_piece, _ in enemy_positions)
    score += (10 - nearest) * (1.5 if checked_link else 1)

  for _, position in enemy_positions:
    nearest = min(7, min(distance(position, ally_position)
                         for _, ally_position in ally_positions))
    checked_link = any(
      ally_piece.checked and ally_piece.name == 'link'
      for ally_piece, _ in ally_positions)
    score -= (10 - nearest) * (1.5 if checked_link else 1)

  return score

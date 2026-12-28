"""Search decision policy used by the recursive AI player."""

import random
import timeit

from modules.core.const import WINNINGSCORE
from modules.core.utils import score_board
from .selection import choose_piece


class SearchPolicy:
  """Negamax alpha-beta policy with the legacy search behaviour."""

  def __init__(self, depth=7):
    self.depth = depth
    self.best_move = None
    self.counter = 0

  @property
  def depth(self):
    return self._depth

  @depth.setter
  def depth(self, value):
    self._validate_depth(value, allow_zero=False)
    self._depth = value

  @staticmethod
  def _validate_depth(value, allow_zero=True):
    minimum = 0 if allow_zero else 1
    if type(value) is not int or value < minimum:
      qualifier = 'non-negative' if allow_zero else 'positive'
      raise ValueError(f'Search depth must be a {qualifier} integer')

  def random_piece(self, pieces, virus_prob):
    return choose_piece(pieces, virus_prob, 1 - virus_prob)

  @staticmethod
  def random_enemy_piece(enemy_pieces):
    return random.choice(enemy_pieces)

  @staticmethod
  def find_random_move(valid_moves):
    if not valid_moves:
      return None
    return random.choice(valid_moves)

  def decide(self, player, game):
    ally_pieces = game.board.pieces_for(game.player.color)
    enemy_pieces = [piece for piece in game.board.pieces_for(game.enemy.color)
                    if not piece.sb]
    decisions = {'move': None, 'skill': None}
    if game.ruleset.name == 'modern':
      legal_moves = game.legal_moves()
      zero_day = self._modern_zero_day(player, game,
                                       forced=not legal_moves)
      if zero_day is not None:
        decisions['skill'] = zero_day
        return decisions
      if not legal_moves:
        return decisions
    checked_piece = next(
      (piece for piece in ally_pieces if piece.checked and not piece.sb), None)

    lb_candidates = [piece for piece in ally_pieces if not piece.sb]
    can_lb = ('lb' in player.skills and not player.skills['lb'].used and
              bool(lb_candidates))
    can_vc = 'vc' in player.skills and not player.skills['vc'].used
    can_swap = ('404' in player.skills and
                not player.skills['404'].used)

    lb_prob = 0.7 if can_lb else 0
    vc_prob = 0.1 if enemy_pieces and can_vc else 0
    swap_prob = (
      0.1 if (checked_piece is not None and
              any(piece is not checked_piece and not piece.sb
                  for piece in ally_pieces) and can_swap) else 0
    )
    actions = ['lb', 'vc', '404', 'move']
    weights = [lb_prob, vc_prob, swap_prob,
               1 - lb_prob - vc_prob - swap_prob]
    action = random.choices(actions, weights=weights, k=1)[0]

    if action == 'lb':
      decisions['skill'] = ['lb', self.random_piece(lb_candidates, 0.7)]
    elif action == 'vc':
      decisions['skill'] = ['vc', self.random_enemy_piece(enemy_pieces)]
    elif action == '404':
      swap_piece = self.random_enemy_piece(
        [piece for piece in ally_pieces
         if piece is not checked_piece and not piece.sb])
      decisions['skill'] = [
        '404', checked_piece, swap_piece, random.choice((True, False))]
    else:
      self.find_best_move(player, game)
      valid_moves = game.legal_moves()
      decisions['move'] = self.best_move or self.find_random_move(valid_moves)
      for move in valid_moves:
        piece = game.board.squares[move.start_row][move.start_col].piece
        end_square = game.board.squares[move.end_row][move.end_col]
        if (end_square.is_ally_exit(player.color) and
            piece.name == 'link'):
          decisions['move'] = move
          break
      self.best_move = None

    return decisions

  def _modern_zero_day(self, player, game, *, forced):
    """Use ZA for a known Link gain or when it is the only way to move."""
    if 'za' not in player.skills or player.skills['za'].used:
      return None
    observed = game.observe(player.color)
    direction = -1 if player.color == 'yellow' else 1
    candidates = []
    for row in observed.board.squares:
      for square in row:
        if not square.has_ally_piece(player.color):
          continue
        start = (square.row, square.col)
        for distance in range(1, 4):
          end = (square.row + direction * distance, square.col)
          if not observed.is_skill_legal('za', start, end):
            continue
          destination = observed.board.squares[end[0]][end[1]]
          priority = 0
          if square.piece.name == 'link' and destination.is_ally_exit(player.color):
            priority = 2
          elif (destination.has_enemy_piece(player.color) and
                destination.piece.checked and destination.piece.name == 'link'):
            priority = 1
          if priority or forced:
            candidates.append((priority, distance, start, end))
    if not candidates:
      return None
    _, _, start, _ = max(candidates)
    return ['za', start]

  def find_best_move(self, player, game):
    self.counter = 0
    observed_game = game.observe(player.color)
    self.best_move = next(iter(observed_game.legal_moves()), None)
    if self.best_move is None:
      return -WINNINGSCORE

    start = timeit.default_timer()
    score = self.search_alpha_beta(
      player, observed_game, self.depth,
      alpha=float('-inf'), beta=float('inf'))
    stop = timeit.default_timer()
    searched_move = self.best_move
    self.best_move = self._match_move(game, searched_move)
    print('-------------------------------------')
    print('Depth:', self.depth)
    print(f'Runtime: {round(stop - start, 4)} s')
    print('Evaluated:', self.counter, 'moves')
    print('bestMove:', self.best_move.coordinate_label if self.best_move else None)
    print(player.name + "'s score :", score)
    print('-------------------------------------')
    return score

  @staticmethod
  def _match_move(game, move):
    """Map a move from an observed copy back to the live game."""
    if move is None:
      return None
    return next((candidate for candidate in game.legal_moves()
                 if candidate == move), None)

  def self_to_move(self, player, game):
    return player.color == game.player.color

  def search(self, player, game, depth):
    self._validate_depth(depth)
    self.counter += 1
    valid_moves = game.legal_moves()
    winner = game.winner(valid_moves)
    if winner is not None:
      return WINNINGSCORE if winner is game.player else -WINNINGSCORE
    if depth == 0:
      return score_board(game, valid_moves)
    max_score = float('-inf')

    random.shuffle(valid_moves)
    for move in valid_moves:
      game._apply_legal_move(move)
      score = -self.search(player, game, depth - 1)
      game.undo()

      if score > max_score:
        max_score = score
        if depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
    return max_score

  def search_alpha_beta(self, player, game, depth, alpha, beta):
    self._validate_depth(depth)
    self.counter += 1
    valid_moves = game.legal_moves()
    winner = game.winner(valid_moves)
    if winner is not None:
      return WINNINGSCORE if winner is game.player else -WINNINGSCORE
    if depth == 0:
      return score_board(game, valid_moves)

    random.shuffle(valid_moves)
    for move in valid_moves:
      game._apply_legal_move(move)
      score = -self.search_alpha_beta(
        player, game, depth - 1, -beta, -alpha)
      game.undo()

      if score >= beta:
        if depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
        return score
      if score > alpha:
        alpha = score
        if depth == self.depth:
          self.best_move = move
          print(game.player.name + ':', move.coordinate_label, score)
    return alpha

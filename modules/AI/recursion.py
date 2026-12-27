from ..core.player import Player
from .search_policy import SearchPolicy

class Recursion(Player):
  
  def __init__(self, color: str, pieceInit: str, name='Null', depth: int=7,
               *, ruleset='classic', selected_skills=None) -> None:
    super().__init__(color, pieceInit, name, ruleset=ruleset,
                     selected_skills=selected_skills)
    self.isHuman = False
    self.policy = SearchPolicy(depth)

  @property
  def DEPTH(self):
    """Search depth retained under the original public attribute name."""
    return self.policy.depth

  @DEPTH.setter
  def DEPTH(self, value):
    self.policy.depth = value

  @property
  def bestMove(self):
    return self.policy.best_move

  @bestMove.setter
  def bestMove(self, value):
    self.policy.best_move = value

  @property
  def counter(self):
    return self.policy.counter

  @counter.setter
  def counter(self, value):
    self.policy.counter = value
    
  def reset(self):
    self.__init__(self.color, self.pieceInit, self.name, self.DEPTH,
                  ruleset=self.ruleset, selected_skills=self.selected_skills)
  
  def randomPiece(self, allyPieces, virusProb):
    return self.policy.random_piece(allyPieces, virusProb)
  
  def randomEnePiece(self, enemyPieces: list) -> object:
    return self.policy.random_enemy_piece(enemyPieces)
  
  def findRandomMove(self, validMoves):
    return self.policy.find_random_move(validMoves)
  
  def decision(self, game: object):
    return self.policy.decide(self, game)
  
  def findBestMove(self, game):
    return self.policy.find_best_move(self, game)
    
  def selfToMove(self, game):
    return self.policy.self_to_move(self, game)
  
  def Search(self, game, depth: int):
    return self.policy.search(self, game, depth)
  
  def SearchAlphaBeta(self, game, depth: int, alpha: int, beta: int):
    return self.policy.search_alpha_beta(self, game, depth, alpha, beta)

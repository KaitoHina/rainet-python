from modules.core.player import Player
from .BattleArray import random_formation
from .search_policy import SearchPolicy
from .opening import choose_ai_opening

class Recursion(Player):
  
  def __init__(self, ruleset, name: str | None, color: str,
               pieceInit: str | None=None, selected_skills=None, *, depth: int=7,
               skill_scope='all') -> None:
    super().__init__(ruleset, name, color,
                     random_formation() if pieceInit is None else pieceInit,
                     selected_skills)
    self.isHuman = False
    self.policy = SearchPolicy(depth, skill_scope)

  def choose_opening(self, *, choose_skills=True, rng=None):
    return choose_ai_opening(self, choose_skills=choose_skills, rng=rng,
                             required_skills=('lb', 'fw'))

  @property
  def DEPTH(self):
    """Search depth retained under the original public attribute name."""
    return self.policy.depth

  @DEPTH.setter
  def DEPTH(self, value):
    self.policy.depth = value

  @property
  def skill_scope(self):
    return self.policy.skill_scope

  @skill_scope.setter
  def skill_scope(self, value):
    self.policy.skill_scope = value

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
    self.__init__(self.ruleset, self.name, self.color, self.pieceInit,
                  self.selected_skills, depth=self.DEPTH,
                  skill_scope=self.skill_scope)
  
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

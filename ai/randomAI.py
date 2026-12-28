from typing import Literal

from modules.core.player import Player
from .BattleArray import random_formation
from .random_policy import RandomPolicy
from .opening import choose_ai_opening

class RamdomMove(Player):
  def __init__(self, ruleset, name: str | None, color: str,
               pieceInit: str | None=None, selected_skills=None, *,
               mode: Literal['Exit', 'Random']='Exit', virusProb=0.3) -> None:
    super().__init__(ruleset, name, color,
                     random_formation() if pieceInit is None else pieceInit,
                     selected_skills)
    self.isHuman = False
    self.policy = RandomPolicy(mode, virusProb)

  def choose_opening(self, *, choose_skills=True, rng=None):
    return choose_ai_opening(self, choose_skills=choose_skills, rng=rng)

  @property
  def mode(self):
    """Configured move-selection mode (kept for the legacy public API)."""
    return self.policy.mode

  @mode.setter
  def mode(self, value):
    self.policy.mode = value

  @property
  def virusProb(self):
    """Virus selection probability (legacy camelCase spelling)."""
    return self.policy.virus_prob

  @virusProb.setter
  def virusProb(self, value):
    self.policy.set_virus_prob(value)

  @property
  def linkProb(self):
    """Link selection probability (legacy camelCase spelling)."""
    return self.policy.link_prob

  @linkProb.setter
  def linkProb(self, value):
    self.policy.set_link_prob(value)
    
  def reset(self):
    self.__init__(self.ruleset, self.name, self.color, self.pieceInit,
                  self.selected_skills, mode=self.mode,
                  virusProb=self.virusProb)
    
  def setVirusProb(self, virusProb):
    self.policy.set_virus_prob(virusProb)
  
  def setLinkProb(self, linkProb):
    self.policy.set_link_prob(linkProb)
  
  def decision(self, game: object):
    return self.policy.decide(self, game)

  def randomPiece(self, allyPieces, virusProb, linkProb):
    return self.policy.random_piece(allyPieces, virusProb, linkProb)
  
  def findRandomMove(self, validMoves):
    return self.policy.find_random_move(validMoves)
  
  def findMoveToExit(self, game: object, validMoves: list, allyPiece: list):
    return self.policy.find_move_to_exit(self, game, validMoves, allyPiece)


# Keep the correctly spelled name available without breaking existing imports.
RandomMove = RamdomMove

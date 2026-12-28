from ..skills import FirewallSkill, LineBoost, Skill404, VirusCheck
from .rules import resolve_ruleset


DEFAULT_PIECE_INIT = 'llllvvvv'


class Player:

  def __init__(self, ruleset, name: str | None, color: str,
               pieceInit: str=DEFAULT_PIECE_INIT, selected_skills=None) -> None:
    '''
    ID is sugggested to be less or equal to 7 characters

    pieceInit: 'v' -> virus; 'l' -> link
      - please award capital letter is not allowed
    '''
    if color not in ('yellow', 'blue'):
      raise ValueError('Player color must be yellow or blue')
    setup_error = self.checkPieceInit(pieceInit)
    if setup_error is not None:
      raise ValueError(setup_error)

    # self info
    self.isHuman = True
    self.color = color
    self.name = color if name is None else name

    self.pieceInit = pieceInit
    self.ruleset = resolve_ruleset(ruleset)
    self.selected_skills = self.ruleset.select_skills(selected_skills)

    self.link_eat = 0
    self.link_enter = 0
    self.virus_eat = 0
    self.virus_enter = 0
    # skill
    skill_types = {
      'lb': LineBoost(),
      'fw': FirewallSkill(),
      'vc': VirusCheck(),
      '404': Skill404(),
    }
    if self.ruleset.name == 'modern':
      from ..skills import RabbitVirus, ZeroDayAttack, SandBox
      skill_types.update(rv=RabbitVirus(), za=ZeroDayAttack(), sb=SandBox())
    self.skills = {name: skill_types[name] for name in self.selected_skills}

    # server
    self.serverStack = []

  def reset(self):
    self.__init__(self.ruleset, self.name, self.color, self.pieceInit,
                  self.selected_skills)

  def configure_opening(self, piece_init: str, selected_skills=None) -> None:
    """Apply a validated opening before constructing a new game."""
    error = self.checkPieceInit(piece_init)
    if error is not None:
      raise ValueError(error)
    skills = self.ruleset.select_skills(
      self.selected_skills if selected_skills is None else selected_skills)
    self.pieceInit = piece_init
    self.selected_skills = skills
    self.reset()

  def checkPieceInit(self, pieceInit: str):
    if len(pieceInit) != 8 or any(piece not in 'vl' for piece in pieceInit):
      return 'Piece setup must contain exactly 8 lowercase v/l characters'
    if pieceInit.count('v') != 4 or pieceInit.count('l') != 4:
      return 'Piece setup must contain 4 viruses and 4 links'
    return None

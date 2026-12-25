from ..skills import FirewallSkill, LineBoost, Skill404, VirusCheck


class Player:

  def __init__(self, color: str, pieceInit: str, name: str=None) -> None:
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

    self.link_eat = 0
    self.link_enter = 0
    self.virus_eat = 0
    self.virus_enter = 0
    # skill
    self.skills = {
      'lb': LineBoost(),
      'fw': FirewallSkill(),
      'vc': VirusCheck(),
      '404': Skill404(),
    }

    # server
    self.serverStack = []

  def reset(self):
    self.__init__(self.color, self.pieceInit, self.name)

  def checkPieceInit(self, pieceInit: str):
    if len(pieceInit) != 8 or any(piece not in 'vl' for piece in pieceInit):
      return 'Piece setup must contain exactly 8 lowercase v/l characters'
    if pieceInit.count('v') != 4 or pieceInit.count('l') != 4:
      return 'Piece setup must contain 4 viruses and 4 links'
    return None

"""Start an interactive Rai-Net match."""

from modules.AI.recursion import Recursion
from modules.core.player import Player
from modules.ui.main import Main


# 'modern' is seven skills, choose five; 'classic' has four fixed skills.
GAME_MODE = 'modern'


if __name__ == '__main__':
  yellow = Player(GAME_MODE, 'Okabe', 'yellow')
  blue = Recursion(GAME_MODE, 'Daru', 'blue', depth=4)
  Main(yellow, blue, view='yellow', cheat=False, setup=True).Gback()

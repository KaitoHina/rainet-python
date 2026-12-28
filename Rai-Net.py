"""Start an interactive Rai-Net match."""

from modules.AI.BattleArray import random_formation
from modules.AI.recursion import Recursion
from modules.core.player import Player
from modules.ui.main import Main


# 'modern' 是新版七選五；改為 'classic' 可玩通常版。
GAME_MODE = 'modern'


if __name__ == '__main__':
  yellow = Player(GAME_MODE, 'Okabe', 'yellow', random_formation())
  blue = Recursion(GAME_MODE, 'Daru', 'blue', depth=4)
  Main(yellow, blue, view='yellow', cheat=False).Gback()

import random
from modules.ui.main import Main
from modules.AI.BattleArray import *
from modules.core.player import Player
from modules.AI.randomAI import RamdomMove
from modules.AI.recursion import Recursion

# 'modern' 是新版七選五；改為 'classic' 可玩通常版。
GAME_MODE = 'modern'

# run game
if __name__ == '__main__':
  # use random piece init from database
  yellowInit = battleArraies[random.randint(0, len(battleArraies)-1)]
  blueInit = battleArraies[random.randint(0, len(battleArraies)-1)]
  
  # verse AI that search the future steps
  Yellow = Player(GAME_MODE, 'Okabe', 'yellow', yellowInit)
  Blue = Recursion(GAME_MODE, 'Daru', 'blue', blueInit, depth=4)
  
  # random choose a piece move to Exit
  # Yellow = RamdomMove(GAME_MODE, 'Okabe', 'yellow', yellowInit,
  #                     mode='Random', virusProb=0.1)
  # Blue = RamdomMove(GAME_MODE, 'Daruu', 'blue', blueInit,
  #                   mode='Exit', virusProb=0.4)
  
  main = Main (Yellow, Blue, view='yellow', cheat=False)
  main.Gback()

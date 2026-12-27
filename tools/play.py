"""Launch classic or modern Rai-Net without editing source files."""

import argparse
import random

from modules.AI.BattleArray import battleArraies
from modules.AI.randomAI import RamdomMove
from modules.AI.recursion import Recursion
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from modules.ui.main import Main


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--ruleset', choices=('classic', 'modern'),
                      default='classic')
  parser.add_argument('--skills', help='Comma-separated skills for both players')
  parser.add_argument('--opponent', choices=('human', 'recursion', 'random'),
                      default='recursion')
  parser.add_argument('--depth', type=int, default=2)
  args = parser.parse_args()

  ruleset = resolve_ruleset(args.ruleset)
  selected = ruleset.select_skills(
    args.skills.lower().split(',') if args.skills else None)
  yellow_setup = random.choice(battleArraies)
  blue_setup = random.choice(battleArraies)
  yellow = Player(ruleset, 'Yellow', 'yellow', yellow_setup, selected)
  if args.opponent == 'human':
    blue = Player(ruleset, 'Blue', 'blue', blue_setup, selected)
  elif args.opponent == 'random':
    blue = RamdomMove(ruleset, 'Random', 'blue', blue_setup, selected)
  else:
    blue = Recursion(ruleset, 'Recursion', 'blue', blue_setup, selected,
                     depth=args.depth)
  Main(yellow, blue, view='yellow').Gback()


if __name__ == '__main__':
  main()

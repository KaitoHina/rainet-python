"""Launch classic or modern Rai-Net with an in-game opening setup screen."""

import argparse

from modules.AI.randomAI import RamdomMove
from modules.AI.recursion import Recursion
from modules.core.player import Player
from modules.core.rules import resolve_ruleset
from modules.ui.main import Main


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--ruleset', choices=('classic', 'modern'),
                      default='classic')
  parser.add_argument('--skills', help='Preselect skills for both players')
  parser.add_argument('--opponent', choices=('human', 'recursion', 'random'),
                      default='recursion')
  parser.add_argument('--depth', type=int, default=2)
  args = parser.parse_args()

  ruleset = resolve_ruleset(args.ruleset)
  selected = (ruleset.select_skills(args.skills.lower().split(','))
              if args.skills else None)
  yellow = Player(ruleset, 'Yellow', 'yellow', selected_skills=selected)
  if args.opponent == 'human':
    blue = Player(ruleset, 'Blue', 'blue', selected_skills=selected)
  elif args.opponent == 'random':
    blue = RamdomMove(ruleset, 'Random', 'blue', selected_skills=selected)
  else:
    blue = Recursion(ruleset, 'Recursion', 'blue',
                     selected_skills=selected, depth=args.depth)
  Main(yellow, blue, view='yellow', setup=True,
       auto_ai_skills=selected is None).Gback()


if __name__ == '__main__':
  main()

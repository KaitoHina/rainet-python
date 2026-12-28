"""Launch classic or modern Rai-Net with an in-game opening menu."""

import argparse

from modules.core.rules import resolve_ruleset
from modules.ui.menu import run_menu


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--ruleset', choices=('classic', 'modern'),
                      default='classic')
  parser.add_argument('--skills', help='Preselect human skills and fix AI skills')
  parser.add_argument('--opponent', choices=('human', 'recursion', 'random', 'model'),
                      default='recursion')
  parser.add_argument('--blue-model', help='PPO model zip for --opponent model')
  parser.add_argument('--depth', type=int, default=2)
  parser.add_argument('--skill-scope', choices=('all', 'reply'), default='all',
                      help='Search skills on all plies or only the next reply')
  args = parser.parse_args()

  if args.opponent == 'model' and not args.blue_model:
    parser.error('--opponent model requires --blue-model')
  ruleset = resolve_ruleset(args.ruleset)
  selected = (ruleset.select_skills(args.skills.lower().split(','))
              if args.skills else None)
  run_menu(ruleset, initial_opponent=args.opponent, depth=args.depth,
           selected_skills=selected, model_path=args.blue_model,
           skill_scope=args.skill_scope)


if __name__ == '__main__':
  main()

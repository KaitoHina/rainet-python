"""Map each player's selected skills onto the five sidebar cells."""


def skill_slots(player):
  if player.ruleset.name == 'classic':
    rows = (5, 6, 7, 8) if player.color == 'yellow' else (4, 3, 2, 1)
  else:
    rows = (5, 6, 7, 8, 9) if player.color == 'yellow' else (4, 3, 2, 1, 0)
  return dict(zip(rows, player.selected_skills))

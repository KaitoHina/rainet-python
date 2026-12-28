"""Opening selection shown before constructing the pygame game."""

from functools import lru_cache

import pygame as py

from ..core.const import COL2FILE, POS_INIT, ROW2RANK
from ..core.rules import resolve_ruleset
from .skill_art import skill_art_path


BACKGROUND = (14, 25, 45)
PANEL = (27, 44, 69)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
RED = (235, 53, 65)
LINK = (99, 208, 236)
VIRUS = (255, 169, 112)
SKILL_ICON_SIZE = (48, 48)
def slot_rects(color):
  """Place opening cards on their actual board files and ranks."""
  positions = POS_INIT[color]
  top_row = min(row for row, _ in positions)
  return tuple((38 + col * 84, 205 + (row - top_row) * 95, 72, 80)
               for row, col in positions)


SLOT_RECTS = slot_rects('yellow')
SKILL_RECTS = tuple((38 + index % 4 * 174,
                     470 + index // 4 * 112, 152, 92)
                    for index in range(7))
START_RECT = (267, 818, 216, 66)
MENU_START_RECT = (267, 861, 216, 58)
OPPONENT_RECTS = tuple((38 + index * 176, 768, 164, 62)
                       for index in range(4))
OPPONENT_LABELS = {
  'human': 'Human', 'random': 'Random',
  'recursion': 'Recursion', 'model': 'Trained PPO',
}
SKILL_LABELS = {
  'lb': ('LB', 'Move farther'), 'fw': ('FW', 'Place a wall'),
  'vc': ('VC', 'Check a piece'), '404': ('404', 'Shuffle two'),
  'rv': ('RV', 'Rabbit trap'), 'za': ('ZA', 'Rush forward'),
  'sb': ('SB', 'Lock a piece'),
}


class OpeningSelection:
  """A pending opening; only complete selections can reach Player."""

  def __init__(self, ruleset, initial_skills=None):
    self.ruleset = resolve_ruleset(ruleset)
    self.pieces = [None] * 8
    self.skills = (list(self.ruleset.available_skills)
                   if self.ruleset.name == 'classic' else
                   list(self.ruleset.select_skills(initial_skills))
                   if initial_skills is not None else [])

  def click_piece(self, index):
    if not 0 <= index < 8:
      raise IndexError(index)
    current = self.pieces[index]
    next_values = ({None: ('l', 'v'), 'l': ('v', None),
                    'v': (None, 'l')})[current]
    for value in next_values:
      if value is None or self.pieces.count(value) < 4:
        self.pieces[index] = value
        return

  def click_skill(self, name):
    if name not in self.ruleset.available_skills:
      raise ValueError(f'Unknown skill: {name}')
    if self.ruleset.name == 'classic':
      return
    if name in self.skills:
      self.skills.remove(name)
    elif len(self.skills) < self.ruleset.selected_count:
      self.skills.append(name)

  @property
  def ready(self):
    return (self.pieces.count('l') == 4 and
            self.pieces.count('v') == 4 and
            len(self.skills) == self.ruleset.selected_count)

  def result(self):
    if not self.ready:
      raise ValueError('Opening needs four Links, four Viruses and all skills')
    return ''.join(self.pieces), self.ruleset.select_skills(self.skills)


def _label(surface, text, center, size=28, color=TEXT):
  image = py.font.Font(None, size).render(text, True, color)
  surface.blit(image, image.get_rect(center=center))


@lru_cache(maxsize=14)
def _skill_icon(name, color):
  return py.transform.smoothscale(
    py.image.load(skill_art_path(color, name)).convert_alpha(),
    SKILL_ICON_SIZE)


def _draw(screen, player, selection, *, opponents=(), opponent=None,
          model_path=None, error=None):
  screen.fill(BACKGROUND)
  accent = (248, 208, 88) if player.color == 'yellow' else LINK
  _label(screen, 'RAI-NET  /  OPENING SETUP', (375, 45), 41)
  _label(screen, f'{player.name}  ·  {player.color.upper()}  ·  '
          f'{selection.ruleset.name.upper()}', (375, 96), 27, accent)
  _label(screen, 'Click a square: Link  >  Virus  >  empty',
          (375, 139), 26, MUTED)
  _label(screen, f'LINK  {selection.pieces.count("l")}/4     '
          f'VIRUS  {selection.pieces.count("v")}/4',
          (375, 173), 28)

  for index, coords in enumerate(slot_rects(player.color)):
    rect = py.Rect(coords)
    row, col = POS_INIT[player.color][index]
    coordinate = COL2FILE[col] + ROW2RANK[row]
    value = selection.pieces[index]
    color = LINK if value == 'l' else VIRUS if value == 'v' else MUTED
    py.draw.rect(screen, PANEL, rect, border_radius=10)
    py.draw.rect(screen, color, rect, 3, border_radius=10)
    _label(screen, 'L' if value == 'l' else 'V' if value == 'v' else '?',
           (rect.centerx, rect.centery - 9), 42, color)
    _label(screen, coordinate, (rect.centerx, rect.bottom + 20), 22, MUTED)

  count = selection.ruleset.selected_count
  _label(screen, f'SKILLS  {len(selection.skills)}/{count}',
          (375, 433), 30)
  if selection.ruleset.name == 'classic':
    _label(screen, 'Classic uses all four skills', (375, 710 if opponents else 731), 25, MUTED)
  else:
    _label(screen, 'Click to choose or remove; selection order sets the sidebar',
            (375, 710 if opponents else 731), 24, MUTED)
  for index, name in enumerate(selection.ruleset.available_skills):
    rect = py.Rect(SKILL_RECTS[index])
    chosen = name in selection.skills
    py.draw.rect(screen, PANEL, rect, border_radius=10)
    py.draw.rect(screen, RED if chosen else MUTED, rect,
                 3 if chosen else 1, border_radius=10)
    title, detail = SKILL_LABELS[name]
    screen.blit(_skill_icon(name, player.color),
                (rect.left + 9, rect.top + 22))
    _label(screen, title, (rect.left + 103, rect.top + 31), 27)
    _label(screen, detail, (rect.left + 103, rect.top + 62), 17, MUTED)
    if chosen:
      _label(screen, str(selection.skills.index(name) + 1),
              (rect.right - 15, rect.top + 14), 20, RED)

  if opponents:
    _label(screen, 'OPPONENT', (375, 746), 25, MUTED)
    for index, name in enumerate(opponents):
      rect = py.Rect(OPPONENT_RECTS[index])
      chosen = name == opponent
      py.draw.rect(screen, PANEL, rect, border_radius=9)
      py.draw.rect(screen, RED if chosen else MUTED, rect,
                   3 if chosen else 1, border_radius=9)
      _label(screen, OPPONENT_LABELS[name], rect.center, 25)
    if opponent == 'model' and model_path is not None:
      _label(screen, f'Model: {model_path.name[:42]}  (click again to change)',
              (375, 844), 21, MUTED)
    start_rect = MENU_START_RECT
    footer = 'Enter starts  ·  Esc quits  ·  Q returns here during play'
  else:
    start_rect = START_RECT
    footer = 'Enter starts when ready  ·  Esc quits'
  py.draw.rect(screen, RED if selection.ready else (69, 79, 97),
               start_rect, border_radius=12)
  _label(screen, 'START GAME' if selection.ready else 'FINISH SETUP',
          py.Rect(start_rect).center, 31)
  _label(screen, error or footer, (375, 941 if opponents else 925),
          21 if opponents else 24, RED if error else MUTED)
  py.display.flip()


def choose_human_opening(screen, player, clock=None, *,
                         initial_skills=None):
  """Return (piece_init, skills) after an explicit, valid human choice."""
  selection = OpeningSelection(player.ruleset, initial_skills)
  clock = clock or py.time.Clock()
  while True:
    _draw(screen, player, selection)
    for event in py.event.get():
      if event.type == py.QUIT or (event.type == py.KEYDOWN and
                                   event.key == py.K_ESCAPE):
        py.quit()
        raise SystemExit
      if event.type == py.KEYDOWN and event.key == py.K_RETURN:
        if selection.ready:
          return selection.result()
      if event.type != py.MOUSEBUTTONDOWN or event.button != 1:
        continue
      for index, coords in enumerate(slot_rects(player.color)):
        if py.Rect(coords).collidepoint(event.pos):
          selection.click_piece(index)
          break
      else:
        for index, name in enumerate(selection.ruleset.available_skills):
          if py.Rect(SKILL_RECTS[index]).collidepoint(event.pos):
            selection.click_skill(name)
            break
        else:
          if py.Rect(START_RECT).collidepoint(event.pos) and selection.ready:
            return selection.result()
    clock.tick(30)


def wait_for_player(screen, player, clock=None):
  """Hide the first human's opening before handing the screen over."""
  clock = clock or py.time.Clock()
  while True:
    screen.fill(BACKGROUND)
    _label(screen, f'PASS TO {player.name.upper()}', (375, 405), 43)
    _label(screen, 'Press Enter or click when ready',
            (375, 470), 28, MUTED)
    py.display.flip()
    for event in py.event.get():
      if event.type == py.QUIT or (event.type == py.KEYDOWN and
                                   event.key == py.K_ESCAPE):
        py.quit()
        raise SystemExit
      if (event.type == py.MOUSEBUTTONDOWN or
          event.type == py.KEYDOWN and event.key == py.K_RETURN):
        return
    clock.tick(30)


def choose_match_opening(screen, player, clock=None, *, initial_skills=None,
                         opponents=('human', 'random', 'recursion'),
                         initial_opponent='recursion', model_paths=(), error=None):
  """Choose the human opening and opponent on the same menu screen."""
  if not opponents or len(opponents) > len(OPPONENT_RECTS):
    raise ValueError('The menu supports one to four opponents')
  selection = OpeningSelection(player.ruleset, initial_skills)
  opponent = initial_opponent if initial_opponent in opponents else opponents[0]
  model_index = 0
  clock = clock or py.time.Clock()
  while True:
    model_path = (model_paths[model_index] if model_paths else None)
    _draw(screen, player, selection, opponents=opponents, opponent=opponent,
          model_path=model_path, error=error)
    for event in py.event.get():
      if event.type == py.QUIT or (event.type == py.KEYDOWN and
                                   event.key == py.K_ESCAPE):
        py.quit()
        raise SystemExit
      if event.type == py.KEYDOWN and event.key == py.K_RETURN:
        if selection.ready and (opponent != 'model' or model_path is not None):
          return *selection.result(), opponent, model_path
      if event.type != py.MOUSEBUTTONDOWN or event.button != 1:
        continue
      for index, coords in enumerate(slot_rects(player.color)):
        if py.Rect(coords).collidepoint(event.pos):
          selection.click_piece(index)
          break
      else:
        for index, name in enumerate(selection.ruleset.available_skills):
          if py.Rect(SKILL_RECTS[index]).collidepoint(event.pos):
            selection.click_skill(name)
            break
        else:
          for index, name in enumerate(opponents):
            if py.Rect(OPPONENT_RECTS[index]).collidepoint(event.pos):
              if name == 'model' and opponent == 'model' and model_paths:
                model_index = (model_index + 1) % len(model_paths)
              opponent = name
              error = None
              break
          else:
            if (py.Rect(MENU_START_RECT).collidepoint(event.pos) and
                selection.ready and (opponent != 'model' or model_path is not None)):
              return *selection.result(), opponent, model_path
    clock.tick(30)

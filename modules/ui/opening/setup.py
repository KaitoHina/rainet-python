"""Opening selection shown before constructing the pygame game."""

import random
from functools import lru_cache

import pygame as py

from ...core.const import COL2FILE, POS_INIT, ROW2RANK
from ...core.rules import resolve_ruleset
from .dropdown import Dropdown
from ..battle.replay import run_replay
from ..i18n import LANGUAGE_OPTIONS, UISettings, format_template, tr
from ..model_labels import opponent_label
from ..preferences import load_profile, save_settings
from .menu_tabs import draw_menu_tabs, page_at
from .profile_page import ProfilePage
from .records_page import RecordsPage
from .text_input import TextInputState
from ..skill_art import skill_art_path
from ..text import name_font
from ..viewport import logical_pos, present, resize_window


BACKGROUND = (14, 25, 45)
PANEL = (27, 44, 69)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
RED = (235, 53, 65)
LINK = (99, 208, 236)
VIRUS = (255, 169, 112)
SKILL_ICON_SIZE = (48, 48)
DEPTH_CHOICES = tuple(range(1, 9))
MAX_NAME_LENGTH = 10


def slot_rects(color):
  """Place opening cards on their actual board files and ranks."""
  positions = POS_INIT[color]
  top_row = min(row for row, _ in positions)
  return tuple((38 + col * 84, 174 + (row - top_row) * 95, 72, 80)
               for row, col in positions)


def random_rect(color):
  """Keep the random formation button near the b-file card in either view."""
  b_card = py.Rect(slot_rects(color)[1])
  top = b_card.top - 102 if color == 'yellow' else b_card.bottom + 62
  return py.Rect(b_card.centerx - 95, top, 190, 40)


def name_rect(color):
  """Align the name field with Random Formation, above g1 or below g8."""
  g_card = py.Rect(slot_rects(color)[6])
  return py.Rect(g_card.centerx - 80, random_rect(color).top, 160, 40)


SLOT_RECTS = slot_rects('yellow')
SKILL_RECTS = tuple((38 + index % 4 * 174,
                     426 + index // 4 * 102, 152, 92)
                    for index in range(7))
START_RECT = (267, 718, 216, 60)
BACK_RECT = py.Rect(38, 782, 130, 44)
MENU_START_RECT = (267, 778, 216, 48)
GAME_MODE_DROPDOWN_RECT = (38, 652, 674, 42)
LANGUAGE_DROPDOWN_RECT = (195, 172, 360, 44)
MODEL_CONFIG_RECT = (195, 292, 360, 44)
SETTINGS_DEPTH_RECT = (195, 412, 360, 44)
SKILL_SCOPE_RECT = (195, 532, 360, 44)
MATCH_NAME_RECT = py.Rect(538, 164, 160, 40)
MATCH_RANDOM_RECT = py.Rect(63, 210, 190, 40)
COLOR_DROPDOWN_RECT = (538, 210, 160, 38)
COLOR_OPTIONS = (('yellow', 'Yellow'), ('blue', 'Blue'),
                 ('random', 'Random'))
OPPONENT_DROPDOWN_RECT = (38, 724, 326, 40)
SETTING_DROPDOWN_RECT = (386, 724, 326, 40)
GAME_MODE_LABELS = {
  'classic': 'Classic (four fixed skills)',
  'modern': 'Modern (choose five of seven)',
}
SKILL_LABELS = {
  'lb': ('LB', 'Move farther'), 'fw': ('FW', 'Place a wall'),
  'vc': ('VC', 'Check a piece'), '404': ('404', 'Shuffle two'),
  'rv': ('RV', 'Rabbit trap'), 'za': ('ZA', 'Rush forward'),
  'sb': ('SB', 'Lock a piece'),
}


def match_control_rects(color):
  """Place opening controls beside the middle files without covering cards."""
  offset = 138 if color == 'blue' else 0
  return (MATCH_NAME_RECT.move(0, offset),
          MATCH_RANDOM_RECT.move(0, offset),
          py.Rect(COLOR_DROPDOWN_RECT).move(0, offset))


class OpeningSelection:
  """A pending opening; only complete selections can reach Player."""

  def __init__(self, ruleset, initial_skills=None, initial_name=''):
    self.ruleset = resolve_ruleset(ruleset)
    self.pieces = [None] * 8
    self.name_input = TextInputState(initial_name, max_length=MAX_NAME_LENGTH)
    self.skills = (list(self.ruleset.available_skills)
                   if self.ruleset.name == 'classic' else
                   list(self.ruleset.select_skills(initial_skills))
                   if initial_skills is not None else [])
    self._skills_by_ruleset = {self.ruleset.name: list(self.skills)}

  @property
  def name(self):
    return self.name_input.text

  @name.setter
  def name(self, value):
    self.name_input.set_text(value)

  @property
  def name_focused(self):
    return self.name_input.focused

  @name_focused.setter
  def name_focused(self, value):
    self.name_input.focused = bool(value)

  def choose_ruleset(self, ruleset):
    """Keep the formation and restore each mode's skill choices."""
    chosen = resolve_ruleset(ruleset)
    if chosen == self.ruleset:
      return
    self._skills_by_ruleset[self.ruleset.name] = list(self.skills)
    self.ruleset = chosen
    self.skills = list(self._skills_by_ruleset.get(
      chosen.name, chosen.available_skills if chosen.name == 'classic' else ()))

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

  def randomize_pieces(self, rng=None):
    """Fill all eight slots with a uniformly sampled legal formation."""
    links = set((rng or random).sample(range(8), 4))
    self.pieces = ['l' if index in links else 'v' for index in range(8)]

  def focus_name(self, focused):
    self.name_input.focus(focused)

  def type_name(self, text):
    self.name_input.insert_text(text)

  def backspace_name(self):
    self.name_input.backspace()

  def handle_name_key(self, key, mod=0):
    return self.name_input.handle_keydown(key, mod)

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


def _label(surface, text, center, size=28, color=TEXT, font=None,
           align='center'):
  if font is None:
    font = name_font(size - 2) if any(ord(char) > 127 for char in text) else py.font.Font(None, size)
  image = font.render(text, True, color)
  rect = image.get_rect(center=center)
  if align == 'left':
    rect.midleft = center
  elif align == 'right':
    rect.midright = center
  surface.blit(image, rect)


@lru_cache(maxsize=14)
def _skill_icon(name, color):
  return py.transform.smoothscale(
    py.image.load(skill_art_path(color, name)).convert_alpha(),
    SKILL_ICON_SIZE)


def _draw_dropdowns(screen, menus):
  """Paint the active popup above labels and the other dropdown fields."""
  for menu in menus:
    if menu is not None and not menu.open:
      menu.draw(screen)
  for menu in menus:
    if menu is not None and menu.open:
      menu.draw(screen)


def _mode_title(ruleset_name, language):
  if language != 'en':
    return tr(language, GAME_MODE_LABELS[ruleset_name])
  return ruleset_name.upper()


def _draw(screen, player, selection, *, mode_menu=None, opponent_menu=None,
          setting_menu=None, color_menu=None, error=None, page='play',
          random_side=False, settings=None, language_menu=None,
          settings_depth_menu=None, skill_scope_menu=None,
          model_config_menu=None, records_page=None, profile_page=None):
  language = settings.language if settings is not None else 'en'
  screen.fill(BACKGROUND)
  if opponent_menu is not None and page in ('guide', 'records', 'profile', 'settings'):
    _label(screen, 'RaiNet AccessBattlers', (375, 34), 41)
    if page == 'records' and records_page is not None:
      records_page.draw(screen, language)
    elif page == 'profile' and profile_page is not None:
      profile_page.draw(screen, language)
    else:
      _label(screen, tr(language, 'Player Guide' if page == 'guide' else 'Settings'),
             (375, 100), 35)
    if page == 'settings':
      _label(screen, tr(language, 'Language'), (375, 148), 26, MUTED)
      _label(screen, tr(language, 'Model config'), (375, 260), 30)
      if model_config_menu.selected == 'recursion':
        _label(screen, tr(language, 'SEARCH DEPTH'), (375, 380), 22, MUTED)
        _label(screen, tr(language, 'Skill search'), (375, 500), 22, MUTED)
      else:
        _label(screen, tr(language, 'No settings yet'), (375, 400), 26, MUTED)
    draw_menu_tabs(screen, page, language)
    if page == 'settings':
      menus = (language_menu, model_config_menu)
      if model_config_menu.selected == 'recursion':
        menus += (settings_depth_menu, skill_scope_menu)
      _draw_dropdowns(screen, menus)
    present(screen)
    return
  layout_color = (color_menu.selected if color_menu is not None and
                  color_menu.selected != 'random' else player.color)
  accent = (248, 208, 88) if layout_color == 'yellow' else LINK
  _label(screen, 'RaiNet AccessBattlers', (375, 34), 41)
  mode_title = _mode_title(selection.ruleset.name, language)
  if color_menu:
    _label(screen, mode_title, (375, 74), 27, accent,
           name_font(27))
    instruction = error or tr(language, 'Click: Link  >  Virus  >  unknown')
    instruction_font = name_font(22) if language != 'en' else py.font.Font(None, 24)
    if error:
      while (len(instruction) > 1 and
             instruction_font.size(instruction)[0] > 440):
        instruction = instruction[:-2] + '…'
    _label(screen, instruction, (300 if error else 375, 108), 24,
           RED if error else MUTED, instruction_font)
  else:
    side_label = tr(language, 'RANDOM') if random_side else tr(language, player.color.title())
    _label(screen, format_template(language, 'player_side_mode',
                                   name=selection.name or player.name,
                                   side=side_label, mode=mode_title),
           (375, 74), 27, accent, name_font(27))
    _label(screen, tr(language, 'Click a square: Link  >  Virus  >  unknown'),
           (375, 108), 26, MUTED)
  _label(screen, f'{tr(language, "LINK")}  {selection.pieces.count("l")}/4     '
          f'{tr(language, "VIRUS")}  {selection.pieces.count("v")}/4',
          (375, 142), 28)

  match_name, match_random, _ = match_control_rects(layout_color)
  button = match_random if color_menu or random_side else random_rect(player.color)
  py.draw.rect(screen, PANEL, button, border_radius=10)
  py.draw.rect(screen, LINK, button, 2, border_radius=10)
  _label(screen, tr(language, 'Random Formation'), button.center, 26)

  field = match_name if color_menu or random_side else name_rect(player.color)
  _label(screen, tr(language, 'NAME'), (field.left - 10, field.centery),
         18, MUTED, align='right')
  py.draw.rect(screen, PANEL, field, border_radius=10)
  py.draw.rect(screen, LINK if selection.name_focused else MUTED,
               field, 2, border_radius=10)
  selection.name_input.draw(
    screen, field, tr(language, 'Name'),
    max_font_size=26, min_font_size=12, padding=14,
    text_color=TEXT, muted_color=MUTED, caret_color=LINK,
  )
  if random_side:
    side_field = match_control_rects(player.color)[2]
    _label(screen, tr(language, 'Color'),
           (side_field.left - 10, side_field.centery), 18, MUTED,
           align='right')
    py.draw.rect(screen, PANEL, side_field, border_radius=9)
    py.draw.rect(screen, MUTED, side_field, 1, border_radius=9)
    _label(screen, tr(language, 'Random'), side_field.center, 27)

  for index, coords in enumerate(slot_rects(layout_color)):
    rect = py.Rect(coords)
    row, col = POS_INIT[layout_color][index]
    coordinate = COL2FILE[col] + ROW2RANK[row]
    value = selection.pieces[index]
    color = LINK if value == 'l' else VIRUS if value == 'v' else MUTED
    py.draw.rect(screen, PANEL, rect, border_radius=10)
    py.draw.rect(screen, color, rect, 3, border_radius=10)
    _label(screen, 'L' if value == 'l' else 'V' if value == 'v' else '?',
           (rect.centerx, rect.centery - 9), 42, color)
    _label(screen, coordinate, (rect.centerx, rect.bottom + 20), 22, MUTED)

  count = selection.ruleset.selected_count
  _label(screen, format_template(language, 'skills_count',
                                 skills=tr(language, 'SKILLS'),
                                 chosen=len(selection.skills), count=count),
          (375, 394), 30)
  if opponent_menu is None:
    if selection.ruleset.name == 'classic':
      _label(screen, tr(language, 'Classic uses all four skills'), (375, 663), 25, MUTED)
    else:
      _label(screen, tr(language, 'Click to choose or remove; selection order sets the sidebar'),
              (375, 663), 24, MUTED)
  for index, name in enumerate(selection.ruleset.available_skills):
    rect = py.Rect(SKILL_RECTS[index])
    chosen = name in selection.skills
    py.draw.rect(screen, PANEL, rect, border_radius=10)
    py.draw.rect(screen, RED if chosen else MUTED, rect,
                 3 if chosen else 1, border_radius=10)
    title, detail = SKILL_LABELS[name]
    screen.blit(_skill_icon(name, layout_color),
                (rect.left + 9, rect.top + 22))
    _label(screen, title, (rect.left + 103, rect.top + 31), 27)
    _label(screen, tr(language, detail), (rect.left + 103, rect.top + 62), 17, MUTED)
    if chosen:
      _label(screen, str(selection.skills.index(name) + 1),
              (rect.right - 15, rect.top + 14), 20, RED)

  if opponent_menu is not None:
    _label(screen, tr(language, 'GAME MODE'), (mode_menu.rect.centerx, 637),
           23, MUTED)
    _label(screen, tr(language, 'OPPONENT'),
           (opponent_menu.rect.centerx, 710), 23, MUTED)
    if opponent_menu.selected == 'recursion':
      setting_label = tr(language, 'SEARCH DEPTH')
    elif opponent_menu.selected == 'model':
      setting_label = format_template(language, 'ppo_available',
                                      label=tr(language, 'PPO MODEL'),
                                      count=len(setting_menu.options),
                                      available=tr(language, 'available'))
    else:
      setting_label = tr(language, 'SETTING')
    _label(screen, setting_label, (setting_menu.rect.centerx, 710), 23, MUTED)
    start_rect = MENU_START_RECT
  else:
    start_rect = START_RECT
    footer = tr(language, 'Enter starts when ready  ·  Esc quits')
  can_start = (selection.ready and
               (opponent_menu is None or opponent_menu.selected != 'model' or
                setting_menu.selected is not None))
  py.draw.rect(screen, RED if can_start else (69, 79, 97),
               start_rect, border_radius=12)
  button_text = ('INCOMPLETE SETUP' if not can_start else
                 'START GAME' if opponent_menu is not None else 'FINISH SETUP')
  _label(screen, tr(language, button_text), py.Rect(start_rect).center,
         27 if not can_start else 31)
  if opponent_menu is None:
    py.draw.rect(screen, PANEL, BACK_RECT, border_radius=10)
    py.draw.rect(screen, LINK, BACK_RECT, 2, border_radius=10)
    _label(screen, tr(language, 'BACK'), BACK_RECT.center, 26)
    _label(screen, error or footer, (375, 848), 24,
           RED if error else MUTED)
  if opponent_menu is not None:
    _label(screen, tr(language, 'Color'),
           (color_menu.rect.left - 10, color_menu.rect.centery),
           18, MUTED, align='right')
    draw_menu_tabs(screen, page, language)
    _draw_dropdowns(screen, (mode_menu, opponent_menu, setting_menu,
                             color_menu))
  present(screen)


def choose_human_opening(screen, player, clock=None, *,
                         initial_skills=None, random_side=False, settings=None):
  """Return a valid opening, or None when the player returns to the menu."""
  selection = OpeningSelection(player.ruleset, initial_skills, player.name)
  clock = clock or py.time.Clock()
  dragging_name = False
  while True:
    _draw(screen, player, selection, random_side=random_side,
          settings=settings)
    for event in py.event.get():
      if resize_window(event):
        continue
      if event.type == py.MOUSEBUTTONUP and event.button == 1:
        dragging_name = False
        continue
      if event.type == py.MOUSEMOTION and dragging_name and selection.name_focused:
        pos = logical_pos(event.pos, screen)
        if pos is not None:
          pending_name, _, _ = match_control_rects(player.color)
          name_field = pending_name if random_side else name_rect(player.color)
          selection.name_input.drag_in_rect(pos, name_field)
        continue
      if event.type == py.TEXTINPUT and selection.name_focused:
        if not (py.key.get_mods() & (py.KMOD_CTRL | py.KMOD_META)):
          selection.type_name(event.text)
        continue
      if event.type == py.KEYDOWN and selection.name_focused:
        action = selection.handle_name_key(event.key, getattr(event, 'mod', 0))
        if action in ('consumed', 'edited'):
          continue
        if action in ('submit', 'cancel'):
          selection.focus_name(False)
          dragging_name = False
          continue
      if event.type == py.QUIT or (event.type == py.KEYDOWN and
                                   event.key == py.K_ESCAPE):
        py.quit()
        raise SystemExit
      if event.type == py.KEYDOWN and event.key == py.K_RETURN:
        if selection.ready:
          player.name = selection.name.strip() or player.color.title()
          return selection.result()
      if event.type != py.MOUSEBUTTONDOWN or event.button != 1:
        continue
      pos = logical_pos(event.pos, screen)
      if pos is None:
        continue
      if BACK_RECT.collidepoint(pos):
        selection.focus_name(False)
        dragging_name = False
        return None
      pending_name, pending_random, _ = match_control_rects(player.color)
      name_field = pending_name if random_side else name_rect(player.color)
      random_button = pending_random if random_side else random_rect(player.color)
      if name_field.collidepoint(pos):
        was_focused = selection.name_focused
        shift = bool(py.key.get_mods() & py.KMOD_SHIFT)
        selection.name_input.click_in_rect(pos, name_field, select=shift)
        dragging_name = was_focused
        continue
      if selection.name_focused:
        selection.focus_name(False)
        dragging_name = False
      if random_button.collidepoint(pos):
        selection.randomize_pieces()
        continue
      for index, coords in enumerate(slot_rects(player.color)):
        if py.Rect(coords).collidepoint(pos):
          selection.click_piece(index)
          break
      else:
        for index, name in enumerate(selection.ruleset.available_skills):
          if py.Rect(SKILL_RECTS[index]).collidepoint(pos):
            selection.click_skill(name)
            break
        else:
          if py.Rect(START_RECT).collidepoint(pos) and selection.ready:
            player.name = selection.name.strip() or player.color.title()
            return selection.result()
    clock.tick(30)


def wait_for_player(screen, player, clock=None, *, settings=None):
  """Hide the first human's opening before handing the screen over."""
  clock = clock or py.time.Clock()
  while True:
    screen.fill(BACKGROUND)
    language = settings.language if settings is not None else 'en'
    _label(screen, format_template(language, 'pass_to',
                                   **{'pass': tr(language, 'PASS TO')},
                                   name=player.name.upper()),
           (375, 405), 43, font=name_font(43))
    _label(screen, tr(language, 'Press Enter or click when ready'),
            (375, 470), 28, MUTED)
    present(screen)
    for event in py.event.get():
      if resize_window(event):
        continue
      if event.type == py.QUIT or (event.type == py.KEYDOWN and
                                   event.key == py.K_ESCAPE):
        py.quit()
        raise SystemExit
      if ((event.type == py.MOUSEBUTTONDOWN and
           logical_pos(event.pos, screen) is not None) or
          (event.type == py.KEYDOWN and event.key == py.K_RETURN)):
        return
    clock.tick(30)


def choose_match_opening(screen, player, clock=None, *, initial_skills=None,
                         opponents=('human', 'random', 'recursion'),
                         initial_opponent='recursion', initial_depth=None,
                         model_paths=(), initial_color='yellow', error=None,
                         settings=None, profile=None):
  """Choose rules, formation, skills, and opponent on one menu screen."""
  if not opponents:
    raise ValueError('The menu needs at least one opponent')
  settings = settings if settings is not None else UISettings()
  profile = profile if profile is not None else load_profile()
  depth = settings.recursion_depth if initial_depth is None else initial_depth
  selection = OpeningSelection(player.ruleset, initial_skills, player.name)
  layout_color = initial_color if initial_color != 'random' else player.color
  color_menu = Dropdown(match_control_rects(layout_color)[2],
                        tuple((value, tr(settings.language, label))
                              for value, label in COLOR_OPTIONS),
                        initial_color, open_down=True)
  mode_menu = Dropdown(GAME_MODE_DROPDOWN_RECT,
                       tuple((value, tr(settings.language, label))
                             for value, label in GAME_MODE_LABELS.items()),
                       selection.ruleset.name)
  opponent_menu = Dropdown(OPPONENT_DROPDOWN_RECT,
                           tuple((name, opponent_label(settings.language, name))
                                 for name in opponents), initial_opponent)
  depth_options = lambda: tuple(
    (value, format_template(settings.language, 'depth_label',
                            depth=tr(settings.language, 'Depth'), number=value))
    for value in range(1, max(DEPTH_CHOICES[-1], depth, settings.recursion_depth) + 1))
  model_options = tuple((path, path.name) for path in model_paths)
  setting_menu = Dropdown(SETTING_DROPDOWN_RECT)
  language_menu = Dropdown(LANGUAGE_DROPDOWN_RECT, LANGUAGE_OPTIONS,
                           settings.language, open_down=True)
  model_config_options = lambda: tuple(
    (name, opponent_label(settings.language, name))
    for name in opponents if name != 'human')
  config_options = model_config_options()
  model_config_menu = Dropdown(MODEL_CONFIG_RECT, model_config_options(),
                               settings.model_config_kind
                               if settings.model_config_kind in dict(config_options)
                               else config_options[0][0] if config_options
                               else None, open_down=True)
  settings_depth_menu = Dropdown(SETTINGS_DEPTH_RECT, depth_options(),
                                 settings.recursion_depth, open_down=True,
                                 max_visible=5)
  scope_options = lambda: (
    ('all', tr(settings.language, 'All plies')),
    ('reply', tr(settings.language, 'Next reply only')))
  skill_scope_menu = Dropdown(SKILL_SCOPE_RECT, scope_options(),
                              settings.skill_scope, open_down=True)
  model = model_paths[0] if model_paths else None
  page = 'play'

  def update_setting():
    if opponent_menu.selected == 'recursion':
      setting_menu.max_visible = len(DEPTH_CHOICES)
      setting_menu.configure(depth_options(), depth)
    elif opponent_menu.selected == 'model':
      setting_menu.max_visible = 5
      setting_menu.configure(model_options, model)
    else:
      setting_menu.max_visible = 5
      setting_menu.configure(())

  def localize_menus():
    mode_menu.configure(tuple((value, tr(settings.language, label))
                              for value, label in GAME_MODE_LABELS.items()),
                        mode_menu.selected)
    opponent_menu.configure(tuple((name, opponent_label(settings.language, name))
                                  for name in opponents), opponent_menu.selected)
    model_config_menu.configure(model_config_options(),
                                model_config_menu.selected)
    color_menu.configure(tuple((value, tr(settings.language, label))
                               for value, label in COLOR_OPTIONS), color_menu.selected)
    settings_depth_menu.configure(depth_options(), settings.recursion_depth)
    skill_scope_menu.configure(scope_options(), settings.skill_scope)
    update_setting()

  update_setting()
  records_page = RecordsPage()
  profile_page = ProfilePage(profile)
  clock = clock or py.time.Clock()
  dragging_name = False
  dragging_profile_name = False
  while True:
    _draw(screen, player, selection, mode_menu=mode_menu,
          opponent_menu=opponent_menu, page=page,
          setting_menu=setting_menu, color_menu=color_menu, error=error,
          settings=settings, language_menu=language_menu,
          settings_depth_menu=settings_depth_menu,
          skill_scope_menu=skill_scope_menu,
          model_config_menu=model_config_menu,
          records_page=records_page, profile_page=profile_page)
    for event in py.event.get():
      if resize_window(event):
        continue
      if event.type == py.MOUSEBUTTONUP and event.button == 1:
        dragging_name = False
        dragging_profile_name = False
        continue
      if event.type == py.MOUSEMOTION:
        if dragging_profile_name and page == 'profile' and profile_page.focused:
          pos = logical_pos(event.pos, screen)
          if pos is not None:
            profile_page.drag(pos)
          continue
        if dragging_name and page == 'play' and selection.name_focused:
          pos = logical_pos(event.pos, screen)
          if pos is not None:
            layout_color = (color_menu.selected if color_menu.selected != 'random'
                            else player.color)
            match_name, _, _ = match_control_rects(layout_color)
            selection.name_input.drag_in_rect(pos, match_name)
          continue
      if event.type == py.TEXTINPUT and page == 'profile' and profile_page.focused:
        if not (py.key.get_mods() & (py.KMOD_CTRL | py.KMOD_META)):
          profile_page.type_text(event.text)
        continue
      if event.type == py.TEXTINPUT and selection.name_focused:
        if not (py.key.get_mods() & (py.KMOD_CTRL | py.KMOD_META)):
          selection.type_name(event.text)
        continue
      if (event.type == py.KEYDOWN and page == 'profile'):
        profile_action = profile_page.handle_key(
          event.key, getattr(event, 'mod', 0),
        )
        if profile_action == 'consumed':
          continue
        if isinstance(profile_action, tuple) and profile_action[0] == 'saved':
          default_name = (color_menu.selected.title()
                          if color_menu.selected != 'random' else 'Player')
          selection.name = profile_action[1] or default_name
          continue
      if event.type == py.KEYDOWN and selection.name_focused:
        action = selection.handle_name_key(event.key, getattr(event, 'mod', 0))
        if action in ('consumed', 'edited'):
          continue
        if action in ('submit', 'cancel'):
          selection.focus_name(False)
          dragging_name = False
          continue
      if event.type == py.QUIT:
        py.quit()
        raise SystemExit
      if event.type == py.KEYDOWN and event.key == py.K_ESCAPE:
        if any(menu.open for menu in (language_menu, model_config_menu,
                                      settings_depth_menu, skill_scope_menu)):
          for menu in (language_menu, model_config_menu,
                       settings_depth_menu, skill_scope_menu):
            menu.open = False
          continue
        if any(menu.open for menu in (mode_menu, opponent_menu,
                                     setting_menu, color_menu)):
          for menu in (mode_menu, opponent_menu, setting_menu, color_menu):
            menu.open = False
          continue
        py.quit()
        raise SystemExit
      if event.type == py.KEYDOWN and event.key == py.K_RETURN:
        if (page == 'play' and
            not any(menu.open for menu in (mode_menu, opponent_menu,
                                          setting_menu, color_menu)) and
            selection.ready and
            (opponent_menu.selected != 'model' or setting_menu.selected is not None)):
          player.name = selection.name.strip() or player.color.title()
          return (*selection.result(), opponent_menu.selected,
                  setting_menu.selected, selection.ruleset,
                  color_menu.selected)
      if event.type == py.MOUSEWHEEL:
        if page == 'play':
          for menu in (mode_menu, opponent_menu, setting_menu, color_menu):
            if menu.wheel(event.y):
              break
        elif page == 'records':
          records_page.wheel(event.y)
        elif page == 'settings':
          for menu in (language_menu, model_config_menu,
                       settings_depth_menu, skill_scope_menu):
            if menu.wheel(event.y):
              break
        continue
      if event.type != py.MOUSEBUTTONDOWN or event.button != 1:
        continue
      pos = logical_pos(event.pos, screen)
      if pos is None:
        continue
      selected_page = page_at(pos)
      if selected_page is not None:
        if selection.name_focused:
          selection.focus_name(False)
        if profile_page.focused:
          profile_page.focus(False)
        dragging_name = False
        dragging_profile_name = False
        for menu in (mode_menu, opponent_menu, setting_menu, color_menu):
          menu.open = False
        language_menu.open = False
        model_config_menu.open = False
        settings_depth_menu.open = False
        skill_scope_menu.open = False
        page = selected_page
        if page == 'records':
          records_page.reload()
        elif page == 'profile':
          profile_page.saved_notice = False
          profile_page.reload_stats()
        continue
      if page == 'records':
        action = records_page.click(pos)
        if isinstance(action, tuple) and action[0] == 'replay':
          run_replay(screen, action[1], clock, settings=settings)
          records_page.reload()
        continue
      if page == 'profile':
        was_focused = profile_page.focused
        shift = bool(py.key.get_mods() & py.KMOD_SHIFT)
        profile_action = profile_page.click(pos, select=shift)
        dragging_profile_name = (profile_action == 'focus' and was_focused)
        if isinstance(profile_action, tuple) and profile_action[0] == 'saved':
          default_name = (color_menu.selected.title()
                          if color_menu.selected != 'random' else 'Player')
          selection.name = profile_action[1] or default_name
        continue
      if page == 'settings':
        menus = (language_menu, model_config_menu)
        if model_config_menu.selected == 'recursion':
          menus += (settings_depth_menu, skill_scope_menu)
        opened = next((menu for menu in menus if menu.open), None)
        target = opened or next((menu for menu in menus
          if menu.rect.collidepoint(pos)), None)
        if target is None:
          continue
        before = target.selected
        target.click(pos)
        if target is language_menu and target.selected != before:
          settings.language = language_menu.selected
          localize_menus()
          save_settings(settings)
        elif target is model_config_menu and target.selected != before:
          settings.model_config_kind = target.selected
          settings_depth_menu.open = skill_scope_menu.open = False
          save_settings(settings)
        elif target is settings_depth_menu and target.selected != before:
          depth = target.selected
          settings.recursion_depth = depth
          update_setting()
          save_settings(settings)
        elif target is skill_scope_menu and target.selected != before:
          settings.skill_scope = target.selected
          save_settings(settings)
        continue
      if page != 'play':
        continue
      layout_color = (color_menu.selected if color_menu.selected != 'random'
                      else player.color)
      match_name, match_random, _ = match_control_rects(layout_color)
      if selection.name_focused and not match_name.collidepoint(pos):
        selection.focus_name(False)
        dragging_name = False
      menus = (mode_menu, opponent_menu, setting_menu, color_menu)
      opened = next((menu for menu in menus if menu.open), None)
      if opened is not None:
        previous = opened.selected
        opened.click(pos)
        if opened.selected != previous:
          if opened is mode_menu:
            selection.choose_ruleset(opened.selected)
          elif opened is opponent_menu:
            update_setting()
          elif opened is color_menu:
            if selection.name == previous.title():
              selection.name = (opened.selected.title()
                                if opened.selected != 'random' else 'Player')
            layout_color = (opened.selected if opened.selected != 'random'
                            else player.color)
            color_menu.rect = match_control_rects(layout_color)[2]
          elif opponent_menu.selected == 'recursion':
            depth = opened.selected
            update_setting()
          elif opponent_menu.selected == 'model':
            model = opened.selected
          error = None
        continue
      if any(menu.click(pos) for menu in menus):
        continue
      if match_name.collidepoint(pos):
        was_focused = selection.name_focused
        shift = bool(py.key.get_mods() & py.KMOD_SHIFT)
        selection.name_input.click_in_rect(pos, match_name, select=shift)
        dragging_name = was_focused
        continue
      if match_random.collidepoint(pos):
        selection.randomize_pieces()
        continue
      for index, coords in enumerate(slot_rects(layout_color)):
        if py.Rect(coords).collidepoint(pos):
          selection.click_piece(index)
          break
      else:
        for index, name in enumerate(selection.ruleset.available_skills):
          if py.Rect(SKILL_RECTS[index]).collidepoint(pos):
            selection.click_skill(name)
            break
        else:
          if (py.Rect(MENU_START_RECT).collidepoint(pos) and
              selection.ready and
              (opponent_menu.selected != 'model' or setting_menu.selected is not None)):
            player.name = selection.name.strip() or player.color.title()
            return (*selection.result(), opponent_menu.selected,
                    setting_menu.selected, selection.ruleset,
                    color_menu.selected)
    clock.tick(30)

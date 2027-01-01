"""Language selection across the opening menu and battle presentation."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.core.rules import CLASSIC, MODERN
from modules.ui.i18n import LANGUAGE_OPTIONS, UISettings, game_message, tr
from modules.ui.opening.dropdown import Dropdown
from modules.ui.menu import run_menu
from modules.ui.opening.menu_tabs import PAGE_RECTS, page_at
from modules.ui.render import RenderGame
from modules.ui.opening.setup import (LANGUAGE_DROPDOWN_RECT, SKILL_RECTS,
                              MODEL_CONFIG_RECT, SETTINGS_DEPTH_RECT,
                              SKILL_SCOPE_RECT,
                              OpeningSelection, _draw, choose_match_opening,
                              slot_rects)


def click(pos):
  return py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=pos)


class LanguageTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    for target, filename in (
      ('modules.ui.preferences.SETTINGS_PATH', 'user_settings.json'),
      ('modules.ui.preferences.PROFILE_PATH', 'user_profile.json'),
    ):
      patcher = patch(target, Path(temp.name) / filename)
      patcher.start()
      self.addCleanup(patcher.stop)

  def test_language_popup_covers_settings_labels_and_stays_clear_of_depth(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    language = Dropdown(LANGUAGE_DROPDOWN_RECT, LANGUAGE_OPTIONS, 'en',
                        open_down=True)
    language.open = True
    depth = Dropdown(SETTINGS_DEPTH_RECT, ((4, 'Depth 4'),), 4,
                     open_down=True)
    model = Dropdown(MODEL_CONFIG_RECT,
                     (('recursion', 'Recursion'),), 'recursion',
                     open_down=True)
    scope = Dropdown(SKILL_SCOPE_RECT, (('all', 'All plies'),), 'all',
                     open_down=True)
    opponent = Dropdown((38, 724, 326, 40),
                        (('recursion', 'Recursion'),), 'recursion')
    with patch('modules.ui.opening.setup.present'):
      _draw(screen, Player('classic', 'Player', 'yellow'),
            OpeningSelection('classic'), opponent_menu=opponent,
            page='settings', settings=UISettings(), language_menu=language,
            model_config_menu=model, settings_depth_menu=depth,
            skill_scope_menu=scope)
    self.assertEqual(screen.get_at((375, 251))[:3], (53, 73, 103))
    self.assertGreater(py.Rect(SETTINGS_DEPTH_RECT).top,
                       language._row_rect(2).bottom)

  def test_settings_dropdowns_use_equal_vertical_spacing(self):
    tops = tuple(py.Rect(rect).top for rect in (
      LANGUAGE_DROPDOWN_RECT, MODEL_CONFIG_RECT,
      SETTINGS_DEPTH_RECT, SKILL_SCOPE_RECT))
    self.assertEqual(tuple(b - a for a, b in zip(tops, tops[1:])),
                     (120, 120, 120))

  def test_settings_language_switch_preserves_opening_and_skill_order(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    settings = UISettings()
    field = py.Rect(LANGUAGE_DROPDOWN_RECT)
    # The popup opens below the field; CHT is the second row.
    language_row = (field.centerx, field.bottom + 46 + 23)
    events = [click(py.Rect(rect).center) for rect in slot_rects('yellow')]
    events.extend(click(py.Rect(rect).center) for rect in SKILL_RECTS[:5])
    events.extend((click(PAGE_RECTS['settings'].center), click(field.center),
                   click(language_row), click(PAGE_RECTS['guide'].center),
                   click(PAGE_RECTS['play'].center),
                   py.event.Event(py.KEYDOWN, key=py.K_RETURN)))
    with patch('pygame.event.get', return_value=events):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'), settings=settings)
    self.assertEqual(settings.language, 'cht')
    self.assertEqual(result[:2], ('llllvvvv',
                                  ('lb', 'fw', 'vc', '404', 'rv')))
    self.assertEqual(result[4], MODERN)

  def test_all_three_tabs_and_chinese_messages(self):
    for page, rect in PAGE_RECTS.items():
      self.assertEqual(page_at(rect.center), page)
    self.assertEqual(tuple(PAGE_RECTS),
                     ('play', 'guide', 'records', 'profile', 'settings'))
    self.assertEqual(PAGE_RECTS['profile'].right, PAGE_RECTS['settings'].left)
    for language, expected in (('cht', '設定'), ('chs', '设置')):
      with self.subTest(language=language):
        self.assertEqual(tr(language, 'Settings'), expected)
        self.assertEqual(tr(language, 'Player Guide'), '玩家指南')
        self.assertEqual(tr(language, 'Match Records'),
                         '對局紀錄' if language == 'cht' else '对局记录')
        self.assertEqual(tr(language, 'Profile'),
                         '玩家資料' if language == 'cht' else '玩家资料')
        self.assertEqual(tr(language, 'Color'),
                         '顏色' if language == 'cht' else '颜色')
        self.assertEqual(tr(language, 'INCOMPLETE SETUP'),
                         '設定未完成' if language == 'cht' else '设置未完成')
        self.assertIn(tr(language, 'Moved'),
                      game_message(language, 'Daru Moved: (1, 2) → (2, 2)'))
        self.assertIn(tr(language, 'wins'),
                      game_message(language, 'Daru wins'))

  def test_menu_mode_title_uses_chinese_ruleset_names(self):
    from modules.ui.opening.setup import _mode_title

    self.assertEqual(_mode_title('modern', 'en'), 'MODERN')
    self.assertEqual(_mode_title('classic', 'en'), 'CLASSIC')
    self.assertEqual(_mode_title('modern', 'cht'), '新版（七選五）')
    self.assertEqual(_mode_title('modern', 'chs'), '新版（七选五）')
    self.assertEqual(_mode_title('classic', 'cht'), '通常版（固定四項技能）')
    self.assertEqual(_mode_title('classic', 'chs'), '通常版（固定四项技能）')

  def test_firewall_removal_has_distinct_chinese_message(self):
    self.assertEqual(tr('cht', 'Click the red FireWall square to remove it'),
                     '點擊紅框防火牆格以撤回放置')
    self.assertEqual(game_message('cht', 'Yellow Removed: fw at (2, 1)'),
                     'Yellow 撤回放置於 (2, 1) 的 fw')
    self.assertEqual(game_message('chs', 'Yellow Removed: fw at (2, 1)'),
                     'Yellow 撤回放置于 (2, 1) 的 fw')
    self.assertEqual(game_message('cht', 'Yellow Used: fw in (2, 1)'),
                     'Yellow 使用：fw 於 (2, 1)')

  def test_recursion_skill_scope_can_be_selected_in_settings_page(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    settings = UISettings()
    scope = py.Rect(SKILL_SCOPE_RECT)
    events = [click(py.Rect(rect).center) for rect in slot_rects('yellow')]
    events.extend((click(PAGE_RECTS['settings'].center),
                   click(scope.center),
                   click((scope.centerx, scope.bottom + 46 + 23)),
                   click(PAGE_RECTS['play'].center),
                   py.event.Event(py.KEYDOWN, key=py.K_RETURN)))
    with patch('pygame.event.get', return_value=events):
      choose_match_opening(screen, Player('classic', 'Yellow', 'yellow'),
                           settings=settings)
    self.assertEqual(settings.skill_scope, 'reply')

  def test_language_survives_new_game_and_reaches_battle(self):
    seen = []

    def opening(screen, player, *args, **kwargs):
      settings = kwargs['settings']
      seen.append(settings.language)
      if len(seen) == 2:
        raise SystemExit
      settings.language = 'chs'
      return ('llllvvvv', CLASSIC.available_skills,
              'random', None, CLASSIC, 'yellow')

    with patch('modules.ui.menu.choose_match_opening', side_effect=opening), \
         patch('modules.ui.menu.Main') as battle:
      battle.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(seen, ['en', 'chs'])
    self.assertEqual(battle.call_args.kwargs['settings'].language, 'chs')

  def test_translations_are_loaded_from_assets_json_and_cover_every_key(self):
    import json
    from modules.core.translations import TRANSLATIONS_DIR, load_translations
    from modules.ui.i18n import STRINGS, TEMPLATES

    data = load_translations()
    self.assertEqual(set(data['strings']), {'en', 'cht', 'chs'})
    languages = set(STRINGS['en'])
    for language in ('cht', 'chs'):
      self.assertEqual(set(STRINGS[language]), languages)
    for language in ('en', 'cht', 'chs'):
      source = json.loads((TRANSLATIONS_DIR / f'{language}.json').read_text(encoding='utf-8'))
      self.assertEqual(source['name'], data['languages'][language])
      for section in ('strings', 'templates', 'opponent_names'):
        self.assertEqual(source[section], data[section][language])
      self.assertEqual(set(TEMPLATES[language]), set(TEMPLATES['en']))
      self.assertEqual(set(data['opponent_names'][language]),
                       {'random', 'recursion', 'model'})
    # Every literal key used with tr() exists in the JSON for all languages.
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / 'modules'
    used = set()
    for path in root.rglob('*.py'):
      tree = ast.parse(path.read_text(encoding='utf-8'))
      for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == 'tr' and len(node.args) == 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)):
          used.add(node.args[1].value)
    self.assertEqual(used - languages, set())
    # Template keys referenced literally with format_template() also exist.
    template_keys = set(TEMPLATES['en'])
    used_templates = set()
    for path in root.rglob('*.py'):
      tree = ast.parse(path.read_text(encoding='utf-8'))
      for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == 'format_template' and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)):
          used_templates.add(node.args[1].value)
    self.assertEqual(used_templates - template_keys, set())
    # Missing or broken files fall back safely instead of crashing the UI.
    self.assertEqual(load_translations(TRANSLATIONS_DIR / 'missing'), {})

  def test_opponent_names_come_from_translation_json(self):
    from ai.catalog import opponent_name
    from modules.core.translations import load_translations
    names = load_translations()['opponent_names']
    for language in ('en', 'cht', 'chs'):
      for kind in ('random', 'recursion', 'model'):
        self.assertEqual(opponent_name(kind, language),
                         names[language][kind])
    self.assertEqual(opponent_name('recursion'), 'Daru')

  def test_chinese_battle_text_renders_inside_top_bar(self):
    py.init()
    for language in ('cht', 'chs'):
      with self.subTest(language=language):
        game = RenderGame(Player('classic', 'Yellow', 'yellow'),
                          Player('classic', 'Blue', 'blue'), language=language)
        surface = py.Surface((750, 890))
        surface.fill((7, 8, 9))
        game.drawText(surface, 'Yellow Used: LB in (2, 3)')
        surface.set_colorkey((7, 8, 9))
        ink = surface.get_bounding_rect()
        self.assertGreater(ink.width, 0)
        self.assertLessEqual(ink.right, 740)


if __name__ == '__main__':
  unittest.main()

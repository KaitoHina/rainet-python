"""Language selection across the opening menu and battle presentation."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from modules.core.player import Player
from modules.core.rules import CLASSIC, MODERN
from modules.ui.i18n import UISettings, game_message, tr
from modules.ui.menu import run_menu
from modules.ui.opening.menu_tabs import PAGE_RECTS, page_at
from modules.ui.render import RenderGame
from modules.ui.opening.setup import (LANGUAGE_DROPDOWN_RECT, SKILL_RECTS,
                              SKILL_SCOPE_RECT, choose_match_opening,
                              slot_rects)


def click(pos):
  return py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=pos)


class LanguageTests(unittest.TestCase):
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
    self.assertEqual(len(PAGE_RECTS), 3)
    for language, expected in (('cht', '設定'), ('chs', '设置')):
      with self.subTest(language=language):
        self.assertEqual(tr(language, 'Settings'), expected)
        self.assertEqual(tr(language, 'Player Guide'), '玩家指南')
        self.assertEqual(tr(language, 'Color'),
                         '顏色' if language == 'cht' else '颜色')
        self.assertEqual(tr(language, 'INCOMPLETE SETUP'),
                         '設定未完成' if language == 'cht' else '设置未完成')
        self.assertIn(tr(language, 'Moved'),
                      game_message(language, 'Daru Moved: (1, 2) → (2, 2)'))
        self.assertIn(tr(language, 'wins'),
                      game_message(language, 'Daru wins'))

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

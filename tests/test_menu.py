"""Opening menu and in-game return controls."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame as py

from ai.catalog import make_opponent
from modules.core.const import WIDTH
from modules.core.player import Player
from modules.core.rules import CLASSIC, MODERN
from modules.ui.opening.dropdown import Dropdown, ROW_HEIGHT
from modules.ui.main import Main
from modules.ui.opening.menu_tabs import PAGE_RECTS, page_at
from modules.ui.menu import run_menu
from modules.ui.render import RenderGame
from modules.ui.render import _draw_score_name
from modules.ui.opening.setup import (BACK_RECT, COLOR_DROPDOWN_RECT,
                              GAME_MODE_DROPDOWN_RECT,
                              MATCH_NAME_RECT, MATCH_RANDOM_RECT,
                              MENU_START_RECT, BACKGROUND, _draw,
                              MODEL_CONFIG_RECT,
                              OPPONENT_DROPDOWN_RECT, SETTING_DROPDOWN_RECT,
                              SETTINGS_DEPTH_RECT,
                              OpeningSelection, SKILL_RECTS,
                              choose_human_opening, choose_match_opening,
                              match_control_rects, name_rect, random_rect,
                              slot_rects)


def dropdown_clicks(rect, row, visible):
  field = py.Rect(rect)
  item = py.Rect(field.left, field.top - (visible - row) * ROW_HEIGHT,
                 field.width, ROW_HEIGHT)
  return [py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=field.center),
          py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=item.center)]


class MenuTests(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self._settings_path = Path(temp.name) / 'user_settings.json'
    self._profile_path = Path(temp.name) / 'user_profile.json'
    for target, value in (
      ('modules.ui.preferences.SETTINGS_PATH', self._settings_path),
      ('modules.ui.preferences.PROFILE_PATH', self._profile_path),
    ):
      patcher = patch(target, value)
      patcher.start()
      self.addCleanup(patcher.stop)

  def test_turn_notification_stays_inside_top_strip(self):
    py.init()
    surface = py.Surface((750, 890))
    untouched = (7, 8, 9)
    surface.fill(untouched)
    game = RenderGame(Player('classic', 'Yellow', 'yellow'),
                      Player('classic', 'Blue', 'blue'))
    game.drawText(surface, 'Turn 1 · Yellow')
    self.assertEqual(surface.get_at((10, 8))[:3], untouched)
    surface.set_colorkey(untouched)
    ink = surface.get_bounding_rect()
    self.assertGreater(ink.width, 0)
    self.assertLessEqual(ink.right, WIDTH - 10)
    self.assertEqual(surface.get_at((WIDTH, 37))[:3], untouched)

  def test_match_controls_move_down_without_covering_either_formation(self):
    self.assertEqual(MATCH_NAME_RECT.top, 164)
    self.assertEqual(MATCH_RANDOM_RECT.top, 210)
    self.assertEqual(py.Rect(COLOR_DROPDOWN_RECT).top, 210)
    self.assertEqual(MATCH_NAME_RECT.left,
                     py.Rect(COLOR_DROPDOWN_RECT).left)
    self.assertGreater(MATCH_NAME_RECT.left, 500)
    self.assertLessEqual(MATCH_NAME_RECT.right, 712)
    for color, random_top in (('yellow', 210), ('blue', 348)):
      cards = tuple(py.Rect(card) for card in slot_rects(color))
      name, random_button, dropdown = match_control_rects(color)
      self.assertEqual(random_button.top, random_top)
      self.assertEqual(dropdown.top, random_top)
      self.assertEqual(name.bottom + 6, dropdown.top)
      if color == 'blue':
        self.assertGreater(name.top - 10,
                           max(card.bottom + 20 for card in cards
                               if card.top == 174))
      for rect in (name, random_button, dropdown):
        self.assertTrue(all(not rect.colliderect(card) for card in cards))

  def test_opening_labels_and_setup_button_follow_selection(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    player = Player('classic', 'Yellow', 'yellow')
    selection = OpeningSelection('classic')
    mode = Dropdown(GAME_MODE_DROPDOWN_RECT, [('classic', 'Classic')], 'classic')
    opponent = Dropdown(OPPONENT_DROPDOWN_RECT,
                        [('recursion', 'Recursion')], 'recursion')
    setting = Dropdown(SETTING_DROPDOWN_RECT, [(4, 'Depth 4')], 4)
    color = Dropdown(COLOR_DROPDOWN_RECT, [('random', 'Random')], 'random')
    with patch('modules.ui.opening.setup._label') as label, \
         patch('modules.ui.opening.setup._skill_icon',
               return_value=py.Surface((48, 48))), \
         patch('modules.ui.opening.setup.present'):
      _draw(screen, player, selection, mode_menu=mode,
            opponent_menu=opponent, setting_menu=setting, color_menu=color)
      calls = label.call_args_list
      self.assertIn('INCOMPLETE SETUP', [call.args[1] for call in calls])
      self.assertTrue(any(call.args[1] == 'Color' and
                          call.kwargs.get('align') == 'right' and
                          call.args[2] == (color.rect.left - 10,
                                           color.rect.centery)
                          for call in calls))
      self.assertTrue(any(call.args[1] == 'GAME MODE' and
                          call.kwargs.get('align') is None and
                          call.args[2] == (mode.rect.centerx, 637)
                          for call in calls))
      self.assertTrue(any(call.args[1] == 'OPPONENT' and
                          call.kwargs.get('align') is None and
                          call.args[2] == (opponent.rect.centerx, 710)
                          for call in calls))
      self.assertTrue(any(call.args[1] == 'SEARCH DEPTH' and
                          call.kwargs.get('align') is None and
                          call.args[2] == (setting.rect.centerx, 710)
                          for call in calls))
      label.reset_mock()
      selection.randomize_pieces()
      _draw(screen, player, selection, mode_menu=mode,
            opponent_menu=opponent, setting_menu=setting, color_menu=color)
      self.assertIn('START GAME',
                    [call.args[1] for call in label.call_args_list])
      label.reset_mock()
      _draw(screen, player, selection, random_side=True)
      self.assertIn('FINISH SETUP',
                    [call.args[1] for call in label.call_args_list])
      label.reset_mock()
      selection.pieces[0] = None
      _draw(screen, player, selection, random_side=True)
      self.assertIn('INCOMPLETE SETUP',
                    [call.args[1] for call in label.call_args_list])

  def test_second_player_back_returns_to_main_menu(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    opponent = Player('classic', 'Blue', 'blue')
    with patch('pygame.event.get', return_value=[
        py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=BACK_RECT.center)]):
      self.assertIsNone(choose_human_opening(screen, opponent))

    choices = iter((('llllvvvv', CLASSIC.available_skills,
                     'human', None, CLASSIC, 'yellow'), SystemExit))
    with patch('modules.ui.menu.choose_match_opening', side_effect=choices) as choose, \
         patch('modules.ui.menu.choose_human_opening', return_value=None), \
         patch('modules.ui.menu.wait_for_player'), \
         patch('modules.ui.menu.Main') as game:
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(choose.call_count, 2)
    game.assert_not_called()

  def test_direct_setup_back_exits_before_creating_game(self):
    with patch('modules.ui.main.wait_for_player'), \
         patch('modules.ui.main.choose_human_opening', return_value=None):
      game = Main(Player('classic', 'Yellow', 'yellow'),
                  Player('classic', 'Blue', 'blue'), setup=True)
    self.assertEqual(game.Gback(), 'menu')

  def test_named_ai_opponents_fit_score_panels(self):
    py.init()
    surface = py.Surface((750, 890), py.SRCALPHA)
    for language, expected in (('en', {'random': 'Okabe',
                                       'recursion': 'Daru'}),
                               ('cht', {'random': '鳳凰院凶真',
                                        'recursion': '超級嗨客'})):
      for kind, name in expected.items():
        with self.subTest(language=language, kind=kind):
          surface.fill((0, 0, 0, 0))
          opponent = make_opponent('classic', kind, depth=1,
                                   language=language)
          self.assertEqual(opponent.name, name)
          drawn = _draw_score_name(surface, opponent.name, 450, 852, 160)
          self.assertLessEqual(drawn.right, 610)
          self.assertLessEqual(drawn.bottom, 890)
          ink = surface.subsurface((450, 817, 160, 70)).get_bounding_rect()
          self.assertLessEqual(abs(817 + ink.centery - 852), 1)

  def test_opponent_names_follow_ui_language(self):
    from modules.ui.model_labels import opponent_label
    self.assertEqual(opponent_label('en', 'random'), 'Random (Okabe)')
    self.assertEqual(opponent_label('en', 'recursion'), 'Recursion (Daru)')
    self.assertEqual(opponent_label('en', 'model'), 'Trained PPO (Faris)')
    self.assertEqual(opponent_label('en', 'model', model_name='latest.zip'),
                     'latest.zip (Faris)')
    self.assertEqual(opponent_label('cht', 'random'), '隨機 (鳳凰院凶真)')
    self.assertEqual(opponent_label('cht', 'recursion'), '遞迴搜尋 (超級嗨客)')
    self.assertEqual(opponent_label('chs', 'model'), '已训练 PPO (菲利斯喵喵)')
    self.assertEqual(opponent_label('en', 'human'), 'Human')

  def test_name_field_updates_each_human_player(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    for color, name in (('yellow', 'Okabe'), ('blue', 'Daru')):
      with self.subTest(color=color):
        player = Player('classic', color.title(), color)
        clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                 pos=(MATCH_NAME_RECT.center if color == 'yellow'
                                      else name_rect(color).center)),
                  py.event.Event(py.TEXTINPUT, text=name),
                  py.event.Event(py.KEYDOWN, key=py.K_RETURN),
                  py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                 pos=(MATCH_RANDOM_RECT.center if color == 'yellow'
                                      else random_rect(color).center)),
                  py.event.Event(py.KEYDOWN, key=py.K_RETURN)]
        with patch('pygame.event.get', return_value=clicks):
          result = (choose_match_opening(screen, player)
                    if color == 'yellow' else
                    choose_human_opening(screen, player))
        self.assertEqual(player.name, name)
        self.assertEqual(result[0].count('l'), 4)
        self.assertEqual(result[0].count('v'), 4)

  def test_name_field_replaces_and_bounds_text(self):
    py.init()
    state = OpeningSelection('classic', initial_name='Yellow')
    state.focus_name(True)
    state.type_name('VeryLongPlayerName')
    self.assertEqual(state.name, 'VeryLongPl')
    state.backspace_name()
    state.type_name('y')
    self.assertEqual(state.name, 'VeryLongPy')
    state.focus_name(False)
    state.type_name('x')
    self.assertEqual(state.name, 'VeryLongPy')
    state.focus_name(True)
    state.type_name('鳳凰院凶真超級嗨客一二')
    self.assertEqual(state.name, '鳳凰院凶真超級嗨客一')
    state.focus_name(False)

    # Even a 10-character CJK name shrinks cleanly to stay clear of score info.
    surface = py.Surface((750, 890))
    left_rect = _draw_score_name(surface, state.name, 20, 851, 162)
    right_rect = _draw_score_name(surface, state.name, 450, 851, 152)
    self.assertLessEqual(left_rect.right, 184)
    self.assertLessEqual(right_rect.right, 604)

  def test_menu_passes_names_to_game_and_remembers_yellow_after_q(self):
    seen = []

    def choose(screen, player, *args, **kwargs):
      seen.append(player.name)
      if len(seen) > 1:
        raise SystemExit
      player.name = 'Okabe'
      return ('llllvvvv', CLASSIC.available_skills,
              'human', None, CLASSIC, 'yellow')

    def choose_blue(screen, player, *args, **kwargs):
      player.name = 'Daru'
      return 'llllvvvv', CLASSIC.available_skills

    with patch('modules.ui.menu.choose_match_opening', side_effect=choose), \
         patch('modules.ui.menu.choose_human_opening', side_effect=choose_blue), \
         patch('modules.ui.menu.wait_for_player'), \
         patch('modules.ui.menu.available_models', return_value=()), \
         patch('modules.ui.menu.Main') as game:
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(seen, ['Yellow', 'Okabe'])
    self.assertEqual(game.call_args.args[0].name, 'Okabe')
    self.assertEqual(game.call_args.args[1].name, 'Daru')

  def test_random_formation_button_for_both_players(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    skills = ('lb', 'fw', 'sb', 'za', '404')
    modern = OpeningSelection('modern', skills)
    with patch('modules.ui.opening.setup.random.sample', return_value=(0, 2, 4, 6)):
      modern.randomize_pieces()
    self.assertEqual(modern.result(), ('lvlvlvlv', skills))
    for color in ('yellow', 'blue'):
      with self.subTest(color=color):
        button = random_rect(color)
        field = name_rect(color)
        self.assertEqual(field.top, button.top)
        self.assertFalse(field.colliderect(button))
        b_card = py.Rect(slot_rects(color)[1])
        if color == 'yellow':
          self.assertEqual(button.top, 167)
          self.assertLess(button.bottom, b_card.top)
        else:
          self.assertEqual(button.bottom, 356)
          self.assertGreater(button.top, b_card.bottom)
        self.assertFalse(any(button.colliderect(py.Rect(card))
                             for card in slot_rects(color)))
        clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                 pos=(MATCH_RANDOM_RECT.center if color == 'yellow'
                                      else button.center)),
                  py.event.Event(py.KEYDOWN, key=py.K_RETURN)]
        with patch('modules.ui.opening.setup.random.sample',
                   return_value=(0, 2, 4, 6)), \
             patch('pygame.event.get', return_value=clicks):
          player = Player('classic', color.title(), color)
          result = (choose_match_opening(screen, player)
                    if color == 'yellow' else
                    choose_human_opening(screen, player))
        self.assertEqual(result[0], 'lvlvlvlv')

  def test_q_returns_from_active_or_finished_match(self):
    for finished in (False, True):
      game = Main(Player('classic', 'Human', 'yellow'),
                  Player('classic', 'Other', 'blue'), view='yellow')
      game.game.gameOver = finished
      with patch('pygame.event.get', return_value=[
          py.event.Event(py.KEYDOWN, key=py.K_q)]):
        self.assertEqual(game.Gback(), 'menu')

  def test_opening_and_opponent_are_selected_on_same_screen(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    for rect in SKILL_RECTS[:5]:
      clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                    pos=py.Rect(rect).center))
    clicks += dropdown_clicks(OPPONENT_DROPDOWN_RECT, 1, 3)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion'))
    self.assertEqual(result, ('llllvvvv',
                              ('lb', 'fw', 'vc', '404', 'rv'),
                              'random', None, MODERN, 'yellow'))

  def test_bottom_tabs_show_empty_guide_and_preserve_opening(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    self.assertEqual(page_at(PAGE_RECTS['guide'].center), 'guide')
    self.assertEqual(page_at(PAGE_RECTS['play'].center), 'play')
    self.assertLess(py.Rect(MENU_START_RECT).bottom,
                    PAGE_RECTS['play'].top)
    _draw(screen, Player('classic', 'Yellow', 'yellow'),
          OpeningSelection('classic'), opponent_menu=object(), page='guide')
    self.assertEqual(screen.get_at((375, 450))[:3], BACKGROUND)

    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=py.Rect(rect).center)
              for rect in slot_rects('yellow')]
    clicks.extend((py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=PAGE_RECTS['guide'].center),
                   py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=py.Rect(slot_rects('yellow')[0]).center),
                   py.event.Event(py.KEYDOWN, key=py.K_RETURN),
                   py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=PAGE_RECTS['play'].center),
                   py.event.Event(py.KEYDOWN, key=py.K_RETURN)))
    with patch('pygame.event.get', side_effect=[clicks, [py.event.Event(py.QUIT)]]):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'))
    self.assertEqual(result[0], 'llllvvvv')

  def test_color_dropdown_selects_blue_with_blue_starting_squares(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    color = Dropdown(COLOR_DROPDOWN_RECT,
                     (('yellow', 'Yellow'), ('blue', 'Blue'),
                      ('random', 'Random')), 'yellow', open_down=True)
    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=color.rect.center),
              py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=color._row_rect(1).center)]
    clicks.extend(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                 pos=py.Rect(rect).center)
                  for rect in slot_rects('blue'))
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'))
    self.assertEqual(result, ('llllvvvv', CLASSIC.available_skills,
                              'recursion', 4, CLASSIC, 'blue'))

  def test_name_and_random_controls_follow_blue_color_selection(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    player = Player('classic', 'Yellow', 'yellow')
    color = Dropdown(COLOR_DROPDOWN_RECT,
                     (('yellow', 'Yellow'), ('blue', 'Blue'),
                      ('random', 'Random')), 'yellow', open_down=True)
    blue_name, blue_random, _ = match_control_rects('blue')
    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=color.rect.center),
              py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=color._row_rect(1).center),
              py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=blue_name.center),
              py.event.Event(py.TEXTINPUT, text='Daru'),
              py.event.Event(py.KEYDOWN, key=py.K_RETURN),
              py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=blue_random.center),
              py.event.Event(py.KEYDOWN, key=py.K_RETURN)]
    with patch('modules.ui.opening.setup.random.sample', return_value=(0, 2, 4, 6)), \
         patch('pygame.event.get', side_effect=[clicks, [py.event.Event(py.QUIT)]]):
      result = choose_match_opening(screen, player)
    self.assertEqual(player.name, 'Daru')
    self.assertEqual(result[0], 'lvlvlvlv')
    self.assertEqual(result[-1], 'blue')

  def test_blue_or_random_color_places_human_on_selected_side(self):
    for choice in ('blue', 'random'):
      with self.subTest(choice=choice), \
          patch('modules.ui.menu.choose_match_opening', side_effect=[
            ('llllvvvv', CLASSIC.available_skills, 'random', None,
             CLASSIC, choice), SystemExit]), \
          patch('modules.ui.menu.random.choice',
                side_effect=lambda values: ('blue' if tuple(values) ==
                                             ('yellow', 'blue') else values[0])) as pick, \
          patch('modules.ui.menu.Main') as game:
        game.return_value.Gback.return_value = 'menu'
        with self.assertRaises(SystemExit):
          run_menu('classic')
        yellow, blue = game.call_args.args[:2]
        self.assertFalse(yellow.isHuman)
        self.assertTrue(blue.isHuman)
        self.assertEqual(game.call_args.kwargs['view'], 'blue')
        self.assertEqual(blue.pieceInit, 'llllvvvv')
        self.assertGreaterEqual(pick.call_count, 1 if choice == 'random' else 0)

  def test_random_pvp_draws_both_openings_before_assigning_colors(self):
    chosen = []

    def choose_first(screen, player, *args, **kwargs):
      if chosen:
        raise SystemExit
      player.name = 'Okabe'
      return ('llllvvvv', CLASSIC.available_skills,
              'human', None, CLASSIC, 'random')

    def choose_second(screen, player, *args, **kwargs):
      self.assertEqual(player.name, 'Player2')
      self.assertTrue(kwargs['random_side'])
      chosen.append('second opening complete')
      player.name = 'Daru'
      return 'vvvvllll', CLASSIC.available_skills

    def pick_side(colors):
      self.assertEqual(chosen, ['second opening complete'])
      self.assertEqual(tuple(colors), ('yellow', 'blue'))
      return 'blue'

    with patch('modules.ui.menu.choose_match_opening', side_effect=choose_first), \
         patch('modules.ui.menu.choose_human_opening', side_effect=choose_second), \
         patch('modules.ui.menu.random.choice', side_effect=pick_side) as pick, \
         patch('modules.ui.menu.wait_for_player') as handoff, \
         patch('modules.ui.menu.available_models', return_value=()), \
         patch('modules.ui.menu.Main') as game:
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')

    self.assertEqual(pick.call_count, 1)
    handoff.assert_called_once()
    yellow, blue = game.call_args.args[:2]
    self.assertEqual((yellow.name, yellow.pieceInit), ('Daru', 'vvvvllll'))
    self.assertEqual((blue.name, blue.pieceInit), ('Okabe', 'llllvvvv'))
    self.assertEqual(game.call_args.kwargs['view'], 'blue')

  def test_random_pvp_second_setup_shows_random_and_accepts_name(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    player = Player('classic', 'Player2', 'blue')
    name, random_button, side = match_control_rects('blue')
    selection = OpeningSelection('classic', initial_name=player.name)
    labels = []
    with patch('modules.ui.opening.setup._label',
               side_effect=lambda surface, text, *args, **kwargs:
               labels.append(text)), \
         patch('modules.ui.opening.setup.present'):
      _draw(screen, player, selection, random_side=True)
    self.assertIn('Player2  ·  RANDOM  ·  CLASSIC', labels)
    self.assertIn('Random', labels)
    self.assertEqual(name.bottom + 6, side.top)

    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=name.center),
              py.event.Event(py.TEXTINPUT, text='Daru'),
              py.event.Event(py.KEYDOWN, key=py.K_RETURN),
              py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=random_button.center),
              py.event.Event(py.KEYDOWN, key=py.K_RETURN)]
    with patch('pygame.event.get', return_value=clicks):
      opening = choose_human_opening(screen, player, random_side=True)
    self.assertEqual(player.name, 'Daru')
    self.assertEqual(opening[0].count('l'), 4)
    self.assertEqual(opening[0].count('v'), 4)

  def test_mode_switch_preserves_formation_and_previous_skill_choice(self):
    selection = OpeningSelection('modern')
    for index in range(8):
      selection.click_piece(index)
    for name in ('lb', 'fw', 'sb', 'za', '404'):
      selection.click_skill(name)
    selection.choose_ruleset('classic')
    self.assertEqual(selection.result(),
                     ('llllvvvv', ('lb', 'fw', 'vc', '404')))
    selection.choose_ruleset('modern')
    self.assertEqual(selection.result(),
                     ('llllvvvv', ('lb', 'fw', 'sb', 'za', '404')))

  def test_game_mode_dropdown_changes_the_rules_returned_by_menu(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(GAME_MODE_DROPDOWN_RECT, 0, 2)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('modern', 'Yellow', 'yellow'))
    self.assertEqual(result, ('llllvvvv', ('lb', 'fw', 'vc', '404'),
                              'recursion', 4, CLASSIC, 'yellow'))

  def test_settings_model_selector_keeps_play_opponent(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    selector = py.Rect(MODEL_CONFIG_RECT)
    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=py.Rect(rect).center)
              for rect in slot_rects('yellow')]
    clicks.extend((
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['settings'].center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=selector.center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=(selector.centerx, selector.bottom + ROW_HEIGHT // 2)),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['play'].center),
      py.event.Event(py.KEYDOWN, key=py.K_RETURN)))
    with patch('pygame.event.get', return_value=clicks), \
         patch('modules.ui.opening.setup.save_settings') as save:
      result = choose_match_opening(
        screen, Player('classic', 'Player', 'yellow'),
        opponents=('random', 'recursion'))
    self.assertEqual(result[2], 'recursion')
    self.assertEqual(save.call_args.args[0].model_config_kind, 'random')

  def test_skill_cards_use_match_artwork(self):
    from modules.ui.opening import setup
    from modules.ui.skill_art import skill_art_path
    py.init()
    py.display.set_mode((750, 960))
    self.assertEqual(skill_art_path('yellow', 'lb'),
                     Path('assets/images/yellow_lb.png'))
    self.assertEqual(skill_art_path('yellow', 'rv'),
                     Path('assets/reference_apk/Grandomverification.png'))
    self.assertEqual(setup.SKILL_ICON_SIZE, (48, 48))
    for name in ('lb', 'fw', 'vc', '404', 'rv', 'za', 'sb'):
      self.assertEqual(setup._skill_icon(name, 'yellow').get_size(),
                       setup.SKILL_ICON_SIZE)

  def test_recursion_depth_is_selected_in_second_dropdown(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(SETTING_DROPDOWN_RECT, 5, 8)
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'), initial_depth=4)
    self.assertEqual(result[2:], ('recursion', 6, CLASSIC, 'yellow'))

  def test_model_dropdown_scrolls_to_available_files(self):
    py.init()
    screen = py.display.set_mode((750, 960))
    clicks = []
    for index, rect in enumerate(slot_rects('yellow')):
      event = py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                            pos=py.Rect(rect).center)
      clicks.append(event)
    clicks += dropdown_clicks(OPPONENT_DROPDOWN_RECT, 3, 4)
    clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=py.Rect(SETTING_DROPDOWN_RECT).center))
    clicks.append(py.event.Event(py.MOUSEWHEEL, y=-2))
    model_row = py.Rect(SETTING_DROPDOWN_RECT)
    clicks.append(py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                  pos=(model_row.centerx,
                                       model_row.top - ROW_HEIGHT // 2)))
    clicks.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    models = tuple(Path(f'model_{index}.zip') for index in range(7))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'),
        opponents=('human', 'random', 'recursion', 'model'),
        model_paths=models)
    self.assertEqual(result[2:], ('model', models[6], CLASSIC, 'yellow'))

  def test_empty_setting_field_stays_closed(self):
    menu = Dropdown(SETTING_DROPDOWN_RECT)
    self.assertTrue(menu.click(py.Rect(SETTING_DROPDOWN_RECT).center))
    self.assertFalse(menu.open)
    self.assertIsNone(menu.selected)

  def test_return_to_menu_can_choose_a_new_opponent(self):
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'random', None, CLASSIC, 'yellow'),
        ('vvvvllll', ('lb', 'fw', 'vc', '404'), 'human', None, CLASSIC, 'yellow'),
        SystemExit]), patch('modules.ui.menu.Main') as game, \
        patch('modules.ui.menu.wait_for_player'), \
        patch('modules.ui.menu.choose_human_opening',
              return_value=('llllvvvv', ('lb', 'fw', 'vc', '404'))):
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(game.call_count, 2)
    self.assertFalse(game.call_args_list[0].args[1].isHuman)
    self.assertTrue(game.call_args_list[1].args[1].isHuman)

  def test_selected_depth_reaches_recursion_and_is_kept_after_q(self):
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'recursion', 6, CLASSIC, 'yellow'),
        ('llllvvvv', ('lb', 'fw', 'vc', '404'), 'recursion', 6, CLASSIC, 'yellow'),
        SystemExit]) as choose, \
        patch('modules.ui.menu.make_opponent') as opponent, \
        patch('modules.ui.menu.Main') as game:
      opponent.return_value.isHuman = False
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual([call.kwargs['depth'] for call in opponent.call_args_list],
                     [6, 6])
    self.assertEqual(choose.call_args_list[1].kwargs['initial_depth'], 6)

  def test_switched_mode_reaches_both_players_and_survives_q(self):
    modern_skills = ('lb', 'fw', 'sb', 'za', '404')
    with patch('modules.ui.menu.choose_match_opening', side_effect=[
        ('llllvvvv', CLASSIC.available_skills, 'random', None, CLASSIC, 'yellow'),
        ('llllvvvv', CLASSIC.available_skills, 'random', None, CLASSIC, 'yellow'),
        SystemExit]) as choose, \
        patch('modules.ui.menu.Main') as game:
      game.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('modern', selected_skills=modern_skills)
    for call in game.call_args_list:
      self.assertEqual(call.args[0].ruleset, CLASSIC)
      self.assertEqual(call.args[1].ruleset, CLASSIC)
    self.assertEqual(choose.call_args_list[1].args[1].ruleset, CLASSIC)
    self.assertIsNone(choose.call_args_list[1].kwargs['initial_skills'])

  def test_settings_depth_becomes_default_for_play_page_and_next_launch(self):
    py.init()
    screen = py.display.set_mode((750, 890))
    depth_field = py.Rect(SETTINGS_DEPTH_RECT)
    clicks = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                             pos=py.Rect(rect).center)
              for rect in slot_rects('yellow')]
    clicks.extend((
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['settings'].center),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1, pos=depth_field.center),
      py.event.Event(py.MOUSEWHEEL, y=1),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=(depth_field.centerx,
                          depth_field.bottom + ROW_HEIGHT // 2)),
      py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                     pos=PAGE_RECTS['play'].center),
      py.event.Event(py.KEYDOWN, key=py.K_RETURN)))
    with patch('pygame.event.get', return_value=clicks):
      result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'))
    self.assertEqual(result[2:4], ('recursion', 3))

    # Next launch should automatically read saved depth 3 for the main menu.
    with patch('modules.ui.menu.choose_match_opening',
               side_effect=SystemExit) as choose:
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(choose.call_args.kwargs['initial_depth'], 3)

    # A temporary depth override on the Play page must not overwrite the
    # default saved from the Settings page.
    play_override = [py.event.Event(py.MOUSEBUTTONDOWN, button=1,
                                    pos=py.Rect(rect).center)
                     for rect in slot_rects('yellow')]
    play_override += dropdown_clicks(SETTING_DROPDOWN_RECT, 5, 8)
    play_override.append(py.event.Event(py.KEYDOWN, key=py.K_RETURN))
    with patch('pygame.event.get', return_value=play_override):
      override_result = choose_match_opening(
        screen, Player('classic', 'Yellow', 'yellow'))
    self.assertEqual(override_result[2:4], ('recursion', 6))
    with patch('modules.ui.menu.choose_match_opening',
               side_effect=SystemExit) as next_choose:
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(next_choose.call_args.kwargs['initial_depth'], 3)

  def test_settings_depth_survives_returning_from_non_recursion_match(self):
    seen_depths = []

    def opening(screen, player, *args, **kwargs):
      seen_depths.append(kwargs['initial_depth'])
      if len(seen_depths) == 2:
        raise SystemExit
      kwargs['settings'].recursion_depth = 3
      return ('llllvvvv', CLASSIC.available_skills,
              'random', None, CLASSIC, 'yellow')

    with patch('modules.ui.menu.choose_match_opening', side_effect=opening), \
         patch('modules.ui.menu.Main') as battle:
      battle.return_value.Gback.return_value = 'menu'
      with self.assertRaises(SystemExit):
        run_menu('classic')
    self.assertEqual(seen_depths, [4, 3])


if __name__ == '__main__':
  unittest.main()

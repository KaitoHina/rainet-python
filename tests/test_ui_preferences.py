"""Persisted UI preferences survive a new process and reject bad data."""

import json
import tempfile
import unittest
from pathlib import Path

from modules.ui.i18n import UISettings
from modules.ui.preferences import (
  PROFILE_PATH,
  SETTINGS_PATH,
  USER_DATA_DIR,
  UserProfile,
  load_profile,
  load_settings,
  save_profile,
  save_settings,
)


class PreferenceTests(unittest.TestCase):
  def test_json_files_share_one_user_data_folder(self):
    self.assertEqual(SETTINGS_PATH.parent, USER_DATA_DIR)
    self.assertEqual(PROFILE_PATH.parent, USER_DATA_DIR)
    self.assertEqual(SETTINGS_PATH.name, 'user_settings.json')
    self.assertEqual(PROFILE_PATH.name, 'user_profile.json')

  def test_saved_model_settings_load_next_time(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / 'settings.json'
      original = UISettings('cht', 'reply', 6, 'random')
      save_settings(original, path)
      restored = load_settings(path)
      self.assertEqual(restored, original)
      self.assertEqual(json.loads(path.read_text())['model_config_kind'],
                       'random')

  def test_saved_profile_name_loads_and_sanitizes_bad_data(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / 'user_profile.json'
      save_profile(UserProfile(name='  Okabe  '), path)
      self.assertEqual(load_profile(path), UserProfile(name='Okabe'))

      path.write_text('{broken', encoding='utf-8')
      self.assertEqual(load_profile(path), UserProfile(name=''))
      path.write_text(json.dumps({'name': 'TooLongName123'}), encoding='utf-8')
      self.assertEqual(load_profile(path), UserProfile(name='TooLongNam'))
      path.write_text(json.dumps({'name': 123}), encoding='utf-8')
      self.assertEqual(load_profile(path), UserProfile(name=''))

  def test_invalid_file_uses_safe_defaults(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / 'settings.json'
      path.write_text('{broken', encoding='utf-8')
      self.assertEqual(load_settings(path), UISettings())
      path.write_text(json.dumps({
        'language': 'cht', 'skill_scope': 'invalid',
        'recursion_depth': True, 'model_config_kind': 'human',
      }), encoding='utf-8')
      self.assertEqual(load_settings(path), UISettings(language='cht'))

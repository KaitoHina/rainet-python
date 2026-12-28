"""Persisted UI preferences survive a new process and reject bad data."""

import json
import tempfile
import unittest
from pathlib import Path

from modules.ui.i18n import UISettings
from modules.ui.preferences import load_settings, save_settings


class PreferenceTests(unittest.TestCase):
  def test_saved_model_settings_load_next_time(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / 'settings.json'
      original = UISettings('cht', 'reply', 6, 'random')
      save_settings(original, path)
      restored = load_settings(path)
      self.assertEqual(restored, original)
      self.assertEqual(json.loads(path.read_text())['model_config_kind'],
                       'random')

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

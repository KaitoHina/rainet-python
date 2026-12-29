"""Persist menu settings separately from the selected match opponent."""

import json
from pathlib import Path

from .i18n import UISettings


SETTINGS_PATH = Path(__file__).resolve().parents[2] / 'user_settings.json'


def load_settings(path=None):
  settings = UISettings()
  source = SETTINGS_PATH if path is None else Path(path)
  try:
    data = json.loads(source.read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return settings
  if not isinstance(data, dict):
    return settings
  if data.get('language') in ('en', 'cht', 'chs'):
    settings.language = data['language']
  if data.get('skill_scope') in ('all', 'reply'):
    settings.skill_scope = data['skill_scope']
  depth = data.get('recursion_depth')
  if type(depth) is int and 1 <= depth <= 8:
    settings.recursion_depth = depth
  if data.get('model_config_kind') in ('random', 'recursion', 'model'):
    settings.model_config_kind = data['model_config_kind']
  return settings


def save_settings(settings, path=None):
  destination = SETTINGS_PATH if path is None else Path(path)
  destination.parent.mkdir(parents=True, exist_ok=True)
  temporary = destination.with_name(destination.name + '.tmp')
  data = {
    'language': settings.language,
    'skill_scope': settings.skill_scope,
    'recursion_depth': settings.recursion_depth,
    'model_config_kind': settings.model_config_kind,
  }
  temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n',
                       encoding='utf-8')
  temporary.replace(destination)

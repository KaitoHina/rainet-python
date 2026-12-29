"""Persist menu settings and player profile in one ``user_data/`` folder."""

from dataclasses import dataclass
import json
from pathlib import Path

from .i18n import LANGUAGE_OPTIONS, UISettings


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
USER_DATA_DIR = _PROJECT_ROOT / 'user_data'
_DEFAULT_SETTINGS_PATH = USER_DATA_DIR / 'user_settings.json'
_LEGACY_SETTINGS_PATH = _PROJECT_ROOT / 'user_settings.json'
SETTINGS_PATH = _DEFAULT_SETTINGS_PATH
PROFILE_PATH = USER_DATA_DIR / 'user_profile.json'
MAX_PROFILE_NAME_LENGTH = 10


@dataclass
class UserProfile:
  name: str = ''


def _clean_profile_name(value) -> str:
  if not isinstance(value, str):
    return ''
  cleaned = ''.join(char for char in value.strip() if char.isprintable())
  return cleaned[:MAX_PROFILE_NAME_LENGTH]


def load_settings(path=None):
  settings = UISettings()
  source = SETTINGS_PATH if path is None else Path(path)
  if (path is None and source == _DEFAULT_SETTINGS_PATH and
      not source.exists() and _LEGACY_SETTINGS_PATH.exists()):
    source = _LEGACY_SETTINGS_PATH
  try:
    data = json.loads(source.read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return settings
  if not isinstance(data, dict):
    return settings
  if data.get('language') in dict(LANGUAGE_OPTIONS):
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


def load_profile(path=None) -> UserProfile:
  profile = UserProfile()
  source = PROFILE_PATH if path is None else Path(path)
  try:
    data = json.loads(source.read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return profile
  if not isinstance(data, dict):
    return profile
  profile.name = _clean_profile_name(data.get('name', ''))
  return profile


def save_profile(profile: UserProfile, path=None):
  destination = PROFILE_PATH if path is None else Path(path)
  destination.parent.mkdir(parents=True, exist_ok=True)
  temporary = destination.with_name(destination.name + '.tmp')
  data = {
    'name': _clean_profile_name(profile.name),
  }
  temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n',
                       encoding='utf-8')
  temporary.replace(destination)

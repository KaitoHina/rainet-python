"""Shared loader for the editable UI translation data in ``assets/i18n``."""

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TRANSLATIONS_DIR = PROJECT_ROOT / 'assets' / 'i18n'


def load_translations(path=None):
  """Read each language file into the existing translation tables."""
  folder = TRANSLATIONS_DIR if path is None else Path(path)
  translations = {}
  sections = ('strings', 'templates', 'opponent_names')
  for language in ('en', 'cht', 'chs'):
    try:
      data = json.loads((folder / f'{language}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
      continue
    if not isinstance(data, dict):
      continue
    translations.setdefault('languages', {})[language] = data.get('name', language)
    for section in sections:
      translations.setdefault(section, {})[language] = data.get(section, {})
  return translations

"""Shared loader for the editable UI translation data in ``assets/i18n``."""

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TRANSLATIONS_PATH = PROJECT_ROOT / 'assets' / 'i18n' / 'translations.json'


def load_translations(path=None):
  """Read the translation JSON; an unreadable file degrades to empty data."""
  source = TRANSLATIONS_PATH if path is None else Path(path)
  try:
    data = json.loads(source.read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return {}
  return data if isinstance(data, dict) else {}

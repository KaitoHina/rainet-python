"""Presentation strings and the language chosen for the current session."""

from dataclasses import dataclass
import re

from ..core.translations import load_translations


_TRANSLATIONS = load_translations()
LANGUAGE_OPTIONS = tuple(_TRANSLATIONS.get('languages', {}).items())
STRINGS = _TRANSLATIONS.get('strings', {})
TEMPLATES = _TRANSLATIONS.get('templates', {})


@dataclass
class UISettings:
  language: str = 'en'
  skill_scope: str = 'all'
  recursion_depth: int = 4
  model_config_kind: str = 'recursion'


def tr(language, text):
  """Translate a fixed UI label; preserve identifiers and player names."""
  return STRINGS.get(language, {}).get(text, text)


def format_template(language, key, **values):
  """Fill a message template from the translation JSON for the language."""
  templates = TEMPLATES.get(language, TEMPLATES.get('en', {}))
  template = templates.get(key)
  if template is None:
    return ''
  return template.format(**values)


def game_message(language, message):
  """Translate legacy core action notices only at the UI boundary."""
  if language == 'en' or not message:
    return message
  match = re.fullmatch(r'(.+?) Removed: fw at (\(\d+, \d+\))', message)
  if match:
    return format_template(language, 'removed_fw',
                           name=match[1], square=match[2])
  match = re.fullmatch(r'(.+?) (Moved|Used): (.+)', message)
  if match:
    name, verb, detail = match.groups()
    if verb == 'Used':
      detail = detail.replace(' in ', format_template(language, 'in'), 1)
    return format_template(language, 'moved_used', name=name,
                           verb=tr(language, verb), detail=detail)
  match = re.fullmatch(r'(.+?) wins(?: \((.+?) gave up\))?', message)
  if match:
    winner, resigned = match.groups()
    if resigned:
      return format_template(language, 'wins_gave_up', winner=winner,
                             wins=tr(language, 'wins'), resigned=resigned,
                             gave_up=tr(language, 'gave up'))
    return format_template(language, 'wins', winner=winner,
                           wins=tr(language, 'wins'))
  for suffix in (' Undo move', ' undo LB', ' undo FW', ' undo VC',
                 ' undo 404', ' undo RV', ' undo SB', ' undo ZA'):
    if message.endswith(suffix):
      return format_template(language, 'undo',
                             name=message[:-len(suffix)],
                             undo=tr(language, 'undo'),
                             code=suffix.split()[-1])
  match = re.fullmatch(r'(.+?) cancel to use (.+)', message)
  if match:
    return format_template(language, 'cancel', name=match[1],
                           cancel=tr(language, 'cancel to use'),
                           detail=match[2])
  match = re.fullmatch(r'(.+?) is thinking', message)
  if match:
    return format_template(language, 'thinking', name=match[1],
                           thinking=tr(language, 'Thinking'))
  return tr(language, message)

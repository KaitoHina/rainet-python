"""Display AI types with the same names used by their players."""

from ai.catalog import opponent_name
from .i18n import format_template, tr


OPPONENT_LABELS = {
  'human': 'Human', 'random': 'Random',
  'recursion': 'Recursion', 'model': 'Trained PPO',
}


def opponent_label(language, kind, *, model_name=None):
  label = model_name if model_name is not None else tr(language, OPPONENT_LABELS[kind])
  name = opponent_name(kind, language)
  if name is None:
    return label
  return format_template(language, 'opponent_label', label=label, name=name)

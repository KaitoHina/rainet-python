"""Compatibility imports for older clients; AI implementation lives in ai/."""

import importlib
import sys
from pathlib import Path

__path__.append(str(Path(__file__).resolve().parents[2] / 'ai'))
for _name in ('BattleArray', 'selection', 'opening', 'random_policy',
              'search_policy', 'randomAI', 'recursion'):
  _module = importlib.import_module(f'ai.{_name}')
  sys.modules[f'{__name__}.{_name}'] = _module
  globals()[_name] = _module

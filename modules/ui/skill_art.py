"""Shared artwork paths for skill cards in matches and opening setup."""

from pathlib import Path


MODERN_ART = {'za': 'zeroDayAttack', 'sb': 'sandbox',
              'rv': 'randomverification'}


def skill_art_path(color, skill):
  if skill in MODERN_ART:
    prefix = 'G' if color == 'yellow' else 'B'
    return Path('assets/reference_apk') / f'{prefix}{MODERN_ART[skill]}.png'
  return Path('assets/images') / f'{color}_{skill}.png'

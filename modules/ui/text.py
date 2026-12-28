"""Choose a UI font that can render Chinese player names."""

from functools import lru_cache

import pygame as py


@lru_cache(maxsize=1)
def _name_font_path():
  return (py.font.match_font(
    'arialunicode,notosanscjktc,notosanscjk,stheitimedium,'
    'microsoftjhenghei,wenquanyizenhei') or
    'assets/font/SoukouMincho.ttf')


def name_font(size):
  """Use a CJK-capable system font, falling back to the bundled font."""
  return py.font.Font(_name_font_path(), size)

import random
from pathlib import Path

battleArraies = Path(__file__).with_name('formations.txt').read_text(encoding='ascii').splitlines()


def random_formation(rng=None):
  """Choose one of the 70 legal four-Link, four-Virus openings."""
  return (rng if rng is not None else random).choice(battleArraies)

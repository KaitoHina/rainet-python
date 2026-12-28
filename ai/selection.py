import random


def choose_piece(pieces, virus_weight, link_weight):
  """Choose a piece while preserving the requested type weights."""
  if not pieces:
    raise ValueError('Cannot choose from an empty piece list')
  viruses = sum(piece.name == 'virus' for piece in pieces)
  links = sum(piece.name == 'link' for piece in pieces)
  if not viruses or not links:
    return random.choice(pieces)
  weights = [virus_weight / viruses if piece.name == 'virus' else link_weight / links
             for piece in pieces]
  return random.choices(pieces, weights=weights, k=1)[0]

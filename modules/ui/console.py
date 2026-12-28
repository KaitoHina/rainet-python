"""Text rendering helpers for debugging a live game."""


def print_board(game, color='yellow'):
  rows = (reversed(game.board.squares)
          if color in ('blue', 'god_blue') else game.board.squares)
  print(f'{color} view:')
  print('-------------------')
  for row in rows:
    print('|', end=' ')
    for square in row:
      piece = square.piece
      if square.boundary:
        print('#', end=' ')
      elif piece is None:
        print('-', end=' ')
      elif (color not in ('god', 'god_blue') and
            piece.color != ('blue' if color == 'blue' else color) and
            not piece.checked):
        print('?', end=' ')
      elif piece.color == 'yellow':
        print(piece.name[0].upper(), end=' ')
      else:
        print(piece.name[0], end=' ')
    print('|')
  print('-------------------')
  for player in (game.Yellow, game.Blue):
    pieces = [piece.name[0] for piece in player.serverStack]
    print(f'{player.color.capitalize()} Server:', pieces)
  print('-------------------')

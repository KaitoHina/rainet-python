from .base import Skill


class Skill404(Skill):
  def is_legal(self, game, target0, target1=None, swap=None):
    if (target1 is None or not self.valid_position(game, target0) or
        not self.valid_position(game, target1) or
        (swap is not None and type(swap) is not bool)):
      return False
    player = game.player
    board = game.board
    square0 = board.squares[target0[0]][target0[1]]
    square1 = board.squares[target1[0]][target1[1]]
    return (not self.used and target0 != target1 and
            square0.has_ally_piece(player.color) and
            square1.has_ally_piece(player.color) and
            not square0.piece.sb and not square1.piece.sb)

  def _apply(self, game, target0, target1=None, swap=None):
    board = game.board
    square0 = board.squares[target0[0]][target0[1]]
    square1 = board.squares[target1[0]][target1[1]]
    piece0, piece1 = square0.piece, square1.piece
    if piece0.lb:
      lb = target0
    elif piece1.lb:
      lb = target1
    else:
      lb = None
    self.log.append((target0, target1, piece0, piece1,
                     piece0.lb, piece1.lb, piece0.checked, piece1.checked,
                     piece0.rv_unlocked, piece1.rv_unlocked))

    piece0.lb = piece1.lb = False
    piece0.checked = piece1.checked = False
    piece0.rv_unlocked = piece1.rv_unlocked = False
    if swap:
      square0.piece, square1.piece = piece1, piece0
    if lb is not None:
      row, col = lb
      board.squares[row][col].piece.lb = True
    self.used = True

  def undo(self, game):
    game.message = game.player.name + ' undo 404'
    (target0, target1, piece0, piece1,
     lb0, lb1, checked0, checked1, unlocked0, unlocked1) = self.log.pop()
    piece0.lb, piece1.lb = lb0, lb1
    piece0.checked, piece1.checked = checked0, checked1
    piece0.rv_unlocked, piece1.rv_unlocked = unlocked0, unlocked1
    game.board.squares[target0[0]][target0[1]].piece = piece0
    game.board.squares[target1[0]][target1[1]].piece = piece1
    self.used = False

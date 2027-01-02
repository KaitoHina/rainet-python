"""Screen skill targets on the public search board before spending a ply."""

from functools import cached_property

from modules.core.const import EXITPOS
from modules.skills.firewall import FireWall
from modules.skills.rabbit_virus import RabbitTrap


class SkillTactics:
  """Facts shared by candidates at one search node. Never retain across turns."""

  # VC-to-SB preparation requires at least 3:1 posterior odds that the
  # enemy's LB piece is a Virus. A bare majority is too weak for a one-use VC.
  VC_SB_MAX_LINK_PROBABILITY = 0.25

  def __init__(self, policy, game, depth):
    self.policy = policy
    self.game = game
    self.board = game.board
    self.us, self.them = game.player, game.enemy
    self.turns = max(0, (depth - 1) // 2)
    self._trapped = {}
    self.ours, self.theirs = {}, {}
    for row in self.board.squares:
      for square in row:
        if square.piece is not None:
          side = self.ours if square.piece.color == self.us.color else self.theirs
          side[square.row, square.col] = square.piece

  def _ends(self, start):
    piece = self.board.squares[start[0]][start[1]].piece
    return {self.board._rabbit_redirect(move, piece).end
            for move in self.board.legal_moves_from(start)}

  @cached_property
  def attacks(self):
    return {start: self._ends(start) for start in self.theirs}

  @cached_property
  def threatened(self):
    return set().union(*self.attacks.values())

  @cached_property
  def captures(self):
    return set().union(*(self._ends(start) for start in self.ours))

  def useful(self, action):
    kind, pos = action[:2]
    if kind == '404':
      return self._shuffle(*action[1:])
    if kind == 'lb':
      return self._boost(pos)
    if kind == 'fw':
      return self._wall(pos)
    if kind == 'vc':
      return self._check(pos)
    if kind == 'sb':
      return self._sandbox(pos)
    if kind == 'rv':
      return self._trap(pos)
    return True

  def _boost(self, pos):
    piece = self.ours[pos]
    if piece.lb:
      # Releasing a revealed boost can prevent an immediate SB lock.
      return (piece.checked or not self._extra_moves(pos) or
              self._remove_last_virus_boost(piece))
    if piece.name == 'link' and self.policy._threatened(
        self.game, self.them.color, pos):
      return False
    return bool(self._extra_moves(pos))

  def _remove_last_virus_boost(self, piece):
    """Uninstall LB if it leaves the last Virus exposed to VC→SB."""
    if piece.name != 'virus':
      return False
    if self.game.ruleset.name != 'modern':
      return False
    if self.them.virus_eat + self.them.virus_enter < 3:
      return False
    counter = self.us.skills.get('404')
    if counter is not None and not counter.used:
      return False
    # The opponent's SB may not have been revealed yet.  Only uninstall when
    # it is still possible under the public skill posterior
    # (ai/skill_belief.py); if the revealed set rules SB out, keep LB.
    return self.policy._skill_available_probability(
      self.game, self.them, 'sb') > 0.0

  def _extra_moves(self, pos):
    piece = self.ours[pos]
    saved = piece.lb
    try:
      piece.lb = False
      normal = self._ends(pos)
      piece.lb = True
      return self._ends(pos) - normal
    finally:
      piece.lb = saved

  def _shuffle(self, first, second, swap):
    a, b = self.ours[first], self.ours[second]
    conceal = (self._urgent_conceal(first, a) or
               self._urgent_conceal(second, b))
    if not swap:
      return conceal
    if {a.name, b.name} != {'link', 'virus'}:
      # Same-kind swaps change nothing beyond the concealment already
      # represented by the no-swap action. Opponent identities stay masked.
      return False
    src, dst = (first, second) if a.name == 'link' else (second, first)
    if src not in self._trapped:
      self._trapped[src] = (self.policy._threatened(
        self.game, self.them.color, src) and not self._can_escape(src))
    rescue = self._trapped[src]
    # LB stays on the square. Reject distant pairs before the route search.
    if not (conceal or rescue or
            self.in_range(dst, self.ours[dst], self.turns)):
      return False
    if self.policy._threatened(self.game, self.them.color, dst):
      return False
    if conceal or rescue:
      return True
    if any(piece.name == 'link' and self.in_range(position, piece, self.turns)
           and self.policy._can_enter_within(
             self.game, self.us.color, position, self.turns)
           for position, piece in self.ours.items()):
      return False
    if not self.game.apply_skill('404', first, second, True):
      return False
    try:
      return self.policy._can_enter_within(
        self.game, self.us.color, dst, self.turns)
    finally:
      self.game.undo()

  def _urgent_conceal(self, pos, piece):
    """A reveal matters now only when the opponent can act on it."""
    if not piece.checked or pos not in self.threatened:
      return False
    if piece.name == 'virus' and (
        self.them.virus_eat + self.them.virus_enter == 3):
      return True
    if piece.name == 'link' and (
        self.them.link_eat + self.them.link_enter == 3):
      return True
    return not self._can_escape(pos)

  def _can_escape(self, src):
    """Try ordinary exits first. Vacating the source can open a new attack."""
    for move in self.board.legal_moves_from(src):
      record = self.board._apply_move(self.game, move)
      try:
        target = record.captured_piece
        if target and not (target.checked and target.name == 'link'):
          continue
        if record.entered_server or not self.policy._threatened(
            self.game, self.them.color, record.move.end):
          return True
      finally:
        self.board._undo_move(self.game, record)
    return False

  @staticmethod
  def in_range(pos, piece, turns):
    rate = 2 if piece.lb or (piece.sb and not piece.sb_captured) else 1
    return any(abs(row - pos[0]) + abs(col - pos[1]) <= rate * turns
               for row, col in EXITPOS[piece.color])

  def _check(self, pos):
    piece = self.theirs[pos]
    sb = self.us.skills.get('sb')
    targets_link = any(self.ours[p].name == 'link'
                       for p in self.attacks[pos] & self.ours.keys())
    # A check can enable a lock even if public counts imply Virus already.
    probability = self.policy._enemy_link_probability(self.game, pos)
    high_confidence_virus = probability <= self.VC_SB_MAX_LINK_PROBABILITY
    if piece.lb and sb and not sb.used and high_confidence_virus and (
        targets_link or self.in_range(pos, piece, 2)):
      return True
    if not 0 < probability < 1:
      return False
    unknown = sum(not p.checked for p in self.theirs.values())
    # The result must change a capture decision. A known last Virus
    # already accounts for the risk of taking the fourth one.
    last = any(eaten + entered + sum(p.checked and p.name == kind
                                    for p in self.theirs.values()) == 3
               for kind, eaten, entered in (
                 ('virus', self.us.virus_eat, self.them.virus_enter),
                 ('link', self.us.link_eat, self.them.link_enter)))
    confirmed_link_capture = any(
      piece.checked and piece.name == 'link' and position in self.captures
      for position, piece in self.theirs.items())
    last_capture = (last and pos in self.captures and
                    not confirmed_link_capture)
    return unknown > 1 and last_capture

  def _sandbox(self, pos):
    if pos in self.ours:
      # Release LB only for a second runner in a real entry race.
      piece = self.ours[pos]
      return (piece.name == 'link' and not piece.checked and
              pos not in self.threatened and
              self.us.link_eat + self.us.link_enter == 3 and
              any(p != pos and other.name == 'link' and not other.sb and
                  p not in self.threatened and
                  self._extra_moves(p).intersection(EXITPOS[self.us.color])
                  for p, other in self.ours.items()))
    piece = self.theirs[pos]
    ends = self.attacks[pos]
    if piece.checked:
      if piece.name == 'virus':
        return bool(ends)
      # An exposed Link loses its boost, but it can still walk.
      return bool(ends.intersection(EXITPOS[self.them.color]) and
                  not any(abs(r-pos[0]) + abs(c-pos[1]) == 1
                          for r, c in EXITPOS[self.them.color]))
    if ends.intersection(EXITPOS[self.them.color]):
      return False
    if not any(self.ours[p].name == 'link' for p in ends & self.ours.keys()):
      return False
    # Compare the expected moves denied after a capture with those gifted
    # by freeing the enemy's LB. A coin flip alone cannot justify SB.
    link = self.policy._enemy_link_probability(self.game, pos)
    if link >= 1 - link:
      return False

    def mobility(start):
      p = self.theirs[start]
      try:
        p.lb = True
        return len(self._ends(start))
      finally:
        p.lb = False

    gift = max((mobility(p) - len(self.attacks[p])
                for p, other in self.theirs.items()
                if not other.lb and not other.sb), default=0)
    return (1 - link) * len(ends) > gift

  def _trap(self, pos):
    # RV fires after an enemy lands on the trapped square. Do not spend it
    # merely because an ordinary enemy can capture the Virus: that does not
    # save the piece. Prefer a concrete SB interaction or the last-Virus exit
    # blockade, where capturing the Virus loses the game for the opponent.
    piece = self.ours[pos]
    if piece.sb and not piece.checked:
      for move in self.board.legal_moves_from(pos):
        record = self.board._apply_move(self.game, move)
        try:
          if (record.entered_server or record.captured_piece is not None or
              self.policy._threatened(self.game, self.them.color,
                                      record.move.end)):
            continue
          if any(
              self.board._rabbit_redirect(back, piece).end == pos
              for back in self.board.legal_moves_from(record.move.end)):
            return True
        finally:
          self.board._undo_move(self.game, record)
    if piece.name != 'virus':
      return False
    square = self.board.squares[pos[0]][pos[1]]
    square.rv = RabbitTrap(self.us.color)
    try:
      # Counterplay against an enemy SB is a distinct RV purpose. The
      # opponent's SB is public, and entering this square clears it.
      if any(piece.sb and pos in self.attacks[start]
             for start, piece in self.theirs.items()):
        return True

      # A trapped Virus on the enemy's exit is a deterrent only in the last-Virus
      # race, and only if a likely Link can currently take that square.
      if (pos in EXITPOS[self.them.color] and
          self.us.virus_enter + self.them.virus_eat == 3):
        for start, piece in self.theirs.items():
          if pos not in self.attacks[start]:
            continue
          link_probability = self.policy._enemy_link_probability(
            self.game, start)
          if ((piece.checked and piece.name == 'link') or
              (not piece.checked and link_probability >= 0.5)):
            return True
      return False
    finally:
      square.rv = None

  def _wall(self, pos):
    if not self.us.skills['fw'].used:
      return pos in self.wall_targets
    # Reclaim an obsolete wall only when there is somewhere better to put it.
    square = self.board.squares[pos[0]][pos[1]]
    saved, skill = square.fw, self.us.skills['fw']
    try:
      square.fw, skill.used = None, False
      targets = SkillTactics(self.policy, self.game, 0).wall_targets
      return pos not in targets and bool(targets)
    finally:
      square.fw, skill.used = saved, True

  def _entry_steps(self, start, ends):
    """Empty intermediate squares from which the next move enters."""
    piece = self.board.squares[start[0]][start[1]].piece
    exits = EXITPOS[piece.color]
    if ends.intersection(exits):
      return set()
    source = self.board.squares[start[0]][start[1]]
    result = set()
    for pos in ends:
      target = self.board.squares[pos[0]][pos[1]]
      if (target.piece or target.rv or pos in exits or
          not self.in_range(pos, piece, 1)):
        continue
      source.piece, target.piece = None, piece
      try:
        if self._ends(pos).intersection(exits):
          result.add(pos)
      finally:
        target.piece, source.piece = None, piece
    return result

  @cached_property
  def wall_targets(self):
    # Only a square on a real enemy route can delay an attack. Compare
    # legal destinations after placement, including alternate LB diagonals.
    targets = set()
    for start, piece in self.theirs.items():
      ends = self.attacks[start]
      threatened = ends & self.ours.keys()
      advancing = (self._entry_steps(start, ends)
                   if piece.name != 'virus' else set())
      if not threatened and not advancing:
        continue
      for pos in ends - targets:
        if not self.game.is_skill_legal('fw', pos):
          continue
        square = self.board.squares[pos[0]][pos[1]]
        square.fw = FireWall(self.us.color)
        try:
          after = self._ends(start)
          if threatened - after or (advancing and not self._entry_steps(start, after)):
            targets.add(pos)
        finally:
          square.fw = None
    # Protect the only exposed stepping stone to the server when there is
    # no safe alternative. A wall takes a turn and cannot protect against ZA.
    for start, piece in self.ours.items():
      if piece.name != 'link' or start in self.threatened:
        continue
      routes = self._entry_steps(start, self._ends(start))
      if routes and routes <= self.threatened:
        targets.update(pos for pos in routes if self.game.is_skill_legal('fw', pos))
    return targets

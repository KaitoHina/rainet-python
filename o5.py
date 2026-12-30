"""Does FW placement change _position_score at all?"""
import io, contextlib
from modules.core.game import Game
from modules.core.player import Player
from modules.core.piece import Link, Virus
from modules.skills.firewall import FireWall
from ai.recursion import Recursion

ai = Recursion('modern','Y','yellow','llllvvvv',('lb','fw','sb','za','404'),depth=2)
b = Player('modern','B','blue','llllvvvv',('lb','fw','sb','za','404'))
g = Game(ai, b)
for r in g.board.squares:
    for s in r: s.piece = None
g.board.squares[3][3].piece = Link('blue', lb=True)   # enemy link advancing
g.board.squares[8][0].piece = Virus('yellow')
g.board.squares[1][7].piece = Virus('blue')
obs = g.observe('yellow'); pol = ai.policy
pol._update_belief(ai, g, obs)
base = pol._position_score(obs)
# yellow places FW right in front of the enemy link
obs.board.squares[2][3].fw = FireWall('yellow')
print('after yellow FW at (2,3): score %+.2f (delta %+.2f)' % (
    pol._position_score(obs), pol._position_score(obs)-base))

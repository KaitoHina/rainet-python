"""Rules and state model for Rai-Net.

The core package intentionally has no pygame or other presentation
dependencies, so it can be imported by the desktop UI, AI policies, and
headless reinforcement-learning adapters.
"""

from .board import Board
from .game import Game
from .move import Move
from .piece import Link, Piece, Unknown, Virus
from .player import Player
from .square import Exit, Square

__all__ = [
    'Board', 'Game', 'Move', 'Piece', 'Link', 'Virus', 'Unknown',
    'Player', 'Square', 'Exit',
]

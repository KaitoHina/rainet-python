"""Start Rai-Net with an opening and opponent menu."""

from modules.ui.menu import run_menu


# Initial menu choice; the rule mode can also be changed in the menu.
GAME_MODE = 'modern'


if __name__ == '__main__':
  run_menu(GAME_MODE)

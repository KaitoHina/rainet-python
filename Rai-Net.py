"""Start Rai-Net with an opening and opponent menu."""

from modules.ui.menu import run_menu


# 'modern' is seven skills, choose five; 'classic' has four fixed skills.
GAME_MODE = 'modern'


if __name__ == '__main__':
  run_menu(GAME_MODE)

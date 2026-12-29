"""The menu discovers models and delegates PPO loading to the model player."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai.catalog import available_models, make_opponent


class CatalogTests(unittest.TestCase):
  def test_available_models_only_lists_zip_files(self):
    with tempfile.TemporaryDirectory() as directory:
      folder = Path(directory)
      (folder / 'first.zip').touch()
      (folder / 'notes.txt').touch()
      with patch('ai.catalog.MODELS_DIR', folder):
        self.assertEqual(available_models(), (folder / 'first.zip',))

  def test_model_opponent_uses_validating_loader(self):
    path = Path('ai/models/agent.zip')
    with patch('ai.rl_player.TrainedPlayer.load') as load:
      self.assertIs(make_opponent('modern', 'model', model_path=path),
                    load.return_value)
    load.assert_called_once_with('modern', 'Faris', 'blue',
                                 selected_skills=None, model_path=path)
    with patch('ai.rl_player.TrainedPlayer.load') as cht_load:
      make_opponent('modern', 'model', model_path=path, language='cht')
    cht_load.assert_called_once_with('modern', '菲利斯喵喵', 'blue',
                                     selected_skills=None, model_path=path)

  def test_trained_player_reset_closes_previous_env(self):
    from types import SimpleNamespace
    from ai.rl_player import TrainedPlayer
    from modules.rl.action_codec import CompactActionCodec
    from modules.rl.environment import RaiNetEnv

    model = SimpleNamespace(
      action_space=SimpleNamespace(n=CompactActionCodec.size),
      observation_space=SimpleNamespace(shape=(RaiNetEnv._OBSERVATION_SIZE,)),
    )
    player = TrainedPlayer('classic', 'Model', 'blue', model=model)
    old_env = player._env
    with patch.object(old_env, 'close') as close:
      player.reset()
    close.assert_called_once_with()
    self.assertIsNot(player._env, old_env)
    player.close()


if __name__ == '__main__':
  unittest.main()

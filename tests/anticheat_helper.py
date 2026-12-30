"""Test-suite alias for ``modules.anticheat``.

The checks live in ``modules/anticheat.py`` so the game and the tools can
call them too; this file keeps the short import path the tests use.
"""

from modules.anticheat import (  # noqa: F401
  HiddenInformationLeak,
  assert_no_hidden_leak,
  assert_no_hidden_read,
  find_hidden_leak,
  find_hidden_read,
  view_key,
)

"""Optional pygame presentation layer.

UI modules are deliberately not imported here.  Keeping this package lazy
allows ``modules.core`` and ``modules.rl`` to run in headless environments
where pygame is not installed.
"""

__all__ = []

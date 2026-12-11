"""hsb: simulation engine for an original high-school baseball manager game.

Start with `Engine` (engine.py). Everything else is the model behind it.
"""
from .engine import Engine, WeekReport
from .hooks import Hooks
from .training import Assignment

__all__ = ["Engine", "WeekReport", "Hooks", "Assignment"]
__version__ = "0.1.0"

"""Build Lab rules engine (Python). See docs/SCHEMA.md for coordinates; the JS twin lives in webapp/js/engine/.

Public API: Board, Rules, Move, GameState, rotate, detect_spin, apply_lock_rows, apply_lock, evaluate_lock,
reachable, find_path, generate_queue, fumen (decode/encode), extract_rounds (replay), run_op (JSON entry point).
"""
from . import fumen  # noqa: F401
from .attack import evaluate_lock  # noqa: F401
from .board import Board  # noqa: F401
from .movegen import find_path, reachable  # noqa: F401
from .pieces import PIECES, SHAPES, SPAWN, cells  # noqa: F401
from .queue import generate_queue  # noqa: F401
from .api import run_op  # noqa: F401
from .replay import extract_rounds  # noqa: F401
from .rules import TETRA_LEAGUE, Rules  # noqa: F401
from .spin import detect_spin, rotate  # noqa: F401
from .state import GameState, Move, apply_lock, apply_lock_rows  # noqa: F401

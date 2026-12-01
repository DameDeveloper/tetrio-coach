"""Attack (garbage sent) calculation. Derived from triangle.js (MIT, (c) 2025 halp) garbageCalcV2 + lock handling; exact TETR.IO values unverified (V-replay pending)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .rules import COMBO_TABLES, Rules

_BASE = {0: 0, 1: 0, 2: 1, 3: 2, 4: 4, 5: 5}
_SPIN_BASE = {  # lines -> (mini, full)
    0: (0, 0), 1: (0, 2), 2: (1, 4), 3: (2, 6), 4: (10, 10), 5: (12, 12),
}


def base_attack(lines: int, spin: str) -> float:
    if spin == "none":
        return _BASE[lines] if lines <= 5 else 5 + (lines - 5)
    mini, full = _SPIN_BASE[lines] if lines <= 5 else (12 + 2 * (lines - 5),) * 2
    return mini if spin == "mini" else full


def _round(v: float, rules: Rules):
    return math.floor(v) if rules.rounding == "down" else v


@dataclass
class LockEval:
    attack: float
    attack_raw: float
    events: list = field(default_factory=list)
    surge: int = 0
    b2b: int = -1
    combo: int = -1


def evaluate_lock(lines: int, spin: str, piece: str, b2b: int, combo: int, pc: bool,
                  garbage_cleared: int, rules: Rules) -> LockEval:
    """b2b / combo are the values *before* this lock (-1 = none)."""
    broke = False
    if lines > 0:
        combo += 1
        qualifies = spin != "none" or lines >= 4
        if pc and rules.pc_garbage and rules.pc_b2b:
            b2b += rules.pc_b2b
        elif qualifies:
            b2b += 1
        else:
            broke, b2b = b2b, -1
    else:
        combo = -1

    g = float(base_attack(lines, spin))
    cb, bb = max(combo, 0), max(b2b, 0)
    if lines > 0 and bb > 0:
        if rules.b2b_chaining:
            lg = math.log1p(bb * 0.8)
            g += math.floor(1 + lg) + (0 if bb == 1 else (1 + lg % 1) / 3)
        else:
            g += 1
    if cb > 0:
        if rules.combo_table == "multiplier":
            g *= 1 + 0.25 * cb
            if cb > 1:
                g = max(math.log1p(cb * 1.25), g)
        else:
            t = COMBO_TABLES.get(rules.combo_table, (0,))
            g += t[max(0, min(cb - 1, len(t) - 1))]
    special = 1 if (rules.garbage_special_bonus and garbage_cleared > 0 and (spin != "none" or lines >= 4)) else 0

    events, raw = [], 0.0
    if g > 0 or special > 0:
        v = g * rules.garbage_multiplier + special
        raw += v
        events.append(_round(v, rules))
    surge = 0
    if broke is not False and rules.b2b_charging and broke + 1 > rules.b2b_charging[0]:
        at, base = rules.b2b_charging
        surge = math.floor((broke - at + base + 1) * rules.garbage_multiplier)
        third = int(surge / 3 + 0.5)  # JS Math.round on non-negative values
        events = [third, third, surge - 2 * third] + events
        raw += surge
    if pc and rules.pc_garbage:
        v = rules.pc_garbage * rules.garbage_multiplier
        raw += v
        events.append(_round(v, rules))
    events = [e for e in events if e > 0]
    return LockEval(attack=sum(events), attack_raw=raw, events=events, surge=surge, b2b=b2b, combo=combo)

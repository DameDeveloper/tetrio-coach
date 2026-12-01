"""Frame-level replay simulator (Python only). Re-implements the *structure* of the triangle.js engine tick loop
(shift/ARR/DAS, gravity + soft drop, lock delay/resets, hold, garbage tank) on top of the rules layer.

Status: checked against 10 real league .ttrm files (G2, docs/RULES.md): 136/140 rounds match all endcontext stats and the final board.
The 4 longest rounds (>13k frames) drift. A differential check against triangle's offline
Engine.tick on synthetic key streams lives in tools/oracle/gen_frames.mjs / tests/py/test_replay_frames.py (garbage excluded).
Derived from the MIT-licensed triangle.js engine logic (see THIRD_PARTY_NOTICES)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .board import FULL, fits, occupied
from .queue import ParkMillerRNG
from .pieces import BOX, PIVOT_IN_BOX, ROT_SHIFT, SPAWN
from .rules import Rules
from .spin import detect_spin, rotate
from .state import apply_lock_rows


SPAWN_BOX_TOP = 22


def _box_off(piece: str, r: int) -> int:
    return BOX[piece][1] - 1 - PIVOT_IN_BOX[piece][r][1]


@dataclass
class Handling:
    arr: float = 0.0
    das: float = 10.0
    dcd: float = 0.0
    sdf: float = 41
    cancel: bool = False
    safelock: bool = False
    may20g: bool = False
    irs: str = "tap"
    ihs: str = "tap"

    @staticmethod
    def from_dict(d: dict | None) -> "Handling":
        d = d or {}
        h = Handling()
        for k in ("arr", "das", "dcd", "sdf", "cancel", "safelock", "may20g", "irs", "ihs"):
            if k in d and d[k] is not None:
                setattr(h, k, d[k])
        return h


@dataclass
class SimConfig:
    rules: Rules = field(default_factory=Rules)
    handling: Handling = field(default_factory=Handling)
    gravity: float = 0.02
    gravity_increase: float = 0.0
    gravity_margin: float = 0.0
    lock_time: float = 30.0
    lock_resets: int = 15
    garbage_speed: float = 20.0
    garbage_cap: float = 8.0
    allow_hold: bool = True
    may20g: bool = False  # options.gravitymay20g (misc.movement.may20G)


class _Shift:
    def __init__(self, d):
        self.dir, self.held, self.das, self.arr = d, False, 0.0, 0.0



class Increase:
    """IncreaseTracker twin: value += increase/60 per frame once frame > margin."""

    def __init__(self, base: float, increase: float = 0.0, margin: float = 0.0):
        self.v, self.inc, self.margin, self.frame = float(base), float(increase), float(margin), 0

    def tick(self):
        self.frame += 1
        if self.frame > self.margin:
            self.v += self.inc / 60

    def get(self) -> float:
        return self.v


@dataclass
class GarbageOpts:
    speed: float = 20.0
    hole_size: int = 1
    cap_value: float = 8.0
    cap_increase: float = 0.0
    cap_margin: float = 0.0
    cap_max: float = 40.0
    cap_absolute: float = 0.0
    multiplier: float = 1.0
    mult_increase: float = 0.0
    mult_margin: float = 0.0
    messiness_change: float = 1.0
    messiness_inner: float = 0.0
    messiness_nosame: bool = False
    messiness_timeout: float = 0.0
    messiness_center: bool = False
    opener_phase: int = 0
    seed: int = 0
    board_width: int = 10

    @staticmethod
    def from_options(o: dict) -> "GarbageOpts":
        g = GarbageOpts()
        m = {"garbagespeed": "speed", "garbageholesize": "hole_size", "garbagecap": "cap_value", "garbagecapincrease": "cap_increase",
             "garbagecapmargin": "cap_margin", "garbagecapmax": "cap_max", "garbageabsolutecap": "cap_absolute",
             "garbagemultiplier": "multiplier", "garbageincrease": "mult_increase", "garbagemargin": "mult_margin",
             "messiness_change": "messiness_change", "messiness_inner": "messiness_inner", "messiness_nosame": "messiness_nosame",
             "messiness_timeout": "messiness_timeout", "messiness_center": "messiness_center", "openerphase": "opener_phase",
             "seed": "seed"}
        for k, a in m.items():
            if k in o and o[k] is not None:
                setattr(g, a, o[k])
        return g


class GarbageQueue:
    """Twin of triangle.js GarbageQueue (cancel/tank/column reroll). G2: cancel/tank/column reroll reproduce stats.garbage.attack/sent and the final boards of 136/140 league rounds."""

    def __init__(self, o: GarbageOpts):
        self.o = o
        self.queue: list[dict] = []  # {frame, amount, size, cid, gameid, confirmed}
        self.last_tank = 0
        self.last_column: int | None = None
        self.changed = False
        self.sent = 0
        self.rng = ParkMillerRNG(o.seed)
        self.absolute = o.cap_absolute or float("inf")

    def size(self) -> int:
        return sum(i["amount"] for i in self.queue)

    def receive(self, item: dict):
        if item["amount"] > 0:
            self.queue.append(item)
        total = self.size()
        while total > self.absolute and self.queue:
            ex = total - self.absolute
            last = self.queue[-1]
            if last["amount"] <= ex:
                total -= last["amount"]; self.queue.pop()
            else:
                last["amount"] -= ex; total -= ex

    def confirm(self, cid, gameid, frame) -> bool:
        for it in self.queue:
            if it["cid"] == cid and it["gameid"] == gameid:
                it["frame"], it["confirmed"] = frame, True
                return True
        return False

    def _col_width(self) -> int:
        return max(0, self.o.board_width - (self.o.hole_size - 1))

    def _reroll(self) -> int:
        o = self.o
        cb = round(o.board_width / 5) if o.messiness_center else 0
        if o.messiness_nosame and self.last_column is not None:
            col = cb + int(self.rng.next_float() * (self._col_width() - 1 - 2 * cb))
            if col >= self.last_column:
                col += 1
        else:
            col = cb + int(self.rng.next_float() * (self._col_width() - 2 * cb))
        self.last_column = col
        return col

    def cancel(self, amount: int, piece_count: int):
        send, cancel = amount, 0
        cur = self.size()
        if piece_count + 1 <= self.o.opener_phase and cur >= self.sent:
            cancel += amount
        while (send > 0 or cancel > 0) and self.queue:
            self.queue[0]["amount"] -= 1
            if self.queue[0]["amount"] <= 0:
                self.queue.pop(0)
                if self.rng.next_float() < self.o.messiness_change:
                    self._reroll(); self.changed = True
            if send > 0: send -= 1
            else: cancel -= 1
        self.sent += send
        return send

    def tank(self, frame: int, cap: float, hard: bool) -> list[dict]:
        if not self.queue:
            return []
        o = self.o
        res = []
        self.queue.sort(key=lambda i: i["frame"])
        if o.messiness_timeout and frame >= self.last_tank + o.messiness_timeout:
            self._reroll(); self.changed = True
        lines = int(min(cap, o.cap_max))
        for _ in range(lines):
            if not self.queue:
                break
            it = self.queue[0]
            if it["frame"] + o.speed > (frame if hard else frame - 1):
                break
            it["amount"] -= 1
            col = self.last_column
            if (col is None or self.rng.next_float() < o.messiness_inner) and not self.changed:
                col = self._reroll(); self.changed = True
            res.append({"column": col, "size": it["size"], "cid": it["cid"]})
            self.changed = False
            if it["amount"] <= 0:
                self.queue.pop(0)
                if self.rng.next_float() < o.messiness_change:
                    self._reroll(); self.changed = True
        return res


class IGEHandler:
    """Twin of triangle.js IGEHandler (options.passthrough "consistent"/"zero"): garbage that crossed one of our own
    not-yet-acknowledged attacks in flight is cancelled against it before it reaches the queue.
    Verified on real league replays (G2): explains stats.garbage.received < sum of interaction amt."""

    def __init__(self):
        self.players: dict = {}
        self.iid = 0

    def _p(self, pid):
        return self.players.setdefault(pid, {"incoming": 0, "outgoing": []})

    def send(self, pid, amount: int):
        if amount == 0:
            return
        self.iid += 1
        self._p(pid)["outgoing"].append({"iid": self.iid, "amount": amount})

    def receive(self, pid, ackiid, iid, amount: int) -> int:
        pl = self._p(pid)
        running, keep = amount, []
        for it in pl["outgoing"]:
            if it["iid"] <= ackiid:
                continue
            amt = min(it["amount"], running)
            it["amount"] -= amt
            running -= amt
            if it["amount"] > 0:
                keep.append(it)
        self.players[pid] = {"incoming": max(iid, pl["incoming"] or 0), "outgoing": keep}
        return running


class FrameSim:
    """Feed events in order: keydown/keyup/garbage via methods, then end_frame(). Collect locks in self.locks."""

    def __init__(self, cfg: SimConfig, queue: list[str], rows=(), garb=None, hold: str | None = None,
                 garbage: GarbageOpts | None = None):
        self.cfg = cfg
        self.gopts = garbage or GarbageOpts()
        self.gq = GarbageQueue(self.gopts)
        self.cap_t = Increase(self.gopts.cap_value, self.gopts.cap_increase, self.gopts.cap_margin)
        self.mult_t = Increase(self.gopts.multiplier, self.gopts.mult_increase, self.gopts.mult_margin)
        self.grav_t = Increase(cfg.gravity, cfg.gravity_increase, cfg.gravity_margin)
        self.rows = list(rows)
        self.garb = list(garb) if garb is not None else [0] * len(self.rows)
        self.queue = list(queue)
        self.qi = 0
        self.hold = hold
        self.hold_locked = False
        self.b2b, self.combo = -1, -1
        self.frame, self.subframe = 0, 0.0
        self.l, self.r = _Shift(-1), _Shift(1)
        self.last_shift = 0
        self.sd = False
        self.keys: set = set()
        self.wall = False
        self._safe_carry = 0
        self.locks: list[dict] = []
        self.garbage_events: list[dict] = []
        self.ige = IGEHandler()
        self.ige_network = False  # options.passthrough in ("consistent", "zero")
        self.targets: list = []
        self.garbage_received = 0  # stats.garbage.receive twin (amount after IGE cancelling)
        self.pieces = 0
        self.topout = False
        self.piece = None
        self.spawn(self._next())

    # ---- piece management
    def _next(self):
        if self.qi >= len(self.queue):
            return None
        p = self.queue[self.qi]; self.qi += 1
        return p

    def spawn(self, p, is_hold=False):
        if p is None:
            self.piece = None
            return
        x, y, r = SPAWN[p]
        self._dcd()
        self.wall = False
        self.piece = {"t": p, "x": x, "fy": y + 0.04, "r": r, "locking": 0.0, "lock_resets": 0, "rot_resets": 0,
                      "highest": float(SPAWN_BOX_TOP), "spin": "none", "force_lock": False, "total_rot": 0, "safe": self._safe_carry}
        if not is_hold:
            self.hold_locked = False
        if not fits(self.rows, p, x, y, r):
            self.topout = True
            return
        h = self.cfg.handling
        irs = 0
        if h.irs == "hold":  # rotation keys held while the piece spawns (triangle: irs "hold"; "tap" only matters with ARE)
            irs = (("rotateCW" in self.keys) - ("rotateCCW" in self.keys) + 2 * ("rotate180" in self.keys)) % 4
        if h.ihs == "hold" and "hold" in self.keys and not is_hold:
            self._hold()  # the swapped-in piece gets its own IRS inside spawn(is_hold=True)
            return
        if irs and self.piece is not None and not self.topout:
            self._rotate(irs)
        if self._is_20g():
            self._slam()

    def _y(self):
        return int(math.floor(self.piece["fy"]))

    def _legal(self, x=None, y=None, r=None):
        p = self.piece
        return fits(self.rows, p["t"], p["x"] if x is None else x, self._y() if y is None else y, p["r"] if r is None else r)

    # ---- gravity helpers
    def _is_20g(self) -> bool:
        h = self.cfg.handling
        g20 = self._g() > 20
        if self.sd:
            prefer = getattr(h, "may20g", False) or (g20 and self.cfg.may20g)
            return (h.sdf == 41 or self._g() * h.sdf > 20) and prefer
        return g20 and self.cfg.may20g

    def _slam(self):
        while self._internal_fall(1):
            pass

    def _dcd(self):
        h = self.cfg.handling
        if not self.wall or not h.dcd:
            return
        for sh in (self.l, self.r):
            sh.das = min(sh.das, h.das - h.dcd)
            sh.arr = h.arr

    def _g(self):
        return self.grav_t.get()

    def _should_lock(self):
        return self.piece["lock_resets"] >= self.cfg.lock_resets

    def _internal_fall(self, value: float) -> bool:
        p = self.piece
        y1 = round(1e6 * (p["fy"] - value)) / 1e6
        y2 = p["fy"] - 1
        if y1 % 1 == 0: y1 -= 1e-6
        if y2 % 1 == 0: y2 += 2e-6
        if not fits(self.rows, p["t"], p["x"], int(math.floor(y1)), p["r"]) or \
                not fits(self.rows, p["t"], p["x"], int(math.floor(y2)), p["r"]):
            return False
        off = _box_off(p["t"], p["r"])  # engine tracks highestY in box-top coordinates; pose y is the fumen pivot
        highest = p["highest"]
        if highest > y1 + off: p["highest"] = math.floor(y1 + off)
        p["fy"] = y1
        p["spin"] = "none"
        if y1 + off < highest:
            p["lock_resets"] = 0; p["rot_resets"] = 0
        return True

    def _internal_shift(self):
        p = self.piece
        d = self.last_shift
        if d and fits(self.rows, p["t"], p["x"] + d, self._y(), p["r"]):
            p["x"] += d
            p["spin"] = "none"
            self.wall = False
            if p["lock_resets"] < 31: p["lock_resets"] += 1
            if self._is_20g():
                self._slam()
            if not self._should_lock(): p["locking"] = 0.0
            return True
        self.wall = True
        return False

    def _process_shift(self, sh: _Shift, delta: float):
        h = self.cfg.handling
        if not sh.held or self.last_shift != sh.dir or self.piece is None:
            return
        arr_delta = max(0.0, delta - max(0.0, h.das - sh.das))
        sh.das = min(sh.das + delta, h.das)
        if sh.das < h.das:
            return
        sh.arr += arr_delta
        if sh.arr < h.arr:
            return
        mult = 10 if h.arr == 0 else int(sh.arr // h.arr)
        sh.arr -= h.arr * mult
        for _ in range(mult):
            self._internal_shift()

    def _process_all_shift(self, delta: float):
        self._process_shift(self.l, delta)
        self._process_shift(self.r, delta)

    def _fall(self, subframe: float):
        p = self.piece
        if p is None:
            return
        h = self.cfg.handling
        if p["safe"] > 0:
            p["safe"] -= 1
        fall = self._g() * subframe
        if self.sd:
            if h.sdf == 41: fall = 400 * subframe
            else: fall = max(fall * h.sdf, 0.05 * h.sdf)
        if self._should_lock() and not self._legal(y=self._y() - 1):
            fall = 20; p["force_lock"] = True
        if p["rot_resets"] > self.cfg.lock_resets + 15:
            fall += 0.5 * subframe * (p["rot_resets"] - (self.cfg.lock_resets + 15))
        df = fall
        while df > 0:
            if not self._internal_fall(min(1.0, df)):
                p["locking"] += subframe
                if p["locking"] > self.cfg.lock_time or p["force_lock"] or self._should_lock():
                    self._safe_carry = 7 if h.safelock else 0
                    self._lock(hard=False)
                    self._safe_carry = 0
                return
            df -= min(1.0, df)

    # ---- inputs
    def keydown(self, key: str, subframe: float = 0.0, hoisted: bool = False):
        self._subframe(subframe)
        if key in ("rotateCW", "rotateCCW", "rotate180", "hold"):
            self.keys.add(key)
        if self.piece is None:
            return
        p = self.piece
        if key in ("moveLeft", "moveRight"):
            sh = self.l if key == "moveLeft" else self.r
            h = self.cfg.handling
            sh.held, sh.das, sh.arr = True, (h.das - h.dcd if hoisted else 0.0), h.arr
            self.last_shift = sh.dir
            self._internal_shift()
        elif key == "softDrop":
            self.sd = True
        elif key in ("rotateCW", "rotateCCW", "rotate180"):
            self._rotate({"rotateCW": 1, "rotateCCW": -1, "rotate180": 2}[key])
        elif key == "hardDrop":
            if p["safe"] != 0:
                return
            while self._internal_fall(1):
                pass
            self._lock(hard=True)
        elif key == "hold":
            self._hold()

    def keyup(self, key: str, subframe: float = 0.0):
        self._subframe(subframe)
        self.keys.discard(key)
        h = self.cfg.handling
        if key == "moveLeft":
            self.l.held, self.l.das = False, 0.0
            if self.r.held: self.last_shift = self.r.dir
            if h.cancel: self.r.arr, self.r.das = h.arr, 0.0
        elif key == "moveRight":
            self.r.held, self.r.das = False, 0.0
            if self.l.held: self.last_shift = self.l.dir
            if h.cancel: self.l.arr, self.l.das = h.arr, 0.0
        elif key == "softDrop":
            self.sd = False

    def _subframe(self, sf: float):
        if sf <= self.subframe:
            return
        d = sf - self.subframe
        self._process_all_shift(d)
        self._fall(d)
        self.subframe = sf

    def _rotate(self, amount: int):
        p = self.piece
        res = rotate(self.rows, p["t"], (p["x"], self._y(), p["r"]), amount, self.cfg.rules)
        if not res:
            return
        (nx, ny, nr), k = res
        fr = p["r"]
        if k == 0:
            p["fy"] += ROT_SHIFT[p["t"]][(fr, nr)][1]
        else:
            p["fy"] = ny + 0.9
        p["x"], p["r"] = nx, nr
        if p["lock_resets"] < 31: p["lock_resets"] += 1
        if p["rot_resets"] < 63: p["rot_resets"] += 1
        p["total_rot"] += 1
        p["spin"] = detect_spin(self.rows, p["t"], (nx, ny, nr), fr, k, self.cfg.rules)
        self.wall = self.wall  # STATE_WALL persists across rotations
        self._dcd()
        if not self._should_lock(): p["locking"] = 0.0

    def _hold(self):
        if self.hold_locked or not self.cfg.allow_hold or self.piece is None:
            return
        cur = self.piece["t"]
        if self.hold is not None:
            nxt, self.hold = self.hold, cur
        else:
            self.hold = cur
            nxt = self._next()
        self.spawn(nxt, is_hold=True)
        self.hold_locked = True

    # ---- garbage (ige frames)
    def receive_garbage(self, amount: int, size: int, cid, gameid, ackiid=None):
        if self.ige_network and ackiid is not None:
            amount = self.ige.receive(gameid, ackiid, cid if cid is not None else 0, amount)
        self.garbage_received += amount
        self.gq.receive({"frame": 2 ** 53 - 1 - self.gopts.speed, "amount": amount, "size": size or self.gopts.hole_size,
                         "cid": cid, "gameid": gameid, "confirmed": False})

    def confirm_garbage(self, cid, gameid, frame: int):
        self.gq.confirm(cid, gameid, frame)

    def _tank(self, hard: bool):
        for g in self.gq.tank(self.frame, self.cap_t.get(), hard):
            size = g["size"] or 1
            row = FULL & ~(((1 << size) - 1) << (g["column"] or 0)) & FULL
            self.rows = [row] + self.rows
            self.garb = [row] + self.garb
            if len(self.rows) > 40:
                self.topout = self.topout or any(self.rows[40:])
                self.rows, self.garb = self.rows[:40], self.garb[:40]
            self.garbage_events.append({"piece_index": self.pieces, "lines": 1, "hole_x": g["column"]})

    # ---- lock
    def _lock(self, hard: bool):
        p = self.piece
        x, y, r = p["x"], self._y(), p["r"]
        pre_rows = list(self.rows)
        rules = self.cfg.rules.with_(garbage_multiplier=self.mult_t.get())
        rows, garb, res = apply_lock_rows(self.rows, self.garb, p["t"], (x, y, r), p["spin"], self.b2b, self.combo, rules)
        self.rows, self.garb, self.b2b, self.combo = rows, garb, res.b2b, res.combo
        sent = 0
        if res.lines > 0:
            for ev in res.attack_events:  # attack cancels incoming garbage first, remainder is sent
                if int(ev) == 0:
                    continue
                rem = self.gq.cancel(int(ev), self.pieces)
                sent += rem
                if rem > 0 and self.ige_network:
                    for t in self.targets:
                        self.ige.send(t, rem)
        else:
            self._tank(hard)
        self.pieces += 1
        self.locks.append({"piece": p["t"], "x": x, "y": y, "r": r, "spin": res.spin, "lines": res.lines, "attack": res.attack,
                           "sent": sent, "b2b": res.b2b, "combo": res.combo, "pc": res.pc, "cells": [list(c) for c in res.cells],
                           "hold_used": self.hold_locked, "hold_piece": self.hold, "next": self.queue[self.qi:self.qi + 5], "frame": self.frame, "t": round((self.frame + self.subframe) / 60 * 1000),
                           "rows_after": list(self.rows), "garb_after": list(self.garb), "pre_rows": pre_rows})
        self.spawn(self._next())

    # ---- frame end
    def end_frame(self):
        """Call after all events of a frame were applied (twin of Engine.tick)."""
        self.frame += 1
        d = 1.0 - self.subframe
        self.subframe = 0.0
        self._process_all_shift(d)
        self._fall(d)
        self.grav_t.tick(); self.mult_t.tick(); self.cap_t.tick()

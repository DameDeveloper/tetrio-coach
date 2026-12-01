"""Rule configuration. Defaults are a *fallback* (UNVERIFIED against real TETR.IO); prefer Rules.from_replay_options()."""
from __future__ import annotations

from dataclasses import dataclass, fields, replace

SPIN_MODES = ("none", "T-spins", "T-spins+", "all", "all-mini", "all+", "all-mini+", "mini-only")
COMBO_TABLES = {
    "classic guideline": (0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 5),
    "modern guideline": (0, 1, 1, 2, 2, 2, 3, 3, 3, 3, 3, 3, 4),
    "none": (0,),
}


@dataclass(frozen=True)
class Rules:
    kickset: str = "SRS+"
    spin_mode: str = "T-spins"
    allow180: bool = True
    combo_table: str = "multiplier"  # "multiplier" | COMBO_TABLES keys
    b2b_chaining: bool = False
    b2b_charging: tuple | None = None  # (at, base) or None
    garbage_multiplier: float = 1.0
    garbage_special_bonus: bool = False
    pc_garbage: int = 10  # 0/None = no PC attack
    pc_b2b: int = 0
    rounding: str = "down"  # "down" | "none"
    bagtype: str = "7-bag"

    def with_(self, **kw) -> "Rules":
        return replace(self, **kw)

    @staticmethod
    def from_dict(d: dict | None) -> "Rules":
        d = dict(d or {})
        if isinstance(d.get("b2b_charging"), list):
            d["b2b_charging"] = tuple(d["b2b_charging"])
        names = {f.name for f in fields(Rules)}
        return Rules(**{k: v for k, v in d.items() if k in names})

    @staticmethod
    def from_replay_options(o: dict) -> "Rules":
        """Map TETR.IO game options (field names from triangle.js types; real ttrm names UNVERIFIED)."""
        o = o or {}
        kw: dict = {}
        if "kickset" in o: kw["kickset"] = o["kickset"]
        if "spinbonuses" in o: kw["spin_mode"] = o["spinbonuses"]
        if "allow180" in o: kw["allow180"] = bool(o["allow180"])
        if "combotable" in o: kw["combo_table"] = o["combotable"]
        if "b2bchaining" in o: kw["b2b_chaining"] = bool(o["b2bchaining"])
        if "b2bcharging" in o:
            kw["b2b_charging"] = (o.get("b2bcharge_at", 4), o.get("b2bcharge_base", 0)) if o["b2bcharging"] else None
        if "garbagemultiplier" in o: kw["garbage_multiplier"] = float(o["garbagemultiplier"])
        if "garbagespecialbonus" in o: kw["garbage_special_bonus"] = bool(o["garbagespecialbonus"])
        if "allclears" in o and not o["allclears"]: kw["pc_garbage"] = 0
        elif "allclear_garbage" in o: kw["pc_garbage"] = o["allclear_garbage"]
        if "allclear_b2b" in o: kw["pc_b2b"] = o["allclear_b2b"]
        if "bagtype" in o: kw["bagtype"] = o["bagtype"]
        return Rules(**kw)


# Fallback preset resembling TETRA LEAGUE (UNVERIFIED -- confirm with real replay options).
TETRA_LEAGUE = Rules(b2b_charging=(4, 0), garbage_special_bonus=True, pc_garbage=5, pc_b2b=2)

# Rule implementation status

Grades: **ref-match** = matches the triangle.js reference implementation (differential oracle, `tests/fixtures/parity/`); it is *not* proof of equality with the live TETR.IO game. **replay-verified** = matched against real `.ttrm` replays (none available yet). **unverified** = neither. No official TETR.IO specification was reachable from the development sandbox.

| Area | Implementation (`core/`, `webapp/js/engine/`) | Grade |
|---|---|---|
| RNG + 7-bag order | Park–Miller (16807), bag seed order Z,L,O,S,I,J,T; replay `full.bag` preferred when present | ref-match; replay-verified: **no** |
| SRS+ / SRS kicks (90°) | tables from triangle.js, converted to y-up | ref-match |
| 180° kicks | triangle.js SRS+ 180 table | ref-match |
| Spin / Mini detection | last move was a rotation + 3-corner + front-corner rule + Fin/TST upgrade; mode from options (`T-spins` default) | ref-match |
| Attack table (lines, spins, B2B, combo, all-clear, surge) | triangle.js `garbageCalcV2` semantics; options read from replay when present | ref-match; default `Rules()` values are an **unverified fallback** |
| Garbage queue (cancel, tank, column choice) | twin of triangle.js GarbageQueue, Python replay layer only | unverified |
| Frame layer (DAS/ARR/SDF, gravity, lock delay, IRS/IHS) | `core/_replay_frame.py`, Python only | unverified (needs real replays: gate G2) |
| Replay `falling.x/y` coordinate convention | assumed; checked on first real replay | unverified |
| fumen v115 | independent codec (Py + JS), round-trip + oracle cross-check | ref-match |
| Reachable placements (`movegen`) | BFS over moves/rotations; sanity-checked against oracle paths | ref-match (fixtures marked `src: hand` are Python regression only) |

## Conventions
- Coordinates: y=0 bottom; `(x,y,r)` follow the fumen pivot convention; every placement also carries `cells` (see `docs/SCHEMA.md`).
- `b2b` and `combo`: **-1 = none**. After a lock, `b2b == 0` means a B2B chain was just started (no bonus yet), `>= 1` means the bonus applies; `combo == 0` is the first clear of a combo. Core functions take the values *before* the lock and return the values *after*.

## Gates
- **G1** (hand cases + oracle + Python/JS parity): in progress; independent QA hand cases (`tests/golden_rules/`) still to be written.
- **G2** (real replay statistics match `endcontext`): blocked until the user provides `.ttrm` files in `samples/my_replays/`.

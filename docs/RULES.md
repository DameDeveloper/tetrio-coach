# Rule implementation status

Grades: **ref-match** = matches the triangle.js reference implementation (differential oracle, `tests/fixtures/parity/`); it is *not* proof of equality with the live TETR.IO game. **V-replay** (replay-verified) = matched against real `.ttrm` league replays (20 files / 302 player-rounds: 140 + 162, see "G2 결과" below). **unverified** = neither. No official TETR.IO specification was reachable from the development sandbox.

| Area | Implementation (`core/`, `webapp/js/engine/`) | Grade |
|---|---|---|
| RNG + 7-bag order | Park–Miller (16807), bag seed order Z,L,O,S,I,J,T; replay `full.bag` preferred when present | ref-match; **V-replay** (frame-0 `bag` == generated first 7: 140/140 rounds; first 7 pieces only, deeper queue is checked indirectly by 302/302 exact rounds) |
| SRS+ / SRS kicks (90°) | tables from triangle.js, converted to y-up | ref-match |
| 180° kicks | triangle.js SRS+ 180 table | ref-match |
| Spin / Mini detection | last move was a rotation + 3-corner + front-corner rule + Fin/TST upgrade; mode from options (default `all-mini+`, league-verified; `T-spins` via explicit Rules) | ref-match |
| Attack table (lines, spins, B2B, combo, all-clear, surge) | triangle.js `garbageCalcV2` semantics; options read from replay (`end` event options) | ref-match; **V-replay** for league options (all-mini+, B2B charging 4/3, special bonus, all-clear 5 + B2B 1, multiplier combo, multiplier growth): `stats.garbage.attack` equal in 140/140 rounds (302/302 over all 20 files) incl. 8 all-clears and 187 B2B surges. Default `Rules()` = these league values since the G2 follow-up (see below) |
| Garbage queue (cancel, tank, column choice) | twin of triangle.js GarbageQueue + IGEHandler (passthrough "zero" cancels incoming garbage against our unacknowledged outgoing attacks), Python replay layer only | **V-replay** 140/140 rounds (302/302 over all 20 files; sent, attack, final board incl. garbage columns; 4527 garbage rows tanked in total); IGE needed in 128 rounds |
| Frame layer (DAS/ARR/SDF, gravity, lock delay, IRS/IHS) | `core/_replay_frame.py`, Python only | **V-replay** 302/302 rounds (piecesplaced, lines, spins, final board/hold/next; the 10 rounds >10800 frames match since the end-snapshot multiplier unwinding, see below) |
| Replay `full` event / `falling.x/y` | frame-0 `full.falling` is an unspawned placeholder (x=y=hy=0, random type): the queue is `bag` alone. `board` rows are top-first. Final `end` event has the complete options, board, hold, bag | V-replay (mid-game `falling.x/y` not observable: only frame-0 and end snapshots exist) |
| 규칙 출처 대조(qa, 2026-11-30) | tetris.wiki/Super_Rotation_System(JLSTZ 킥 8전이), harddrop.com/wiki/SRS(SRS+ I 킥 8전이), tetris.wiki/T-Spin(3코너·front/back·4번째 킥 승격), tetris.wiki/TETR.IO(multiplier 콤보식, B2B chaining 표, charging) 일치. 독립 케이스 77건 중 45건 V-source | V-source(해당 항목만) |
| 기본 공격표 값(single 0 … TST 6), 180° 킥 | 문서가 이미지뿐이라 텍스트 대조 불가 | ref-match |
| fumen v115 | independent codec (Py + JS), round-trip + oracle cross-check | ref-match |
| Reachable placements (`movegen`) | BFS over moves/rotations; sanity-checked against oracle paths | ref-match (fixtures marked `src: hand` are Python regression only) |

## Conventions
- Coordinates: y=0 bottom; `(x,y,r)` follow the fumen pivot convention; every placement also carries `cells` (see `docs/SCHEMA.md`).
- `b2b` and `combo`: **-1 = none**. After a lock, `b2b == 0` means a B2B chain was just started (no bonus yet), `>= 1` means the bonus applies; `combo == 0` is the first clear of a combo. Core functions take the values *before* the lock and return the values *after*.

## Gates
- **G1** (hand cases + oracle + Python/JS parity): in progress; independent QA hand cases (`tests/golden_rules/`) still to be written.
- **G2** (real replay statistics match `endcontext`): **met for 302/302 rounds (20 files), no known exceptions** (the former 12 long-round drifts were the end-snapshot multiplier bug, see below).

## G2 결과 (samples/my_replays, 10 league files, 140 player-rounds; 2026-12-01)
Grade V-replay means "matched on these 10 files only". Checks per round: piecesplaced, lines, T/mini-spin clears (any piece), all-clears, topcombo, topbtb, garbage sent / attack (9 stats = 1260 comparisons), plus the `end` event's final board (rows), hold piece and next queue.

| File (top = X+, mid = A/B/S) | rounds exact | stats matched | final board / hold / next |
|---|---|---|---|
| top_p01 | 26/26 | 234/234 | 26 / 26 / 26 |
| top_p02 | 18/18 | 162/162 | 18 / 18 / 18 |
| top_p03 | 26/26 | 234/234 | 26 / 26 / 26 |
| top_p04 | 18/18 | 162/162 | 18 / 18 / 18 |
| top_p05 | 18/18 | 162/162 | 18 / 18 / 18 |
| mid_p06 | 8/8 | 72/72 | 8 / 8 / 8 |
| mid_p07 | 6/6 | 54/54 | 6 / 6 / 6 |
| mid_p08 | 6/6 | 54/54 | 6 / 6 / 6 |
| mid_p09 | 10/10 | 90/90 | 10 / 10 / 10 |
| mid_p10 | 4/4 | 36/36 | 4 / 4 / 4 |
| **total** | **140/140** | **1260/1260** | 140 / 140 / 140 |

### G2 follow-up: ln_01..ln_10 (10 more league files, 162 player-rounds; re-run after the `_lock()` rotation fix)
Same checks as above. Result after the end-snapshot multiplier unwinding (see "Not proven"): **162/162 rounds exact, 1458/1458 stats, final board / hold / next 162 / 162 / 162**; all 20 files together 302/302 rounds, 2718/2718 stats, 302 / 302 / 302 board / hold / next. Before it, 156/162 (ln_02 R6, ln_04 R8, ln_10 R1, 2 players each, were the long rounds; unchanged by the `_lock()` fix 0a01606). Rounds with end frame <= 10800 (292 of 302) carry end-snapshot multiplier 1.0, so the unwinding is a no-op for them. Final hold / next are checked against the simulator's end state (`FrameSim.hold`, `queue[qi:]` == end `bag`), not the last lock's snapshot.

| File | rounds exact | stats matched | final board / hold / next |
|---|---|---|---|
| ln_01 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_02 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_03 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_04 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_05 | 16/16 | 144/144 | 16 / 16 / 16 |
| ln_06 | 14/14 | 126/126 | 14 / 14 / 14 |
| ln_07 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_08 | 18/18 | 162/162 | 18 / 18 / 18 |
| ln_09 | 10/10 | 90/90 | 10 / 10 / 10 |
| ln_10 | 14/14 | 126/126 | 14 / 14 / 14 |
| **total** | **162/162** | **1458/1458** | 162 / 162 / 162 |

Seed -> queue: `full.bag` == `generate_queue(seed)[:7]` in 140/140 rounds (`queue_check == "match"`).

What the replays showed (all implemented in `core/`; no rule value had to change):
- File layout: `replay.options` is a partial list; the `end` event carries the complete game options (spinbonuses `all-mini+`, b2bcharging true / at 4 / base 3, b2bchaining false, allclear_garbage 5, allclear_b2b 1, garbagespecialbonus true, kickset `SRS+`, allow180, combotable `multiplier`, passthrough `zero`, openerphase 14, garbageincrease 0.008 after 10800 frames, gincrease 0.0035 after 7200 frames, locktime 30, lockresets 15). `core.replay` now merges them (`replay.options` wins).
- `full` at frame 0: `falling` is a placeholder, the queue is `bag` (the old code prepended the placeholder piece: `mismatch` in 140/140).
- Stat conventions: `clears.tspin*/minitspin*` count spins of **any** piece (all-mini+: S/Z/L/J/I minis and fulls); `clears.realtspins/minitspins` are not the totals. File `topcombo`/`topbtb` are **ours + 1** (ours: -1 = none). `garbage.sent` is after cancelling, `garbage.attack` before; `garbage.received` = interaction amounts after IGE cancelling.
- IGE (passthrough zero): an incoming `interaction` is first reduced by our own outgoing attacks the opponent has not acknowledged (`ackiid`); without it most rounds miss `garbage_sent`. Garbage queue frame/cap/messiness, DAS/ARR/DCD/SDF (6, 24, 41), safelock, 180 rotations (837 used), hold (IHS/IRS `tap`/`off` with ARE 0), 20G flag handling, lock delay/resets and gravity growth (up to ~10.5k frames) are consistent with the files.
- The `end` event's own frame must still be ticked: the loser's last lock/garbage lands there.

Handling values observed (all reproduced): ARR 0-2, DAS 4-10, DCD 0-2.2, SDF 6/24/41, cancel on/off, safelock on/off, may20g on/off, irs/ihs `tap` or `off`.

Not proven / known differences (UNVERIFIED):
- Long-round drift (mid_p09 R3/R5, ln_02 R6, ln_04 R8, ln_10 R1; 12k-14k frames) was a **replay-parsing bug, not a game rule**: the `end` event's `options.garbagemultiplier` is the value *after* growth (= 1 + 0.008/60 x (end_frame - 10800), checked exactly on ln_02 R6: 1.23587 / 1.22747), and `core.replay` used it as the round's *starting* multiplier, so every attack was inflated from frame 0 (first divergence: ln_02 R6 frame 347, TSD sent 6 vs 5 in the opponent's `ige` log) and the boards then diverged (extra stack, auto-locks). `_extract_round` now unwinds it (start = end value - increase/60 x max(0, end_frame - margin)). After the fix all 302 rounds of the 20 files match every stat (V-replay). The earlier notes that triangle's Engine reproduces the same wrong numbers and that scaling gravity growth did not help were symptoms of the same wrong input.
- Only the frame-0 and final `full`/`end` snapshots exist, so mid-game piece poses (`falling.x/y`), the kick actually used, and ARE are not directly observable. `irs`/`ihs` `hold` and `are > 0` are not exercised (league ARE is 0). Non-league modes (zen, quick play, custom rooms), other kicksets, other spin modes than all-mini+, `combotable`/`b2bchaining`, rounding `rng`, 14-bag are not covered by these files.
- The mid-game queue beyond 7 pieces is only checked through the exact stats, not by an independent queue dump.

## 기본값 주의 (G2 확정)
- 리플레이 140라운드의 옵션은 전부 동일: **spin_mode `all-mini+`**, **B2B charging (at 4, base 3), chaining off**, **special bonus on**, **all-clear 5줄 + B2B 1**, kickset SRS+, 180 허용, combo `multiplier`. **엔진 `Rules()` 기본값은 이제 이 리그 값이다(V-replay 136/140)**: `spin_mode="all-mini+"`, `b2b_charging=(4,3)`, `garbage_special_bonus=True`, `pc_garbage=5`, `pc_b2b=1` (JS `webapp/js/engine/rules.js` DEFAULTS 동일, Py/JS 패리티 유지). 기존 폴백(`spin_mode="T-spins"`, charging 없음, special bonus off, `pc_garbage=10`, `pc_b2b=0`)은 `core.rules.LEGACY_DEFAULTS` 또는 명시적 `Rules(...)`로 얻는다(그 값 자체는 검증되지 않은 폴백, UNVERIFIED). `core.rules.TETRA_LEAGUE`는 `Rules()`의 별칭. 리플레이 분석에는 여전히 `Rules.from_replay_options(<end 이벤트 options>)`를 쓴다(옵션에 없는 키는 이제 리그 기본값으로 채워짐).
- `b2b_charging=[at, base]` 매핑과 올클리어 `pc_garbage`/`pc_b2b`는 리플레이 옵션 + 8회 올클리어 일치로 V-replay.

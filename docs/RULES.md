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
| 규칙 출처 대조(qa, 2026-11-30) | tetris.wiki/Super_Rotation_System(JLSTZ 킥 8전이), harddrop.com/wiki/SRS(SRS+ I 킥 8전이), tetris.wiki/T-Spin(3코너·front/back·4번째 킥 승격), tetris.wiki/TETR.IO(multiplier 콤보식, B2B chaining 표, charging) 일치. 독립 케이스 77건 중 45건 V-source | V-source(해당 항목만) |
| 기본 공격표 값(single 0 … TST 6), 180° 킥 | 문서가 이미지뿐이라 텍스트 대조 불가 | ref-match |
| fumen v115 | independent codec (Py + JS), round-trip + oracle cross-check | ref-match |
| Reachable placements (`movegen`) | BFS over moves/rotations; sanity-checked against oracle paths | ref-match (fixtures marked `src: hand` are Python regression only) |

## Conventions
- Coordinates: y=0 bottom; `(x,y,r)` follow the fumen pivot convention; every placement also carries `cells` (see `docs/SCHEMA.md`).
- `b2b` and `combo`: **-1 = none**. After a lock, `b2b == 0` means a B2B chain was just started (no bonus yet), `>= 1` means the bonus applies; `combo == 0` is the first clear of a combo. Core functions take the values *before* the lock and return the values *after*.

## Gates
- **G1** (hand cases + oracle + Python/JS parity): in progress; independent QA hand cases (`tests/golden_rules/`) still to be written.
- **G2** (real replay statistics match `endcontext`): blocked until the user provides `.ttrm` files in `samples/my_replays/`.

## 기본값 주의 (qa 보고)
- tetris.wiki/TETR.IO 기준 멀티플레이 기본 스핀 규칙은 **All-Mini+**(Beta 1.5.0~)이고 기본 B2B는 **charging**이다. 엔진 `Rules()` 기본값(`spin_mode="T-spins"` 등)은 이와 다를 수 있는 **미검증 폴백**이다. 분석에는 반드시 리플레이 옵션(`Rules.from_replay_options`)을 쓴다.
- 올클리어 기본값(`pc_garbage=10`, `pc_b2b=0`)은 문서 서술(Quick Play: 3줄 + B2B 2)과 다를 가능성이 높다. 리플레이 옵션으로 확정 전까지 미검증.
- `b2b_charging=[3,3]` 매핑은 문서 서술에서 역산한 값(엔진과 일치 확인, 키 정의 자체는 triangle 소스 기준).

# solver

빌드 경로 탐색, 커버리지, 개선 플레이 봇, 리플레이 비교. 순수 Python 3.10+ (표준 라이브러리 + `core/`)이며 새 런타임 의존성이 없다.
규칙 판정은 모두 `core/`(engine 소유)가 기준 구현이고, `solver/`는 그 위에 비트 보드 최적화를 올린다(`tests/test_*_vs_core.py` 차분 테스트로 동치를 확인).

## 실행
```
python -m solver compare file.ttrm --player NAME --round 0 --profile default --out out.json [--progress]
python -m solver coverage [--builds data/builds/builds.json] [--ids tki pco ...] [--ttrm file.ttrm --player NAME] --out coverage_report.json
python -m solver.verify_compare out.json           # replay_compare 독립 합법성 검증(core만 사용)
python -m solver.tune evaluate|search ...            # 가중치 평가/좌표 탐색(개발 도구)
python -m pytest solver/tests -q
```
UI 호출: `solver.compare.build_replay_compare(source, player, round_idx, progress_cb, cancel_event, profile="fast")` (`round_idx`는 0-기반, 취소 시 `solver.beam.Cancelled`).

## 모듈
| 파일 | 역할 |
|---|---|
| `evaluate.py`, `weights.json` | 보드 특징·가중치·항목별 기여도 (가중치는 합성 데이터로 보정한 초안, 미검증) |
| `bits.py`, `movegen.py` | 비트 행 보드, tier1(하드드롭)+tier2(core.reachable) 이동 생성 |
| `beam.py` | 루트 공정 빔서치(결정적), 프로파일 fast/default/deep |
| `bot.py`, `divergence.py`, `compare.py` | 고스트런(A), 내 상태 힌트(B), 분기점, `replay_compare/1` |
| `pathfind.py`, `coverage.py` | fumen 색칠 도해 -> 배치 분해 -> 순서 DAG -> 경로/커버리지, `coverage_report/1` |
| `verify_compare.py` | 독립 합법성 검증기 |
| `tune.py` | 가중치 좌표 탐색 |

## 실행 시간 예산 (실측: 4코어 샌드박스, CPython 3.13, 순수 Python)
| 작업 | 측정 | 비고 |
|---|---|---|
| 평가 `features`+`value` | 약 13µs/상태 | |
| 빔 노드 | 약 32µs | 이동 생성·공격·평가 포함 |
| 이동 생성 tier1 | 약 0.85µs/배치 | 하드드롭 비트 연산 |
| tier2 `core.reachable` | 1.1~1.8ms/호출 | `tier2_depth`와 (보드,피스) 캐시로 제한 |
| compare fast, 100수 | 고스트런 14.5s + 힌트 13.5s = 약 28s | 폭 16, 탐색당 약 4,800노드, 캐시 적중 33% |
| compare default, 100수 | 46.3s + 46.3s = 약 93s | 폭 60, 탐색당 약 13,400노드, 캐시 적중 48% |
| compare deep | 미측정 | 폭 200(대략 default의 3~4배로 추정) |
| 합성 케이스(10~25수) | fast 3.6~7s, default 13~21s | |
| coverage, 지원되는 21개 빌드 전체(49개 중, 나머지 28개는 unsupported) | 약 17s(Windows, 교차검증 포함) | 정확 DP + 전수 열거 교차검증(steps<=9). k=7 빌드(8단계)는 약 1s |
| coverage + 리플레이 큐 1개 | 약 12s | |
| 가중치 좌표 탐색 | 1 sweep(28평가, 12시드x40수) 약 6~7분(4코어) | 개발 시에만 |
시간 제한(`time_ms`)은 안전장치일 뿐이며 결정성은 노드 수 상한이 보장한다(발동하면 `bot_info.truncated=true`).

## 커버리지 정의와 한계
- 표준: 홀드 1개, 큐 전체를 아는 완전 정보, slack 0(빌드 밖 피스는 홀드에만 보관 -> 큐 k+1개까지 확인), 거울(S↔Z, L↔J) 합집합. 7-bag 정확 계산(프런티어 DP).
- 병기 값(`values`): `standard`(거울 없음), `mirror_union`, `mirror_union_harddrop_only`, `mirror_union_no_hold`, `first_bag_skip*`(첫 bag 7피스만, 빌드 밖 피스는 건너뜀).
- 목표 = fumen **한 페이지에 그려진 피스들**(색칠 도해)이며 그려지지 않은 마무리 피스(예: T)는 요구하지 않는다. 한 가지 배치 모양+거울만 센다.
  출처 공개 수치는 여러 변형(모양/대체 배치)을 합친 값이라 **계산값이 낮게 나오는 것이 정상**이다(하한에 가깝다).
- 도해 분해가 모호(변형 64개 초과)하거나, 정확 피복이 없거나, 피스 수가 10개를 넘거나, fumen이 없는/깨진 경우는 `method:"unsupported"`로 이유를 남기고 계산하지 않는다.
- 줄이 도중에 지워지는 빌드는 지형 변화를 시뮬레이션하지 않는다(`caveats`에 표시).

## 공개 수치와의 비교 (`python -m solver coverage --ids pco gamushiro-stacking dot-cannon`)
계산값은 "fumen 한 페이지의 한 가지 배치 모양 + 거울, 홀드 1, 큐 완전 정보, slack 0, 첫 bag"이다. 공개 수치를 맞추려 조정하지 않았다.

| 빌드 id | 공개 수치(출처, `verified:false`) | 계산값 (`values`) | 차이 설명 |
|---|---|---|---|
| `pco` | 92.46% (four.lol PCO 페이지, "시작 백 커버") | standard 21.11%, mirror_union **38.41%**, drop-only 19.84%, no-hold 2.38% (열거 1936/5040 일치) | 큰 격차(-54.05%p). fumen 6피스(J,Z,T,O,L,S 도해)에서 거울 한 쌍만 센다. 공개값은 PCO의 여러 변형 셋업과 I 홀드 마무리 등을 합친 값으로 보이나 **출처의 집계 방식은 확인하지 못했다.** 계산값은 하한이지 같은 양이 아니다. |
| `gamushiro-stacking` | 99.09% (**L→O PC 확률이지 커버리지가 아니므로 계산값과 비교 불가**; 요청에 적힌 값). builds.json에는 `1.0`("거울 병용 시 모든 첫 백", 출처 서술)만 있고 99.09%의 출처는 builds.json에서 찾지 못했다 | standard 83.33%, mirror_union **100%**, drop-only 91.67%, no-hold 45.00% (k=7, 8단계, DP=열거) | 99.09%는 다른 양(L→O PC율)이라 차이를 해석하지 않는다. 우리 계산은 `core.reachable`(터크·스핀·소프트드롭 허용)이며 하드드롭만이면 91.67%다. 동치 주장 불가. |
| `dot-cannon` | 4620/5040 = 91.67% (harddrop wiki, 표준형만) | **계산 불가** | builds.json에 fumen이 없다(`pages: []`, `verified:false`). `method:"unsupported", reason:"no fumen"`. 수치 재현 시도 없음. |

한 줄 요약: 3개 중 재계산 가능한 것은 2개이고, 둘 다 공개값과 같지 않다. 공개값과 맞았다고 주장하는 항목은 없다. 두 fumen 모두 `verified:false`(출처 페이지에서 얻었으나 solver가 출처와 독립 대조하지 않음) 상태다.

## `coverage_report/1` 최종 형식 (recommender의 `coverage.computed` 연결용)
```jsonc
{ "schema": "coverage_report/1", "generator": {"tool":"solver","version":"p3-0"},
  "items": [ {
    "build_id": "gamushiro-stacking", "status": "verified",   // builds.json status 사본
    "fumen_page": 0,
    "published": {"value": 1.0|null, "basis": "...", "source": "..."},   // builds.json coverage 사본(참고용, 점수에 쓰지 않음)
    "method": "exact_dp" | "unsupported",
    // unsupported: reason(문자열)과 value:null만 있고 아래 필드는 없다. 값을 0으로 취급하지 말고 "없음"으로 취급할 것.
    "reason": "no fumen | fumen decode failed... | color S: no exact cover... | N pieces > 10 | ...ambiguous...",
    // exact_dp:
    "k": 7, "pieces": {"J":1,...}, "variants": {"standard":1,"mirror":1},
    "value": 0.0..1.0,   // = values.mirror_union (requires.mirror_ok가 false면 values.standard)
    "values": { "standard", "mirror_union", "mirror_union_harddrop_only", "mirror_union_no_hold",
                "first_bag_skip", "first_bag_skip_mirror_union" },   // 모두 0..1 확률
    "n_queues": 5040 | null,   // 단일 bag(steps<=7)일 때만 5040
    "assumptions": {"hold":1,"mirror":bool,"slack":0,"preview":"full","reach":"core.reachable","steps":k+1,"scope":"..."},
    "caveats": ["N full row(s) in target: mid-build line clears are not simulated", "multi-page fumen: only the selected page is the target"],
    "cross_check": {"enumerated": float, "matches_dp": bool, "enumerated_ok": int, "of": 5040},  // enumerated_ok/of는 steps<=7만. steps<=9에서 수행, 10 이상이면 생략
    "delta_vs_published": float,  // value-published.value, published가 있을 때만
    "user_queues": {"all": {"hits","windows","rate"}, "bag_aligned": {...}}  // --ttrm 지정 시에만
  } ] }
```
- 연결 권고: `coverage.computed = item.value`, `assumptions = item.assumptions`로 옮기고 `method=="exact_dp"`이고 `cross_check.matches_dp != false`일 때만 사용. `caveats`는 근거 문구에 그대로 인용. `unsupported`면 computed는 null.
- `value`는 **하한 성격**이다(위 정의 참고). `published.value`와 직접 비교하거나 합산하지 말고 둘 다 보여줄 것.
- `status`가 `unverified`인 빌드의 fumen은 solver가 검증하지 않았다. 계산값도 "fumen이 맞다면"이라는 조건이 붙는다.

## 봇 가중치 (w1-synthetic) — UNVERIFIED
`weights.json`은 고정 가비지 일정의 합성 시드 7-bag 큐에서 `python -m solver.tune search` 1회 스윕으로 보정했다. 바뀐 값은 `state.holes`(-18→-28.8), `state.height_excess`(-1.0→-0.5), `state.tsd_ready`(14→7) 셋뿐이다. **합성 데이터로만 보정했고 실제 리플레이/TETR.IO 성능은 UNVERIFIED**이다. 봇이 사람이나 실제 TETR.IO보다 낫다는 근거가 아니다.

### 리그 규칙(485076d) 이후 재측정 (2026-12-01)
같은 도구(`python -m solver.tune evaluate`, tune 프로파일 폭10/깊이5/노드 2500, 40피스, 노드 상한으로 결정적)로 측정했다. 규칙은 `Rules()` 기본값(리그: all-mini+, B2B 충전 4/3, 특수 보너스, 올클리어 5줄+B2B 1)과 비교용 `LEGACY_DEFAULTS`.

| 가중치 / 규칙 | 시드 | 공격/피스 | 평균 구멍 | 사망 | 점수 |
|---|---|---|---|---|---|
| w1 / LEGACY (이전 기준) | train 12 | 0.367 | 0.33 | 0 | 14.5 |
| w1 / LEGACY | holdout 8 | 0.347 | 1.25 | 0 | 13.25 |
| w1 / 리그 (before) | train 12 | 0.385 | 0.33 | 0 | 15.25 |
| w1 / 리그 (before) | holdout 8 | 0.350 | 1.25 | 0 | 13.375 |
| 리그 재탐색 (after) | train 12 | 0.385 | 0.33 | 0 | 15.25 |
| 리그 재탐색 (after) | holdout 8 | 0.350 | 1.25 | 0 | 13.375 |

리그 기본값으로 `tune search` 1스윕(28평가)을 다시 돌렸으나 train 점수를 올리는 후보가 없어(15.25 유지) **가중치를 교체하지 않았다**(버전 `w1-synthetic-2026-12-01` 유지). 규칙 변경에 따른 합성 지표 변화는 미미하다(공격/피스 +0.003~+0.018). 실제 리플레이(`samples/my_replays`) 시작 위치 검증은 기존 도구가 지원하지 않아 하지 않았다. 공격/피스는 여전히 0.35 안팎이다.

### 실제 리플레이 시작 위치로 재보정 시도 (2026-12-01) — 가중치 교체 안 함, UNVERIFIED
`python -m solver.tune evaluate|search --source replays --dir samples/my_replays`: 실제 리그 리플레이 라운드의 실제 큐(40피스)와 그 라운드에서 해당 플레이어가 받은 실제 가비지 일정을 빈 보드의 봇에 입력한다(`core.replay.extract_rounds`, queue_check=match, 40피스 이상인 라운드만, 파일당 앞쪽 2개). 디렉터리가 없으면 합성 소스로 폴백한다(CI 영향 없음). 중반 보드 시작은 구현하지 않았다(큐+가비지, 피스 0부터만). 리그 `Rules()`, tune 프로파일(노드 상한, 결정적).
파일(이름순 p01..p10)을 파일 단위로 분할: p03, p06, p09는 홀드아웃(6라운드), 나머지 7파일은 train(14라운드).

| 가중치 | 데이터 | 공격/피스 | 사망 | 평균 구멍 | 점수 |
|---|---|---|---|---|---|
| w1 (before) | 리플레이 train 14 | 0.298 | 1 | 1.50 | 5.89 |
| w1 (before) | 리플레이 holdout 6 | 0.379 | 0 | 1.33 | 14.00 |
| 재탐색 후보 (train 탐색, 28평가, 12.4분) | 리플레이 train 14 | 0.359 | 0 | 0.57 | 14.07 |
| 재탐색 후보 | 리플레이 holdout 6 | 0.356 | 1 | 3.00 | 1.00 |
| w1 (before) | 합성 holdout 8 | 0.350 | 0 | 1.25 | 13.375 |
| 재탐색 후보 | 합성 holdout 8 | 0.331 | 0 | 1.38 | 12.19 |

후보는 train 점수만 올렸고(5.89→14.07; reward.attack x1.6, plain_single/double x0.5, overhang x1.6, bumpiness x0.5→x1.6 등 변경) 리플레이 홀드아웃과 합성 홀드아웃 모두 나빠져 **교체하지 않았다**. w1 유지(`bot_level.attack_per_piece`=0.35 유지). 한계(UNVERIFIED): 라운드 20개는 표본이 작고 홀드아웃 6라운드(3파일)는 분산이 커서 개선/악화 어느 쪽도 일반화를 보장하지 않으며, 타인 리플레이이고 상대 가비지 일정은 해당 플레이어의 실제 진행 기준이라 봇의 행동에 반응하지 않는다. 봇이 사람이나 실제 TETR.IO보다 낫다는 근거가 아니다.

## Cold Clear 어댑터 (UNVERIFIED)
`training.cold_clear_engine.best_move()`는 Cold Clear(`lib/cold_clear.dll`, `libcold_clear.so`, `libcold_clear.dylib`)를 시도하고, 라이브러리가 없거나 자체 점검에 실패하거나 불법 수를 내면 내장 빔서치로 폴백한다. 라이브러리 없음/가짜 라이브러리로만 테스트했고 실제 라이브러리로는 실행하지 못했다. 홀드 초기화는 미구현이며 ABI·구조체 배치는 가정이다. 아직 호출하는 모듈이 없다.

## 새 빌드 발굴 `solver.discover` (UNREVIEWED)
```
python -m solver.discover [--builds data/builds/builds.json] [--max-nodes 400000] [--n 5] [--out solver/discovered_builds.json] [--report solver/discovery_report.md]
```
- 탐색: T가 아래를 향한 TSD 슬롯(열 c=1..8)을 고정하고 아래 두 줄 16칸을 T를 뺀 서로 다른 피스(I O S Z L J)로 정확 피복한 뒤, 위쪽(줄 2 이상, 높이 4 이하)에 피스를 최대 2개 더 얹는다(총 5~6피스). 난수 없이 고정 순서로 열거하며 노드 수 상한(`MAX_NODES`)이 결정성을 보장한다(상한에 닿으면 `stats.truncated=true`).
- 필터: 완성 스택 위에서 `core.reachable`로 T가 `spin=="full"`이고 2줄을 지우는 수가 있어야 한다(출력 종류 TSD). 모양(좌우 거울·색 무시 점유 포함)이 `builds.json` 어떤 fumen 페이지와 같거나 후보끼리 같으면 버린다.
- 점수/확정: 정확 DP(`solver.coverage`)로 점수를 매겨 `mirror_union >= 0.30`인 상위 후보를 `coverage.compute_build`(열거 교차검증 포함)로 확정한다. `exact_dp`가 아니거나 `cross_check.matches_dp`가 true가 아니면 버린다. fumen은 `core.fumen.encode`로 만들고 decode 왕복을 확인한다.
- 출력: `discovered_builds.json`(`builds/1` 항목 + `family`/`generator` 필드, 최상위 `dt_probe`, `status:"unverified"`, `fumen.verified:false`, `coverage.kind:"computed"`, `coverage.source:"computed"`, `coverage.report`에 `coverage_report/1` 값) + `discovery_report.md`. `data/builds/`에는 쓰지 않는다(승격은 researcher).
- **검토되지 않은 후보다.** `verified:false`는 solver가 계산했다는 뜻이지 플레이 가치·후속 연결·공격량을 검증했다는 뜻이 아니다. 커버리지는 위 정의의 하한(도해 한 모양+거울)이다.
- 계열(`family`, 항목 최상위 필드; `generator.id`로 재현): `tsd`(`discover.tsd-slot.v1`, 위 설명), `tst`(`discover.tst-slot.v1`), `dt`(`discover.dt-probe.v1`, 엔트리 없음), `pc`(`discover.pc-shape.v1`, 아래). id는 tsd `disc-<해시>`(기존 그대로), tst `disc-tst-<해시>`, pc `disc-pc-<해시>`.
- **TST 계열**: 세로 T가 줄 0~2를 모두 지나는 슬롯(3칸 막대 열 0~4, 나머지는 거울로 동치)을 고정하고 나머지 26칸을 T 제외 피스로 정확 피복한다. 26칸은 6종 피스 1개씩(24칸)으로 안 되므로 같은 피스를 최대 2개까지 허용(2 bag, 총 7~8피스; k+1=9가 열거 교차검증 상한 `enumerate_exact`의 한계)하고 줄 3 이상에만 놓인 지붕 피스 1개를 더할 수 있다(높이 5). 슬롯마다 노드 상한 `TST_NODES`=200k. 값싼 필요조건(슬롯 열 위 줄 3/4에 칸이 있음; 세로 T가 위에서 그냥 떨어질 수 없음)을 통과한 스택만 `core.reachable`로 확인해 `spin=="full"`이고 3줄을 지우는 수가 있는 것만 남긴다(TST 킥). 이 필요조건 때문에 열거는 완전하지 않다. 중복 제거는 기존 빌드와는 모양(거울 포함), 후보끼리는 색 키(같은 모양도 피스 배정이 다르면 커버리지가 달라서). 점수는 열거 순서 앞 20개(`TST_SCORE_POOL`)만 매기고 커버리지 > 1e-4 인 상위 3개를 compute_build(교차검증)로 확정한다. 8피스라 커버리지가 낮다(mirror_union 0.03~0.05, drop-only/no-hold는 0에 가깝다). T 피스는 요구하지 않으므로 실제 성공률은 더 낮다.
- **DT 계열(정확 열거 불가)**: TSD 바닥 16칸 + TST 26칸 = 최소 42칸 = 11피스(k+1=12)라 교차검증 상한 9를 넘는다. 대신 (1) TST 후보 스택 아래에 TSD 바닥 두 줄(슬롯 열 c=1..8)을 깔고 `dt_sequence`(core.reachable로 TSD(spin full, 2줄) -> 줄 제거 보드에서 TST(spin full, 3줄))를 시뮬레이션하고, (2) TSD 후보 스택 자체 위에서도 TST가 이어지는지 검사한다. 이어지는 보드는 `dt_probe`(회색 칸 fumen, 커버리지 없음)에만 나오고 `builds`에는 들어가지 않는다. 결과(실행 stats): `dt_sequences`, `dt_from_tsd_found`.
- **PC 계열(모양 고정 모델, `solver/pc.py`, `family:"pc"`, `discover.pc-shape.v1`)**: 값은 **"이 7피스 모양으로 PC에 도달 가능한 큐의 비율"이며 제한 없는 PC율이 아니다. 공개 PC 수치(PCO 92.46% 등)와 같은 양이라고 주장하지 않는다.** 정의: 7피스 모양(I O T S Z L J 각 1개, 28칸, 줄 제거 없음, 높이 4 이하, 모든 줄에 빈칸)을 빈 보드에 `solver.pathfind` DAG 순서로 놓은 뒤 이어서 임의의 3피스를 `core.reachable`(tier1/tier2) 이동과 실제 줄 제거로 놓아 보드가 비면(4줄 PC, 총 10피스) 성공. 큐는 7-bag 앞 11피스(첫 bag 7 + 다음 bag 앞 4), 홀드 1, 완전 정보, slack 0, 거울 합집합, `coverage.coverage_exact`와 같은 bag 상태 DP. 제한 없는 전수 PC 탐색(큐 하나에 30초 이상 걸리는 것을 확인하지는 못했다. 첫 측정은 버그 코드라 근거로 쓰지 않음)은 시도하지 않았다. 탐색: 구멍 12칸 = 겹치지 않는 테트로미노 3개의 합집합(모든 줄에 구멍, 남은 28칸의 연결 영역 크기 %4==0)을 모두 만들고, 고정 의사난수 순서로 앞 `PC_TILE_MAX`(40000)개에만 남은 28칸의 I,O,T,S,Z,L,J 1개씩 정확 피복을 시도한다. 피복 가능한 것 중 구멍을 피복하는 피스 종류 조합 수(기하 대리 점수, 도달성 미반영)가 큰 `PC_POOL`(16)개를 `pc.shape_coverage`(정확 DP)로 계산해 `mirror_union >= 0.01`인 것을 값 내림차순으로 교차검증 불일치가 0인 `PC_N_OUT`(4)개까지 낸다. **교차검증은 전수 일치가 아니다**: 5040 열거 상한(k+1<=9)을 넘으므로, 고정 시드 무작위 11피스 큐 표본(`PC_XCHECK_N`=300, 후보 항목 `cross_check.n`)에서 `PCModel` 판정과 독립 DFS(`core.movegen.reachable`만 사용, `solver.movegen`/DAG 미사용)를 큐별로 비교해 불일치 0을 요구한다(`pc.xcheck`). 후보 모양이 표준 PC 오프너인지는 UNVERIFIED이며, 기존 빌드 DB와 모양이 같은 후보는 버린다. 저장된 PC 후보 4개에 대해 별도로 시드 77, 후보당 큐 3000개(수동 실행, `pc.xcheck(fumen, 3000, seed=77)`)로도 비교했고 불일치 0이었다(성공 표본 DP=독립: 1017/549/593/499). 이것도 전수 일치가 아니다. 실행 시간(이 기기, 다른 프로세스 부하 있음): PC 구멍 집합 70만개 생성+피복 시도 4만개 약 36~56초, 후보 16개 정확 DP 약 100초(후보당 약 6초), 표본 교차검증 300개 약 30~70초/후보. discover 전체 약 4.5~5분.
- 실행 시간 예산(4코어급 Windows, CPython 3.12): TSD 열거 약 1.6k노드/0.6초 + 확정 약 10초, TST 열거 약 35만 노드/60초(스택 9만개) + 확정 약 40초(20개 점수 + 3개 compute_build, 8피스는 개당 약 2초), DT 1초 미만. 전체 약 2분(stats.total_s). 기기가 바쁘면(다른 프로세스와 경합 시 383초 측정) TST 탐색이 시간 안전장치 `TIME_MS`에 닿아 `tst_truncated=true`가 될 수 있고 이때만 결과가 기기 속도에 의존한다(그 측정에서도 후보 29개·확정 3개는 동일). 노드 상한은 정상 실행에서 닿지 않는다. 시간 안전장치 `TIME_MS`=240s.
- 한계: TSD는 한 슬롯 계열, TST는 위 필요조건 계열만, DT는 프로브, PC는 7피스 모양 고정 모델만. T를 포함한 도해, 줄이 도중에 지워지는 빌드, 다른 T-스핀 형태는 탐색하지 않는다.

## 추천용 큐 적합도 (`solver/queue_fit.py`)
`lab_server /api/recommend` 가 `agg.json` 의 `sources`(.ttrm 경로)에서 최근 20판(`MAX_QUEUES`)의 큐를 `core.replay.extract_rounds` 로 뽑아 `queue_fit(builds, queues)` 에 넘긴다.
판 하나 = 큐 앞(offset 0)에서 홀드 1개·거울 합집합 표준 모델로 빌드를 완성할 수 있으면 '가능'. 결과 `{build_id: 가능한 판/사용한 판}` 은 `recommend(queue_coverage=, queue_meta=)` 로 가고 근거 문구는 "내 최근 N판 중 X% 가능"(evidence: `n_queues`, `n_possible`).
fumen 없음/분해 불가 빌드와 시간 예산(30s) 초과 빌드는 결과에서 빠진다(0 아님) -> 그 빌드는 큐 가중치 제외 + caveat. 큐가 하나도 없으면(`sources` 없음/파일 삭제) `queue_coverage=None`, 응답 `queue_info.active=false`.
비용: 지원 29개 빌드 x 20판 약 5s(빌드 모델 구성이 대부분, 프로세스 내 캐시라 두 번째부터는 판 수만큼만).

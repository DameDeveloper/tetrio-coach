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
| `pc.py` | PC: 10x4 피복 열거, 줄 제거를 시뮬레이션하는 피복 DAG(`PCTarget`), 독립 전수 탐색(`solve`), 열거 교차검증(`enumerate_queues`) |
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

## 평가 특징 추가 시도 (Stage 2, 2026-12-02) — 음성 결과, 코드 미채택, UNVERIFIED
w1에 선택 특징(콤보 이어가기 `combo_keep`/`combo_len`, PC 가능 모양 `pc_ready`, 일반 T-슬롯 `tslot_any`, B2B 서지 `b2b_high`)을 더해 `solver.bench`로 재봤으나 **개선이 없어 코드를 채택하지 않았다**(가중치 키가 없으면 0인 방식이라 w1 출력은 비트 단위로 같음을 확인했으나, 쓰이지 않는 코드를 핫패스에 남기지 않기로 함).
합성 periodic, `fast`, w1 대비 대응, 시드 5000~ (평균 차이, 95% CI): combo 12x150 +0.001 (-0.021~+0.023), pc_ready 12x150 -0.015 (-0.039~+0.011), tslot_any 12x150 +0.008 (-0.018~+0.039) / 24x300 -0.001 (-0.016~+0.014, 11승 13패), b2b_high 12x150 0.000(b2b>3이 거의 안 나와 무효). 세 특징이 연속 +0.02 미만이라 중단 규칙에 따라 중단했다.
한계: 가중치는 손으로 고른 값 하나씩이라 "소진"은 그 값에서만 성립한다(UNVERIFIED). 가비지 다운스택 특징은 탐색이 가비지 줄을 추적하지 않아 만들지 않았다. 12x150 1차 측정은 최소 검출 차이가 약 0.04로 거칠다. 합성 수치이며 TETR.IO 실제 성능이 아니다. 결론: 특징 추가보다 가중치 재학습(Stage 3)과 탐색 깊이/난이도(Stage 4)를 먼저 본다.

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
- 계열(`family`, 항목 최상위 필드; `generator.id`로 재현): `tsd`(`discover.tsd-slot.v1`, 위 설명), `tst`(`discover.tst-slot.v1`), `dt`(`discover.dt-probe.v2`, 커버리지 null 항목), `pc`(`discover.pc-tiling.v1`). id는 tsd `disc-<해시>`(기존 그대로), tst `disc-tst-<해시>`, pc `disc-pc-<해시>`, dt `disc-dt-<해시>`.
- **TST 계열**: 세로 T가 줄 0~2를 모두 지나는 슬롯(3칸 막대 열 0~4, 나머지는 거울로 동치)을 고정하고 나머지 26칸을 T 제외 피스로 정확 피복한다. 26칸은 6종 피스 1개씩(24칸)으로 안 되므로 같은 피스를 최대 2개까지 허용(2 bag, 총 7~8피스; k+1=9가 열거 교차검증 상한 `enumerate_exact`의 한계)하고 줄 3 이상에만 놓인 지붕 피스 1개를 더할 수 있다(높이 5). 슬롯마다 노드 상한 `TST_NODES`=200k. 값싼 필요조건(슬롯 열 위 줄 3/4에 칸이 있음; 세로 T가 위에서 그냥 떨어질 수 없음)을 통과한 스택만 `core.reachable`로 확인해 `spin=="full"`이고 3줄을 지우는 수가 있는 것만 남긴다(TST 킥). 이 필요조건 때문에 열거는 완전하지 않다. 중복 제거는 기존 빌드와는 모양(거울 포함), 후보끼리는 색 키(같은 모양도 피스 배정이 다르면 커버리지가 달라서). 점수는 열거 순서 앞 20개(`TST_SCORE_POOL`)만 매기고 커버리지 > 1e-4 인 상위 3개를 compute_build(교차검증)로 확정한다. 8피스라 커버리지가 낮다(mirror_union 0.03~0.05, drop-only/no-hold는 0에 가깝다). T 피스는 요구하지 않으므로 실제 성공률은 더 낮다.
- **DT 계열(정확 열거 불가, 프로브)**: TSD 두 줄(16칸) + TST 26칸 = 최소 11피스 + T 2개(k+1>=13)라 교차검증 상한 9를 넘고 `solver.pathfind`는 줄 제거를 시뮬레이션하지 않아 커버리지는 만들 수 없다(null, 0 아님). 프로브(`dt_probe`)는 TST 후보 스택의 0~`DT_MAX_H`(=4)번째 줄 사이에 TSD 두 줄(슬롯 열 c=1..8, T 아래/위 방향)을 끼워 `dt_sequence`(core.reachable로 TSD(spin full, 2줄) -> TST(spin full, 3줄))가 이어지고 TSD가 끼운 두 줄만 지워 원래 TST 스택으로 돌아오는 보드를 센다. **예전 프로브가 0개였던 원인**: TSD 두 줄을 항상 맨 아래(h=0)에 깔았는데 TST 스택은 슬롯 열 위(줄 3/4)가 막혀 있고 다른 열은 줄 2까지 차 있어 T가 바닥 TSD 슬롯으로 들어갈 길이 없다(h=0은 지금도 0개, h>=1에서만 나온다). 실행 결과 `stats.dt_sequences`=270(스택 종류별 대표 5개가 `dt_probe`, 앞 3개가 커버리지 null인 builds 항목). 피스 분해·T 포함 피스 수 요구는 없고 회색 칸은 TSD 두 줄이다.
- **PC 계열(`solver/pc.py`)**: 모든 PC는 10x4 직사각형의 테트로미노 피복이다(칸은 줄 사이를 이동하지 않고 지워진 줄만 사라진다). 따라서 후보 = 피복 하나(+거울). `pc.enumerate_tilings()`가 같은 종류 최대 2개인 10피스 피복 47,700개를 고정 순서로 전부 열거한다(약 12초). `pc.PCTarget`은 피복의 배치 순서 DAG이며 **줄 제거를 시뮬레이션**한다(가득 찬 줄은 지우고 위를 내려 `core.reachable`/하드드롭으로 도달성 확인; `pathfind.Target`과 같은 인터페이스라 `coverage.Model`/`coverage_exact`가 그대로 쓴다). 큐 11개(10피스 + 홀드 1개), 홀드 1, 완전 정보, slack 0, 7-bag 정확 DP. 고정 간격 표본 `PC_SAMPLE`=200개를 하드드롭 간선만으로 점수(약 0.2~0.5초/개) -> 상위 `PC_POOL`=8개를 tier2 포함 전체 DAG로 재점수 -> 상위 `PC_N_OUT`=4개를 `pc.enumerate_queues`(가지치기 전수 열거, 메모 없음; 약 5초/개)와 대조해 일치(`matches_dp`)할 때만 확정한다. 점수는 표본이라 **최선의 PC 피복이라는 보장은 없다**.
  - 교차검증: (1) `pc.solve`는 피복 없이 큐에서 줄 제거 포함 전수 탐색하는 독립 구현이며(높이 `H-지운 줄` 가지치기와 셀 수 필요조건; `H=4` 제한은 10피스 PC에 대해 정확: 칸은 줄 사이를 이동하지 않아 칸이 있는 줄이 5개면 불가), 2줄 PC(5피스)에서 모든 피복의 합집합 DAG 모델과 시드 고정 무작위 6피스열 1,500개를 비교해 불일치 0, 양성 117개였다(테스트는 200개). (2) DP == 열거(11피스열). (3) 자명한 정답: O 5개 = 10x2 PC, 세로 I 10개 = 10x4 PC, O 4개는 PC 아님. 4줄 PC 피복 개수와 "첫 bag 전부 PC 가능" 같은 외부 수치는 출처를 확인하지 못해 인용하지 않는다.
  - 값은 **하한**이다: 이 한 피복(+거울)만 세고, 같은 PC를 만드는 다른 피복·10피스 초과 PC(예: 15피스 6줄)·홀드를 쓰지 않는 다른 형태는 세지 않는다. 결과 mirror_union 0.12~0.17(표준 0.07~0.10, drop-only 0.04~0.08, no-hold 0.01). 실제 TETR.IO와의 일치는 UNVERIFIED이고 `fumen`은 채운 직사각형이라 같은 색 이웃이 모호하므로 정확한 분해는 `coverage.report.tiling`이 기준이다.
- 실행 시간 예산(4코어급 Windows, CPython 3.12): TSD 열거 약 1.6k노드/0.6초 + 확정 약 10초, TST 열거 약 35만 노드/60초(스택 9만개) + 확정 약 40초(20개 점수 + 3개 compute_build, 8피스는 개당 약 2초), DT 프로브 약 5초(2,320개 시뮬레이션), PC 약 100초(피복 열거 12초 + 표본 200개 점수 + 상위 8개 재점수 + 열거 교차검증 4개). 전체 약 2~3.5분(stats.total_s; 2026-12-02 측정 194초, 다른 작업과 겹치면 더 걸림). 기기가 바쁘면(다른 프로세스와 경합 시 383초 측정) TST 탐색이 시간 안전장치 `TIME_MS`에 닿아 `tst_truncated=true`가 될 수 있고 이때만 결과가 기기 속도에 의존한다(그 측정에서도 후보 29개·확정 3개는 동일). 노드 상한은 정상 실행에서 닿지 않는다. 시간 안전장치 `TIME_MS`=240s.
- 한계: TSD는 한 슬롯 계열, TST는 위 필요조건 계열만, DT는 프로브(커버리지 null), PC는 피복 하나(+거울)만 세는 하한이고 표본 점수. T를 포함한 도해, 줄이 도중에 지워지는 빌드, 다른 T-스핀 형태는 탐색하지 않는다.

## 추천용 큐 적합도 (`solver/queue_fit.py`)
`lab_server /api/recommend` 가 `agg.json` 의 `sources`(.ttrm 경로)에서 최근 20판(`MAX_QUEUES`)의 큐를 `core.replay.extract_rounds` 로 뽑아 `queue_fit(builds, queues)` 에 넘긴다.
판 하나 = 큐 앞(offset 0)에서 홀드 1개·거울 합집합 표준 모델로 빌드를 완성할 수 있으면 '가능'. 결과 `{build_id: 가능한 판/사용한 판}` 은 `recommend(queue_coverage=, queue_meta=)` 로 가고 근거 문구는 "내 최근 N판 중 X% 가능"(evidence: `n_queues`, `n_possible`).
fumen 없음/분해 불가 빌드와 시간 예산(30s) 초과 빌드는 결과에서 빠진다(0 아님) -> 그 빌드는 큐 가중치 제외 + caveat. 큐가 하나도 없으면(`sources` 없음/파일 삭제) `queue_coverage=None`, 응답 `queue_info.active=false`.
비용: 지원 29개 빌드 x 20판 약 5s(빌드 모델 구성이 대부분, 프로세스 내 캐시라 두 번째부터는 판 수만큼만).

## 측정 도구 `solver.bench` (2026-12-02, 합성/리플레이 시뮬레이션 기준 — UNVERIFIED, 실제 TETR.IO 성능이 아님)
봇을 바꿨을 때 +0.03~0.05 APP 차이가 잡음인지 구분하고, 같은 시나리오에서 사람 APP와 비교하는 도구다. 봇 동작·가중치·`beam.PROFILES`·`tune` 동작은 바꾸지 않는다(`tune.garbage_schedule`과 같은 가비지 규칙만 따로 구현).
```
python -m solver.bench run --source synthetic --pieces 300 --n-seeds 24 --garbage periodic --out a.json   # 합성 장기 런
python -m solver.bench run --source synthetic --pieces 300 --n-seeds 24 --garbage none --out a0.json
python -m solver.bench run --source replays --dir samples/my_replays --pieces 150 --out r.json           # 실제 큐+실제 가비지 일정
python -m solver.bench compare a.json b.json                                                              # 같은 시나리오끼리 대응 비교
```
옵션: `--weights`(기본 `solver/weights.json`), `--profile`(기본 `fast`), `--seeds`/`--n-seeds`(기본 5000부터 24개), `--garbage-every`/`--garbage-max`(기본 7피스마다 1~3줄), `--min-pieces`(리플레이 라운드 최소 길이, 기본 30), `--procs`. 결정적(부트스트랩은 고정 시드)이며 ProcessPoolExecutor(Windows spawn 안전). `--out` 기본값은 저장소 밖 시스템 임시 폴더(`.../tetrio_coach_bench_out/`); `samples/bench_out/`은 `.gitignore`에 없으므로 쓰지 않는다. 디렉터리가 없으면 리플레이 소스는 메시지를 내고 건너뛴다.

**시나리오.** 합성: 7-bag 큐 + `periodic`(또는 `none`) 가비지, 빈 보드에서 N피스. 리플레이: 각 라운드의 실제 큐와 해당 플레이어가 받은 실제 가비지 일정을 `min(라운드 길이, --pieces)` 피스 동안 빈 보드의 봇에 입력(`queue_check=match`, 길이 >= `--min-pieces`, 피스 수 통계 불일치 라운드 제외). 상대 공격 타이밍·캔슬은 재현하지 않고 봇 행동에 상대가 반응하지 않는다. `top_`/`mid_` 파일은 파일명의 닉네임과 일치하는 항목(그 플레이어 본인)만 쓰고(메모리에서만 비교), 특정 못 하면 파일째 건너뛴다. `ln_` 파일은 파일명에 닉네임이 없어 라운드의 두 플레이어 항목을 모두 쓴다(같은 판의 두 항목은 독립이 아님). 출력에는 접두 라벨(`top`/`mid`/`ln`)과 익명 id(`p01r2e1` = 정렬 순번 p01, 라운드 2, 항목 1)만 나오고 닉네임/경로/플레이어 이름은 어디에도 쓰지 않는다.

**지표(런마다 → 집계).** `app` = 총 공격 / 놓은 피스 수(공격은 `attack`, 상쇄 후 `sent`가 아님; 사람도 같은 시뮬레이터 값). 집계 `app_mean`은 런별 APP의 평균(+부트스트랩 95% CI, 2000회), `app_pooled`는 합/합. `deaths`, `survival_pieces_mean`(죽기 전까지 놓은 피스), `avg_holes`/`avg_max_h`(마지막 보드), `avg_peak_h`(런 중 최고 높이), `tspins_per_run`(줄을 지운 스핀 — all-mini+ 포함, T 한정 아님), `b2b_clears_per_run`(락 후 b2b>=1로 줄 지운 횟수), `max_combo_mean`, `pcs_total`, `cpu_s_per_piece`(탐색의 `time.process_time`, 벽시계 아님; 병렬 실행에서도 프로세스별 CPU라 비교적 안정이지만 기기 부하·하이퍼스레딩에 약간 흔들린다). 리플레이는 `human_app_mean`(같은 구간에서 사람이 실제 보낸 공격/피스; 봇이 죽어 짧아지면 사람도 앞 같은 피스 수만)과 `bot_minus_human`(대응 차이, CI, 부호 검정)을 낸다. `cpu_s`만 실행마다 달라지는 필드다.

**`compare`.** 같은 시나리오 집합(id, 목표 피스 수, 큐+가비지 해시)과 `harness`/`source`/`pieces`/`garbage`/`rules`가 같아야 한다(다르면 거부, 종료 코드 2). 가중치/프로파일은 달라도 된다. 출력: 대응 평균 차이, 대응 부트스트랩 95% CI, 부호 검정(동률 제외 정확 이항, 양측), 차이의 sd, `mdd80`(= 2.80 x sd / sqrt(n): 알파 0.05 양측·검정력 80%로 신뢰할 수 있는 최소 차이, 정규 근사).

### 현재 봇 기준선 (w1 `w1-synthetic-2026-12-01`, 프로파일 `fast`, `Rules()` 리그 기본값; 이 기기에서 측정, 합성/UNVERIFIED)
| 소스 | 런 | 피스 | APP (95% CI) | 시드간 sd | 사망 | 평균 구멍 | 평균 최종/최고 높이 | b2b 지움/런 | PC 합 | CPU s/피스 |
|---|---|---|---|---|---|---|---|---|---|---|
| 합성 periodic | 24 시드 | 300 | 0.469 (0.457~0.481) | 0.031 | 0 | 0.83 | 4.9 / 12.8 | 1.29 | 7 | 0.174 |
| 합성 none | 24 시드 | 300 | 0.291 (0.278~0.304) | 0.033 | 0 | 0.54 | 5.6 / 12.0 | 2.29 | 36 | 0.157 |

리플레이(실제 큐+실제 가비지, 최대 150피스, 라운드 229개; 같은 구간 사람 APP는 같은 시뮬레이터 값):
| 라벨 | 라운드 | 봇 APP (95% CI) | 사람 APP (95% CI) | 봇-사람 (95% CI) | 봇이 이긴 라운드 | 사망 |
|---|---|---|---|---|---|---|
| top | 52 | 0.449 (0.421~0.478) | 0.906 (0.861~0.949) | -0.458 (-0.498~-0.415) | 1 | 1 |
| mid | 17 | 0.424 (0.352~0.493) | 0.296 (0.256~0.337) | +0.127 (+0.043~+0.203) | 13 | 0 |
| ln | 160 | 0.479 (0.460~0.498) | 0.488 (0.465~0.509) | -0.009 (-0.037~+0.019) | 78 | 2 |
| 전체 | 229 | 0.468 (0.453~0.484) | 0.569 (0.540~0.601) | -0.101 (-0.136~-0.068) | 92 | 3 |

참고: 티어 목표(APM/(PPS*60), `training/models/tier_benchmarks_all.json`) A+ 0.412, S 0.475, SS 0.647, U 0.722, X 0.773.

### 잡음 바닥 (합성 periodic 300피스 x 24시드)
- 시드간 sd 약 0.031(런별 APP). 평균의 95% CI 반폭 약 0.012. 비대응(독립 비교) 최소 검출 차이 = 2.8 x 0.031 x sqrt(2/24) ≈ 0.025.
- 대응 비교: 가중치 `state.bumpiness` x1.05 변형(임시 파일, `weights.json`은 그대로)을 같은 24시드로 비교하면 차이의 sd = 0.0385, 평균 차이 +0.005(CI -0.010~+0.020, 부호 검정 p=0.68), `mdd80` = 0.022. 작은 가중치 변경은 탐색 경로를 바꿔 시드별 결과가 거의 상관되지 않으므로 대응이 비대응보다 크게 낫지 않다.
- 따라서 n=24 시드 x 300피스에서는 **약 +0.025 이상이어야 믿을 수 있고**, +0.03~0.05 개선은 잡히지만 그보다 작은 개선은 시드를 늘려야 한다(`mdd`는 sqrt(n)에 반비례: 시드 48이면 약 0.016). 실제 변경 하나로 검증: 프로파일 `fast_prune`(CPU 30% 절감 옵트인)을 같은 24시드로 비교하면 평균 차이 -0.036(CI -0.049~-0.023, 21승 3패, p=0.0003, sd 0.0325, mdd80 0.019, CPU 0.174→0.122 s/피스)로 +-0.03대 차이도 분리된다. 합성 50피스 `tune` 측정(sd 0.02~0.04, n 8~12)은 같은 방식으로 환산하면 mdd 약 0.04~0.06이다.

### 주의
- 모든 수치는 합성 큐/가비지 또는 리플레이 큐+가비지를 빈 보드의 봇에 입력한 시뮬레이션이다. 가비지 상쇄·상대 공격 타이밍이 없고 공격은 총 공격이라 TETR.IO의 실제 APP와 같지 않다. 합성 periodic APP(0.47)가 none(0.29)보다 높은 원인은 분리해 확인하지 않았다(UNVERIFIED; 가비지 정리 콤보가 총 공격으로 잡히는 효과일 가능성). periodic과 none 수치를 서로 비교하지 말고, 같은 모드끼리만 비교할 것. 봇이 사람/TETR.IO보다 낫다는 근거가 아니다.
- 리플레이 라운드 수는 `top` 52, `mid` 17로 작다(`mid` 비교는 CI가 넓다). `ln` 두 플레이어 항목은 같은 판이라 독립이 아니다. 라벨은 파일명 접두일 뿐 실제 실력 등급 보증이 아니다. 사람의 라운드는 150피스 이전에 끝나기도 해 구간이 짧다(평균 약 99피스).
- 필터: 큐 일치 판정이 `match`인 라운드만 쓰므로 일부 라운드는 빠진다. 시작 위치는 항상 빈 보드(사람이 받던 가비지 위 보드를 재구성하지 않음).
- 봇이 죽으면 그 시점까지의 APP만 계산한다(생존 지표 `survival_pieces_mean`과 함께 볼 것).

## 봇 상한/가중치 재탐색 (Stage 3, 2026-12-02) — 합성/UNVERIFIED, 가중치 재탐색은 음성 결과(미채택)
`solver.bench`(24시드 x 300피스, 합성 periodic 가비지, 시드 5000~5023, w1, `Rules()` 리그 기본값, 같은 기기·`--procs 4`)로 측정. 수치는 합성 시뮬레이션이며 TETR.IO 실제 성능이 아니다(UNVERIFIED).

### A. 탐색 예산 상한 (APP, 95% CI; 대응 차이는 fast 대비)
| 프로파일 | 시드 | APP (95% CI) | 대응 차이 vs fast (95% CI) | 사망 | 스핀/런 | CPU s/피스 |
|---|---|---|---|---|---|---|
| fast_prune | 24 | 0.433 (0.422~0.445) | -0.036 (-0.049~-0.023) | 0 | 0.25 | 0.073 |
| fast | 24 | 0.469 (0.457~0.481) | 0 | 0 | 0.42 | 0.120 |
| fast_t2 (= fast + `tier2_depth` 2, 임시 프로파일, 저장소에 없음) | 24 | 0.557 (0.534~0.579) | +0.088 (+0.066~+0.109) | 0 | 13.4 | 0.364 |
| default | 24 | 0.599 (0.581~0.619) | +0.130 (+0.113~+0.149) | 0 | 13.3 | 0.564 |
| deep | 12 (5000~5011) | 0.644 (0.619~0.669) | +0.178 (+0.152~+0.203) | 0 | 12.4 | 1.112 |
(같은 12시드 기준 deep - default = +0.045, CI +0.011~+0.079. deep은 CPU 때문에 12시드만 돌렸다. CPU는 프로세스 CPU 시간이며 기기 부하에 따라 흔들린다.)
- fast -> default의 큰 이득은 폭/노드 증가가 아니라 `tier2_depth`(스핀 이동 생성 층 수) 1 -> 2에서 대부분 나온다: 폭 16 그대로 tier2만 올린 fast_t2가 default 이득의 약 2/3를 CPU 3배로 얻는다. 원인(스핀 수 0.4 -> 13/런)은 관측일 뿐 별도 분리 실험은 하지 않았다(UNVERIFIED).
- 순수 Python에서 U(0.722)/X(0.773)에 도달하는지: 합성 기준 deep도 0.64로 SS(0.647) 부근이고 U 미만이다. 이 지표의 티어 환산이 실제와 같다는 근거는 없다(UNVERIFIED).

### B. 가중치 재탐색 (profile fast, 새 특징 없음)
- 프로토콜: w1에서 곱셈 섭동(+-10~30%, 키 1~3개, 대상 14키: reward.attack/b2b_keep/b2b_break/plain_single/plain_double, state.holes/hole_cover/overhang/bumpiness/height_excess/jeopardy/tsd_ready/tst_ready/b2b_level), 고정 난수 시드로 후보 28개를 TRAIN 합성 periodic 시드 7000~7011 x 150피스에서 w1과 대응 비교(1단계). 상위 3개만 TRAIN 시드 7000~7023 x 300피스로 재평가(2단계), 2단계 최고 1개만 검증. 검증 시드는 선택에 쓰지 않았다.
- 1단계 결과: 28개 대응 차이 -0.036 ~ +0.005, +0.025 이상 0개(전부 잡음 수준). 2단계 상위 3개: c01 -0.005 (-0.023~+0.013), c27 -0.001, c25 +0.002 (-0.003~+0.010). 선택된 c25 = `state.b2b_level` x0.834(6.0 -> 5.0037), `state.tsd_ready` x1.123(7.0 -> 7.8627).
- 검증(w1 대비 대응, fast): 

| 검증 세트 | n | 평균 차이 (95% CI) | 승/패 | 사망 w1->c25 |
|---|---|---|---|---|
| 합성 periodic 5000~5023 x 300 | 24 | -0.0004 (-0.0033~+0.0021) | 3/2 | 0 -> 0 |
| 리플레이 (`--source replays`, 150피스) | 229 | -0.0047 (-0.0089~-0.0014) | 4/16 | 3 -> 3 |
| 합성 none 5000~5023 x 300 | 24 | -0.0029 (-0.0138~+0.0061) | 4/4 | 0 -> 0 |
- 판정: **미채택.** 채택 기준(합성 periodic 대응 차이 +0.025 이상이며 CI가 0 제외 + 리플레이/none 무퇴행 + 사망 미증가)을 하나도 못 넘는다. 리플레이는 평균 -0.005로 오히려 약간 나쁘다(차이가 `mdd80` 0.005 수준이라 실질 퇴행으로 보기도 어렵다). 가중치는 `solver/weights.json` 그대로다.
- 해석(UNVERIFIED): `fast`는 T-스핀/b2b를 거의 만들지 못해(스핀 0.4/런) 스핀 관련 가중치(tsd_ready 등)가 결과에 거의 영향을 주지 못한다(c25의 대응 차이 sd 0.007). 가중치를 fast에서 튜닝하면 신호가 약하고, 이득은 가중치가 아니라 탐색 프로파일(`tier2_depth`)에 있다. 가중치 재탐색을 다시 한다면 `default`/`fast_t2`급 프로파일에서 해야 하며 비용이 3~5배다.
- 한계: 후보 28개 x 1~3키 무작위 섭동은 좁은 탐색이다. 더 큰 예산/좌표 탐색에서의 이득을 배제하지 못한다. 시드 7000~는 TRAIN, 5000~ 및 리플레이는 검증으로만 썼다.

## 봇 난이도 다이얼 `solver.levels` (Stage 4, 2026-12-03) — 합성 시뮬레이션/UNVERIFIED, 앱·UI·분석에 연결하지 않음
사용자 실력에 맞춰 봇 강도를 고르기 위한 개발 도구(`solver/levels.py`). `beam.PROFILES`, `weights.json`, `evaluate.py`, `bot.py`, `beam.py`는 건드리지 않는다(기존 파일 동작 변경 없음; `fast_t2` 프로파일은 `levels.py` 안에서만 정의).
```
python -m solver.levels measure --levels all --seeds 24 --pieces 150 --procs 4 --out m.json              # 합성 periodic, 시드 5000~
python -m solver.levels measure --levels L1,L3,L4,L5 --source replays --labels ln,mid --pieces 150 --procs 4  # 리플레이 큐+가비지
```
```python
from solver import levels
levels.tier_to_level("A+")                      # -> "L3"
levels.level_for_attack_per_piece(0.40)         # -> "L3" (측정된 레벨 APP 중 최근접)
```
**강도 조절.** 상위는 탐색 예산(프로파일), 하위는 실수 확률 `p`: 피스마다 시드 고정 난수로 확률 p에 탐색 결과 대신 현재 피스의 합법 배치(홀드 없음)를 무작위로 둔다. `p=0`이면 `bot.ghost_run`과 같은 배치(테스트로 확인). 처음 시도한 "차선 상위 k개 중 선택"은 12시드x100피스에서 p=1이어도 APP 0.42 -> 0.36~0.40에 그쳐(차선들이 거의 동급) 쓰지 않았다. 무작위 합법 수 방식은 p가 조금만 커져도 구멍이 쌓여 죽는 판이 늘고(L1은 24판 중 21판 사망) **APP는 죽기 전까지 놓은 피스 기준**이다. 사망이 많은 레벨의 APP는 "오래 버티는 플레이"가 아니라 "버틴 구간의 APP"로 읽어야 한다.

**측정(합성 periodic 가비지, 시드 5000~5023, 150피스, w1, `--procs 4`, bench/1; CPU는 프로세스 CPU 시간).**
| 레벨 | 구성 | APP (95% CI) | 사망/24 | CPU s/피스 | 가장 가까운 티어 APP |
|---|---|---|---|---|---|
| L1 | fast_prune, p=0.11 | 0.238 (0.204~0.269) | 21 | 0.083 | C 0.248 |
| L2 | fast_prune, p=0.07 | 0.326 (0.286~0.366) | 7 | 0.069 | B+ 0.314 / A 0.365 |
| L3 | fast_prune, p=0.03 | 0.405 (0.385~0.427) | 0 | 0.064 | A+ 0.412 |
| L4 | fast | 0.453 (0.436~0.471) | 0 | 0.092 | S 0.475 |
| L5 | fast_t2 (fast + `tier2_depth` 2) | 0.539 (0.516~0.564) | 0 | 0.287 | S+ 0.535 |
| L6 | default | 0.587 (0.552~0.623) | 0 | 0.429 | SS 0.647보다 낮음(S+ 0.535와 SS 사이) |
이웃 레벨 대응 차이(같은 24시드): L1->L2 +0.089 (CI +0.041~+0.140), L2->L3 +0.078 (+0.044~+0.113), L3->L4 +0.049 (+0.026~+0.070), L4->L5 +0.086 (+0.062~+0.115), L5->L6 +0.048 (+0.006~+0.084, 부호 검정 p=0.023로 경계). 24x150에서 최소 검출 차이(`mdd80`)는 0.03~0.07이므로 L5/L6은 간신히 구분되는 수준이다.

**병합한 레벨(이웃과 잡음 안에서 구분 안 됨).** 초기 후보 8개 중 둘을 합쳤다: (a) p=0.055(APP 0.366)는 L2와 +0.039 (CI -0.014~+0.093), p=0.03(당시 이름으로 0.393)과 +0.028(p=0.40)로 구분 불가 -> 레벨로 두지 않음, (b) `deep`(0.611, CPU 약 1.0 s/피스)는 default와 +0.024 (CI -0.011~+0.060, 부호 검정 p=0.31)로 구분 불가 -> 레벨로 두지 않음(Stage 3의 12시드x300피스에서는 deep-default +0.045, CI +0.011~+0.079였다. 피스 수를 늘리면 구분될 수 있음). 같은 설정 p=0.03을 난수 시드(레벨 이름)만 바꿔 재측정하면 APP가 0.393 <-> 0.405로 움직여 **난수만으로 약 0.01 흔들린다**.

**티어 매핑.** `tier_to_level`은 `training/models/tier_benchmarks_all.json`의 평균 APM/(PPS*60)(= APP, PPS는 이 단위를 바꾸지 않음)를 측정된 레벨 APP에 최근접으로 대응한다(단조, 동률은 낮은 레벨): C->L1, B/B+/A->L2, A+->L3, S->L4, S+->L5, SS/U/X->L6. **합성 시뮬레이션 APP를 실제 티어 APP에 맞춘 것일 뿐 실제 TETR.IO 플레이와의 등가는 UNVERIFIED**이다(합성 periodic APP는 가비지 정리 효과 등으로 `none`보다 높게 나오는 등 지표 자체가 실제 APP와 다르다). 이 표가 가리키는 "A"가 실제 A 티어처럼 둔다는 보장은 없다. A는 L2(0.326)와 L3(0.405)의 거의 중간(0.365)이라 L2로 간 것은 동률 수준의 선택이다.

**리플레이 확인(`--source replays`, 라벨 ln 160라운드 + mid 17라운드, 최대 150피스, 실제 큐+실제 가비지, 봇 APP vs 같은 구간 사람 APP; 익명 라벨만).**
| 레벨 | ln 봇 APP (95% CI) | ln 사망 | mid 봇 APP (95% CI) | mid 사망 |
|---|---|---|---|---|
| L1 | 0.279 (0.261~0.298) | 65 | 0.241 (0.185~0.298) | 6 |
| L3 | 0.416 (0.396~0.435) | 14 | 0.397 (0.355~0.439) | 2 |
| L4 | 0.479 (0.460~0.498) | 2 | 0.423 (0.352~0.493) | 0 |
| L5 | 0.544 (0.523~0.565) | 3 | 0.529 (0.450~0.604) | 0 |
| 사람(같은 구간) | 0.473(L1) / 0.490(L3) / 0.488(L4) / 0.488(L5) | | 0.272(L1) / 0.296(L3~L5) | |
L4 값은 bench 기준선(ln 0.479, mid 0.424)과 같아 `p=0` 경로가 `ghost_run`/bench와 같은 결과임을 한 번 더 보여준다. 리플레이에서는 실제 가비지 때문에 하위 레벨 사망이 합성보다 많다. `mid` 17라운드는 CI가 넓다. 레벨 순서(L1<L3<L4<L5)는 리플레이에서도 유지됐다.

**한계/미연결.**
- U(0.722)/X(0.773)는 순수 Python에서 도달하지 못한다(Stage 3: deep도 합성 0.64 안팎, SS 0.647 부근). 이 표의 최상위 L6은 합성 0.587로 SS(0.647)에 못 미친다.
- 실수 모델은 "무작위 합법 수"뿐이라 사람처럼 속도 때문에 놓치는 패턴(느린 판단, 특정 스핀 못 함)과 다르다. PPS(속도) 제한은 APP 단위에 영향이 없어 구현하지 않았다.
- 150피스 x 24시드 측정이다(상위 300피스 미측정). 합성 가비지(7피스마다 1~3줄)와 빈 보드에서 시작한 수치라 실제 매치(상대 공격 반응, 캔슬)와 다르다.
- `MEASURED`(고정 수치, 날짜/하네스 버전 포함)는 위 측정값을 코드에 적은 것이라 재측정하지 않으면 갱신되지 않는다. 앱/UI/분석(`bot_level`, `analysis_version`, mock, Golden)에는 연결하지 않았다 — 연결하려면 별도 승인이 필요하다.

### Stage 5: 리플레이 비교에 레벨 연결 (승인됨)
- `build_replay_compare(..., level=None|'auto'|'L1'..'L6')`. `None`은 이전 동작과 비트 단위로 같다(`weights.json`의 `bot_level`=0.35 경로, 그 파일은 그대로). 지정하면 고스트런만 `levels.play`로 돌고 힌트/분기점은 기존 `profile`(fast) 그대로다. `play()`에 `progress`/`evals` 선택 인자를 더했고(기본 None, `p=0` 출력 불변) 취소는 `ctx.cancel`로 확인한다.
- `auto`: 내 라운드 APP(총 공격/피스)에 가장 가까운 `MEASURED` 레벨. 내 피스가 20 미만이면 `L4`. 서버(`lab_upload.start_analysis`)는 기본 `auto`이고 `POST /api/analyze`의 `level`로 바꿀 수 있다.
- `bot_level`은 그 레벨의 측정 APP(합성 150피스, UNVERIFIED)와 최근접 티어를 보여 주고 `level`/`mistake_rate`/`level_source`가 추가된다(스키마: docs/SCHEMA.md). 사람 실력과 등가라는 주장은 아니다.
- 비용: L5/L6 고스트런은 CPU가 fast보다 크다(0.29/0.43 s/피스). 시간 추정(`SEC_PER_PIECE`) 근거는 lab_upload.py 주석 참고.
- 후속(미구현): 레벨 선택 UI, 레벨별 별도 캐시 결과 id.

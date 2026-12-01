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
| coverage, 지원되는 21개 빌드 전체 | 약 5s | 정확 DP + 5,040 열거 교차검증 포함 |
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

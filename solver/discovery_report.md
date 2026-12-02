# discovery_report (solver.discover)

검토되지 않은 후보다. `verified:false`와 `coverage.source:"computed"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.

## 계열별 요약

- TSD: 열거 노드 1637(상한 400000), 난수 없음(고정 순서 열거), 후보 스택 386, T-스핀 가능 122, 기존 빌드와 중복 4, 자체 중복 68, 후보 50, 커버리지 30% 이상 38, 거절 0, truncated=False
- TST: 슬롯 노드 345809(슬롯당 상한 200000, 상한에 닿은 슬롯 0), 스택 92079, TST 가능 29, 기존 중복 0, 자체 중복 0, 후보 29, 커버리지 0.0001 이상 6, 거절 0, truncated=False
- DT: 정확 열거 불가(아래 한계). TST 후보 x TSD 두 줄 삽입 위치(높이 0~4) x 슬롯 열 x 방향 2320개를 시뮬레이션해 TSD->TST가 이어지는 보드 270개(스택 종류별 대표 5개는 `dt_probe`, 앞 3개는 커버리지 null인 builds 항목). TSD 후보 50개 스택 자체에서 TST가 이어지는 것 0개
- PC: 10x4 피복(같은 피스 최대 2개) 열거 47700개, 고정 간격 표본 201개를 하드드롭 DAG로 점수(양수 99개), 상위 8개를 전체 DAG로 재점수 후 열거 교차검증 통과 4개 확정, 거절 0, truncated=False
- 소요: TSD 탐색 0.5s + 확정 7.9s, TST 탐색 49.7s + 확정 24.8s, DT 4.7s, PC 106.4s, 합계 194.0s

| id | family | 출력 | 피스 | mirror_union | standard | drop-only | no-hold | 열거 일치 | fumen |
|---|---|---|---|---|---|---|---|---|---|
| disc-67c5ff4b | tsd | TSD | IJLOSZ (k=6) | 0.6333 | 0.4333 | 0.2611 | 0.0643 | True | `v115@Chi0BeglBeBtAeQ4g0BeglCeBtR4RphlAezhQ4RpJe?AgWPAz38kEFcBmDptANE2I6CA` |
| disc-7c34ce98 | tsd | TSD | IJLOSZ (k=6) | 0.6333 | 0.4333 | 0.2611 | 0.0643 | True | `v115@Ehi0BeglBeBtAeQ4g0RpglCeBtR4RphlAezhQ4JeAg?WPAz38kEFcBmDptANE2I6CA` |
| disc-4e199efe | tsd | TSD | IJLOSZ (k=6) | 0.5722 | 0.4333 | 0.3611 | 0.0524 | True | `v115@AhQ4AeBtCeglBeR4AeBtBeglCeQ4i0RphlAezhg0Rp?JeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-fdfcc2dd | tsd | TSD | IJLOSZ (k=6) | 0.5413 | 0.4333 | 0.3000 | 0.0556 | True | `v115@Ehi0glBeBtAeQ4Beg0glCeBtR4RphlAezhQ4RpJeAg?WPAz38kEFcBmDptANE2I6CA` |
| disc-d394335d | tsd | TSD | IJLOSZ (k=6) | 0.5278 | 0.3611 | 0.3000 | 0.0516 | True | `v115@Dhi0AeglBeBtAeQ4Aeg0AeglCeBtR4RphlAezhQ4Rp?JeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-tst-7a9a22dc | tst | TST | IJJLOSZZ (k=8) | 0.0360 | 0.0180 | 0.0074 | 0.0000 | True | `v115@1gh0Ceg0Deg0Deg0Q4AeRpg0AeBth0R4RpglBeDtQ4?ilAezhBtJeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-tst-d154b559 | tst | TST | IJLLOSZZ (k=8) | 0.0307 | 0.0153 | 0.0074 | 0.0000 | True | `v115@1gh0BeglEeg0CeglAeQ4AeRpg0AeBthlR4RpglBeDt?Q4ilAezhBtJeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-tst-ffbe5908 | tst | TST | IJJLLOSZ (k=8) | 0.0263 | 0.0164 | 0.0193 | 0.0000 | True | `v115@1ghlBehlEeglCeglBeh0AtglR4AeglRpg0BtR4Beg0?Rpg0AtzhAei0JeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-pc-324cbb8f | pc | PC | IJJLOOSTTZ (k=10) | 0.1729 | 0.0976 | 0.0361 | 0.0123 | True | `v115@9gi0RpywR4Rpg0RpglwwR4wwRpi0glBtxwzhg0hlBt?wwJeAgWUAz38kEFcBmDptANE2IyTASY8kD` |
| disc-pc-e70853af | pc | PC | IIJJLOSTTZ (k=10) | 0.1661 | 0.0931 | 0.0819 | 0.0151 | True | `v115@9gwhi0ywAtRpwhglQ4g0xwBtRpwhglR4xwAti0whhl?Q4wwzhg0JeAgWUAz38kEFcBmDptANE2IyTASY8kD` |
| disc-pc-b7cc6c73 | pc | PC | IIJJLOSTTZ (k=10) | 0.1643 | 0.0912 | 0.0470 | 0.0111 | True | `v115@9gzhR4whi0ywR4wwwhRph0wwBtxwwhRpgli0Btwwwh?ilJeAgWUAz38kEFcBmDptANE2IyTASY8kD` |
| disc-pc-87d70ec4 | pc | PC | IJLLOOSTTZ (k=10) | 0.1238 | 0.0698 | 0.0730 | 0.0083 | True | `v115@9gRpilwwwhi0RpglAtxwwhglQ4g0RpBtxwwhglR4Rp?AtywwhhlQ4JeAgWUAz38kEFcBmDptANE2IyTASY8kD` |

TSD 후보 5개 (요구 3개 이상: 충족), TST 후보 3개, PC 후보 4개, DT(커버리지 null) 3개.

## DT 프로브 (TSD 두 줄을 TST 스택 사이에 끼운 보드, 시뮬레이션만)

| 삽입 높이 h | 슬롯 열 c | T 방향 | 출력 | fumen |
|---|---|---|---|---|
| 1 | 3 | 아래 | TSD -> TST | `v115@hgh0EewhBeg0EeglwhglQ4g0AeBtilwhglR4BeDtwh?B8CeH8AeF8hlQ4AezhBtJeAgWcAz38kEFcBmDptANE2IyTA?SY5dEFbkOEyXOrD` |
| 1 | 3 | 아래 | TSD -> TST | `v115@hgh0Ceg0Deg0Deg0Q4AeglQ4g0AeBth0R4glR4BeDt?Q4B8CeH8AeF8hlQ4AezhBtJeAgWcAz38kEFcBmDptANE2Iy?TASY5dEFbkOEyXOrD` |
| 1 | 3 | 아래 | TSD -> TST | `v115@hgh0BeglEeg0CeglAeQ4AeglQ4g0AeBthlR4glR4Be?DtQ4B8CeH8AeF8hlQ4AezhBtJeAgWcAz38kEFcBmDptANE2?IyTASY5dEFbkOEyXOrD` |
| 1 | 5 | 아래 | TSD -> TST | `v115@fghlDehlCeglEeglBeg0glzhAeglAtj0BtBeBtg0D8?CeH8AeD8zhBtAeAth0JeAgWcAz38kEFcBmDptANE2IyTASY?5dEFbkOEyXOrD` |
| 1 | 3 | 아래 | TSD -> TST | `v115@hgh0CehlCeg0EeglAeRpg0Aezhglg0RpglBeT4g0B8?CeH8AeF8ilAeT4h0JeAgWcAz38kEFcBmDptANE2IyTASY5d?EFbkOEyXOrD` |

## 한계
- TSD: T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다.
- TST: 세로 T가 줄 0~2를 지나는 슬롯(막대 열 0~4, 나머지는 거울)을 고정하고 나머지 26칸을 같은 피스 최대 2개(2 bag)로 피복(7피스, 또는 줄 3 이상의 지붕 피스 1개를 더해 8피스). 슬롯 열 위 줄 3/4에 칸이 있는 스택만 core.reachable로 검사하므로 다른 킥 경로의 TST는 놓칠 수 있다. 8피스라 커버리지가 낮다(0 초과 하한만 둠). T 피스는 요구하지 않으므로 실제 성공률은 이보다 낮다.
- DT: TSD 두 줄(16칸) + TST 26칸으로 최소 11피스 + T 2개(k+1>=13)라 정확 열거·커버리지를 만들 수 없다(coverage null). 프로브는 TSD가 끼운 두 줄만 지워 TST 스택으로 돌아오는 보드만 센다. 예전 프로브(0개)의 원인: TSD 두 줄을 항상 TST 스택 맨 아래에 깔았는데, TST 스택은 슬롯 열 위(줄 3/4)가 막혀 있고 다른 열은 줄 2까지 차 있어 T가 바닥 슬롯에 들어갈 수 없었다.
- PC: 4줄 PC는 피복(10x4 직사각형을 피스 10개로) + 줄 제거를 시뮬레이션하는 순서 DAG(solver.pc.PCTarget)로 정확 계산한다(큐 11개, 홀드 1, 완전 정보). 후보는 피복 하나(+거울)이므로 같은 PC를 만드는 다른 피복, 10피스 초과 PC(예: 15피스 6줄)는 세지 않는 하한이다. 피복은 열거 전체(47,700)지만 점수는 고정 간격 표본이라 최선의 PC 피복이라는 보장이 없다. 높이 4 제한(칸이 있는 줄 수 <= 4)은 10피스 PC에 대해 정확하다.
- 출력 종류는 도해 스택 위에서 T가 해당 T-스핀(core.reachable의 spin==full, 2/3줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.
- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0)이며 공개 수치와 같은 양이 아니다.
- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다.

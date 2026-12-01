# discovery_report (solver.discover)

검토되지 않은 후보다. `verified:false`와 `coverage.source:"computed"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.

## 계열별 요약

- TSD: 열거 노드 1637(상한 400000), 난수 없음(고정 순서 열거), 후보 스택 386, T-스핀 가능 122, 기존 빌드와 중복 4, 자체 중복 68, 후보 50, 커버리지 30% 이상 38, 거절 0, truncated=False
- TST: 슬롯 노드 345809(슬롯당 상한 200000, 상한에 닿은 슬롯 0), 스택 92079, TST 가능 29, 기존 중복 0, 자체 중복 0, 후보 29, 커버리지 0.0001 이상 6, 거절 0, truncated=False
- DT: 정확 열거 불가(아래 한계). TST 후보 x 바닥 열 232개를 시뮬레이션해 TSD->TST가 이어지는 보드 0개(목록은 `dt_probe`, 커버리지 없음). TSD 후보 50개 스택 자체에서 TST가 이어지는 것 0개
- PC(모양 고정 모델, `solver.pc`): 구멍 12칸 후보 701158개 중 고정 의사난수 순서로 40000개에 7피스 정확 피복 시도(상한 40000), 피복 가능 1412, 기존 중복 0, 자체 중복 82, 후보 1373, 거절 8, truncated=False
- 소요: TSD 탐색 0.5s + 확정 8.0s, TST 탐색 38.8s + 확정 16.5s, DT 0.4s, 합계 272.3s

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

TSD 후보 5개 (요구 3개 이상: 충족), TST 후보 3개, PC 후보 4개.

## PC 후보 (모양 고정 모델)

**이 값은 "이 7피스 모양으로 PC에 도달 가능한 큐의 비율"이며 제한 없는 PC율이 아니다. 공개 PC 수치(PCO 92.46% 등)와 같은 양이라고 주장하지 않는다.** 정의: 7피스 모양(줄 제거 없음, 28칸)을 빈 보드에 DAG 순서로 놓은 뒤 임의 3피스(core.reachable + 줄 제거)로 4줄 PC, 7-bag 앞 11피스, 홀드 1, 완전 정보, 거울 합집합. 후보 모양이 표준 PC 오프너인지는 UNVERIFIED. 교차검증은 고정 시드 무작위 큐 표본에서 독립 DFS와 큐별로 비교한 것이며 **전수 일치가 아니다**(표본 크기는 표의 n).

| id | 피스 | mirror_union | standard | 구멍 피스 조합 수 | 교차검증 n / 불일치 / 성공(DP,독립) | fumen |
|---|---|---|---|---|---|---|
| disc-pc-f11e30b7 | IOTSZLJ (k=7) + 3 | 0.3258 | 0.2021 | 4 | 300 / 0 / 86,86 | `v115@9gwhDeBti0whRpCeBtQ4g0whRpglCewwR4whilBeyw?Q4JeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-pc-212ff224 | IOTSZLJ (k=7) + 3 | 0.1967 | 0.1044 | 6 | 300 / 0 / 56,56 | `v115@9gRpzhBehlRpR4AtDeglg0R4BtCewwgli0AtCeywJe?AgWPAz38kEFcBmDptANE2I6CA` |
| disc-pc-d9e6b618 | IOTSZLJ (k=7) + 3 | 0.1928 | 0.1115 | 3 | 300 / 0 / 57,57 | `v115@9gilCeQ4CeglAtRpAewwR4BeBtRpxwg0Q4BeAtzhww?i0KeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-pc-18a661a8 | IOTSZLJ (k=7) + 3 | 0.1762 | 0.1075 | 6 | 300 / 0 / 68,68 | `v115@9gQ4CeBtzhR4CeBtilg0Q4DewwglRpi0BeywRpJeAg?WPAz38kEFcBmDptANE2I6CA` |

## 한계
- TSD: T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다.
- TST: 세로 T가 줄 0~2를 지나는 슬롯(막대 열 0~4, 나머지는 거울)을 고정하고 나머지 26칸을 같은 피스 최대 2개(2 bag)로 피복(7피스, 또는 줄 3 이상의 지붕 피스 1개를 더해 8피스). 슬롯 열 위 줄 3/4에 칸이 있는 스택만 core.reachable로 검사하므로 다른 킥 경로의 TST는 놓칠 수 있다. 8피스라 커버리지가 낮다(0 초과 하한만 둠). T 피스는 요구하지 않으므로 실제 성공률은 이보다 낮다.
- DT: 바닥 TSD 16칸 + TST 26칸으로 최소 11피스(k+1=12)라 교차검증 상한(k+1<=9)을 넘어 정확 열거·커버리지를 만들 수 없다. 시뮬레이션 프로브만 제공하며 T 두 개와 11피스+가 필요하다.
- PC: 4줄 PC 전체(10피스, k+1=11)는 5040 열거 교차검증 상한을 넘고 `solver.pathfind` DAG는 줄 제거를 시뮬레이션하지 않으므로, 7피스 모양 고정 모델(`solver.pc`)만 한다. 모양 7피스는 줄 제거 없이 높이 4 안, 모든 줄에 빈칸이 있어야 하고 남은 12칸이 3피스로 피복되는 모양만 열거하며(구멍 집합은 고정 의사난수 순서로 상한까지), 이어지는 3피스에서만 줄 제거를 시뮬레이션한다. 제한 없는 PC율이 아니며, 같은 모양의 다른 분해·덮인 빈칸이 있는 모양·모양 도중 줄 제거가 있는 PC는 찾지 않는다. 표본 교차검증은 전수 일치가 아니다.
- 출력 종류는 도해 스택 위에서 T가 해당 T-스핀(core.reachable의 spin==full, 2/3줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.
- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0)이며 공개 수치와 같은 양이 아니다.
- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다.

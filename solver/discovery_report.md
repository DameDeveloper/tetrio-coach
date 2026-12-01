# discovery_report (solver.discover)

검토되지 않은 후보다. `verified:false`와 `coverage.source:"computed"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.

## 계열별 요약

- TSD: 열거 노드 1637(상한 400000), 난수 없음(고정 순서 열거), 후보 스택 386, T-스핀 가능 122, 기존 빌드와 중복 4, 자체 중복 68, 후보 50, 커버리지 30% 이상 38, 거절 0, truncated=False
- TST: 슬롯 노드 319836(슬롯당 상한 200000, 상한에 닿은 슬롯 0), 스택 87748, TST 가능 29, 기존 중복 0, 자체 중복 0, 후보 29, 커버리지 0.0001 이상 6, 거절 0, truncated=True
- DT: 정확 열거 불가(아래 한계). TST 후보 x 바닥 열 232개를 시뮬레이션해 TSD->TST가 이어지는 보드 0개(목록은 `dt_probe`, 커버리지 없음). TSD 후보 50개 스택 자체에서 TST가 이어지는 것 0개
- PC: 시도하지 않음(아래 한계)
- 소요: TSD 탐색 1.2s + 확정 29.0s, TST 탐색 240.0s + 확정 110.4s, DT 2.2s, 합계 382.8s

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

TSD 후보 5개 (요구 3개 이상: 충족), TST 후보 3개.

## 한계
- TSD: T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다.
- TST: 세로 T가 줄 0~2를 지나는 슬롯(막대 열 0~4, 나머지는 거울)을 고정하고 나머지 26칸을 같은 피스 최대 2개(2 bag)로 피복(7피스, 또는 줄 3 이상의 지붕 피스 1개를 더해 8피스). 슬롯 열 위 줄 3/4에 칸이 있는 스택만 core.reachable로 검사하므로 다른 킥 경로의 TST는 놓칠 수 있다. 8피스라 커버리지가 낮다(0 초과 하한만 둠). T 피스는 요구하지 않으므로 실제 성공률은 이보다 낮다.
- DT: 바닥 TSD 16칸 + TST 26칸으로 최소 11피스(k+1=12)라 교차검증 상한(k+1<=9)을 넘어 정확 열거·커버리지를 만들 수 없다. 시뮬레이션 프로브만 제공하며 T 두 개와 11피스+가 필요하다.
- PC: 4줄 PC는 10피스(k+1=11)라 같은 교차검증 상한을 넘고, 도해 DAG(solver.pathfind)는 도중 줄 제거를 시뮬레이션하지 않아(`full_rows` caveat) PC 도해의 커버리지는 신뢰할 수 없다. 별도 PC 탐색기는 만들지 않았다.
- 출력 종류는 도해 스택 위에서 T가 해당 T-스핀(core.reachable의 spin==full, 2/3줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.
- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0)이며 공개 수치와 같은 양이 아니다.
- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다.

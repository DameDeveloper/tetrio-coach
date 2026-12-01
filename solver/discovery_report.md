# discovery_report (solver.discover)

검토되지 않은 후보다. `verified:false`와 `coverage.source:"computed"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.

- 열거 노드 1637(상한 400000), 난수 없음(고정 순서 열거), 후보 스택 386, T-스핀 가능 122, 기존 빌드와 중복 4, 자체 중복 68, 후보 50, 커버리지 30% 이상 38, 거절 0, truncated=False
- 소요: 탐색 0.9s + 확정(정확 DP + 교차검증) 12.3s

| id | 출력 | 피스 | mirror_union | standard | drop-only | no-hold | 열거 일치 | fumen |
|---|---|---|---|---|---|---|---|---|
| disc-67c5ff4b | TSD | IJLOSZ (k=6) | 0.6333 | 0.4333 | 0.2611 | 0.0643 | True | `v115@Chi0BeglBeBtAeQ4g0BeglCeBtR4RphlAezhQ4RpJe?AgWPAz38kEFcBmDptANE2I6CA` |
| disc-7c34ce98 | TSD | IJLOSZ (k=6) | 0.6333 | 0.4333 | 0.2611 | 0.0643 | True | `v115@Ehi0BeglBeBtAeQ4g0RpglCeBtR4RphlAezhQ4JeAg?WPAz38kEFcBmDptANE2I6CA` |
| disc-4e199efe | TSD | IJLOSZ (k=6) | 0.5722 | 0.4333 | 0.3611 | 0.0524 | True | `v115@AhQ4AeBtCeglBeR4AeBtBeglCeQ4i0RphlAezhg0Rp?JeAgWPAz38kEFcBmDptANE2I6CA` |
| disc-fdfcc2dd | TSD | IJLOSZ (k=6) | 0.5413 | 0.4333 | 0.3000 | 0.0556 | True | `v115@Ehi0glBeBtAeQ4Beg0glCeBtR4RphlAezhQ4RpJeAg?WPAz38kEFcBmDptANE2I6CA` |
| disc-d394335d | TSD | IJLOSZ (k=6) | 0.5278 | 0.3611 | 0.3000 | 0.0516 | True | `v115@Dhi0AeglBeBtAeQ4Aeg0AeglCeBtR4RphlAezhQ4Rp?JeAgWPAz38kEFcBmDptANE2I6CA` |

후보 5개 (요구 3개 이상: 충족).

## 한계
- T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다. 다른 T-스핀 형태·PC 셋업·T 포함 빌드는 탐색하지 않으며 노드 상한에서 잘릴 수 있다.
- 출력 종류는 도해 스택 위에서 T가 T-스핀 더블(core.reachable의 spin==full, 2줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.
- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0, 첫 bag)이며 공개 수치와 같은 양이 아니다.
- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다.

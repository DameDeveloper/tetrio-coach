# Core build fumen 확인 현황 (2026-12-01)

결론: TKI / PCO / Hachispin / MKO / STSD의 **첫 bag 완성 모양 텍스트 fumen을 어느 출처에서도 찾지 못했다.** 추측으로 교체하지 않았고, 5개 모두 `fumen.verified:false`, `status:"partial"`로 둔다. 아래 후보는 사용자가 확인할 자료다.

## 조사한 출처와 결과
| 빌드 | four.lol | harddrop / tetris.wiki | 결과 |
| --- | --- | --- | --- |
| TKI | /openers/tki: fumen 링크 3개(Imperial Cross / 6-height PC 이어가기용, `d115@`). 기본 모양은 이미지만 | harddrop TKI_3_Opening: 텍스트 fumen 미확인. tetris.wiki/TKI_3-Opening URL은 404 | 미확인 |
| PCO | /perfect-clears/opener: `m115@` 링크 2개(2-height PC 예시, Recovery). 첫 bag 모양은 이미지만 | harddrop Perfect_Clear_Opener: fumen 링크 없음(이미지) | 미확인 |
| Hachispin | 이전 조사: 페이지 fumen 45페이지에서 현재 fumen과 같은 보드 없음 | harddrop Hachispin: fumen 링크 없음(앞 10만자 기준, 뒤 16만자는 미열람) | 미확인 |
| MKO | /openers/mko: `m115@`(Incomplete TST 이어가기), `d115@`(8-height PC 해). 첫 bag 모양은 이미지만 | (미조회) | 미확인 |
| STSD | 이전 조사: 페이지 fumen이 완성 모양이 아닌 후보 | tetris.wiki STSD_setups(이미지 위주) | 미확인 |

참고: 커뮤니티 PC 오프너 DB(Google Docs, 본문 약 61만자 중 앞 10만자만 열람)에는 TKI/MKO/Hachispin/STSD/DT Cannon 항목이 보이지 않았다(PCO는 서문 예시 fumen 하나뿐). 이 DB는 PC 해 목록이라 첫 bag 모양 출처로 적합하지 않다.

## 현재 fumen이 틀렸다고 볼 증거: 공개 수치 vs 솔버 계산
솔버: `solver.coverage.compute_build` (정확 DP, 5040 큐 열거 교차검증 일치 `matches_dp:true`, hold 1, mirror 합집합, 현재 fumen page 0 기준).

| 빌드 | 공개 수치 (출처) | 현재 fumen 계산값 | 차이 | 해석 |
| --- | --- | --- | --- | --- |
| PCO | 92.46% (four.lol, 표준 모양 후 PC 가능 큐) / I 홀드 84.64% / 불가 61.19% | 38.41% (6조각) | 큰 불일치 | 공개 수치는 PC까지 포함한 다른 정의이고 현재 fumen은 6조각만 그려져 다른 범위. 모양도 미확인 |
| Hachispin | 69.33% (3494/5040, four.lol) | 80.56% (7조각) | +11.2%p | 모양이 다르거나(미확인) 공개 수치가 PC 포함. 확정 불가 |
| MKO | 33.33% (280/840, four.lol) | 43.33% (6조각) | +10.0%p | 공개 분모 840은 5040과 다른 큐 정의(출처 미명시). 모양 불일치 가능 |
| TKI | 공개 수치 미확인 | 48.97% | - | 비교 불가 |
| STSD | 공개 수치 없음 | 8.57%(3조각, 후보 모양이라 의미 없음) | - | 후보가 완성 모양이 아님. computed는 DB에 null 유지 |
| DT Cannon | 공개 수치 없음 | 56.67% | - | fumen 출처와 완전 일치(verified) |

원인 요약: (1) 완성 모양 미확인으로 같은 비교가 성립하지 않음, (2) 공개 수치의 큐 정의(분모)와 PC/후속 조각 포함 여부가 출처에 명시되지 않음. 따라서 이 차이로 솔버 오류나 수치 오류를 단정하지 않는다. 실제 TETR.IO와 같다는 주장도 하지 않는다.

## 사용자 확인 요청
four.lol 각 오프너 페이지의 첫 이미지(첫 bag 완성 모양)를 harddrop.com/fumen 등으로 옮긴 fumen을 알려주면 교체 후 재계산한다. 교체 시 공개 수치와의 차이를 위 표에 추가한다.

## 2차 조사 (2026-12-01): 나머지 본문 전체 + 추가 페이지
방법: harddrop/four.lol/tetris.wiki HTML 전체(Perfect Clear Opener 2.2MB, Hachispin 1.1MB 포함)를 받아 `[vmd]115@` 문자열을 전부 추출하고 `core.fumen.decode`로 해독. four.lol 재생형 fumen은 줄 지움(TSS 등)이 섞여 있어, op를 줄 지움 없이 누적(지워진 행 추적)해 첫 bag 모양을 재구성했다. Google Docs PC 오프너 DB는 비공개/인증 문제로 이번에도 본문 전체를 읽지 못했다(미열람).

| 빌드 | 결과 | 조치 |
| --- | --- | --- |
| Hachispin | four.lol 첫 fumen(45p)의 처음 7 op(L J S O Z I T)를 누적한 28칸 모양이 현재 builds.json fumen과 칸·색 모두 일치 (이전 "같은 보드 없음"은 줄 지움 미반영으로 정정) | fumen.verified=true (출처 four.lol 자체 fumen). coverage는 그대로(공개 69.33% vs 계산 80.56%, 정의 차이 가능) |
| Hachispin (harddrop) | harddrop 페이지에 m115 fumen 3개. 2번째(21p, 처음 7 op)는 다른 변형 모양: `I____JJT__ / I_ZOOJTT__ / IZZOOJLTSS / IZ__LLLSS_`(위에서 아래). 위 fumen과 다른 모양이라 교체 안 함. 이 모양 계산 커버리지 mirror 합집합 93.33% | 후보로만 기록 |
| PCO | harddrop Perfect_Clear_Opener는 fumen 문자열 0개(전체 확인). four.lol 15p 예시 fumen의 처음 7 op(I T S L O J Z) 누적 28칸: `IJJJ____SS / IOOJ___SST / IOOL__ZZTT / ILLL___ZZT`(위에서 아래). 현재 builds.json(24칸/6피스)과 다름. 계산 커버리지 83.33%(공개 92.46%와 불일치)라 이 모양이 표준 모양인지(예시 해 하나인지) 확정 불가 | 교체 안 함, 후보만 |
| MKO | four.lol fumen은 모두 회색(X) 모양. m115 page 0: 24칸 `X__X_____X / X__XX___XX / XXXXX___XX / XXXXXX_XXX`(위에서 아래), page 1은 Z 추가해 28칸. 현재 fumen과 발자국이 다름(현재는 6피스 24칸). 피스 종류를 알 수 없어 교체 불가 | 후보만 |
| TKI | harddrop TKI_3_Opening 9p fumen(앞 7p만 해독됨; 코멘트 "45,6 % : OJZSLI" 형태)은 TKI 이후 6높이 PC 후속 셋업이며 회색 기반이 현재 fumen과 다름. 기본 첫 bag 모양 아님. four.lol도 d115 3개 모두 후속(PC) 셋업 | 후보 아님/미확인 |
| STSD | harddrop STSD m115(20p): J,O,L 3피스 후 T 스핀 시연 + 회색. 완성 첫 bag 모양 아님. four.lol/methods/stsd와 tetris.wiki STSD_setups, Mountainous_Stacking에는 fumen 문자열 없음 | 미확인 |

## 3차 조사 (2026-12-01): 6-3 Stacking / MS2 / LST
- 6-3 Stacking: harddrop /wiki/6-3_Stacking은 404(용어집 /wiki/6-3만 존재), four.lol에는 페이지 없음, avergrove 6-3_stacking 페이지에 fumen 문자열 없음 -> fumen 미발견, 비워 둠(출력은 용어집 근거로 Quad만 기록).
- MS2: avergrove MS2 페이지의 fumen 6개는 Stray Cannon 8L 풀이 등 PC 해(7행, 회색 포함)이고 MS2 첫 bag 완성 모양이 아니며, harddrop MS2 페이지는 fumen 문자열 0개 -> 비워 둠.
- LST Stacking: four.lol /stacking/lst에서 "Basics" 패턴 fumen(LSJZ 반복 예시, 첫 bag 모양 아님)을 수집해 반영. C-Spin: four.lol Triple Double "Opening C-Spin" fumen 반영(TKI/C-Spin 이름 혼용 conflict가 남아 status=partial).
- four.lol의 fumen은 정적 HTML이 아니라 /page-data/<경로>/page-data.json에 있다.

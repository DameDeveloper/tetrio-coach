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

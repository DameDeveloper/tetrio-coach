# QA 보고서 (소유: qa)

갱신: 2026-11-30. 범위: P1(엔진·fumen·빌드 DB 골격) ~ P2a(서버·웹앱 비교/빌드 화면). 등급 정의는 `docs/TESTING.md` ("검증됨" 등급). 접속일은 모두 2026-11-30.

## 현재 실행 결과
| 스위트 | 명령 | 결과 |
|---|---|---|
| Python 전체 | `python -m pytest -q` | 3741 passed, 3 skipped |
| JS 엔진 | `node --test tests/js/*.test.mjs` | 3652 pass, 0 fail |
| e2e (Playwright) | `node tests/e2e/run_e2e.mjs` | 29 ok, 0 failed |
| 골든 B (sklearn) | `python -m pytest -q -m needs_sklearn` | 선택(allow-failure), sklearn 1.9.1에서 통과 |

skip 3건: 골든 B(sklearn 없음), 결함7 시드→큐(실제 리플레이 필요), solver 출력 합법성(`solver.compare`/리플레이 없음).

## 게이트 상태
- **G1 (수제 케이스 + 오라클 + Py/JS 동치): 충족, 단 등급은 V-hand + ref-match + 일부 V-source.** 독립 수제 케이스 77건 중 45건이 공개 문서와 대조된 V-source, 나머지 32건은 triangle.js 소스(사양 참조) 기준 ref-match. 엔진 불일치 0건.
- **G2 (실제 리플레이 통계 일치): 미충족.** `.ttrm`(이벤트 포함) 미도착. 프레임 층·시드→큐·PC/스핀 기본값은 UNVERIFIED.

## P1 검증 표
| 항목 | 방법 | 결과 | 태그 | 남은 리스크 |
|---|---|---|---|---|
| 기존 기능 회귀(parse/집계/피드백/build_patterns API) | 골든 A(ML 비활성) 전문 일치 + 상위집합 비교 | 통과(researcher DB 이전 후에도 출력 불변) | V-hand | 골든 B(ML)는 sklearn 버전 의존 |
| JLSTZ 90° 킥 표 | tetris.wiki/Super_Rotation_System 표를 파싱해 `sources/srs_wall_kicks.json`에 저장, 생성기가 표와 단언 + 킥 케이스 15건 | 엔진·JS 일치 | **V-source** | — |
| SRS+ I 킥 표 | harddrop.com/wiki/SRS 의 SRS+ 표와 대조(8전이 전부 일치), 벽 접촉 시 2번째 킥 성공 케이스 | 일치 | **V-source** | SRS(표준)와 SRS+의 첫 두 킥 순서가 다름을 케이스로 고정 |
| T-spin 판정(3코너, front/back, 벽·바닥=점유, 4번째 킥 승격) | tetris.wiki/T-Spin 서술 대조 + spin 케이스 15건 | 일치 | **V-source** | 이동 가능(non-immobile) T 3코너는 triangle 근거(문서는 T-spins 규칙을 immobile과 별개로 서술) |
| all-mini 비T 스핀(이동 불가 → mini, 가능 → none) | tetris.wiki/TETR.IO 서술 대조 | 일치 | **V-source** | 기본 모드 문제는 아래 "중요 발견" |
| 콤보 multiplier(base×(1+0.25x)) | tetris.wiki/TETR.IO 서술 | 일치 | V-source(가산식만) | 기본 공격표 값은 ref-match |
| B2B chaining 추가 줄(연속 2~3→1, 4~8→2, 9~24→3, 25~→4) | TETR.IO 문서 표 대조, 7케이스 | 일치 | V-source(가산분만) | Quad 기본값 4 등은 ref-match |
| B2B charging(streak 4부터 surge 시작 4줄, +1/레벨, 끊을 때 지급, +1/공격) | TETR.IO 문서 서술, 4케이스(surge 0/4/8) | 일치 | V-source | `b2b_charging=[3,3]`(at/base) 매핑은 문서 서술에서 역산한 것 |
| 기본 공격표(single 0/double 1/triple 2/quad 4, TSS 2/TSD 4/TST 6, mini) | triangle `garbageData` 대조 | 일치 | ref-match | 문서의 표가 이미지라 텍스트 대조 불가 |
| 180° 킥 | triangle SRS+ 표 | 일치 | ref-match | 문서가 이미지 설명뿐 |
| TSS/TST place(라인클리어·b2b 시작·공격) | 수제 보드 | 일치 | ref-match | |
| 7-bag 큐/시드 | (이벤트 있는 리플레이 필요) | 미검증 | UNVERIFIED | G2 |
| Python/JS 동치성 | 같은 픽스처를 양쪽에서 deep-equal(3575 + 77) | 불일치 0 | V-parity | 동치성은 정확성 증거가 아님 |
| `movegen` 건전성 | `check_moves.mjs` 2867경로 0 불일치(engine 실행, qa·리드 재현) | 통과 | ref-match | 완전성 오라클 없음 |
| fumen 코덱 | core.fumen vs tetris-fumen(npm) 교차 디코드(빌드 DB의 모든 fumen) + 페이지 수 | 통과 | V-parity | |
| 레거시 simulator 결함 7종 | 규칙 단위는 golden_rules로 이전, 호환 레이어 계약 테스트 | 결함 1·3·4·5 해소 확인 | V-source/ref-match | 결함 2·6·7(프레임/가비지/시드→큐) UNVERIFIED(G2) |

## P2a 검증 표
| 항목 | 방법 | 결과 | 태그 | 남은 리스크 |
|---|---|---|---|---|
| lab_server 보안/에러 코드 | `tests/py/test_server.py` 24건(Host 403, Origin 403, 토큰 401, 경로 이탈 404, 본문 400, 405…) | 통과 | V-hand | Windows 방화벽/브라우저 자동 열림은 체크리스트 |
| 비교 화면 보드 | e2e: 모든 위치(45×2)에서 화면 `gridHash`/`rows`를 core를 쓰지 않는 독립 셀 모델(`tests/e2e/ref_hash.py`)과 대조 | 불일치 0 | V-hand | 대상은 합성 목업(규칙 검증 없음). 실제 solver 출력은 `legality.py`로 별도 검증 예정 |
| 목업 합법성 | `legality.py`(독립 BFS: 큐/홀드 소비, 겹침, 도달성, lines) 적용 | 목업 전 배치 합법 | V-hand | 락 딜레이/회전 횟수 제한 미모델링(상한), 스폰 위치 가정 |
| 재생 결정론·키보드·콘솔 에러·390px 가로 스크롤 | e2e(`play+step`, ArrowRight/Home/End, 5개 라우트 에러 0, 5개 라우트 390px) | 통과 | V-hand | 키 입력 체감 지연은 헤드리스로 못 잼(Windows 체크) |
| builds 화면 보안/오류 처리 | 합성 builds.json: javascript: 링크 미렌더, rel noopener, 깨진 fumen 오류 메시지, 미러 L→J | 통과 | V-hand | |
| builds.json 스키마 | 독립 검증기 + 음성 13종 + 실제 68개(verified 28/partial 21/unverified 19) | 통과 | V-hand | 값이 null인 항목이 많음(출처 미기재 = 모름, 합의됨) |
| 빌드 출처 수치 샘플 대조 | 출처 페이지를 curl로 받아 수치 grep | 일치: PCO 92.46%/84.64%/61.19%(four.lol), Gamushiro 99.09%/78.35%(four.lol), Dot Cannon 4620/5040=91.67%·85.24%(harddrop) | V-source | Gamushiro `coverage=1.0` 근거문은 "모든 오프닝 백에서 구성 가능"(four.lol)과 일치하나 basis 문구의 "거울형 병용"은 four.lol 본문에서 확인 못 함(harddrop 쪽 서술일 수 있음) |

## 중요 발견 (리드/engine 확인 필요)
1. **TETR.IO 멀티플레이의 기본 스핀 규칙은 All-Mini+, 기본 B2B는 charging**이다(tetris.wiki/TETR.IO: All-Mini+가 Beta 1.5.0부터 모든 멀티플레이·ZEN 기본, B2B Charging이 기본, Chaining은 대체된 구 방식). 엔진 `Rules()` 기본값(spin_mode `T-spins` 등)은 이 기본과 다를 수 있다. 실제 리플레이 옵션에서 읽어야 하며, 기본값 의존은 `docs/RULES.md`의 UNVERIFIED 폴백으로 명시할 것(리드 갱신 요청).
2. **기본 공격표·180 킥·올클리어 값은 문서 텍스트로 대조 못 함**(이미지/옵션 의존). 올클리어는 문서가 "표의 올클리어 값은 구버전"이라고 명시하고 Quick Play에서 3줄 + B2B 2 서술 → 엔진 기본(pc_garbage 10, pc_b2b 0)은 폴백으로 유지하고 리플레이 옵션으로 확정.
3. 문서 접근: 내 세션의 WebFetch는 DNS 차단이라 `curl`(Bash)로 받았다. four.lol은 302 리다이렉트(`-L` 필요).

## 남은 리스크 (전체)
- G2 미충족: 프레임 층(DAS/ARR/SDF/가중력/락 딜레이), 시드→큐, 가비지 큐, PC/스핀 기본값이 실제 TETR.IO와 일치하는지 미검증.
- 오라클(triangle.js)과 엔진이 같은 사양을 공유하므로, 문서 대조 불가 항목(기본 공격표 값, 180 킥)은 "TETR.IO와 동일"이라고 단정할 수 없다.
- 미검증 환경: Windows(PyInstaller 빌드, Build Lab 버튼, 키 지연, 4개 언어 표시), Python 3.10, GitHub Actions 실제 실행.
- 솔버: `solver.compare` 출력은 아직 없어 합법성 검증은 훅만 준비(`tests/py/legality.py`, `test_legality.py`).

# QA 보고서 (소유: qa)

갱신: 2026-12-02. 범위: P1(엔진·fumen·빌드 DB) ~ P4(Tk 연동, 추천, 4개 언어, solver/recommender 연결). 등급 정의는 `docs/TESTING.md` ("검증됨" 등급). 이 문서는 **확인된 것만** 확인됨으로 적는다. 접속일은 2026-11-30.

## 현재 실행 결과
| 스위트 | 명령 | 결과 | 환경 |
|---|---|---|---|
| Python 전체 | `python -m pytest -q` | **3816 passed / 0 skipped (samples/my_replays에 G2 리플레이가 있을 때. 없으면 G2 테스트가 skip)** | Windows, master 3df0b8e에서 개발자 PC 재측정(2026-12-02). 이전 사용자 실행값 3792(테스트 이식성 수정 직후), Linux 3779 pass/3 skip은 옛 값 |
| solver/recommender | `python -m pytest solver recommender -q` | 64 passed (solver 48 포함) | Windows(qa 재실행) |
| JS 엔진 | `node --test tests/js/*.test.mjs` | 3665 pass, 0 fail | Windows, master 3df0b8e (2026-12-02) |
| e2e (Playwright) | `run_e2e.mjs` / `run_e2e_p4.mjs` / `run_e2e_practice.mjs` | 50 / 33 / 30 ok, 0 failed | Windows, master 3df0b8e (2026-12-02) |
| 골든 B (sklearn) | `python -m pytest -q -m needs_sklearn` | 선택(allow-failure), sklearn 1.9.1에서 통과 | Linux 기준 |

skip 2건은 G2 대기 항목이다(실제 리플레이가 필요한 결함7 시드→큐, solver 출력 합법성 검증의 리플레이 입력). 이전 보고의 골든 B skip은 sklearn이 설치된 환경에서는 실행된다.

Windows 특성: 서버가 403/405 응답 후 요청 본문을 다 읽지 않고 닫으면 Windows에서 연결 RST가 나는데, 해당 테스트는 재시도로 흡수한다(서버 결함으로 판정하지 않음). 병렬로 다른 테스트가 서버를 쓰는 중 연결 오류가 보이면 그 파일만 단독으로 다시 실행해 구분한다. JS/e2e는 2026-12-02에 개발자 PC(Windows)에서 실행했다. 사용자 체크리스트 실행(Tk 버튼, exe, 키 입력 체감)은 여전히 미검증.

## 게이트 상태
- **G1 (수제 케이스 + 오라클 + Py/JS 동치): 충족, 단 등급은 V-hand + ref-match + 일부 V-source.** 독립 수제 케이스 77건 중 45건이 공개 문서와 대조된 V-source, 나머지 32건은 triangle.js 소스(사양 참조) 기준 ref-match. 엔진 불일치 0건.
- **G2 (실제 리플레이 통계 일치): 미충족.** 이벤트가 있는 `.ttrm`(`samples/my_replays/`)이 없어 `V-replay` 등급은 0건이다.

## 알려진 한계 (정직 목록)
- **프레임 층(DAS/ARR/SDF, 중력, 락 딜레이, 가비지 큐), 시드→큐, 기본 `Rules()` 값(spin_mode, B2B, all-clear)은 UNVERIFIED.** 실제 `.ttrm` 도착 후 G2에서 확정한다. 실제 TETR.IO와 동일하다고 주장하지 않는다.
- **봇 가중치는 합성 데이터에서만 보정**됐다(공격/피스 0.21~0.31 수준). 실제 리플레이 기준 보정이 아니므로 "봇이 사용자보다 낫다"를 단정할 수 없다.
- **`coverage.computed`(solver 정확 DP)는 하한(lower bound)** 이며 공개 수치와 일치하지 않는다(예: PCO 공개 92.46%, Gamushiro 공개 99.09%와 다름). 출처가 쓰는 변형/홀드/미러 해석을 전부 재현하지 못한다. 추천에서는 "공개 수치 대체"가 아니라 참고값으로만 쓰고 `docs/SCHEMA.md`·solver README의 가정/caveat을 함께 보인다.
- **Dot Cannon은 builds.json에 fumen이 없어** 커버리지 계산 불가(`method:"unsupported"`, 공개 수치 4620/5040=91.67%만 인용).
- coverage 계산 지원 범위: 49개 중 지원 21개, 나머지는 `unsupported`(애매한 도해, 피스 수 초과, fumen 없음).
- **Cold Clear 어댑터는 실제 DLL로 한 번도 실행된 적이 없다**(`solver/tests/test_cold_clear.py`는 가짜 DLL 계약 테스트). Windows에서도 미검증. DLL은 저장소/설치본에 포함되지 않고 라이선스도 확인하지 않았다.
- 빌드 DB의 `verified`는 "출처 본문 요약 + 출처에서 fumen을 수집해 디코드·왕복 성공"이며 정확성 독립 검증이 아니다. (verified 24 / partial 25 / unverified 19)
- **Windows에서 미검증**: PyInstaller 번들 실행, Tk "Build Lab 열기" 실제 창, 60fps/키 입력 지연, WebM 다운로드, 방화벽, cp949 콘솔, 4개 언어 글꼴 표시(`docs/WINDOWS_CHECKLIST.md` 참조). Python 3.10과 GitHub Actions 실제 실행도 미검증.
- **ffmpeg GIF/MP4 변환은 선택 기능이며 UNVERIFIED**(ffmpeg 필요, 구현 후 qa가 실행 검증하지 않음).
- en/ja/zh는 초벌 번역(원어민 검수 전), 추천 문구는 한국어만. 설문 없이 추천을 실행하면 약점이 없을 때 빈 목록이 나오는 것이 의도인지 UX 확인 필요.

## 검증 등급 요약
| 등급 | 범위 |
|---|---|
| V-source | JLSTZ/SRS+ I 킥, 3코너 T-spin, all-mini, 콤보 multiplier, B2B chaining/charging, 빌드 이름·수치 샘플 |
| ref-match | 기본 공격표, 180 킥, RNG/7-bag(순서만), movegen, fumen (triangle.js/tetris-fumen 오라클 기준) |
| V-hand | 서버 보안, 화면 보드(독립 셀 모델), 연습, 추천 API/화면, lab_bridge, 합법성 검증기, 빌드 스키마 |
| V-parity | Py/JS 동치(JS 3665), fumen 코덱 교차 디코드 |
| V-replay | **없음** |
| UNVERIFIED | 위 "알려진 한계" 첫 항목 전부, Windows 항목, ffmpeg, Cold Clear |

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

## P2 검증 표 (빌드 DB · 출처 · 규약)
`verified`의 정의(`docs/SCHEMA.md` "builds/1 추가 규약 2"): **출처 본문을 읽고 요약했고 fumen을 출처 페이지에서 직접 수집해 `core.fumen.decode`로 디코드·왕복이 성공함**. 빌드의 정답성이나 커버리지를 독립 재계산했다는 뜻이 아니며, UI·추천에서는 "출처 확인됨" 수준으로만 표현한다. `partial`은 요약만 했거나 fumen/수치 일부 미확인, `unverified`는 스니펫/출처 불명(레거시 15 포함). `coverage.value`는 출처에 적힌 값을 옮긴 것이고 `verified:false`는 "solver 재계산 전"을 뜻한다.

| 항목 | 방법 | 결과 | 태그 | 남은 리스크 |
|---|---|---|---|---|
| `builds.json` 68개(verified 24 / partial 25 / unverified 19, fumen.verified 33) | 독립 스키마 검증기(음성 13+ 케이스), 필수 조건(verified/partial은 claims 있는 출처 필요, verified는 fumen 필요) | 통과 | V-hand | null 값 다수(출처 미기재 = 모름, researcher와 합의) |
| fumen 코덱 교차 | core.fumen vs tetris-fumen(npm) 디코드: 필드·op·페이지 수 | 전부 일치 | V-parity | |
| verified 24개 이름·분류 대조 | four.lol 원문 23개를 curl로 받아 본문 첫머리의 영문명/일본어명과 대조 | 24개 모두 이름 일치(Sakana's TSD→PC는 기호 때문에 자동 문자열 검사는 실패했으나 본문 제목 "Sakana's TSD → PC" 확인) | V-source | 분류(opener/midgame/pc)는 four.lol의 URL 경로 기준과 일치, 단 sd-pc/tt-pc는 경로가 openers/ 이지만 category=pc(이름이 PC라 합리적) |
| verified 수치 대조(8개) | 본문에서 퍼센트 문자열 grep | gamushiro PC 99.09% · black-tea-cannon 커버 33.33%(약 3번 중 1번)/PC 100% · grace-system PC 88.57%, 커버 0.2("약 5번에 1번") · viper 99.999% · sd-pc 97.18% · sakanas-tsd-pc 100% · ilsz-pc 100% · (이전) pco 92.46/84.64/61.19, dot-cannon 91.67/85.24 | V-source | 근사 서술을 수치화한 값(0.2, 0.3333)은 `kind:published`이나 정확값이 아님을 basis에 이미 표기됨 |
| four.lol "miscellaneous" 표시 | 본문 경고 문구 확인 | sailboat, black-tea-cannon, viper, sd-pc, tt-pc, sakanas-tsd-pc 페이지가 "miscellaneous: 초보자는 먼저 다른 셋업을 배우라" 경고를 가짐 | — | 추천 엔진이 초보자에게 이 항목들을 우선 추천하지 않도록 `tags`/`rating` 반영 권고(researcher) |
| 독립 규칙 케이스 | V-source 45/77 (킥 15, 스핀 15, place 6, attack 9) | 엔진·JS 불일치 0 | V-source/ref-match | 위 P1 표 참조 |
| e2e | 50 항목(`run_e2e.mjs`) | 통과 | V-hand | 연습 화면(P3) 계약은 추가 예정 |
| 합법성 검증기를 solver 출력에 적용 | `solver/verify_compare.py`와 별개로 qa `legality.py`로 합성 샘플 2종 검증 | synth_0 통과, **synth_100(가비지 포함) 실패 → 규약 불일치 발견(아래)** | V-hand | 합성 ttrm(oracle 스트림)이라 실제 리플레이 아님 |
| 서버 테스트 안정성 | `test_post_body_validation_400` 간헐 실패(25회 중 1회) 원인 규명·수정, 전체 pytest 20회 반복 | 수정 후 20/20 통과 | V-hand | 아래 원인 |

### 간헐 실패 원인과 수정
서버는 `Content-Length`가 1,000,000을 넘으면 본문을 읽지 않고 400을 쓴 뒤 연결을 닫는다(정상 동작). 1MB 본문을 `http.client`로 보내던 테스트는 서버가 먼저 닫으면 `BrokenPipe/ConnectionReset`을 받아 가끔 실패했다(경쟁). 서버 결함이 아니므로 테스트를 고쳤다: (1) 헤더만 보내는 원시 소켓 테스트로 Content-Length 초과(1,000,001, 5,000,000, -1)가 항상 400임을 결정적으로 검증, (2) 실제 큰 본문은 400 또는 연결 종료 둘 다 허용하되 설정이 저장되지 않음을 확인.


## P3 검증 표 (연습 화면)
| 항목 | 방법 | 결과 | 태그 | 남은 리스크 |
|---|---|---|---|---|
| 연습 보드 정확성 | `run_e2e_practice.mjs`: 같은 시드(5)에서 모델(`ref_model.py`, core 미사용)이 매 수를 계획하고(높이·구멍·요철 휴리스틱) 페이지에 `press/frames`로 입력 → 40 락 전부에서 `rows`/`gridHash`가 독립 모델과 일치, 줄 삭제 13회 포함 | 불일치 0 | V-hand | 모델은 열린 공간 회전(킥 없음)·DAS 없는 탭 이동·하드드롭만 다룸. 킥/스핀/DAS 경로는 golden_rules·webui 단위 검증에 의존 |
| 7-bag 큐 | 관측한 피스 21개가 7개 단위 순열 | 통과 | V-hand | 시드→TETR.IO 큐 일치는 G2 |
| 실제 키보드 경로 | `page.keyboard`로 ArrowLeft(1칸 이동)·Space(하드드롭) | 통과 | V-hand | IME/실제 지연은 Windows 체크 |
| 힌트 따라 완주 + 결과 저장 | 합성 빌드(L,T 2피스)와 실제 builds.json의 연습 가능 31개 모두 힌트만 따라 `success/complete`; 합성 빌드는 `practice_results/*.json`을 읽어 `practice_session/1`, 성공, 배치 셀 == fumen op에서 독립 계산한 셀 | 31/31 완주, 저장 확인 | V-hand | 힌트의 `SD`는 "바닥까지 소프트드롭" 의미라 SDF 41(즉시)에서만 2프레임으로 따라가짐(기본 SDF 6에서는 키를 더 오래 눌러야 함) |
| 이탈 경고 → 되돌리기 | 첫 피스를 가이드 밖에 놓으면 `deviating`/배너/`mistakes=1`, `undo` 후 `pieces=0`, `undoCount=1`, 배너 사라짐 | 통과 | V-hand | |
| 설정 반영 | 서버에 settings POST(das=3 arr=0 vs das=30) 후 재로드: 10프레임 좌측 홀드가 벽 도달 vs 1칸 | 통과 | V-hand | sdf/lockDelay 반영은 단위 검증만 |
| 콘솔 에러/390px | 4개 연습 라우트 | 에러 0, 가로 스크롤 없음 | V-hand | |

## P4 대비 검증 표 (lab_bridge · 추천 API · 다국어)
| 항목 | 방법 | 결과 | 태그 | 남은 리스크 |
|---|---|---|---|---|
| `lab_bridge`(tk 비의존) | `test_lab_bridge.py` 16건: 한글+공백 경로, `make_id` 충돌/안전, `plan_jobs` 한도/부분 오류, `run_analysis` 진행률 단조·index.json 갱신/중복 교체·부분 실패(done+errors)/전체 실패(error)/취소(다음 라운드 미시작), `open_lab` 브라우저 1회·재호출 시 재분석 없음·UTF-8 agg.json·잔류 스레드 없음·계획 예외가 스레드 밖으로 새지 않음 | 통과 | V-hand | 실제 solver 종단(합성 ttrm)은 solver 팀 테스트에 의존 |
| Tk 연결 메서드 | `test_gui_bridge_glue.py`: tk 없이(별도 프로세스, `tk.Tk`만 실제 클래스) `_remember_for_lab`/`_open_lab` 성공/실패(messagebox)/예외 삼킴 | 통과 | V-hand | 실제 창에서의 버튼 배치/활성은 Windows 체크 |
| 서버 jobs/cancel API | `/api/jobs` 항상 200, cancel 등록/미등록(404 "no such job")/없는 job, 토큰 401 | 통과 | V-hand | |
| 추천 API | status, agg 없음 409, 허용값 밖 400(6종), 응답 `recommendation/1`: rank 연속·점수 내림차순·build_id 실재·근거(survey/agg 필드)가 입력/실제 통계와 일치·avoid 속성 제외 | 통과 | V-hand | editorial tags는 점수·제외에 쓰지 않는 설계(예: bt-cannon은 태그 `pc`가 있어도 avoid=pc에서 제외되지 않음) — UX 관점에서 확인 필요 |
| 추천 화면 | e2e: 분석 없음(실행 불가) → agg.json 있음 → 설문 없이 실행하면 빈 목록(약점이 없는 상위 티어) → 선호/목표 설정 후 카드 표시, 390px | 통과 | V-hand | 설문 없이 빈 목록이 나오는 것이 의도인지 UX 확인 |
| 4개 언어 | `test_locales.py`(키 집합 동일, 빈 값 없음, `{placeholder}` 보존, 한글 원문 그대로 남은 번역 ≤3, webapp이 쓰는 정적 `lab.*` 키 전부 존재) + `run_e2e_p4.mjs`(4언어 x 10라우트: 생키 노출 0, 콘솔 에러 0, 언어별 내비게이션 문구가 서로 다름) | 통과 | V-hand | 번역 품질/폰트 렌더링은 사람 확인(Windows 체크) |

## 중요 발견 (리드/engine 확인 필요)
0. **`garbage_events.piece_index` 규약: 해결됨.** `docs/SCHEMA.md`가 "0-based k번째 락 직후, 배치 k+1 전에 적용"으로 확정했고, `webapp/js/lib/gamefacade.js`가 이를 따른다(piece_index=k는 p=k+1 스냅샷에 반영).
1. **TETR.IO 멀티플레이의 기본 스핀 규칙은 All-Mini+, 기본 B2B는 charging**이다(tetris.wiki/TETR.IO: All-Mini+가 Beta 1.5.0부터 모든 멀티플레이·ZEN 기본, B2B Charging이 기본, Chaining은 대체된 구 방식). 엔진 `Rules()` 기본값(spin_mode `T-spins` 등)은 이 기본과 다를 수 있다. 실제 리플레이 옵션에서 읽어야 하며, 기본값 의존은 `docs/RULES.md`의 UNVERIFIED 폴백으로 명시할 것(리드 갱신 요청).
2. **기본 공격표·180 킥·올클리어 값은 문서 텍스트로 대조 못 함**(이미지/옵션 의존). 올클리어는 문서가 "표의 올클리어 값은 구버전"이라고 명시하고 Quick Play에서 3줄 + B2B 2 서술 → 엔진 기본(pc_garbage 10, pc_b2b 0)은 폴백으로 유지하고 리플레이 옵션으로 확정.
3. 문서 접근: 내 세션의 WebFetch는 DNS 차단이라 `curl`(Bash)로 받았다. four.lol은 302 리다이렉트(`-L` 필요).

## 업로드 분석: 시간 추정 보정 · PyInstaller 번들 확인 (2026-12-02, Windows)
- **시간 추정(`lab_upload.SEC_PER_PIECE`)**: 다른 부하 없는 상태에서 리플레이 3개(ln_01, ln_02, p01)의 최근 라운드 16개(34~468피스)를 프로필 `fast`로 `build_replay_compare` 전체를 순차 실행해 쟀다. wall/피스: 평균 0.25, p50 0.22, p75 0.33, 최대 0.42, 전체 가중 0.26(프로세스 CPU는 wall의 약 95%). 상수는 p75 올림 **0.35**, 고정 비용 `OVERHEAD_SEC`는 2.0 유지(집계 import 콜드 기준). 이전 1.1은 부하가 있던 기기 측정이라 4배 이상 과대했다. JS(`uploadtime.js`)는 상수를 복제하지 않고 서버 `est_seconds`만 쓰며, Python 테스트도 `estimate_seconds()` 값과 비교하므로 숫자 하드코딩이 없다. 편차는 여전히 크다(기기 의존) — UI에서 '추정치'로만 표시.
- **번들 확인**: 가상환경(PyInstaller 6.22, 저장소 requirements)에서 `tetrio_coach.spec`으로 빌드 성공(약 2분, 산출물은 저장소 밖). `webapp/`, `data/builds/builds.json`, `locales/*.json`, `recommender/weights.json`, `solver/weights.json`, `solver/discovered_builds.json`, `training/models/*.pkl`이 번들에 있고 `lab_upload`·`tetrio_coach`·`core.replay`·`solver.compare`가 PYZ에 포함된다. 실제 `TetrioCoach.exe`는 8초간 크래시 없이 떴다(GUI라 그 이상은 미확인).
- **동결 환경 업로드 분석**: exe 에는 Lab 서버만 띄우는 CLI 진입점이 없다(Tk 버튼 경로뿐). 같은 spec에서 진입 스크립트와 콘솔 옵션만 바꾼 프로브 exe(저장소 밖)로 `lab_server.start` -> `/api/upload` -> `/api/analyze`를 돌려 `_aggregate`의 지연 `import tetrio_coach`가 동결 상태에서 동작함을 확인했다: 4라운드(158피스) 분석 `state=done`, `errors=[]`, `agg.json` 생성, 실제 wall 35.7s(추정 0.35*158+2=57s).
- **미검증**: 실제 `TetrioCoach.exe`(진입 스크립트가 `tetrio_coach.py`)를 통한 Tk "Build Lab 열기" 클릭 경로, 설치본(`installer.nsi`), 다른 기기에서의 속도.

## 남은 리스크 (전체)
위 "알려진 한계"를 참조. 오라클(triangle.js)과 엔진이 같은 사양을 공유하므로 문서 대조 불가 항목(기본 공격표 값, 180 킥, 올클리어)은 "TETR.IO와 동일"이라고 단정할 수 없다. 위 "중요 발견" 0번(`garbage_events.piece_index` 규약)은 현재 HANDOFF 기준 "k번째 락 직후(0-기반)"로 정리됐으나, 소비자(webui `gamefacade.js`)가 그에 맞게 고쳐졌는지는 이 문서에서 재확인하지 않았다(리드 확인 필요).

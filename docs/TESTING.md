# TESTING

Build Lab 테스트 체계 (소유: qa). 새 런타임 의존성 없음. 개발 전용 의존성은 `requirements-dev.txt`(pytest)와 `tests/e2e/package.json`(Playwright).

## 실행

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt   # (tkinter 없어도 됨)
python -m pytest -q                       # Python 전체 (+ node:test를 test_js_suite.py가 호출)
node --test tests/js/*.test.mjs           # JS 엔진 테스트만 (Node 22+). 주의: `node --test tests/js/`(디렉터리 인자)는 이 Node에서 실패하므로 글롭 형태를 쓴다
python -m pytest -q -m needs_sklearn      # 골든 B (scikit-learn 필요, 선택/allow-failure)
```

- `tkinter`/`matplotlib`/`scikit-learn`이 없는 환경(이 샌드박스, CI)에서도 돌아간다. `tests/conftest.py`가 tkinter가 없을 때만 스텁을 주입한다(`tetrio_coach.py`는 수정하지 않음).
- conftest는 HOME/USERPROFILE을 임시 폴더로 격리하고, **루프백 외 네트워크 연결을 차단**한다(우발적 외부 호출은 `RuntimeError`로 실패).
- 현재 결과(2026-12-02, master 3df0b8e): pytest 3816 passed / 0 skipped (samples/my_replays에 G2 리플레이가 있을 때. 없으면 G2 테스트가 skip), JS 3665 pass, e2e 50 + 33 + 30. 상세와 등급은 `docs/QA_REPORT.md`. skip은 G2(실제 `.ttrm` 필요)와 선택 의존성(sklearn) 때문이다.
- Windows 특성: 서버가 403/405를 쓰고 본문을 다 읽지 않은 채 닫으면 RST가 나므로 서버 테스트는 재시도한다. 병렬 실행 중 연결 오류가 보이면 그 파일만 단독 재실행한다.
- 마커: `needs_sklearn`, `needs_node`, `e2e`, `slow` (`pytest.ini`).

## 구조

```
pytest.ini
tests/
  conftest.py                  tkinter 스텁, HOME 격리, 네트워크 차단, no_ml 픽스처
  golden/                      qa 소유
    golden_lib.py              골든 계산 로직(테스트와 생성기가 공유)
    gen_golden.py              골든 재생성 (--update / --update-ml) — 리드 승인 필수
    regression_a.json          골든 A: ML 비활성 기준 (필수 녹색)
    regression_b_ml.json       골든 B: scikit-learn 있을 때만 (선택)
    inputs/*.ttrm              수제 합성 입력 + 오류 입력
  golden_rules/                qa 독립 수제 규칙 케이스 (parity_fixture/1, src:"hand", note=출처 필수)
  fixtures/parity/             engine 생성 (src: oracle|hand|replay)
  py/                          pytest
  js/                          node:test (*.test.mjs, 의존성 0)
  e2e/                         Playwright (P2부터; package.json은 devDependency 전용)
```

## 회귀 골든 정책

- 대상: `parse_local_ttrm`, `compute_aggregates_v2`, `generate_full_feedback`(coaching/roadmap 전체 문자열), `analyze_build_usage`와 `build_patterns` 공개 API.
- `build_api`(get_all_builds/get_build_info/get_recommendations_for_tier)는 **상위집합 비교**: 기존 빌드의 기존 키/값은 불변이어야 하고 새 키 추가만 허용. 기존 빌드 삭제/순서 변경은 실패.
- `filepath`는 basename으로 정규화. 현재 시각·난수·네트워크는 골든 경로에 없음(2회 실행 sha256 동일 확인).
- 골든 A는 `training.ml_model` import를 막아(`sys.modules[...]=None`) ML 경로를 비활성화한다. 번들 `.pkl`이 sklearn 버전 의존이라 ML 결과는 골든 B에만 둔다(메타에 sklearn 버전 기록).
- **골든 갱신은 리드 승인 필수.** `python tests/golden/gen_golden.py --update` 후 diff를 `docs/QA_REPORT.md`에 남긴다.
- 알려진 동작(회귀 고정, 버그 아님으로 판정 안 함): 평면 리스트 `rounds`는 단일 스코어보드로 취급(`messy_minimal`).

## 독립 수제 규칙 케이스 (`tests/golden_rules/`)

- `python tests/golden_rules/gen_rules.py`가 `rules_*.json`을 생성한다(결정적). **engine 구현/픽스처를 보지 않고** 작성했고, 기대값은 (a) ASCII 보드로 사람이 설계한 시나리오의 손계산, (b) 생성기 안의 독립 SRS 참조 구현(박스 모델 + 킥 표, 생성 시 자체 단언)으로 산출한다.
- `match:"subset"`: `out`에 적은 필드만 비교한다(list는 길이·원소 일치). `src`: `hand`(설계), `qa-ref`(참조 구현으로 시드 고정 탐색한 보드, 예: TST/Fin 4번째 킥).
- 각 케이스에는 `grade`(`V-source`|`ref-match`|`V-hand`)와, V-source면 `sources`(URL)·`accessed`(접속일)가 있다(`test_parity_fixtures.py`가 강제). 문서 표는 `sources/srs_wall_kicks.json`에 옮겨 두고 생성기가 단언한다. 현재 77건 중 V-source 45건.
- 출처 표기(note 접두): `[G]` Tetris Guideline SRS 표준(기억 기반, tetris.wiki 직접 열람 못 함), `[T]` triangle.js(@haelp/teto 4.2.8) 소스(`kicks/data.ts` SRS+, `damageCalc`, `#detectSpinFromCorners`, `#isTSpinKick`)를 사양 참조로만 사용. 문서는 Bash `curl`로 받았다(WebFetch는 이 세션에서 DNS 차단; four.lol은 302라 `-L`). 문서에 텍스트로 있는 항목(JLSTZ·SRS+ I 킥, 3코너 규칙, multiplier 콤보 식, B2B chaining/charging, all-mini)은 V-source로 승격했고, 문서가 이미지뿐인 기본 공격표·180 킥은 ref-match(triangle)다.
- 기본값 의존을 줄이려고 kick/spin 케이스는 `rules:{kickset:"SRS+", spin_mode:"T-spins"}`, place/attack 케이스는 `b2b_charging:null`을 명시한다.

## Python/JS 동치성 (parity_fixture/1)

`{ "schema":"parity_fixture/1", "suite":"..", "cases":[{ "id","op","in","out","src","note" }] }`
Python은 `core.api.run_op(op, in)`, JS는 `webapp/js/engine/index.js`의 `runOp(op, in)`을 호출해 `out`과 deep-equal 비교한다. **둘 다 픽스처와 일치 == Py/JS 동치**(`V-parity`). 이는 정확성의 증거가 아니다(두 구현이 같은 오류를 공유할 수 있음): 정확성은 `src:"oracle"`(triangle.js 차분)·`src:"hand"`(qa 독립 수제)·`src:"replay"`로 판단한다. 구현되지 않은 op(`unsupported op` 예외)는 skip.

## "검증됨" 등급 (QA_REPORT의 모든 항목에 하나를 붙인다)

| 태그 | 의미 |
|---|---|
| `V-replay` | 실제 `.ttrm` 이벤트 재생 결과가 파일의 `endcontext` 통계와 일치 |
| `V-source` | 외부 출처 수치(URL, 접속일)와 일치 |
| `V-hand` | 수제 케이스로 규칙 단위 확인(TETR.IO와 같다는 주장 아님) |
| `V-parity` | Python/JS가 같은 픽스처에서 100% 일치(동치성만) |
| `UNVERIFIED` | 위 어느 것도 없음 — 보고서/UI에 그대로 표기 |

## 레거시 시뮬레이터 (`test_legacy_simulator_compat.py`)

`training/board_simulator.py`는 core 호출 호환 레이어가 됐다(engine). 구 결함 7종 중 규칙 단위(T-Spin, 180 킥, I 킥 순서, 공격량)는 `golden_rules`로 이전해 검증하고, 호환 레이어는 키/타입과 180 킥만 확인한다. 프레임/가비지/시드→큐(결함2·6·7)는 G2(실제 리플레이) 전까지 UNVERIFIED.

## 합법성 검증기 (`tests/py/legality.py`, `test_legality.py`)

`replay_compare/1` 문서의 큐/홀드 소비, 셀 겹침·범위, 스폰에서의 도달성(독립 BFS, SRS+ 킥), 라인 수, 가비지 이벤트 주입을 core/solver를 import하지 않고 검증한다. 자기 점검(양성/음성)과 목업 검증이 있고, `solver.compare`와 `samples/my_replays/*.ttrm`이 있으면 솔버 출력도 검증한다.

## e2e (`tests/e2e/`)

스크립트 3개(공용 헬퍼 `common.mjs`): `run_e2e.mjs`(비교/빌드/데모/서버 계약), `run_e2e_practice.mjs`(연습: 독립 모델 대조, 힌트 완주, 결과 저장, 되돌리기, 설정), `run_e2e_p4.mjs`(4개 언어, 추천 화면). 연습 e2e의 독립 모델은 `ref_model.py`(core 미사용, 자체 휴리스틱으로 수를 계획).

기존 설명:

`node tests/e2e/run_e2e.mjs [--shots DIR]` (또는 `pytest -m e2e`). `server_stub.py`가 임시 포트 서버를 띄우고 종료 시 정리한다. 화면의 `gridHash`/`rows`를 `ref_hash.py`(셀 기반 독립 모델)와 대조하고 콘솔 에러 0, 390px 가로 스크롤 없음, builds/demo 라우트, 토큰 거부를 확인한다. Playwright는 `tests/e2e/package.json`(devDependency)이거나 `PW_NODE_PATH`로 찾는다.

## 빌드 DB 교차검증

`test_builds_schema.py`(독립 스키마 검증기), `test_builds_fumen_crosscheck.py`(core.fumen vs tetris-fumen, 페이지 수), 출처 수치 샘플 대조는 QA_REPORT에 기록한다.

## 서버 (`test_server.py`)

`lab_server.start()` 임시 포트/127.0.0.1 바인딩, Host(403), Origin(403), 토큰(401), 경로 이탈(404), 본문 검증(400), 데이터 이름 규칙, 405, 404 코드를 고정한다. 정본은 `lab_server.py`이며 값이 바뀌면 webui가 알리고 이 테스트를 갱신한다.

## 알려진 환경 한계

- tkinter GUI는 헤드리스에서 검증 불가 → `docs/WINDOWS_CHECKLIST.md`로 사용자 확인.
- 키 입력 체감 지연은 Playwright 합성 이벤트로 측정 불가(로직만 검증).
- Cold Clear DLL(Windows)은 여기서 테스트 불가(어댑터는 가짜 DLL 계약 테스트만, 실제 DLL 실행은 한 번도 없음).
- ffmpeg GIF/MP4 변환(선택 기능)은 자동 검증 대상이 아니다(UNVERIFIED).
- `solver`·`recommender` 테스트는 각 패키지의 `tests/`에 있고 루트 `python -m pytest -q`에 포함된다.

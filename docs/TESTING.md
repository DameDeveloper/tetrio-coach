# TESTING

Build Lab 테스트 체계 (소유: qa). 새 런타임 의존성 없음. 개발 전용 의존성은 `requirements-dev.txt`(pytest)와 `tests/e2e/package.json`(Playwright).

## 실행

```bash
python -m pip install -r requirements-dev.txt numpy
python -m pytest -q                       # Python 전체 (+ node:test를 test_js_suite.py가 호출)
node --test tests/js/*.test.mjs           # JS 엔진 테스트만 (Node 22+)
python -m pytest -q -m needs_sklearn      # 골든 B (scikit-learn 필요, 선택/allow-failure)
```

- `tkinter`/`matplotlib`/`scikit-learn`이 없는 환경(이 샌드박스, CI)에서도 돌아간다. `tests/conftest.py`가 tkinter가 없을 때만 스텁을 주입한다(`tetrio_coach.py`는 수정하지 않음).
- conftest는 HOME/USERPROFILE을 임시 폴더로 격리하고, **루프백 외 네트워크 연결을 차단**한다(우발적 외부 호출은 `RuntimeError`로 실패).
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

## 레거시 시뮬레이터 결함 (`test_legacy_simulator_bugs.py`)

`training/board_simulator.py`의 결함 재현은 "올바른 동작"을 단언하는 `xfail(strict=True)`다. 결함이 고쳐지면 XPASS로 실패하므로 마커를 제거한다. 결함4(I 킥 테이블: SRS vs SRS+)는 출처 확인 후 추가 예정, 결함7(시드→큐)은 실제 리플레이 필요(skip, UNVERIFIED).

## 알려진 환경 한계

- tkinter GUI는 헤드리스에서 검증 불가 → `docs/WINDOWS_CHECKLIST.md`(P4)로 사용자 확인.
- 키 입력 체감 지연은 Playwright 합성 이벤트로 측정 불가(로직만 검증).
- Cold Clear DLL(Windows)은 여기서 테스트 불가.

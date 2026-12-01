# Build Lab 개발 계획 (P0 초안 — 사용자 승인 대기)

작성: 팀 리드. 상태: **DRAFT**. 승인 전에는 팀원을 생성하지 않는다.

## 1. 레포 분석 결과 (직접 확인한 사실)

| 항목 | 확인 내용 | 계획에 미치는 영향 |
|---|---|---|
| `sample_replay.ttrm` | `endcontext`(통계)만 있고 **`replay: {}` — 이벤트가 0개** | 엔진 검증용 픽스처로 쓸 수 없음. 실제 리플레이는 사용자 제공(`samples/my_replays/`)이 필요 |
| `training/board_simulator.py` | `simulate_round`에 7-bag RNG(mulberry32 계열)와 DAS/ARR가 있으나, ① T-Spin이 "4모서리 중 3개"만 보고 **마지막 동작이 회전인지·Mini 여부를 보지 않음**, ② `last_kick_used`가 항상 False(버그: kick 적용 후 비교), ③ 180° 회전은 킥 없음, ④ I피스 킥이 표준 SRS(SRS+ 아님), ⑤ 공격량 계산 없음, ⑥ 가비지 상승 시 현재 피스 충돌 미처리, ⑦ 시드→큐가 TETR.IO와 일치하는지 **미검증** | 엔진 팀원의 1순위 작업. 교정 후에도 "ttrm 통계와 일치"를 증거로만 완료 처리 |
| `training/build_patterns.py` | 16개 빌드가 텍스트 dict. 보드/fumen 없음. `feedback_generator`가 import | 시그니처 유지하며 `data/builds/builds.json`에서 읽도록 이전 |
| `training/cold_clear_engine.py` | ctypes 래퍼. DLL(`lib/cold_clear.dll`)은 gitignore, **이 샌드박스(Linux)에선 테스트 불가** | Cold Clear는 "있으면 사용" 선택 경로. 내장 빔서치가 기본 경로이자 CI 경로 |
| 테스트 | 없음 | `qa`가 pytest 골격부터 구축 |
| 환경 | Python 3.13, Node 22, pytest, numpy, Pillow, ffmpeg 설치됨 / Cold Clear 없음 | JS 엔진 테스트는 Node 내장 `node:test`로 가능(의존성 0) |
| 네트워크 | `four.lol`, `harddrop.com`, `tetris.wiki`, `tetr.io` **직접 접속 불가**(DNS/프록시 차단). WebSearch(스니펫)는 동작, `raw.githubusercontent.com`은 응답 | 리서치 방식 결정 필요 → §7 질문 1 |

## 2. 아키텍처 (지시서 기본안 + 수정 제안)

기본안 유지: Python/JS 두 벌 코어 + 골든 픽스처 동치성, fumen 기반 빌드 표현, 로컬 웹앱(`webapp/`, 빌드 도구 없음), JSON 교환, Cold Clear 우선·내장 빔서치 폴백.

수정/구체화 제안:
1. **fumen 코덱을 1급 컴포넌트로 추가** (`core/fumen.py`, `webapp/js/engine/fumen.js`). 인코딩 스펙은 공개 문서를 보고 **직접 구현**(외부 코드 미도입 → 라이선스 이슈 없음). 라운드트립 테스트로 검증. 소유: `engine`.
2. **JS 코어는 DOM 의존 없는 ES module**로 작성해 Node와 브라우저가 같은 파일을 쓴다. 실시간 조작(DAS/ARR/SDF/락 딜레이)은 `webapp/js/play/`(webui 소유)로 분리하고 규칙 엔진은 "상태 + 입력 → 상태"의 순수 함수로 유지.
3. **로컬 서버는 Python 표준 라이브러리 `http.server`**, `127.0.0.1` 바인딩, 임시 포트. 새 의존성 0. PyInstaller에는 `webapp/`, `data/builds/`를 `datas`로 추가.
4. **분석 결과 → Build Lab 전달**: Tkinter가 `~/.tetrio_coach/lab/`(쓰기 가능 앱 디렉터리)에 JSON을 쓰고 서버가 이를 서빙.
5. 새 Python 의존성: 런타임 **없음**(numpy는 기존). 개발 전용 `requirements-dev.txt`에 pytest. 영상 내보내기(선택)는 Pillow + 시스템 ffmpeg 감지 시에만 활성화(필수 의존성 아님).
6. **"검증됨" 정의**를 문서화: (a) 실제 ttrm 리플레이로 재현 통계 일치, (b) 외부 출처 수치와 일치, (c) 둘 다 없으면 `unverified`. 샘플 리플레이에 이벤트가 없으므로 사용자 리플레이가 오기 전까지 엔진은 **"규칙 단위 테스트(손으로 만든 TSD/킥 케이스) 기준 검증"** 까지만 주장한다.

## 3. 디렉터리/파일 소유권

| 경로 | 소유 | 비고 |
|---|---|---|
| `core/` (Python 규칙 엔진, fumen, 리플레이 추출) | engine | `training/board_simulator.py`는 호환 레이어로 축소 |
| `webapp/js/engine/` | engine | Python과 동일 사양 JS |
| `tests/fixtures/` | engine 생성, qa 공동 검토 | 골든 픽스처(JSON) |
| `solver/` | solver | 봇, 경로탐색, 커버리지, 발굴 |
| `training/cold_clear_engine.py` | solver | |
| `data/builds/`, `recommender/` | researcher | |
| `training/build_patterns.py` | researcher | 시그니처 유지 |
| `webapp/` (engine 제외), `locales/*.json` | webui | |
| `tetrio_coach.py` GUI 부분, `lab_server.py`(신규, 서버 런처) | webui | 분석/파서 함수는 **수정 금지** |
| `tests/`(fixtures 제외), `.github/workflows/`, `docs/TESTING.md`, `docs/QA_REPORT.md` | qa | |
| `docs/BUILD_LAB_PLAN.md`, `docs/SCHEMA.md`, `docs/RULES.md`, `THIRD_PARTY_NOTICES.md`, `requirements*.txt`, `tetrio_coach.spec`, `build.py`, `README.md` | **lead** | 팀원은 변경이 필요하면 리드에게 요청 → 리드가 일괄 반영(충돌 방지) |

## 4. JSON 스키마 초안 (확정본은 `docs/SCHEMA.md`)

공통: 모든 파일에 `"schema": "<name>/1"`. 좌표계는 보드 **y=0이 바닥**(웹 렌더링·fumen 친화), 회전 0~3(0=스폰, 1=R, 2=180, 3=L), 피스 문자는 `I O T S Z L J`. (기존 simulator의 y-down은 `core` 안에서 변환 후 외부에는 노출하지 않는다.)

**placement** = `{ "piece":"T", "x":4, "y":1, "r":2, "hold":false, "spin":"none|mini|full", "lines":2, "attack":4, "b2b":1, "combo":0 }` — `x,y`는 피스 회전 중심 셀 좌표.

```jsonc
// replay_compare.json
{
  "schema": "replay_compare/1",
  "source": {"file":"my.ttrm","round":1,"player":"name","seed":123456},
  "queue": ["T","I","O", ...],                 // 전체 피스 순서(홀드 전 원본 큐)
  "mine": [ <placement>, ... ],
  "bot":  [ <placement>, ... ],                // 같은 큐 소비 순서
  "bot_info": {"engine":"beam|coldclear","width":200,"lookahead":5},
  "eval": {"mine":[...], "bot":[...]},         // 피스별 누적 평가값(그래프용)
  "divergence": [ {"index":12,"gain":3.4,"tags":["hole_created","missed_tsd"],"note":"..."} ],
  "summary": {"mine":{"attack":..,"holes":..}, "bot":{...}}
}

// builds.json
{
  "schema": "builds/1",
  "builds": [{
    "id":"tki-3","names":["TKI","TKI-3"],"category":"opener|midgame|pc|combo|defense",
    "fumen":"v115@...", "mirror":true,
    "requires":{"pieces":["I"],"note":"early I"},
    "coverage":{"value":0.62,"source":"url|computed","verified":false},
    "output":{"attack_lines":4,"kind":"TSD"},
    "difficulty":"easy|medium|hard","memorization":1,
    "followups":["lst","pc-after-tki"],
    "strengths":"...","weaknesses":"...","counters":"...",
    "sources":[{"url":"https://...","accessed":"2026-..","note":"요약 근거"}],
    "verified": false
  }]
}

// practice_session.json
{
  "schema": "practice_session/1",
  "mode":"replay_queue|build|random",
  "queue":[...], "seed": 123,
  "target":{"build_id":"tki-3","fumen":"v115@...","guide_pieces":[ <placement>, ... ]},
  "handling":{"das":6.5,"arr":0,"sdf":40},
  "result":{"success":true,"time_ms":..., "mistakes":[{"index":4,"expected":<placement>,"actual":<placement>}]}
}
```

## 5. 마일스톤 / 게이트 (지시서 §4 유지, 계획 변경점만 표기)

| 단계 | 변경/구체화 | 게이트 |
|---|---|---|
| P0 | 이 문서 + 사용자 승인 | 승인 |
| P1 | engine(core + JS + fumen), researcher(수집 시작·스키마 검증기), qa(pytest/node:test 골격, 수제 규칙 케이스), webui(보드 렌더러·스키마 목업). **solver는 P1에서 core API 확정 대기 → 빔서치 설계서만 작성** | Python/JS 동치성 100% |
| P2 | solver 봇+분기점+경로탐색+커버리지, webui 비교 뷰어, researcher DB 완성 | 리플레이 1개로 비교 재생 완주 (**사용자 리플레이 필요**) |
| P3 | 연습 플레이, 추천 엔진, 신규 빌드 발굴 | 추천→상세→연습 흐름 |
| P4 | Tkinter 연동, i18n 4개 언어, spec/installer, (선택) 영상, 문서 | qa 최종 녹색 + PyInstaller 실행 확인 (**Windows 실행은 이 샌드박스 불가 → Linux 빌드까지 검증, Windows 확인은 사용자 몫**) |

## 6. 위험과 한계 (미리 밝혀둠)

- **TETR.IO 공식 규칙 사양 접근 제한**: 공식 사이트 접근 불가. 킥/공격 테이블은 WebSearch로 확인 가능한 공개 자료 + 사용자 리플레이 재생으로 검증. 못 한 항목은 `docs/RULES.md`에 "미검증".
- **시드 → 큐 일치**는 실제 이벤트가 있는 리플레이가 있어야 검증 가능 (샘플엔 없음). 리플레이에 `full` 이벤트의 `bag`이 있으면 그걸 우선 사용(시드 재현 실패 시 폴백).
- **Cold Clear**는 Windows DLL이라 여기선 실행 검증 불가 — 코드는 폴백 안전하게만 유지.
- **커버리지 수치 비교**는 공개 수치가 필요한데 사이트 접근 제한 시 근거 수집이 약해질 수 있음.
- 빌드 40개 이상 목표는 "출처 있는 것만"이므로 접근 가능한 자료량에 따라 미달할 수 있음 (미달 시 숫자를 채우지 않고 보고).
- 에이전트팀 실험 기능(plan approval 모드)이 이 세션에는 없음 → 팀원은 **이름 있는 서브에이전트**로 생성하고, "구현 전 계획을 보고하고 종료 → 리드가 승인 후 구현 단계로 재개(SendMessage)" 방식으로 승인 게이트를 대체한다.

## 8. 승인된 결정 (사용자 확정)

1. **네트워크**: 사용자가 `four.lol`, `harddrop.com`, `tetris.wiki`, `fumen.zui.jp`, `knewjade.github.io`를 허용 목록에 추가 예정. 추가 전: WebSearch/WebFetch로 빌드 목록·출처 조사. **fumen 원문 수집·검증은 허용 후 셸로**. WebFetch로 얻은 fumen은 `"verified": false`.
2. **브랜치**: `claude/tetrio-coach-build-lab-n2np01`. push/PR은 사용자가 요청할 때만.
3. **리플레이**: 사용자가 `.ttrm` 5~10개를 `samples/my_replays/`(gitignore 등록됨, 커밋 금지)에 제공 예정. 도착 전에는 `sample_replay.ttrm`과 **합성 큐**로 개발.
4. **Windows**: 사용자가 직접 확인. 대신 (a) 경로·인코딩(`encoding='utf-8'`, `pathlib`)·서버 포트(임시 포트, 127.0.0.1) 크로스플랫폼 유지, (b) Linux에서 pytest + Node 엔진 테스트 + **헤드리스 브라우저(Playwright) 웹앱 테스트** 통과, (c) `docs/WINDOWS_CHECKLIST.md`(PyInstaller 빌드, Build Lab 버튼, 키 입력 지연, 4개 언어 표시 등 명령·확인 항목) 작성(소유: qa, P4 최종화).

## 9. P1 계획 승인 시 리드 결정 (팀원 5명 보고서 반영)

**공통**
- 좌표/스키마: `docs/SCHEMA.md` 확정. 외부 `(x,y,r)`은 fumen 피벗 규약 + 모든 placement에 `cells` 병기(D1). 선택 필드 `t, frame, pc, heights, holes, garbage_in` 허용.
- 리플레이 층(DAS/ARR/중력/락/가비지 타이밍)은 **Python 전용**, JS는 규칙 층(placement 수준)만 동치 구현(D2). 완료 게이트는 둘로 분리: (G1) 수제 케이스+오라클 일치, (G2) 사용자 리플레이 통계 일치. G2 전에는 프레임 층·큐 일치를 `unverified`로 표기.
- 검증 등급: `V-replay / V-source / V-hand / V-parity / UNVERIFIED` (qa 정의). 엔진 규칙은 현재 `ref-match`(triangle.js 소스 기준)까지만, 공식 문서 대조 불가 항목은 `docs/RULES.md`에 미검증.
- 오라클(D3): `tools/oracle/`(engine 소유, 개발 전용)에서 npm 패키지 `@haelp/teto`(triangle.js, MIT)·`tetris-fumen`(MIT)을 **사양 참조·차분 오라클로만** 사용. (정정: engine 보고에 따라 일부 규칙 코드는 MIT 파생물임 → THIRD_PARTY_NOTICES에 라이선스 전문과 파생 파일 목록 기재) **TETR.IO 서버 연결 기능은 절대 호출 금지**. 생성된 JSON만 커밋, `node_modules`는 gitignore. THIRD_PARTY_NOTICES에 "사양 참조/오라클"로 기재(리드).
- 기존 16개 빌드는 **삭제하지 않는다**(feedback 출력 불변). 출처 불명은 `status:"unverified"`로 이전, 제거 여부는 사용자 결정으로 보류.
- `training/feedback_generator.py`: researcher가 **공개 래퍼 `estimate_tier(profile)` 추가만** 허용(기존 출력 불변, 골든으로 확인).
- 골든(qa): ML 비활성 기준 필수, sklearn 있을 때만 선택 테스트. `tetrio_coach.py` 소스는 건드리지 않고 conftest에서 tkinter 스텁. 골든 갱신은 리드 승인 필수.
- `solver.compare.build_replay_compare(source, player, round_idx, progress_cb, cancel_event) -> dict(replay_compare/1)`는 **solver 소유**. 기본 프로파일 `fast`(진행률·취소 지원), CLI 기본은 `default`.
- 설정은 서버 `settings.json`에 저장(localStorage 미사용). 영상 내보내기: 브라우저 MediaRecorder(WebM) + 시스템 ffmpeg 있을 때만 GIF/MP4 변환 (Pillow 불필요). 빌드 텍스트는 ko 단일(+ `text_i18n` 확장 여지, P4 결정).
- PyInstaller `datas/hiddenimports`는 P2 시작 시 리드가 선반영해 조기에 서빙을 확인. 이 샌드박스에는 tkinter가 없어 PyInstaller 실제 빌드는 불가할 수 있음 → datas 정적 검증 + `lab_server` 기동 테스트로 대체하고 나머지는 WINDOWS_CHECKLIST.
- `deviates()`(이탈 판정)는 webui가 JS 마스크 비교로 직접 구현(공유 필요 시 이후 engine으로 이관).
- 추천 엔진 ML 신호는 sklearn 없을 때 규칙 기반 폴백이 기본.
- 발굴 결과는 `solver/discovered_builds.json` 별도 유지, 승격은 researcher가 수행.

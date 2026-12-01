# Build Lab 인수인계 (새 Claude Code 세션용)

갱신: 2026-12-01 (PR #3·#4 병합 후, master `292c689`). 새 작업은 master에서 새 브랜치로 시작한다. 이전 브랜치 `claude/tetrio-coach-build-lab-n2np01`는 병합 완료. 상세 계획은 `docs/BUILD_LAB_PLAN.md`, 스키마 `docs/SCHEMA.md`, 규칙 검증 등급 `docs/RULES.md`, 테스트 `docs/TESTING.md`, QA 결과 `docs/QA_REPORT.md`, Windows 확인 `docs/WINDOWS_CHECKLIST.md`.

## 현재 상태
- 완료: P0~P3, P4 일부 (Tk "Build Lab 열기" 버튼 `lab_bridge.py`, 추천 화면 + `POST /api/recommend`, 4개 언어 `lab.*` 문자열, WebM 내보내기, 작업 취소 API).
- 기능: 같은 큐 비교 리플레이(분기점/평가 그래프), 빌드 시연, 연습 모드(가이드/이탈 경고/되돌리기/재시작/힌트), 빌드 DB 68개(verified 24 / partial 25 / unverified 19) + 추천.
- 검증(2026-12-01, Windows, `samples/`·oracle `node_modules` 없음): pytest 3809 passed / 6 skipped(기준 3812/3; skip = 오라클 교차검증 1, playwright 3, G2 리플레이 2), JS 3663 pass. e2e는 이 환경에서 미실행.
- **PR #3·#4 반영 내용**: (1) `core` `FrameSim._lock`에서 rotation 필드가 가비지 취소 수로 덮어써지던 버그 수정(G2 수치는 변화 없음). (2) DT Cannon·Hachispin fumen을 출처와 대조해 verified 처리, TKI/PCO/MKO/STSD는 완성 모양을 못 찾아 `fumen.verified:false`+"모양 미확인" 경고 유지(`docs/FUMEN_CANDIDATES.md`). (3) 업로드(.ttrm) 캐시 200MB LRU. (4) 빔서치 노드당 보드 특징·보상 캐시로 약 1.57배 가속, 출력은 동일. (5) 옵트인 프로파일 `fast_prune`(margin 30, CPU 약 -30%, 공격/피스 -0.01~-0.04; 기본 프로파일·`bot_level`은 불변). 반복 심화/가지치기 측정은 `docs/BOT_SPEEDUP_PROPOSAL.md` §5~6. (6) ln_01..10 리플레이 G2: 156/162 라운드 일치(통계 1429/1458), 기존 10개 파일 136/140과 합쳐 실패 라운드는 모두 장기전(460~520피스, 13k+프레임) 드리프트 등 UNVERIFIED. 상세는 `docs/RULES.md`.
- 미완/한계는 아래 "남은 일"과 "알려진 한계" 참조.

## 환경 준비 (새 컴퓨터)
```bash
git clone https://github.com/DameDeveloper/tetrio-coach && cd tetrio-coach
git checkout -b <새 작업 브랜치> master
python -m pip install -r requirements.txt -r requirements-dev.txt
(cd tests/e2e && npm install)          # Playwright (이미 설치된 chromium 있으면 재사용)
(cd tools/oracle && npm install)       # 참조 오라클(triangle.js, tetris-fumen). 오프라인 차분용, TETR.IO 서버 연결 없음
python -m pytest -q
node --test tests/js/*.test.mjs        # 글롭 형태 필수 (디렉터리 인자는 실패)
node tests/e2e/run_e2e.mjs && node tests/e2e/run_e2e_p4.mjs && node tests/e2e/run_e2e_practice.mjs
python lab_server.py --mock            # 로컬 서버 (127.0.0.1, 임시 포트, 토큰)
```
- `samples/my_replays/`(gitignore)에 사용자의 `.ttrm`을 두면 G2 검증과 봇 보정이 가능하다. 저장소에는 절대 커밋하지 않는다. 이 폴더는 이 저장소에 없으므로 새 컴퓨터에서 직접 복사해야 한다.
- `sample_replay.ttrm`은 이벤트가 없다(`replay: {}`).

## 남은 일 (우선순위 순)
1. **G2: 완료(제한적, 2026-12-01 ln 10개 추가로 156/162).** 실제 리그 리플레이 10개(서드파티 미러에서 수집, `samples/my_replays/`)로 140라운드 중 136라운드가 endcontext 통계와 최종 보드까지 일치. 4라운드(mid_p09 R3·R5, 13.3k프레임 이상)는 UNVERIFIED. `Rules()` 기본값은 485076d에서 실제 리그 값(all-mini+, B2B charging 4/3, all-clear 5+B2B1)으로 바꿨다(이전 값은 `LEGACY_DEFAULTS`). 상세는 `docs/RULES.md`의 "G2 결과".
2. **solver**: `pathfind.py`/`coverage.py` 마무리(5,040 순열 + 홀드/미러 커버리지를 공개 수치와 비교: PCO 92.46%, Gamushiro 99.09%, Dot Cannon 4620/5040; 애매한 fumen은 `method:"unsupported"`), 봇 가중치 보정(전/후 표), Cold Clear 어댑터 정리, 그 뒤 `solver/discover.py`(새 빌드 발굴 → `solver/discovered_builds.json` + 보고서, 재현 가능한 fumen과 검증된 커버리지가 있는 후보 3개 이상). `solver/README.md`에 실행 시간 예산 문서화.
3. **추천에 커버리지 연결**: researcher가 문서화한 `coverage.computed` 승격 절차를 따른다(`coverage_report/1` 형식 확정 후).
4. **P4 마무리**: README(사용법/스크린샷/GIF), `docs/WINDOWS_CHECKLIST.md`·`docs/QA_REPORT.md` 최종화, `THIRD_PARTY_NOTICES.md` 점검, GIF/MP4 변환(ffmpeg, 현재 WebM만), PyInstaller 스펙의 Linux 측 가능한 검증.
5. 마지막에 최종 요약(완료 / 미완·한계 / 다음 권장)을 사용자에게 보고.

## 알려진 한계 (정직하게 유지할 것)
- 프레임 층은 리그 리플레이 10개(136/140 라운드)로만 검증됨(V-replay). 개별 피스 자세·킥·ARE·IRS/IHS 등은 관측 불가라 UNVERIFIED, `Rules()` 기본값은 리그 값(다른 모드/킥셋은 미검증). 실제 TETR.IO와 동일하다고 주장하지 않는다(등급: `ref-match`, `V-source`, `V-hand`, `V-parity`, `V-replay`, `UNVERIFIED`).
- 봇은 합성 데이터에서 공격/피스 약 0.36~0.40(A~A+, 시드 분산 ±0.02~0.04) 수준, 실제 리플레이 기준 가중치 재보정·compare 프로파일은 미실시 → "봇이 사용자보다 낫다"를 아직 단정할 수 없다. 100수 비교 약 28초(fast)/93초(default).
- Tk GUI는 tkinter가 없는 Linux에서 `py_compile`만 확인됨. PyInstaller 번들, 60fps/키 입력 지연, WebM 다운로드는 Windows에서만 확인 가능.
- en/ja/zh 문자열은 초벌 번역(원어민 검수 전), 추천 문구는 한국어만.
- 빌드 DB의 "verified" = 출처 페이지에서 fumen을 수집해 디코드됨(독립 정확성 검증 아님). WebFetch로 얻은 fumen은 `verified:false`. avergrove.github.io, sites.google.com, gamertagmythras.com은 네트워크 허용 전엔 못 읽음.

## 지켜야 할 규칙
- **push/PR은 사용자가 요청할 때만.** 사용자의 `.ttrm`은 `samples/my_replays/`에만, 커밋 금지.
- 공개 API 유지: `parse_local_ttrm`, `compute_aggregates_v2`, `generate_full_feedback`, `build_patterns` 함수들. 회귀 골든 A(ML 끔)는 필수 녹색이며 갱신은 리드 승인 필요.
- 무거운 의존성 금지(torch 등), 새 런타임 의존성 최소화, TETR.IO 서버 대량 수집 금지, 외부 코드는 라이선스 확인(저장소는 MIT) 후 `THIRD_PARTY_NOTICES.md`에 기록.
- 좌표: y=0이 바닥, placement `(x,y,r)`은 fumen 피벗 규약이며 `cells`를 신뢰. `garbage_events[i].piece_index=k`는 k번째 락 직후(0-기반). `b2b`/`combo`는 락 직후 값, -1=없음.
- 크로스플랫폼(경로/인코딩/포트) 유지. Windows 실행은 사용자가 확인한다.

## 현재 작업 계획 (에이전트팀, 2026-12-01)
P1 botport(JS 웹워커 봇 포팅, Python 동일성 테스트)·solver(PC 신규 빌드, 실제 리플레이 프로파일/재보정)·data(빌드 데이터, 출처 기반)·qa(CI·재현 검증) 병렬 → P2 비교 화면에 웹워커 봇 연결 → P3 통합·문서. 진행은 이 절에 갱신한다.

# Windows 확인 체크리스트 (초안 — P4에서 최종화)

대상: Windows 10/11, Python 3.10+ (python.org 설치본, tkinter 포함). 이 샌드박스(Linux)에서는 실행·GUI·PyInstaller를 검증할 수 없으므로 **아래 항목은 전부 사용자 확인 대상**이다. 결과는 표에 O/X와 메모로 적어 `docs/QA_REPORT.md`에 반영한다.
표기: **[확정]** 현재 코드로 지금 확인 가능, **[P4 후]** Tkinter 연동(Build Lab 버튼 등) 구현 후에 명령/화면이 확정됨.

## 0. 사전 준비
```powershell
git clone <repo> ; cd tetrio-coach
git checkout claude/tetrio-coach-build-lab-n2np01
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
python -V        # 3.10 이상
python -c "import tkinter; print(tkinter.TkVersion)"   # 오류 없이 출력되어야 함
```

## 1. 테스트가 Windows에서도 통과하는가 [확정]
```powershell
python -m pytest -q                 # Linux 기준 3746 passed / 3 skipped 안팎. Windows 의 실패 항목을 그대로 기록
node --test tests/js/*.test.mjs     # Node 22 있을 때만
```
- 확인: 실패가 있으면 테스트 이름과 메시지를 기록(경로 구분자, 인코딩, 소켓 관련이 의심 대상).
- `tests/py/test_e2e.py`는 Playwright/Chromium이 없으면 skip 된다(정상).

## 2. 로컬 서버 단독 기동 [확정]
```powershell
python lab_server.py --no-browser     # 출력된 URL(토큰 포함)을 브라우저에서 열기
```
- [ ] 최초 실행 시 **Windows 방화벽 팝업이 뜨는가**: 서버는 `127.0.0.1` 임시 포트에만 바인딩하므로 팝업이 없어야 정상. 뜨면 스크린샷 + 어떤 프로세스(python.exe)인지 기록(허용하지 말고 취소해도 접속되는지 확인).
- [ ] `http://127.0.0.1:<port>/`(토큰 없이)는 화면이 보이고, `.../api/ping`(토큰 없이)은 401인가: `curl.exe -i http://127.0.0.1:<port>/api/ping`
- [ ] `localhost:<port>`와 `127.0.0.1:<port>` 둘 다 접속되는가.
- [ ] 콘솔 창을 Ctrl+C 로 종료하면 즉시 종료되는가. 종료 후 `netstat -ano | findstr :<port>` 에 남는 항목이 없는가.

## 3. PyInstaller 빌드 [확정: 빌드 / P4 후: 최종 spec]
```powershell
python -m pip install pyinstaller
python -m PyInstaller tetrio_coach.spec --clean --noconfirm
dir dist\TetrioCoach        # exe 와 _internal(또는 datas) 폴더
```
- [ ] 빌드 성공 여부, 경고(특히 `hidden import`, `tkinter`, `matplotlib`) 기록.
- [ ] `dist\TetrioCoach\` 안에 다음이 포함됐는가: `webapp\`(index.html, js, css, mock), `data\builds\builds.json`, `locales\ko|en|ja|zh.json`, `training\models\*.json`·`*.pkl`.
  ```powershell
  Get-ChildItem dist\TetrioCoach -Recurse -Include index.html,builds.json,ko.json | Select-Object FullName
  ```
- [ ] 참고: 루트의 `build_windows.ps1`은 `--collect-all matplotlib`만 쓰고 **`webapp/`·`data/builds`를 포함하지 않는다**. Build Lab 을 쓰려면 `tetrio_coach.spec` 으로 빌드해야 한다(릴리스 절차에서 하나로 통일할 것 — 리드 결정 사항).
- [ ] 설치 버전(`installer.nsi`)을 쓰는 경우 설치 후 같은 항목을 한 번 더 확인.

## 4. 앱 실행 / Build Lab 진입 [P4 후]
- [ ] `dist\TetrioCoach\TetrioCoach.exe` 더블클릭으로 앱이 뜨고 기존 분석 기능(.ttrm 열기 → 통계/로드맵)이 이전과 같이 동작.
- [ ] **Build Lab 버튼**(P4에서 위치/이름 확정)을 누르면 기본 브라우저가 열리고 비교 화면(`#/compare/...`)이 표시됨.
- [ ] 버튼을 여러 번 눌러도 서버가 하나만 떠 있음(포트가 매번 새로 열리지 않음).
- [ ] 언어를 바꿔도(앱 UI 재생성) 열려 있는 Build Lab 이 계속 동작.
- [ ] **앱 창을 닫으면 서버 프로세스가 남지 않음**: 작업 관리자 → `TetrioCoach.exe`/`python.exe` 가 없어야 하고, `netstat -ano | findstr LISTEN | findstr 127.0.0.1` 에 해당 포트가 없어야 함.
- [ ] 방화벽 팝업이 없는가(2번과 동일 기준).

## 5. 경로·인코딩 (한글 사용자명/공백 경로) [확정 + P4 후]
- [ ] **한글 사용자명 폴더**(예: `C:\Users\창호\...`)나 공백이 있는 경로에서 저장소를 clone/압축 해제해 위 1~3번을 재현.
- [ ] 앱 데이터 폴더(`%USERPROFILE%\.tetrio_coach\lab`, 설정/연습 결과 저장)가 한글 경로에서도 생성·저장되는가: Build Lab 설정 저장 → 앱 재실행 후 유지.
- [ ] `.ttrm` 파일명이 한글/공백이어도 열림(`samples\my_replays\내 리플레이 1.ttrm`로 시험).
- [ ] 리포트 HTML(`%USERPROFILE%\.tetrio_coach_reports`)이 열릴 때 한글이 깨지지 않음.

## 6. 4개 언어 표시 [P4 후: en/ja/zh 번역 완료 시]
언어별(ko, en, ja, zh)로 다음 화면을 연다: 홈, 비교, 빌드 목록/상세, 연습, 설정.
- [ ] 글자가 □ 로 깨지지 않음(특히 ja/zh 폰트), 줄바꿈으로 버튼/표가 넘치지 않음.
- [ ] 번역 누락 키가 `lab.xxx` 문자열 그대로 보이지 않음(보이면 키 이름 기록).
- [ ] 브라우저 확대 125%/150%(Windows 디스플레이 배율)에서 레이아웃이 깨지지 않음.

## 7. 키 입력 지연·프레임 [P3 연습 화면: 확정]
연습 모드를 `?realtime=1` 로 열어 브라우저 개발자 도구(F12) 콘솔에서 측정한다.
```js
// 연습 화면에서 30초 플레이한 뒤
const p = __lab.getState().view.perf; console.table(p)   // stepMsAvg, stepMsMax, renderMsAvg, dropped
```
- [ ] **60fps**: F12 → Performance → 녹화 5초, 또는 Rendering → "Frame Rendering Stats"에서 FPS 60 근처, `dropped`(누락 스텝)가 0 또는 매우 작음.
- [ ] **입력 지연 체감**: DAS/ARR/SDF 를 평소 설정으로 하고 좌우 이동·하드드롭이 "눌렀을 때 바로" 반응하는가. 주관 평가(1~5) + 사용 중인 모니터 주사율(60/144Hz), 브라우저 종류를 기록.
- [ ] 고속 입력(ARR 0, 하드드롭 연타)에서 입력 누락이 없는가: 같은 큐를 두 번 같은 입력으로 플레이해 결과가 같은지.
- [ ] 키 바인딩 변경 후(설정) 새 키로 동작하고, 한글 IME 상태에서도 키가 막히지 않는가(IME 켠 상태에서 A/Z/C 입력).
- [ ] 브라우저 탭이 백그라운드로 갔다 오면 게임이 의도치 않게 진행/멈추는지(일시정지 동작 확인).

## 8. 오래 걸리는 분석의 진행률·취소 [P4 후]
- [ ] 리플레이 분석(비교 JSON 생성)을 시작하면 진행률(%)과 단계 문구가 갱신됨(UI가 멈춘 것처럼 보이지 않음).
- [ ] **취소**를 누르면 수 초 안에 멈추고 CPU 사용률이 내려감(작업 관리자). 취소 후 다시 시작 가능.
- [ ] 분석 중 앱 창을 닫으면 백그라운드 연산 프로세스가 남지 않음.
- [ ] 분석 소요 시간 기록(리플레이 1개, 라운드 1개 기준): 프로필 `fast`, `default` 각각.

## 9. 제거/정리
- [ ] 앱 삭제 후 `%USERPROFILE%\.tetrio_coach*` 데이터가 남는 것은 의도된 동작인지 확인(개인 설정/결과 파일만 남아야 함, 리플레이 원본을 복사해 두지 않음).

## 10. 추가 확인 후보 (webui 제안, 이 샌드박스에서 확인 불가)
- [ ] 실제 Tk 창의 "Build Lab 열기" 버튼 배치/활성 상태/클릭 시 브라우저 열림.
- [ ] 분석 직후 버튼을 누르면 비교 분석 진행률이 홈에 보이고 **취소**가 동작.
- [ ] 온라인 소스(API 기록)가 `core.replay.extract_rounds`로 읽히는지(미검증) — 온라인 분석 후 Build Lab 열기.
- [ ] 언어 변경(창 재생성) 후 버튼 문구와 웹 언어(`&lang=`)가 일치.
- [ ] PyInstaller 번들에서 `webapp/` 서빙과 `lab_bridge`/`solver`/`recommender`의 지연 import(hiddenimports) 동작.
- [ ] 설치 폴더에 쓸 수 없을 때 `%USERPROFILE%\.tetrio_coach\lab`을 사용.
- [ ] 비교 화면의 **WebM 영상 저장** 다운로드(MediaRecorder, 브라우저별 코덱 차이).

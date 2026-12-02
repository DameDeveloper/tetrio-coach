# Windows 확인 체크리스트

대상: Windows 10/11, Python 3.10+ (python.org 설치본, tkinter 포함). 개발 샌드박스(Linux)에서는 Tk GUI, PyInstaller, 실제 키 입력 지연, 방화벽을 검증할 수 없다. 이 문서의 O/X 칸은 **사용자가 직접** 채운다. 결과는 `docs/QA_REPORT.md`에 반영한다. 아래 "이미 확인됨"에 없는 항목은 모두 **미검증**이다.

## 이미 확인됨 (Windows, 사용자 실행)
- `python -m pytest -q` → 사용자 실행 3792 passed / 0 skipped(테스트 이식성 수정 직후). 개발자 PC 재측정(2026-12-02, master 3df0b8e)은 **3816 passed / 0 skipped**(samples/my_replays에 G2 리플레이가 있을 때. 없으면 G2 테스트가 skip).
- 알려진 Windows 특성: 서버가 403/405 응답을 쓰고 요청 본문을 다 읽지 않은 채 닫으면 Windows에서 연결 RST가 발생한다. 관련 테스트는 재시도로 흡수한다(서버 결함 아님, 브라우저에서는 영향 없음으로 추정하나 **미검증**). 전체 실행 중 간헐 실패가 보이면 해당 파일만 다시 돌려 구분한다.

## 0. 사전 준비
```powershell
git clone https://github.com/DameDeveloper/tetrio-coach ; cd tetrio-coach
git checkout claude/tetrio-coach-build-lab-n2np01
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
python -V                                                   # 3.10 이상
python -c "import tkinter; print(tkinter.TkVersion)"        # 오류 없이 출력
```

## 확인 항목

| # | 항목 / 명령 | 기대 결과 | O/X | 메모 |
|---|---|---|---|---|
| 1 | `python -m pytest -q` | 3816 passed / 0 skipped (samples/my_replays에 G2 리플레이가 있을 때. 없으면 G2 테스트가 skip). 실패 시 테스트 이름·메시지 기록 | | |
| 2 | `node --test tests/js/*.test.mjs` (Node 22+, 글롭 형태 필수) | 3665 pass, 0 fail | | |
| 3 | `python lab_server.py --no-browser` 후 출력 URL을 브라우저에서 열기 | 비교/빌드 화면 표시 | | |
| 4 | 최초 실행 시 **방화벽 팝업** 여부 | 팝업 없음(127.0.0.1 임시 포트만 바인딩). 뜨면 스크린샷 + 프로세스명 | | |
| 5 | `curl.exe -i http://127.0.0.1:<port>/api/ping` (토큰 없이) | 401 | | |
| 6 | `localhost:<port>`와 `127.0.0.1:<port>` 접속 | 둘 다 접속(토큰 URL 기준). 한쪽이 안 되면 기록 | | |
| 7 | 서버 콘솔에서 Ctrl+C → `netstat -ano \| findstr :<port>` | 즉시 종료, 포트 항목 없음 | | |
| 8 | **PyInstaller 빌드**: `python -m pip install pyinstaller` → `python -m PyInstaller tetrio_coach.spec --clean --noconfirm` | 성공. 경고(hidden import, tkinter, matplotlib) 기록 | | |
| 9 | `Get-ChildItem dist\TetrioCoach -Recurse -Include index.html,builds.json,ko.json,weights.json \| Select-Object FullName` | `webapp\`, `data\builds\builds.json`, `locales\*.json`, `recommender\weights.json`, `solver\weights.json`, `training\models\*` 포함 | | |
| 10 | `dist\TetrioCoach\TetrioCoach.exe` 실행 | 앱이 뜨고 기존 분석(.ttrm 열기 → 통계/로드맵) 정상 | | |
| 11 | Tk **"Build Lab 열기"** 버튼 (배치/활성 상태/클릭) | 기본 브라우저가 열리고 비교 화면 표시. 여러 번 눌러도 서버 1개 | | |
| 12 | 분석 직후 버튼 → 진행률 표시, **취소** | 진행률 갱신, 취소 후 수 초 내 중단, 재시작 가능 | | |
| 13 | 앱 창 닫기 후 작업 관리자 / `netstat -ano \| findstr LISTEN \| findstr 127.0.0.1` | `TetrioCoach.exe`/`python.exe`와 서버 포트 잔류 없음 | | |
| 14 | 언어 변경(창 재생성) 후 버튼 문구와 웹 언어 | 일치, 열린 Build Lab 계속 동작 | | |
| 15 | 설치 폴더에 쓸 수 없을 때(예: `Program Files`) | `%USERPROFILE%\.tetrio_coach\lab`에 저장 | | |
| 16 | **4개 언어 표시**(ko/en/ja/zh): 홈, 비교, 빌드, 연습, 추천, 설정 (`...&lang=ja` 등) | □ 깨짐 없음, 버튼/표 넘침 없음, `lab.xxx` 생키 노출 없음, 125%/150% 배율 정상. en/ja/zh는 초벌 번역(원어민 미검수) | | |
| 17 | **60fps**: 연습 `?realtime=1`에서 30초 플레이 후 F12 콘솔 `console.table(__lab.getState().view.perf)` | `dropped` 0 또는 매우 작음, 개발자도구 Rendering의 FPS 60 근처 | | |
| 18 | **키 입력 지연** 체감(DAS/ARR/SDF 평소 값). 모니터 주사율·브라우저 기록 | 눌렀을 때 바로 반응. 주관 1~5점 | | |
| 19 | 고속 입력(ARR 0, 하드드롭 연타) 입력 누락 | 같은 큐를 같은 입력으로 두 번 플레이해 결과 동일 | | |
| 20 | 키 바인딩 변경, **한글 IME 켠 상태**에서 A/Z/C | 새 키 동작, IME에 막히지 않음 | | |
| 21 | 탭 백그라운드 전환 후 복귀 | 의도치 않은 진행/정지 없음(일시정지 동작) | | |
| 22 | 비교 화면 **WebM 저장** 다운로드 | 파일이 저장되고 재생됨(MediaRecorder, 브라우저별 코덱 차이 기록) | | |
| 23 | **(미검증) 선택 기능: GIF/MP4 변환.** `ffmpeg`가 PATH에 있어야 함: `ffmpeg -version` | ffmpeg 있음: GIF/MP4 저장 성공·재생. ffmpeg 없음: 버튼 비활성 또는 안내 문구, WebM은 정상. 이 기능은 Linux에서도 실행 검증되지 않았다 | | |
| 24 | **cp949 콘솔 인코딩**: 기본 콘솔(chcp 949)에서 `python lab_server.py --no-browser`, `python tetrio_coach.py` 실행 | 한글 출력으로 `UnicodeEncodeError` 없음 | | |
| 25 | **한글 사용자명/공백 경로**(예: `C:\Users\창호\...`)에서 clone 후 1~3, 8~10 재현 | 동일하게 동작, `%USERPROFILE%\.tetrio_coach\lab` 설정 저장·재실행 후 유지 | | |
| 26 | 한글/공백 파일명 `.ttrm`(`samples\my_replays\내 리플레이 1.ttrm`) 열기, 리포트 HTML 열기 | 열림, 한글 깨짐 없음 | | |
| 27 | 앱 삭제 후 `%USERPROFILE%\.tetrio_coach*` 잔류 데이터 | 개인 설정/결과만 남음, 리플레이 원본 복사본 없음 | | |
| 28 | 분석 소요 시간 기록(리플레이 1개, 라운드 1개): 프로필 `fast` / `default` | 참고 수치(샌드박스 기준 100수 비교 약 28초/93초) | | |

선택(미검증, 해당 시): 온라인(API 기록) 소스가 `core.replay.extract_rounds`로 읽히는지 — 온라인 분석 후 Build Lab 열기. 설치 버전(`installer.nsi`)을 쓰면 9~15번을 설치 후 한 번 더. `build_windows.ps1`은 `webapp/`·`data/builds`를 포함하지 않으므로 Build Lab 용 빌드는 `tetrio_coach.spec`을 쓴다(릴리스 절차를 하나로 통일할 것 — 리드 결정 사항).

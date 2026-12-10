"""Build Lab 을 브라우저 탭 대신 앱 창(pywebview, Windows 는 WebView2)으로 연다.

pywebview 와 Tkinter 는 둘 다 메인 스레드를 차지하므로 한 프로세스에 둘 수 없다. 그래서 앱이 자기 자신을
`--lab-window` 로 다시 실행하고(빌드본은 TetrioCoach.exe, 소스는 이 파일), 자식 프로세스가 창 하나를 띄운다.
URL(토큰 포함)은 명령줄 대신 환경 변수로 넘긴다. 창을 띄울 수 없으면(pywebview 없음, WebView2 런타임 없음) 기본 브라우저로 연다.
"""
import atexit
import importlib.util
import os
import subprocess
import sys
import threading
import webbrowser

FLAG = '--lab-window'
ENV_URL = 'TETRIO_LAB_URL'
WATCH_S = 10  # 이 시간 안에 비정상 종료(네이티브 크래시 등)하면 브라우저로 연다
_proc = None


def _child_cmd() -> list[str]:
    if getattr(sys, 'frozen', False):
        return [sys.executable, FLAG]  # tetrio_coach.py 맨 위에서 이 플래그를 보고 main() 으로 넘어온다
    return [sys.executable, os.path.abspath(__file__), FLAG]


def _close_child() -> None:
    # 서버는 앱(Tk) 프로세스 안에 있으므로 앱이 끝나면 창도 닫는다 (죽은 서버를 보는 창이 남지 않게)
    if _proc is not None and _proc.poll() is None:
        _proc.terminate()


atexit.register(_close_child)


def _watch(p, url: str, fallback) -> None:
    try:
        code = p.wait(timeout=WATCH_S)
    except subprocess.TimeoutExpired:
        return
    if code != 0 and p is _proc:  # 우리가 교체하려고 끈 창(p 가 이미 바뀜)은 제외
        fallback(url)


def open_window(url: str, fallback) -> None:
    """앱 창으로 연다. 창은 하나만: 이미 열려 있으면 닫고 새 URL(언어·새 분석 반영)로 다시 띄워 앞으로 가져온다.
    창을 만들 수 없거나 곧바로 비정상 종료하면 fallback(url)."""
    global _proc
    if importlib.util.find_spec('webview') is None:
        return fallback(url)
    old, _proc = _proc, None
    if old is not None and old.poll() is None:
        old.terminate()
        try:
            old.wait(5)
        except subprocess.TimeoutExpired:
            old.kill()
    try:
        _proc = subprocess.Popen(_child_cmd(), env={**os.environ, ENV_URL: url},
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        return fallback(url)
    threading.Thread(target=_watch, args=(_proc, url, fallback), daemon=True).start()


def main() -> None:
    url = os.environ.get(ENV_URL, '')
    if not url.startswith('http://127.0.0.1:'):  # 로컬 Build Lab 서버 주소만 연다
        return
    try:
        import webview
        import i18n
        import lab_server
        i18n.init()  # 앱이 저장한 언어를 그대로 읽는다
        if sys.platform == 'win32':
            from webview.platforms import winforms
            if not winforms.is_chromium:  # WebView2 런타임 없음: 구형 엔진(MSHTML) 창 대신 브라우저로 연다
                raise RuntimeError('WebView2 runtime not found')
        store = lab_server.default_lab_dir().parent / 'webview'  # 설치 폴더(Program Files)는 쓰기 불가 -> 사용자 폴더
        store.mkdir(parents=True, exist_ok=True)
        webview.settings['ALLOW_DOWNLOADS'] = True  # 비교 화면의 영상 저장(<a download>)
        # 화면 배율(125~150%)에서도 비교 화면이 들어가도록 최대화로 연다. width/height 는 복원 크기
        webview.create_window(i18n.t('lab.app_title'), url, width=1280, height=720, min_size=(900, 600), maximized=True)
        # private_mode=False: 연습 설정 등 localStorage 를 재시작 후에도 유지
        webview.start(gui='edgechromium' if sys.platform == 'win32' else None, private_mode=False, storage_path=str(store))
    except Exception:
        webbrowser.open(url, new=2)


if __name__ == '__main__':
    main()

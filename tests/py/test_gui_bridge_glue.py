"""Tkinter 앱의 Build Lab 연결 메서드(_remember_for_lab/_open_lab)를 tk 없이 검증한다.
conftest 의 전역 스텁에서는 GUI 클래스가 MagicMock 이 되어 메서드를 꺼낼 수 없으므로, 별도 프로세스에서 tkinter 모듈은 MagicMock 으로
두되 tk.Tk 만 실제 클래스로 바꿔 tetrio_coach 를 import 한 뒤 가짜 self 로 메서드를 직접 호출한다."""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCRIPT = textwrap.dedent('''
    import json, sys, types
    from unittest import mock
    for m in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox", "tkinter.scrolledtext"):
        sys.modules[m] = mock.MagicMock()
    sys.modules["tkinter"].Tk = type("Tk", (), {})
    sys.path.insert(0, sys.argv[1])
    import tetrio_coach as tc
    cls = tc.TetrioCoachAppModern
    out = {}

    calls = []
    fake_bridge = types.ModuleType("lab_bridge")
    fake_bridge.remember = lambda agg, user, local_files=None, online_records=None: calls.append(("remember", user, local_files, online_records))
    fake_bridge.open_lab = lambda lang, open_url, **k: calls.append(("open", lang, open_url is tc._open_lab_window))
    sys.modules["lab_bridge"] = fake_bridge

    me = types.SimpleNamespace(_files=["a.ttrm", "b.ttrm"], _lab_records=[{"x": 1}])
    cls._remember_for_lab(me, {"rounds": 1}, "u", "local")
    cls._remember_for_lab(me, {"rounds": 1}, "u", "online")
    out["remember"] = calls[:]
    calls.clear()
    cls._open_lab(me)
    out["open"] = calls[:]

    # 실패 경로: open_lab 예외 -> messagebox.showerror 호출, 예외 전파 없음
    def boom(*a, **k): raise RuntimeError("서버 시작 실패")
    fake_bridge.open_lab = boom
    tc.messagebox.showerror.reset_mock()
    cls._open_lab(me)
    out["error_dialog"] = tc.messagebox.showerror.call_count
    out["error_text"] = str(tc.messagebox.showerror.call_args)
    # remember 예외는 삼킨다
    fake_bridge.remember = boom
    cls._remember_for_lab(me, {}, "u", "local")
    out["remember_swallowed"] = True
    print(json.dumps(out, ensure_ascii=False))
''')


def test_gui_glue_methods():
    r = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT)], capture_output=True, text=True, encoding="utf-8", timeout=60,
                       cwd=str(ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stderr[-1500:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["remember"][0][:3] == ["remember", "u", ["a.ttrm", "b.ttrm"]] and out["remember"][0][3] is None  # 로컬: 파일 목록만
    assert out["remember"][1][2] is None and out["remember"][1][3] == [{"x": 1}]                               # 온라인: 기록만
    assert out["open"] == [["open", out["open"][0][1], True]]  # 현재 언어와 _open_lab_window(앱 창, 실패 시 브라우저) 전달
    assert out["error_dialog"] == 1 and "서버 시작 실패" in out["error_text"]
    assert out["remember_swallowed"] is True

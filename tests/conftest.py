"""공통 테스트 설정.

- tkinter가 없으면 스텁 주입(소스 수정 없이 tetrio_coach import 가능). 있으면 실제 모듈 사용.
- HOME/USERPROFILE을 임시 디렉터리로 격리(사용자 ~/.tetrio_coach* 오염 방지).
- 비-루프백 네트워크 연결 차단(우발적 외부 호출 방지).
"""
import os
import socket
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "tests" / "golden")):
    if p not in sys.path:
        sys.path.insert(0, p)

# import 시점에 계산되는 경로(Path.home())가 실제 홈을 가리키지 않도록 가장 먼저 설정
_HOME = tempfile.mkdtemp(prefix="tetrio_coach_test_home_")
os.environ["HOME"] = _HOME
os.environ["USERPROFILE"] = _HOME

try:
    import tkinter  # noqa: F401
except Exception:  # ImportError 외에 TclError 등도 포함
    for _m in ("tkinter", "tkinter.ttk", "tkinter.filedialog",
               "tkinter.messagebox", "tkinter.scrolledtext"):
        sys.modules[_m] = mock.MagicMock()

import pytest  # noqa: E402

_LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0", "::", ""}


def _host_of(addr):
    if isinstance(addr, tuple) and addr:
        return addr[0]
    return None  # AF_UNIX 경로 등


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    real_connect = socket.socket.connect
    real_gai = socket.getaddrinfo

    def connect(self, addr):
        host = _host_of(addr)
        if host is not None and host not in _LOOPBACK:
            raise RuntimeError(f"테스트 중 외부 네트워크 접근 차단: {host}")
        return real_connect(self, addr)

    def gai(host, *a, **k):
        if isinstance(host, str) and host not in _LOOPBACK:
            raise RuntimeError(f"테스트 중 외부 DNS 조회 차단: {host}")
        return real_gai(host, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", gai)


@pytest.fixture
def no_ml(monkeypatch):
    """predict_weakness import를 ImportError로 만들어 ML 경로 비활성(골든 A 기준)."""
    monkeypatch.setitem(sys.modules, "training.ml_model", None)

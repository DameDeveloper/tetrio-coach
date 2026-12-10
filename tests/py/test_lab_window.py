"""lab_window.open_window: 창 하나 유지(재클릭 시 교체), 브라우저 대체 경로."""
import subprocess

import pytest

import lab_window


class FakeProc:
    def __init__(self, code=None):
        self.code, self.terminated = code, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated, self.code = True, 1

    def kill(self):
        self.code = 1

    def wait(self, timeout=None):
        if self.code is None:
            raise subprocess.TimeoutExpired('x', timeout)
        return self.code


@pytest.fixture
def env(monkeypatch):
    spawned, opened = [], []
    monkeypatch.setattr(lab_window, '_proc', None)
    monkeypatch.setattr(lab_window.importlib.util, 'find_spec', lambda name: object())
    monkeypatch.setattr(lab_window, 'WATCH_S', 0)

    class SyncThread:  # 감시 스레드를 즉시 실행해 결과를 결정적으로 본다
        def __init__(self, target, args, daemon):
            self.run = lambda: target(*args)

        def start(self):
            self.run()
    monkeypatch.setattr(lab_window.threading, 'Thread', SyncThread)

    def popen(cmd, env=None, creationflags=0):
        p = FakeProc(spawned_codes.pop(0) if spawned_codes else None)
        spawned.append((p, env[lab_window.ENV_URL]))
        return p
    spawned_codes = []
    monkeypatch.setattr(lab_window.subprocess, 'Popen', popen)
    return spawned, spawned_codes, opened


def test_no_webview_uses_browser(env, monkeypatch):
    spawned, _, opened = env
    monkeypatch.setattr(lab_window.importlib.util, 'find_spec', lambda name: None)
    lab_window.open_window('u1', opened.append)
    assert opened == ['u1'] and spawned == []


def test_spawn_error_uses_browser(env, monkeypatch):
    _, _, opened = env
    def boom(*a, **k):
        raise OSError('no exe')
    monkeypatch.setattr(lab_window.subprocess, 'Popen', boom)
    lab_window.open_window('u1', opened.append)
    assert opened == ['u1']


def test_second_click_replaces_window_with_new_url(env):
    spawned, _, opened = env
    lab_window.open_window('u1', opened.append)
    lab_window.open_window('u2', opened.append)
    assert [u for _, u in spawned] == ['u1', 'u2']
    assert spawned[0][0].terminated and not spawned[1][0].terminated
    assert lab_window._proc is spawned[1][0]
    assert opened == []  # 교체하려고 끈 창은 실패로 보지 않는다


def test_child_crash_falls_back_to_browser(env):
    spawned, codes, opened = env
    codes.append(3221225477)  # 네이티브 크래시(0xC0000005)로 곧바로 종료
    lab_window.open_window('u1', opened.append)
    assert opened == ['u1']


def test_child_normal_exit_does_not_open_browser(env):
    _, codes, opened = env
    codes.append(0)  # 사용자가 창을 닫음(또는 자식이 스스로 브라우저로 대체함)
    lab_window.open_window('u1', opened.append)
    assert opened == []

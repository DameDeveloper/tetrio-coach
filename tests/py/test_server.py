"""lab_server 보안/에러 코드 계약 검증. 정본은 lab_server.py(webui 소유); 값은 webui가 확정한 목록."""
import http.client
import json

import pytest

import lab_server


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    d = tmp_path_factory.mktemp("lab")
    builds = tmp_path_factory.mktemp("builds")
    s = lab_server.start(lab_dir=d / "lab", builds_dir=builds)
    yield s
    s.stop()


def req(srv, method, path, body=None, headers=None, token=True, host=None):
    # Windows: 서버가 본문을 읽지 않고 4xx 를 쓰고 닫으면 RST 로 응답이 유실될 수 있어(WSAECONNABORTED) 재시도.
    for attempt in range(3):
        try:
            return _req_once(srv, method, path, body, headers, token, host)
        except ConnectionError:
            if attempt == 2:
                raise


def _req_once(srv, method, path, body, headers, token, host):
    h = dict(headers or {})
    if token:
        h.setdefault("X-Lab-Token", srv.token)
    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    try:
        c.putrequest(method, path, skip_host=host is not None, skip_accept_encoding=True)
        if host is not None:
            c.putheader("Host", host)
        raw = body.encode() if isinstance(body, str) else body
        if raw is not None:
            h["Content-Length"] = str(len(raw))
        for k, v in h.items():
            if k != "Host":
                c.putheader(k, v)
        c.endheaders(raw)
        r = c.getresponse()
        data = r.read()
        try:
            j = json.loads(data.decode("utf-8"))
        except ValueError:
            j = None
        return r.status, j, data
    finally:
        c.close()


def test_binds_loopback_only_and_ephemeral_port(srv):
    assert srv.httpd.server_address[0] == "127.0.0.1"
    assert srv.port > 0
    with pytest.raises(ValueError):
        lab_server.start(host="0.0.0.0")


def test_listen_backlog_is_large_enough_for_module_bursts(srv):
    assert srv.httpd.request_queue_size >= 128  # 기본 5 면 Windows 에서 동시 접속 25+개가 거부될 수 있다


def test_ping_ok_with_token(srv):
    st, j, _ = req(srv, "GET", "/api/ping")
    assert st == 200 and j["ok"] is True and j["port"] == srv.port


def test_token_required_for_api_data_builds(srv):
    for path in ("/api/ping", "/data/index.json", "/builds.json", "/api/settings"):
        st, j, _ = req(srv, "GET", path, token=False)
        assert (st, j) == (401, {"error": "bad token"}), path
    st, _, _ = req(srv, "GET", "/api/ping", headers={"X-Lab-Token": "wrong"}, token=False)
    assert st == 401
    st, _, _ = req(srv, "GET", f"/api/ping?t={srv.token}", token=False)  # 쿼리 토큰 허용
    assert st == 200


def test_locale_and_static_need_no_token(srv):
    st, j, _ = req(srv, "GET", "/api/locale?lang=ko", token=False)
    assert st == 200 and j["lang"] == "ko" and all(k.startswith("lab.") for k in j["strings"])
    st, _, data = req(srv, "GET", "/", token=False)
    assert st == 200 and b"<" in data


@pytest.mark.parametrize("host", ["evil.example.com", "127.0.0.1:1", "localhost", "10.0.0.1:80"])
def test_bad_host_403_even_with_valid_token(srv, host):
    st, j, _ = req(srv, "GET", "/api/ping", host=host)
    assert (st, j) == (403, {"error": "bad host"})
    st, j, _ = req(srv, "GET", "/", token=False, host=host)
    assert st == 403


def test_good_host_variants(srv):
    for host in (f"127.0.0.1:{srv.port}", f"localhost:{srv.port}"):
        st, _, _ = req(srv, "GET", "/api/ping", host=host)
        assert st == 200, host


def test_post_origin_check(srv):
    body = json.dumps({"a": 1})
    st, j, _ = req(srv, "POST", "/api/settings", body=body, headers={"Origin": "http://evil.example.com"})
    assert (st, j) == (403, {"error": "bad origin"})
    for origin in (f"http://127.0.0.1:{srv.port}", f"http://localhost:{srv.port}"):
        st, _, _ = req(srv, "POST", "/api/settings", body=body, headers={"Origin": origin})
        assert st == 200, origin
    st, _, _ = req(srv, "POST", "/api/settings", body=body)  # Origin 없음(비브라우저)은 허용
    assert st == 200


def test_post_body_validation_400(srv):
    for body in (b"{not json", b"[1,2]", b"\xff\xfe", b"123"):
        st, j, _ = req(srv, "POST", "/api/settings", body=body)
        assert (st, j) == (400, {"error": "bad json"}), body


def _raw_post(srv, content_length, body=b""):
    """원시 소켓으로 POST. 서버가 Content-Length 만 보고 거절하면 본문을 읽지 않고 연결을 닫으므로,
    본문 전송은 하지 않거나(헤더만) 전송 오류를 허용한다. 응답 상태줄 첫 줄을 반환(없으면 None)."""
    import socket
    head = (f"POST /api/settings HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\nX-Lab-Token: {srv.token}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {content_length}\r\nConnection: close\r\n\r\n").encode()
    with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as s:
        try:
            s.sendall(head)
            if body:
                s.sendall(body)
        except ConnectionError:
            pass  # 서버가 이미 400 을 쓰고 닫음(abort/reset/broken pipe, Windows 포함) — 정상 경쟁
        data = b""
        try:
            while b"\r\n" not in data:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
        except ConnectionError:
            pass
        return data.split(b"\r\n", 1)[0].decode("latin-1") if data else None


def test_oversized_content_length_rejected_without_body(srv):
    """결정적: 본문을 보내지 않아도 Content-Length(1,000,001) 만으로 400 이어야 한다(서버는 본문을 읽지 않음)."""
    for n in (1_000_001, 5_000_000, -1):
        line = _raw_post(srv, n)
        assert line is not None and " 400 " in line, (n, line)


def test_oversized_actual_body_never_accepted(srv):
    """실제로 큰 본문을 보내면 400 이거나(응답 도착) 서버가 먼저 닫음(응답 유실). 어느 쪽이든 200 은 아니고, 설정이 저장되지 않아야 한다."""
    big = json.dumps({"x": "a" * 1_000_001}).encode()
    line = _raw_post(srv, len(big), big)
    assert line is None or " 400 " in line, line
    st, j, _ = req(srv, "GET", "/api/settings")
    assert st == 200 and "x" not in (j or {})


def test_settings_roundtrip(srv):
    st, _, _ = req(srv, "POST", "/api/settings", body=json.dumps({"das": 6.5}))
    assert st == 200
    st, j, _ = req(srv, "GET", "/api/settings")
    assert st == 200 and j == {"das": 6.5}


@pytest.mark.parametrize("path", [
    "/js/../../tetrio_coach.py", "/js/%2e%2e/%2e%2e/tetrio_coach.py", "/js/..%5c..%5ctetrio_coach.py",
    "/.git/config", "/js/.hidden", "/C:/Windows/win.ini", "/%2e%2e/%2e%2e/etc/passwd",
])
def test_static_path_escape_404(srv, path):
    st, j, data = req(srv, "GET", path, token=False)
    assert st == 404, (path, data[:80])
    assert b"import" not in data and b"root:" not in data


def test_data_name_rules(srv):
    for bad in ("../x.json", "a/b.json", ".hidden.json", "x.txt", "x"):
        st, _, _ = req(srv, "GET", "/data/" + bad)
        assert st == 404, bad
    st, _, _ = req(srv, "GET", "/data/nope.json")
    assert st == 404


def test_data_index_default_and_written(srv):
    st, j, _ = req(srv, "GET", "/data/index.json")
    assert st == 200 and j == {"schema": "lab_index/1", "items": []}
    srv.write_data("replay_compare_t1.json", {"schema": "replay_compare/1"})
    st, j, _ = req(srv, "GET", "/data/replay_compare_t1.json")
    assert st == 200 and j["schema"] == "replay_compare/1"
    with pytest.raises(ValueError):
        srv.write_data("../evil.json", {})


def test_builds_json_404_when_missing(srv):
    st, _, _ = req(srv, "GET", "/builds.json")
    assert st == 404


def test_unknown_api_and_jobs(srv):
    assert req(srv, "GET", "/api/nope")[:2] == (404, {"error": "no such api"})
    assert req(srv, "GET", "/api/jobs/zzz")[:2] == (404, {"error": "no such job"})
    srv.set_job("j1", progress=0.5, stage="x")
    st, j, _ = req(srv, "GET", "/api/jobs/j1")
    assert st == 200 and j["progress"] == 0.5 and j["state"] == "running"


def test_post_to_static_405(srv):
    st, _, _ = req(srv, "POST", "/", body="{}", token=False)
    assert st == 405


# --- /api/convert (선택 기능: 시스템 ffmpeg). 실제 ffmpeg 변환은 미검증 -> 가짜 ffmpeg 스텁으로 계약만 검증 ---
def _fake_ffmpeg(tmp_path, monkeypatch, code=0):
    import os
    import sys
    d = tmp_path / "bin"
    d.mkdir()
    py = d / "fake_ffmpeg.py"
    # 마지막 인자(출력 파일)에 입력 바이트를 그대로 복사
    py.write_text(f"import sys, shutil\nshutil.copyfile('in.webm', sys.argv[-1]) if {code} == 0 else sys.exit({code})\n")
    if os.name == "nt":
        (d / "ffmpeg.bat").write_text(f'@"{sys.executable}" "{py}" %*\r\n')
    else:
        sh = d / "ffmpeg"
        sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n')
        sh.chmod(0o755)
    monkeypatch.setenv("PATH", str(d) + os.pathsep + os.environ.get("PATH", ""))


def _no_ffmpeg(monkeypatch):
    monkeypatch.setattr(lab_server, "ffmpeg_path", lambda: None)


def test_convert_without_ffmpeg_501_and_ping_false(srv, monkeypatch):
    _no_ffmpeg(monkeypatch)
    assert req(srv, "GET", "/api/ping")[1]["ffmpeg"] is False
    st, j, _ = req(srv, "POST", "/api/convert?fmt=gif", b"webm")
    assert st == 501 and "error" in j


def test_convert_with_fake_ffmpeg(srv, tmp_path, monkeypatch):
    _fake_ffmpeg(tmp_path, monkeypatch)
    assert req(srv, "GET", "/api/ping")[1]["ffmpeg"] is True
    for fmt, ctype in (("gif", "image/gif"), ("mp4", "video/mp4")):
        st, _, data = req(srv, "POST", f"/api/convert?fmt={fmt}", b"\x1aE\xdf\xa3fake-webm")
        assert st == 200 and data == b"\x1aE\xdf\xa3fake-webm", fmt


def test_convert_ffmpeg_failure_500(srv, tmp_path, monkeypatch):
    _fake_ffmpeg(tmp_path, monkeypatch, code=1)
    st, j, _ = req(srv, "POST", "/api/convert?fmt=mp4", b"webm")
    assert st == 500 and "ffmpeg failed" in j["error"]


def test_convert_rejects_bad_input_token_origin(srv, tmp_path, monkeypatch):
    _fake_ffmpeg(tmp_path, monkeypatch)
    assert req(srv, "POST", "/api/convert?fmt=avi;rm", b"x")[0] == 400   # 허용 목록 밖 형식
    assert req(srv, "POST", "/api/convert?fmt=gif", b"")[0] == 400       # 빈 본문
    assert req(srv, "POST", "/api/convert?fmt=gif", b"x", token=False)[0] == 401
    assert req(srv, "POST", "/api/convert?fmt=gif", b"x", headers={"Origin": "http://evil.example"})[0] == 403
    assert req(srv, "GET", "/api/convert?fmt=gif")[0] == 404


def test_convert_timeout_500(srv, tmp_path, monkeypatch):
    import subprocess
    _fake_ffmpeg(tmp_path, monkeypatch)

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("ffmpeg", 1)
    monkeypatch.setattr(lab_server.subprocess, "run", boom)
    st, j, _ = req(srv, "POST", "/api/convert?fmt=gif", b"webm")
    assert st == 500 and "timeout" in j["error"]


def test_discovered_builds_route(tmp_path):
    doc = tmp_path / "d.json"
    s = lab_server.start(lab_dir=tmp_path / "lab", builds_dir=tmp_path, discovered_path=doc)
    try:
        assert req(s, "GET", "/discovered_builds.json", token=False)[0] == 401
        assert req(s, "GET", "/discovered_builds.json")[0] == 404  # 파일 없음 -> UI 가 안내 문구
        doc.write_text(json.dumps({"builds": [{"id": "disc-1"}]}), encoding="utf-8")
        st, j, _ = req(s, "GET", "/discovered_builds.json")
        assert st == 200 and j["builds"][0]["id"] == "disc-1"
        assert req(s, "POST", "/discovered_builds.json", body={})[0] == 405
    finally:
        s.stop()

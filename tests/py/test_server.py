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
    big = json.dumps({"x": "a" * 1_000_001}).encode()
    st, j, _ = req(srv, "POST", "/api/settings", body=big)
    assert st == 400 and j == {"error": "bad json"}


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

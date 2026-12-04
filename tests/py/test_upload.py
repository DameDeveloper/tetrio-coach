"""리플레이 업로드/분석/캐시 API 검증 (lab_server + lab_upload). 합성 리플레이(임시 바이트)와 가짜 builder 만 쓴다 — .ttrm 파일을 저장소에 두지 않는다."""
import hashlib
import http.client
import json
import os
import socket
import threading
import time

import pytest

import lab_bridge
import lab_server
import lab_upload


def _entry(user, n):
    return {"id": user, "username": user, "active": True, "alive": True, "lifetime": 40000,
            "stats": {"apm": 50, "pps": 2, "vsscore": 80, "piecesplaced": n, "lines": 10, "garbagesent": 4, "garbagereceived": 3, "inputs": 100,
                      "finesse": {"faults": 3, "perfectpieces": n - 3},
                      "clears": {"singles": 2, "doubles": 1, "triples": 0, "quads": 1, "allclear": 0, "tspinsingles": 1, "tspindoubles": 1}},
            "replay": {"events": []}}


def synth(a="alice", b="bob", rounds=2, tag=0):
    raw = {"id": f"x{tag}", "gamemode": "league", "ts": "2024-01-01T00:00:00Z", "users": [{"id": "a", "username": a}, {"id": "b", "username": b}],
           "replay": {"leaderboard": [], "rounds": [[_entry(a, 30 + i), _entry(b, 28 + i)] for i in range(rounds)]}, "version": 1}
    return json.dumps(raw).encode("utf-8")


@pytest.fixture
def srv(tmp_path):
    s = lab_server.start(lab_dir=tmp_path / "lab", builds_dir=tmp_path)
    lab_bridge.reset_for_tests()
    yield s
    s.stop()


def call(srv, method, path, body=None, token=True, headers=None):
    """재시도 없는 단발 요청: 서버가 본문을 비우고 응답하므로 Windows 에서도 상태 코드가 와야 한다."""
    h = dict(headers or {})
    if token:
        h["X-Lab-Token"] = srv.token
    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
    try:
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data
    finally:
        c.close()


def upload(srv, data, name="a.ttrm", **kw):
    return call(srv, "POST", "/api/upload?name=" + name, data, headers={"Content-Type": "application/octet-stream"}, **kw)


def wait_job(srv, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        st, j = call(srv, "GET", "/api/jobs/upload")
        if st == 200 and j["state"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


@pytest.fixture
def fake(monkeypatch):
    calls = []

    def builder(source, player, round_idx, cb, cancel, level='auto'):
        calls.append((player, round_idx))
        cb(0.5, "x")
        return {"schema": "replay_compare/1", "n": len(calls), "source": {"file": os.path.basename(source)}}
    monkeypatch.setattr(lab_bridge, "default_builder", builder)
    return calls


# --- 보안/검증 ---------------------------------------------------------------------------------
def test_upload_requires_token_and_origin_even_with_big_body(srv):
    big = b"x" * 3_000_000  # 본문을 비우지 않으면 Windows 에서 RST 로 응답이 유실되는 크기
    assert upload(srv, big, token=False)[0] == 401
    st, j = call(srv, "POST", "/api/upload?name=a.ttrm", big, headers={"Origin": "http://evil.example.com"})
    assert (st, j) == (403, {"error": "bad origin"})
    assert not (lab_upload.uploads_dir(srv)).exists()
    assert call(srv, "GET", "/api/upload")[0] == 404  # POST 전용


def test_upload_oversize_413_without_body(srv):
    head = (f"POST /api/upload?name=a.ttrm HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\nX-Lab-Token: {srv.token}\r\n"
            f"Content-Length: {lab_upload.UPLOAD_MAX + 1}\r\nConnection: close\r\n\r\n").encode()
    with socket.create_connection(("127.0.0.1", srv.port), timeout=10) as s:
        s.sendall(head)  # 본문 없음: 서버는 1초 안에 비우기를 포기하고 413 을 써야 한다
        data = b""
        try:
            while b"\r\n" not in data:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
        except ConnectionError:
            pass
    assert b" 413 " in data.split(b"\r\n", 1)[0]


def test_upload_oversize_with_real_body_never_saved(srv):
    try:
        st, _ = upload(srv, b"{" + b" " * lab_upload.UPLOAD_MAX + b"}")
        assert st == 413
    except ConnectionError:
        pass  # 상한(2x) 밖이면 서버가 먼저 닫을 수 있다 — 저장만 안 되면 된다
    d = lab_upload.uploads_dir(srv)
    assert not d.exists() or not list(d.glob("*"))


def test_upload_bad_bodies_400(srv):
    assert upload(srv, b"")[:2] == (400, {"error": "empty body"})
    assert upload(srv, b"{nope")[:2] == (400, {"error": "not_json"})
    assert upload(srv, b"\xff\xfe\x00")[:2] == (400, {"error": "not_json"})
    assert upload(srv, b"[1,2]")[:2] == (400, {"error": "not_replay"})
    assert upload(srv, json.dumps({"replay": {"rounds": []}}).encode())[:2] == (400, {"error": "not_replay"})
    assert upload(srv, json.dumps({"replay": {"rounds": [[{"username": "a"}]]}}).encode())[0] == 200  # 이벤트 없는 라운드도 리플레이로 인정


def test_upload_valid_synthetic(srv):
    data = synth()
    st, j = upload(srv, data, name="../../evil/..\\x.ttrm")
    assert st == 200, j
    sha = hashlib.sha256(data).hexdigest()
    assert j["id"] == sha[:16] and j["sha"] == sha and j["players"] == ["alice", "bob"]
    assert j["rounds"] == 2 and j["est_seconds"] == lab_upload.estimate_seconds([lab_upload.NO_EVENT_PIECES] * 2) and j["est_seconds"] > 0
    assert j["default_player"] == "alice" and j["cached"] is False and j["max_rounds"] == lab_upload.MAX_UPLOAD_ROUNDS
    assert j["per_player"]["bob"]["rounds"] == 2 and j["size"] == len(data)
    up = lab_upload.uploads_dir(srv)
    assert sorted(p.name for p in up.iterdir()) == sorted([j["id"] + ".ttrm", j["id"] + ".json"])  # 사용자 경로 요소는 쓰이지 않음
    assert (up / (j["id"] + ".ttrm")).read_bytes() == data
    assert "/" not in j["name"] and "\\" not in j["name"] and j["name"] == "x.ttrm"
    assert not (srv.lab_dir.parent / "evil").exists()
    assert upload(srv, data)[1]["id"] == j["id"]  # 같은 파일은 같은 id (멱등)


def test_default_player_prefers_settings_username(srv):
    srv.write_data("settings.json", {"username": "BOB"})
    assert upload(srv, synth())[1]["default_player"] == "bob"


def test_builder_path_passes_level_to_build_replay_compare(srv, monkeypatch):
    import solver.compare as sc
    seen = []
    monkeypatch.setattr(sc, 'build_replay_compare', lambda *a, **k: seen.append(k.get('level')) or {'schema': 'replay_compare/1', 'source': {'file': 'x'}})
    fid = upload(srv, synth(rounds=1))[1]['id']
    for level, want in (('L6', 'L6'), ('auto', 'auto')):
        seen.clear()
        body = json.dumps({'ids': [fid], 'player': 'alice', 'level': level}).encode()
        assert call(srv, 'POST', '/api/analyze', body)[0] == 200
        assert wait_job(srv)['state'] == 'done' and seen == [want], (level, seen)
    # 레벨 인자 없이도 'auto' (기본값). 위 분석은 캐시를 쓰므로 다른 플레이어 키로 새로 돌린다
    seen.clear()
    assert call(srv, 'POST', '/api/analyze', json.dumps({'ids': [fid], 'player': 'bob'}).encode())[0] == 200
    assert wait_job(srv)['state'] == 'done' and seen == ['auto'], seen


def test_estimate_is_level_aware():
    assert lab_upload.estimate_seconds([100], 'L1') < lab_upload.estimate_seconds([100], 'auto') < lab_upload.estimate_seconds([100], 'L6')
    assert lab_upload.estimate_seconds([100]) == lab_upload.estimate_seconds([100], 'auto')


# --- 분석 / 캐시 ---------------------------------------------------------------------------------
def test_analyze_errors(srv, fake):
    assert call(srv, "POST", "/api/analyze", b"{x")[0] == 400
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [], "player": "a"}).encode())[0] == 400
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": ["../../etc/passwd"], "player": "a"}).encode())[0] == 404
    fid = upload(srv, synth())[1]["id"]
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "nobody"}).encode())[0] == 400
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice"}).encode(), token=False)[0] == 401
    srv.set_job("upload", state="running")
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice"}).encode())[0] == 409


def test_analyze_cache_agg_and_recommend(srv, fake):
    st, up = upload(srv, synth())
    body = json.dumps({"ids": [up["id"]], "player": "ALICE"}).encode()  # 대소문자 무시, 파일 속 표기로 정규화
    assert call(srv, "POST", "/api/analyze", body)[0] == 200
    j = wait_job(srv)
    assert j["state"] == "done" and j["total"] == 2 and j["cached"] == 0 and len(fake) == 2, j
    assert j["player"] == "alice" and j["est_seconds"] > 0 and j["started"] > 0 and len(j["result_ids"]) == 2
    idx = call(srv, "GET", "/data/index.json")[1]["items"]
    assert len(idx) == 2 and all("alice" in it["title"] for it in idx)
    st, doc0 = call(srv, "GET", f"/data/replay_compare_{j['result_ids'][0]}.json")
    assert st == 200 and doc0["source"]["file"] == "a.ttrm"  # 해시 저장명이 아니라 올린 파일 이름
    doc = json.loads((srv.lab_dir / "agg.json").read_text(encoding="utf-8"))
    assert doc["username"] == "alice" and doc["sources"] == [str(lab_upload.uploads_dir(srv) / (up["id"] + ".ttrm"))] and doc["agg"]["rounds"] == 2
    assert call(srv, "GET", "/api/recommend/status")[1]["has_agg"] is True
    st, rec = call(srv, "POST", "/api/recommend", b"{}")
    assert st == 200 and "queue_info" in rec  # 업로드한 파일이 추천 입력(agg.json)으로 연결됨
    # 같은 분석 반복 -> 캐시 사용, builder 재호출 없음
    j3 = upload(srv, synth())[1]
    assert j3["cached"] is True and j3["est_seconds"] == 0
    assert call(srv, "POST", "/api/analyze", body)[0] == 200
    j2 = wait_job(srv)
    assert j2["state"] == "done" and j2["cached"] == 2 and j2["agg_cached"] is True and len(fake) == 2
    # 다른 플레이어는 별도 키
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [up["id"]], "player": "bob"}).encode())[0] == 200
    assert wait_job(srv)["cached"] == 0 and len(fake) == 4
    ids = {it["id"] for it in call(srv, "GET", "/data/index.json")[1]["items"]}
    assert len(ids) == 4  # alice/bob 결과 id 가 서로 덮어쓰지 않는다


def test_cache_corruption_recovers_and_clear(srv, fake):
    up = upload(srv, synth())[1]
    body = json.dumps({"ids": [up["id"]], "player": "alice"}).encode()
    call(srv, "POST", "/api/analyze", body)
    wait_job(srv)
    n = len(fake)
    files = list(lab_upload.cache_dir(srv).glob("*.json"))
    assert len(files) == 3  # 라운드 2 + 집계 1
    for i, fp in enumerate(files):
        fp.write_text(["{broken", "[]", json.dumps({"key": "other", "version": "old", "data": {}})][i], encoding="utf-8")
    call(srv, "POST", "/api/analyze", body)
    j = wait_job(srv)
    assert j["state"] == "done" and j["cached"] == 0 and len(fake) == n + 2
    st, info = call(srv, "GET", "/api/cache")
    assert st == 200 and info["entries"] == 3 and info["bytes"] > 0
    assert call(srv, "POST", "/api/cache/clear", b"{}", token=False)[0] == 401
    st, r = call(srv, "POST", "/api/cache/clear", b"{}")
    assert st == 200 and r["cleared"]["entries"] == 3
    assert call(srv, "GET", "/api/cache")[1]["entries"] == 0
    assert (lab_upload.uploads_dir(srv) / (up["id"] + ".ttrm")).is_file()  # 업로드 원본은 캐시가 아니다


def test_cache_key_depends_on_version(srv, monkeypatch):
    k = lab_upload.round_key("s" * 64, "alice", 0)
    monkeypatch.setattr(lab_upload, "COMPARE_SCHEMA", "other")
    assert lab_upload.round_key("s" * 64, "alice", 0) != k
    assert lab_upload.round_key("s" * 64, "ALICE", 0) == lab_upload.round_key("s" * 64, "alice", 0)


def test_cancel_upload_job(srv, monkeypatch):
    started = threading.Event()

    def slow(source, player, round_idx, cb, cancel):
        started.set()
        cancel.wait(10)
        raise RuntimeError("cancelled")
    monkeypatch.setattr(lab_bridge, "default_builder", slow)
    up = upload(srv, synth())[1]
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [up["id"]], "player": "alice"}).encode())[0] == 200
    assert started.wait(30)
    assert call(srv, "POST", "/api/jobs/upload/cancel", b"{}")[0] == 200
    assert wait_job(srv)["state"] == "cancelled"


# --- 캐시 크기 상한 / 오래된 항목 제거 -------------------------------------------------------------
def _put(srv, i, size=1000, age=None):
    lab_upload.cache_put(srv, "round", f"k{i:02d}", {"pad": "x" * size})
    fp = lab_upload.cache_dir(srv) / f"round_k{i:02d}.json"
    if age is not None:
        t = time.time() - age
        os.utime(fp, (t, t))
    return fp


def test_cache_prune_evicts_oldest_keeps_newest(srv):
    fps = [_put(srv, i, age=1000 - i * 10) for i in range(5)]  # k00 이 가장 오래됨
    one = fps[0].stat().st_size
    removed = lab_upload.cache_prune(srv, max_bytes=one * 2 + 10)
    assert removed == 3 and [fp.exists() for fp in fps] == [False, False, False, True, True]
    assert lab_upload.cache_prune(srv, max_bytes=one * 2 + 10) == 0  # 이미 상한 이하


def test_cache_put_enforces_cap_and_never_deletes_just_written(srv):
    one = _put(srv, 0).stat().st_size
    for i in range(1, 6):
        lab_upload.cache_put(srv, "round", f"k{i:02d}", {"pad": "x" * 1000}, max_bytes=one * 2 + 10)
    assert lab_upload.cache_stats(srv)["bytes"] <= one * 2 + 10
    assert (lab_upload.cache_dir(srv) / "round_k05.json").exists()
    lab_upload.cache_put(srv, "round", "big", {"pad": "x" * 5000}, max_bytes=10)  # 상한보다 큰 항목도 방금 쓴 것은 남는다
    assert [p.name for p in lab_upload.cache_dir(srv).glob("*.json")] == ["round_big.json"]


def test_cache_hit_refreshes_recency(srv):
    fps = [_put(srv, i, age=1000 - i * 10) for i in range(3)]
    key = "k00"
    doc = {"key": key, "version": lab_upload.analysis_version(), "data": {"pad": "x"}}
    fps[0].write_text(json.dumps(doc), encoding="utf-8")
    t = time.time() - 5000
    os.utime(fps[0], (t, t))
    assert lab_upload.cache_get(srv, "round", key) == {"pad": "x"}  # 히트 -> 가장 최근으로
    lab_upload.cache_prune(srv, max_bytes=fps[0].stat().st_size + fps[1].stat().st_size + 10)
    assert fps[0].exists() and not fps[1].exists() and fps[2].exists()


def test_cache_prune_tolerates_locked_files(srv, monkeypatch):
    fps = [_put(srv, i, age=1000 - i * 10) for i in range(4)]
    real = type(fps[0]).unlink

    def locked(self, *a, **k):
        if self.name == "round_k00.json":
            raise PermissionError("locked")
        return real(self, *a, **k)
    monkeypatch.setattr(type(fps[0]), "unlink", locked)
    one = fps[1].stat().st_size
    assert lab_upload.cache_prune(srv, max_bytes=one * 2 + 10) == 2  # k00 은 건너뛰고 k01,k02 제거, k03 유지
    assert [fp.exists() for fp in fps] == [True, False, False, True]


def test_cache_prune_on_first_use_with_env_cap(srv, monkeypatch):
    for i in range(4):
        _put(srv, i, age=1000 - i * 10)
    monkeypatch.setenv("LAB_CACHE_MAX_MB", "0.0025")  # ~2.6 KB
    lab_upload._pruned_dirs.clear()
    assert lab_upload.cache_get(srv, "round", "none") is None
    names = sorted(p.name for p in lab_upload.cache_dir(srv).glob("*.json"))
    assert names == ["round_k02.json", "round_k03.json"]
    assert lab_upload.cache_max_bytes() == int(0.0025 * 1024 * 1024)


# --- 난이도 레벨 연결 ----------------------------------------------------------------------------
def test_level_choices_match_solver_and_key_per_level():
    from solver.compare import LEVEL_CHOICES
    assert lab_upload.LEVEL_CHOICES == LEVEL_CHOICES
    keys = {lab_upload.round_key("s" * 64, "alice", 0, lv) for lv in LEVEL_CHOICES}
    assert len(keys) == len(LEVEL_CHOICES) and lab_upload.round_key("s" * 64, "alice", 0) == lab_upload.round_key("s" * 64, "alice", 0, "auto")


def test_analyze_level_validation_and_cache(srv, fake):
    fid = upload(srv, synth())[1]["id"]
    for bad in ("L7", "l4", "", None, 4, ["L4"], {"a": 1}):
        assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice", "level": bad}).encode())[0] == 400, bad
    assert "running" != call(srv, "GET", "/api/jobs/upload")[1].get("state")  # 거절된 요청은 잡을 만들지 않는다
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice", "level": "auto"}).encode())[0] == 200
    assert wait_job(srv)["cached"] == 0 and len(fake) == 2
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice"}).encode())[0] == 200  # level 생략 = auto -> 캐시 히트
    assert wait_job(srv)["cached"] == 2 and len(fake) == 2
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": [fid], "player": "alice", "level": "L6"}).encode())[0] == 200  # 다른 레벨은 다른 키
    assert wait_job(srv)["cached"] == 0 and len(fake) == 4


def test_analyze_results_kept_per_level(srv, fake):
    fid = upload(srv, synth())[1]["id"]
    ids = {}
    for lv in (None, "L2", "L5"):
        body = {"ids": [fid], "player": "alice", **({"level": lv} if lv else {})}
        assert call(srv, "POST", "/api/analyze", json.dumps(body).encode())[0] == 200
        j = wait_job(srv)
        assert j["state"] == "done" and j["cached"] == 0, (lv, j)
        ids[lv] = j["result_ids"]
    assert all(r.endswith(f"_r{i}") for i, r in enumerate(ids[None]))  # auto 는 예전 id 형식 그대로
    assert all(r.endswith(f"_r{i}_L2") for i, r in enumerate(ids["L2"])) and all(r.endswith(f"_r{i}_L5") for i, r in enumerate(ids["L5"]))
    items = call(srv, "GET", "/data/index.json")[1]["items"]
    assert len(items) == 6 and len({it["id"] for it in items}) == 6  # 같은 리플레이를 세 번 분석해도 서로 덮어쓰지 않는다
    by_id = {it["id"]: it for it in items}
    assert all(by_id[r]["level"] == "L2" and by_id[r]["title"].endswith(" · L2") for r in ids["L2"])
    assert all("level" not in by_id[r] and "L" not in by_id[r]["title"].split(" · ")[-1] for r in ids[None])
    for r in ids["L5"]:
        assert call(srv, "GET", f"/data/replay_compare_{r}.json")[0] == 200


def test_upload_estimate_by_level(srv):
    j = upload(srv, synth())[1]
    bl = j["per_player"]["alice"]["by_level"]
    assert list(bl) == list(lab_upload.LEVEL_CHOICES)
    assert bl["auto"]["est_seconds"] == j["est_seconds"] and bl["L6"]["est_seconds"] > bl["L1"]["est_seconds"] > 0
    sha = j["sha"]
    key = lab_upload.round_key(sha, "alice", 0, "L1")  # 한 레벨로만 캐시된 상태: 그 레벨만 cached
    lab_upload.cache_dir(srv).mkdir(parents=True, exist_ok=True)
    for i in range(2):
        (lab_upload.cache_dir(srv) / f"round_{lab_upload.round_key(sha, 'alice', i, 'L1')}.json").write_text("{}", encoding="utf-8")
    bl = upload(srv, synth())[1]["per_player"]["alice"]["by_level"]
    assert bl["L1"] == {"est_seconds": 0, "cached": True} and bl["L2"]["cached"] is False and bl["auto"]["cached"] is False
    assert key


def test_ui_level_app_copy_matches_measured():
    import re
    from pathlib import Path
    from solver import levels
    src = (Path(lab_upload.__file__).parent / "webapp/js/ui/upload.js").read_text(encoding="utf-8")
    ui = {k: float(v) for k, v in re.findall(r"(L\d): ([0-9.]+)", re.search(r"const LEVEL_APP = \{([^}]*)\}", src).group(1))}
    assert ui == {k: round(v["app"], 2) for k, v in levels.MEASURED["levels"].items()}  # 선택기 안내 문구는 측정표와 같아야 한다

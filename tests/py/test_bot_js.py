"""브라우저 웹워커 봇 경로 (lab_upload engine='js', /api/bot_input, /api/bot_commit, solver.compare.finish_compare).
워커 역할은 Python 빔서치로 대신한다(JS 쪽 동일성은 tests/js/solver_identity.test.mjs). 프로파일은 속도를 위해 'fast'로 바꾼다."""
import json

import pytest

import lab_bridge
import lab_server
import lab_upload
from solver import beam, bot, compare, evaluate as ev
from test_upload import call, synth, upload, wait_job  # noqa: F401  (같은 폴더 헬퍼)


@pytest.fixture
def srv(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "JS_PROFILE", "fast")
    s = lab_server.start(lab_dir=tmp_path / "lab", builds_dir=tmp_path)
    lab_bridge.reset_for_tests()
    yield s
    s.stop()


def _worker_result(inp):
    """워커 대역: 입력(JSON)만으로 Python 빔서치를 돌려 같은 모양의 결과를 만든다."""
    from core.rules import Rules
    ctx = beam.Context(Rules.from_dict(inp["rules"]), ev.load_weights(), {**inp["profile"], "time_ms": 10 ** 9})
    pls, _e, info = bot.ghost_run(ctx, inp["queue"], inp["garbage_events"], inp["n_bot"])
    moves = [{k: p[k] for k in ("piece", "x", "y", "r", "hold", "spin")} for p in pls]
    return {"weights_sha256": inp["weights_sha256"], "hints": [], "ghost": {"moves": moves, "dead_at": info["dead_at"]},
            "nodes": ctx.nodes, "truncated": False, "elapsed_ms": 1}


def _start(srv):
    st, up = upload(srv, synth(rounds=1))
    assert st == 200
    st, _ = call(srv, "POST", "/api/analyze", json.dumps({"ids": [up["id"]], "player": "alice", "engine": "js"}).encode(),
                 headers={"Content-Type": "application/json"})
    assert st == 200
    return wait_job(srv)


def test_js_engine_roundtrip_publishes_verified_doc(srv):
    j = _start(srv)
    assert j["state"] == "awaiting_client" and len(j["pending"]) == 1
    rid = j["pending"][0]
    st, inp = call(srv, "GET", "/api/bot_input/" + rid)
    assert st == 200 and inp["profile_name"] == "fast" and inp["weights_sha256"] == compare.weights_sha256()
    st, out = call(srv, "POST", "/api/bot_commit/" + rid, json.dumps(_worker_result(inp)).encode(), headers={"Content-Type": "application/json"})
    assert (st, out["left"]) == (200, 0)
    j = call(srv, "GET", "/api/jobs/upload")[1]
    assert j["state"] == "done" and j["progress"] == 1.0
    doc = json.loads((srv.lab_dir / f"replay_compare_{rid}.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "replay_compare/1" and doc["bot_info"]["runtime"] == "js" and len(doc["bot"]) == 40
    assert doc["bot_info"]["solver_version"] == compare.solver_version()
    # 같은 입력을 다시 분석하면 캐시(roundjs)로 즉시 완료
    j = _start(srv)
    assert j["state"] == "done" and j["cached"] == 1


def test_js_engine_rejects_tampered_result(srv):
    j = _start(srv)
    rid = j["pending"][0]
    inp = call(srv, "GET", "/api/bot_input/" + rid)[1]
    res = _worker_result(inp)
    res["ghost"]["moves"][0] = {**res["ghost"]["moves"][1]}  # 첫 수를 다른 수로 바꿔치기(보드/큐와 안 맞음)
    st, err = call(srv, "POST", "/api/bot_commit/" + rid, json.dumps(res).encode(), headers={"Content-Type": "application/json"})
    assert st == 422 and "rejected" in err["error"]
    res = _worker_result(inp)
    res["weights_sha256"] = "0" * 64
    assert call(srv, "POST", "/api/bot_commit/" + rid, json.dumps(res).encode(), headers={"Content-Type": "application/json"})[0] == 422
    assert call(srv, "GET", "/api/jobs/upload")[1]["state"] == "awaiting_client"  # 거부는 작업을 끝내지 않는다(폴백/재시도 가능)


def test_js_engine_requires_token_and_known_round(srv):
    assert call(srv, "GET", "/api/bot_input/abc", token=False)[0] == 401
    assert call(srv, "GET", "/api/bot_input/nope")[0] == 404
    assert call(srv, "GET", "/api/bot_input/..%2f..%2fx")[0] == 404
    assert call(srv, "POST", "/api/analyze", json.dumps({"ids": ["0" * 16], "player": "a", "engine": "bogus"}).encode(),
                headers={"Content-Type": "application/json"})[0] in (400, 404)


def test_js_engine_cancel_while_awaiting(srv):
    j = _start(srv)
    rid = j["pending"][0]
    assert call(srv, "POST", "/api/jobs/upload/cancel", b"{}", headers={"Content-Type": "application/json"})[0] == 200
    assert call(srv, "GET", "/api/jobs/upload")[1]["state"] == "cancelled"
    assert call(srv, "GET", "/api/bot_input/" + rid)[0] == 409


def test_bot_level_per_profile():
    w = ev.load_weights()
    d = compare._bot_level(w, "default")
    assert d["attack_per_piece"] == 0.4775 and d["tier"] == "S" and d["verified"] is False and "UNVERIFIED" in d["basis"]
    assert compare._bot_level(w, "fast")["attack_per_piece"] == w["bot_level"]["attack_per_piece"]  # 서버 폴백 프로파일은 기존 값 유지


def _py_hint(index, res):
    n = lambda r: {"idx": r["idx"], "move": r["move"], "value": r["value"], "forced": r["forced"], "leaf": r["leaf"], "nrows": list(r["m"][4]), "rf": r["rf"]}  # noqa: E731
    roots = res["roots"]
    if not roots:
        return {"index": index, "empty": True}
    mine = next((r for r in roots if r["forced"]), None)
    return {"index": index, "nodes": res["nodes"], "best": n(roots[0]), "mine": n(mine) if mine else None,
            "alts": [n(r) for r in roots if not r["forced"]][:3]}


def test_finish_compare_equals_python_pipeline_with_hints_and_garbage():
    """같은 프로파일이면 워커 결과 반영 경로의 문서가 서버 Python 경로와 (봇 관련 필드에서) 같아야 한다(힌트/분기점/가비지 포함)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures"))
    from check_replay import to_ttrm
    from core.rules import Rules
    cases = json.loads((Path(__file__).resolve().parents[1] / "fixtures/frames/frames.json").read_text(encoding="utf-8"))["cases"]
    i = min((len(c["locks"]), k) for k, c in enumerate(cases) if c["garbage"] is not None)[1]
    src = to_ttrm(cases[i])
    ref = compare.build_replay_compare(src, "oracle", 0, None, None, "fast")
    inp = compare.bot_input(src, "oracle", 0, profile="fast")
    ctx = beam.Context(Rules.from_dict(inp["rules"]), ev.load_weights(), {**inp["profile"], "time_ms": 10 ** 9})
    hints = [_py_hint(st["index"], beam.search(ctx, st["rows"], st["hold"], st["b2b"], st["combo"], inp["queue"], st["q"], st["force"]))
             for st in inp["hint_steps"]]
    pls, _e, info = bot.ghost_run(ctx, inp["queue"], inp["garbage_events"], inp["n_bot"])
    res = {"weights_sha256": inp["weights_sha256"], "hints": hints, "nodes": ctx.nodes, "elapsed_ms": 1,
           "ghost": {"moves": [{k: p[k] for k in ("piece", "x", "y", "r", "hold", "spin")} for p in pls], "dead_at": info["dead_at"]}}
    doc = compare.finish_compare(src, "oracle", 0, res, profile="fast")
    for k in ("bot", "eval", "bot_hints", "divergence", "summary", "user_ahead", "mine", "queue", "garbage_events"):
        assert json.loads(json.dumps(doc[k])) == json.loads(json.dumps(ref[k])), k
    assert doc["bot_info"]["runtime"] == "js" and ref["bot_info"]["runtime"] == "python"

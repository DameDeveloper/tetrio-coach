"""lab_bridge(tkinter 비의존) + 서버 jobs/recommend API 검증. 솔버는 가짜 builder 로 대체한다(느린 탐색 없이 스레드/진행률/취소/인덱스만 확인)."""
import http.client
import json
import threading
import time
from pathlib import Path

import pytest

import lab_bridge
import lab_server

ROOT = Path(__file__).resolve().parents[1].parent
GOLD = json.loads((ROOT / "tests" / "golden" / "regression_a.json").read_text(encoding="utf-8"))
AGG = GOLD["ttrm"]["detail_league"]["agg"]


@pytest.fixture
def srv(tmp_path):
    lab = tmp_path / "한글 폴더 with space" / "lab"  # 한글 + 공백 경로
    s = lab_server.start(lab_dir=lab)
    lab_bridge.reset_for_tests()
    yield s
    lab_bridge.reset_for_tests()
    s.stop()


def http_req(srv, method, path, body=None, token=True):
    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    h = {"X-Lab-Token": srv.token} if token else {}
    raw = json.dumps(body).encode() if body is not None else None
    if raw is not None:
        h["Content-Type"] = "application/json"
    c.request(method, path, body=raw, headers=h)
    r = c.getresponse()
    data = r.read()
    try:
        return r.status, json.loads(data)
    except ValueError:
        return r.status, data


def fake_doc(i):
    return {"schema": "replay_compare/1", "n": i}


def sources_with_rounds(tmp_path, n_files=2):
    return [tmp_path / f"리플레이 {i}.ttrm" for i in range(n_files)]


# ---------- 순수 함수 ----------
def test_make_id_safe_unique_and_valid_data_name(tmp_path):
    a, b = tmp_path / "a" / "내 리플레이.ttrm", tmp_path / "b" / "내 리플레이.ttrm"
    ia, ib = lab_bridge.make_id(a, 0), lab_bridge.make_id(b, 0)
    assert ia != ib  # 같은 파일명(한글)이라도 경로 해시가 달라 충돌 없음
    for i in (ia, ib):
        assert lab_server.DATA_NAME_RE.match(f"replay_compare_{i}.json"), i
    assert lab_bridge.make_id(a, 1) != ia


def test_plan_jobs_limit_and_partial_errors(tmp_path):
    srcs = sources_with_rounds(tmp_path, 3)

    def extract(path, user):
        if "1" in Path(path).stem:
            raise ValueError("깨진 파일")
        return [object()] * 4

    jobs, errs = lab_bridge.plan_jobs(srcs, "u", limit=5, extract=extract)
    assert len(jobs) == 5 and jobs[-1]["round_idx"] == 3  # 최근 5개
    assert len(errs) == 1 and "깨진 파일" in errs[0]


# ---------- run_analysis ----------
def test_run_analysis_progress_index_and_files(srv, tmp_path):
    jobs = [{"source": str(tmp_path / "x.ttrm"), "round_idx": i, "id": f"x_r{i}", "title": f"x · R{i + 1}"} for i in range(3)]
    seen = []

    def builder(source, player, ri, cb, cancel):
        cb(0.5, "mid")
        seen.append((ri, dict(srv.jobs["analysis"])["progress"]))
        return fake_doc(ri)

    lab_bridge.run_analysis(srv, jobs, "u", builder, threading.Event())
    job = srv.jobs["analysis"]
    assert job["state"] == "done" and job["progress"] == 1.0 and job["done"] == 3 and job["errors"] == []
    prog = [p for _, p in seen]
    assert prog == sorted(prog) and 0 < prog[0] < prog[-1] < 1  # 단조 증가, 라운드 도중 값 (k+0.5)/n
    idx = json.loads((srv.lab_dir / "index.json").read_text(encoding="utf-8"))
    assert [it["id"] for it in idx["items"]] == ["x_r0", "x_r1", "x_r2"]
    for j in jobs:
        assert json.loads((srv.lab_dir / f"replay_compare_{j['id']}.json").read_text(encoding="utf-8"))["schema"] == "replay_compare/1"
    # 같은 id 재분석은 중복 없이 교체
    lab_bridge.run_analysis(srv, jobs[:1], "u", builder, threading.Event())
    idx = json.loads((srv.lab_dir / "index.json").read_text(encoding="utf-8"))
    assert [it["id"] for it in idx["items"]].count("x_r0") == 1


def test_run_analysis_partial_failure_is_done_with_errors_and_all_fail_is_error(srv, tmp_path):
    jobs = [{"source": "s", "round_idx": i, "id": f"p_r{i}", "title": f"p{i}"} for i in range(2)]

    def half(source, player, ri, cb, cancel):
        if ri == 0:
            raise RuntimeError("boom")
        return fake_doc(ri)

    lab_bridge.run_analysis(srv, jobs, "u", half, threading.Event())
    j = srv.jobs["analysis"]
    assert j["state"] == "done" and len(j["errors"]) == 1 and "boom" in j["errors"][0]

    def bad(*a):
        raise RuntimeError("all bad")

    lab_bridge.run_analysis(srv, jobs, "u", bad, threading.Event())
    assert srv.jobs["analysis"]["state"] == "error"


def test_cancel_stops_before_next_round_and_writes_nothing_more(srv):
    jobs = [{"source": "s", "round_idx": i, "id": f"c_r{i}", "title": f"c{i}"} for i in range(4)]
    ev = threading.Event()

    def builder(source, player, ri, cb, cancel):
        if ri == 1:
            ev.set()  # 두 번째 라운드 도중 취소
        return fake_doc(ri)

    lab_bridge.run_analysis(srv, jobs, "u", builder, ev)
    assert srv.jobs["analysis"]["state"] == "cancelled"
    written = sorted(p.name for p in srv.lab_dir.glob("replay_compare_*.json"))
    assert written == ["replay_compare_c_r0.json", "replay_compare_c_r1.json"]  # 3,4번째는 시작하지 않음


# ---------- open_lab ----------
def test_open_lab_opens_once_starts_one_thread_and_leaves_none(srv, tmp_path, monkeypatch):
    src = tmp_path / "한글 리플레이.ttrm"
    src.write_text("{}", encoding="utf-8")
    calls = []
    monkeypatch.setattr(lab_bridge, "plan_jobs", lambda sources, user, limit=6, extract=None: (
        [{"source": str(src), "round_idx": 0, "id": "k_r0", "title": "k"}], []))

    def builder(source, player, ri, cb, cancel):
        calls.append(ri)
        return fake_doc(ri)

    lab_bridge.remember(AGG, "Tester", local_files=[src], lab_dir=srv.lab_dir)
    opened = []
    r1 = lab_bridge.open_lab("ko", opened.append, lab_dir=srv.lab_dir, builder=builder, server=srv)
    assert r1["analysis_started"] is True and r1["has_agg"] is True and len(opened) == 1
    assert opened[0].startswith(srv.url) and srv.token in opened[0] and "lang=ko" in opened[0] and opened[0].endswith("#/")
    assert lab_bridge.wait_idle(10)
    r2 = lab_bridge.open_lab("en", opened.append, lab_dir=srv.lab_dir, builder=builder, server=srv)
    assert r2["analysis_started"] is False and len(opened) == 2 and calls == [0]  # 재호출은 재분석하지 않음
    assert not [t for t in threading.enumerate() if t.name == "lab-analysis" and t.is_alive()]  # 잔류 스레드 없음
    agg = json.loads((srv.lab_dir / "agg.json").read_text(encoding="utf-8"))
    assert agg["schema"] == "lab_agg/1" and agg["username"] == "Tester" and agg["agg"]["rounds"] == AGG["rounds"]
    # agg.json 은 UTF-8 로 저장됨(한글 사용자명 보존)
    lab_bridge.remember(AGG, "창호", local_files=[], lab_dir=srv.lab_dir)
    lab_bridge.open_lab("ko", opened.append, lab_dir=srv.lab_dir, server=srv)
    assert json.loads((srv.lab_dir / "agg.json").read_bytes().decode("utf-8"))["username"] == "창호"


def test_open_lab_builder_exception_does_not_escape_thread(srv, tmp_path, monkeypatch):
    src = tmp_path / "s.ttrm"
    src.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(lab_bridge, "plan_jobs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("plan failed")))
    lab_bridge.remember(AGG, "u", local_files=[src], lab_dir=srv.lab_dir)
    lab_bridge.open_lab("ko", lambda u: None, lab_dir=srv.lab_dir, server=srv)
    assert lab_bridge.wait_idle(10)
    assert srv.jobs["analysis"]["state"] == "error" and "plan failed" in srv.jobs["analysis"]["errors"][0]


# ---------- 서버 jobs API ----------
def test_jobs_api_list_and_cancel(srv):
    assert http_req(srv, "GET", "/api/jobs") == (200, {"jobs": {}})  # 없어도 404 아님
    assert http_req(srv, "GET", "/api/jobs", token=False)[0] == 401
    srv.set_job("analysis", state="running", progress=0.3, stage="x")
    st, j = http_req(srv, "GET", "/api/jobs")
    assert st == 200 and j["jobs"]["analysis"]["progress"] == 0.3
    assert http_req(srv, "POST", "/api/jobs/analysis/cancel", {})[0] == 404  # 취소 이벤트 미등록
    ev = threading.Event()
    srv.register_cancel("analysis", ev)
    assert http_req(srv, "POST", "/api/jobs/analysis/cancel", {})[0] == 200 and ev.is_set()
    assert http_req(srv, "POST", "/api/jobs/nojob/cancel", {}) == (404, {"error": "no such job"})


def test_cancel_consumes_request_body(srv):
    """취소 응답 전에 본문을 읽어야 한다. 안 읽으면 Windows 에서 닫힐 때 RST 로 응답이 유실된다(실측 약 4%/요청이라 반복으로 확인)."""
    h = {"X-Lab-Token": srv.token, "Content-Type": "application/json"}
    for _ in range(300):
        c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
        c.request("POST", "/api/jobs/nojob/cancel", body=b"{}", headers=h)
        r = c.getresponse()
        assert (r.status, json.loads(r.read())) == (404, {"error": "no such job"})
        c.close()


# ---------- 추천 API ----------
SURVEY = {"prefs": ["tspin"], "avoid": [], "goal": "apm", "memorization_max": 3, "hold_ok": True}


def test_recommend_status_and_no_agg_409(srv):
    assert http_req(srv, "GET", "/api/recommend/status") == (200, {"has_agg": False, "username": "", "saved": None})
    assert http_req(srv, "POST", "/api/recommend", SURVEY) == (409, {"error": "no analysis data"})
    assert http_req(srv, "POST", "/api/recommend", SURVEY, token=False)[0] == 401


@pytest.mark.parametrize("patch", [{"prefs": ["not-a-tag"]}, {"goal": "nope"}, {"memorization_max": 9}, {"memorization_max": 0},
                                   {"avoid": "tspin"}, {"hold_ok": "yes"}])
def test_recommend_rejects_out_of_range_input(srv, patch):
    srv.write_data("agg.json", {"schema": "lab_agg/1", "username": "T", "saved": "x", "agg": AGG})
    st, j = http_req(srv, "POST", "/api/recommend", {**SURVEY, **patch})
    assert st == 400 and "error" in j, (patch, st, j)


def test_recommend_result_consistency(srv):
    srv.write_data("agg.json", {"schema": "lab_agg/1", "username": "Tester", "saved": "x", "agg": AGG})
    assert http_req(srv, "GET", "/api/recommend/status")[1]["has_agg"] is True
    st, d = http_req(srv, "POST", "/api/recommend", SURVEY)
    assert st == 200 and d["schema"] == "recommendation/1" and d["survey"]["goal"] == "apm"
    builds = {b["id"]: b for b in json.loads((ROOT / "data" / "builds" / "builds.json").read_text(encoding="utf-8"))["builds"]}
    items = d["items"]
    assert items and [it["rank"] for it in items] == list(range(1, len(items) + 1))
    assert [it["score"] for it in items] == sorted((it["score"] for it in items), reverse=True)
    assert all(it["build_id"] in builds for it in items)
    for it in items:
        for r in it["reasons"]:
            ev = r["evidence"]
            if ev["field"] == "survey.prefs":
                assert set(ev["value"]) <= set(SURVEY["prefs"]), r  # 근거에 쓴 선호는 사용자가 고른 것뿐
            if ev["field"] == "survey.goal":
                assert ev["value"] == SURVEY["goal"], r
            if ev["field"].startswith("agg."):
                assert ev["value"] == AGG[ev["field"][4:]], r  # 실제 통계 수치와 일치
    # avoid 한 속성(PC)을 가진 빌드는 추천되지 않는다. 판정 기준은 output.pc/category (editorial tags 는 점수·제외에 쓰지 않는다는 것이 researcher 설계)
    st, d2 = http_req(srv, "POST", "/api/recommend", {**SURVEY, "prefs": [], "avoid": ["pc"]})
    assert st == 200
    assert not [it["build_id"] for it in d2["items"]
                if (builds[it["build_id"]].get("output") or {}).get("pc") or builds[it["build_id"]]["category"] == "pc"]


def test_recommend_queue_info(srv, monkeypatch):
    from core.queue import generate_queue
    from types import SimpleNamespace
    # sources 없음 -> 큐 없음: queue_coverage 비활성이라고 응답에 명시
    srv.write_data("agg.json", {"schema": "lab_agg/1", "username": "Tester", "saved": "x", "agg": AGG})
    st, d = http_req(srv, "POST", "/api/recommend", SURVEY)
    assert st == 200 and d["queue_info"]["active"] is False and "queue_coverage" in d["inputs_missing"]
    # sources 가 있으면 그 큐로 계산
    import core.replay
    monkeypatch.setattr(core.replay, "extract_rounds", lambda src, user="": [SimpleNamespace(queue=generate_queue(s, 20)) for s in range(1, 4)])
    import solver.queue_fit as qf
    real = qf.queue_fit
    monkeypatch.setattr(qf, "queue_fit", lambda builds, qs: real([b for b in builds if b["id"] == "fractal"], qs))  # 테스트는 한 빌드만(전체는 수 초)
    srv.write_data("agg.json", {"schema": "lab_agg/1", "username": "Tester", "saved": "x", "agg": AGG, "sources": ["x.ttrm"]})
    st, d = http_req(srv, "POST", "/api/recommend", {**SURVEY, "prefs": []})
    assert st == 200 and d["queue_info"]["active"] and d["queue_info"]["n_queues"] == 3
    assert d["inputs_used"]["queue_coverage"] is True

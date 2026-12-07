"""e2e용 서버 기동기. stdout 첫 줄에 JSON {url, lab_dir} 출력, stdin 이 닫히면 종료.
사용: python server_stub.py [--synth-builds] [--real-discovered] [--fake-analysis]
  --fake-analysis: 업로드 분석의 느린 솔버를 가짜 builder(목업 문서, 라운드당 ~0.6s)로 대체 (집계는 실제 코드)
  발굴 파일: --synth-builds 면 합성(3건, family 없는 것 포함), --real-discovered 면 solver/discovered_builds.json, 그 외엔 없음(404)"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import lab_server  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="lab_e2e_"))
bdir = None
if "--synth-builds" in sys.argv:  # 합성 builds.json: fumen 있음/없음/깨짐/위험 URL 포함
    from core.api import run_op
    fum = run_op("fumen_encode", {"pages": [
        {"op": {"piece": "L", "x": 1, "y": 0, "r": 0}, "comment": "p1"},
        {"op": {"piece": "T", "x": 5, "y": 0, "r": 0}, "comment": "p2"},
        {"op": None, "comment": "end"}]})["fumen"]

    def mk(i, **o):
        d = {"id": i, "names": [i], "name_ko": None, "category": "opener", "difficulty": "easy", "status": "unverified",
             "fumen": {"pages": [], "verified": False}, "text": {}, "sources": [], "tags": [],
             "coverage": {"value": None, "kind": "none"}, "output": {}}
        d.update(o)
        return d
    doc = {"schema": "builds/1", "builds": [
        mk("has", name_ko="시험빌드", fumen={"pages": [fum], "verified": False}, mirror=True, output={"attack_lines": 4, "kind": "TSD"},
           sources=[{"url": "javascript:alert(1)", "title": "evil"}, {"url": "https://example.com/x", "title": "ok"}]),
        mk("nofumen", category="pc", difficulty="hard"),
        mk("broken", fumen={"pages": ["v110@abc"], "verified": False})]}
    bdir = tmp / "builds"
    bdir.mkdir()
    (bdir / "builds.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
disc = ROOT / "solver" / "discovered_builds.json" if "--real-discovered" in sys.argv else tmp / "no_discovered.json"
if "--synth-builds" in sys.argv:
    def dmk(i, cov, **o):
        d = {"id": i, "names": ["Discovered " + i], "name_ko": None, "category": "opener", "fumen": {"pages": [fum], "verified": False},
             "coverage": {"value": cov, "computed": cov, "kind": "computed", "verified": False}, "output": {"attack_lines": None, "kind": "TSD"}, "verified": False}
        d.update(o)
        return d
    disc = tmp / "discovered_builds.json"  # 일부러 id 순서와 coverage 순서를 어긋나게 둔다
    disc.write_text(json.dumps({"schema": "builds/1", "builds": [
        dmk("disc-aaaa0001", 0.4), dmk("disc-bbbb0002", 0.9, family="tst", output={"kind": "TST"}),
        dmk("disc-cccc0003", 0.6, family="tsd"), dmk("disc-dddd0004", 0.5, output={"kind": "PC"})]}), encoding="utf-8")
if "--fake-analysis" in sys.argv:
    import time
    from unittest import mock
    import lab_bridge
    try:
        import tkinter  # noqa: F401
    except Exception:  # tkinter 없는 환경(CI): 집계용 tetrio_coach import 를 위해 conftest 와 같은 스텁
        for _m in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox", "tkinter.scrolledtext"):
            sys.modules[_m] = mock.MagicMock()
    _mock_doc = json.loads((ROOT / "webapp" / "mock" / "replay_compare.mock.json").read_text(encoding="utf-8"))

    def _fake_builder(source, player, round_idx, cb, cancel, level='auto'):
        for k in range(3):
            if cancel.is_set():
                raise RuntimeError("cancelled")
            time.sleep(0.2)
            cb((k + 1) / 3, "fake")
        return {**_mock_doc, 'bot_level': {**_mock_doc['bot_level'], 'level': 'L3', 'mistake_rate': 0.03, 'level_source': 'auto'}}
    lab_bridge.default_builder = _fake_builder
srv = lab_server.start(lab_dir=tmp / "lab", builds_dir=bdir, discovered_path=disc)
print(json.dumps({"url": srv.url_with_token, "lab_dir": str(srv.lab_dir)}), flush=True)  # 부모가 stdin 을 닫으면 종료
try:
    sys.stdin.read()
    srv.stop()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

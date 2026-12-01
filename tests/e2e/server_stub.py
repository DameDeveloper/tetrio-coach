"""e2e용 서버 기동기. stdout 첫 줄에 JSON {url, lab_dir} 출력, stdin 이 닫히면 종료.
사용: python server_stub.py [--synth-builds]"""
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
        mk("has", name_ko="시험빌드", fumen={"pages": [fum], "verified": False}, mirror=True,
           sources=[{"url": "javascript:alert(1)", "title": "evil"}, {"url": "https://example.com/x", "title": "ok"}]),
        mk("nofumen", category="pc", difficulty="hard"),
        mk("broken", fumen={"pages": ["v110@abc"], "verified": False})]}
    bdir = tmp / "builds"
    bdir.mkdir()
    (bdir / "builds.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
srv = lab_server.start(lab_dir=tmp / "lab", builds_dir=bdir)
print(json.dumps({"url": srv.url_with_token, "lab_dir": str(srv.lab_dir)}), flush=True)  # 부모가 stdin 을 닫으면 종료
sys.stdin.read()
srv.stop()
shutil.rmtree(tmp, ignore_errors=True)

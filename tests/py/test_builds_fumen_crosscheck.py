"""verified/partial 빌드의 fumen 을 두 코덱(core.fumen = engine 구현, tetris-fumen = npm 오라클)으로 디코드해 교차 검증."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUILDS = ROOT / "data" / "builds" / "builds.json"
ORACLE = ROOT / "tools" / "oracle" / "node_modules" / "tetris-fumen"

pytestmark = [pytest.mark.needs_node,
              pytest.mark.skipif(shutil.which("node") is None or not ORACLE.exists() or not BUILDS.exists(),
                                 reason="node / tools/oracle/node_modules / builds.json 없음")]


def _fumens():
    doc = json.loads(BUILDS.read_text(encoding="utf-8"))
    out = []
    for b in doc["builds"]:
        fu = b.get("fumen") or {}
        for i, f in enumerate(fu.get("pages") or []):
            out.append((b["id"], i, f, bool(fu.get("verified"))))
    return out


def test_fumen_decoders_agree_and_page_count(tmp_path):
    from core.api import run_op
    items = _fumens()
    assert items, "fumen 이 있는 빌드 없음"
    lst = tmp_path / "f.json"
    lst.write_text(json.dumps([f for _, _, f, _ in items]), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "fumen_dump.mjs"), str(lst)], capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr[-500:]
    oracle = json.loads(r.stdout)
    doc = json.loads(BUILDS.read_text(encoding="utf-8"))
    counts = {b["id"]: (b["fumen"].get("page_count")) for b in doc["builds"] if b.get("fumen")}
    errs = []
    for (bid, i, f, verified), ora in zip(items, oracle):
        if isinstance(ora, dict):
            errs.append(f"{bid}#{i}: tetris-fumen 디코드 실패 {ora['error'][:60]}")
            continue
        mine = run_op("fumen_decode", {"fumen": f})["pages"]
        if len(mine) != len(ora):
            errs.append(f"{bid}#{i}: 페이지 수 core={len(mine)} oracle={len(ora)}")
            continue
        for k, (a, b) in enumerate(zip(mine, ora)):
            rows = (a["rows"] + [0] * 23)[:23]
            if rows != b["rows"]:
                errs.append(f"{bid}#{i} p{k}: 필드 불일치")
            if (a["op"] or None) != (b["op"] or None):
                errs.append(f"{bid}#{i} p{k}: op 불일치 {a['op']} vs {b['op']}")
        pc = counts.get(bid)
        if pc and len(oracle) and len(ora) != pc and len(items) and sum(1 for x in items if x[0] == bid) == 1:
            errs.append(f"{bid}: fumen.page_count={pc} != 실제 {len(ora)}")
    assert not errs, "\n".join(errs[:25])

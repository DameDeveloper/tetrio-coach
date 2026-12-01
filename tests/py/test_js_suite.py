"""node:test 전체를 pytest에서 한 번에 돌려 녹색/적색을 통합한다."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.needs_node
@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_node_suite_passes():
    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests" / "js").glob("*.test.mjs"))
    r = subprocess.run(["node", "--test", *files], cwd=ROOT, capture_output=True, text=True, timeout=300, encoding="utf-8")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1500:]

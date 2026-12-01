"""Playwright e2e(tests/e2e/run_e2e.mjs)를 pytest 에서 실행. playwright/chromium 이 없으면 skip (CI 는 e2e job 이 별도 실행)."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.e2e
@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
@pytest.mark.parametrize("script", ["run_e2e.mjs", "run_e2e_practice.mjs", "run_e2e_p4.mjs"])
def test_e2e_suite(script):
    r = subprocess.run(["node", f"tests/e2e/{script}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       timeout=300, env={**__import__("os").environ, "PYTHON": sys.executable})
    out = r.stdout + r.stderr
    if "playwright 를 찾지 못함" in out:
        pytest.skip("playwright 미설치")
    assert r.returncode == 0, out[-4000:]

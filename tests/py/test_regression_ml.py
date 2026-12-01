"""골든 B: scikit-learn이 있을 때만(선택, CI에서는 allow-failure). 번들 .pkl이 sklearn 버전 의존."""
import json

import pytest

pytest.importorskip("sklearn")
import golden_lib as g  # noqa: E402

pytestmark = pytest.mark.needs_sklearn


def test_ml_feedback_matches_golden_b():
    want = json.loads(g.GOLDEN_B.read_text(encoding="utf-8"))
    got = json.loads(json.dumps(g.compute_ml_all(), ensure_ascii=False))
    assert got["feedback"] == want["feedback"], f"golden sklearn={want['meta']['sklearn']}, now={got['meta']['sklearn']}"

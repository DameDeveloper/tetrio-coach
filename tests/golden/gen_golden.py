"""골든 재생성 (수동 전용). 리드 승인 없이 실행/커밋하지 말 것.

  python tests/golden/gen_golden.py --update        # 골든 A (ML 비활성)
  python tests/golden/gen_golden.py --update-ml     # 골든 B (scikit-learn 필요)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # tests/ -> conftest 공유
import conftest  # noqa: F401  (tkinter 스텁, HOME 격리)
import golden_lib as g


def main(argv):
    if "--update" in argv:
        sys.modules["training.ml_model"] = None  # ML 비활성
        g.GOLDEN_A.write_text(g.dumps(g.compute_all()), encoding="utf-8")
        print("wrote", g.GOLDEN_A)
    elif "--update-ml" in argv:
        g.GOLDEN_B.write_text(g.dumps(g.compute_ml_all()), encoding="utf-8")
        print("wrote", g.GOLDEN_B)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

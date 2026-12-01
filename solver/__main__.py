"""python -m solver compare <file.ttrm> [--player NAME] [--round N] [--profile fast|default|deep] [--out FILE]"""
import argparse
import json
import sys

from . import beam
from .compare import build_replay_compare


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("coverage", help="빌드 커버리지(coverage_report/1)", add_help=False)
    c = sub.add_parser("compare", help="ttrm 한 라운드를 replay_compare/1 JSON으로")
    c.add_argument("ttrm")
    c.add_argument("--player", default="")
    c.add_argument("--round", type=int, default=0, help="0-기반 인덱스(해당 플레이어의 라운드 목록)")
    c.add_argument("--profile", default="default", choices=sorted(beam.PROFILES))
    c.add_argument("--top", type=int, default=None)
    c.add_argument("--out", default="")
    c.add_argument("--progress", action="store_true")
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "coverage":
        from .coverage import main as cov_main
        return cov_main(argv[1:]) or 0
    a = ap.parse_args(argv)
    cb = (lambda f, s: print(f"[{f * 100:5.1f}%] {s}", file=sys.stderr)) if a.progress else None
    res = build_replay_compare(a.ttrm, a.player, a.round, cb, None, a.profile, a.top)
    text = json.dumps(res, ensure_ascii=False, indent=None, separators=(",", ":"))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

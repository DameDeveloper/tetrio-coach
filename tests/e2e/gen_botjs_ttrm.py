"""e2e용: 이벤트가 있는 합성 .ttrm(engine 오라클 스트림, 가비지 포함, 플레이어 'oracle') 하나를 지정 경로에 쓴다. 사용: python gen_botjs_ttrm.py OUT.ttrm"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
from check_replay import to_ttrm  # noqa: E402

cases = json.loads((ROOT / "tests/fixtures/frames/frames.json").read_text(encoding="utf-8"))["cases"]
i = min((len(c["locks"]), k) for k, c in enumerate(cases) if c["garbage"] is not None)[1]
doc = to_ttrm(cases[i])
Path(sys.argv[1]).write_text(json.dumps(doc, ensure_ascii=False) if not isinstance(doc, (str, bytes)) else doc, encoding="utf-8")

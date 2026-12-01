# Third-party notices

TetrioCoach is MIT-licensed. The Build Lab rules engine contains code **derived from** the two MIT-licensed projects below (ported/adapted into Python and JavaScript), and uses their offline logic as a differential test oracle during development. Their license texts are reproduced in full at the end of this file as the MIT License requires. The packages themselves are **not** runtime dependencies and are not shipped in the installer.

| Project | Version | Derived files in this repository | Other use |
|---|---|---|---|
| triangle.js (`@haelp/teto`), https://github.com/halp1/triangle, Copyright (c) 2025 halp | 4.2.8 | `core/attack.py`, `core/kicks.py`, `core/spin.py`, `core/queue.py`, `core/_replay_frame.py` (tick loop, garbage queue), `core/pieces.py` (piece box shapes, spawn), option field names in `core/rules.py`, `core/replay.py` and `webapp/js/engine/rules.js`, `webapp/js/engine/{attack,spin,data,queue}.js` (rules, kick/corner tables, RNG constants) | `tools/oracle/` runs its **offline engine only** to generate the fixtures in `tests/fixtures/`. Its network/client features are never imported or called. |
| tetris-fumen, https://github.com/knewjade/tetris-fumen, Copyright (c) 2019 knewjade | 1.1.3 | `core/fumen.py`, `webapp/js/engine/fumen.js` (codec structure, coordinate tables, comment table), `core/pieces.py` (fumen offsets) | `tools/oracle/` uses it as the oracle for encode/decode round-trips. |

Equality with the live TETR.IO game is **not** claimed: see `docs/RULES.md` for per-rule verification grades.

Build data in `data/builds/` is summarized by the project from public community sources (each entry's `sources[]` lists the URL and access date); no source text is reproduced verbatim.

The Windows build bundles matplotlib, numpy, scikit-learn and PyInstaller runtime components, each under its own license (not reproduced here). `training/models/*.pkl` were trained on the Kaggle dataset `n3koasakura/tetr-io-top-players-replays` (see `training/train_from_kaggle.py`); the dataset license has not been verified by this project. The origin of `assets/tetrio_coach.ico` has not been confirmed by this project.

Cold Clear (optional, user-supplied `cold_clear.dll`) is **not** bundled; its license has not been verified by this project.

`tools/oracle/node_modules/` is git-ignored; `tools/oracle/package-lock.json` pins the oracle versions.

---

## triangle.js (@haelp/teto) 4.2.8 — MIT License

Copyright (c) 2025 halp

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

---

## tetris-fumen 1.1.3 — MIT License

MIT License

Copyright (c) 2019

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

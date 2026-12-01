# Third-party notices

TetrioCoach is MIT-licensed. The Build Lab feature uses the following external projects **only as specification references and as offline differential oracles during development**. No code from them is copied into this repository and neither package is a runtime dependency or shipped in the installer.

| Project | Version | License | Use |
|---|---|---|---|
| triangle.js (`@haelp/teto`), https://github.com/halp1/triangle — Copyright (c) 2025 halp | 4.2.8 | MIT | Reference for TETR.IO rules (RNG/7-bag, SRS+ kick tables, spin detection, attack tables). `tools/oracle/` runs its **offline game logic only** to generate the JSON test fixtures committed in `tests/fixtures/`. Its network/client features are never used. |
| tetris-fumen, https://github.com/knewjade/tetris-fumen — Copyright (c) 2019 | 1.1.3 | MIT | Reference for the fumen v115 format and oracle for fumen encode/decode round-trips. `core/fumen.py` and `webapp/js/engine/fumen.js` are independent implementations. |

Build data in `data/builds/` is summarized by the project from public community sources (see each entry's `sources[]` for the URL and access date); no source text is reproduced verbatim.

Cold Clear (optional, user-supplied `cold_clear.dll`) is **not** bundled; its license has not been verified by this project.

`tools/oracle/node_modules/` is git-ignored; `tools/oracle/package-lock.json` pins the oracle versions.

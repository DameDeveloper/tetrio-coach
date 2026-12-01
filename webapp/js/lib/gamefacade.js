// 엔진 호출을 한 곳에 모으는 어댑터: webapp 에서 js/engine 을 import 하는 파일은 이것 하나뿐이다.
// 엔진 값(G1 미확정)이 바뀌어도 이 파일만 고친다. DOM 비의존 -> Node 에서도 import 가능 (검증 스크립트용).
import * as E from '../engine/index.js';
import { W, H, CODE } from '../render/theme.js';

if (E.WIDTH !== W || E.HEIGHT !== H) throw new Error(`theme.js(${W}x${H}) 와 engine(${E.WIDTH}x${E.HEIGHT}) 격자 크기가 다르다`);

const fnv = (bytes) => { let h = 0x811c9dc5; for (const b of bytes) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); };
// 색 격자(Uint8Array W*H) 지문 — 렌더링 확인용
export const hashGrid = (grid) => fnv(grid);
// 점유 마스크 지문 — Python core 에서 그대로 재현 가능: 행 0..H-1 각각 16bit little-endian 2바이트에 FNV-1a 32bit
export function hashRows(rows) {
  const b = new Uint8Array(H * 2);
  for (let y = 0; y < H; y++) { const m = rows[y] || 0; b[2 * y] = m & 255; b[2 * y + 1] = m >> 8; }
  return fnv(b);
}

export const cellsOf = (piece, x, y, r) => E.cellsOf(piece, x, y, r).map((c) => [c[0], c[1]]);
export const sortCells = (cs) => cs.map((c) => [c[0], c[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
const same = (a, b) => JSON.stringify(sortCells(a)) === JSON.stringify(sortCells(b));
const round2 = (v) => Math.round(v * 100) / 100;

function paintGarbage(grid, lines, holeX) {
  const n = Math.min(lines, H);
  grid.copyWithin(n * W, 0, (H - n) * W);
  for (let y = 0; y < n; y++) for (let x = 0; x < W; x++) grid[y * W + x] = x === holeX ? 0 : CODE.G;
}
function removeRows(grid, cleared) {
  const gone = new Set(cleared); let out = 0;
  for (let y = 0; y < H; y++) {
    if (gone.has(y)) continue;
    if (out !== y) grid.copyWithin(out * W, y * W, y * W + W);
    out++;
  }
  grid.fill(0, out * W);
}
function drift(grid, rows) { // 색 격자 점유와 엔진 rows 가 어긋난 행 수
  let n = 0;
  for (let y = 0; y < H; y++) {
    let m = 0; for (let x = 0; x < W; x++) if (grid[y * W + x]) m |= 1 << x;
    if (m !== (rows[y] || 0)) n++;
  }
  return n;
}

// side: 'mine' | 'bot'. snaps[p] = p 개 배치 후(그 시점 garbage_events 반영), 다음 배치 직전 상태.
// 엔진 rows 가 정본이고 grid 는 색 표시용 병렬 격자다. checks 는 데이터/엔진 불일치 카운터(정상=전부 0).
export function buildTimeline(doc, side) {
  const pls = doc[side] || [], queue = doc.queue || [];
  const rules = E.makeRules(doc.rules || undefined);
  const gmap = new Map();
  for (const e of doc.garbage_events || []) gmap.set(e.piece_index, (gmap.get(e.piece_index) || []).concat([e]));
  let rows = [], garb = [], grid = new Uint8Array(W * H);
  let idx = 0, hold = null, b2b = -1, combo = -1, attack = 0, lines = 0;
  const checks = { queue: 0, cells: 0, stats: 0, illegal: 0, drift: 0, topouts: 0 };
  const snaps = [];
  for (let p = 0; p <= pls.length; p++) {
    for (const e of gmap.get(p) || []) {
      const [nr, ng, top] = E.addGarbageRows(rows, garb, e.lines, e.hole_x);
      rows = nr; garb = ng; if (top) checks.topouts++;
      paintGarbage(grid, e.lines, e.hole_x);
    }
    snaps.push({ grid: grid.slice(), rows: rows.slice(0, H), hold, next: queue.slice(idx, idx + 5),
      stats: { pieces: p, attack: round2(attack), lines, b2b, combo, holes: E.holes(rows),
        tMs: side === 'mine' && p > 0 && pls[p - 1].t !== undefined ? pls[p - 1].t : null } });
    if (p === pls.length) break;
    const pl = pls[p], cur = queue[idx];
    let expected;
    if (pl.hold) {
      if (hold === null) { hold = cur; idx++; expected = queue[idx]; idx++; }
      else { expected = hold; hold = cur; idx++; }
    } else { expected = cur; idx++; }
    if (expected !== pl.piece) checks.queue++;
    const pose = [pl.x, pl.y, pl.r];
    if (!E.fits(rows, pl.piece, pose[0], pose[1], pose[2])) checks.illegal++;
    const [nr, ng, res] = E.applyLockRows(rows, garb, pl.piece, pose, pl.spin || 'none', b2b, combo, rules);
    if (!same(res.cells, pl.cells || [])) checks.cells++;
    if (res.lines !== pl.lines || Math.abs(res.attack - (pl.attack || 0)) > 1e-6 || res.b2b !== pl.b2b || res.combo !== pl.combo
      || res.pc !== !!pl.pc) checks.stats++;
    for (const [cx, cy] of res.cells) grid[cy * W + cx] = CODE[pl.piece];
    removeRows(grid, res.cleared_rows);
    rows = nr; garb = ng; b2b = res.b2b; combo = res.combo; attack += res.attack; lines += res.lines;
    if (drift(grid, rows)) checks.drift++;
  }
  return { snaps, checks, length: pls.length, rulesDefault: !doc.rules };
}

// --- fumen (빌드 시연) ------------------------------------------------------
// builds.json 의 fumen.pages 는 문자열 배열. 각 문자열을 독립 fumen 으로 디코드해 페이지를 이어 붙인다.
const FUMEN_CODE = { _: 0, I: 1, O: 2, T: 3, S: 4, Z: 5, L: 6, J: 7, X: 8 };
const MIRROR_CODE = [0, 1, 2, 3, 5, 4, 7, 6, 8]; // S<->Z, L<->J
const MIRROR_PIECE = { I: 'I', O: 'O', T: 'T', S: 'Z', Z: 'S', L: 'J', J: 'L' };

export function decodeFumenList(strings) {
  const pages = [];
  for (const s of strings) for (const pg of E.fumen.decode(s)) pages.push(pg);
  return pages;
}
// 한 페이지 -> 렌더 입력. colors 는 op 를 놓기 전의 필드, op 는 이 페이지에서 놓는 피스.
export function pageView(page, mirror) {
  const grid = new Uint8Array(W * H), rows = [];
  page.colors.forEach((line, y) => {
    for (let x = 0; x < W; x++) {
      let v = FUMEN_CODE[line[x]] || 0;
      if (mirror) v = MIRROR_CODE[v];
      const gx = mirror ? W - 1 - x : x;
      if (v && y < H) grid[y * W + gx] = v;
    }
  });
  let opCells = null, opPiece = null;
  if (page.op) {
    opPiece = mirror ? MIRROR_PIECE[page.op.piece] : page.op.piece;
    opCells = cellsOf(page.op.piece, page.op.x, page.op.y, page.op.r).map(([x, y]) => [mirror ? W - 1 - x : x, y]);
    for (const [x, y] of opCells) grid[y * W + x] = CODE[opPiece];
  }
  return { grid, opCells, opPiece, comment: page.comment || '', flags: page.flags || {} };
}

export const encodeFumen = (pages) => E.fumen.encode(pages); // 테스트/목업 전용

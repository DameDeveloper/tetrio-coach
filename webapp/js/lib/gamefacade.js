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
// 락 결과(cells, cleared_rows)를 색 격자에 반영 (cleared_rows 는 칸을 채운 직후·삭제 전 좌표)
export function applyColors(grid, piece, res) {
  for (const [cx, cy] of res.cells) if (cy < H) grid[cy * W + cx] = CODE[piece];
  removeRows(grid, res.cleared_rows);
}
function drift(grid, rows) { // 색 격자 점유와 엔진 rows 가 어긋난 행 수
  let n = 0;
  for (let y = 0; y < H; y++) {
    let m = 0; for (let x = 0; x < W; x++) if (grid[y * W + x]) m |= 1 << x;
    if (m !== (rows[y] || 0)) n++;
  }
  return n;
}

// side: 'mine' | 'bot'. snaps[p] = p 개 배치 후(piece_index<=p-1 인 garbage_events 반영), 다음 배치 직전 상태.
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
    for (const e of gmap.get(p - 1) || []) { // piece_index=k: 0-based k번째 락 직후 도착 (core.replay 규약) -> 배치 k+1 직전 상태(p=k+1)에 반영
      const [nr, ng, top] = E.addGarbageRows(rows, garb, e.lines, e.hole_x);
      rows = nr; garb = ng; if (top) checks.topouts++;
      paintGarbage(grid, e.lines, e.hole_x);
    }
    snaps.push({ grid: grid.slice(), rows: rows.slice(0, H), garb: garb.slice(0, H), qi: idx, hold, next: queue.slice(idx, idx + 5),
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
    applyColors(grid, pl.piece, res);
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

// --- 연습 플레이용 엔진 프리미티브 (webapp 의 다른 파일은 엔진을 직접 import 하지 않는다) ------------------
export const fits = E.fits;
export const rotate = E.rotate;
export const detectSpin = E.detectSpin;
export const applyLockRows = E.applyLockRows;
export const makeRules = E.makeRules;
export const generateQueue = E.generateQueue;
export const SPAWN = E.SPAWN;
export const SHAPES = E.SHAPES;
export const findPath = (rows, piece, move, rules) => E.findPath(rows, piece, move, rules);

// fumen 첫 페이지의 필드(op 놓기 전) -> 연습 시작 보드. X 는 가비지.
export function fumenStart(page) {
  const grid = new Uint8Array(W * H), rows = [], garb = [];
  page.colors.forEach((line, y) => {
    let m = 0, g = 0;
    for (let x = 0; x < W; x++) {
      const v = FUMEN_CODE[line[x]] || 0;
      if (v) { m |= 1 << x; if (v === 8) g |= 1 << x; if (y < H) grid[y * W + x] = v; }
    }
    rows.push(m); garb.push(g);
  });
  while (rows.length && rows[rows.length - 1] === 0) { rows.pop(); garb.pop(); }
  return { grid, rows, garb };
}
// fumen 페이지들의 op 를 순서대로 모은 가이드 배치 (spin 은 fumen 에 없으므로 'none')
export function guideFromPages(pages) {
  return pages.filter((pg) => pg.op).map((pg) => ({ piece: pg.op.piece, x: pg.op.x, y: pg.op.y, r: pg.op.r,
    cells: cellsOf(pg.op.piece, pg.op.x, pg.op.y, pg.op.r), spin: 'none' }));
}
// 초기 보드에서 가이드를 k 개 놓은 뒤의 rows (k=0..n). 라인 클리어로 행이 내려간 뒤에도 같은 좌표계로 이어진다.
export function guideStates(initRows, initGarb, guide, rules) {
  const states = [initRows.slice()];
  let rows = initRows.slice(), garb = initGarb.slice(), b2b = -1, combo = -1;
  for (const g of guide) {
    const [nr, ng, res] = E.applyLockRows(rows, garb, g.piece, [g.x, g.y, g.r], g.spin || 'none', b2b, combo, rules);
    rows = nr; garb = ng; b2b = res.b2b; combo = res.combo; states.push(rows.slice());
  }
  return states;
}

// 도해(diagram)형 fumen: op 없이 목표 모양만 그려진 페이지. 같은 색 칸을 그 피스 모양 타일로 분해해 가이드 배치를 만든다.
// X(회색)는 피스로 분해하지 않고 시작 보드의 가비지로 취급한다 (보수적 가정). 분해가 안 되면 ok=false.
export function diagramFromPage(page) {
  const byColor = {}, start = { grid: new Uint8Array(W * H), rows: [], garb: [] };
  page.colors.forEach((line, y) => {
    let m = 0;
    for (let x = 0; x < W; x++) {
      const ch = line[x];
      if (ch === 'X') { m |= 1 << x; start.grid[y * W + x] = CODE.G; } else if (ch !== '_' && FUMEN_CODE[ch]) (byColor[ch] = byColor[ch] || []).push([x, y]);
    }
    start.rows.push(m); start.garb.push(m);
  });
  while (start.rows.length && start.rows[start.rows.length - 1] === 0) { start.rows.pop(); start.garb.pop(); }
  const guide = [];
  for (const [piece, cs] of Object.entries(byColor)) {
    if (cs.length % 4) return { ok: false, reason: `${piece}: ${cs.length} cells` };
    const left = new Set(cs.map((c) => c.join())), seen = new Set(), tiles = [];
    for (let r = 0; r < 4; r++) { const k = JSON.stringify(sortCells(E.SHAPES[piece][r])); if (!seen.has(k)) { seen.add(k); tiles.push([r, E.SHAPES[piece][r]]); } }
    const sol = [];
    const solve = () => {
      if (!left.size) return true;
      let first = null;
      for (const k of left) { const [x, y] = k.split(',').map(Number); if (!first || y < first[1] || (y === first[1] && x < first[0])) first = [x, y]; }
      for (const [r, shape] of tiles) for (const [ox, oy] of shape) {
        const px = first[0] - ox, py = first[1] - oy, cells = shape.map(([dx, dy]) => [px + dx, py + dy]);
        if (!cells.every(([cx, cy]) => left.has(cx + ',' + cy))) continue;
        cells.forEach(([cx, cy]) => left.delete(cx + ',' + cy)); sol.push({ piece, x: px, y: py, r });
        if (solve()) return true;
        sol.pop(); cells.forEach(([cx, cy]) => left.add(cx + ',' + cy));
      }
      return false;
    };
    if (!solve()) return { ok: false, reason: `${piece}: no tiling` };
    for (const q of sol) guide.push({ ...q, cells: cellsOf(piece, q.x, q.y, q.r), spin: 'none' });
  }
  guide.sort((a, b) => Math.min(...a.cells.map((c) => c[1])) - Math.min(...b.cells.map((c) => c[1])) || a.x - b.x);
  return guide.length ? { ok: true, start, guide } : { ok: false, reason: 'empty' };
}

// 순서 무관 목표의 배치 가능 순서 탐색 (도해 좌표계, 라인 클리어는 무시): 각 단계에서 "받쳐 줄 칸이 있고(공중 아님) 입력 경로가 있는" 가이드만 놓는다.
// 못 찾으면 null (예산 초과 포함). 반환: 가이드 배열(놓을 순서). 힌트가 막다른 길로 가지 않게 하고, 연습 큐 순서를 정하는 데 쓴다.
export function solveOrder(rows, guide, rules, budget = 3000) {
  let nodes = 0;
  const reachableNow = (rs, g) => {
    if (!E.fits(rs, g.piece, g.x, g.y, g.r) || E.fits(rs, g.piece, g.x, g.y - 1, g.r)) return false;
    for (const spin of ['none', 'mini', 'full']) if (E.findPath(rs, g.piece, { x: g.x, y: g.y, r: g.r, spin }, rules)) return true;
    return false;
  };
  const put = (rs, g) => { const r = rs.slice(); for (const [x, y] of g.cells) { while (r.length <= y) r.push(0); r[y] |= 1 << x; } return r; };
  const dfs = (rs, left) => {
    if (!left.length) return [];
    if (++nodes > budget) return null;
    for (let i = 0; i < left.length; i++) {
      if (!reachableNow(rs, left[i])) continue;
      const rest = dfs(put(rs, left[i]), left.slice(0, i).concat(left.slice(i + 1)));
      if (rest) return [left[i], ...rest];
      if (nodes > budget) return null;
    }
    return null;
  };
  return dfs(rows, guide);
}
export const rowsWith = (rows, cells) => { const r = rows.slice(); for (const [x, y] of cells) { while (r.length <= y) r.push(0); r[y] |= 1 << x; } return r; };

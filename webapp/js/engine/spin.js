// Rotation with kicks + spin detection (twin of core/spin.py; derived from triangle.js, MIT (c) 2025 halp). Pose = [x, y, r].
import { KICKSETS, ROT_SHIFT } from './data.js';
import { fits, occupied } from './board.js';
import { makeRules } from './rules.js';

export function kickTests(kickset, piece, rFrom, rTo) {
  const ks = KICKSETS[kickset];
  return ks[piece === 'I' ? 'I' : 'main'][`${rFrom}${rTo}`];
}

// direction: 1=CW, -1=CCW, 2=180. Returns [[x,y,r], kickIndex] or null (kickIndex 0 = no kick, i+1 = i-th kick).
export function rotate(rows, piece, pose, direction, rules) {
  rules = rules || makeRules();
  const [x, y, r] = pose;
  const d = ((direction % 4) + 4) % 4;
  if (d === 0 || (d === 2 && !rules.allow180)) return null;
  const rt = (r + d) % 4;
  const [sx, sy] = ROT_SHIFT[piece][`${r}${rt}`];
  const bx = x + sx, by = y + sy;
  if (fits(rows, piece, bx, by, rt)) return [[bx, by, rt], 0];
  const tests = kickTests(rules.kickset, piece, r, rt);
  for (let i = 0; i < tests.length; i++) {
    const [dx, dy] = tests[i];
    if (fits(rows, piece, bx + dx, by + dy, rt)) return [[bx + dx, by + dy, rt], i + 1];
  }
  return null;
}

const T_MODES = ['all', 'all-mini', 'all-mini+', 'all+', 'T-spins', 'T-spins+'];
const CORNERS = [[-1, 1, [3, 0]], [1, 1, [0, 1]], [1, -1, [1, 2]], [-1, -1, [2, 3]]];
const SCORE = { none: 0, mini: 1, full: 2 };

function tSpin(rows, pose, fromR, kickIndex, rules) {
  const [x, y, r] = pose;
  if (fits(rows, 'T', x, y - 1, r)) return 'none';
  let corners = 0, front = 0;
  for (const [dx, dy, fr] of CORNERS) {
    if (occupied(rows, x + dx, y + dy)) { corners++; if (fr.includes(r)) front++; }
  }
  if (corners < 3) return 'none';
  let spin = front !== 2 ? 'mini' : 'full';
  if (kickIndex > 0) {
    const [kdx, kdy] = kickTests(rules.kickset, 'T', fromR, r)[kickIndex - 1];
    const k = `${fromR}${r}`;
    if ((['23', '03'].includes(k) && kdx === 1 && kdy === -2) || (['21', '01'].includes(k) && kdx === -1 && kdy === -2)) spin = 'full';
  }
  return spin;
}

function immobile(rows, piece, [x, y, r]) {
  return !(fits(rows, piece, x - 1, y, r) || fits(rows, piece, x + 1, y, r) || fits(rows, piece, x, y + 1, r) || fits(rows, piece, x, y - 1, r));
}
const maxSpin = (a, b) => (SCORE[b] >= SCORE[a] ? b : a);

// Call right after a rotation. rows = board before lock. Returns 'none' | 'mini' | 'full'.
export function detectSpin(rows, piece, pose, fromR, kickIndex, rules) {
  rules = rules || makeRules();
  const mode = rules.spin_mode;
  if (mode === 'none') return 'none';
  if (!['T-spins', 'T-spins+', 'all', 'all-mini', 'all+', 'all-mini+', 'mini-only'].includes(mode)) throw new Error(`unsupported spin_mode: ${mode}`);
  const isT = piece === 'T';
  const ts = isT && T_MODES.includes(mode) ? tSpin(rows, pose, fromR, kickIndex, rules) : null; // null == JS `false` in the reference
  const allspin = mode !== 'T-spins' ? immobile(rows, piece, pose) : false;
  const base = ts || 'none';
  switch (mode) {
    case 'T-spins': return base;
    case 'T-spins+': return maxSpin(base, allspin ? (isT ? 'mini' : 'none') : 'none');
    case 'all': return ts || (allspin ? 'full' : 'none');
    case 'all-mini': return ts || (allspin ? 'mini' : 'none');
    case 'all+': return maxSpin(base, allspin ? (isT ? 'mini' : 'full') : 'none');
    case 'all-mini+': return maxSpin(base, allspin ? 'mini' : 'none');
    default: return ts === 'full' ? 'mini' : maxSpin(base, allspin ? 'mini' : 'none'); // mini-only
  }
}

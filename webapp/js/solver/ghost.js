// Twin of solver/bot.py ghost_run (same queue on an empty board; garbage injected by piece_index).
import { addGarbageRows, columnHeights, holes } from '../engine/board.js';
import { applyLockRows } from '../engine/state.js';
import { Cancelled, search } from './beam.js';

// Generator: yields {i, n} after each piece so a worker can yield to its event loop (cancel messages); returns the result.
export function* ghostSteps(ctx, queue, garbageEvents, nPieces) {
  const byIdx = new Map();
  for (const g of garbageEvents || []) {
    if (!byIdx.has(g.piece_index)) byIdx.set(g.piece_index, []);
    byIdx.get(g.piece_index).push(g);
  }
  let rows = [], garb = [], hold = null, b2b = -1, combo = -1, q = 0;
  const out = [];
  let deadAt = null;
  for (let i = 0; i < nPieces; i++) {
    if (ctx.isCancelled()) throw new Cancelled();
    yield { i, n: nPieces };
    const res = search(ctx, rows, hold, b2b, combo, queue, q);
    if (!res.roots.length) { deadAt = i; break; }
    const mv = res.roots[0].move;
    const { piece, hold: hu } = mv;
    const [rows2, garb2, lr] = applyLockRows(rows, garb, piece, [mv.x, mv.y, mv.r], mv.spin, b2b, combo, ctx.rules);
    let nh = hold, nq = q + 1;
    if (hu) { if (hold === null) { nh = queue[q]; nq = q + 2; } else { nh = queue[q]; nq = q + 1; } }
    rows = rows2; garb = garb2; hold = nh; q = nq; b2b = lr.b2b; combo = lr.combo;
    let gin = 0, topped = false;
    for (const g of byIdx.get(i) || []) {
      const [r3, g3, top] = addGarbageRows(rows, garb, g.lines, g.hole_x);
      rows = r3; garb = g3; gin += g.lines; topped = topped || top;
    }
    out.push({ piece, x: mv.x, y: mv.y, r: mv.r, cells: lr.cells.map((c) => [c[0], c[1]]), hold: hu, spin: lr.spin,
      lines: lr.lines, attack: lr.attack, b2b: lr.b2b, combo: lr.combo, pc: lr.pc, heights: columnHeights(rows),
      holes: holes(rows), garbage_in: gin });
    if (topped) { deadAt = i + 1; break; }
  }
  return { placements: out, info: { dead_at: deadAt, pieces: out.length } };
}

export function ghostRun(ctx, queue, garbageEvents, nPieces, progress = null) {
  const it = ghostSteps(ctx, queue, garbageEvents, nPieces);
  for (let s = it.next(); ; s = it.next()) {
    if (s.done) return s.value;
    if (progress) progress(s.value.i / Math.max(nPieces, 1), 'bot');
  }
}

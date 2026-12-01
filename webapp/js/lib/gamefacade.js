// engine 호출을 한 곳에 모으는 어댑터.
// P1 목업 스텁: 규칙(킥/스핀/공격)은 구현하지 않는다. 스키마가 소비자에게 cells(절대 칸)를 신뢰하라고 정했으므로
// 스냅샷은 "cells 채우기 + 꽉 찬 행 제거 + garbage_events 주입 + 홀드/큐 소비"만으로 만든다 (기하 연산).
// engine JS API 동결(P1-c) 후 이 파일만 교체/보강한다.
import { W, H, CODE } from '../render/theme.js';

export function hashGrid(grid) { // FNV-1a 32bit, 테스트용 결정적 지문
  let h = 0x811c9dc5;
  for (let i = 0; i < grid.length; i++) { h ^= grid[i]; h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(16).padStart(8, '0');
}

function clearFull(grid) {
  let out = 0;
  for (let y = 0; y < H; y++) {
    let full = true;
    for (let x = 0; x < W; x++) if (!grid[y * W + x]) { full = false; break; }
    if (full) continue;
    if (out !== y) grid.copyWithin(out * W, y * W, y * W + W);
    out++;
  }
  grid.fill(0, out * W);
}

function addGarbage(grid, lines, holeX) {
  const n = Math.min(lines, H);
  grid.copyWithin(n * W, 0, (H - n) * W);
  for (let y = 0; y < n; y++) for (let x = 0; x < W; x++) grid[y * W + x] = x === holeX ? 0 : CODE.G;
}

// side: 'mine' | 'bot'. 반환: snaps[0..N] (snaps[p] = p개 배치 후, 다음 배치 직전 상태)
export function buildTimeline(doc, side) {
  const pls = doc[side] || [], queue = doc.queue || [];
  const gmap = new Map();
  for (const e of doc.garbage_events || []) gmap.set(e.piece_index, (gmap.get(e.piece_index) || []).concat([e]));
  const grid = new Uint8Array(W * H);
  let idx = 0, hold = null, attack = 0, lines = 0, mismatches = 0, last = null;
  const snaps = [];
  for (let p = 0; p <= pls.length; p++) {
    for (const e of gmap.get(p) || []) addGarbage(grid, e.lines, e.hole_x);
    snaps.push({
      grid: grid.slice(), hold, next: queue.slice(idx, idx + 5),
      stats: { pieces: p, attack, lines, b2b: last ? last.b2b : 0, combo: last ? last.combo : 0,
        holes: last && last.holes !== undefined ? last.holes : null, tMs: side === 'mine' && p > 0 && pls[p - 1].t !== undefined ? pls[p - 1].t : null },
    });
    if (p === pls.length) break;
    const pl = pls[p], cur = queue[idx];
    let expected;
    if (pl.hold) {
      if (hold === null) { hold = cur; idx++; expected = queue[idx]; idx++; }
      else { expected = hold; hold = cur; idx++; }
    } else { expected = cur; idx++; }
    if (expected !== pl.piece) mismatches++;
    for (const [x, y] of pl.cells) if (x >= 0 && x < W && y >= 0 && y < H) grid[y * W + x] = CODE[pl.piece];
    clearFull(grid);
    attack += pl.attack || 0; lines += pl.lines || 0; last = pl;
  }
  return { snaps, mismatches, length: pls.length };
}

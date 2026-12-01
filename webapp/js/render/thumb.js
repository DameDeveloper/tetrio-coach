// 빌드 카드 썸네일. 대표 페이지 = 쌓인 블록(op 포함)이 가장 많은 페이지(동률이면 뒤쪽) = "완성된 스택" 모양.
// 디코드 실패/빈 보드면 null -> 호출자는 중립 자리표시를 쓴다. 절대 throw 하지 않는다.
import { decodeFumenList, pageView } from '../lib/gamefacade.js';
import { W, VISIBLE, colors } from './theme.js';

const cache = new Map(); // id -> Uint8Array(W*VISIBLE) | null
export function thumbGrid(b) {
  try {
    const strs = ((b.fumen && b.fumen.pages) || []).filter((s) => typeof s === 'string' && s);
    let best = null, bestN = 0;
    for (const pg of decodeFumenList(strs)) {
      const g = pageView(pg, false).grid;
      let n = 0; for (let i = 0; i < W * VISIBLE; i++) if (g[i]) n++;
      if (n && n >= bestN) { best = g.slice(0, W * VISIBLE); bestN = n; }
    }
    return best;
  } catch (_) { return null; }
}
export function drawThumb(canvas, b, cell = 6) {
  if (!cache.has(b.id)) cache.set(b.id, thumbGrid(b));
  const g = cache.get(b.id), col = colors(), ctx = canvas.getContext('2d');
  canvas.width = W * cell; canvas.height = VISIBLE * cell;
  ctx.fillStyle = col.bg || '#000'; ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (!g) { ctx.strokeStyle = col.grid || col.border || '#888'; ctx.strokeRect(.5, .5, canvas.width - 1, canvas.height - 1); canvas.dataset.thumb = 'none'; return; }
  for (let y = 0; y < VISIBLE; y++) for (let x = 0; x < W; x++) {
    const v = g[y * W + x];
    if (v) { ctx.fillStyle = col.piece[v] || col.piece[8]; ctx.fillRect(x * cell, (VISIBLE - 1 - y) * cell, cell - 1, cell - 1); }
  }
  canvas.dataset.thumb = 'ok';
}

// Hold/Next 아이콘 패널 + 통계 목록 (표시 전용).
import { ICON, CODE, colors } from './theme.js';

function sizeCanvas(cv, w, h) {
  const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  const cw = Math.max(Math.floor(Math.max(r.width, 20) * dpr), 8);
  if (cv.width !== cw || cv.height !== Math.round(cw * h / w)) { cv.width = cw; cv.height = Math.round(cw * h / w); }
  return cv.getContext('2d', { alpha: false });
}
function icon(ctx, piece, ox, oy, cell, col) {
  ctx.fillStyle = col.piece[CODE[piece]];
  for (const [x, y] of ICON[piece]) ctx.fillRect(ox + x * cell + 1, oy + (1 - y) * cell + 1, cell - 2, cell - 2);
}
export function drawHold(cv, piece) {
  const col = colors(), ctx = sizeCanvas(cv, 4, 4), cell = cv.width / 4;
  ctx.fillStyle = col.bg; ctx.fillRect(0, 0, cv.width, cv.height);
  if (piece) icon(ctx, piece, 0, cell, cell, col);
}
export function drawNext(cv, pieces) {
  // 논리 격자 4 x 14: 피스 5개 x 슬롯 2.8칸 (CSS aspect-ratio 와 일치)
  const col = colors(), ctx = sizeCanvas(cv, 4, 14), cell = cv.width / 4;
  ctx.fillStyle = col.bg; ctx.fillRect(0, 0, cv.width, cv.height);
  pieces.slice(0, 5).forEach((p, i) => icon(ctx, p, 0, i * 2.8 * cell + 0.4 * cell, cell, col));
}
export function renderStats(el, rows) {
  el.replaceChildren(...rows.map(([k, v]) => {
    const d = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = k; dd.textContent = v; d.append(dt, dd); return d;
  }));
}

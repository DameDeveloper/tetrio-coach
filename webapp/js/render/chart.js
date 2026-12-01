// 평가값 그래프: 내 플레이/봇 선, 분기점 마커, 현재 위치 커서, 클릭 시 시킹.
import { colors } from './theme.js';

export class EvalChart {
  constructor(canvas, onSeek) {
    this.cv = canvas; this.onSeek = onSeek; this.data = null; this.pos = 0; this.pad = { l: 36, r: 10, t: 10, b: 18 };
    canvas.addEventListener('pointerdown', (e) => {
      if (!this.data) return;
      const r = canvas.getBoundingClientRect(), n = Math.max(this.data.n - 1, 1), p = this.pad;
      const fx = (e.clientX - r.left - p.l) / Math.max(r.width - p.l - p.r, 1);
      this.onSeek(Math.max(0, Math.min(this.data.n - 1, Math.round(fx * n))));
    });
  }
  // series: {mine:[v..], bot:[v..]}, divIdx: [index..]
  setData(series, divIdx) {
    const n = Math.max(series.mine.length, series.bot.length);
    const all = [...series.mine, ...series.bot];
    this.data = { ...series, divIdx, n, min: Math.min(...all, 0), max: Math.max(...all, 0.001) };
    if (this.data.min === this.data.max) this.data.max += 1;
    this.draw();
  }
  setPos(pos) { this.pos = pos; this.draw(); }
  draw() {
    const cv = this.cv, d = this.data, dpr = window.devicePixelRatio || 1, r = cv.getBoundingClientRect();
    const w = Math.max(Math.floor(r.width * dpr), 10), h = Math.max(Math.floor(r.height * dpr), 10);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const ctx = cv.getContext('2d'), col = colors(), s = dpr;
    ctx.clearRect(0, 0, w, h); if (!d) return;
    const L = this.pad.l * s, R = w - this.pad.r * s, T = this.pad.t * s, B = h - this.pad.b * s;
    const X = (i) => L + (R - L) * (d.n > 1 ? i / (d.n - 1) : 0.5), Y = (v) => B - (B - T) * (v - d.min) / (d.max - d.min);
    ctx.font = `${11 * s}px sans-serif`; ctx.fillStyle = col.muted; ctx.strokeStyle = col.border; ctx.lineWidth = 1;
    for (const v of [d.min, (d.min + d.max) / 2, d.max]) {
      ctx.beginPath(); ctx.moveTo(L, Y(v)); ctx.lineTo(R, Y(v)); ctx.stroke(); ctx.fillText(v.toFixed(1), 2 * s, Y(v) + 4 * s);
    }
    ctx.fillText('1', L, h - 4 * s); ctx.fillText(String(d.n), R - 14 * s, h - 4 * s);
    ctx.save(); ctx.strokeStyle = col.danger; ctx.setLineDash([3 * s, 3 * s]);
    for (const i of d.divIdx) { ctx.beginPath(); ctx.moveTo(X(i), T); ctx.lineTo(X(i), B); ctx.stroke(); }
    ctx.restore();
    for (const [arr, color] of [[d.mine, col.mine], [d.bot, col.bot]]) {
      ctx.strokeStyle = color; ctx.lineWidth = 2 * s; ctx.beginPath();
      arr.forEach((v, i) => (i ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v)))); ctx.stroke();
    }
    // pos = 'pos 개 배치된 상태' = 다음에 둘 피스의 인덱스. 분기점 마커(index)와 같은 x 에 커서가 놓인다
    const ci = Math.max(0, Math.min(d.n - 1, this.pos));
    ctx.strokeStyle = col.accent; ctx.lineWidth = 1.5 * s; ctx.beginPath(); ctx.moveTo(X(ci), T); ctx.lineTo(X(ci), B); ctx.stroke();
  }
}

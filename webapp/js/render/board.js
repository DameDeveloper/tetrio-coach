// BoardView: Canvas2D 보드 렌더러. 입력은 Uint8Array(W*H) 격자(y=0 바닥, 값 0 빈칸/1..7 피스/8 가비지)와
// cells 오버레이뿐이다 (스키마상 소비자는 placement.cells 를 신뢰).
import { W, VISIBLE, colors, paletteVersion } from './theme.js';

export class BoardView {
  // buffer: 매트릭스 위로 더 보여줄 행 수(스폰 위치). 격자 없이 그리고 경계선을 긋는다.
  constructor(canvas, { rows = VISIBLE, buffer = 0 } = {}) {
    this.canvas = canvas; this.matrix = rows; this.rows = rows + buffer; this.grid = null; this.dirty = true; this.ver = paletteVersion();
    this.layer = document.createElement('canvas');
    this.cell = 0; this.dpr = 1;
    this.resize();
  }
  resize() {
    const r = this.canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const cssW = Math.max(r.width, 50);
    this.cell = Math.max(4, Math.floor((cssW * dpr) / W));
    this.dpr = dpr;
    this.canvas.width = this.layer.width = this.cell * W;
    this.canvas.height = this.layer.height = this.cell * this.rows;
    this.ctx = this.canvas.getContext('2d', { alpha: false });
    this.lctx = this.layer.getContext('2d');
    this.dirty = true;
  }
  setGrid(grid) { if (grid !== this.grid) { this.grid = grid; this.dirty = true; } }
  _rect(ctx, x, y, color, inset = 1) {
    const c = this.cell, py = (this.rows - 1 - y) * c;
    ctx.fillStyle = color; ctx.fillRect(x * c + inset, py + inset, c - inset * 2, c - inset * 2);
  }
  _drawLayer() {
    const col = colors(), ctx = this.lctx, c = this.cell;
    ctx.fillStyle = col.bg; ctx.fillRect(0, 0, this.layer.width, this.layer.height);
    const top = (this.rows - this.matrix) * c; // 매트릭스 윗변의 픽셀 y
    ctx.strokeStyle = col.grid; ctx.lineWidth = 1; ctx.beginPath();
    for (let x = 1; x < W; x++) { ctx.moveTo(x * c + .5, top); ctx.lineTo(x * c + .5, this.layer.height); }
    for (let y = this.rows - this.matrix + 1; y < this.rows; y++) { ctx.moveTo(0, y * c + .5); ctx.lineTo(this.layer.width, y * c + .5); }
    ctx.stroke();
    if (top) { ctx.strokeStyle = col.edge; ctx.beginPath(); ctx.moveTo(0, top + .5); ctx.lineTo(this.layer.width, top + .5); ctx.stroke(); }
    if (this.grid) {
      for (let y = 0; y < this.rows; y++) for (let x = 0; x < W; x++) {
        const v = this.grid[y * W + x];
        if (v) this._rect(ctx, x, y, col.piece[v] || col.piece[8]);
      }
    }
    this.dirty = false;
  }
  // overlays: [{cells:[[x,y]...], color, dash, fill}]  (예: 다음 배치 윤곽, 봇 추천 위치, 고스트)
  draw(overlays = []) {
    if (this.ver !== paletteVersion()) { this.ver = paletteVersion(); this.dirty = true; }
    if (this.dirty) this._drawLayer();
    const ctx = this.ctx, c = this.cell;
    ctx.drawImage(this.layer, 0, 0);
    for (const o of overlays) {
      if (!o || !o.cells) continue;
      if (o.solid) { for (const [x, y] of o.cells) if (y >= 0 && y < this.rows) this._rect(ctx, x, y, colors().piece[o.solid]); continue; }
      ctx.save(); ctx.strokeStyle = o.color; ctx.lineWidth = Math.max(2, c / 8); ctx.setLineDash(o.dash ? [c / 4, c / 6] : []);
      ctx.fillStyle = o.color;
      for (const [x, y] of o.cells) {
        if (y < 0 || y >= this.rows) continue;
        const py = (this.rows - 1 - y) * c;
        if (o.fill) { ctx.globalAlpha = 0.28; ctx.fillRect(x * c, py, c, c); }
        ctx.globalAlpha = 1; ctx.strokeRect(x * c + 1.5, py + 1.5, c - 3, c - 3);
      }
      ctx.restore();
    }
  }
}

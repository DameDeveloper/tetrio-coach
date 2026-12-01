// 실시간 조작 층: DAS/ARR/SDF/중력/락 딜레이/홀드. core/_replay_frame.py(FrameSim)의 틱 구조를 JS 로 옮긴 근사 구현이다.
// 규칙 판정(충돌·킥·스핀·락·클리어·공격)은 전부 gamefacade(엔진)에 위임한다. TETR.IO 실제 값과의 일치는 미검증.
// 생략: 가비지 큐, 20G, IRS/IHS, safelock, DCD. 락 리셋은 피스 최저 칸 y 기준(원본은 박스 상단 기준 -> 근사).
import * as G from '../lib/gamefacade.js';

const minDy = (piece, r) => Math.min(...G.SHAPES[piece][r].map((c) => c[1]));

export class PlayGame {
  // o: {queue, qi, rows, garb, hold, handling{das,arr,sdf} (프레임 단위), rules, gravity, lockTime(프레임), lockResets, allowHold, onLock(rec,res)}
  constructor(o) {
    const hd = o.handling || {};
    this.h = { das: hd.das ?? 10, arr: hd.arr ?? 2, sdf: hd.sdf ?? 6 };
    // undefined 값이 기본값을 덮어쓰지 않도록 ?? 로 명시 (settings 에 gravity 가 없을 수 있다)
    this.cfg = { gravity: o.gravity ?? 0.02, lockTime: o.lockTime ?? 30, lockResets: o.lockResets ?? 15, allowHold: o.allowHold ?? true };
    this.rules = o.rules || G.makeRules();
    this.onLock = o.onLock || (() => {});
    this.queue = o.queue; this.qi = o.qi || 0;
    this.rows = (o.rows || []).slice(); this.garb = o.garb ? o.garb.slice() : this.rows.map(() => 0);
    this.hold = o.hold || null; this.holdLocked = false;
    this.b2b = -1; this.combo = -1; this.pieces = 0; this.frame = 0; this.subframe = 0;
    this.sh = { left: { dir: -1, held: false, das: 0, arr: 0 }, right: { dir: 1, held: false, das: 0, arr: 0 } };
    this.lastShift = 0; this.sd = false;
    this.locks = []; this.topout = false; this.finished = false; this.piece = null;
    this.initial = this.snapshot(); // 첫 스폰 전 상태 (되돌리기 스택의 바닥)
    this.spawn(this.next());
  }
  snapshot() { return { rows: this.rows.slice(), garb: this.garb.slice(), qi: this.qi, hold: this.hold, b2b: this.b2b, combo: this.combo, pieces: this.pieces }; }
  restore(s) {
    this.rows = s.rows.slice(); this.garb = s.garb.slice(); this.qi = s.qi; this.hold = s.hold; this.b2b = s.b2b; this.combo = s.combo;
    this.pieces = s.pieces; this.locks.length = s.pieces; this.topout = false; this.finished = false; this.holdLocked = false;
    this.subframe = 0; this.spawn(this.next());
  }
  next() { return this.qi >= this.queue.length ? null : this.queue[this.qi++]; }
  spawn(p, isHold = false) {
    if (p === null) { this.piece = null; this.finished = true; return; }
    const [x, y, r] = G.SPAWN[p];
    this.piece = { t: p, x, fy: y + 0.04, r, locking: 0, lockResets: 0, rotResets: 0, lowest: Infinity, spin: 'none', forceLock: false, fromHold: isHold };
    if (!isHold) this.holdLocked = false;
    if (!G.fits(this.rows, p, x, y, r)) this.topout = true;
  }
  y() { return Math.floor(this.piece.fy); }
  legal(y) { const p = this.piece; return G.fits(this.rows, p.t, p.x, y === undefined ? this.y() : y, p.r); }
  shouldLock() { return this.piece.lockResets >= this.cfg.lockResets; }
  internalFall(value) {
    const p = this.piece;
    let y1 = Math.round(1e6 * (p.fy - value)) / 1e6, y2 = p.fy - 1;
    if (y1 % 1 === 0) y1 -= 1e-6;
    if (y2 % 1 === 0) y2 += 2e-6;
    if (!G.fits(this.rows, p.t, p.x, Math.floor(y1), p.r) || !G.fits(this.rows, p.t, p.x, Math.floor(y2), p.r)) return false;
    const low = Math.floor(y1) + minDy(p.t, p.r);
    if (low < p.lowest) { p.lowest = low; p.lockResets = 0; p.rotResets = 0; }
    p.fy = y1; p.spin = 'none';
    return true;
  }
  internalShift() {
    const p = this.piece, d = this.lastShift;
    if (d && G.fits(this.rows, p.t, p.x + d, this.y(), p.r)) {
      p.x += d; p.spin = 'none';
      if (p.lockResets < 31) p.lockResets++;
      if (!this.shouldLock()) p.locking = 0;
      return true;
    }
    return false;
  }
  processShift(sh, delta) {
    const h = this.h;
    if (!sh.held || this.lastShift !== sh.dir || !this.piece) return;
    const arrDelta = Math.max(0, delta - Math.max(0, h.das - sh.das));
    sh.das = Math.min(sh.das + delta, h.das);
    if (sh.das < h.das) return;
    sh.arr += arrDelta;
    if (sh.arr < h.arr) return;
    const mult = h.arr === 0 ? 10 : Math.floor(sh.arr / h.arr);
    sh.arr -= h.arr * mult;
    for (let i = 0; i < mult && this.piece; i++) this.internalShift();
  }
  processAll(delta) { this.processShift(this.sh.left, delta); this.processShift(this.sh.right, delta); }
  fall(sub) {
    const p = this.piece; if (!p) return;
    const h = this.h;
    let fall = this.cfg.gravity * sub;
    if (this.sd) fall = h.sdf === 41 ? 400 * sub : Math.max(fall * h.sdf, 0.05 * h.sdf);
    if (this.shouldLock() && !this.legal(this.y() - 1)) { fall = 20; p.forceLock = true; }
    if (p.rotResets > this.cfg.lockResets + 15) fall += 0.5 * sub * (p.rotResets - (this.cfg.lockResets + 15));
    let df = fall;
    while (df > 0) {
      if (!this.internalFall(Math.min(1, df))) {
        p.locking += sub;
        if (p.locking > this.cfg.lockTime || p.forceLock || this.shouldLock()) this.lock(false);
        return;
      }
      df -= Math.min(1, df);
    }
  }
  advanceTo(sf) { if (sf <= this.subframe) return; const d = sf - this.subframe; this.processAll(d); this.fall(d); this.subframe = sf; }
  keydown(a, sf = 0) {
    this.advanceTo(sf);
    if (!this.piece || this.topout) return;
    if (a === 'left' || a === 'right') {
      const s = this.sh[a]; s.held = true; s.das = 0; s.arr = this.h.arr; this.lastShift = s.dir; this.internalShift();
    } else if (a === 'softDrop') this.sd = true;
    else if (a === 'cw') this.rotate(1); else if (a === 'ccw') this.rotate(-1); else if (a === 'r180') this.rotate(2);
    else if (a === 'hardDrop') { while (this.internalFall(1)); this.lock(true); }
    else if (a === 'hold') this.doHold();
  }
  keyup(a, sf = 0) {
    this.advanceTo(sf);
    if (a === 'left') { this.sh.left.held = false; this.sh.left.das = 0; if (this.sh.right.held) this.lastShift = 1; }
    else if (a === 'right') { this.sh.right.held = false; this.sh.right.das = 0; if (this.sh.left.held) this.lastShift = -1; }
    else if (a === 'softDrop') this.sd = false;
  }
  rotate(amount) {
    const p = this.piece, res = G.rotate(this.rows, p.t, [p.x, this.y(), p.r], amount, this.rules);
    if (!res) return;
    const [[nx, ny, nr], k] = res, fr = p.r, frac = p.fy - Math.floor(p.fy);
    p.fy = k === 0 ? ny + frac : ny + 0.9;
    p.x = nx; p.r = nr;
    if (p.lockResets < 31) p.lockResets++;
    if (p.rotResets < 63) p.rotResets++;
    p.spin = G.detectSpin(this.rows, p.t, [nx, ny, nr], fr, k, this.rules); // 마지막 동작이 회전일 때만 보존; 이동/하강이 'none' 으로 초기화
    if (!this.shouldLock()) p.locking = 0;
  }
  doHold() {
    if (this.holdLocked || !this.cfg.allowHold || !this.piece) return;
    const cur = this.piece.t;
    let nxt;
    if (this.hold !== null) { nxt = this.hold; this.hold = cur; } else { this.hold = cur; nxt = this.next(); }
    this.spawn(nxt, true); this.holdLocked = true;
  }
  lock(hard) {
    const p = this.piece, pose = [p.x, this.y(), p.r], pre = this.rows.slice();
    const [rows, garb, res] = G.applyLockRows(this.rows, this.garb, p.t, pose, p.spin, this.b2b, this.combo, this.rules);
    this.rows = rows; this.garb = garb; this.b2b = res.b2b; this.combo = res.combo; this.pieces++;
    const rec = { piece: p.t, x: pose[0], y: pose[1], r: pose[2], cells: res.cells.map((c) => [c[0], c[1]]), hold: p.fromHold, spin: res.spin,
      lines: res.lines, attack: res.attack, b2b: res.b2b, combo: res.combo, pc: res.pc, hard,
      frame: this.frame, t: Math.round(((this.frame + this.subframe) / 60) * 1000), preRows: pre };
    this.locks.push(rec);
    this.onLock(rec, res);
    this.spawn(this.next());
  }
  endFrame() { this.frame++; const d = 1 - this.subframe; this.subframe = 0; this.processAll(d); this.fall(d); }
}

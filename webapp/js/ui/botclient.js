// 브라우저 웹워커 봇 클라이언트: 서버가 알려준 대기 라운드마다 bot_input -> (hints, ghost 워커) -> bot_commit.
// 어떤 실패든 Error(.code)로 던지고, 호출 측(upload.js)이 서버 Python 분석으로 폴백할지 정한다.
import { getJSON, postJSON } from '../api.js';

const STALL_MS = 30000; // 워커가 이 시간 동안 아무 메시지도 안 보내면 멈춘 것으로 본다

export const workerSupported = () => typeof Worker !== 'undefined';

class Rpc {
  constructor() {
    this.w = new Worker(new URL('../workers/botworker.js', import.meta.url), { type: 'module' });
    this.nextId = 1; this.cur = null; this.dead = null;
    this.w.onmessage = (e) => this.on(e.data);
    this.w.onerror = (e) => this.fail(Object.assign(new Error('worker error: ' + (e.message || 'load failed')), { code: 'worker_error' }));
  }
  on(m) {
    const c = this.cur;
    if (!c) return;
    c.touch();
    if (m.type === 'progress') c.onProgress && c.onProgress(m.fraction);
    else if (m.type === 'result' || m.type === 'ready') c.resolve(m);
    else if (m.type === 'cancelled') c.reject(Object.assign(new Error('cancelled'), { code: 'cancelled' }));
    else if (m.type === 'error') c.reject(Object.assign(new Error(m.message), { code: 'worker_error' }));
  }
  fail(err) { this.dead = err; if (this.cur) this.cur.reject(err); }
  call(msg, onProgress) {
    if (this.dead) return Promise.reject(this.dead);
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      let timer = 0;
      const touch = () => { clearTimeout(timer); timer = setTimeout(() => reject(Object.assign(new Error('worker stalled'), { code: 'stalled' })), STALL_MS); };
      const done = (fn) => (v) => { clearTimeout(timer); this.cur = null; fn(v); };
      this.cur = { resolve: done(resolve), reject: done(reject), onProgress, touch };
      touch();
      this.w.postMessage({ ...msg, id });
    });
  }
  cancel() { this.w.postMessage({ type: 'cancel' }); }
  close() { this.w.terminate(); }
}

/**
 * @param {string[]} pending 서버가 대기 중이라고 알린 라운드 id 목록
 * @param {{onProgress:(frac:number)=>void, isCancelled:()=>boolean}} cb frac = 전체 라운드 기준 0~1
 */
export async function runBotRounds(pending, { onProgress = () => {}, isCancelled = () => false } = {}) {
  if (!workerSupported()) throw Object.assign(new Error('Worker unsupported'), { code: 'no_worker' });
  const rpc = new Rpc();
  const total = pending.length;
  try {
    for (let k = 0; k < total; k++) {
      if (isCancelled()) throw Object.assign(new Error('cancelled'), { code: 'cancelled' });
      const rid = pending[k];
      const part = (a, b) => (f) => onProgress((k + a + (b - a) * f) / total);
      const inp = await getJSON('/api/bot_input/' + encodeURIComponent(rid));
      await rpc.call({ type: 'init', weights: inp.weights, rules: inp.rules, profile: inp.profile });
      const t0 = performance.now();
      const hr = inp.hint_steps.length ? await rpc.call({ type: 'hints', steps: inp.hint_steps, queue: inp.queue }, part(0, 0.4)) : { result: { hints: [], nodes: 0, truncated: false } };
      const gr = await rpc.call({ type: 'ghost', queue: inp.queue, garbage: inp.garbage_events, pieces: inp.n_bot }, part(0.4, 0.95));
      const moves = gr.result.placements.map((p) => ({ piece: p.piece, x: p.x, y: p.y, r: p.r, hold: !!p.hold, spin: p.spin }));
      const body = { weights_sha256: inp.weights_sha256, hints: hr.result.hints, ghost: { moves, dead_at: gr.result.info.dead_at },
        nodes: gr.result.nodes || 0, truncated: !!gr.result.truncated, elapsed_ms: Math.round(performance.now() - t0) };
      try { await postJSON('/api/bot_commit/' + encodeURIComponent(rid), body); }
      catch (e) { throw Object.assign(e, { code: /rejected/.test(e.message) ? 'rejected' : 'commit_failed' }); }
      onProgress((k + 1) / total);
    }
  } finally { rpc.close(); }
}

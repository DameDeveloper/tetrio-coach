// Message protocol shared by the web worker and Node tests (DOM-free).
//  in : {type:'init', weights:<object>|weightsUrl, rules?, profile:<name|object>} | {type:'search', id, rows, hold, b2b, combo, queue, q, force?}
//       | {type:'ghost', id, queue, garbage, pieces} | {type:'cancel', id?}
//  out: {type:'ready'} | {type:'progress', id, fraction} | {type:'result', id, result, ms} | {type:'cancelled', id} | {type:'error', id, message}
import { makeRules } from '../engine/rules.js';
import { Context, PROFILES, Cancelled, search } from './beam.js';
import { ghostSteps } from './ghost.js';
import { loadWeights } from './weights.js';

// Python bot.hints와 같은 선택: best=첫 루트, mine=강제 루트, alts=강제가 아닌 상위 3개. 서버가 재검증/분기점 계산에 쓰는 최소 필드만 보낸다.
const nodeOf = (r) => ({ idx: r.idx, move: r.move, value: r.value, forced: r.forced, leaf: r.leaf, nrows: r.m[4], rf: r.rf });
export function hintOf(index, res) {
  const roots = res.roots;
  if (!roots.length) return { index, empty: true };
  return { index, nodes: res.nodes, best: nodeOf(roots[0]), mine: roots.find((r) => r.forced) ? nodeOf(roots.find((r) => r.forced)) : null,
    alts: roots.filter((r) => !r.forced).slice(0, 3).map(nodeOf) };
}

const tick = () => new Promise((r) => setTimeout(r, 0));

export function createService(post) {
  let ctx = null;
  let cancelled = new Set();
  let cancelAll = false;
  const make = (rules, weights, profile) => {
    const prof = typeof profile === 'string' ? PROFILES[profile] : profile;
    if (!prof) throw new Error('unknown profile');
    const c = new Context(makeRules(rules), weights, prof, () => cancelAll || cancelled.has(c.curId));
    return c;
  };
  return async function onMessage(msg) {
    const id = msg.id;
    try {
      switch (msg.type) {
        case 'init': {
          const w = typeof msg.weights === 'string' ? await loadWeights(msg.weights) : msg.weights;
          ctx = make(msg.rules, w, msg.profile ?? 'fast');
          post({ type: 'ready' });
          break;
        }
        case 'cancel':
          if (msg.id === undefined) cancelAll = true; else cancelled.add(msg.id);
          break;
        case 'search': {
          cancelAll = false; ctx.curId = id;
          const t = performance.now();
          const r = search(ctx, msg.rows, msg.hold ?? null, msg.b2b, msg.combo, msg.queue, msg.q, msg.force ?? null);
          post({ type: 'result', id, result: r, ms: performance.now() - t });
          break;
        }
        case 'hints': { // 사용자의 수마다 강제 루트 검색: {steps:[{index,rows,hold,b2b,combo,q,force}], queue}
          cancelAll = false; ctx.curId = id;
          const t = performance.now();
          const out = [];
          for (let i = 0; i < msg.steps.length; i++) {
            const st = msg.steps[i];
            post({ type: 'progress', id, fraction: i / Math.max(msg.steps.length, 1) });
            await tick();
            const res = search(ctx, st.rows, st.hold ?? null, st.b2b, st.combo, msg.queue, st.q, st.force);
            out.push(hintOf(st.index, res));
          }
          post({ type: 'result', id, result: { hints: out, nodes: ctx.nodes, truncated: ctx.truncated }, ms: performance.now() - t });
          break;
        }
        case 'ghost': {
          cancelAll = false; ctx.curId = id;
          const t = performance.now();
          const it = ghostSteps(ctx, msg.queue, msg.garbage || [], msg.pieces);
          let s;
          while (!(s = it.next()).done) {
            post({ type: 'progress', id, fraction: s.value.i / Math.max(s.value.n, 1) });
            await tick(); // lets a queued 'cancel' message run between pieces
          }
          post({ type: 'result', id, result: { ...s.value, nodes: ctx.nodes, truncated: ctx.truncated }, ms: performance.now() - t });
          break;
        }
        default: throw new Error('unknown message type ' + msg.type);
      }
    } catch (e) {
      if (e instanceof Cancelled) post({ type: 'cancelled', id });
      else post({ type: 'error', id, message: String(e && e.message || e) });
    }
  };
}

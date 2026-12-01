// 입력 큐: keydown/keyup 을 timeStamp 와 함께 쌓고 스텝마다 drain. e.repeat 는 무시, 포커스 이탈 시 모든 키를 뗀 것으로 처리.
export const GAME_ACTIONS = ['left', 'right', 'softDrop', 'hardDrop', 'cw', 'ccw', 'r180', 'hold'];

export function createInput(getKeys, { stamp = true } = {}) { // stamp=false: 이벤트 시각을 쓰지 않고 다음 스텝 sub=0 으로 처리 (결정론 testmode)
  const q = [], held = new Set();
  let map = new Map();
  const rebuild = () => { map = new Map(Object.entries(getKeys()).map(([a, code]) => [code, a])); };
  const typing = (el) => el && /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName);
  function onDown(e) {
    if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || typing(e.target)) return;
    const a = map.get(e.code); if (!a) return;
    e.preventDefault();
    if (held.has(a)) return;
    held.add(a); q.push({ a, down: true, ts: stamp ? e.timeStamp : undefined });
  }
  function onUp(e) {
    const a = map.get(e.code); if (!a) return;
    e.preventDefault();
    if (held.delete(a)) q.push({ a, down: false, ts: stamp ? e.timeStamp : undefined });
  }
  function releaseAll() { for (const a of held) q.push({ a, down: false, ts: performance.now() }); held.clear(); }
  const onVis = () => { if (document.hidden) releaseAll(); };
  return {
    attach() { rebuild(); document.addEventListener('keydown', onDown); document.addEventListener('keyup', onUp); window.addEventListener('blur', releaseAll); document.addEventListener('visibilitychange', onVis); },
    detach() { document.removeEventListener('keydown', onDown); document.removeEventListener('keyup', onUp); window.removeEventListener('blur', releaseAll); document.removeEventListener('visibilitychange', onVis); q.length = 0; held.clear(); },
    rebuild,
    // until: 이 시각(ms)까지의 이벤트만 반환 (ts 없는 주입 이벤트는 항상 포함). 반환 이벤트에 sub(0..1) 부여
    drain(winStart, stepMs) {
      const out = [];
      let i = 0;
      for (; i < q.length; i++) {
        const ev = q[i];
        if (ev.ts !== undefined && ev.ts > winStart + stepMs) break;
        out.push({ a: ev.a, down: ev.down, sub: ev.ts === undefined ? 0 : Math.min(0.999, Math.max(0, (ev.ts - winStart) / stepMs)) });
      }
      q.splice(0, i);
      return out;
    },
    inject(a, down) { if (down) { if (held.has(a)) return; held.add(a); } else if (!held.delete(a)) return; q.push({ a, down }); },
    held,
  };
}

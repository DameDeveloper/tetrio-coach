// ?testmode=1 전용 훅 (qa 계약). testmode 에서는 rAF 재생 루프를 돌리지 않고 __lab.step(ms) 로만 시간을 진행한다.
export const hooks = { view: null, route: '', ready: false, errors: [] };

export function installHooks(testmode) {
  const err = (m) => hooks.errors.push(String(m));
  window.addEventListener('error', (e) => err(e.message));
  window.addEventListener('unhandledrejection', (e) => err(e.reason && e.reason.message || e.reason));
  const ce = console.error;
  console.error = (...a) => { err(a.join(' ')); ce.apply(console, a); };
  if (!testmode) return;
  window.__lab = {
    get ready() { return hooks.ready; },
    get route() { return hooks.route; },
    get errors() { return hooks.errors.slice(); },
    getState: () => ({ ready: hooks.ready, route: hooks.route, errors: hooks.errors.slice(), view: hooks.view ? { name: hooks.view.name, ...hooks.view.getState() } : null }),
    step: (ms) => hooks.view && hooks.view.step && hooks.view.step(ms),
    setPos: (p) => hooks.view && hooks.view.setPos(p),
    play: () => hooks.view && hooks.view.play(),
    pause: () => hooks.view && hooks.view.pause(),
    setSpeed: (v) => hooks.view && hooks.view.setSpeed(v),
    call: (name, ...args) => hooks.view && hooks.view.api && hooks.view.api[name] && hooks.view.api[name](...args),
  };
}

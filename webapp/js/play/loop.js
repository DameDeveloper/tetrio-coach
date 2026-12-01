// 고정 타임스텝 루프: 60Hz 누산기, 프레임당 최대 5스텝. step(winStart): winStart = 이 스텝이 덮는 시간창의 시작(performance.now 기준 ms).
// testmode 에서는 rAF 를 쓰지 않고 advance(ms)/stepN(n) 으로만 진행 (결정론).
export const STEP_MS = 1000 / 60;
export const MAX_STEPS = 5;

export function createLoop({ step, render, testmode = false }) {
  let raf = 0, running = false, last = 0, acc = 0, vclock = 0;
  const perf = { stepMsAvg: 0, stepMsMax: 0, renderMsAvg: 0, steps: 0, dropped: 0 };
  const ema = (prev, v) => (prev ? prev * 0.95 + v * 0.05 : v);
  function runStep(winStart) {
    const t0 = performance.now();
    step(winStart);
    const dt = performance.now() - t0;
    perf.steps++; perf.stepMsAvg = ema(perf.stepMsAvg, dt); perf.stepMsMax = Math.max(perf.stepMsMax, dt);
  }
  function drawTimed() { const t0 = performance.now(); render(); perf.renderMsAvg = ema(perf.renderMsAvg, performance.now() - t0); }
  function frame(now) {
    if (!running) return;
    acc += Math.min(now - last, 100); last = now;
    const base = now - acc; // 아직 시뮬레이션하지 않은 첫 스텝의 시작 시각
    let n = 0;
    while (acc >= STEP_MS && n < MAX_STEPS) { runStep(base + n * STEP_MS); acc -= STEP_MS; n++; }
    if (acc >= STEP_MS) { perf.dropped += Math.floor(acc / STEP_MS); acc = 0; } // 따라잡기 포기 (탭 복귀/긴 정지)
    drawTimed();
    raf = requestAnimationFrame(frame);
  }
  return {
    perf,
    start() { if (testmode || running) return; running = true; last = performance.now(); acc = 0; raf = requestAnimationFrame(frame); },
    stop() { running = false; cancelAnimationFrame(raf); },
    // 결정론적 진행: 가상 시계에서 ms 만큼 (STEP_MS 단위로 쪼개 실행)
    advance(ms) { acc += ms; let n = 0; while (acc >= STEP_MS - 1e-9 && n < 100000) { runStep(vclock); vclock += STEP_MS; acc -= STEP_MS; n++; } drawTimed(); return n; },
    stepN(n) { for (let i = 0; i < n; i++) { runStep(vclock); vclock += STEP_MS; } drawTimed(); },
    draw: drawTimed,
  };
}

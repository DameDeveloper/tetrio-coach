// e2e 공용 헬퍼: playwright 로드, 서버(server_stub.py) 기동/정리, 체크 수집.
import { createRequire } from 'node:module';
import { spawn, spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(HERE, '..', '..');

export function loadPlaywright() {
  const cands = [process.env.PW_NODE_PATH, HERE + path.sep, ROOT + path.sep, '/opt/node-tools/'].filter(Boolean);
  for (const c of cands) {
    try { return createRequire((c.endsWith(path.sep) || c.endsWith('/') ? c : c + path.sep) + 'x.js')('playwright'); } catch { /* next */ }
  }
  throw new Error('playwright 를 찾지 못함: (cd tests/e2e && npm install && npx playwright install chromium) 또는 PW_NODE_PATH');
}

export const PY = process.env.PYTHON || (spawnSync('python3', ['-V']).status === 0 ? 'python3' : 'python');
const procs = [];
/** 서버를 띄우고 {url, lab_dir, base, token} 반환. args: ['--synth-builds'] 등 */
export function startServer(args = []) {
  const p = spawn(PY, [path.join(HERE, 'server_stub.py'), ...args], { stdio: ['pipe', 'pipe', 'inherit'] });
  procs.push(p);
  return new Promise((resolve, reject) => {
    let buf = '';
    p.stdout.on('data', (d) => {
      buf += d; const i = buf.indexOf('\n');
      if (i >= 0) { const j = JSON.parse(buf.slice(0, i)); const u = new URL(j.url); resolve({ ...j, base: u.origin, token: u.searchParams.get('t') }); }
    });
    p.on('exit', (c) => reject(new Error('server exited ' + c)));
    setTimeout(() => reject(new Error('server start timeout')), 15000);
  });
}
export function stopAll() { for (const p of procs) { try { p.stdin.end(); setTimeout(() => p.kill(), 1500).unref(); } catch { /* ignore */ } } }

export function collector() {
  const ok = [], bad = [];
  return { ok, bad, check: (name, cond, extra) => { (cond ? ok : bad).push(name + (cond ? '' : ' :: ' + JSON.stringify(extra))); },
    report() { for (const o of ok) console.log('ok   ', o); for (const b of bad) console.log('FAIL ', b); console.log(`\n${ok.length} ok, ${bad.length} failed`); return bad.length ? 1 : 0; } };
}

// Weights are shared with Python: solver/weights.json is the single source (never copy values into JS).
// Key order of weights.state / weights.reward matters (float summation order); JSON.parse keeps insertion order.
import { fastOk } from './evaluate.js';

export function parseWeights(text) {
  const w = JSON.parse(text);
  if (!w.state || !w.reward || typeof w.t_avail_factor !== 'number') throw new Error('weights.json: missing state/reward/t_avail_factor');
  if (!fastOk(w)) console.warn('weights.state key order differs from the fast path; using the slow (value()) path like Python');
  return w;
}

// Browser/worker: the server must expose solver/weights.json (P2 decides the URL).
export async function loadWeights(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error('weights fetch failed: ' + res.status);
  return parseWeights(await res.text());
}

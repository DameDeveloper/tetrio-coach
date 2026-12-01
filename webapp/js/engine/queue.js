// Park-Miller RNG + 7-bag (twin of core/queue.py). ref-match: triangle.js; replay verification pending.
const MOD = 2147483647;
const BAG = 'ZLOSIJT';

export class ParkMillerRNG {
  constructor(seed) {
    this.value = seed % MOD;
    if (this.value <= 0) this.value += MOD - 1;
  }
  next() { return (this.value = (16807 * this.value) % MOD); } // < 2^53, exact
  nextFloat() { return (this.next() - 1) / (MOD - 1); }
  shuffle(arr) {
    for (let i = arr.length - 1; i !== 0; i--) {
      const r = Math.floor(this.nextFloat() * (i + 1));
      [arr[i], arr[r]] = [arr[r], arr[i]];
    }
    return arr;
  }
}

export function generateQueue(seed, n, bagtype = '7-bag') {
  if (bagtype !== '7-bag' && bagtype !== '14-bag') throw new Error(`unsupported bagtype: ${bagtype}`);
  const rng = new ParkMillerRNG(seed);
  const q = [];
  while (q.length < n) q.push(...rng.shuffle([...BAG.repeat(bagtype === '14-bag' ? 2 : 1)]));
  return q.slice(0, n);
}

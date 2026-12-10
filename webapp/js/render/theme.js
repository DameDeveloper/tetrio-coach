// 렌더링 전용 상수. 형태는 화면 표시용 근사이며 규칙(SRS 오프셋)과 무관하다. 규칙은 engine 소유.
export const W = 10;
export const H = 40;          // 저장 행 수 (표시는 20행 + 여유)
export const VISIBLE = 20;
export const PIECES = ['I', 'O', 'T', 'S', 'Z', 'L', 'J'];
export const CODE = { I: 1, O: 2, T: 3, S: 4, Z: 5, L: 6, J: 7, G: 8 };
export const LETTER = ['', 'I', 'O', 'T', 'S', 'Z', 'L', 'J', 'G'];
// 아이콘용 스폰 모양: 4x2 격자 기준 (x, y-up)
export const ICON = {
  I: [[0, 0], [1, 0], [2, 0], [3, 0]], O: [[1, 0], [2, 0], [1, 1], [2, 1]],
  T: [[0, 0], [1, 0], [2, 0], [1, 1]], S: [[0, 0], [1, 0], [1, 1], [2, 1]],
  Z: [[0, 1], [1, 1], [1, 0], [2, 0]], L: [[0, 0], [1, 0], [2, 0], [2, 1]],
  J: [[0, 1], [0, 0], [1, 0], [2, 0]],
};
let cache = null, version = 0;
export const paletteVersion = () => version; // 보드 레이어 캐시가 팔레트 변경(OS 테마·색약)을 알아채게 한다
export function colors() {
  if (cache) return cache;
  const cs = getComputedStyle(document.documentElement);
  const g = (n) => cs.getPropertyValue(n).trim();
  cache = { piece: ['', ...PIECES.map((p) => g('--p-' + p)), g('--p-G')], bg: g('--board-bg'), grid: g('--board-grid'),
    edge: g('--board-edge'), text: g('--text'), muted: g('--muted'), mine: g('--mine'), bot: g('--bot'),
    accent: g('--accent'), danger: g('--danger'), panel: g('--panel'), border: g('--border') };
  return cache;
}
// 미노 한 칸: 칸을 꽉 채운 바탕색 + 위·왼쪽 밝은 테, 아래·오른쪽 어두운 테(입체감)
export function drawMino(ctx, px, py, s, color) {
  const b = Math.max(1, Math.round(s / 7));
  ctx.fillStyle = color; ctx.fillRect(px, py, s, s);
  ctx.fillStyle = 'rgba(255,255,255,.32)'; ctx.fillRect(px, py, s, b); ctx.fillRect(px, py + b, b, s - b);
  ctx.fillStyle = 'rgba(0,0,0,.3)'; ctx.fillRect(px + b, py + s - b, s - b, b); ctx.fillRect(px + s - b, py + b, b, s - 2 * b);
}
export function invalidateColors() { cache = null; version++; }
export function applyPalette(settings) {
  document.documentElement.dataset.palette = settings && settings.colorblind ? 'cb' : '';
  invalidateColors();
}

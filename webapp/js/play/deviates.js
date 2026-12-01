// 목표 이탈 판정 (JS 마스크 비교). rows[y] = 행 비트마스크(bit x = 열 x).
// states: guideStates() 결과 목록(가이드 세트마다 k=0..n 번째 가이드를 놓은 뒤의 rows; 라인 클리어 반영).
// 규칙: 현재 보드의 모든 칸이 어떤 가이드 상태의 칸 집합에 포함되면(부분집합) 경로 위, 아니면 이탈.
// 라인 클리어로 행이 내려간 뒤에도 같은 좌표계(가이드 상태 자체가 클리어를 반영)라 일관된다. 다른 순서로 놓아도 부분집합이면 통과.
export const subsetRows = (cur, sup) => cur.every((m, y) => (m & ~(sup[y] || 0)) === 0);
export const equalRows = (a, b) => { const n = Math.max(a.length, b.length); for (let y = 0; y < n; y++) if ((a[y] || 0) !== (b[y] || 0)) return false; return true; };
export const cellCount = (rows) => rows.reduce((s, m) => { let c = 0; for (; m; m &= m - 1) c++; return s + c; }, 0);

export function deviates(cur, stateSets) {
  return !stateSets.some((states) => states.some((s) => cellCount(s) >= cellCount(cur) && subsetRows(cur, s)));
}
// 현재 보드와 정확히 같은 가이드 상태의 인덱스 (세트별 첫 일치), 없으면 -1
export function exactIndex(cur, states) { return states.findIndex((s) => equalRows(cur, s)); }
export function isComplete(cur, stateSets) { return stateSets.some((states) => equalRows(cur, states[states.length - 1]) && states.length > 1); }

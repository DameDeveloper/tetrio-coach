// DOM 비의존: solver 발굴 빌드(solver/discovered_builds.json) 의 임시 이름 부여/분류. 일반 builds.json 과 섞지 않는다.
export const isDiscId = (id) => typeof id === 'string' && id.startsWith('disc-');
const FAMS = ['tsd', 'tst', 'pc', 'dt'];
// family 필드가 없으면 output.kind(TSD/TST/PC...) 에서 유도. 모르면 'other'
export function familyOf(b) {
  const s = String((b && b.family) || (b && b.output && b.output.kind) || '').toLowerCase();
  return FAMS.find((f) => s.includes(f)) || 'other';
}
// PC: 같은 색 이웃이 모호한 직사각형, DT: 회색 칸 -> 연습 가이드를 만들 수 없는 발굴 빌드
export const practiceUnsupported = (b) => !!b && isDiscId(b.id) && ['pc', 'dt'].includes(familyOf(b));
const covOf = (b) => { const c = b.coverage || {}; return c.computed ?? c.value ?? -1; };
// 커버리지 내림차순(동률은 id) 순서대로 가족별 번호를 매긴다 -> 같은 파일이면 항상 같은 이름. 원본은 바꾸지 않는다.
export function nameDiscovered(builds, prefix = '실험') {
  const seq = {};
  return [...(Array.isArray(builds) ? builds : [])].sort((a, b) => covOf(b) - covOf(a) || String(a.id).localeCompare(String(b.id))).map((b) => {
    const family = familyOf(b);
    seq[family] = (seq[family] || 0) + 1;
    return { ...b, family, name_ko: `${prefix} ${family === 'other' ? 'ETC' : family.toUpperCase()}-${String(seq[family]).padStart(2, '0')}`, status: 'unverified', experimental: true };
  });
}

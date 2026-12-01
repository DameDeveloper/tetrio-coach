// DOM 비의존: 빌드 정보 충족 여부. 목록 기본 표시 기준 (fumen 도해 + 난이도 + 공격/출력 정보가 모두 있어야 한다).
const nonEmpty = (v) => v != null && v !== '' && v !== false && !(Array.isArray(v) && !v.length) && !(typeof v === 'object' && !Array.isArray(v) && !Object.values(v).some(nonEmpty));
export const hasFumenPages = (b) => !!(b && b.fumen && Array.isArray(b.fumen.pages) && b.fumen.pages.some((s) => typeof s === 'string' && s));
// fumen.verified === false: 모양이 원본과 대조되지 않음 (필드 없음/true 는 경고 없음). 런타임에 읽는다.
export const isShapeUnverified = (b) => !!(b && b.fumen && b.fumen.verified === false);
export const hasOutput = (b) => !!(b && nonEmpty(b.output));
export const isComplete = (b) => hasFumenPages(b) && b.difficulty != null && b.difficulty !== '' && hasOutput(b);

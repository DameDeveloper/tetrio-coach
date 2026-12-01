// lab.* 문자열. Python str.format 과 같은 {name} 보간 규칙 (값에 리터럴 중괄호 금지).
let strings = {};
export async function loadStrings(getLocale, lang) {
  try { strings = (await getLocale(lang)).strings || {}; } catch (_) { strings = {}; }
  document.documentElement.lang = lang;
}
export function t(key, vars) {
  const s = strings[key];
  if (s === undefined) return key;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s;
}

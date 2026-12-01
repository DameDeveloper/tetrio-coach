// 서버 통신. 토큰은 URL ?t= 에서 읽어 메모리에만 보관한다 (임시 포트 -> origin 이 매번 바뀌므로 storage 미사용).
const params = new URLSearchParams(location.search);
export const token = params.get('t') || '';
export const testmode = params.get('testmode') === '1';
// testmode 에서도 실제 rAF 루프/키보드 타임스탬프를 쓰고 싶을 때 (&realtime=1): 연습 화면의 실시간 경로 점검용
export const realtime = params.get('realtime') === '1';

async function req(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { 'X-Lab-Token': token, ...(opts.headers || {}) }, cache: 'no-store' });
  if (!r.ok) {
    let msg = r.status + '';
    try { msg = (await r.json()).error || msg; } catch (_) { /* ignore */ }
    throw new Error(`${path}: ${msg}`);
  }
  return r.json();
}
export const getJSON = (p) => req(p);
export const postJSON = (p, obj) => req(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(obj) });
export const getLocale = (lang) => fetch('/api/locale?lang=' + encodeURIComponent(lang)).then((r) => r.json());
export async function convertVideo(blob, fmt) { // WebM -> gif|mp4 (서버에 ffmpeg 가 있을 때만)
  const r = await fetch('/api/convert?fmt=' + encodeURIComponent(fmt), { method: 'POST', headers: { 'X-Lab-Token': token, 'Content-Type': 'video/webm' }, body: blob, cache: 'no-store' });
  if (!r.ok) {
    let msg = r.status + '';
    try { msg = (await r.json()).error || msg; } catch (_) { /* ignore */ }
    throw new Error(msg);
  }
  return r.blob();
}
/** .ttrm 파일 하나를 원시 본문으로 업로드 (이름은 표시용 쿼리). 실패하면 서버 error 문자열로 Error. */
export async function uploadReplay(file) {
  const r = await fetch('/api/upload?name=' + encodeURIComponent(file.name), { method: 'POST', headers: { 'X-Lab-Token': token, 'Content-Type': 'application/octet-stream' }, body: file, cache: 'no-store' });
  let j = null;
  try { j = await r.json(); } catch (_) { /* ignore */ }
  if (!r.ok) throw new Error((j && j.error) || String(r.status));
  return j;
}

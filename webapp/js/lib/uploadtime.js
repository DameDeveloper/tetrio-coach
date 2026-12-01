// 업로드 분석 화면의 순수 헬퍼 (DOM/네트워크 없음 -> node:test 가능). 시간은 모두 "추정"이다.
export const MAX_UPLOAD_MB = 16;

/** 초 -> "m:ss" (60분 이상은 "h:mm:ss"). 음수/NaN 은 "0:00". */
export function fmtDuration(sec) {
  const s = Number.isFinite(sec) && sec > 0 ? Math.round(sec) : 0;
  const m = Math.floor(s / 60) % 60, h = Math.floor(s / 3600), ss = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}

/** 남은 시간(초). 진행률이 충분하면(>=5%) 경과/진행률로 외삽, 아니면 (사전 추정 - 경과). 모르면 null. */
export function remainingSeconds(elapsed, progress, est) {
  if (progress >= 1) return 0;
  if (progress >= 0.05 && elapsed > 0) return Math.max(0, elapsed * (1 - progress) / progress);
  return est > 0 ? Math.max(0, est - elapsed) : null;
}

/** 클라이언트 사전 검사. 통과하면 null, 아니면 오류 코드(lab.upload.err.<code>). */
export function precheck(file, maxMb = MAX_UPLOAD_MB) {
  if (!/\.ttrm$/i.test(file.name || '')) return 'not_ext';
  if (!(file.size > 0)) return 'empty';
  if (file.size > maxMb * 1024 * 1024) return 'too_large';
  return null;
}

/** 서버 오류 메시지 -> 오류 코드 */
export function errCode(msg) {
  const m = String(msg || '');
  for (const c of ['too_large', 'not_json', 'not_replay']) if (m.includes(c.replace('_', ' ')) || m.includes(c)) return c;
  return 'generic';
}

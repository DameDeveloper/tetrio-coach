// 최소 DOM 헬퍼 (textContent 만 사용 -> 데이터 문자열이 HTML 로 해석되지 않는다)
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}

// root.replaceChildren(null) 은 "null" 텍스트를 만든다 -> null/false 를 걸러서 교체
export const setChildren = (el, ...kids) => el.replaceChildren(...kids.flat().filter((c) => c != null && c !== false));

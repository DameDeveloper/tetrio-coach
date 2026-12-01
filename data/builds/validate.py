"""builds/1 스키마 검증기 (표준 라이브러리만 사용).

사용: python data/builds/validate.py [builds.json]   (오류가 있으면 종료코드 1)
API : validate(doc) -> list[str]  (빈 리스트면 통과)
"""
import json
import re
import sys
from pathlib import Path

CATEGORIES = {'opener', 'midgame', 'pc', 'combo', 'stacking', 'defense'}
DIFFICULTIES = {'easy', 'medium', 'hard', 'expert'}
STATUSES = {'verified', 'partial', 'unverified'}
COV_KINDS = {'published', 'computed', 'none'}
SRC_KINDS = {'wiki', 'tool', 'doc', 'video', 'legacy'}
STAGES = {'opening', 'mid', 'late', 'any'}
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]*$')
FUMEN_RE = re.compile(r'^[vd]\d{2,3}@\S+$')
PIECES = set('IOTSZLJ')
TEXT_KEYS = ('summary_ko', 'strengths_ko', 'weaknesses_ko', 'counters_ko')
MAX_TEXT = 400
REQUIRED = ('id', 'names', 'category', 'phase', 'fumen', 'requires', 'coverage', 'output', 'difficulty',
            'rating', 'followups', 'prereqs', 'tags', 'text', 'sources', 'status', 'legacy_ref')
LEGACY_KEYS = ('full_name', 'category', 'bag', 'attack', 'output_lines', 'requirement', 'coverage', 'tier', 'ref')


def _validate_build(b: dict, ids: set, err) -> None:
    i = b.get('id', '?')
    e = lambda m: err(f'[{i}] {m}')  # noqa: E731
    for k in REQUIRED:
        if k not in b:
            e(f'필수 필드 누락: {k}')
    if any(k not in b for k in REQUIRED):
        return
    if not isinstance(i, str) or not ID_RE.match(i):
        e('id 형식 위반 (소문자/숫자/하이픈)')
    if not (isinstance(b['names'], list) and b['names'] and all(isinstance(n, str) and n for n in b['names'])):
        e('names는 비어있지 않은 문자열 배열')
    if b['category'] not in CATEGORIES:
        e(f"category 위반: {b['category']}")
    ph = b['phase']
    if not isinstance(ph, dict) or ph.get('stage') not in STAGES or ph.get('bag') not in (None, 0, 1, 2, 3):
        e('phase{bag,stage} 위반')
    if b['difficulty'] is not None and b['difficulty'] not in DIFFICULTIES:
        e(f"difficulty 위반: {b['difficulty']}")
    if b['status'] not in STATUSES:
        e(f"status 위반: {b['status']}")
    legacy = b.get('legacy')
    if legacy is not None:
        miss = [k for k in LEGACY_KEYS if k not in legacy]
        if miss or not b['legacy_ref']:
            e(f'legacy 블록 불완전: {miss}')
        if b['status'] == 'verified' and not (b['fumen'].get('verified') and any(
                x.get('kind') != 'legacy' and 'fumen' in x.get('claims', []) for x in b['sources'] if isinstance(x, dict))):
            e('legacy 항목의 verified는 fumen.verified=true와 claims:["fumen"] 출처 교차확인이 필요(없으면 partial 이하)')

    # memorization
    m = b.get('memorization')
    if m is not None and (not isinstance(m, int) or isinstance(m, bool) or not 1 <= m <= 5 or not b.get('memorization_basis')):
        e('memorization은 1~5 정수 + memorization_basis 필요(없으면 null)')

    # fumen
    f = b['fumen']
    if not isinstance(f, dict) or not isinstance(f.get('pages'), list) or not isinstance(f.get('verified'), bool):
        e('fumen{pages[],verified,source} 형식 위반')
    else:
        for p in f['pages']:
            if not isinstance(p, str) or not FUMEN_RE.match(p):
                e('fumen page 형식 위반(v115@...)')
        if f['verified'] and not (f['pages'] and f.get('source')):
            e('fumen.verified=true는 pages와 source 필요')
    for v in b.get('variants') or []:
        if not isinstance(v, dict) or not v.get('id') or not v.get('name'):
            e('variants[] 항목은 id, name 필요')

    # requires / output
    rq = b['requires']
    if not isinstance(rq, dict):
        e('requires는 객체')
    else:
        pa = rq.get('pieces_any')
        if pa is not None:
            if not (isinstance(pa, list) and pa):
                e('requires.pieces_any는 비어있지 않은 배열 또는 null')
            else:
                for alt in pa:
                    ps = alt.get('pieces') if isinstance(alt, dict) else None
                    if not (isinstance(ps, list) and ps and all(p in PIECES for p in ps)):
                        e('requires.pieces_any 항목은 {pieces:[I O T S Z L J], order?}')
                        continue
                    for pair in alt.get('order') or []:
                        if not (isinstance(pair, list) and len(pair) == 2 and all(p in ps for p in pair)):
                            e('requires.order의 [a,b]는 같은 대안의 pieces 안에 있어야 한다')
        fn = rq.get('first_n')
        if fn is not None and not (isinstance(fn, int) and fn > 0):
            e('requires.first_n은 양의 정수 또는 null')
    o = b['output']
    if not isinstance(o, dict) or (o.get('attack_lines') is not None and not isinstance(o['attack_lines'], int)):
        e('output.attack_lines는 정수 또는 null')
    pc = o.get('pc_chance') if isinstance(o, dict) else None
    if pc is not None:
        v = pc.get('value') if isinstance(pc, dict) else None
        if not (isinstance(v, (int, float)) and 0 <= v <= 1 and pc.get('basis') and pc.get('source')):
            e('output.pc_chance는 {value 0~1, basis, source, verified} 또는 null')

    # coverage
    c = b['coverage']
    if not isinstance(c, dict) or c.get('kind') not in COV_KINDS or not isinstance(c.get('verified'), bool):
        e('coverage{value,kind,basis,source,verified} 위반')
    else:
        v = c.get('value')
        if v is not None:
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 1:
                e('coverage.value는 0~1')
            if c['kind'] == 'none':
                e('kind=none에는 value를 둘 수 없다(출처 불명 수치는 legacy.coverage 문자열로만 보관)')
            elif not (c.get('source') and c.get('basis')):
                e('coverage.value가 있으면 source와 basis 필수')
        elif c['kind'] != 'none':
            e('value가 null이면 kind=none')
        if c['verified'] and (c.get('value') is None or not c.get('source')):
            e('coverage.verified=true는 value와 source 필요')
        cc = c.get('computed')
        if cc is not None and (not isinstance(cc, (int, float)) or isinstance(cc, bool) or not 0 <= cc <= 1
                               or not isinstance(c.get('assumptions'), dict)):
            e('coverage.computed는 0~1(없으면 null)이고 assumptions 객체 필요')

    # execution / audience / conflicts (출처가 서술한 속성만; 모르면 null)
    ex = b.get('execution')
    if ex is not None and (not isinstance(ex, dict) or ex.get('soft_drop') not in (None, True, False)
                           or (ex.get('soft_drop') is not None and not ex.get('source'))):
        e('execution{soft_drop:bool|null, note, source}: 값이 있으면 source 필수')
    au = b.get('audience')
    if au is not None and (not isinstance(au, dict) or au.get('level') not in (None, 'beginner', 'advanced')
                           or (au.get('level') is not None and not au.get('source'))):
        e('audience{level:beginner|advanced|null, note, source}: 값이 있으면 source 필수')
    for w in b.get('warnings') or []:
        if not (isinstance(w, dict) and w.get('code') and w.get('text_ko') and len(w['text_ko']) <= MAX_TEXT and str(w.get('source', '')).startswith('http')):
            e('warnings[]는 {code, text_ko(400자 이하), source(URL)}')
        elif not any(sx.get('url', '').rstrip('/') == w['source'].rstrip('/') and 'warnings' in sx.get('claims', []) for sx in b['sources'] if isinstance(sx, dict)):
            e('warnings의 source는 sources[]에 claims:["warnings"]로 있어야 한다')
    for cf in b.get('conflicts') or []:
        cl = cf.get('claims') if isinstance(cf, dict) else None
        if not (isinstance(cl, list) and len(cl) >= 2 and cf.get('field') and all(isinstance(c, dict) and c.get('source') for c in cl)):
            e('conflicts[]는 {field, claims[2개 이상, 각 source 필수], note}')

    # rating
    r = b['rating']
    if not isinstance(r, dict) or r.get('source') != 'editorial' or (r.get('tier_hint') is not None and not isinstance(r['tier_hint'], list)):
        e('rating{tier_hint,source:"editorial"} 위반')

    # text
    t = b['text']
    if not isinstance(t, dict) or not t.get('summary_ko'):
        e('text.summary_ko 필요')
    else:
        for k in TEXT_KEYS:
            if t.get(k) is not None and (not isinstance(t[k], str) or len(t[k]) > MAX_TEXT):
                e(f'text.{k}는 {MAX_TEXT}자 이하 문자열')

    # tags / refs
    if not (isinstance(b['tags'], list) and all(isinstance(x, str) for x in b['tags'])):
        e('tags는 문자열 배열')
    for key in ('followups', 'prereqs'):
        for ref in b[key]:
            if ref not in ids:
                e(f'{key}가 존재하지 않는 id 참조: {ref}')
            if ref == i:
                e(f'{key}에 자기 자신')

    # sources
    if not isinstance(b['sources'], list):
        e('sources는 배열')
        return
    for s in b['sources']:
        if not (isinstance(s, dict) and isinstance(s.get('url'), str) and s['url'].startswith(('http://', 'https://'))
                and isinstance(s.get('claims'), list) and s.get('kind') in SRC_KINDS):
            e(f'sources 항목 위반: {s}')
    real = [s for s in b['sources'] if isinstance(s, dict) and s.get('kind') != 'legacy']
    if legacy is None and not real:
        e('출처 없는 항목 금지(legacy 제외)')
    if b['status'] in ('verified', 'partial') and not any(s.get('claims') for s in real):
        e('verified/partial은 claims가 있는 출처가 필요')
    if b['status'] == 'verified' and not (f.get('pages') and f.get('verified')):
        e('status=verified는 fumen.pages와 fumen.verified=true 필요')


def _check_cycles(builds: list, err) -> None:
    graph = {b['id']: list(b.get('prereqs') or []) for b in builds if isinstance(b, dict) and 'id' in b}
    state = {}

    def visit(n, path):
        if state.get(n) == 2:
            return
        if state.get(n) == 1:
            err(f'prereqs 순환: {" -> ".join(path + [n])}')
            return
        state[n] = 1
        for m in graph.get(n, []):
            if m in graph:
                visit(m, path + [n])
        state[n] = 2

    for n in graph:
        visit(n, [])


def validate(doc: dict) -> list:
    errors: list = []
    err = errors.append
    if not isinstance(doc, dict) or doc.get('schema') != 'builds/1':
        return ['schema는 "builds/1"이어야 한다']
    builds = doc.get('builds')
    if not isinstance(builds, list) or not builds:
        return ['builds[]가 비어 있음']
    ids = [b.get('id') for b in builds if isinstance(b, dict)]
    dup = {x for x in ids if ids.count(x) > 1}
    if dup:
        err(f'id 중복: {sorted(dup)}')
    idset = set(ids)
    for b in builds:
        if not isinstance(b, dict):
            err('builds[] 항목이 객체가 아님')
            continue
        _validate_build(b, idset, err)
    _check_cycles(builds, err)

    # 기존 TIER_RECOMMENDATIONS는 legacy 이름으로 해석되어야 한다
    legacy_names = {b.get('legacy_ref') for b in builds if isinstance(b, dict) and b.get('legacy')}
    for tier, names in (doc.get('tier_recommendations') or {}).items():
        for n in names:
            if n not in legacy_names:
                err(f'tier_recommendations[{tier}]의 알 수 없는 이름: {n}')
    for cnd in doc.get('candidates') or []:
        if not (isinstance(cnd, dict) and cnd.get('name') and cnd.get('status') in ('candidate', 'no-source')):
            err(f'candidates 항목 위반: {cnd}')
    return errors


def main(argv: list) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path(__file__).with_name('builds.json')
    errors = validate(json.loads(path.read_text(encoding='utf-8')))
    for m in errors:
        print('ERROR', m)
    print(f'{path}: {"OK" if not errors else str(len(errors)) + " error(s)"}')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

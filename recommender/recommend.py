"""빌드 추천 엔진 (recommendation/1). 결정적이며 근거 문장은 템플릿 + 실제 값 슬롯으로만 만든다.

입력: agg(compute_aggregates_v2 결과), 설문(survey), 큐 커버리지(queue_coverage={build_id: 0~1}).
약점 신호는 규칙 기반(training.evaluator.evaluate_profile)이 기본이고, use_ml=True일 때만 ML을 추가한다.
"""
import json
import re
from pathlib import Path

from training.evaluator import BENCHMARKS, build_profile_from_agg, evaluate_profile
from training.build_patterns import load_builds_v1
from training.feedback_generator import estimate_tier

_CFG = json.loads(Path(__file__).with_name('weights.json').read_text(encoding='utf-8'))
_W = _CFG['weights']

# 약점 category -> (표시명, 근거 필드, 값 getter, severity별 임계 getter, 임계 의미)
_bm = BENCHMARKS
_METRIC = {
    'speed': ('평균 PPS', 'avg_pps', lambda p, a: p.avg_pps,
              lambda s: _bm['pps']['beginner' if s == 'critical' else 'intermediate']),
    'attack': ('평균 APM', 'avg_apm', lambda p, a: p.avg_apm,
               lambda s: _bm['apm']['beginner' if s == 'critical' else 'intermediate']),
    'tspin': ('T-Spin 비율(%)', 'tspin_rate', lambda p, a: p.tspin_rate,
              lambda s: _bm['tspin_rate']['beginner' if s == 'major' else 'intermediate']),
    'finesse': ('Finesse Fault 비율(%)', 'finesse_fault_rate', lambda p, a: p.finesse_fault_rate,
                lambda s: _bm['fault_rate']['critical' if s == 'critical' else 'poor']),
    'defense': ('어택/수신 비율', 'pressure_ratio',
                lambda p, a: round(p.avg_garbage_sent / max(p.avg_garbage_recv, 1), 2), lambda s: 0.7),
    'build': ('TSD 사용 횟수', 'total_tspin_double', lambda p, a: p.tspin_doubles, lambda s: None),
    'overall': ('라운드 승률(%)', 'round_win_rate', lambda p, a: p.win_rate, lambda s: 40),
}
_AGG_KEY = {'pressure_ratio': None}  # 파생 필드


def fmt(x) -> str:
    return f'{round(float(x), 2):g}'


T = {
    'WEAK_ATTRS': '{label} {value}{thr} → 이 빌드는 출처 확인 속성({attrs})을 가져 해당 약점 보완 대상입니다.',
    'WEAK_SOFT': '{label} {value}{thr} → 출처가 이 빌드의 소프트드롭 {sd}을(를) 서술합니다.',
    'WEAK_CAT': '{label} {value}{thr} → 이 빌드는 수비 분류입니다.',
    'QUEUE': '내 리플레이 큐에서 이 빌드를 만들 수 있었던 비율이 {value}%입니다.',
    'QUEUE_N': '내 최근 {n}판 중 {value}% 가능 ({k}판).',
    'PREF': '선호 속성({attrs})과 일치합니다.',
    'GOAL_ATTRS': '목표({goal})와 연관된 속성({attrs})을 가집니다.',
    'GOAL_PC': '목표(pc): 출처가 적은 PC 확률이 {value}%입니다.',
    'GOAL_PC_ATTR': '목표(pc): 출력에 PC가 포함됩니다(확률 수치는 출처에 없음).',
    'GOAL_COV': '목표(consistency): 출처가 적은 구성 가능률이 {value}%입니다.',
    'GOAL_COV_COMPUTED': '목표(consistency): solver 계산 커버리지(그려진 배치 한 가지+거울, 하한)가 {value}%입니다.',
    'AUDIENCE': '추정 티어 {tier}에서 출처의 대상 서술({level})에 맞습니다.',
}
C = {
    'STATUS': '출처 확인 수준이 {status}입니다(unverified면 출처 불명, partial이면 fumen/수치 일부 미확인).',
    'CONFLICT': '출처 간 상충 항목: {fields}.',
    'MISSING': '{what} 정보가 없어 해당 가중치를 제외하고 재정규화했습니다.',
    'WARNING': '출처 경고: {text}',
    'MISSING_WEAK': '약점 {cats}에 대한 이 빌드의 출처 정보가 없어 해당 약점은 제외하고 가중을 낮췄습니다.',
    'MEMORIZATION': '암기량 {m}이 설문 상한 {limit}을 넘습니다.',
    'MEMORIZATION_UNKNOWN': '암기량 정보가 없습니다.',
    'AUDIENCE_HARD': '출처가 이 빌드를 초보자에게 어렵다고 서술하는데 추정 티어가 {tier}입니다.',
    'QUEUE_MISSING': '큐 커버리지 데이터에 이 빌드가 없어 큐 가중치를 제외했습니다.',
}
LABEL = {'weakness_fit': '약점 보완', 'queue_fit': '큐 커버리지', 'pref_fit': '선호', 'goal_fit': '목표', 'audience_fit': '대상 수준'}
def _tags(ts) -> str:
    return ', '.join(sorted(ts))


_TOKEN = re.compile(r'[A-Za-z0-9\-]+')


def _token_attrs(tok: str) -> set:
    a = set()
    for w in _TOKEN.findall(str(tok)):
        w = w.upper()
        if w in ('TSD', 'TST'):
            a.update({'tspin', w.lower()})
        elif w in ('TSS', 'TSM', 'C-SPIN', 'STSD', 'AIR-TSD'):
            a.add('tspin')
            if w == 'AIR-TSD':
                a.add('tsd')
        elif w == 'TD':
            a.update({'tspin', 'tsd', 'tst'})
        elif w == 'PC':
            a.add('pc')
        elif w == 'TETRIS':
            a.add('quad')
        elif w == 'COMBO':
            a.add('combo')
    return a


def event_count(b: dict, wanted) -> int:
    """output.sequence 토큰 중 wanted 속성을 가진 공격 이벤트 수."""
    return sum(1 for tok in (b.get('output') or {}).get('sequence') or [] if _token_attrs(tok) & set(wanted))


def derive_attrs(b: dict) -> set:
    """출처가 확인한 구조화 필드(output.sequence/pc, category, requires.hold_needed)에서만 속성을 만든다. 편집 태그(tags)는 쓰지 않는다."""
    a, o = set(), b.get('output') or {}
    for tok in o.get('sequence') or []:
        a |= _token_attrs(tok)
    if o.get('pc'):
        a.add('pc')
    cat = b.get('category')
    if cat == 'combo':
        a.add('combo')
    if cat in ('defense', 'stacking'):
        a.add(cat)
    if (b.get('requires') or {}).get('hold_needed') is True:
        a.add('hold_needed')
    return a


def _attrs_known(b: dict) -> bool:
    return bool((b.get('output') or {}).get('sequence')) or b.get('category') in ('combo', 'defense', 'stacking') or bool((b.get('output') or {}).get('pc'))


def _weakness_weights(profile, agg, use_ml):
    """category -> (weight, evidence). 규칙 기반 evaluate_profile이 기본 신호."""
    out = {}
    for r in evaluate_profile(profile):
        m = _METRIC.get(r.category)
        if not m or r.category in out:
            continue
        label, field, getter, thr = m
        out[r.category] = (r.priority / 100.0, {'field': field, 'value': getter(profile, agg), 'threshold': thr(r.severity), 'label': label})
    ml = None
    if use_ml:
        try:
            from training.ml_model import predict_weakness
            ml = predict_weakness(agg)
            for cat, prob in ml.get('top3', []):
                if cat in out:  # 근거 수치가 있는 약점만 가중
                    out[cat] = (max(out[cat][0], float(prob)), out[cat][1])
        except Exception:
            ml = None
    return out, ml


def recommend(agg: dict, survey: dict | None = None, queue_coverage: dict | None = None,
              builds_doc: dict | None = None, top_n: int = 5, username: str = '', use_ml: bool = False,
              queue_meta: dict | None = None) -> dict:
    """근거 없는 편집 태그(tags/tier_hint/tier_recommendations)는 점수에 쓰지 않는다. 값이 null인 성분은 그 빌드에서 제외하고
    가중치를 재정규화하며 caveat에 적는다. 데이터 충족률(data_coverage)이 낮으면 점수를 감쇠한다."""
    survey = survey or {}
    doc = builds_doc or load_builds_v1()
    builds = list(doc['builds'])
    profile = build_profile_from_agg(agg, username)
    tier = estimate_tier(profile)
    novice = tier in _CFG['novice_tiers']
    weak, ml = _weakness_weights(profile, agg, use_ml)
    rules = _CFG['weakness_rules']
    top_cats = sorted((c for c in weak if rules.get(c, {}).get('kind', 'none') != 'none'), key=lambda c: (-weak[c][0], c))[:_CFG['top_weaknesses']]
    prefs, avoid = set(survey.get('prefs') or []), set(survey.get('avoid') or [])
    goal = survey.get('goal')
    grule = _CFG['goal_rules'].get(goal) if goal else None
    if grule and grule['kind'] == 'none':
        grule = None
    mem_max = survey.get('memorization_max')

    active = {'weakness_fit': bool(top_cats), 'queue_fit': queue_coverage is not None, 'pref_fit': bool(prefs),
              'goal_fit': grule is not None, 'audience_fit': True}
    wtot = sum(_W[k] for k, on in active.items() if on)

    items = []
    for b in builds:
        attrs = derive_attrs(b)
        if attrs & avoid or (survey.get('hold_ok') is False and 'hold_needed' in attrs):
            continue
        reasons, caveats = [], []
        comp = {}  # 성분 -> 0..1 (None이면 정보 없음)

        # 약점 보완: 약점 category별 hit(1/0/None)을 가중 평균, None은 제외
        num = den = 0.0
        unknown_cats = []
        for c in top_cats:
            w, ev = weak[c]
            rule = rules[c]
            if rule['kind'] == 'soft_drop':
                sd = (b.get('execution') or {}).get('soft_drop')
                hit = None if sd is None else (1 if sd is False else 0)
                bf, bv = 'execution.soft_drop', sd
            elif rule['kind'] == 'attrs':
                hit = min(1.0, event_count(b, rule['attrs']) / _CFG['attack_event_cap']) if _attrs_known(b) else None
                bf, bv = 'output.sequence', sorted(attrs & set(rule['attrs']))
            else:
                hit, bf, bv = (1 if b.get('category') == rule['category'] else 0), 'category', b.get('category')
            if hit is None:
                unknown_cats.append(c)
                continue
            num += w * hit
            den += w
            if hit:  # 부분 일치(hit<1)도 근거로 제시
                thr = '' if ev['threshold'] is None else f" (기준 {fmt(ev['threshold'])})"
                base = {'label': ev['label'], 'value': fmt(ev['value']), 'thr': thr}
                if rule['kind'] == 'soft_drop':
                    code, txt = 'WEAK_' + c.upper(), T['WEAK_SOFT'].format(sd='불필요', **base)
                elif rule['kind'] == 'attrs':
                    code, txt = 'WEAK_' + c.upper(), T['WEAK_ATTRS'].format(attrs=_tags(bv), **base)
                else:
                    code, txt = 'WEAK_' + c.upper(), T['WEAK_CAT'].format(**base)
                reasons.append({'code': code, 'text': txt, 'evidence': {'field': ev['field'], 'value': ev['value'], 'threshold': ev['threshold'], 'build_field': bf, 'build_value': bv}})
        comp['weakness_fit'] = (num / den) if den else None
        wfrac = den / sum(weak[c][0] for c in top_cats) if top_cats else 0.0  # 약점 중 이 빌드에 데이터가 있는 비율
        if unknown_cats and den:
            caveats.append(C['MISSING_WEAK'].format(cats=', '.join(sorted(unknown_cats))))

        if active['queue_fit']:
            q = queue_coverage.get(b['id'])
            comp['queue_fit'] = q
            if q is not None:
                v = round(q * 100, 1)
                ev = {'field': 'queue_coverage', 'value': v, 'threshold': None}
                txt = T['QUEUE'].format(value=fmt(v))
                nq, kq = (queue_meta or {}).get('n'), ((queue_meta or {}).get('counts') or {}).get(b['id'])
                if nq and kq is not None:  # N판 중 k판: 근거에 판 수를 남긴다
                    ev.update(n_queues=nq, n_possible=kq)
                    txt = T['QUEUE_N'].format(n=nq, value=fmt(v), k=kq)
                reasons.append({'code': 'QUEUE', 'text': txt, 'evidence': ev})
            else:
                caveats.append(C['QUEUE_MISSING'])

        if active['pref_fit']:
            ov = attrs & prefs
            comp['pref_fit'] = len(ov) / len(prefs) if attrs or _attrs_known(b) else None
            if ov:
                reasons.append({'code': 'PREF', 'text': T['PREF'].format(attrs=_tags(ov)), 'evidence': {'field': 'survey.prefs', 'value': sorted(ov), 'threshold': None}})

        if active['goal_fit']:
            gv = None
            if grule['kind'] == 'attrs':
                ov = attrs & set(grule['attrs'])
                gv = (1.0 if ov else 0.0) if _attrs_known(b) else None
                if ov:
                    reasons.append({'code': 'GOAL', 'text': T['GOAL_ATTRS'].format(goal=goal, attrs=_tags(ov)), 'evidence': {'field': 'survey.goal', 'value': goal, 'threshold': None}})
            elif grule['kind'] == 'pc':
                pc = (b.get('output') or {}).get('pc_chance')
                if pc and pc.get('value') is not None:
                    gv = pc['value']
                    v = round(gv * 100, 2)
                    reasons.append({'code': 'GOAL', 'text': T['GOAL_PC'].format(value=fmt(v)), 'evidence': {'field': 'output.pc_chance', 'value': v, 'threshold': None}})
                elif (b.get('output') or {}).get('pc'):
                    gv = 0.5  # 확률 수치가 없으면 중립값, 근거 문장에 수치 없음을 명시
                    reasons.append({'code': 'GOAL', 'text': T['GOAL_PC_ATTR'], 'evidence': {'field': 'output.pc', 'value': True, 'threshold': None}})
                elif _attrs_known(b):
                    gv = 0.0
            elif grule['kind'] == 'coverage':
                cov = b.get('coverage') or {}
                cv, cfield = cov.get('value'), 'coverage.value'
                if cv is None and cov.get('computed') is not None:  # 출처 수치가 없을 때만 solver 계산값(하한)을 쓴다. 합치지 않는다
                    cv, cfield = cov['computed'], 'coverage.computed'
                if cv is not None:
                    gv = cv
                    v = round(cv * 100, 2)
                    txt = T['GOAL_COV'] if cfield == 'coverage.value' else T['GOAL_COV_COMPUTED']
                    reasons.append({'code': 'GOAL', 'text': txt.format(value=fmt(v)), 'evidence': {'field': cfield, 'value': v, 'threshold': None}})
            comp['goal_fit'] = gv

        lvl = (b.get('audience') or {}).get('level')
        if lvl:
            comp['audience_fit'] = _CFG['audience_score'][lvl]['novice' if novice else 'other']
            if comp['audience_fit'] <= 0.0:
                caveats.append(C['AUDIENCE_HARD'].format(tier=tier))
            if comp['audience_fit'] >= 1.0:
                reasons.append({'code': 'AUDIENCE', 'text': T['AUDIENCE'].format(tier=tier, level=lvl),
                                'evidence': {'field': 'est_tier', 'value': tier, 'threshold': None, 'build_field': 'audience.level', 'build_value': lvl}})
        else:
            comp['audience_fit'] = None

        present = [k for k, on in active.items() if on and comp.get(k) is not None]
        if not present:
            continue
        miss = [LABEL[k] for k, on in active.items() if on and comp.get(k) is None and k != 'queue_fit']
        if miss:
            caveats.append(C['MISSING'].format(what=', '.join(miss)))
        eff = {k: _W[k] * (wfrac if k == 'weakness_fit' else 1.0) for k in present}  # 약점 데이터가 일부만 있으면 그 성분의 비중을 낮춘다
        pw = sum(eff.values())
        score = sum(eff[k] * comp[k] for k in present) / pw
        dc = pw / wtot
        score *= _CFG['data_coverage_floor'] + (1 - _CFG['data_coverage_floor']) * dc
        score *= _CFG['status_factor'][b['status']]

        m = b.get('memorization')
        if m is None:
            caveats.append(C['MEMORIZATION_UNKNOWN'])
        elif mem_max is not None and m > mem_max:
            score -= _CFG['penalties']['memorization_per_step'] * (m - mem_max)
            caveats.append(C['MEMORIZATION'].format(m=m, limit=mem_max))
        for wn in b.get('warnings') or []:
            caveats.append(C['WARNING'].format(text=wn['text_ko']))
            if novice:  # 출처가 초보자에게 비권장한다고 경고한 빌드는 초보 티어에서 감점
                score *= _CFG['novice_warning_factor'].get(wn['code'], 1.0)
        if b.get('conflicts'):
            caveats.append(C['CONFLICT'].format(fields=', '.join(sorted({c['field'] for c in b['conflicts']}))))
        if b['status'] != 'verified':
            caveats.append(C['STATUS'].format(status=b['status']))

        if reasons:
            items.append({'build_id': b['id'], 'score': round(score, 4), 'data_coverage': round(dc, 3), 'warnings': sorted(w['code'] for w in b.get('warnings') or []), 'reasons': reasons, 'caveats': caveats})

    items.sort(key=lambda x: (-x['score'], -len(x['reasons']), x['build_id']))
    items = items[:top_n]
    for i, it in enumerate(items, 1):
        it['rank'] = i

    missing = [k for k, v in (('queue_coverage', queue_coverage is not None), ('survey.prefs', bool(prefs)),
                              ('survey.goal', grule is not None), ('survey.memorization_max', mem_max is not None),
                              ('finesse(has_detail)', bool(agg.get('has_detail')))) if not v]
    return {
        'schema': 'recommendation/1',
        'items': items,
        'learning_order': _learning_order([i['build_id'] for i in items], builds),
        'context': {'est_tier': tier, 'weakness_categories': top_cats},
        'inputs_used': {'agg': True, 'tier': tier, 'weakness_signal': 'ml+rule' if ml else 'rule_based',
                        'queue_coverage': queue_coverage is not None, 'survey': sorted(k for k in survey if survey[k] is not None),
                        'ignored': 'tags, rating.tier_hint, tier_recommendations(편집값)는 점수에 사용하지 않음'},
        'inputs_missing': missing,
    }


def _learning_order(ids, builds):
    """prereqs를 포함한 위상 정렬. 동순위는 (난이도, 암기량, id) 오름차순."""
    by = {b['id']: b for b in builds}
    need, stack = set(), list(ids)
    while stack:
        n = stack.pop()
        if n in need or n not in by:
            continue
        need.add(n)
        stack.extend(by[n]['prereqs'])
    rank = _CFG['difficulty_rank']
    key = lambda n: (rank.get(by[n]['difficulty'], 2.5), by[n]['memorization'] or 3, n)  # noqa: E731
    done, order = set(), []
    while len(order) < len(need):
        ready = sorted((n for n in need - done if all(p in done or p not in need for p in by[n]['prereqs'])), key=key)
        if not ready:  # 순환은 validate.py가 막지만 방어
            ready = sorted(need - done, key=key)
        order.append(ready[0])
        done.add(ready[0])
    return order


_NUM = re.compile(r'-?\d+(?:\.\d+)?')


def numbers_in(text: str) -> list:
    """테스트용: 문장 속 숫자 목록."""
    return [float(x) for x in _NUM.findall(text)]

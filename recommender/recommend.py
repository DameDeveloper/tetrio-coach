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
    'WEAK': '{label} {value}' + '{thr} → 보완 대상 태그({tags})와 맞는 빌드입니다.',
    'TIER_LIST': '추정 티어 {tier}의 추천 빌드 목록에 포함됩니다.',
    'TIER_HINT': '추정 티어 {tier}가 이 빌드의 권장 시작 티어({hint}) 이상입니다.',
    'QUEUE': '내 리플레이 큐에서 이 빌드를 만들 수 있었던 비율이 {value}%입니다.',
    'PREF': '선호 태그({tags})와 일치합니다.',
    'GOAL': '목표({goal})와 연관된 태그({tags})를 가집니다.',
}
C = {
    'UNVERIFIED': '출처 검증 전 항목입니다(status=unverified).',
    'NO_DIFFICULTY': '난이도 정보가 없습니다.',
    'DIFFICULTY': '난이도({difficulty})가 추정 티어 {tier} 기준보다 높습니다.',
    'MEMORIZATION': '암기량 {m}이 설문 상한 {limit}을 넘습니다.',
    'MEMORIZATION_UNKNOWN': '암기량 정보가 없습니다.',
    'QUEUE_MISSING': '큐 커버리지 데이터에 이 빌드가 없습니다.',
}


def _tags(ts) -> str:
    return ', '.join(sorted(ts))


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


def _tier_fit(b, tier, tier_recs):
    order = _CFG['tier_order']
    if b.get('legacy_ref') in tier_recs.get(tier, []):
        return 1.0, {'code': 'TIER_LIST', 'tier': tier}, {'field': 'est_tier', 'value': tier, 'threshold': None}
    hint = (b['rating'] or {}).get('tier_hint')
    if hint and hint[0] in order and tier in order:
        gap = order.index(hint[0]) - order.index(tier)
        if gap <= 0:
            return 0.6, {'code': 'TIER_HINT', 'tier': tier, 'hint': hint[0]}, {'field': 'est_tier', 'value': tier, 'threshold': hint[0]}
        return max(0.0, 0.6 - _CFG['tier_hint_decay_per_step'] * gap), None, None
    return _CFG['tier_no_info'], None, None


def recommend(agg: dict, survey: dict | None = None, queue_coverage: dict | None = None,
              builds_doc: dict | None = None, top_n: int = 5, username: str = '', use_ml: bool = False) -> dict:
    survey = survey or {}
    doc = builds_doc or load_builds_v1()
    builds = [b for b in doc['builds']]
    profile = build_profile_from_agg(agg, username)
    tier = estimate_tier(profile)
    weak, ml = _weakness_weights(profile, agg, use_ml)
    top_cats = sorted(weak, key=lambda c: (-weak[c][0], c))[:_CFG['top_weaknesses']]
    wsum = sum(weak[c][0] for c in top_cats)
    prefs, avoid = set(survey.get('prefs') or []), set(survey.get('avoid') or [])
    goal = survey.get('goal')
    goal_tags = set(_CFG['goal_tag_map'].get(goal, [])) if goal else set()
    mem_max = survey.get('memorization_max')
    allowed_d = _CFG['allowed_difficulty_by_tier'].get(tier, 2)

    active = {'tier_fit': True, 'weakness_fit': bool(top_cats and wsum > 0), 'queue_fit': queue_coverage is not None,
              'pref_fit': bool(prefs), 'goal_fit': bool(goal_tags)}
    wtot = sum(_W[k] for k, on in active.items() if on) or 1.0

    items = []
    for b in builds:
        tags = set(b['tags'])
        if tags & avoid or (survey.get('hold_ok') is False and 'hold_dependent' in tags):
            continue
        reasons, caveats, score = [], [], 0.0

        tf, tctx, tev = _tier_fit(b, tier, doc['tier_recommendations'])
        score += _W['tier_fit'] * tf
        if tctx:
            reasons.append({'code': tctx['code'], 'text': T[tctx['code']].format(**tctx), 'evidence': tev})

        if active['weakness_fit']:
            hit_w = 0.0
            for c in top_cats:
                ov = tags & set(_CFG['weakness_tag_map'].get(c, []))
                if not ov:
                    continue
                w, ev = weak[c]
                hit_w += w
                thr = '' if ev['threshold'] is None else f" (기준 {fmt(ev['threshold'])})"
                reasons.append({'code': 'WEAK_' + c.upper(), 'text': T['WEAK'].format(label=ev['label'], value=fmt(ev['value']), thr=thr, tags=_tags(ov)),
                                'evidence': {'field': ev['field'], 'value': ev['value'], 'threshold': ev['threshold']}})
            score += _W['weakness_fit'] * hit_w / wsum

        if active['queue_fit']:
            q = queue_coverage.get(b['id'])
            if q is None:
                caveats.append(C['QUEUE_MISSING'])
            else:
                score += _W['queue_fit'] * q
                v = round(q * 100, 1)
                reasons.append({'code': 'QUEUE', 'text': T['QUEUE'].format(value=fmt(v)),
                                'evidence': {'field': 'queue_coverage', 'value': v, 'threshold': None}})

        if active['pref_fit']:
            ov = tags & prefs
            score += _W['pref_fit'] * len(ov) / len(prefs)
            if ov:
                reasons.append({'code': 'PREF', 'text': T['PREF'].format(tags=_tags(ov)),
                                'evidence': {'field': 'survey.prefs', 'value': sorted(ov), 'threshold': None}})
        if active['goal_fit']:
            ov = tags & goal_tags
            score += _W['goal_fit'] * (1.0 if ov else 0.0)
            if ov:
                reasons.append({'code': 'GOAL', 'text': T['GOAL'].format(goal=goal, tags=_tags(ov)),
                                'evidence': {'field': 'survey.goal', 'value': goal, 'threshold': None}})
        score /= wtot

        # 감점
        P = _CFG['penalties']
        d = _CFG['difficulty_rank'].get(b['difficulty'])
        if d is None:
            score -= P['no_difficulty']
            caveats.append(C['NO_DIFFICULTY'])
        elif d > allowed_d:
            score -= P['difficulty_per_step'] * (d - allowed_d)
            caveats.append(C['DIFFICULTY'].format(difficulty=b['difficulty'], tier=tier))
        m = b.get('memorization')
        if m is None:
            caveats.append(C['MEMORIZATION_UNKNOWN'])
        elif mem_max is not None and m > mem_max:
            score -= P['memorization_per_step'] * (m - mem_max)
            caveats.append(C['MEMORIZATION'].format(m=m, limit=mem_max))
        if b['status'] == 'unverified':
            caveats.append(C['UNVERIFIED'])

        if reasons:
            items.append({'build_id': b['id'], 'score': round(score, 4), 'reasons': reasons, 'caveats': caveats})

    items.sort(key=lambda x: (-x['score'], x['build_id']))
    items = items[:top_n]
    for i, it in enumerate(items, 1):
        it['rank'] = i

    missing = [k for k, v in (('queue_coverage', queue_coverage is not None), ('survey.prefs', bool(prefs)),
                              ('survey.goal', bool(goal_tags)), ('survey.memorization_max', mem_max is not None),
                              ('finesse(has_detail)', bool(agg.get('has_detail')))) if not v]
    return {
        'schema': 'recommendation/1',
        'items': items,
        'learning_order': _learning_order([i['build_id'] for i in items], builds),
        'context': {'est_tier': tier, 'weakness_categories': top_cats},
        'inputs_used': {'agg': True, 'tier': tier, 'weakness_signal': 'ml+rule' if ml else 'rule_based',
                        'queue_coverage': queue_coverage is not None, 'survey': sorted(k for k in survey if survey[k] is not None)},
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

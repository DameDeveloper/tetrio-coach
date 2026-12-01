"""추천 엔진 테스트: 결정성, 근거-입력 일치, 설문 제약, 학습 순서. 실행: python -m pytest recommender/tests -q"""
import copy
import json
import random

from recommender import recommend
from recommender.recommend import _learning_order, fmt, numbers_in
from training.build_patterns import load_builds_v1

AGG = {'rounds': 20, 'total_pieces': 2000, 'total_lines': 800, 'avg_apm': 35, 'avg_pps': 1.5, 'avg_vs': 70,
       'round_win_rate': 35, 'avg_garbage_sent': 8, 'avg_garbage_recv': 14, 'tspin_rate': 0.8,
       'total_tspin_double': 2, 'finesse_fault_rate': 25, 'has_detail': True}
SURVEY = {'prefs': ['tsd'], 'goal': 'apm', 'memorization_max': 2}
QUEUE = {'tki': 0.5, 'stsd': 0.3}

# 근거 필드 -> agg에서 독립적으로 구한 값
EXPECT = {
    'avg_pps': lambda a: a['avg_pps'], 'avg_apm': lambda a: a['avg_apm'], 'tspin_rate': lambda a: a['tspin_rate'],
    'finesse_fault_rate': lambda a: a['finesse_fault_rate'], 'round_win_rate': lambda a: a['round_win_rate'],
    'total_tspin_double': lambda a: a['total_tspin_double'],
    'pressure_ratio': lambda a: round(a['avg_garbage_sent'] / max(a['avg_garbage_recv'], 1), 2),
}


_TAGS = sorted({t for b in load_builds_v1()['builds'] for t in b['tags']}, key=len, reverse=True)


def _strip_tags(text):
    for t in _TAGS:  # b2b 같은 태그 이름의 숫자는 값이 아니다
        text = text.replace(t, '')
    return text


def _run(agg=AGG, survey=SURVEY, queue=QUEUE, **kw):
    return recommend(agg, survey, queue, **kw)


def test_deterministic_and_order_independent():
    a = _run()
    assert json.dumps(a, sort_keys=True) == json.dumps(_run(), sort_keys=True)
    doc = load_builds_v1()
    shuffled = copy.deepcopy(doc)
    random.Random(1).shuffle(shuffled['builds'])
    agg2 = dict(reversed(list(AGG.items())))
    assert _run(agg2, builds_doc=shuffled) == a


def test_reasons_match_input_values():
    r = _run()
    assert r['items'], '추천이 비어 있음'
    for it in r['items']:
        assert it['reasons'], it['build_id']
        for rs in it['reasons']:
            ev = rs['evidence']
            if ev['field'] in EXPECT:
                assert ev['value'] == EXPECT[ev['field']](AGG), rs
            elif ev['field'] == 'queue_coverage':
                assert ev['value'] == round(QUEUE[it['build_id']] * 100, 1), rs
            elif ev['field'] == 'est_tier':
                assert ev['value'] == r['context']['est_tier']
            elif ev['field'] == 'survey.prefs':
                assert set(ev['value']) <= set(SURVEY['prefs'])
            elif ev['field'] == 'survey.goal':
                assert ev['value'] == SURVEY['goal']
            else:
                raise AssertionError(f"알 수 없는 근거 필드: {ev['field']}")
            # 문장 속 숫자는 evidence 값/임계치에서만 나와야 한다
            allowed = {float(fmt(x)) for x in (ev['value'], ev['threshold']) if isinstance(x, (int, float))}
            for n in numbers_in(_strip_tags(rs['text'])):
                assert n in allowed, (rs['text'], allowed)


def test_caveat_numbers_come_from_inputs():
    r = _run(survey={'memorization_max': 1})
    doc = {b['id']: b for b in load_builds_v1()['builds']}
    for it in r['items']:
        allowed = {float(doc[it['build_id']]['memorization'] or 0), 1.0}
        for c in it['caveats']:
            for n in numbers_in(_strip_tags(c)):
                assert n in allowed, c


def test_no_queue_data_is_reported_not_faked():
    r = recommend(AGG, SURVEY, None)
    assert 'queue_coverage' in r['inputs_missing']
    assert all(rs['code'] != 'QUEUE' for it in r['items'] for rs in it['reasons'])


def test_survey_constraints():
    r = recommend(AGG, {'avoid': ['tsd'], 'hold_ok': False}, None, top_n=50)
    docs = {b['id']: b for b in load_builds_v1()['builds']}
    for it in r['items']:
        tags = set(docs[it['build_id']]['tags'])
        assert 'tsd' not in tags and 'hold_dependent' not in tags


def test_learning_order_respects_prereqs():
    builds = load_builds_v1()['builds']
    order = _learning_order(['sdt-cannon'], builds)
    assert order.index('dt-cannon') < order.index('sdt-cannon')
    assert len(order) == len(set(order))


def test_empty_agg_does_not_crash_and_schema():
    r = recommend({}, None, None)
    assert r['schema'] == 'recommendation/1'
    assert [i['rank'] for i in r['items']] == list(range(1, len(r['items']) + 1))
    assert len(r['items']) <= 5

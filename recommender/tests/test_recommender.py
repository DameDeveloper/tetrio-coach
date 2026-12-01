"""추천 엔진 테스트: 결정성, 근거-입력 일치, 편집 태그 무영향, null 재정규화. 실행: python -m pytest recommender/tests -q"""
import copy
import json
import random

from recommender import recommend
from recommender.recommend import _learning_order, derive_attrs, fmt, numbers_in
from training.build_patterns import load_builds_v1

AGG = {'rounds': 20, 'total_pieces': 2000, 'total_lines': 800, 'avg_apm': 35, 'avg_pps': 1.5, 'avg_vs': 70,
       'round_win_rate': 35, 'avg_garbage_sent': 8, 'avg_garbage_recv': 14, 'tspin_rate': 0.8,
       'total_tspin_double': 2, 'finesse_fault_rate': 25, 'has_detail': True}
SURVEY = {'prefs': ['tsd'], 'goal': 'pc', 'memorization_max': 2}
DOC = load_builds_v1()
BY = {b['id']: b for b in DOC['builds']}
ATTR_NAMES = sorted({a for b in DOC['builds'] for a in derive_attrs(b)} | {'tspin', 'tsd', 'tst', 'pc', 'quad', 'combo'}, key=len, reverse=True)

# 근거 필드 -> agg에서 독립적으로 구한 값
EXPECT = {
    'avg_pps': lambda a: a['avg_pps'], 'avg_apm': lambda a: a['avg_apm'], 'tspin_rate': lambda a: a['tspin_rate'],
    'finesse_fault_rate': lambda a: a['finesse_fault_rate'], 'round_win_rate': lambda a: a['round_win_rate'],
    'total_tspin_double': lambda a: a['total_tspin_double'],
    'pressure_ratio': lambda a: round(a['avg_garbage_sent'] / max(a['avg_garbage_recv'], 1), 2),
}


def _strip(text):
    for t in ATTR_NAMES:  # b2b 같은 속성 이름의 숫자는 값이 아니다
        text = text.replace(t, '')
    return text


def _run(agg=AGG, survey=SURVEY, queue=None, **kw):
    return recommend(agg, survey, queue, **kw)


def test_deterministic_and_order_independent():
    a = _run(queue={'tki': 0.5})
    assert json.dumps(a, sort_keys=True) == json.dumps(_run(queue={'tki': 0.5}), sort_keys=True)
    shuffled = copy.deepcopy(DOC)
    random.Random(1).shuffle(shuffled['builds'])
    agg2 = dict(reversed(list(AGG.items())))
    assert _run(agg2, queue={'tki': 0.5}, builds_doc=shuffled) == a


def test_reasons_match_input_and_build_data():
    q = {'tki': 0.5, 'dt-cannon': 0.3, 'viper': 0.2}
    r = _run(queue=q, top_n=60)
    assert r['items'], '추천이 비어 있음'
    for it in r['items']:
        b = BY[it['build_id']]
        assert it['reasons'], it['build_id']
        for rs in it['reasons']:
            ev = rs['evidence']
            f = ev['field']
            if f in EXPECT:
                assert ev['value'] == EXPECT[f](AGG), rs
                bf, bv = ev['build_field'], ev['build_value']
                if bf == 'execution.soft_drop':
                    assert b['execution']['soft_drop'] is False and bv is False  # 소프트드롭 불필요가 출처에 있을 때만 근거
                elif bf == 'output.sequence':
                    assert set(bv) <= derive_attrs(b) and bv
                else:
                    assert bf == 'category' and b['category'] == bv
            elif f == 'queue_coverage':
                assert ev['value'] == round(q[it['build_id']] * 100, 1)
            elif f == 'output.pc_chance':
                assert ev['value'] == round(b['output']['pc_chance']['value'] * 100, 2)
            elif f == 'output.pc':
                assert b['output']['pc'] and not b['output'].get('pc_chance')
            elif f == 'coverage.value':
                assert ev['value'] == round(b['coverage']['value'] * 100, 2)
            elif f == 'est_tier':
                assert ev['value'] == r['context']['est_tier'] and b['audience']['level'] == ev['build_value']
            elif f == 'survey.prefs':
                assert set(ev['value']) <= set(SURVEY['prefs']) and set(ev['value']) <= derive_attrs(b)
            elif f == 'survey.goal':
                assert ev['value'] == SURVEY['goal']
            else:
                raise AssertionError(f'알 수 없는 근거 필드: {f}')
            allowed = {float(fmt(x)) for x in (ev['value'], ev['threshold']) if isinstance(x, (int, float)) and not isinstance(x, bool)}
            for n in numbers_in(_strip(rs['text'])):
                assert n in allowed, (rs['text'], allowed)


def test_caveat_numbers_come_from_inputs():
    r = _run(survey={'memorization_max': 1}, top_n=60)
    for it in r['items']:
        allowed = {float(BY[it['build_id']]['memorization'] or 0), 1.0}
        for c in it['caveats']:
            for n in numbers_in(_strip(c)):
                assert n in allowed, c


def test_editorial_tags_do_not_move_ranking():
    base = _run(queue={'tki': 0.5}, top_n=60)
    mut = copy.deepcopy(DOC)
    rng = random.Random(7)
    for b in mut['builds']:
        b['tags'] = rng.sample(['beginner_friendly', 'tetrio_meta', 'quad', 'combo', 'tsd'], 3)
        b['rating'] = {'tier_hint': ['X+'], 'source': 'editorial'}
    mut['tier_recommendations'] = {}
    assert _run(queue={'tki': 0.5}, top_n=60, builds_doc=mut) == base


def test_null_values_are_excluded_and_reported():
    # 속도 약점만 있는 사용자: 소프트드롭 정보가 있는 빌드만 속도 근거를 가진다
    agg = dict(AGG, avg_apm=200, avg_vs=300, tspin_rate=9, total_tspin_double=30, avg_garbage_sent=40, round_win_rate=60, finesse_fault_rate=3)
    r = recommend(agg, None, None, top_n=60)
    assert r['context']['weakness_categories'] == ['speed']
    ids = [i['build_id'] for i in r['items']]
    assert 'sd-pc' not in ids and 'albatross' not in ids  # soft_drop=True는 근거로 쓰지 않음
    assert {'dt-cannon', 'mr-tspin-std'} <= set(ids)
    for it in r['items']:
        assert it['data_coverage'] < 1.0 and any('정보가 없어' in c for c in it['caveats'])


def test_conflicts_are_flagged_not_resolved():
    r = _run(top_n=60)
    for it in r['items']:
        if BY[it['build_id']]['conflicts']:
            assert any('상충' in c for c in it['caveats']), it['build_id']
    assert BY['gamushiro-stacking']['conflicts'] and BY['dt-cannon']['output']['attack_lines'] == 11 and not BY['dt-cannon']['conflicts']


def test_no_queue_data_is_reported_not_faked():
    r = recommend(AGG, SURVEY, None)
    assert 'queue_coverage' in r['inputs_missing']
    assert all(rs['code'] != 'QUEUE' for it in r['items'] for rs in it['reasons'])


def test_survey_constraints():
    r = recommend(AGG, {'avoid': ['tsd'], 'hold_ok': False}, None, top_n=60)
    for it in r['items']:
        attrs = derive_attrs(BY[it['build_id']])
        assert 'tsd' not in attrs and 'hold_needed' not in attrs


def test_learning_order_respects_prereqs():
    order = _learning_order(['sdt-cannon'], DOC['builds'])
    assert order.index('dt-cannon') < order.index('sdt-cannon')
    assert len(order) == len(set(order))


def test_empty_agg_does_not_crash_and_schema():
    r = recommend({}, None, None)
    assert r['schema'] == 'recommendation/1'
    assert [i['rank'] for i in r['items']] == list(range(1, len(r['items']) + 1))
    assert len(r['items']) <= 5


def test_partial_weakness_data_ranks_below_full_data():
    # 속도+공격 약점: 소프트드롭 정보(속도)와 시퀀스(공격)가 모두 있는 빌드가 한쪽만 아는 빌드보다 위
    agg = dict(AGG, avg_pps=1.5, avg_apm=35)
    r = recommend(agg, None, None, top_n=60)
    assert r['context']['weakness_categories'] == ['speed', 'attack']
    by = {i['build_id']: i for i in r['items']}
    full, partial = by['mr-tspin-std'], by['bt-cannon']
    assert BY['bt-cannon']['execution']['soft_drop'] is None
    assert full['score'] > partial['score']
    assert any('약점 speed' in c and '출처 정보가 없어' in c for c in partial['caveats'])
    assert not any('출처 정보가 없어' in c for c in full['caveats'] if '약점' in c)


def test_source_beginner_warning_demotes_for_novice_only():
    warned = {b['id'] for b in DOC['builds'] if b['warnings']}
    assert {'sailboat', 'black-tea-cannon', 'viper', 'sd-pc', 'tt-pc', 'sakanas-tsd-pc'} <= warned
    novice = dict(AGG, avg_pps=1.0, avg_apm=18, avg_vs=25)
    exp = dict(AGG, avg_pps=2.3, avg_apm=80, avg_vs=130)
    sv = {'prefs': ['pc'], 'goal': 'pc'}
    rn = recommend(novice, sv, None, top_n=60)
    rx = recommend(exp, sv, None, top_n=60)
    assert rn['context']['est_tier'] in ('C', 'B', 'B+') and rx['context']['est_tier'] not in ('C', 'B', 'B+')
    for it in rn['items']:
        if it['build_id'] in warned:
            assert 'misc_not_for_beginners' in it['warnings'] and any(c.startswith('출처 경고') for c in it['caveats'])
    top_n = [i['build_id'] for i in rn['items'][:5]]
    assert not (set(top_n) & warned), top_n  # 초보 티어 상위 5에 경고 빌드 없음
    # 같은 빌드의 점수는 초보 티어에서만 감쇠(경고 인용 caveat은 모두에게 표시)
    a = next(i for i in rx['items'] if i['build_id'] == 'viper')
    assert any(c.startswith('출처 경고') for c in a['caveats'])

"""coverage_report/1 -> coverage.computed 승격과 추천 사용. 실행: python -m pytest recommender/tests -q"""
import copy

from recommender import recommend
from recommender.promote_coverage import promote, promotable
from training.build_patterns import load_builds_v1

AGG = {'rounds': 20, 'total_pieces': 2000, 'total_lines': 800, 'avg_apm': 35, 'avg_pps': 1.5, 'avg_vs': 70,
       'round_win_rate': 35, 'avg_garbage_sent': 8, 'avg_garbage_recv': 14, 'tspin_rate': 0.8,
       'total_tspin_double': 2, 'finesse_fault_rate': 25, 'has_detail': True}


def _item(bid, **kw):
    d = {'build_id': bid, 'method': 'exact_dp', 'value': 0.4, 'assumptions': {'hold': 1}, 'cross_check': {'matches_dp': True}}
    d.update(kw)
    return d


def test_promotable_rules():
    assert promotable(_item('x'))
    assert not promotable(_item('x', method='unsupported', value=None))
    assert not promotable(_item('x', cross_check={'matches_dp': False}))
    assert promotable(_item('x', cross_check={}))


def test_promote_keeps_published_and_skips_unsupported():
    doc = copy.deepcopy(load_builds_v1())
    a, b, c = doc['builds'][:3]
    b['coverage']['computed'] = c['coverage']['computed'] = None
    before = copy.deepcopy(a['coverage'])
    rep = {'schema': 'coverage_report/1', 'items': [_item(a['id']), _item(b['id'], method='unsupported', value=None),
                                                    _item(c['id'], cross_check={'matches_dp': False}), _item('nope')]}
    assert promote(doc, rep) == [a['id']]
    assert a['coverage']['computed'] == 0.4 and a['coverage']['assumptions'] == {'hold': 1}
    for k in ('value', 'kind', 'basis', 'source', 'verified'):
        assert a['coverage'][k] == before[k]
    assert b['coverage']['computed'] is None and c['coverage']['computed'] is None


def test_builds_json_has_28_computed_and_validates():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'data' / 'builds'))
    from validate import validate
    doc = load_builds_v1()
    assert validate(doc) == []
    got = [b for b in doc['builds'] if b['coverage'].get('computed') is not None]
    assert len(got) == 28
    assert all(b['coverage']['assumptions'] for b in got)


def test_goal_consistency_uses_computed_only_without_published():
    doc = copy.deepcopy(load_builds_v1())
    pub = next(b for b in doc['builds'] if b['coverage']['value'] is not None)
    nopub = next(b for b in doc['builds'] if b['coverage']['value'] is None)
    pub['coverage']['computed'] = 0.11
    nopub['coverage']['computed'] = 0.22
    out = recommend(AGG, {'goal': 'consistency'}, builds_doc=doc, top_n=500)
    ev = {i['build_id']: [r['evidence']['field'] for r in i['reasons'] if r['code'] == 'GOAL'] for i in out['items']}
    assert ev[pub['id']] == ['coverage.value']
    assert ev[nopub['id']] == ['coverage.computed']

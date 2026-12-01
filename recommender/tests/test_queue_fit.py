"""queue_coverage 계산(solver.queue_fit) + recommender 의 '내 최근 N판 중' 근거 텍스트. 실행: python -m pytest recommender/tests -q"""
from core.queue import generate_queue
from recommender import recommend
from solver.queue_fit import MAX_QUEUES, queue_fit
from training.build_patterns import load_builds_v1

from recommender.tests.test_recommender import AGG, SURVEY

DOC = load_builds_v1()
BY = {b['id']: b for b in DOC['builds']}
SUPPORTED = 'fractal'  # k=1 이라 빠르다
UNSUPPORTED = next(b['id'] for b in DOC['builds'] if not (b.get('fumen') or {}).get('pages'))
QUEUES = [generate_queue(s, 20) for s in range(1, 26)]  # 25판 -> 최근 20판만 사용


def test_queue_fit_counts_cap_and_unsupported_absent():
    builds = [BY[SUPPORTED], BY[UNSUPPORTED]]
    cov, meta = queue_fit(builds, QUEUES)
    assert meta['n'] == MAX_QUEUES == 20
    assert SUPPORTED in cov and UNSUPPORTED not in cov and UNSUPPORTED not in meta['counts']  # 지원 불가는 0 이 아니라 부재
    assert cov[SUPPORTED] == meta['counts'][SUPPORTED] / 20 and 0 < cov[SUPPORTED] <= 1
    cov2, meta2 = queue_fit(builds, QUEUES[:3])
    assert meta2['n'] == 3 and cov2[SUPPORTED] == meta2['counts'][SUPPORTED] / 3


def test_queue_fit_no_queues():
    assert queue_fit([BY[SUPPORTED]], []) == ({}, {'n': 0, 'counts': {}})


def test_recommend_text_and_evidence():
    cov, meta = queue_fit([BY[SUPPORTED], BY[UNSUPPORTED]], QUEUES)
    doc = {'builds': [BY[SUPPORTED], BY[UNSUPPORTED]]}
    r = recommend(AGG, SURVEY, cov, builds_doc=doc, queue_meta=meta, top_n=5)
    assert r['inputs_used']['queue_coverage'] and 'queue_coverage' not in r['inputs_missing']
    its = {it['build_id']: it for it in r['items']}
    q = [rs for rs in its[SUPPORTED]['reasons'] if rs['code'] == 'QUEUE'][0]
    assert q['text'].startswith('내 최근 20판 중 ') and '% 가능' in q['text']
    ev = q['evidence']
    assert ev['n_queues'] == 20 and ev['n_possible'] == meta['counts'][SUPPORTED] and ev['value'] == round(cov[SUPPORTED] * 100, 1)
    if UNSUPPORTED in its:  # 계산 불가 빌드는 QUEUE 근거 없이 큐 가중치 제외 안내만
        assert all(rs['code'] != 'QUEUE' for rs in its[UNSUPPORTED]['reasons'])
        assert any('큐' in c for c in its[UNSUPPORTED]['caveats'])


def test_recommend_none_when_no_queues():
    r = recommend(AGG, SURVEY, None)
    assert 'queue_coverage' in r['inputs_missing'] and not r['inputs_used']['queue_coverage']

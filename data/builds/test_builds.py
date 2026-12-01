"""builds.json / validate.py 테스트. 실행: python -m pytest data/builds -q"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from validate import validate  # noqa: E402

DOC = json.loads(Path(__file__).with_name('builds.json').read_text(encoding='utf-8'))


def _mut(fn):
    d = copy.deepcopy(DOC)
    fn(d)
    return validate(d)


def test_real_doc_passes():
    assert validate(DOC) == []


def test_status_distribution_is_honest():
    # 현재 단계에서 검증된 항목이 없음을 문서가 스스로 주장하지 않는지(전부 unverified 또는 근거 있는 verified)
    for b in DOC['builds']:
        if b['status'] == 'verified':
            assert b['fumen']['verified'] and b['sources']


def test_rules_are_enforced():
    nonlegacy = next(b for b in DOC['builds'] if not b.get('legacy') and b['coverage']['kind'] == 'none' and not b['fumen']['verified'])
    nid = nonlegacy['id']
    idx = DOC['builds'].index(nonlegacy)
    cases = {
        '중복 id': lambda d: d['builds'].append(copy.deepcopy(d['builds'][0])),
        '출처 없음': lambda d: d['builds'][idx].update(sources=[]),
        '커버리지 값만': lambda d: d['builds'][idx]['coverage'].update(value=0.5),
        '400자 초과': lambda d: d['builds'][idx]['text'].update(summary_ko='가' * 401),
        'fumen verified인데 pages 없음': lambda d: d['builds'][idx]['fumen'].update(verified=True),
        '잘못된 fumen': lambda d: d['builds'][idx]['fumen'].update(pages=['abc']),
        '없는 prereq': lambda d: d['builds'][idx].update(prereqs=['nope']),
        '순환': lambda d: (d['builds'][idx].update(prereqs=[d['builds'][0]['id']]),
                          d['builds'][0].update(prereqs=[nid])),
        '잘못된 category': lambda d: d['builds'][idx].update(category='strategy'),
        'memorization 범위': lambda d: d['builds'][idx].update(memorization=9, memorization_basis='x'),
        'requires 대안 형식': lambda d: d['builds'][idx]['requires'].update(pieces_any=[['I']]),
        'requires order 범위': lambda d: d['builds'][idx]['requires'].update(pieces_any=[{'pieces': ['I'], 'order': [['I', 'T']]}]),
        'pc_chance 근거 없음': lambda d: d['builds'][idx]['output'].update(pc_chance={'value': 0.5}),
        'execution 근거 없음': lambda d: d['builds'][idx].update(execution={'soft_drop': True, 'note': 'x', 'source': None}),
        'audience 값 오류': lambda d: d['builds'][idx].update(audience={'level': 'pro', 'note': None, 'source': 'https://x'}),
        'conflicts 단일 주장': lambda d: d['builds'][idx].update(conflicts=[{'field': 'origin', 'claims': [{'value': 'a', 'source': 'https://x'}], 'note': None}]),
        'warnings 출처 claims 없음': lambda d: d['builds'][idx].update(warnings=[{'code': 'x', 'text_ko': 'y', 'source': 'https://nowhere.example/'}]),
        'verified인데 근거 없음': lambda d: d['builds'][idx].update(status='verified'),
    }
    for name, fn in cases.items():
        assert _mut(fn), f'검증기가 통과시킴: {name}'


def test_legacy_verified_needs_fumen_crosscheck():
    legacy = next(b for b in DOC['builds'] if b.get('legacy') and b['status'] == 'verified')
    assert legacy['id'] == 'dt-cannon'
    for b in DOC['builds']:
        if b.get('legacy') and b['status'] == 'verified':
            assert b['fumen']['verified']
    bad = copy.deepcopy(DOC)
    nb = next(b for b in bad['builds'] if b['id'] == 'tki')
    nb['status'] = 'verified'
    assert validate(bad)  # fumen.verified=false인 legacy는 verified 불가
    ok = copy.deepcopy(DOC)
    next(b for b in ok['builds'] if b['id'] == 'tki')['status'] = 'partial'
    assert validate(ok) == []


def test_legacy_roundtrip_matches_adapter():
    from training.build_patterns import BUILD_DATABASE
    legacy = [b for b in DOC['builds'] if b.get('legacy')]
    assert len(legacy) == len(BUILD_DATABASE) == 15
    assert [b['legacy_ref'] for b in legacy] == [d['name'] for d in BUILD_DATABASE]


def test_verified_fumens_decode_and_roundtrip():
    from core import fumen
    n = 0
    for b in DOC['builds']:
        f = b['fumen']
        if not f['verified']:
            assert b['status'] != 'verified'
            continue
        assert f['pages'] and f['source'] and f.get('note'), b['id']
        for x in f['pages']:
            pg = fumen.decode(x)
            assert pg and fumen.decode(fumen.encode(pg)) == pg, b['id']
            n += 1
    assert n >= 25

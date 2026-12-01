"""coverage_report/1 -> builds.json의 coverage.computed 승격.

사용: python -m recommender.promote_coverage report.json [--builds data/builds/builds.json] [--dry-run]
exact_dp이고 cross_check.matches_dp가 false가 아닌 항목만 computed/assumptions를 쓴다. unsupported는 건드리지 않는다
(computed는 null 유지). published(value/kind/basis/source/verified)는 수정하지 않으며 합산·병합하지 않는다.
computed는 그려진 fumen 한 배치 모양+거울의 하한이다.
"""
import argparse
import json
import sys
from pathlib import Path

BUILDS = Path(__file__).resolve().parent.parent / 'data' / 'builds' / 'builds.json'


def promotable(item: dict) -> bool:
    return (item.get('method') == 'exact_dp' and (item.get('cross_check') or {}).get('matches_dp') is not False
            and isinstance(item.get('value'), (int, float)) and not isinstance(item.get('value'), bool))


def promote(doc: dict, report: dict) -> list:
    """doc를 제자리 수정하고 승격된 build_id 목록을 반환한다."""
    if report.get('schema') != 'coverage_report/1':
        raise ValueError('coverage_report/1이 아님')
    by_id = {b['id']: b for b in doc['builds']}
    done = []
    for it in report['items']:
        b = by_id.get(it.get('build_id'))
        if b is None or not promotable(it):
            continue
        b['coverage']['computed'] = it['value']
        b['coverage']['assumptions'] = it['assumptions']
        done.append(b['id'])
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('report')
    ap.add_argument('--builds', default=str(BUILDS))
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    path = Path(a.builds)
    doc = json.loads(path.read_text(encoding='utf-8'))
    done = promote(doc, json.loads(Path(a.report).read_text(encoding='utf-8')))
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'data' / 'builds'))
    from validate import validate
    errs = validate(doc)
    if errs:
        print('\n'.join(errs))
        return 1
    if not a.dry_run:
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'promoted {len(done)}: {" ".join(done)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

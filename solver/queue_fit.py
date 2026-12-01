"""사용자 리플레이 큐 -> 빌드별 '가능 비율' (recommender 의 queue_coverage 입력).

정의: 라운드 하나의 큐 앞에서부터(offset 0, 홀드 1개, 거울 합집합, solver.coverage 표준 모델) 빌드의 k개 피스를 모두 놓을 수 있으면 그 판은 '가능'.
 -> 비율 = 가능한 판 수 / 사용한 판 수. 지원 불가(fumen 없음/분해 불가) 빌드나 시간 예산 초과 빌드는 결과에서 빠진다(0 으로 채우지 않는다).
비용 상한: 최근 MAX_QUEUES(20)판, 총 TIME_BUDGET_S(30s) (빌드 모델 1개 구성 0.0~0.7s, 판당 창 1개라 판 수는 비용에 거의 영향 없음).
"""
import time
from functools import lru_cache

from . import coverage, pathfind

MAX_QUEUES = 20
TIME_BUDGET_S = 30.0


@lru_cache(maxsize=None)
def _model(build_id, fumen_page):
    """(Model, k) 또는 None(지원 불가). 프로세스 내 캐시."""
    try:
        tg = pathfind.build_targets(fumen_page, 0, None, mirror=True)
    except pathfind.Unsupported:
        return None
    if tg["k"] is None:
        return None
    return coverage.Model(tg["standard"] + tg["mirror"]), tg["k"]


def queue_fit(builds, queues, max_queues=MAX_QUEUES, budget_s=TIME_BUDGET_S):
    """-> ({build_id: 0..1}, {"n": 사용한 판 수, "counts": {build_id: 가능한 판 수}}). 큐가 없으면 ({}, {"n": 0, "counts": {}})."""
    qs = [list(q) for q in queues if q][-max_queues:]
    out, counts = {}, {}
    if not qs:
        return out, {"n": 0, "counts": counts}
    t0 = time.time()
    for b in builds:
        if time.time() - t0 > budget_s:
            break
        pages = (b.get("fumen") or {}).get("pages") or []
        if not pages:
            continue
        try:
            mk = _model(b["id"], pages[0])
        except Exception:  # 한 빌드의 fumen 이 깨져도 나머지는 계산
            continue
        if mk is None:
            continue
        m, k = mk
        hits = 0
        for q in qs:
            F, ok = m.start(), False
            for p in q[:k + 1]:
                F, ok = m.step(F, p)
                if ok or not F:
                    break
            hits += 1 if ok else 0
        counts[b["id"]] = hits
        out[b["id"]] = hits / len(qs)
    return out, {"n": len(qs), "counts": counts}

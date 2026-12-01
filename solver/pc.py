"""PC(퍼펙트클리어) 커버리지: 모양 고정 모델.

정의(이것은 "이 7피스 모양으로 PC에 도달 가능한 큐의 비율"이며 제한 없는 PC율이 아니다. 공개 수치와 같은 양이 아니다):
 - fumen 한 페이지의 7피스 모양(줄 제거 없음, 28칸)을 빈 보드에서 DAG 순서대로 놓은 뒤(홀드 1, 거울 합집합, 7-bag 큐 전체를 아는 완전 정보),
   이어서 임의의 3피스를 core.reachable 이동 + 줄 제거 시뮬레이션으로 놓아 보드가 완전히 비면(4줄 PC, 총 10피스) 성공.
 - 큐는 7-bag 앞 11피스(첫 bag 7 + 다음 bag 앞 4). 홀드 사용으로 최대 11번째 피스까지 볼 수 있다. slack 0.
"""
from functools import lru_cache

from . import coverage, movegen, pathfind

PC_STEPS = 11
PC_TAIL = 3  # 모양 7피스 뒤에 놓는 피스 수(7 + 3 = 10피스 = 40칸 = 4줄)
MAX_H = 4


@lru_cache(maxsize=None)
def _tail_moves(rows, piece):
    out = set()
    for *_, nr, _lines, _t in movegen.placements(rows, piece):
        if len(nr) <= MAX_H:
            out.add(nr)
    return tuple(sorted(out))


class PCModel(coverage.Model):
    """coverage.Model과 같은 인터페이스. 프런티어 항목 (변형, S, 홀드): S는 int(모양 단계) 또는 (rows, 꼬리 배치 수)(PC 단계)."""

    def __init__(self, targets, mode="reach", hold=True):
        super().__init__(targets, mode, hold)
        self.shape_rows = [t._rows(t.full) for t in targets]

    def _tail(self, vi, S, p, out):
        """PC 단계에서 p를 놓는다. -> 성공 여부(True면 PC)"""
        rows, c = S
        if c >= PC_TAIL:
            return False
        for nr in _tail_moves(rows, p):
            if not nr:
                return True
            if c + 1 < PC_TAIL:
                out.append((nr, c + 1))
        return False

    def _place(self, vi, S, h_after, p, out):
        """홀드 상태 h_after로 p를 놓는다. -> 성공 여부"""
        if isinstance(S, tuple):
            nxt = []
            if self._tail(vi, S, p, nxt):
                return True
            for s2 in nxt:
                out.add((vi, s2, h_after))
            return False
        for S2 in self.by[vi].get(S, {}).get(p, ()):
            out.add((vi, (self.shape_rows[vi], 0) if S2 == self.full[vi] else S2, h_after))
        return False

    def step(self, F, p):
        out = set()
        for vi, S, h in F:
            if self._place(vi, S, h, p, out):
                return None, True
            if self.hold:
                if h == "":
                    out.add((vi, S, p))
                elif h != p and self._place(vi, S, p, h, out):
                    return None, True
        return frozenset(out), False


def shape_coverage(fumen_str, page=0, cross_check_steps=None):
    tg = pathfind.build_targets(fumen_str, page, None, mirror=True)
    if tg["full_rows"]:
        raise pathfind.Unsupported("shape has full rows (mid-shape line clears are out of scope)")
    if tg["k"] != 7:
        raise pathfind.Unsupported("PC shape model needs a 7-piece first-bag shape")
    ts = tg["standard"] + tg["mirror"]
    return {"standard": coverage.coverage_exact(PCModel(tg["standard"]), PC_STEPS),
            "mirror_union": coverage.coverage_exact(PCModel(ts), PC_STEPS)}


def _fill(rows, seq):
    if not seq:
        return rows == ()
    return any(_fill(nr, seq[1:]) for nr in _tail_moves(rows, seq[0]))


def tail_feasible_triples(rows):
    """모양 보드 rows 위에서 순서 있는 3피스 (a,b,c)(홀드 무시)로 PC가 되는 개수(0..343). 후보 순위용 싼 대리 점수."""
    import itertools
    return sum(_fill(rows, t) for t in itertools.product("IOTSZLJ", repeat=3))


def xcheck(fumen_str, n=300, seed=5, page=0):
    """교차검증(전수 아님): 무작위 11피스 큐 n개에서 PCModel 판정과 독립 DFS 판정을 큐별로 비교.
    독립 DFS는 core.movegen.reachable만 쓰고(solver.movegen/pathfind DAG 미사용), 모양 단계는 변형의 색별 칸에 갇힌다.
    -> {"n", "dp_hits", "independent_hits", "mismatches", "seed"}"""
    import random
    from core.movegen import reachable
    from core.pieces import cells

    from . import bits
    tg = pathfind.build_targets(fumen_str, page, None, mirror=True)
    ts = tg["standard"] + tg["mirror"]
    shapes = set()
    for t in ts:
        d = {}
        for pl in t.pl:
            d.setdefault(pl["piece"], set()).update(pl["cells"])
        shapes.add(tuple(sorted((k, tuple(sorted(v))) for k, v in d.items())))
    shapes = [{k: set(v) for k, v in sh} for sh in sorted(shapes)]
    model = PCModel(ts)

    def solve(q, shape):
        seen = set()

        def dfs(rows, placed, hold, idx):
            if placed == 10:
                return rows == ()
            key = (rows, placed, hold, idx)
            if key in seen or idx >= len(q):
                return False
            seen.add(key)
            p = q[idx]
            cands = [(p, hold, idx + 1)]
            if hold is None:
                if idx + 1 < len(q):
                    cands.append((q[idx + 1], p, idx + 2))
            elif hold != p:
                cands.append((hold, p, idx + 1))
            for use, nh, ni in cands:
                for mv in reachable(rows, use, None, dedupe_cells=True):
                    cs = cells(use, mv.x, mv.y, mv.r)
                    if placed < 7 and not all(c in shape.get(use, ()) for c in cs):
                        continue
                    nr, _ = bits.lock_cells(rows, cs)
                    if len(nr) <= MAX_H and dfs(nr, placed + 1, nh, ni):
                        return True
            return False
        return dfs((), 0, None, 0)

    rng = random.Random(seed)
    dp_hits = ind_hits = bad = 0
    for _ in range(n):
        q = []
        for _ in range(2):
            b = list("IOTSZLJ")
            rng.shuffle(b)
            q += b
        q = q[:PC_STEPS]
        F, ok = model.start(), False
        for p in q:
            F, ok = model.step(F, p)
            if ok or not F:
                break
        ind = any(solve(q, sh) for sh in shapes)
        dp_hits += ok
        ind_hits += ind
        bad += ok != ind
    return {"n": n, "dp_hits": dp_hits, "independent_hits": ind_hits, "mismatches": bad, "seed": seed}

"""Build Lab 리플레이 업로드: 검증/저장, 분석 시간 추정, 결과 캐시, 분석 시작. lab_server 라우트가 호출한다 (tkinter 비의존).

저장: <lab_dir>/uploads/<sha256[:16]>.ttrm + <id>.json(메타). 사용자 입력은 파일 내용뿐이고 경로 요소로 쓰이지 않는다.
분석: lab_bridge.plan_jobs/run_analysis 를 job_id='upload' 로 재사용 (새 파이프라인 없음). 집계는 Tk GUI 와 같은
  tetrio_coach.parse_local_ttrm + compute_aggregates_v2 를 쓰므로 추천 입력(agg.json)이 일치한다.
캐시: <lab_dir>/cache/ — 키 = sha256(파일 바이트) + 플레이어 + ANALYSIS_VERSION. 깨진 항목은 무시/삭제 후 재계산.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path

import lab_bridge
from lab_server import UPLOAD_MAX  # noqa: F401  (정의는 lab_server: 서버가 lab_upload 를 지연 import 하므로)

UPLOAD_JOB = 'upload'
MAX_UPLOAD_ROUNDS = lab_bridge.MAX_ROUNDS  # 한 번의 분석에서 (가장 최근) 라운드 상한: 봇 탐색이 느리다 (Tk 경로와 동일)
ID_RE = re.compile(r'^[0-9a-f]{16}$')

# 피스(배치)당 비교 분석 시간(초) — 추정치일 뿐이다. 라운드마다 길이가 크게 달라 라운드 수보다 피스 수가 정확하다.
# 측정(2026-12-02, Windows, 다른 부하 없음, 프로필 'fast', build_replay_compare 전체를 순차 실행, 리플레이 3개 ln_01/ln_02/p01 의
# 최근 라운드 16개, 34~468피스): 라운드별 wall/피스 0.13~0.42, 평균 0.25, p50 0.22, p75 0.33, 전체 가중 0.26 s/piece (프로세스 CPU 는 wall 의 ~95%).
# 값은 p75 를 올림한 0.35 로 둔다(약간 비관적). 이전 값 1.1 은 부하가 있던 기기에서 잰 것이라 4배 이상 과대했다.
# 같은 p01 을 PyInstaller 번들(Probe)에서 실제 업로드->분석한 wall 은 158피스 35.7s(0.23 s/piece, 집계 포함).
# 레벨 연결 후(solver.compare p2-1): 고스트런이 'auto' 레벨(내 APP 에 맞춤)로 돈다. 힌트/분기점은 그대로 fast. 레벨별 CPU s/피스(levels.MEASURED, 합성 150피스): L1~L4 0.06~0.09, L5 0.29, L6 0.43.
# 실측(2026-12-03, 리플레이 라운드 1개 110피스, build_replay_compare 전체 wall/피스, 순차): level=None 0.12~0.14, L4 0.13(같은 프로파일이라 힌트의 평가 캐시를 재사용), L6 0.53 -> L6 는 약 +0.40.
# 상수는 기존 p75 0.35 에 L5 증가분(0.287-0.092=약 0.20)을 더해 0.55 로 둔다(L1~L5 사용자 대부분 커버). L6(내 APP 약 0.56 이상, 드묾)는 약 0.75 라 과소추정 가능. 한 라운드 측정이라 UNVERIFIED.
# 편차가 크다(기기/부하 의존, 탐색이 시간 예산 time_ms=5000 으로 제한됨) -> UI 에서 '추정치'로만 표시한다. JS 쪽은 이 상수를 복제하지 않고 서버의 est_seconds 만 쓴다.
SEC_PER_PIECE = 0.55           # 'auto'/레벨 미정: 업로드 시점엔 내 APP 을 모르고(meta 에는 라운드별 피스 수뿐) 분석 중 라운드마다 정해지므로 보수적으로 L5 값
# 수동 레벨 요청 시 s/피스: 위 p75 0.35 를 L1~L4 로, +0.20(L5 증가분)=0.55 를 L5 로, +0.40(L6 실측 증가분)=0.75 를 L6 로. 한 라운드 측정에서 유도했으므로 UNVERIFIED.
SEC_PER_PIECE_LEVEL = {'L1': 0.35, 'L2': 0.35, 'L3': 0.35, 'L4': 0.35, 'L5': 0.55, 'L6': 0.75}
OVERHEAD_SEC = 2.0             # 집계 고정 비용: tetrio_coach import(matplotlib 제외) 콜드 ~1.5s 실측(웜 0.1~0.2s) + compute_aggregates_v2(<0.1s). 콜드 기준으로 유지
NO_EVENT_PIECES = 40           # 이벤트 없는 라운드는 compare 가 합성 큐 40피스로 고스트런만 한다 (solver.compare.SYNTHETIC_PIECES)

_SOLVER_WEIGHTS = Path(__file__).resolve().parent / 'solver' / 'weights.json'
COMPARE_SCHEMA = 'replay_compare/1+agg_v2+fast+lv1'  # compare 스키마/프로필/집계 방식이 바뀌면 올린다 (lv1: 고스트런 난이도 레벨 연결, solver.compare p2-1)
LEVEL_CHOICES = ('auto', 'L1', 'L2', 'L3', 'L4', 'L5', 'L6')  # solver.compare.LEVEL_CHOICES 와 같아야 한다(테스트가 확인; 서버는 solver 를 import 하지 않는다)


def _weights_version() -> str:
    try:
        return str(json.loads(_SOLVER_WEIGHTS.read_text(encoding='utf-8')).get('version', '?'))
    except (OSError, ValueError):
        return '?'


def analysis_version() -> str:
    return f'{_weights_version()}|{COMPARE_SCHEMA}'


def norm(name: str) -> str:
    return unicodedata.normalize('NFKC', str(name)).lower().strip()


def estimate_seconds(pieces: list[int], level: str = 'auto') -> int:
    """pieces: 라운드별 배치 수(분석 순서). 최근 MAX_UPLOAD_ROUNDS 개만 분석하므로 그 합으로 추정한다. 추정치일 뿐."""
    last = [max(int(p), 0) for p in pieces][-MAX_UPLOAD_ROUNDS:]
    return int(round(sum(last) * SEC_PER_PIECE_LEVEL.get(level, SEC_PER_PIECE) + OVERHEAD_SEC)) if last else 0


# --- 경로/캐시 ----------------------------------------------------------------------------------
def uploads_dir(srv) -> Path:
    return Path(srv.lab_dir) / 'uploads'


def cache_dir(srv) -> Path:
    return Path(srv.lab_dir) / 'cache'


def _key(*parts) -> str:
    return hashlib.sha256('\x00'.join(str(p) for p in (*parts, analysis_version())).encode('utf-8')).hexdigest()[:32]


def round_key(sha: str, player: str, round_idx: int, level: str = 'auto') -> str:
    return _key('round', sha, norm(player), round_idx, level)


def agg_key(shas: list[str], player: str) -> str:
    return _key('agg', ','.join(sorted(shas)), norm(player))


CACHE_MAX_BYTES = 200 * 1024 * 1024   # 캐시 크기 상한. 환경변수 LAB_CACHE_MAX_MB(MB) 로 덮어쓴다
_pruned_dirs: set[str] = set()         # 이 프로세스에서 시작 시 정리를 이미 한 캐시 디렉터리


def cache_max_bytes() -> int:
    try:
        return max(0, int(float(os.environ['LAB_CACHE_MAX_MB']) * 1024 * 1024))
    except (KeyError, ValueError):
        return CACHE_MAX_BYTES


def cache_prune(srv, max_bytes: int | None = None, keep: Path | None = None) -> int:
    """상한을 넘으면 마지막 접근(mtime; 히트 시 갱신)이 가장 오래된 항목부터 지운다. keep 은 지우지 않는다. 지운 개수를 돌려준다.
    잠긴 파일(Windows) 등 OSError 는 건너뛴다."""
    limit = cache_max_bytes() if max_bytes is None else max_bytes
    items, total = [], 0
    for fp in cache_dir(srv).glob('*.json'):
        try:
            st = fp.stat()
        except OSError:
            continue
        total += st.st_size
        items.append((st.st_mtime, fp.name, st.st_size, fp))
    removed = 0
    for _, name, size, fp in sorted(items):
        if total <= limit:
            break
        if keep is not None and name == keep.name:
            continue
        try:
            fp.unlink()
        except OSError:
            continue
        total -= size
        removed += 1
    return removed


def _prune_once(srv) -> None:
    k = str(cache_dir(srv))
    if k not in _pruned_dirs:
        _pruned_dirs.add(k)
        cache_prune(srv)


def cache_get(srv, kind: str, key: str):
    """캐시 항목(dict) 또는 None. 없거나 깨졌거나 버전/키가 다르면 None (깨진 파일은 지운다). 히트하면 mtime 을 갱신(LRU)."""
    _prune_once(srv)
    fp = cache_dir(srv) / f'{kind}_{key}.json'
    try:
        doc = json.loads(fp.read_text(encoding='utf-8'))
        if isinstance(doc, dict) and doc.get('key') == key and doc.get('version') == analysis_version() and isinstance(doc.get('data'), dict):
            try:
                os.utime(fp)
            except OSError:
                pass
            return doc['data']
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        pass
    try:
        fp.unlink()
    except OSError:
        pass
    return None


def cache_put(srv, kind: str, key: str, data: dict, max_bytes: int | None = None) -> None:
    d = cache_dir(srv)
    d.mkdir(parents=True, exist_ok=True)
    _prune_once(srv)
    fp = d / f'{kind}_{key}.json'
    tmp = fp.with_name(fp.name + f'.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        tmp.write_text(json.dumps({'key': key, 'version': analysis_version(), 'data': data}, ensure_ascii=False, default=str), encoding='utf-8')
        os.replace(tmp, fp)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return
    cache_prune(srv, max_bytes, keep=fp)


def cache_stats(srv) -> dict:
    n = size = 0
    for fp in cache_dir(srv).glob('*.json'):
        try:
            size += fp.stat().st_size
            n += 1
        except OSError:
            pass
    return {'entries': n, 'bytes': size}


def cache_clear(srv) -> dict:
    before = cache_stats(srv)
    for fp in cache_dir(srv).glob('*'):
        try:
            fp.unlink()
        except OSError:
            pass
    return before


# --- 업로드 검증/저장 ---------------------------------------------------------------------------
class UploadError(ValueError):
    """code: not_json | not_replay (HTTP 400)."""


def inspect_replay(data: bytes) -> dict:
    """바이트가 TETR.IO 리플레이(.ttrm)인지 core.replay 로 확인하고 {players, pieces_by_player} 를 돌려준다."""
    try:
        raw = json.loads(data.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        raise UploadError('not_json') from None
    if not isinstance(raw, dict) or not isinstance((raw.get('replay') or {}).get('rounds'), list):
        raise UploadError('not_replay')
    from core.replay import extract_rounds
    try:
        recs = extract_rounds(raw, '')
    except Exception:
        raise UploadError('not_replay') from None
    pieces: dict[str, list[int]] = {}
    for r in recs:
        p = str(r.source.get('player', ''))
        if p:
            pieces.setdefault(p, []).append(len(r.placements) or NO_EVENT_PIECES)
    if not pieces:
        raise UploadError('not_replay')
    return {'players': list(pieces), 'pieces_by_player': pieces}


def _read_json(fp: Path):
    try:
        v = json.loads(fp.read_text(encoding='utf-8'))
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


def load_meta(srv, fid: str):
    return _read_json(uploads_dir(srv) / f'{fid}.json') if ID_RE.match(str(fid)) else None


def default_player(srv, players: list[str]) -> str:
    """설정/직전 분석의 사용자 이름이 파일에 있으면 그것, 없으면 첫 플레이어."""
    wanted = [(_read_json(Path(srv.lab_dir) / 'settings.json') or {}).get('username'), (_read_json(Path(srv.lab_dir) / 'agg.json') or {}).get('username')]
    for w in wanted:
        for p in players:
            if w and norm(p) == norm(w):
                return p
    return players[0]


def _player_cached(srv, sha: str, player: str, n: int, level: str = 'auto') -> bool:
    return n > 0 and all((cache_dir(srv) / f'round_{round_key(sha, player, i, level)}.json').is_file() for i in range(max(0, n - MAX_UPLOAD_ROUNDS), n))


def save_upload(srv, data: bytes, name: str = '') -> dict:
    info = inspect_replay(data)  # 저장 전에 검증
    sha = hashlib.sha256(data).hexdigest()
    fid = sha[:16]
    d = uploads_dir(srv)
    d.mkdir(parents=True, exist_ok=True)
    fp = d / f'{fid}.ttrm'
    if not fp.is_file() or fp.stat().st_size != len(data):
        tmp = fp.with_name(fp.name + '.tmp')
        tmp.write_bytes(data)
        os.replace(tmp, fp)
    # 표시용 이름: 경로 요소/제어문자 제거 (저장 경로에는 쓰이지 않음)
    disp = re.sub(r'[\x00-\x1f<>"|?*]', '', os.path.basename(str(name).replace('\\', '/')))[:80] or fid + '.ttrm'
    prev = load_meta(srv, fid) or {}
    meta = {'id': fid, 'sha': sha, 'name': disp, 'size': len(data), 'players': info['players'],
            'pieces_by_player': info['pieces_by_player'], 'player': prev.get('player') if prev.get('player') in info['players'] else None}
    (d / f'{fid}.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    dp = meta['player'] or default_player(srv, info['players'])
    per = {}
    for p, pc in info['pieces_by_player'].items():
        hit = _player_cached(srv, sha, p, len(pc))  # 전부 캐시면 거의 즉시 끝나므로 예상 시간도 0
        # 레벨 선택기용: 레벨마다 캐시 여부와 추정이 다르다(최상위 est_seconds/cached 는 'auto' 값 그대로)
        by_level = {lv: {'est_seconds': 0 if c else estimate_seconds(pc, lv), 'cached': c} for lv in LEVEL_CHOICES for c in [_player_cached(srv, sha, p, len(pc), lv)]}
        per[p] = {'rounds': len(pc), 'analyzed_rounds': min(len(pc), MAX_UPLOAD_ROUNDS), 'est_seconds': 0 if hit else estimate_seconds(pc), 'cached': hit, 'by_level': by_level}
    return {'id': fid, 'sha': sha, 'name': disp, 'size': len(data), 'players': info['players'], 'default_player': dp,
            'max_rounds': MAX_UPLOAD_ROUNDS, 'rounds': per[dp]['rounds'], 'est_seconds': per[dp]['est_seconds'], 'cached': per[dp]['cached'], 'per_player': per}


# --- 분석 ---------------------------------------------------------------------------------------
class AnalyzeError(ValueError):
    """HTTP 코드와 함께 올린다 (400 잘못된 입력 / 404 없는 파일 / 409 이미 실행 중)."""

    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def _aggregate(srv, files: list[dict], player: str):
    """Tk GUI 와 같은 경로(parse_local_ttrm -> compute_aggregates_v2). 반환 (agg, 캐시사용여부)."""
    key = agg_key([f['sha'] for f in files], player)
    hit = cache_get(srv, 'agg', key)
    if hit is not None:
        return hit.get('agg'), True
    # 지연 import. 집계에는 그래프가 필요 없으므로 아직 안 불렀다면 matplotlib(느림: 6~20s)을 건너뛴다 (tetrio_coach 가 ImportError 를 허용).
    skip_mpl = 'matplotlib' not in sys.modules
    if skip_mpl:
        sys.modules['matplotlib'] = None
    try:
        import tetrio_coach as tc
    finally:
        if skip_mpl and sys.modules.get('matplotlib', 1) is None:
            del sys.modules['matplotlib']
    rounds = []
    for f in files:
        meta = tc.parse_local_ttrm(f['path'], player)
        rounds += [r for r in meta['rounds'] if tc.normalize_name(r.get('username', '')) == tc.normalize_name(player)]
    agg = lab_bridge.sanitize_json(tc.compute_aggregates_v2(rounds)) if rounds else None
    if agg:
        cache_put(srv, 'agg', key, {'agg': agg})
    return agg, False


def cached_builder(srv, inner, shas: dict, names: dict | None = None, level: str = 'auto'):
    """inner(source, player, round_idx, cb, cancel) 를 캐시로 감싼다. shas: {source 경로: sha256}. names: {source 경로: 표시용 이름} (저장 파일명은 해시라 화면에는 원래 이름을 쓴다)."""
    hits = {'n': 0}

    def build(source, player, round_idx, cb, cancel):
        sha = shas[str(source)]
        key = round_key(sha, player, round_idx, level)
        doc = cache_get(srv, 'round', key)
        if doc is not None and doc.get('schema') == 'replay_compare/1':
            hits['n'] += 1
            srv.set_job(UPLOAD_JOB, cached=hits['n'])
            cb(1.0, 'cache')
            return _show_name(doc, names, source)
        doc = inner(source, player, round_idx, cb, cancel)
        cache_put(srv, 'round', key, doc)
        return _show_name(doc, names, source)
    return build


def _show_name(doc, names, source):
    if names and isinstance(doc.get('source'), dict) and str(source) in names:
        doc['source']['file'] = names[str(source)]
    return doc


def start_analysis(srv, ids, player, builder=None, start_thread: bool = True, level: str = 'auto') -> dict:
    if level not in LEVEL_CHOICES:  # JSON 이 문자열이 아닌 값(리스트 등)이어도 in 은 TypeError 없이 False (튜플 비교)
        raise AnalyzeError(400, 'bad level')
    if not isinstance(ids, list) or not ids or len(ids) > 50 or not all(isinstance(i, str) for i in ids) or not isinstance(player, str) or not player.strip():
        raise AnalyzeError(400, 'bad request')
    files = []
    for fid in dict.fromkeys(ids):
        meta = load_meta(srv, fid)
        if meta is None or not (uploads_dir(srv) / f'{fid}.ttrm').is_file():
            raise AnalyzeError(404, 'no such upload')
        match = next((p for p in meta.get('players', []) if norm(p) == norm(player)), None)
        if match:
            files.append({**meta, 'path': str(uploads_dir(srv) / f'{fid}.ttrm'), 'player': match})
    if not files:
        raise AnalyzeError(400, 'player not in files')
    pname = files[0]['player']
    with srv.jobs_lock:
        cur = srv.jobs.get(UPLOAD_JOB)
        if cur and cur.get('state') == 'running':
            raise AnalyzeError(409, 'analysis already running')
        srv.jobs[UPLOAD_JOB] = {'id': UPLOAD_JOB, 'progress': 0.0, 'stage': 'planning', 'state': 'running', 'total': 0, 'done': 0,
                                'errors': [], 'cached': 0, 'agg_cached': False, 'player': pname, 'started': time.time(),
                                'est_seconds': estimate_seconds([x for f in files for x in f['pieces_by_player'].get(f['player'], [])], level)}
    for f in files:  # 선택 저장
        try:
            m = {k: v for k, v in f.items() if k != 'path'}
            (uploads_dir(srv) / f"{f['id']}.json").write_text(json.dumps(m, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
    ev = threading.Event()
    srv.register_cancel(UPLOAD_JOB, ev)

    def work():
        try:
            agg, agg_hit = None, False
            errors = []
            try:
                agg, agg_hit = _aggregate(srv, files, pname)
            except Exception as e:  # 집계 실패(tkinter 없음 등)가 비교 분석을 막지 않게
                errors.append(f'aggregate: {type(e).__name__}: {e}')
            srv.set_job(UPLOAD_JOB, agg_cached=agg_hit)
            if agg:
                srv.write_data('agg.json', {'schema': 'lab_agg/1', 'username': pname, 'saved': time.strftime('%Y-%m-%d %H:%M:%S'),
                                            'agg': agg, 'sources': [f['path'] for f in files]})
            jobs = []
            for f in files:  # 라운드 수는 업로드 때 core.replay 로 확정(meta) -> 여기서 다시 추출하지 않는다
                n = len(f['pieces_by_player'].get(f['player'], []))
                for j in lab_bridge.plan_jobs([f['path']], pname, MAX_UPLOAD_ROUNDS, extract=lambda s, u, n=n: [None] * n)[0]:
                    pn = lab_bridge.slug(pname)
                    j['id'] = f"{f['id']}_{pn}_{hashlib.sha1(norm(pname).encode('utf-8')).hexdigest()[:4]}_r{j['round_idx']}"
                    j['title'] = f"{f['name']} · {pname} · R{j['round_idx'] + 1}"
                    if level != 'auto':  # auto 는 예전 id/제목 그대로(기존 결과 호환), 고정 레벨은 접미사로 서로 덮어쓰지 않는다 (id 문자는 DATA_NAME_RE 허용)
                        j['id'] += f'_{level}'
                        j['title'] += f' · {level}'
                        j['level'] = level
                    jobs.append(j)
            jobs = jobs[-MAX_UPLOAD_ROUNDS:]
            srv.set_job(UPLOAD_JOB, total=len(jobs), result_ids=[j['id'] for j in jobs])
            inner = builder or (lab_bridge.default_builder if level == 'auto' else functools.partial(lab_bridge.default_builder, level=level))
            b = cached_builder(srv, inner, {f['path']: f['sha'] for f in files}, {f['path']: f['name'] for f in files}, level)
            lab_bridge.run_analysis(srv, jobs, pname, b, ev, job_id=UPLOAD_JOB, pre_errors=errors)
        except Exception as e:
            srv.set_job(UPLOAD_JOB, state='error', stage='failed', errors=[f'{type(e).__name__}: {e}'])

    if start_thread:
        threading.Thread(target=work, name='lab-upload-analysis', daemon=True).start()
    return {'job': UPLOAD_JOB, 'player': pname, 'files': len(files)}

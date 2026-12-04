"""Tkinter 앱 <-> Build Lab 서버 연결 로직 (tkinter 비의존: 가짜 tk 없이 단위 테스트 가능).

흐름 (tetrio_coach.py 의 GUI 클래스가 호출):
  분석 스레드가 끝나면   remember(agg, username, local_files=..., online_records=...)
  "Build Lab 열기" 클릭   open_lab(lang, open_url)  ->  서버 기동(싱글턴) + agg.json 기록 + (필요 시) 비교 분석 daemon 스레드 + 브라우저 열기
비교 분석은 solver.compare.build_replay_compare(source, player, round_idx, progress_cb, cancel_event) 를 라운드별로 호출하고
결과를 lab_dir/replay_compare_<id>.json + index.json 으로 기록한다. 진행률은 server.set_job("analysis", ...) 로 웹이 폴링한다.
모든 파일 입출력은 pathlib + utf-8. 이 모듈의 어떤 실패도 호출한 GUI 의 기존 기능에 영향을 주지 않도록 호출 측이 try/except 한다.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

import lab_server

JOB_ID = 'analysis'
MAX_ROUNDS = 6        # 최근 N 라운드만 분석 (봇 탐색은 느리다)
MAX_ONLINE_SOURCES = 10

_lock = threading.Lock()
_state: dict = {'agg': None, 'username': '', 'sources': [], 'thread': None, 'cancel': None, 'lab_dir': None, 'started_key': None}


# --- 순수 함수 (테스트 대상) ---------------------------------------------------------------
def slug(text: str) -> str:
    """파일/ID 안전 문자열 ([A-Za-z0-9_.-] 만). 한글 등은 '_' 로 치환되므로 충돌은 make_id 의 해시가 막는다."""
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', str(text)).strip('._-')[:40] or 'x'


def make_id(source: str | Path, round_idx: int) -> str:
    p = Path(source)
    h = hashlib.sha1(str(p).encode('utf-8')).hexdigest()[:6]
    return f'{slug(p.stem)}_{h}_r{round_idx}'


def sanitize_json(obj):
    """JSON 직렬화 불가 값(numpy 등)을 문자열로 바꿔 정규화."""
    return json.loads(json.dumps(obj, ensure_ascii=False, default=str))


def save_online_records(records: list, lab_dir: Path, limit: int = MAX_ONLINE_SOURCES) -> list[Path]:
    """온라인 기록(dict)을 lab_dir/src 에 임시 저장하고 경로를 돌려준다 (최근 limit 개). 솔버는 파일 경로를 입력으로 받는다."""
    d = Path(lab_dir) / 'src'
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for i, rec in enumerate(list(records)[-limit:]):
        if not isinstance(rec, dict):
            continue
        rid = rec.get('replayid') or rec.get('_id') or f'online{i}'
        p = d / f'online_{slug(rid)}.ttrm'
        p.write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
        out.append(p)
    return out


def plan_jobs(sources, username: str, limit: int = MAX_ROUNDS, extract=None) -> tuple[list[dict], list[str]]:
    """소스 파일들에서 username 의 라운드를 찾아 분석 작업 목록(최근 limit 개)을 만든다. 반환: (jobs, errors)."""
    if extract is None:
        from core.replay import extract_rounds as extract  # 지연 import
    jobs, errors = [], []
    for src in sources:
        try:
            recs = extract(str(src), username)
        except Exception as e:  # 한 파일이 깨져도 나머지는 진행
            errors.append(f'{Path(src).name}: {e}')
            continue
        for ri in range(len(recs)):
            jobs.append({'source': str(src), 'round_idx': ri, 'id': make_id(src, ri),
                         'title': f'{Path(src).stem} · R{ri + 1}'})
    return jobs[-limit:], errors


def default_builder(source, player, round_idx, progress_cb, cancel_event, level='auto'):
    from solver.compare import build_replay_compare  # 지연 import (무거움)
    return build_replay_compare(source, player, round_idx, progress_cb, cancel_event, 'fast', level=level)


def _read_index(lab_dir: Path) -> dict:
    fp = Path(lab_dir) / 'index.json'
    try:
        doc = json.loads(fp.read_text(encoding='utf-8'))
        if isinstance(doc, dict) and isinstance(doc.get('items'), list):
            return doc
    except (OSError, ValueError):
        pass
    return {'schema': 'lab_index/1', 'items': []}


def run_analysis(srv, jobs: list[dict], username: str, builder, cancel_event: threading.Event, job_id: str = JOB_ID,
                 pre_errors: list[str] | None = None) -> None:
    """작업 목록을 순서대로 실행한다 (분석 스레드에서 호출). 라운드 하나가 끝날 때마다 index.json 을 갱신한다."""
    n = len(jobs)
    errors = list(pre_errors or [])
    srv.set_job(job_id, state='running', progress=0.0, stage='start', total=n, done=0, errors=errors)
    index = _read_index(srv.lab_dir)
    ok = 0
    for k, job in enumerate(jobs):
        if cancel_event.is_set():
            srv.set_job(job_id, state='cancelled', errors=errors)
            return

        def cb(frac, stage, k=k):
            srv.set_job(job_id, progress=min(1.0, (k + float(frac)) / n), stage=f'{k + 1}/{n} {stage}', done=k)

        try:
            doc = builder(job['source'], username, job['round_idx'], cb, cancel_event)
        except Exception as e:
            if cancel_event.is_set():
                srv.set_job(job_id, state='cancelled', errors=errors)
                return
            errors.append(f"{job['title']}: {type(e).__name__}: {e}")
            srv.set_job(job_id, errors=errors)
            continue
        srv.write_data(f"replay_compare_{job['id']}.json", doc)
        index['items'] = [it for it in index['items'] if it.get('id') != job['id']] + [
            {'id': job['id'], 'title': job['title'], 'source': Path(job['source']).name, 'round': job['round_idx'] + 1,
             'created': time.strftime('%Y-%m-%d %H:%M:%S'), **({'level': job['level']} if job.get('level') else {})}]
        srv.write_data('index.json', index)
        ok += 1
        srv.set_job(job_id, progress=(k + 1) / n, done=k + 1)
    failed = bool(errors) and ok == 0  # 하나도 성공 못 했으면 error, 일부만 실패하면 done + errors
    srv.set_job(job_id, state='error' if failed else 'done', progress=1.0, stage='done', errors=errors)


# --- 상태/진입점 ---------------------------------------------------------------------------
def remember(agg: dict, username: str, local_files=None, online_records=None, lab_dir: Path | None = None) -> None:
    """분석 완료 시 호출. 원본 소스(로컬 .ttrm 경로 목록 / 온라인 기록의 임시 저장 경로)와 agg 를 보관한다."""
    lab_dir = Path(lab_dir) if lab_dir else lab_server.default_lab_dir()
    sources = [Path(p) for p in (local_files or [])]
    if online_records:
        sources += save_online_records(online_records, lab_dir)
    with _lock:
        _state.update(agg=sanitize_json(agg) if agg else None, username=username or '', sources=sources, lab_dir=lab_dir)


def open_lab(lang: str, open_url, lab_dir: Path | None = None, builder=None, start_thread: bool = True, server=None) -> dict:
    """서버를 (싱글턴으로) 띄우고 agg.json 을 기록, 분석 스레드를 시작한 뒤 브라우저를 연다. GUI 스레드에서 불려도 빠르게 반환한다."""
    with _lock:
        lab_dir = Path(lab_dir) if lab_dir else (_state['lab_dir'] or lab_server.default_lab_dir())
        agg, username, sources = _state['agg'], _state['username'], list(_state['sources'])
        key = (username, tuple(str(p) for p in sources))
        # 같은 소스는 한 번만 분석한다 (버튼을 여러 번 눌러도 재실행하지 않음). 새 분석(remember)이 소스를 바꾸면 다시 시작한다.
        running = (_state['thread'] is not None and _state['thread'].is_alive()) or _state['started_key'] == key
    srv = server or lab_server.ensure_started(lab_dir=lab_dir)
    if agg:
        srv.write_data('agg.json', {'schema': 'lab_agg/1', 'username': username, 'saved': time.strftime('%Y-%m-%d %H:%M:%S'), 'agg': agg,
                                 'sources': [str(p) for p in sources]})  # 추천의 큐 커버리지가 큐를 다시 뽑는 데 쓴다
    started = 0
    if start_thread and sources and username and not running:
        ev = threading.Event()
        srv.register_cancel(JOB_ID, ev)

        def work():
            try:
                jobs, errs = plan_jobs(sources, username)
                srv.set_job(JOB_ID, total=len(jobs))
                run_analysis(srv, jobs, username, builder or default_builder, ev, pre_errors=errs)
            except Exception as e:  # 어떤 실패도 스레드 밖으로 새지 않게
                srv.set_job(JOB_ID, state='error', stage='failed', errors=[f'{type(e).__name__}: {e}'])

        srv.set_job(JOB_ID, state='running', progress=0.0, stage='planning', total=0, done=0, errors=[])
        th = threading.Thread(target=work, name='lab-analysis', daemon=True)
        with _lock:
            _state['thread'], _state['cancel'], _state['started_key'] = th, ev, key
        th.start()
        started = 1
    url = f"{srv.url_with_token}&lang={lang}#/"
    open_url(url)
    return {'url': url, 'has_agg': bool(agg), 'analysis_started': bool(started), 'sources': len(sources)}


def wait_idle(timeout: float = 60.0) -> bool:
    """(테스트용) 분석 스레드가 끝날 때까지 기다린다."""
    with _lock:
        th = _state['thread']
    if th is not None:
        th.join(timeout)
        return not th.is_alive()
    return True


def reset_for_tests() -> None:
    with _lock:
        _state.update(agg=None, username='', sources=[], thread=None, cancel=None, lab_dir=None, started_key=None)

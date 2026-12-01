"""Build Lab 로컬 웹 서버 (stdlib만 사용, 127.0.0.1 전용).

사용:
    python lab_server.py [--port N] [--lab-dir DIR] [--no-browser]   # 단독 실행
    srv = lab_server.start(); srv.url_with_token                      # 코드에서 (테스트/Tkinter)
    srv = lab_server.ensure_started()                                 # 프로세스 싱글턴 (Tkinter 버튼용)

보안: 모든 요청의 Host 검사(DNS rebinding 방어), /api·/data·/builds.json 은 세션 토큰 필요,
POST 는 Origin 검사. CORS 헤더는 내보내지 않는다. 정적 파일(webapp/)은 토큰 없이 읽기 전용.
"""

from __future__ import annotations

import argparse
import hmac
import json
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from _paths import get_base_dir

# Windows 레지스트리의 잘못된 MIME 매핑(.js -> text/plain 등)에 의존하지 않는다 (ES module 로드 실패 방지).
MIME = {
    '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
    '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml',
    '.png': 'image/png', '.ico': 'image/x-icon', '.txt': 'text/plain; charset=utf-8',
    '.woff2': 'font/woff2',
}
MAX_BODY = 1_000_000
BOT_RESULT_MAX = 8_000_000  # /api/bot_commit (웹워커 봇 결과: 고스트 수열 + 수마다 힌트 노드)
UPLOAD_MAX = 16 * 1024 * 1024  # /api/upload 상한 (실제 리그 리플레이는 0.3~3 MB)
MAX_VIDEO = 64_000_000  # /api/convert 입력(WebM) 상한
CONVERT_TIMEOUT = 120
# 사용자 입력은 형식 키(gif|mp4)뿐이고 인자는 고정. 파일명은 cwd(임시 폴더) 기준 상대 경로로 인코딩 문제를 피한다.
_FF_COMMON = ['-nostdin', '-y', '-loglevel', 'error', '-i', 'in.webm']
CONVERT = {
    'gif': ('image/gif', ['-vf', 'fps=12,split[a][b];[a]palettegen[p];[b][p]paletteuse', '-loop', '0', 'out.gif']),
    'mp4': ('video/mp4', ['-an', '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                          '-movflags', '+faststart', 'out.mp4']),
}


def ffmpeg_path() -> str | None:
    return shutil.which('ffmpeg')


def convert_webm(data: bytes, fmt: str) -> bytes:
    """WebM -> gif|mp4 (시스템 ffmpeg). 실패하면 RuntimeError."""
    exe = ffmpeg_path()
    if exe is None:
        raise RuntimeError('ffmpeg not found')
    ctype, args = CONVERT[fmt]
    with tempfile.TemporaryDirectory(prefix='tetrio_lab_') as td:
        d = Path(td)
        (d / 'in.webm').write_bytes(data)
        try:
            r = subprocess.run([exe, *_FF_COMMON, *args], cwd=td, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, timeout=CONVERT_TIMEOUT, shell=False)
        except subprocess.TimeoutExpired:
            raise RuntimeError('ffmpeg timeout') from None
        out = d / args[-1]
        if r.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
            raise RuntimeError('ffmpeg failed: ' + r.stderr.decode('utf-8', 'replace')[-200:].strip())
        return out.read_bytes()
DATA_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.json$')
LANGS = ('ko', 'en', 'zh', 'ja')
DEFAULT_INDEX = {'schema': 'lab_index/1', 'items': []}


def default_lab_dir() -> Path:
    return Path.home() / '.tetrio_coach' / 'lab'


class LabServer:
    """start()가 돌려주는 핸들. 테스트는 이 객체만 쓰면 된다."""

    def __init__(self, httpd: ThreadingHTTPServer, thread: threading.Thread, token: str,
                 lab_dir: Path, web_dir: Path, builds_dir: Path, locale_dir: Path, discovered: Path):
        self.httpd, self.thread, self.token = httpd, thread, token
        self.lab_dir, self.web_dir, self.builds_dir, self.locale_dir = lab_dir, web_dir, builds_dir, locale_dir
        self.discovered = discovered  # solver/discovered_builds.json (읽기 전용, 일반 builds 와 분리)
        self.port = httpd.server_address[1]
        self.jobs: dict[str, dict] = {}
        self.jobs_lock = threading.Lock()
        self.cancels: dict[str, threading.Event] = {}  # job_id -> 분석 스레드가 확인하는 취소 이벤트

    @property
    def url(self) -> str:
        return f'http://127.0.0.1:{self.port}/'

    @property
    def url_with_token(self) -> str:
        return f'{self.url}?t={self.token}'

    # --- 테스트/Tkinter 훅 -------------------------------------------------
    def write_data(self, name: str, obj) -> Path:
        """lab_dir 에 JSON 기록 (replay_compare_<id>.json, index.json 등)."""
        if not DATA_NAME_RE.match(name):
            raise ValueError(f'bad data name: {name}')
        self.lab_dir.mkdir(parents=True, exist_ok=True)
        p = self.lab_dir / name
        p.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        return p

    def set_job(self, job_id: str, **fields) -> None:
        """분석 스레드가 진행률을 갱신 (progress 0~1, stage 문자열, state running|done|error|cancelled)."""
        with self.jobs_lock:
            self.jobs.setdefault(job_id, {'id': job_id, 'progress': 0.0, 'stage': '', 'state': 'running'}).update(fields)

    def register_cancel(self, job_id: str, event: threading.Event) -> None:
        with self.jobs_lock:
            self.cancels[job_id] = event

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


SURVEY_ATTRS = ('tspin', 'tsd', 'tst', 'pc', 'quad', 'combo', 'defense', 'stacking', 'hold_needed')
SURVEY_GOALS = ('apm', 'vs', 'pc', 'consistency', 'fun')


def clean_survey(body: dict) -> dict:
    """설문 입력 검증(신뢰 경계): 알려진 값만 통과시킨다. 반환 키: prefs, avoid, goal, memorization_max, hold_ok."""
    out: dict = {}
    for k in ('prefs', 'avoid'):
        v = body.get(k) or []
        if not isinstance(v, list) or any(x not in SURVEY_ATTRS for x in v):
            raise ValueError(f'bad {k}')
        out[k] = sorted(set(v))
    g = body.get('goal')
    if g is not None and g not in SURVEY_GOALS:
        raise ValueError('bad goal')
    out['goal'] = g
    m = body.get('memorization_max')
    if m is not None and (isinstance(m, bool) or not isinstance(m, int) or not 1 <= m <= 5):
        raise ValueError('bad memorization_max')
    out['memorization_max'] = m
    h = body.get('hold_ok')
    if h is not None and not isinstance(h, bool):
        raise ValueError('bad hold_ok')
    out['hold_ok'] = h
    return out


def _make_handler(srv_ref: list):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'TetrioLab/1'

        def log_message(self, *args):  # PyInstaller console=False 에서 stderr 가 None 이라 반드시 no-op
            pass

        # --- 공통 ----------------------------------------------------------
        @property
        def lab(self) -> LabServer:
            return srv_ref[0]

        def _send(self, code: int, body: bytes, ctype: str, nocache: bool = True) -> None:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store' if nocache else 'max-age=60')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode('utf-8'), MIME['.json'])

        def _err(self, code: int, msg: str) -> None:
            self._json(code, {'error': msg})

        def _host_ok(self) -> bool:
            host = (self.headers.get('Host') or '').lower()
            return host in (f'127.0.0.1:{self.lab.port}', f'localhost:{self.lab.port}')

        def _origin_ok(self) -> bool:
            origin = self.headers.get('Origin')
            return origin is None or origin.lower() in (
                f'http://127.0.0.1:{self.lab.port}', f'http://localhost:{self.lab.port}')

        def _token_ok(self, query: dict) -> bool:
            tok = self.headers.get('X-Lab-Token') or (query.get('t') or [''])[0]
            return hmac.compare_digest(tok.encode('utf-8'), self.lab.token.encode('utf-8'))

        def _drain(self, cap: int = 2 * UPLOAD_MAX) -> None:
            """거절 응답 전에 (상한 내에서) 요청 본문을 비운다. 안 비우면 Windows 에서 닫힐 때 RST 로 응답이 유실된다."""
            self.close_connection = True
            try:
                left = int(self.headers.get('Content-Length') or 0)
                if self.command != 'POST' or left <= 0 or left > cap or self._body_read:
                    return
                self.connection.settimeout(1.0)  # 헤더만 보내고 멈춘 클라이언트에 오래 묶이지 않는다
                while left > 0:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk:
                        break
                    left -= len(chunk)
            except (OSError, ValueError):
                pass

        _body_read = False

        def _read_body(self, limit: int = MAX_BODY) -> bytes | None:
            self._body_read = True
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                return None
            if n < 0 or n > limit:
                return None
            return self.rfile.read(n)

        # --- 라우팅 --------------------------------------------------------
        def _dispatch(self, method: str) -> None:
            try:
                if not self._host_ok():
                    self._drain()
                    return self._err(403, 'bad host')
                u = urllib.parse.urlsplit(self.path)
                path, query = urllib.parse.unquote(u.path), urllib.parse.parse_qs(u.query)
                if method == 'POST' and not self._origin_ok():
                    self._drain()
                    return self._err(403, 'bad origin')
                protected = (path.startswith(('/api/', '/data/')) and path != '/api/locale') or path in ('/builds.json', '/discovered_builds.json')
                if protected and not self._token_ok(query):
                    self._drain()
                    return self._err(401, 'bad token')
                if path.startswith('/api/'):
                    return self._api(method, path, query)
                if path.startswith('/data/'):
                    return self._data(path[len('/data/'):])
                if path == '/builds.json':
                    return self._file(self.lab.builds_dir / 'builds.json', ctype=MIME['.json'], missing_json=True)
                if method == 'GET' and path == '/discovered_builds.json':
                    return self._file(self.lab.discovered, ctype=MIME['.json'], missing_json=True)
                if method == 'POST':
                    self._drain()
                    return self._err(405, 'method not allowed')
                return self._static(path)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:  # 서버 스레드가 죽지 않게
                try:
                    self._err(500, f'{type(e).__name__}: {e}')
                except Exception:
                    pass

        def do_GET(self):
            self._dispatch('GET')

        def do_HEAD(self):
            self._dispatch('GET')

        def do_POST(self):
            self._dispatch('POST')

        # --- 정적 ----------------------------------------------------------
        def _static(self, path: str) -> None:
            rel = path.lstrip('/') or 'index.html'
            parts = rel.split('/')
            if any(p in ('', '..') or '\\' in p or ':' in p or p.startswith('.') for p in parts):
                return self._err(404, 'not found')
            root = self.lab.web_dir.resolve()
            fp = (root / rel).resolve()
            if root not in fp.parents or not fp.is_file():
                return self._err(404, 'not found')
            self._file(fp)

        def _file(self, fp: Path, ctype: str | None = None, missing_json: bool = False) -> None:
            if not fp.is_file():
                return self._err(404, 'not found') if not missing_json else self._json(404, {'error': 'not found'})
            ctype = ctype or MIME.get(fp.suffix.lower(), 'application/octet-stream')
            self._send(200, fp.read_bytes(), ctype)

        # --- /data/<name>.json (lab_dir) ------------------------------------
        def _data(self, name: str) -> None:
            if not DATA_NAME_RE.match(name):
                return self._err(404, 'not found')
            fp = self.lab.lab_dir / name
            if name == 'index.json' and not fp.is_file():
                return self._json(200, DEFAULT_INDEX)
            self._file(fp, ctype=MIME['.json'], missing_json=True)

        # --- /api ----------------------------------------------------------
        def _api(self, method: str, path: str, query: dict) -> None:
            if path == '/api/ping':
                return self._json(200, {'ok': True, 'name': 'tetrio-lab', 'port': self.lab.port,
                                        'ffmpeg': ffmpeg_path() is not None})
            import lab_upload  # 지연 import: lab_upload -> lab_bridge -> lab_server 순환을 피한다
            if path == '/api/upload' and method == 'POST':
                return self._upload((query.get('name') or [''])[0])
            if path == '/api/analyze' and method == 'POST':
                return self._analyze(self._parse_obj(self._read_body()))
            if path.startswith('/api/bot_input/') and method == 'GET':
                return self._bot(lambda: lab_upload.bot_input(self.lab, path[len('/api/bot_input/'):]))
            if path.startswith('/api/bot_commit/') and method == 'POST':
                body = self._parse_obj(self._read_body(BOT_RESULT_MAX))
                if body is None:
                    return self._err(400, 'bad json')
                return self._bot(lambda: lab_upload.bot_commit(self.lab, path[len('/api/bot_commit/'):], body))
            if path == '/api/cache' and method == 'GET':
                return self._json(200, lab_upload.cache_stats(self.lab))
            if path == '/api/cache/clear' and method == 'POST':
                self._read_body()
                return self._json(200, {'ok': True, 'cleared': lab_upload.cache_clear(self.lab)})
            if path == '/api/convert' and method == 'POST':
                return self._convert((query.get('fmt') or [''])[0])
            if path == '/api/locale' and method == 'GET':
                return self._locale((query.get('lang') or ['ko'])[0])
            if path == '/api/settings':
                fp = self.lab.lab_dir / 'settings.json'
                if method == 'GET':
                    return self._json(200, json.loads(fp.read_text(encoding='utf-8')) if fp.is_file() else {})
                body = self._read_body()
                obj = self._parse_obj(body)
                if obj is None:
                    return self._err(400, 'bad json')
                self.lab.write_data('settings.json', obj)
                return self._json(200, {'ok': True})
            if path == '/api/practice_result' and method == 'POST':
                obj = self._parse_obj(self._read_body())
                if obj is None:
                    return self._err(400, 'bad json')
                d = self.lab.lab_dir / 'practice_results'
                d.mkdir(parents=True, exist_ok=True)
                name = time.strftime('%Y%m%d_%H%M%S') + f'_{secrets.token_hex(2)}.json'
                (d / name).write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
                return self._json(200, {'ok': True, 'name': name})
            if path.startswith('/api/jobs/') and path.endswith('/cancel') and method == 'POST':
                with self.lab.jobs_lock:
                    ev = self.lab.cancels.get(path[len('/api/jobs/'):-len('/cancel')])
                if ev is None:
                    return self._err(404, 'no such job')
                ev.set()
                with self.lab.jobs_lock:  # 브라우저 봇 경로: 작업 스레드가 없어 취소 상태를 여기서 확정한다
                    job = self.lab.jobs.get(path[len('/api/jobs/'):-len('/cancel')])
                    if job and job.get('state') == 'awaiting_client':
                        job['state'] = 'cancelled'
                return self._json(200, {'ok': True})
            if path == '/api/recommend/status' and method == 'GET':
                return self._json(200, self._agg_status())
            if path == '/api/recommend' and method == 'POST':
                return self._recommend(self._parse_obj(self._read_body()))
            if path == '/api/jobs' and method == 'GET':  # 목록은 항상 200 (작업이 없을 때 브라우저 콘솔에 404 가 찍히지 않게)
                with self.lab.jobs_lock:
                    return self._json(200, {'jobs': {k: dict(v) for k, v in self.lab.jobs.items()}})
            if path.startswith('/api/jobs/') and method == 'GET':
                with self.lab.jobs_lock:
                    job = self.lab.jobs.get(path[len('/api/jobs/'):])
                    job = dict(job) if job else None
                return self._json(200, job) if job else self._err(404, 'no such job')
            self._err(404, 'no such api')

        def _upload(self, name: str) -> None:
            """원시 본문(.ttrm JSON) 하나를 받아 검증 후 lab_dir/uploads 에 저장. 이름은 표시용일 뿐 경로에 쓰지 않는다."""
            import lab_upload
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if n <= 0:
                self._drain()
                return self._err(400, 'empty body')
            if n > UPLOAD_MAX:
                self._drain()
                return self._err(413, 'too large')
            body = self._read_body(UPLOAD_MAX)
            if body is None or len(body) != n:
                return self._err(400, 'bad body')
            try:
                out = lab_upload.save_upload(self.lab, body, name)
            except lab_upload.UploadError as e:
                return self._err(400, str(e))
            except OSError as e:
                return self._err(500, f'save failed: {e}')
            self._json(200, out)

        def _bot(self, fn) -> None:
            import lab_upload
            try:
                self._json(200, fn())
            except lab_upload.AnalyzeError as e:
                self._err(e.code, str(e))

        def _analyze(self, body) -> None:
            import lab_upload
            if body is None:
                return self._err(400, 'bad json')
            try:
                out = lab_upload.start_analysis(self.lab, body.get('ids'), body.get('player'), engine=body.get('engine') or 'python')
            except lab_upload.AnalyzeError as e:
                return self._err(e.code, str(e))
            self._json(200, out)

        def _convert(self, fmt: str) -> None:
            if fmt not in CONVERT:
                return self._err(400, 'bad format')
            if ffmpeg_path() is None:
                return self._err(501, 'ffmpeg not available')
            body = self._read_body(MAX_VIDEO)
            if not body:
                return self._err(400, 'bad body')
            try:
                out = convert_webm(body, fmt)
            except RuntimeError as e:
                return self._err(500, str(e))
            self._send(200, out, CONVERT[fmt][0])

        @staticmethod
        def _parse_obj(body: bytes | None):
            if body is None:
                return None
            try:
                obj = json.loads(body.decode('utf-8'))
            except (ValueError, UnicodeDecodeError):
                return None
            return obj if isinstance(obj, dict) else None

        # --- 추천 (recommender 는 요청 시점에 지연 import: 서버 기동은 training/sklearn 에 의존하지 않는다) ---------
        def _load_agg(self):
            fp = self.lab.lab_dir / 'agg.json'
            if not fp.is_file():
                return None
            try:
                doc = json.loads(fp.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return None
            return doc if isinstance(doc, dict) and isinstance(doc.get('agg'), dict) else None

        def _agg_status(self) -> dict:
            doc = self._load_agg()
            return {'has_agg': doc is not None, 'username': (doc or {}).get('username', ''), 'saved': (doc or {}).get('saved')}

        def _queue_coverage(self, doc):
            """agg.json 의 sources(.ttrm 경로)에서 최근 판들의 큐를 뽑아 빌드별 가능 비율을 계산. 큐가 없으면 (None, None, 사유)."""
            from core.replay import extract_rounds
            from recommender.recommend import load_builds_v1
            from solver.queue_fit import MAX_QUEUES, queue_fit
            queues = []
            for src in doc.get('sources') or []:
                try:
                    queues += [r.queue for r in extract_rounds(str(src), doc.get('username', ''))]
                except Exception:  # 지워졌거나 깨진 파일은 건너뛴다
                    continue
            queues = queues[-MAX_QUEUES:]
            if not queues:
                return None, None, {'active': False, 'n_queues': 0, 'reason': 'no replay queues available'}
            cov, meta = queue_fit(load_builds_v1()['builds'], queues)
            return cov, meta, {'active': True, 'n_queues': meta['n'], 'n_builds': len(cov), 'max_queues': MAX_QUEUES}

        def _recommend(self, body) -> None:
            doc = self._load_agg()
            if doc is None:
                return self._err(409, 'no analysis data')
            if body is None:
                return self._err(400, 'bad json')
            try:
                survey = clean_survey(body)
            except ValueError as e:
                return self._err(400, str(e))
            try:
                from recommender import recommend
                qcov, qmeta, qinfo = self._queue_coverage(doc)
                res = recommend(doc['agg'], survey, qcov, top_n=5, username=doc.get('username', ''), queue_meta=qmeta)
            except Exception as e:
                return self._err(500, f'recommend failed: {type(e).__name__}: {e}')
            res['queue_info'] = qinfo
            res['survey'] = survey
            return self._json(200, res)

        def _locale(self, lang: str) -> None:
            """lab.* 키만 반환. Tkinter t()와 같은 규칙: 요청 언어 -> ko 폴백."""
            if lang not in LANGS:
                lang = 'ko'

            def load(code: str) -> dict:
                try:
                    return json.loads((self.lab.locale_dir / f'{code}.json').read_text(encoding='utf-8'))
                except Exception:
                    return {}
            out = {k: v for k, v in load('ko').items() if k.startswith('lab.')}
            if lang != 'ko':
                out.update({k: v for k, v in load(lang).items() if k.startswith('lab.')})
            self._json(200, {'lang': lang, 'strings': out})

    return Handler


def start(host: str = '127.0.0.1', port: int = 0, lab_dir: Path | str | None = None,
          web_dir: Path | str | None = None, builds_dir: Path | str | None = None,
          locale_dir: Path | str | None = None, token: str | None = None,
          discovered_path: Path | str | None = None) -> LabServer:
    """서버를 데몬 스레드로 기동. port=0 이면 임시 포트."""
    if host != '127.0.0.1':
        raise ValueError('Build Lab 서버는 127.0.0.1 에만 바인딩한다')
    base = get_base_dir()
    ref: list = []
    httpd = ThreadingHTTPServer((host, port), _make_handler(ref))
    httpd.daemon_threads = True
    th = threading.Thread(target=httpd.serve_forever, name='lab-server', daemon=True)
    srv = LabServer(httpd, th, token or secrets.token_urlsafe(16),
                    Path(lab_dir) if lab_dir else default_lab_dir(),
                    Path(web_dir) if web_dir else base / 'webapp',
                    Path(builds_dir) if builds_dir else base / 'data' / 'builds',
                    Path(locale_dir) if locale_dir else base / 'locales',
                    Path(discovered_path) if discovered_path else base / 'solver' / 'discovered_builds.json')
    ref.append(srv)
    th.start()
    return srv


_singleton: LabServer | None = None
_singleton_lock = threading.Lock()


def ensure_started(**kwargs) -> LabServer:
    """프로세스당 하나만 기동 (Tkinter 가 언어 변경으로 창을 재생성해도 유지)."""
    global _singleton
    with _singleton_lock:
        if _singleton is None:
            _singleton = start(**kwargs)
        return _singleton


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description='Build Lab 로컬 서버')
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--lab-dir', default=None)
    ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('--mock', action='store_true', help='열 때 목업 비교 화면(#/compare/mock)으로 이동')
    a = ap.parse_args(argv)
    srv = start(port=a.port, lab_dir=a.lab_dir)
    url = srv.url_with_token + ('#/compare/mock' if a.mock else '')
    print(url, flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == '__main__':
    main()

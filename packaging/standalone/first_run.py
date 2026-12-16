"""First start on a fresh set of Compose volumes. Never mounted in the regular API."""
from contextlib import suppress
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
from urllib.parse import urlsplit

STATE = Path('/state')
PRIVATE = Path('/provider')
PG_PASSWORD = Path('/pg/password')
DSN = Path('/database/dsn')
RUNTIME = 10001  # the uid and gid of memory-api, memory-worker and inference
READY = STATE / 'installed.json'
PENDING = STATE / 'installing.json'
CODE = Path('/tmp/kairos-setup-code')
MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9./:_-]{0,159}')
SEAL_WAIT = 300  # seconds the API waits for the `seal` job before it stops (and its restart policy tries again)
# The only settings the setup writes to installed.json and the only ones `main` turns into the environment of api and worker (T-100 S2-1).
SETTINGS = ('MEMORY_ALLOWED_ORIGINS', 'MEMORY_COOKIE_SECURE', 'MEMORY_LLM_MODEL', 'MEMORY_EXTRACT_ENABLED', 'MEMORY_CORPUS_ANSWER')
SEAL_MARK = 'sealed'  # written by root in the settings volume as the last step of `seal_state` (fix2 of T-100)


def atomic(path, value, mode=0o644, uid=None):
    tmp = path.with_suffix('.tmp')
    # A previous interrupted write may have left a read-only temporary file.
    tmp.unlink(missing_ok=True)
    with tmp.open('x', encoding='utf-8') as file:
        os.fchmod(file.fileno(), mode)
        file.write(value)
        file.flush()
        os.fsync(file.fileno())
        if uid is not None:
            os.fchown(file.fileno(), uid, uid)
    tmp.replace(path)


def seal_provider():
    """After the first-run setup, the provider volume becomes read-only for the runtime: root owns it and the runtime group only reads it. memory-api keeps the mount
    (Compose cannot drop it once the setup is done) but can no longer change the private settings that inference uses. Owner first: root may then change the modes
    without CAP_FOWNER. The `seal` job runs it as soon as the setup ends and `prepare` at every start.

    The runtime owned the folder until the first line, so it may have left a link in place of `generation.json`: nothing here follows links (CWE-59), and anything
    but the single regular file the setup wrote stops the seal. Once root owns the folder (0550), the runtime can no longer swap its entries."""
    os.chown(PRIVATE, 0, RUNTIME, follow_symlinks=False)
    os.chmod(PRIVATE, 0o550)
    settings = PRIVATE / 'generation.json'
    try:
        info = os.lstat(settings)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SystemExit('Refusing to seal the provider volume: generation.json is not a regular file (a link or a folder). '
                         'Something other than the setup changed the volume; inspect it before starting Kairos.')
    os.chown(settings, 0, RUNTIME, follow_symlinks=False)
    os.chmod(settings, 0o440)


def _state_entries():
    """Every entry of the settings volume, in order; SystemExit, naming it, for the first one that is not a single regular file (a link, a hard link or a folder)."""
    entries = []
    for name in sorted(os.listdir(STATE)):
        entry = STATE / name
        info = os.lstat(entry)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise SystemExit(f'Refusing to seal the settings volume: {name} is not a regular file (a link or a folder). '
                             'Something other than the setup changed the volume; inspect it before starting Kairos.')
        entries.append(entry)
    return entries


def seal_state():
    """T-100 S2-1: the settings volume holds installed.json, the environment of api and worker, and the origin that memory-mcp trusts. The setup wrote it as the
    runtime; afterwards root owns it and nobody writes it, so a compromised memory-api can neither change those settings nor hide installed.json to make the next
    start reopen the volumes. Everyone still reads it (the web proxy runs as another uid). Same rules as `seal_provider`: owner first and no links followed.

    fix2 of T-100: every entry is checked before anything is sealed, so a planted one stops the seal with the volume as it was. Checked again once root owns the
    folder (the runtime could swap an entry until then), and only then are the entries sealed. The mark `sealed`, which `sealed()` requires, is removed first (the
    runtime may have planted one) and written by root at the very end: a seal that stopped halfway never looks complete."""
    _state_entries()
    os.chown(STATE, 0, RUNTIME, follow_symlinks=False)
    os.chmod(STATE, 0o555)
    (STATE / SEAL_MARK).unlink(missing_ok=True)
    for entry in _state_entries():
        os.chown(entry, 0, RUNTIME, follow_symlinks=False)
        os.chmod(entry, 0o444)
    atomic(STATE / SEAL_MARK, 'sealed\n', 0o444, 0)


def seal():
    _state_entries()  # a planted entry in the settings volume stops the seal before either volume is touched
    seal_provider()
    seal_state()


def _sealed(folder):
    info = os.stat(folder)
    return info.st_uid == 0 and not info.st_mode & 0o222


def _sealed_file(path):
    info = os.lstat(path)
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0 and not info.st_mode & 0o222


def sealed():
    """`seal` ran to its end: root owns the provider and settings volumes and nobody may write them, the mark that `seal_state` writes last is there, and root owns every
    file of the settings volume and the provider settings and nobody may write them (fix2 of T-100). Anything it cannot read is not sealed."""
    try:
        if not (_sealed(PRIVATE) and _sealed(STATE)):
            return False
        names = os.listdir(STATE)
        files = [STATE / name for name in names]
        settings = PRIVATE / 'generation.json'
        if os.path.lexists(settings):
            files.append(settings)
        return SEAL_MARK in names and all(_sealed_file(path) for path in files)
    except OSError:
        return False


def prepare():
    # Separate volumes. Only this offline job sees both database files.
    pg = PG_PASSWORD
    dsn = DSN
    if not pg.exists():
        if dsn.exists() or PENDING.exists() or READY.exists():
            raise SystemExit('Missing PostgreSQL volume. Restore the original set of volumes.')
        atomic(pg, secrets.token_hex(32), 0o400, 999)
    password = pg.read_text()
    expected = f'postgresql://memory:{password}@memory-postgres:5432/agent_memory'
    if not re.fullmatch('[a-f0-9]{64}', password) or (dsn.exists() and dsn.read_text() != expected):
        raise SystemExit('Inconsistent database volumes')
    if not dsn.exists():
        atomic(dsn, expected, 0o400, RUNTIME)
    if READY.exists():
        seal()
    elif _sealed(STATE) or _sealed(PRIVATE):
        # T-100 S2-1: only `seal` leaves a volume like this, so Kairos was installed and installed.json went missing. Never reopen the volumes to the runtime.
        raise SystemExit('Kairos was already installed on these volumes but its settings (installed.json) are missing. '
                         'Restore the original set of volumes; the setup does not run again on an installed stack.')
    else:
        # Not installed: the setup writes the settings and provider volumes. Through root, so the mode can be restored without CAP_FOWNER.
        os.chown(STATE, RUNTIME, RUNTIME)
        os.chown(PRIVATE, 0, RUNTIME)
        os.chmod(PRIVATE, 0o700)
        os.chown(PRIVATE, RUNTIME, RUNTIME)


def configuration(data, origin):
    """Only store a closed set of non-sensitive settings in the shared state."""
    parsed = urlsplit(origin)
    local = parsed.hostname in ('localhost', '127.0.0.1', '::1')
    if (not parsed.hostname or parsed.scheme not in ('http', 'https') or
            parsed.scheme == 'http' and not local or parsed.username is not None or
            parsed.password is not None or parsed.path or parsed.query or parsed.fragment or
            not re.fullmatch(r'https?://[a-zA-Z0-9.\[\]:-]+', origin) or parsed.port == 0):
        raise ValueError('origin')
    provider = data['provider']
    if provider not in ('off', 'local', 'openai', 'anthropic', 'opencode'):
        raise ValueError('provider')
    extract = provider != 'off' and data.get('extract') == 'on'
    answer = provider != 'off' and data.get('answers') == 'on'
    model = data['model'].strip() if provider != 'off' else ''
    key = data.get('key', '').strip() if provider != 'off' else ''
    if provider != 'off' and (not MODEL.fullmatch(model) or not (extract or answer)):
        raise ValueError('model')
    if provider in ('openai', 'anthropic', 'opencode') and not key:
        raise ValueError('key')
    if provider == 'opencode' and (model.endswith('-free') or '/' in model):
        raise ValueError('model')
    if key and not re.fullmatch(r'[!-~]{1,2048}', key):
        raise ValueError('key')
    endpoint = ''
    if provider == 'local':
        endpoint = data['endpoint'].rstrip('/')
        url = urlsplit(endpoint)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
                or url.password is not None or url.query or url.fragment or url.port == 0
                or len(endpoint) > 500 or (key and url.scheme != 'https')):
            raise ValueError('endpoint')
    settings = {'MEMORY_ALLOWED_ORIGINS': origin, 'MEMORY_COOKIE_SECURE': str(int(parsed.scheme == 'https')),
                'MEMORY_LLM_MODEL': model, 'MEMORY_EXTRACT_ENABLED': str(int(extract)),
                'MEMORY_CORPUS_ANSWER': 'on' if answer else 'off'}
    return settings, {'provider': provider, 'key': key, 'endpoint': endpoint, 'model': model}


def publish():
    config = json.loads(PENDING.read_text())
    atomic(STATE / 'origin', config['MEMORY_ALLOWED_ORIGINS'] + '\n')
    PENDING.replace(READY)


def setup(store):
    import uvicorn
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    # Restart between committing the first account and publishing the settings.
    with store.transaction() as connection:
        initialized = connection.execute('SELECT 1 FROM memory.actors LIMIT 1').fetchone()
    if initialized:
        if not PENDING.exists():
            raise SystemExit('Database already configured. Restore the associated state volume.')
        publish()
        return
    code = secrets.token_urlsafe(24)
    atomic(CODE, code + '\n', 0o400)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/health/live')
    def live():
        return {'status': 'setup'}

    @app.post('/setup/finish')
    async def finish(request: Request):
        def error(text, status=400):
            return JSONResponse({'error': text}, status_code=status)
        if request.headers.get('content-type', '').split(';')[0] != 'application/json':
            return error('Se esperaba JSON.')
        try:
            data = await request.json()
            if READY.exists() or server.should_exit:
                return error('Recarga el portal para comprobar el estado.', 409)
            if not isinstance(data, dict) or not hmac.compare_digest(str(data.get('code', '')).encode(), code.encode()):
                return error('Comprueba el código de instalación.', 403)
            password = data.get('password')
            if not isinstance(password, str) or not 12 <= len(password) <= 1024:
                return error('La contraseña debe tener entre 12 y 1024 caracteres.')
            origin = request.headers.get('origin', '')
            if urlsplit(origin).netloc != request.headers.get('host'):
                return error('El proxy debe conservar el Host original.')
            config, private = configuration(data, origin)
        except (ValueError, KeyError, TypeError, AttributeError):
            return error('Comprueba la dirección del portal (HTTPS en remoto), el modelo y los datos del proveedor.')
        try:
            atomic(PRIVATE / 'generation.json', json.dumps(private), 0o400)
            atomic(PENDING, json.dumps(config))
            store.bootstrap_user('admin', password)
            publish()
        except Exception:
            server.should_exit = True
            return error('No se pudo completar el alta. Espera al reinicio y vuelve a abrir el portal.', 503)
        CODE.unlink(missing_ok=True)
        with suppress(OSError):
            os.chmod(PRIVATE, 0o500)  # until the `seal` job takes the folder (seal_provider): no more writes from this process by mistake
        server.should_exit = True
        return {'status': 'installed'}

    server = uvicorn.Server(uvicorn.Config(app, host='0.0.0.0', port=8790, access_log=False, proxy_headers=False))
    server.run()
    if not READY.exists():
        raise SystemExit(1)


def main(role):
    if role == 'prepare':
        return prepare()
    if role == 'api' and not READY.exists():
        from memory_platform.config import Settings
        from memory_platform.store import Store
        setup(Store(Settings.from_env().dsn))
    while not READY.exists():
        time.sleep(1)
    if role == 'seal':
        return seal()
    if role == 'api':
        # The API keeps the mounts of the provider and settings volumes: it becomes the application only once root owns them, so it can no longer undo the seal.
        for _ in range(SEAL_WAIT):
            if sealed():
                break
            time.sleep(1)
        else:
            raise SystemExit('The provider volume is still writable by the runtime: check that the `seal` job of the stack ran.')
    config = json.loads(READY.read_text())
    ignored = sorted(k for k, v in config.items() if k not in SETTINGS or not isinstance(v, str))
    if ignored:
        print('Ignoring settings that the setup does not write: ' + ', '.join(ignored), file=sys.stderr)
    os.environ.update({k: v for k, v in config.items() if k in SETTINGS and isinstance(v, str)})
    module = {'api': 'memory_platform.app', 'worker': 'memory_platform.worker'}[role]
    os.execv(sys.executable, [sys.executable, '-m', module])


if __name__ == '__main__':
    main(sys.argv[1])

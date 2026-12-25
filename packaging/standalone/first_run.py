"""First start on a fresh set of Compose volumes, the seal of what it leaves, and `configure-google` and `reconfigure` for an installation that is already sealed."""
import argparse
from contextlib import contextmanager, suppress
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

from memory_platform import generation  # standard library only: the check of the text generation, one for the setup, the job and the API

STATE = Path('/state')
PRIVATE = Path('/provider')
IDENTITY = Path('/identity')  # the secret of the Google client: only the API and the root jobs mount it, never the service that talks to the providers
PG_PASSWORD = Path('/pg/password')
DSN = Path('/database/dsn')
RUNTIME = 10001  # the uid and gid of memory-api, memory-worker and inference
READY = STATE / 'installed.json'
PENDING = STATE / 'installing.json'
CODE = Path('/tmp/kairos-setup-code')
LOCK_WAIT = 30  # seconds a start waits for another job that changes the installation: a write takes less than one; the rest is somebody answering the questions of `configure-google` or `reconfigure`
SEAL_WAIT = 300  # seconds the API waits for the `seal` job before it stops (and its restart policy tries again)
# The only settings that the setup, `configure-google` and `reconfigure` write to installed.json and the only ones `main` turns into the environment of api and worker (T-100 S2-1).
SETTINGS = ('MEMORY_ALLOWED_ORIGINS', 'MEMORY_COOKIE_SECURE', 'MEMORY_LLM_MODEL', 'MEMORY_EXTRACT_ENABLED', 'MEMORY_CORPUS_ANSWER',
            'MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID', 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE', generation.SETTING)
SEAL_MARK = 'sealed'  # written by root in the settings volume as the last step of `seal_state` (fix2 of T-100)
LOCK = 'change.lock'  # what `only_one` locks: an empty file of root in the settings volume. 0400 and not 0600: `sealed`, also the one of earlier releases, takes no file that somebody may write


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


CALLBACK = '/oauth/google/callback'
SECRET_FILE = 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE'
SECRET_NAME = re.compile(r'client-secret-[0-9a-f]{16}')  # a new name for each secret: installed.json says which one is in use
CLIENT_ID = re.compile(r'[0-9]{1,32}(?:-[a-z0-9_]{1,64})?\.apps\.googleusercontent\.com')
CLIENT_SECRET = re.compile(r'[!-~]{8,256}')
EMAIL = re.compile(r'[!-?A-~]+@[!-?A-~]+')  # the form that the server takes (store_identity.EMAIL)
ERRORS = {
    'origin': 'La dirección de Kairos debe ser https:// con un nombre de dominio, o http:// solo en localhost o 127.0.0.1. Google no admite otras.',
    'client_id': 'Comprueba el ID de cliente de Google: termina en .apps.googleusercontent.com.',
    'client_secret': 'Comprueba el secreto del cliente de Google: cópialo entero, sin espacios. No es el ID de cliente.',
    'email': 'Comprueba el correo de Google de la cuenta de administración.',
}


class Invalid(ValueError):
    """An answer that is not good. It names the field, never the value: a secret may have been pasted in any of them."""
    def __init__(self, field):
        super().__init__(ERRORS[field])
        self.field = field


SEALING = '.sealing'  # suffix of the copy root writes beside each file before it replaces it
PROVIDER_NAME = 'generation.json'
MAX_SEAL_BYTES = 64 * 1024  # fix4 of T-100: what the setup writes is a few hundred bytes; the runtime may have left anything larger (even a sparse file of 50 GB) before the seal


def _close(folder, mode):
    """Owner first: root may then change the modes without CAP_FOWNER. From here the runtime can no longer create, remove or swap an entry of the folder."""
    os.chown(folder, 0, RUNTIME, follow_symlinks=False)
    os.chmod(folder, mode)


def _check_size(name, info):
    """fix5 of T-100: the size is refused with the rest of the checks, before the first change to any file (`_reseal` keeps its own bounded read as a second defence)."""
    if stat.S_ISREG(info.st_mode) and info.st_size > MAX_SEAL_BYTES:
        raise SystemExit(f'Refusing to seal {name}: it is too large ({info.st_size} bytes; the setup writes less than {MAX_SEAL_BYTES}). '
                         'Something other than the setup changed the volume; inspect it before starting Kairos.')


def _reseal(path, mode):
    """C2 of fix3 of T-100: root writes a copy of the file in a NEW inode (owner root, group runtime, `mode`) and replaces the file with it. Changing the owner and the mode
    of the existing file in place would leave alive every descriptor that the runtime opened for writing before: it would keep writing the sealed file. After the
    replace they write an inode that no name reaches. Only called once root owns the folder, so nobody else can swap the entry while it is read."""
    nofollow = getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, os.O_RDONLY | nofollow), 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise SystemExit(f'Refusing to seal {path.name}: it is not a regular file.')
        if info.st_size > MAX_SEAL_BYTES:
            raise SystemExit(f'Refusing to seal {path.name}: it is too large ({info.st_size} bytes; the setup writes less than {MAX_SEAL_BYTES}). '
                             'Something other than the setup changed the volume; inspect it before starting Kairos.')
        data = source.read(MAX_SEAL_BYTES + 1)  # the file may still grow after fstat (a descriptor of the runtime): never read more than the limit
        if len(data) > MAX_SEAL_BYTES:
            raise SystemExit(f'Refusing to seal {path.name}: it is too large (it grew while it was read).')
    copy = path.with_name(path.name + SEALING)
    copy.unlink(missing_ok=True)
    _replace(copy, path, data, mode)


def _create(path, data, mode):
    """A new file of root that the runtime group may read. Nobody may write it from the moment it exists, so one cut halfway does not break the seal of its volume."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags, 0o400 if os.name == 'posix' else 0o600), 'wb') as file:  # Windows (the tests) does not replace or remove a read-only file
        file.write(data)
        file.flush()
        os.fchmod(file.fileno(), mode)
        os.fchown(file.fileno(), 0, RUNTIME)
        os.fsync(file.fileno())


def _sync(folder):
    if os.name == 'posix':  # the folder entry must reach the disk too, or a crash can bring back the file the runtime wrote
        folder = os.open(folder, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


def _replace(copy, path, data, mode):
    _create(copy, data, mode)
    copy.replace(path)
    _sync(path.parent)


def _provider_entries():
    """Every entry of the provider volume; SystemExit, naming it, for the first one that is not `generation.json` (or the copy of an interrupted seal, which is removed
    afterwards)."""
    names = sorted(os.listdir(PRIVATE))
    for name in names:
        if name not in (PROVIDER_NAME, PROVIDER_NAME + SEALING):
            raise SystemExit(f'Refusing to seal the provider volume: {name} is not expected there (only generation.json). '
                             'Something other than the setup changed the volume; inspect it before starting Kairos.')
    if PROVIDER_NAME in names:
        with suppress(FileNotFoundError):
            _check_size(PROVIDER_NAME, os.lstat(PRIVATE / PROVIDER_NAME))
    return names


def _provider_file():
    """With the folder already closed: the settings file to seal, or None when the setup has not written one. SystemExit if the volume holds anything else."""
    with suppress(OSError):
        (PRIVATE / (PROVIDER_NAME + SEALING)).unlink(missing_ok=True)  # the copy of an interrupted seal
    names = _provider_entries()
    if PROVIDER_NAME + SEALING in names:
        raise SystemExit(f'Refusing to seal the provider volume: {PROVIDER_NAME + SEALING} is not a file that can be removed. Inspect the volume before starting Kairos.')
    if not names:
        return None
    info = os.lstat(PRIVATE / PROVIDER_NAME)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SystemExit('Refusing to seal the provider volume: generation.json is not a regular file (a link or a folder). '
                         'Something other than the setup changed the volume; inspect it before starting Kairos.')
    return PRIVATE / PROVIDER_NAME


def seal_provider():
    """After the first-run setup, the provider volume becomes read-only for the runtime: root owns it and the runtime group only reads it. memory-api keeps the mount
    (Compose cannot drop it once the setup is done) but can no longer change the private settings that inference uses. The `seal` job runs it as soon as the setup
    ends and `prepare` at every start.

    The runtime owned the folder until the first line, so it may have left a link in place of `generation.json`, or anything else: nothing here follows links (CWE-59),
    and anything but the single regular file the setup wrote stops the seal. Once root owns the folder (0550), the runtime can no longer swap its entries. The file is
    replaced by a copy in a new inode (`_reseal`), so a descriptor the runtime kept open cannot write it afterwards."""
    _close(PRIVATE, 0o550)
    settings = _provider_file()
    if settings:
        _reseal(settings, 0o440)


def _identity_entries():
    """Every entry of the identity volume, in order; SystemExit, naming it, for the first one that is not a secret of the setup (or the copy of an interrupted seal)."""
    entries = []
    for name in sorted(os.listdir(IDENTITY)):
        entry = IDENTITY / name
        info = os.lstat(entry)
        if not SECRET_NAME.fullmatch(name.removesuffix(SEALING)) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise SystemExit(f'Refusing to seal the identity volume: {name} is not a regular file that the setup writes. '
                             'Something other than the setup changed the volume; inspect it before starting Kairos.')
        _check_size(name, info)
        entries.append(entry)
    return entries


def _identity_files():
    """With the folder already closed: the entries to seal, without the copies of an interrupted seal."""
    for entry in _identity_entries():
        if entry.name.endswith(SEALING):
            entry.unlink()
    return _identity_entries()


def _drop_unused():
    """Remove the secrets that installed.json does not name: a client that was changed, or an attempt that was cut."""
    used = Path(str(json.loads(READY.read_text()).get(SECRET_FILE, ''))).name if READY.exists() else ''
    for entry in _identity_entries():
        if entry.name != used:
            entry.unlink()


def _write_provider(private):
    """Root replaces generation.json, already sealed."""
    copy = PRIVATE / (PROVIDER_NAME + SEALING)
    copy.unlink(missing_ok=True)  # a previous run that was cut
    _replace(copy, PRIVATE / PROVIDER_NAME, json.dumps(private).encode(), 0o440)


def _settle_provider():
    """End a `reconfigure` that was cut: only the provider that installed.json names stays, without the key of the other one.
    'finished' when the change that was cut is the one in use, 'discarded' when it never got to be, None when there was nothing to do."""
    try:
        private = json.loads((PRIVATE / PROVIDER_NAME).read_text())
        if not isinstance(private, dict) or 'next' not in private:
            return None
        installed = json.loads(READY.read_text())
    except (OSError, ValueError):
        return None
    used = generation.in_use(private, installed)
    _write_provider(used)
    return 'finished' if used == private['next'] else 'discarded'


def _state_entries():
    """Every entry of the settings volume, in order; SystemExit, naming it, for the first one that is not a single regular file (a link, a hard link or a folder)."""
    entries = []
    for name in sorted(os.listdir(STATE)):
        entry = STATE / name
        info = os.lstat(entry)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise SystemExit(f'Refusing to seal the settings volume: {name} is not a regular file (a link or a folder). '
                             'Something other than the setup changed the volume; inspect it before starting Kairos.')
        _check_size(name, info)
        entries.append(entry)
    return entries


def _state_files():
    """With the folder already closed: the entries to seal. The mark goes first (see `seal_state`); SystemExit if any entry is not a single regular file."""
    (STATE / SEAL_MARK).unlink(missing_ok=True)
    for name in os.listdir(STATE):
        if name.endswith(SEALING):
            with suppress(OSError):
                (STATE / name).unlink(missing_ok=True)  # the copy of an interrupted seal
    return _state_entries()


def _seal_state_files(entries):
    for entry in entries:
        if entry.name != LOCK:  # `only_one` holds it, and already left it closed: a copy would let a second job in, and the services open it
            _reseal(entry, 0o444)
    atomic(STATE / SEAL_MARK, 'sealed\n', 0o444, 0)


def seal_state():
    """T-100 S2-1: the settings volume holds installed.json, the environment of api and worker, and the origin that memory-mcp trusts. The setup wrote it as the
    runtime; afterwards root owns it and nobody writes it, so a compromised memory-api can neither change those settings nor hide installed.json to make the next
    start reopen the volume. Everyone still reads it (the web proxy runs as another uid). Same rules as `seal_provider`: owner first, no links followed and each file
    replaced by a copy in a new inode.

    fix2 of T-100: every entry is checked before anything is sealed, so a planted one stops the seal with the volume as it was. Checked again once root owns the
    folder (the runtime could swap an entry until then), and only then are the entries sealed. The mark `sealed`, which `sealed()` requires, is removed first (the
    runtime may have planted one) and written by root at the very end: a seal that stopped halfway never looks complete."""
    _state_entries()
    _close(STATE, 0o555)
    _seal_state_files(_state_files())


def seal():
    """Every refusal comes before the first change to any file (fix3 of T-100). The entries of the three volumes are checked first; then the folders are closed to the
    runtime (the first changes: owner and mode of the folders); then everything is checked again, since the runtime could plant an entry until each folder was closed;
    and only then is any file replaced. An entry planted at any moment stops the seal with the folders closed and every file as it was: without the mark of
    `seal_state`, `sealed()` stays False, the API does not start and the next start repeats the seal."""
    _state_entries()
    _provider_entries()
    _identity_entries()
    _close(PRIVATE, 0o550)
    _close(IDENTITY, 0o550)
    _close(STATE, 0o555)
    settings, clients, entries = _provider_file(), _identity_files(), _state_files()
    if settings:
        _reseal(settings, 0o440)
    for client in clients:
        _reseal(client, 0o440)
    _seal_state_files(entries)
    _drop_unused()
    _settle_provider()


def _sealed(folder):
    info = os.stat(folder)
    return info.st_uid == 0 and not info.st_mode & 0o222


def _sealed_file(path):
    info = os.lstat(path)
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0 and not info.st_mode & 0o222


def sealed():
    """`seal` ran to its end: root owns the provider, identity and settings volumes and nobody may write them, the mark that `seal_state` writes last is there, and root owns
    every file of the three and nobody may write them (fix2 of T-100). Anything it cannot read is not sealed."""
    try:
        if not (_sealed(PRIVATE) and _sealed(IDENTITY) and _sealed(STATE)):
            return False
        names = os.listdir(STATE)
        files = [STATE / name for name in names]
        provider = os.listdir(PRIVATE)
        if any(name not in (PROVIDER_NAME, PROVIDER_NAME + SEALING) for name in provider):
            return False  # fix3 of T-100: nothing but generation.json lives in the provider volume, or the copy that a cut `reconfigure` left, which must be of root like the rest
        clients = os.listdir(IDENTITY)
        if not all(SECRET_NAME.fullmatch(name) for name in clients):
            return False
        files += [PRIVATE / name for name in provider] + [IDENTITY / name for name in clients]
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
        seal_installed()
    elif _sealed(STATE) or _sealed(PRIVATE) or _sealed(IDENTITY):
        # T-100 S2-1: only `seal` leaves a volume like this, so Kairos was installed and installed.json went missing. Never reopen the volumes to the runtime.
        raise SystemExit('Kairos was already installed on these volumes but its settings (installed.json) are missing. '
                         'Restore the original set of volumes; the setup does not run again on an installed stack.')
    else:
        # Not installed: the setup writes the settings, provider and identity volumes. Through root, so the mode can be restored without CAP_FOWNER.
        os.chown(STATE, RUNTIME, RUNTIME)
        for folder in (PRIVATE, IDENTITY):
            os.chown(folder, 0, RUNTIME)
            os.chmod(folder, 0o700)
            os.chown(folder, RUNTIME, RUNTIME)


def public_origin(value):
    """The address as a browser writes it (lower case, no default port), or Invalid: what MEMORY_PUBLIC_URL takes, which is what Google takes in a redirect URI."""
    match = re.fullmatch(r'(https?)://([a-z0-9.-]+)(?::([0-9]{1,5}))?/?', value.strip().lower())
    if not match:
        raise Invalid('origin')
    scheme, host, port = match.groups()
    labels = host.split('.')
    local = host in ('localhost', '127.0.0.1')
    if (scheme != ('http' if local else 'https') or port and not 1 <= int(port) <= 65535
            or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in labels)
            or not local and re.fullmatch(r'[0-9]+|0x[0-9a-f]*', labels[-1])):
        raise Invalid('origin')
    return f'{scheme}://{host}' + (f':{int(port)}' if port and int(port) != {'http': 80, 'https': 443}[scheme] else '')


def public_settings(origin):
    return {'MEMORY_PUBLIC_URL': origin, 'MEMORY_ALLOWED_ORIGINS': origin, 'MEMORY_COOKIE_SECURE': str(int(origin.startswith('https:')))}


def client_id(value):
    value = value.strip() if isinstance(value, str) else ''
    if not CLIENT_ID.fullmatch(value):
        raise Invalid('client_id')
    return value


def client_secret(value):
    value = value.strip() if isinstance(value, str) else ''
    if not CLIENT_SECRET.fullmatch(value) or value.endswith('.apps.googleusercontent.com'):
        raise Invalid('client_secret')
    return value


def google_email(value):
    value = value.strip() if isinstance(value, str) else ''
    if len(value) > 254 or not EMAIL.fullmatch(value):
        raise Invalid('email')
    return value.lower()


def google_client(data):
    """The three answers about Google: the ID of the client, its secret and the address of the administrator."""
    return client_id(data.get('client_id')), client_secret(data.get('client_secret')), google_email(data.get('email'))


def new_secret():
    """Where a secret goes: always a new name, so the one in use is never changed. Nothing reads it until installed.json names it."""
    return IDENTITY / f'client-secret-{secrets.token_hex(8)}'


def configuration(data, origin):
    """Only store a closed set of non-sensitive settings in the shared state."""
    if public_origin(origin) != origin:
        raise Invalid('origin')
    chosen = generation.choice(data['provider'], data.get('model', ''), data.get('endpoint', ''), data.get('extract') == 'on', data.get('answers') == 'on')
    key = generation.check_key(chosen, data.get('key', ''))
    return {**public_settings(origin), **generation_settings(chosen)}, private_settings(chosen, key)


def generation_settings(chosen):
    return {'MEMORY_LLM_MODEL': chosen['model'], 'MEMORY_EXTRACT_ENABLED': str(int(chosen['extraction'])), 'MEMORY_CORPUS_ANSWER': 'on' if chosen['answers'] else 'off'}


def private_settings(chosen, key):
    return {'provider': chosen['provider'], 'key': key, 'endpoint': chosen['endpoint'], 'model': chosen['model']}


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
            origin = request.headers.get('origin', '')
            if urlsplit(origin).netloc != request.headers.get('host'):
                return error('El proxy debe conservar el Host original.')
            config, private = configuration(data, origin)
            google_id, secret, email = google_client(data)
        except Invalid as wrong:
            return error(str(wrong))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):  # the last one: JSON nested too deep
            return error('Comprueba el modelo y los datos del proveedor de generación de texto.')
        try:
            for name in os.listdir(IDENTITY):
                (IDENTITY / name).unlink()  # an attempt that was cut before the account existed
            file = new_secret()
            atomic(file, secret, 0o400)
            atomic(PRIVATE / 'generation.json', json.dumps(private), 0o400)
            atomic(PENDING, json.dumps({**config, 'MEMORY_OIDC_GOOGLE_CLIENT_ID': google_id, SECRET_FILE: str(file)}))
            store.bootstrap_user('admin', email)  # with the link of its Google account, in one transaction
            publish()
        except Exception:
            server.should_exit = True
            return error('No se pudo completar el alta. Espera al reinicio y vuelve a abrir el portal.', 503)
        CODE.unlink(missing_ok=True)
        for folder in (PRIVATE, IDENTITY):
            with suppress(OSError):
                os.chmod(folder, 0o500)  # until the `seal` job takes the folder: no more writes from this process by mistake
        server.should_exit = True
        return {'status': 'installed'}

    server = uvicorn.Server(uvicorn.Config(app, host='0.0.0.0', port=8790, access_log=False, proxy_headers=False))
    server.run()
    if not READY.exists():
        raise SystemExit(1)


class Busy(SystemExit):
    """Another job holds the lock of `only_one`."""


def _open_lock():
    """The file that `only_one` locks. Only root may open it, so nothing but these jobs can keep it busy; until 0.8.0 it was the folder, which the services mount too. Made here the first time,
    also in an installation of an earlier release. One that is there gets its owner and mode back: 0.8.0 seals it as 0444 if somebody goes back to it. Never a link, nor anything but one regular
    file: before the seal the folder is of the runtime."""
    try:
        lock = os.open(STATE / LOCK, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o400)
    except OSError as failure:
        raise SystemExit(f'Cannot open {LOCK} in the settings volume ({type(failure).__name__}): it must be a regular file. Inspect the volume before starting Kairos.') from None
    info = os.fstat(lock)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(lock)
        raise SystemExit(f'{LOCK} is not a regular file in the settings volume. Something other than Kairos changed the volume; inspect it before starting Kairos.')
    if info.st_uid != 0:
        os.fchown(lock, 0, 0)
    if stat.S_IMODE(info.st_mode) != 0o400:
        os.fchmod(lock, 0o400)
    return lock


def _in_place(lock):
    """The open file is still the one that the next job will find."""
    with suppress(OSError):
        return os.path.samestat(os.fstat(lock), os.lstat(STATE / LOCK))
    return False


@contextmanager
def only_one(wait=0):
    """One change of a sealed installation at a time, questions included: the second job stops, after `wait` seconds, before it reads or writes anything. The kernel frees the lock
    when the process ends, however it ends."""
    try:
        import fcntl
    except ImportError:  # the tests on Windows; the container is always Linux
        yield
        return
    lock = _open_lock()
    try:
        limit = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if _in_place(lock):
                    break
                newer = _open_lock()  # first: if it stops here, `lock` is still open and is closed once
                os.close(lock)
                lock = newer
            except BlockingIOError:
                pass
            if time.monotonic() >= limit:
                raise Busy('Otro proceso está cambiando la configuración. Espera a que termine y repite el comando. Si nadie más la está cambiando, busca con `docker ps` un `configure-google` o un `reconfigure` que siga abierto y páralo. No se ha cambiado nada.') from None
            time.sleep(0.1)
        yield
    finally:
        os.close(lock)


def seal_installed():
    """The seal of a start (`prepare` and the `seal` job), never in the middle of another job: `_drop_unused` would remove the secret that `configure-google` wrote and has not named
    yet. When that job holds the lock for longer than LOCK_WAIT, nothing is touched: volumes that are already sealed need nothing more, and any others stop the start."""
    try:
        with only_one(LOCK_WAIT):
            return seal()
    except Busy:
        if not sealed():
            raise SystemExit('Another job is changing the settings and the volumes are not sealed yet. Nothing was changed: wait for it to end and run `docker compose up -d` again.') from None
    print('Another job (configure-google or reconfigure) is changing the settings. The volumes are already sealed: the start goes on without touching them.')


def reconfigure(changes, private=()):
    """Change the settings of a sealed installation. Root writes them already sealed: the volumes are never handed back to the runtime, and the mark of the seal stays.

    `private`: (path, text) of what the services read as a file. Each one goes to a NEW name that a setting of `changes` names. The rename of installed.json is the one step that
    changes the installation: cut before it, everything is as it was (what is left over is not used by anything); after it, everything is new. Repeating it cleans up and finishes.
    `configure_generation` uses it in the same way, inside `only_one`, with its own file: there the setting names one of the two providers that generation.json holds."""
    for name in os.listdir(STATE):
        if name.endswith(SEALING):
            (STATE / name).unlink()  # a previous run that was cut
    config = {**json.loads(READY.read_text()), **changes}
    for path, text in private:
        _create(path, text.encode(), 0o440)
        _sync(path.parent)
    for path, text in ((READY, json.dumps(config)), (STATE / 'origin', config['MEMORY_ALLOWED_ORIGINS'] + '\n')):  # memory-mcp reads the second one
        _replace(path.with_name(f'{path.name}.{secrets.token_hex(8)}{SEALING}'), path, text.encode(), 0o444)
    if 'MEMORY_OIDC_GOOGLE_CLIENT_ID' in changes:
        _drop_unused()
    if json.loads(READY.read_text()) != config or not all(path.exists() for path, _ in private) or not sealed():
        raise SystemExit('Otro proceso ha cambiado la configuración a la vez. Repite el comando.')


def ask_google(installed, admin):
    """The answers of `configure-google`: from the terminal, or as JSON on the standard input when there is none. Never from arguments or variables, which `docker inspect` shows."""
    if not sys.stdin.isatty():
        try:
            data = json.loads(sys.stdin.read(16384).removeprefix('\ufeff'))  # Windows editors may start the file with a BOM
            if not isinstance(data, dict) or not data.keys() <= {'public_url', 'client_id', 'client_secret', 'email'} or not all(isinstance(value, str) for value in data.values()):
                raise ValueError
            return data
        except (ValueError, TypeError):
            raise SystemExit('Se esperaba en la entrada un objeto JSON con client_id, client_secret, email y, si cambia, public_url. No se ha cambiado nada.') from None
    from getpass import getpass

    def question(read, text, check, kept=None):
        """Ask until the answer is good. An empty one is `kept`, when there is something to keep."""
        while True:
            answer = read(text)
            if not answer.strip() and kept is not None:
                return kept
            try:
                return check(answer)
            except Invalid as wrong:
                print(wrong)
    current, known = installed['MEMORY_ALLOWED_ORIGINS'], installed.get('MEMORY_OIDC_GOOGLE_CLIENT_ID', '')
    linked = ', '.join(identity['email'] for identity in admin['identities'])
    keep = ' (Intro para conservar el actual)' if known else ''
    try:
        print('Configura la entrada con Google. No se guarda nada hasta el final; Ctrl+C lo cancela.\n')
        origin = question(input, f'Dirección con la que se abre Kairos [{current}]: ', lambda answer: public_origin(answer.strip() or current))
        print('\nEn https://console.cloud.google.com/auth/clients crea un cliente de tipo «Aplicación web»\n'
              f'(o abre el que ya tienes) y añade este URI de redireccionamiento autorizado, tal cual:\n\n    {origin}{CALLBACK}\n')
        client = question(input, f'ID de cliente{keep}: ', client_id, known or None)
        same = known and client == known
        secret = question(getpass, f"Secreto del cliente, no se muestra al escribirlo{keep if same else ''}: ", client_secret, '' if same else None)
        email = question(input, f"Correo de Google de «{admin['username']}»" + (f' (Intro para conservar {linked})' if linked else '') + ': ', google_email, '' if linked else None)
        return {'public_url': origin, 'client_id': client, 'client_secret': secret, 'email': email}
    except (EOFError, KeyboardInterrupt):
        raise SystemExit('\nCancelado. No se ha cambiado nada.') from None


def configure_google(store, username, ask):
    """Give a sealed installation (0.5.0, or one that changes its client) a Google client, and its administrator the link to enter. Only who can start containers can run it: no
    service and no route reaches it. Everything is checked before the first change. The keys, the data and the other settings are not touched."""
    if not READY.exists():
        raise SystemExit('Kairos todavía no está instalado: termina el asistente en el portal, que ya pregunta por Google.')
    if not sealed():
        raise SystemExit('La configuración no está sellada. Ejecuta antes `docker compose up -d` con el Compose nuevo, espera a que termine y repite este comando.')
    installed = json.loads(READY.read_text())
    try:
        admin = store.operator_list_identities(username)[0]
    except Exception as failure:
        raise SystemExit(f'No se pudo consultar a «{username}» en la base de datos ({type(failure).__name__}). Comprueba el nombre y que la instalación esté en marcha. '
                         'No se ha cambiado nada.') from None
    if admin['disabled'] or not admin['administrator']:
        raise SystemExit(f'«{username}» no es un administrador activo: elige otro con --username. No se ha cambiado nada.')
    answers = ask(installed, admin)
    try:
        origin = public_origin(answers.get('public_url') or installed['MEMORY_ALLOWED_ORIGINS'])
        changes, private = {**public_settings(origin), 'MEMORY_OIDC_GOOGLE_CLIENT_ID': client_id(answers.get('client_id'))}, []
        used = Path(installed.get(SECRET_FILE, '/'))
        if answers.get('client_secret') or changes['MEMORY_OIDC_GOOGLE_CLIENT_ID'] != installed.get('MEMORY_OIDC_GOOGLE_CLIENT_ID') or not used.is_file():
            private.append((new_secret(), client_secret(answers.get('client_secret'))))
            changes[SECRET_FILE] = str(private[0][0])
        linked = [identity['email'].lower() for identity in admin['identities']]
        email = google_email(answers.get('email')) if answers.get('email') or not linked else ''
    except Invalid as wrong:
        raise SystemExit(f'{wrong} No se ha cambiado nada.') from None
    reconfigure(changes, private)
    if email and email not in linked:
        try:
            link = store.operator_link_identity(username, email)
        except Exception as failure:
            raise SystemExit(f'El cliente de Google está guardado, pero no se pudo preparar la entrada de «{username}» ({type(failure).__name__}). Repite el comando.') from None
        print(f"\nLa cuenta de Google {link['email']} entrará como «{username}» la primera vez que inicie sesión. Tiene hasta {link['expires_at'][:16].replace('T', ' ')} (UTC).")
    print(f'\nConfiguración guardada. Aplícala con `restart memory-api memory-mcp memory-web` en el mismo `docker compose`:\n\n'
          f'    docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-mcp memory-web\n\nSi tu proyecto o tu fichero Compose se llaman de otra forma, usa esos nombres.\n\nDespués abre {origin}/ y pulsa «Entrar con Google».')


GENERATION_ERRORS = {
    'provider': 'Elige uno de los proveedores: off, local, openai, anthropic u opencode.',
    'model': 'Comprueba el ID del modelo: letras, números y los signos . / : _ -. No puede parecer una clave. En OpenCode va sin prefijo y no puede ser uno de los gratuitos.',
    'functions': 'Activa la extracción, las respuestas o las dos. Para apagar la generación de texto, elige off.',
    'endpoint': 'Comprueba la dirección del servidor: la URL base, http:// o https://, sin usuario ni parámetros. No puede ser este mismo contenedor, un servicio de Kairos ni la dirección de metadatos de una nube.',
    'key': 'Comprueba la clave de API: cópiala entera, sin espacios. OpenAI, Anthropic y OpenCode la necesitan, y al cambiar de proveedor o de dirección no se conserva la anterior.',
    'key_http': 'Una clave solo puede viajar por HTTPS: usa una dirección https:// o deja el servidor sin clave.',
}
PROVIDER_NAMES = {'off': 'Apagada', 'local': 'Servidor compatible con OpenAI', 'openai': 'OpenAI', 'anthropic': 'Anthropic', 'opencode': 'OpenCode Cloud'}


def _describe_generation(chosen):
    lines = [f"  Proveedor:   {PROVIDER_NAMES.get(chosen['provider'], 'Desconocido')}"]
    if chosen['provider'] != 'off':
        lines += [f"  Modelo:      {chosen['model']}", *([f"  Dirección:   {chosen['endpoint']}"] if chosen['endpoint'] else []),
                  f"  Extracción:  {'sí' if chosen['extraction'] else 'no'}", f"  Respuestas:  {'sí' if chosen['answers'] else 'no'}"]
    return '\n'.join(lines)


def ask_generation(private, pending):
    """What `reconfigure` applies: (choice, key), with None as the key to keep the one in use. From the terminal, or as JSON on the standard input when there is none. The key never comes from
    arguments, variables or the database: the first two are seen with `docker inspect`, and the third one stays in its copies."""
    if not sys.stdin.isatty():
        try:
            data = json.loads(sys.stdin.read(16384).removeprefix('\ufeff'))
            texts, switches = {'provider', 'model', 'endpoint', 'key'}, {'extraction', 'answers'}
            if not isinstance(data, dict) or 'provider' not in data or not data.keys() <= texts | switches or not all(isinstance(value, str if name in texts else bool) for name, value in data.items()):
                raise ValueError
        except (ValueError, TypeError):
            raise SystemExit('Se esperaba en la entrada un objeto JSON con provider, model, endpoint, extraction, answers y, si cambia, key. No se ha cambiado nada.') from None
        key = data.pop('key', None)
        return generation.choice(**data), key
    from getpass import getpass

    def question(text, check, read=input):
        while True:
            try:
                return check(read(text))
            except ValueError as wrong:
                print(GENERATION_ERRORS[str(wrong)])

    def yes(text):
        return input(text + ' [s/N]: ').strip().lower() in ('s', 'si', 'sí')

    if pending:
        who = ''.join(letter for letter in pending['requested_by'] or 'la consola' if letter.isprintable())
        print(f"\nCambio pedido por «{who}» el {pending['requested_at'][:16].replace('T', ' ')} (UTC):\n\n{_describe_generation(pending)}\n")
        if not yes('¿Aplicar este cambio?'):
            raise SystemExit('No se ha cambiado nada. El cambio sigue pendiente: retíralo en el portal, o usa --manual para escribir otros datos.')
        chosen = {name: pending[name] for name in generation.FIELDS}
    else:
        names = list(PROVIDER_NAMES)
        print('\nProveedor de generación de texto:\n' + '\n'.join(f'  {number}. {PROVIDER_NAMES[name]}' for number, name in enumerate(names, 1)))

        def provider_of(answer):
            answer = answer.strip().lower()
            name = names[int(answer) - 1] if answer in map(str, range(1, len(names) + 1)) else answer
            if name not in names:
                raise ValueError('provider')
            return name
        provider = question('Número o nombre: ', provider_of)
        endpoint = question('Dirección base del servidor, por ejemplo http://host.docker.internal:8080/v1: ', generation.check_endpoint) if provider == 'local' else ''
        address = endpoint or 'https://unused.example.com'
        model = '' if provider == 'off' else question('ID del modelo: ', lambda answer: generation.choice(provider, answer, address, True)['model'])
        while True:
            extraction, answers = (False, False) if provider == 'off' else (yes('¿Extraer aprendizajes de las capturas?'), yes('¿Generar respuestas sobre un corpus?'))
            try:
                chosen = generation.choice(provider, model, endpoint, extraction, answers)
                break
            except ValueError as wrong:
                print(GENERATION_ERRORS[str(wrong)])
    if chosen['provider'] == 'off' or chosen['provider'] == 'local' and not chosen['endpoint'].startswith('https:'):
        return chosen, ''
    kept = generation.same_destination(private, chosen) and private.get('key')
    removable = kept and chosen['provider'] == 'local'  # the others need one
    hint = ' (Intro para conservar la actual, - para quitarla)' if removable else ' (Intro para conservar la actual)' if kept else ' (Intro si no la necesita)' if chosen['provider'] == 'local' else ''

    def key_of(answer):
        if kept and not answer.strip():
            return None
        if answer.strip() == '-':
            answer = ''
        return generation.check_key(chosen, answer)
    return chosen, question(f'Clave de API, no se muestra al escribirla{hint}: ', key_of, getpass)


def configure_generation(store, manual=False):
    """CA-76: change the text generation of a sealed installation. Only who can start containers can run it. The change that an administrator left in the portal is only a proposal: it is checked
    again, shown whole and confirmed here, and it never carries a key.

    generation.json first gains the `next` provider beside the one in use; the rename of installed.json (`reconfigure`), which names it, is the one step that changes the installation; and then only
    the new one stays. Cut before the rename, everything is as it was; after it, everything is new. The file keeps its name, so an earlier release still starts with it."""
    if not READY.exists():
        raise SystemExit('Kairos todavía no está instalado: termina el asistente en el portal, que ya pregunta por la generación de texto.')
    if not sealed():
        raise SystemExit('La configuración no está sellada. Ejecuta antes `docker compose up -d` con el Compose nuevo, espera a que termine y repite este comando.')

    def waiting():
        try:
            return generation.waiting(store)
        except ValueError:
            raise SystemExit('El cambio pendiente no es válido y no se puede aplicar. Retíralo con `python -m memory_platform.admin generation-cancel` en memory-api. No se ha cambiado nada.') from None
        except Exception as failure:
            raise SystemExit(f'No se pudo consultar la base de datos ({type(failure).__name__}). Comprueba que la instalación esté en marcha. No se ha cambiado nada.') from None
    pending = None if manual else waiting()
    ended = _settle_provider()
    try:
        generation.note_in_use(store)  # a change that was cut once in use, also one that `seal` ended, has no event yet
        seen = pending['seen'] if pending else generation.last_request(store)
    except Exception as failure:
        seen = 0
        print(f'No se pudo consultar la auditoría ({type(failure).__name__}).')
    if ended == 'finished':
        print('Se ha terminado un cambio que se cortó: ya es la configuración en uso.')
        if not pending and not manual and sys.stdin.isatty():
            print('Para hacer otro, repite el comando.')
            return
    elif ended:
        print('Un cambio anterior se cortó y no llegó a aplicarse: se ha descartado y sigue en uso la configuración de antes.')
    try:
        private = json.loads((PRIVATE / PROVIDER_NAME).read_text())
    except (OSError, ValueError):
        private = {}
    if not sys.stdin.isatty():
        pending = None  # the answers of the input are the change
    try:
        chosen, key = ask_generation(private, pending)
        if key is None:
            key = private.get('key', '') if generation.same_destination(private, chosen) else ''
        key = generation.check_key(chosen, key)
    except ValueError as wrong:
        raise SystemExit(f'{GENERATION_ERRORS[str(wrong)]} No se ha cambiado nada.') from None
    except (EOFError, KeyboardInterrupt):
        raise SystemExit('\nCancelado. No se ha cambiado nada.') from None
    if pending and (waiting() or {}).get('id') != pending['id']:
        raise SystemExit('El cambio pedido en el portal ha cambiado mientras respondías. Repite el comando. No se ha cambiado nada.')
    change = pending['id'] if pending else secrets.token_hex(16)
    following = {'id': change, **private_settings(chosen, key)}
    _write_provider({**private, 'next': following})
    reconfigure({**generation_settings(chosen), generation.SETTING: change})
    _write_provider(following)
    if not sealed():
        raise SystemExit('Otro proceso ha cambiado la configuración a la vez. Repite el comando.')
    try:
        generation.applied(store, change, chosen, key != private.get('key', ''), seen)
    except Exception as failure:
        print(f'El cambio está hecho, pero no se pudo anotar en la auditoría ({type(failure).__name__}).')
    print(f'\nConfiguración guardada y sellada:\n\n{_describe_generation(chosen)}\n\nmemory-api y memory-worker se reinician solos para aplicarla. El portal puede tardar en volver medio minuto o algo más.\n'
          'Si no lo hacen, reinícialos en el mismo `docker compose`:\n\n    docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-worker\n\n'
          'Si tu proyecto o tu fichero Compose se llaman de otra forma, usa esos nombres.')


def open_store():
    from memory_platform.config import Settings
    from memory_platform.store import Store
    settings = Settings.from_env()
    store = Store(settings.dsn)
    store.invite_ttl = settings.invite_ttl  # how long the link of the administrator is good for
    return store


def main(role, arguments=()):
    if role == 'prepare':
        return prepare()
    if role == 'configure-google':
        parser = argparse.ArgumentParser(prog='configure-google', description='Configura la entrada con Google en una instalación existente. Pide los datos por la terminal.', allow_abbrev=False)
        parser.add_argument('--username', default='admin', help='Administrador que entrará con la cuenta de Google (admin)')
        username = parser.parse_args(arguments).username
        with only_one():
            return configure_google(open_store() if READY.exists() else None, username, ask_google)
    if role == 'reconfigure':
        parser = argparse.ArgumentParser(prog='reconfigure', description='Aplica el cambio de la generación de texto pedido en el portal, o pide los datos por la terminal. La clave se escribe aquí.', allow_abbrev=False)
        parser.add_argument('--manual', action='store_true', help='Pide los datos en vez de usar el cambio pedido en el portal')
        manual = parser.parse_args(arguments).manual
        with only_one():
            return configure_generation(open_store() if READY.exists() else None, manual)
    if role == 'api' and not READY.exists():
        setup(open_store())
    while not READY.exists():
        time.sleep(1)
    if role == 'seal':
        return seal_installed()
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
    main(sys.argv[1], sys.argv[2:])

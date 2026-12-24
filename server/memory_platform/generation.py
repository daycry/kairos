"""The text generation of the instance (CA-76): which provider and model write text, and the change that waits for the job `reconfigure` of the quick package.

In the package the choice lives in two sealed volumes: `settings` (installed.json) and `provider` (generation.json, with the key). The API only reads them. An administrator asks for a change
here; it is kept as an event of the audit, without a key, and whoever has Docker on the host applies it with the job (packaging/standalone/first_run.py), which checks it again and asks for the key.
In the advanced deployment the choice is in the environment and this module only shows it.

Standard library only at the top: `first_run.py` and `inference.py` import it too."""
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import threading
import time
import uuid
from urllib.parse import unquote, urlsplit

INSTALLED = Path('/state/installed.json')  # only the quick package has it
PROVIDER = Path('/provider/generation.json')
SETTING = 'MEMORY_GENERATION'  # in installed.json: the id of the change in use; absent until the first one after the setup
COMMAND = 'docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure'
CLOUD = ('openai', 'anthropic', 'opencode')  # an address of ours and a key that is required
PROVIDERS = ('off', 'local', *CLOUD)
FIELDS = ('provider', 'model', 'endpoint', 'extraction', 'answers')
OFF = {'provider': 'off', 'model': '', 'endpoint': '', 'extraction': False, 'answers': False}
MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9./:_-]{0,159}')
KEY = re.compile(r'[!-~]{1,2048}')
# `inference` calls the endpoint from inside the stack: neither itself, nor our services, nor the metadata of a cloud (which hands out credentials of the host). The private network is allowed: it is
# where a server of one's own lives. A public name that resolves to one of these addresses is not seen here; the operator, who confirms the change, sees the address.
SERVICES = ('memory-api', 'memory-egress', 'memory-mcp', 'memory-migrate', 'memory-postgres', 'memory-web', 'memory-worker', 'inference', 'prepare', 'seal', 'configure-google', 'reconfigure',
            'oidc-listener')  # every service of packaging/standalone/stack.py and its alias (a test compares them): a closed list, so that a machine called `memory-box` is still good
# Docker also answers to the name of a container (`kairos-memory-api-1`), to its short id and to any of them followed by the network (`memory-api.kairos_inference`).
OWN_HOST = re.compile(r'(?:%s|[a-z0-9][a-z0-9_-]*[-_](?:%s)[-_][0-9]+|kairos[-_](?:%s)[-_][0-9]+|[0-9a-f]{12})(?:\.[^.]*_[^.]*)?' % (
    '|'.join(SERVICES), '|'.join(name for name in SERVICES if name.startswith('memory-')), '|'.join(SERVICES))
    + r'|localhost[0-9]*(?:\.localdomain[0-9]*)?|.*\.localhost|ip6-[a-z]+|metadata|metadata\.google\.internal|metadata\.goog|instance-data(?:\.ec2\.internal)?')
METADATA = {ipaddress.ip_address(value) for value in ('fd00:ec2::254', '100.100.100.200', '168.63.129.16', '192.0.0.192')}
IPV4_INSIDE = [ipaddress.ip_network(value) for value in ('::/96', '::ffff:0:0:0/96', '64:ff9b::/96', '64:ff9b:1::/48')]  # IPv6 whose last 32 bits are the IPv4 address that is reached
# A key pasted where it does not go would stay in the audit and in the panel. `privacy.has_sensitive` knows some; these are the other known prefixes and, in a model, a long run without separators.
KEY_PREFIX = re.compile(r'(?:^|[/:])(?:(?:sk|csk|nvapi)-|(?:gsk|tgp|r8|fw|hf)_)[A-Za-z0-9_-]{16,}')
KEY_RUN = re.compile(r'[A-Za-z0-9]{32,}')
WATCH_SECONDS = 5


def _reached(address):
    """The address and the IPv4 ones that it carries inside, when it is an IPv6 one."""
    yield address
    if address.version == 6:
        yield from (found for found in (address.ipv4_mapped, address.sixtofour, *(address.teredo or ())) if found)
        if any(address in network for network in IPV4_INSIDE):
            yield ipaddress.IPv4Address(int(address) & 0xffffffff)


def check_endpoint(value):
    """The base address of a compatible server, or ValueError('endpoint')."""
    try:
        value = value.strip().rstrip('/')
        url = urlsplit(value)
        host = (url.hostname or '').rstrip('.')
        good = (re.fullmatch(r'[!-~]{1,500}', value) and url.scheme in ('http', 'https') and host and url.username is None and url.password is None and not url.query and not url.fragment
                and url.port != 0 and not OWN_HOST.fullmatch(host) and not KEY_PREFIX.search(unquote(url.path)))
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            good = good and not re.fullmatch(r'[0-9]+|0x[0-9a-f]*', host.split('.')[-1])  # 2852039166, 0xa9fea9fe, 127.1: other ways to write an IPv4 address
        else:
            good = good and not any(found in METADATA or found.is_loopback or found.is_link_local or found.is_unspecified or found.is_multicast for found in _reached(address))
    except (ValueError, AttributeError):
        good = False
    if not good:
        raise ValueError('endpoint')
    return value


def choice(provider, model='', endpoint='', extraction=False, answers=False):
    """The choice without the key, normalized, or ValueError with the name of the field that is wrong (never its value)."""
    if provider not in PROVIDERS:
        raise ValueError('provider')
    if provider == 'off':
        return dict(OFF)
    model = model.strip(' ')
    if not MODEL.fullmatch(model) or KEY_PREFIX.search(model) or KEY_RUN.search(model) or provider == 'opencode' and (model.endswith('-free') or '/' in model):
        raise ValueError('model')
    if not (extraction or answers):
        raise ValueError('functions')
    return {'provider': provider, 'model': model, 'endpoint': check_endpoint(endpoint) if provider == 'local' else '', 'extraction': bool(extraction), 'answers': bool(answers)}


def check_key(chosen, key):
    """The key for this choice ('' when there is none), or ValueError('key' or 'key_http')."""
    key = key.strip() if chosen['provider'] != 'off' else ''
    if key and not KEY.fullmatch(key) or not key and chosen['provider'] in CLOUD:
        raise ValueError('key')
    if key and chosen['provider'] == 'local' and not chosen['endpoint'].startswith('https:'):
        raise ValueError('key_http')
    return key


def same_destination(private, chosen):
    """The key in use may be kept only when it goes on to the same place: a change asked for with a stolen session must not send it to another address."""
    return private.get('provider') == chosen['provider'] and (private.get('endpoint') or '') == chosen['endpoint']


def in_use(private, installed):
    """generation.json holds the provider in use and, while the job writes, also the `next` one: installed.json, whose rename is the one step of the change, says which counts."""
    following = private.get('next')
    if isinstance(following, dict) and following.get('id') and following['id'] == installed.get(SETTING):
        return following
    return {name: value for name, value in private.items() if name != 'next'}


# ---- the package, from the API, the worker and the console ----
def read_installed():
    return json.loads(INSTALLED.read_text(encoding='utf-8'))


def end_process(grace=None, wait=time.sleep):
    """End as `docker stop` asks for. With `grace`, seconds until it ends anyway (the API may hold an open activity stream)."""
    os.kill(os.getpid(), signal.SIGTERM)
    if grace:
        wait(grace)
        os._exit(0)


def watch(end=end_process, wait=time.sleep):
    """In the package, a thread that ends the process once the job `reconfigure` has changed the generation: the restart policy of the container starts it with the new settings, so nobody needs the
    Docker socket. Only root writes installed.json, and only a change of SETTING counts."""
    if not INSTALLED.exists():
        return None
    running = os.environ.get(SETTING, '')

    def look():
        while True:
            wait(WATCH_SECONDS)
            try:
                if read_installed().get(SETTING, '') == running:
                    continue
            except (OSError, ValueError):
                continue
            from . import observability
            observability.log_event('generation_changed', 'info')
            return end()
    thread = threading.Thread(target=look, name='generation-watch', daemon=True)
    thread.start()
    return thread


def _audit(store, c, actor, action, details):
    store._audit(c, actor or {'id': None}, action, resource_id=json.dumps(details, sort_keys=True))


def closed(event, asked, later):
    """Whether a request (the id of its event and what it asked for) no longer waits, for the details of the cancellations and applied changes that came after it. Each says the last request that it
    had seen: one that arrived while another was being applied or withdrawn still waits."""
    for text in later:
        try:
            details = json.loads(text)
            seen = details.get('seen')
            if asked['id'] is not None and details.get('id') == asked['id'] or type(seen) is int and seen >= event:
                return True
        except (TypeError, ValueError, AttributeError):
            continue
    return False


def _last(c):
    return c.execute("SELECT e.id,e.resource_id,e.happened_at,a.username FROM memory.audit_events e LEFT JOIN memory.actors a ON a.id=e.actor_id WHERE e.action='generation.requested' "
                     'ORDER BY e.id DESC LIMIT 1').fetchone()


def _waiting(c):
    """The change that waits, or None: the last request, when nothing closed it and installed.json does not name it (a job cut after its last step leaves it so). ValueError when its content is not
    good: `seen`, its event, is then in the second argument."""
    row = _last(c)
    if not row:
        return None
    try:
        asked = json.loads(row['resource_id'])
        named = {'id': str(asked['id'])}
    except (KeyError, TypeError, ValueError):
        asked, named = None, {'id': None}
    later = c.execute("SELECT resource_id FROM memory.audit_events WHERE id>%s AND action IN ('generation.cancelled','generation.applied')", (row['id'],)).fetchall()
    if closed(row['id'], named, [event['resource_id'] for event in later]) or asked and named['id'] == read_installed().get(SETTING):
        return None
    try:
        return {**named, 'seen': row['id'], **choice(**{name: asked[name] for name in FIELDS}), 'requested_by': row['username'], 'requested_at': row['happened_at'].isoformat()}
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ValueError('request', row['id']) from error


# For the job, which runs as root and only with Docker on the host: no request actor.
def waiting(store):
    """The change that waits, checked again (the database is not trusted), or None."""
    with store.transaction() as c:
        return _waiting(c)


def last_request(store):
    """The event of the last request, waiting or not (0: none): what a change typed in the terminal replaces."""
    with store.transaction() as c:
        row = _last(c)
        return row['id'] if row else 0


def _applied(store, c, details):
    noted = c.execute("SELECT 1 FROM memory.audit_events WHERE action='generation.applied' AND strpos(resource_id,%s)>0 LIMIT 1", (json.dumps({'id': details['id']})[1:-1],)).fetchone()
    if not noted:
        _audit(store, c, None, 'generation.applied', details)


def applied(store, change_id, chosen, new_key, seen):
    """The job finished: what is in use from now on, whether the key changed (never the key) and the last request that it had seen."""
    with store.transaction() as c:
        _applied(store, c, {'id': change_id, 'new_key': new_key, 'seen': seen, **chosen})


def note_in_use(store):
    """A change that was cut once it was in use, before its event: the next job notes it. Whether it changed the key is no longer known."""
    installed = read_installed()
    if not installed.get(SETTING):
        return
    private = in_use(json.loads(PROVIDER.read_text(encoding='utf-8')), installed)
    with store.transaction() as c:
        _applied(store, c, {'id': installed[SETTING], 'new_key': None, 'seen': 0, 'provider': private['provider'], 'model': installed['MEMORY_LLM_MODEL'], 'endpoint': private.get('endpoint') or '',
                            'extraction': installed['MEMORY_EXTRACT_ENABLED'] == '1', 'answers': installed['MEMORY_CORPUS_ANSWER'] == 'on'})


def _state(c, settings, console=False):
    if not INSTALLED.exists():
        return {'managed': 'environment', 'provider': None, 'model': settings.llm_model or None, 'endpoint': None, 'extraction': settings.extract_enabled, 'answers': settings.corpus_answer_enabled,
                'key_configured': None, 'applied': True, 'pending': None, 'command': None}
    installed = read_installed()
    try:
        private = in_use(json.loads(PROVIDER.read_text(encoding='utf-8')), installed)
    except (OSError, ValueError):
        private = {}
    try:
        pending = _waiting(c)
    except ValueError:
        pending = None
    found = {'managed': 'package', 'provider': private.get('provider'), 'model': installed.get('MEMORY_LLM_MODEL') or None, 'endpoint': private.get('endpoint') or None,
            'extraction': installed.get('MEMORY_EXTRACT_ENABLED') == '1', 'answers': installed.get('MEMORY_CORPUS_ANSWER') == 'on', 'key_configured': bool(private.get('key')) if private else None,
            'applied': installed.get(SETTING, '') == os.environ.get(SETTING, ''), 'pending': pending and {**{name: value for name, value in pending.items() if name != 'seen'}, 'model': pending['model'] or None, 'endpoint': pending['endpoint'] or None},
            'command': COMMAND}
    if console:
        del found['applied']  # a command does not run with the settings of the service
    return found


def _package_only():
    from .errors import MemoryError
    if not INSTALLED.exists():
        raise MemoryError('generation_managed_by_environment', 'The text generation of this deployment is set in its environment', 409)


def _still_admin(store, c, actor):
    """The row of the caller, locked, and its role again: one that loses it (or its session) meanwhile makes this wait, and is seen; one that comes later waits for this. As in the invitations."""
    from .auth_scope import invalidate_auth
    c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
    invalidate_auth(c)
    store._global_admin(c, actor)


def _request(store, c, settings, actor, asked):
    from .errors import MemoryError
    from .store_common import new_id
    from . import privacy
    _package_only()
    try:
        chosen = choice(**{name: asked[name] for name in FIELDS})
        for name in ('model', 'endpoint'):  # a key pasted in the wrong field would stay in the audit
            if privacy.has_sensitive((chosen[name], unquote(chosen[name]))):
                raise ValueError(name)
    except ValueError as wrong:
        raise MemoryError(f'invalid_generation_{wrong}', f'The {wrong} of the text generation is not valid', 422) from None
    _audit(store, c, actor, 'generation.requested', {'id': new_id(), **chosen})
    return _state(c, settings, actor is None)


def _cancel(store, c, settings, actor, request_id):
    from .errors import NotFound
    _package_only()
    try:
        pending = _waiting(c)
        found, seen = (pending['id'], pending['seen']) if pending else (None, 0)
    except ValueError as wrong:  # one that nobody can apply can still be withdrawn from the console
        found, seen = None if request_id else 'invalid', wrong.args[1]
    if not found or request_id and request_id != found:
        raise NotFound()
    _audit(store, c, actor, 'generation.cancelled', {'id': found, 'seen': seen})
    return _state(c, settings, actor is None)


# The routes: only the global administrator with a session, decided in the same transaction.
def state(store, settings, actor):
    """What is in use, without the key, and the change that waits."""
    with store.transaction() as c:
        store._global_admin(c, actor)
        return _state(c, settings)


def request(store, settings, actor, asked):
    """Keep a change for the job. There is no field for a key: the job asks for it. The last change replaces the one before."""
    with store.transaction() as c:
        store._global_admin(c, actor)
        _still_admin(store, c, actor)
        return _request(store, c, settings, actor, asked)


def cancel(store, settings, actor, request_id):
    """Withdraw the change that waits, if it is this one."""
    from .errors import MemoryError
    with store.transaction() as c:
        store._global_admin(c, actor)
        _still_admin(store, c, actor)
        try:
            request_id = str(uuid.UUID(request_id))
        except ValueError:
            raise MemoryError('invalid_id', 'Invalid request ID', 422) from None
        return _cancel(store, c, settings, actor, request_id)


# The console of the operator (`memory-admin`), who holds the database: no request actor.
def operator_state(store, settings):
    with store.transaction() as c:
        return _state(c, settings, True)


def operator_request(store, settings, asked):
    with store.transaction() as c:
        return _request(store, c, settings, None, asked)


def operator_cancel(store, settings):
    with store.transaction() as c:
        return _cancel(store, c, settings, None, None)

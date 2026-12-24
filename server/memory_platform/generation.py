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
from urllib.parse import urlsplit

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
OWN_HOST = re.compile(r'localhost|.*\.localhost|inference|memory-[a-z0-9-]+|metadata|metadata\.google\.internal')
METADATA = {ipaddress.ip_address(value) for value in ('fd00:ec2::254', '100.100.100.200', '168.63.129.16')}
WATCH_SECONDS = 5


def check_endpoint(value):
    """The base address of a compatible server, or ValueError('endpoint')."""
    try:
        value = value.strip().rstrip('/')
        url = urlsplit(value)
        host = (url.hostname or '').rstrip('.')
        good = (re.fullmatch(r'[!-~]{1,500}', value) and url.scheme in ('http', 'https') and host and url.username is None and url.password is None and not url.query and not url.fragment
                and url.port != 0 and not OWN_HOST.fullmatch(host))
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            good = good and not re.fullmatch(r'[0-9]+|0x[0-9a-f]*', host.split('.')[-1])  # 2852039166, 0xa9fea9fe, 127.1: other ways to write an IPv4 address
        else:
            address = getattr(address, 'ipv4_mapped', None) or address
            good = good and address not in METADATA and not (address.is_loopback or address.is_link_local or address.is_unspecified or address.is_multicast)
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
    if not MODEL.fullmatch(model) or provider == 'opencode' and (model.endswith('-free') or '/' in model):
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


def _waiting(c):
    """The change that waits: the last event of the three is a request and installed.json does not name it yet (a job cut after its last step leaves it so). ValueError when its content is not good."""
    row = c.execute("SELECT e.action,e.resource_id,e.happened_at,a.username FROM memory.audit_events e LEFT JOIN memory.actors a ON a.id=e.actor_id "
                    "WHERE e.action IN ('generation.requested','generation.cancelled','generation.applied') ORDER BY e.id DESC LIMIT 1").fetchone()
    if not row or row['action'] != 'generation.requested':
        return None
    try:
        asked = json.loads(row['resource_id'])
        if asked['id'] == read_installed().get(SETTING):
            return None
        return {'id': str(asked['id']), **choice(**{name: asked[name] for name in FIELDS}), 'requested_by': row['username'], 'requested_at': row['happened_at'].isoformat()}
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError('request') from error


def waiting(store):
    """For the job: the change that waits, checked again (the database is not trusted), or None."""
    with store.transaction() as c:
        return _waiting(c)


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
            'applied': installed.get(SETTING, '') == os.environ.get(SETTING, ''), 'pending': pending and {**pending, 'model': pending['model'] or None, 'endpoint': pending['endpoint'] or None},
            'command': COMMAND}
    if console:
        del found['applied']  # a command does not run with the settings of the service
    return found


def _allow(store, c, actor):
    if actor is not None:  # None: the console of the operator
        store._global_admin(c, actor)


def _package_only():
    from .errors import MemoryError
    if not INSTALLED.exists():
        raise MemoryError('generation_managed_by_environment', 'The text generation of this deployment is set in its environment', 409)


def state(store, settings, actor=None):
    """What is in use, without the key, and the change that waits."""
    with store.transaction() as c:
        _allow(store, c, actor)
        return _state(c, settings, actor is None)


def request(store, settings, actor, asked):
    """Keep a change for the job. There is no field for a key: the job asks for it. The last change replaces the one before."""
    from .errors import MemoryError
    from .store_common import new_id
    from .privacy import has_sensitive
    with store.transaction() as c:
        _allow(store, c, actor)
        _package_only()
        try:
            chosen = choice(**{name: asked[name] for name in FIELDS})
            for name in ('model', 'endpoint'):  # a key pasted in the wrong field would stay in the audit
                if has_sensitive((chosen[name],)):
                    raise ValueError(name)
        except ValueError as wrong:
            raise MemoryError(f'invalid_generation_{wrong}', f'The {wrong} of the text generation is not valid', 422) from None
        _audit(store, c, actor, 'generation.requested', {'id': new_id(), **chosen})
        return _state(c, settings, actor is None)


def cancel(store, settings, actor, request_id=None):
    """Withdraw the change that waits (`request_id`: only if it is that one)."""
    from .errors import NotFound
    with store.transaction() as c:
        _allow(store, c, actor)
        _package_only()
        try:
            pending = _waiting(c)
            found = pending and pending['id']
        except ValueError:  # one that nobody can apply can still be withdrawn from the console
            found = None if request_id else 'invalid'
        if not found or request_id and request_id != found:
            raise NotFound()
        _audit(store, c, actor, 'generation.cancelled', {'id': found})
        return _state(c, settings, actor is None)


def applied(store, change_id, chosen, new_key):
    """The job finished: what is in use from now on, and whether the key changed (never the key)."""
    with store.transaction() as c:
        _audit(store, c, None, 'generation.applied', {'id': change_id, 'new_key': new_key, **chosen})

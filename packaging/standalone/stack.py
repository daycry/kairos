"""Derive the standalone stack from the project's production Compose definitions."""
import copy
from pathlib import Path
import re
import yaml

ROOT = Path(__file__).resolve().parents[2]
VERSION = (ROOT / 'server/VERSION').read_text().strip()
TAGS = {name: 'kairos-local/' + name + ':' + VERSION for name in ('api', 'postgres', 'mcp', 'web', 'inference')}
NETWORK = '$' + '{KAIROS_NET:-10.245.238}'
READY = '/state/installed.json'
# What an operator of the package can also set in `.env`, with the names and the defaults of the advanced deployment: sessions, deadlines, database connections, jobs and archive. The rest of the Compose
# file keeps the value of the package: the model and the fragments go with its images, and the body limit with its nginx.
OPTIONS = ('MEMORY_SESSION_TTL', 'MEMORY_LOGIN_IPV6_PREFIX', 'MEMORY_REQUEST_TIMEOUT', 'MEMORY_PROVIDER_TIMEOUT', 'MEMORY_EMBED_QUERY_TIMEOUT', 'MEMORY_EMBED_QUERY_CACHE_SECONDS', 'MEMORY_EMBED_WORKER_TIMEOUT',
           'MEMORY_LEASE_SECONDS', 'MEMORY_MAX_ATTEMPTS', 'MEMORY_WORKER_DB_BACKOFF_MAX', 'MEMORY_WORKER_WRITE_RETRY_SECONDS', 'MEMORY_WORKER_LANES',
           'MEMORY_POOL_MIN', 'MEMORY_POOL_MAX', 'MEMORY_POOL_TIMEOUT', 'MEMORY_CONNECT_TIMEOUT', 'MEMORY_STATEMENT_TIMEOUT_MS',
           'MEMORY_TCP_KEEPALIVES_IDLE', 'MEMORY_TCP_KEEPALIVES_INTERVAL', 'MEMORY_TCP_KEEPALIVES_COUNT', 'MEMORY_TCP_USER_TIMEOUT_MS',
           'MEMORY_ARCHIVE_AFTER_DAYS', 'MEMORY_PRUNE_VECTORS_DAYS')
WAIT = 'import os, time\nwhile not os.path.exists("/state/installed.json"): time.sleep(1)\n'


def defaults(value):
    if isinstance(value, dict):
        return {k: defaults(v) for k, v in value.items()}
    if isinstance(value, list):
        return [defaults(v) for v in value]
    if isinstance(value, str):
        return re.sub(r'\$\{[A-Z_0-9]+:-(.*?)\}', r'\1', value)
    return value


def stack(model, dimensions):
    base = yaml.safe_load((ROOT/'docker-compose.yml').read_text())
    services = {}
    for key in ('postgres', 'migrate', 'egress', 'api', 'worker', 'mcp', 'web'):
        name = 'memory-' + key
        service = defaults(copy.deepcopy(base['services'][name]))
        for field in ('build', 'profiles', 'secrets', 'ports'):
            service.pop(field, None)
        service.update(image=TAGS.get(key, TAGS['api']), pull_policy='never')
        services[name] = service
    # The package has no `memory-alerts`: its proxy opens for no webhook.
    services['memory-egress']['environment'].pop('MEMORY_EGRESS_ALERT_HOST')
    process = defaults(base['x-process'])
    services['prepare'] = dict(process, image=TAGS['api'], pull_policy='never', restart='no',
                               user='0:0', network_mode='none', cap_add=['CHOWN', 'DAC_OVERRIDE'],
                               entrypoint=['python', '-m', 'first_run', 'prepare'],
                               volumes=['db-password:/pg', 'api-dsn:/database', 'settings:/state', 'provider:/provider', 'identity:/identity'])
    # Waits for the end of the setup and seals its three volumes right away (first_run.seal), without another `compose up`. memory-api waits for it before
    # it becomes the application; nothing depends on it, because it waits for the setup that memory-api serves.
    services['seal'] = dict(process, image=TAGS['api'], pull_policy='never', restart='no',
                            user='0:0', network_mode='none', cap_add=['CHOWN', 'DAC_OVERRIDE'],
                            entrypoint=['python', '-m', 'first_run', 'seal'],
                            volumes=['settings:/state', 'provider:/provider', 'identity:/identity'],
                            depends_on={'prepare': {'condition': 'service_completed_successfully'}})
    # `docker compose run --rm configure-google`: the Google client of an installation that is already sealed (first_run.configure_google). Behind a profile, so `up` never starts it. The
    # database network is internal; the job has no other one.
    services['configure-google'] = dict(process, image=TAGS['api'], pull_policy='never', restart='no', profiles=['configure'],
                                        user='0:0', networks=['memory-data'], cap_add=['CHOWN', 'DAC_OVERRIDE'],
                                        entrypoint=['python', '-m', 'first_run', 'configure-google'], environment={'MEMORY_DSN_FILE': '/database/dsn'},
                                        volumes=['settings:/state', 'provider:/provider:ro', 'identity:/identity', 'api-dsn:/database:ro'])
    # `docker compose run --rm reconfigure`: the provider, the model and the key of the text generation (first_run.configure_generation, CA-76), in the same conditions. The Google secret is only read,
    # to check the seal.
    services['reconfigure'] = dict(copy.deepcopy(services['configure-google']), entrypoint=['python', '-m', 'first_run', 'reconfigure'],
                                   volumes=['settings:/state', 'provider:/provider', 'identity:/identity:ro', 'api-dsn:/database:ro'])
    pg = services['memory-postgres']
    pg['environment']['POSTGRES_PASSWORD_FILE'] = '/pg/password'
    pg['volumes'].append('db-password:/pg:ro')
    pg['depends_on'] = {'prepare': {'condition': 'service_completed_successfully'}}
    for role in ('migrate', 'api', 'worker'):
        service = services['memory-'+role]
        env = service['environment']
        for field in ('MEMORY_PROJECT_MAP_FILE', 'MEMORY_LLM_MODEL',
                      'MEMORY_ALLOWED_ORIGINS', 'MEMORY_COOKIE_SECURE', 'MEMORY_EXTRACT_ENABLED', 'MEMORY_CORPUS_ANSWER',
                      'MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID', 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE',
                      'MEMORY_STATUS_DIR'):  # no scheduled copies or probe here
            env.pop(field, None)
        env.update(MEMORY_DSN_FILE='/database/dsn', MEMORY_EMBEDDING_MODEL=model,
                   MEMORY_VECTOR_INDEXES=f'{model}:{dimensions}', MEMORY_EMBED_BATCH='4',
                   MEMORY_OLLAMA_URL='http://inference:8090', MEMORY_CHUNK_CHARS='750',
                   MEMORY_CHUNK_OVERLAP='110', MEMORY_MOUNT_MCP='0')
        service['volumes'] = ['api-dsn:/database:ro']
        if role != 'migrate':
            service['entrypoint'] = ['python', '-m', 'first_run', role]
            service['volumes'].append('settings:/state' + (':ro' if role == 'worker' else ''))
        env.update({name: value for name, value in base['services']['memory-'+role]['environment'].items() if name in OPTIONS})
    api = services['memory-api']
    for name in ('MEMORY_OAUTH_DCR', 'MEMORY_OAUTH_REDIRECT_HOSTS', 'MEMORY_OAUTH_CIMD_HOSTS'):  # from `.env`, as in the advanced deployment; memory-egress reads the last one too
        api['environment'][name] = base['services']['memory-api']['environment'][name]
    api['volumes'] += ['provider:/provider', 'identity:/identity']  # written once by the setup; the `seal` job seals them read-only as soon as the setup ends (first_run.seal)
    api['networks'].pop('webui')
    api['networks']['portal-api']['ipv4_address'] = NETWORK+'.3'
    api['environment']['MEMORY_TRUSTED_PROXIES'] = '$'+'{KAIROS_TRUSTED_PROXIES:-'+NETWORK+'.2/32,'+NETWORK+'.9/32}'
    api['healthcheck']['test'] = ['CMD','python','-c',
        "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/health/'+('ready' if os.path.exists('/state/installed.json') else 'live'),timeout=3)"]
    worker = services['memory-worker']
    mcp = services['memory-mcp']
    mcp['volumes'] = ['settings:/state:ro']
    for name in ('KAIROS_ALLOWED_ORIGINS', 'KAIROS_PUBLIC_URL'):
        mcp['environment'].pop(name)
    # An installation from before Google sign-in has no public URL in its settings until `configure-google`: the MCP starts all the same.
    mcp['entrypoint'] = ['python','-c', 'import json\n' + WAIT + 'os.environ["KAIROS_ALLOWED_ORIGINS"]=open("/state/origin").read().strip()\n'
                         'os.environ["KAIROS_PUBLIC_URL"]=json.load(open("/state/installed.json")).get("MEMORY_PUBLIC_URL","")\nos.execvp("python",["python","-m","kairos_mcp.app"])']
    mcp['depends_on'] = {'memory-api': {'condition':'service_started'}}
    for service in (worker, mcp):
        test = service['healthcheck']['test']
        test[-1] = 'import os; os.path.exists("/state/installed.json") or exit(0)\n' + test[-1]
    web = services['memory-web']
    web['volumes'] = ['settings:/state:ro']
    web['ports'] = ['$'+'{KAIROS_BIND:-127.0.0.1}:'+'$'+'{KAIROS_PORT:-5173}:8080']
    web['extra_hosts'] = {'memory-api':NETWORK+'.3'}
    web['networks']['portal-api']['ipv4_address'] = NETWORK+'.2'
    web['depends_on'] = {name:{'condition':'service_started'} for name in ('memory-api','memory-mcp')}
    services['inference'] = dict(process, image=TAGS['inference'], pull_policy='never', restart='unless-stopped',
        networks=['inference','egress'], extra_hosts=['host.docker.internal:host-gateway'],
        environment={'KAIROS_EMBED_THREADS':'$'+'{KAIROS_EMBED_THREADS:-2}'},
        volumes=['provider:/provider:ro','settings:/state:ro'], depends_on={'prepare':{'condition':'service_completed_successfully'}},
        healthcheck={'test':['CMD','python','-c',"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health',timeout=3)"],
                     'interval':'15s','timeout':'5s','retries':6,'start_period':'60s'})
    api['depends_on']['inference'] = {'condition':'service_healthy'}
    worker['depends_on']['inference'] = {'condition':'service_healthy'}
    networks = {k:{'internal':True} for k in ('memory-data','inference','mcp','oidc-egress')}
    networks['egress'] = {}
    for name,subnet,gateway in (('portal-api',0,1),('portal-edge',8,9)):
        networks[name] = {'internal': name=='portal-api','ipam':{'config':[
            {'subnet':NETWORK+f'.{subnet}/29','gateway':NETWORK+f'.{gateway}'}]}}
    return {'services':services,'networks':networks,'volumes':{name:{} for name in
            ('db-password','api-dsn','memory-postgres-data','settings','provider','identity')}}


REGISTRY = 'ghcr.io/daycry/kairos'
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')


def read_digests(text):
    """The digests that the image workflow records, one `ghcr.io/daycry/kairos:<VERSION>-<role>@sha256:<hex>` per line (C3 of the closing review of Initiative 4):
    {role: 'sha256:<hex>'} for the five roles of this VERSION, or ValueError."""
    digests = {}
    for line in text.split():
        image, _, digest = line.partition('@')
        role = image.removeprefix(f'{REGISTRY}:{VERSION}-')
        if role == image or role not in TAGS or not DIGEST.fullmatch(digest) or role in digests:
            raise ValueError('unexpected digest line: ' + line)
        digests[role] = digest
    if set(digests) != set(TAGS):
        raise ValueError('missing digests: ' + ', '.join(sorted(set(TAGS) - set(digests))))
    return digests


def registry_stack(model, dimensions, digests=None):
    """The stack with the images of the registry. With `digests` ({role: 'sha256:...'}, `read_digests`) every image is pinned to the content the workflow published,
    whatever happens later to its tag."""
    doc = stack(model, dimensions)
    images = {tag: f'{REGISTRY}:{VERSION}-{role}' + (f'@{digests[role]}' if digests else '') for role, tag in TAGS.items()}
    for service in doc['services'].values():
        service['image'] = images[service['image']]
        service.pop('pull_policy')  # Compose pulls missing images, unlike the offline ZIP.
    return doc


def nginx():
    text = (ROOT/'web/nginx.conf').read_text(encoding='utf-8')
    marker = '        location = / { expires -1;'
    assert text.count(marker) == 1
    text = text.replace(marker, '''        absolute_redirect off;
        location = /setup/finish {
            client_max_body_size 16k;
            proxy_pass http://memory-api:8790;
            proxy_set_header Host $http_host;
        }
        location = /setup/ {
            if (-f /state/installed.json) { return 302 /app/; }
            expires -1;
            try_files /setup/index.html =404;
        }
        location /setup/ { expires -1; try_files $uri =404; }
''' + marker)
    for path in ('/', '/index.html', '/app', '/app/', '/login', '/portal.html'):
        marker = 'location = '+path+' { expires -1;'
        assert text.count(marker) == 1
        text = text.replace(marker, 'location = '+path+' { if (!-f /state/installed.json) { return 302 /setup/; } expires -1;')
    return text

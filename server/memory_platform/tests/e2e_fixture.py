"""Synthetic-only fixture; PostgreSQL and HTTP are real, no user service configuration."""
import threading
import time
import urllib.request
import os
import tempfile
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.store import Store
from memory_platform import egress
from memory_platform.tests.accounts import link
from memory_platform.tests.oidc_stub import GoogleStub
from memory_platform.tests.test_store import event

BASE = 'http://127.0.0.1:8898'

async def synthetic_corpus_answer(self, messages, sources, limits):
    """Deterministic fixture only; no external provider/model request is made."""
    return {'answer': 'Asterion uses the cited safeguard.',
            'citations': [{'ref': sources[0]['ref'], 'quote': sources[0]['content'][:100]}],
            'input_tokens': 200, 'output_tokens': 40}


class FrontDoor:
    """`/oauth/` is at the root of the site and the rest of the API under `/memory-api`, as `web/nginx.conf` serves them."""
    def __init__(self, site, api):
        self.site, self.api = site, api

    async def __call__(self, scope, receive, send):
        await (self.api if scope.get('path', '').startswith('/oauth/') else self.site)(scope, receive, send)


def start(dsn):
    store = Store(dsn)
    # Seeding needs the `extract` job of the pending item below (it is made `failed`, as the portal shows it): explicit opt-in to
    # MEMORY_EXTRACT_ENABLED, which is off by default; it goes back off once seeded (the running portal does not extract).
    store.extraction_enabled = True
    store.migrate()
    admin = store.bootstrap_user('fixture-admin')
    for pid, title in [('project-a','Proyecto Alfa'),('project-b','Privado Beta'),('capture-off','Captura apagada')]:
        store.create_project(admin, {'id':pid,'title':title})
        if pid != 'capture-off':
            store.set_policy(admin,pid,{'capture_mode':'summary','temporal_projection':True})
    store.create_user(admin,{'username':'alice','project_ids':['project-a','capture-off'],'scopes':['read','write']})
    store.create_user(admin,{'username':'reader','project_ids':['project-a'],'scopes':['read']})
    # Keep mutable account and key flows separate from the memory and handbook scenarios.
    store.create_user(admin, {'username': 'account-user', 'project_ids': ['project-a'], 'scopes': ['read']})
    # The ones the flows of the users administer.
    store.create_user(admin, {'username': 'managed-person', 'project_ids': ['project-a', 'project-b'], 'scopes': ['read', 'admin']})
    store.create_user(admin, {'username': 'delegated-person', 'project_ids': ['project-a'], 'scopes': ['read']})
    # The ones who share a project of their own (E2E-06): they change nothing that another flow reads.
    for username in ('share-owner', 'share-member'):
        store.create_user(admin, {'username': username, 'project_ids': ['project-a'], 'scopes': ['read']})
    manager = store.create_user(admin, {'username': 'project-manager', 'project_ids': ['project-a'], 'scopes': ['read', 'admin']})
    store.create_key({'id': manager['id'], 'credential_type': 'bootstrap'},
                     {'name': 'fixture-read', 'project_ids': ['project-a'], 'scopes': ['read']})
    # An application, a key of before and, in the flow, a token: what enters as one user.
    apps = {'id': store.create_user(admin, {'username': 'apps-user', 'project_ids': ['project-a'], 'scopes': ['read', 'admin']})['id'], 'credential_type': 'bootstrap'}
    store.create_key(apps, {'name': 'old-script', 'project_ids': ['project-a'], 'scopes': ['read']})
    with store.transaction() as c:
        store.issue_token(c, apps, 'oauth', 'Example Editor', ['project-a'], ['read'], 90, client_id='mcp_synthetic', client_name='Example Editor', resource=BASE)
    # Everything but `admin` in one project, and only `read` in the other: what it may give an application (CA-34).
    connecting = store.create_user(admin, {'username': 'connect-user', 'project_ids': ['project-a'], 'scopes': ['read', 'write', 'publish', 'validate']})
    with store.transaction() as c:
        c.execute("INSERT INTO memory.project_grants VALUES(%s,'project-b','read')", (connecting['id'],))
    first = event('project-a',generate=False,payload={'title':'Decisión de origen','content':'La proyección requiere fencing.','category':'Arquitectura','tags':['diseño, seguro'],'source':{'uri':'fixture://source-a'},'facts':[{'subject':'proyección','predicate':'requiere','object':'fencing','evidence_quote':'La proyección requiere fencing.'}]})
    store.ingest_event(admin,first)
    store.ingest_event(admin,event('project-b',generate=False,payload={'title':'SECRETO B SINTÉTICO','content':'Contenido B sólo para fixture'}))
    job = store.ingest_event(admin,event('project-a',payload={'title':'Trabajo pendiente real','content':'Uso de leases con fencing','category':'Operación'}))
    with store.transaction() as c:
        c.execute("UPDATE memory.jobs SET state='failed',error_code='synthetic_unavailable' WHERE id=%s",(job['jobs'][0],))
    store.extraction_enabled = False
    app = FastAPI()
    class PublicPages(StaticFiles):
        async def get_response(self, path, scope):
            # Static aliases do not wrap private SSE in BaseHTTPMiddleware.
            aliases = {'app': 'portal.html', 'app/': 'portal.html', 'login': 'portal.html', 'app/invite': 'portal.html', 'app/connect': 'portal.html', 'app/device': 'portal.html', 'docs': 'docs.html', 'docs/': 'docs.html'}
            return await super().get_response(aliases.get(path, path), scope)
    # Generated corpus answers are off by default (MEMORY_CORPUS_ANSWER=off, D-4); the portal flow asks one, so the fixture opts in. The provider is
    # the synthetic patch below; the model name is synthetic and the Ollama URL does not resolve, so nothing reaches a model.
    # The people enter through the simulated Google (`oidc_stub.py`): `server.fixture_google.claims` says who is at the other side.
    secret = tempfile.NamedTemporaryFile('w', suffix='.secret')
    secret.write('synthetic-client-secret')
    secret.flush()
    google = GoogleStub(time.time)
    for username in ('fixture-admin', 'alice', 'reader', 'account-user', 'project-manager', 'managed-person', 'delegated-person', 'connect-user', 'apps-user', 'share-owner', 'share-member'):
        link(store, username)
    settings = Settings(dsn,public_url=BASE,oidc_google_client_id='test-client',oidc_google_client_secret_file=secret.name,allowed_origins=(BASE,),cookie_secure=False,ollama_url='http://synthetic.invalid',llm_model='synthetic-fixture-model',corpus_answer_enabled=True)
    api = create_app(settings,store=store)
    app.mount('/memory-api',api)
    app.mount('/',PublicPages(directory=os.environ.get('KAIROS_E2E_WEB_ROOT', '/web'),html=True))
    server = uvicorn.Server(uvicorn.Config(FrontDoor(app,api),host='127.0.0.1',port=8898,log_level='error',log_config=None))
    server.fixture_google, server.fixture_secret = google, secret
    server.fixture_patches = [patch('memory_platform.corpus_answers.NativeCorpusProvider.answer', new=synthetic_corpus_answer), patch.object(egress, 'client', google.client)]
    for replaced in server.fixture_patches:
        replaced.start()
    threading.Thread(target=server.run,daemon=True).start()
    for _ in range(100):
        try:
            urllib.request.urlopen(BASE+'/memory-api/health/ready',timeout=1)
            break
        except OSError:
            time.sleep(.05)
    else:
        raise RuntimeError('Owned local HTTP fixture did not start')
    return store, admin, server

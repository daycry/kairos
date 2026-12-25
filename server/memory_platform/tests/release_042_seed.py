"""Makes `release_042.sql`: a database written by release 0.4.2 itself, which `test_upgrade_042.py` migrates to the current release. Everything in it is synthetic.

It is frozen. Run it again only if the test needs data that 0.4.2 could store and the file does not have. It runs with the code of the tag and not with this one:

    git archive v0.4.2 server/memory_platform | tar -x -C <empty folder>
    PYTHONPATH=<that folder>/server MEMORY_TEST_DSN=postgresql://... python release_042_seed.py > release_042.sql

against an empty, disposable PostgreSQL 17 with pgvector, on a machine with `pg_dump` 17."""
import hashlib
import itertools
import os
import subprocess
import sys
from unittest.mock import patch
import uuid

MODEL = 'nomic-embed-text'
PASSWORDS = {'ana': 'synthetic-password-of-ana', 'berto': 'synthetic-password-of-berto', 'carla': 'synthetic-password-of-carla'}


def direction(axis):
    """A vector of the dimensions of the index, with one number: two texts of different axes have nothing in common."""
    return [1.0 if number == axis else 0.0 for number in range(768)]


def seed(store, auth):
    from memory_platform.agent_store import AgentStore
    from memory_platform.extended_store import ExtendedStore
    from memory_platform.tests.test_store import event, extraction_receipt

    ids = (str(uuid.UUID(int=number, version=4)) for number in itertools.count(0x4200))

    def note(project, title, content, **changes):
        changes = {'generate': False, 'event_id': next(ids), 'item_id': next(ids), **changes}
        return event(project, payload={'title': title, 'content': content, 'category': 'Arquitectura', 'tags': ['sintético'], 'source': {'uri': 'fixture://release-042'}}, **changes)

    def work(state, receipt=None, code=None, retry_at=None):
        """The next job of the queue, ended as the worker of 0.4.2 did."""
        job = store.claim_job('worker-042', 5 if state == 'running' else 600)
        if state == 'succeeded':
            assert store.complete_job(job['id'], job['fence'], receipt(job))
        elif state != 'running':
            assert store.fail_job(job['id'], job['fence'], code, retry_at, unknown=state == 'unknown')
        return job

    def vector(axis):
        return lambda job: {'vector': direction(axis), 'model': MODEL, 'canonical_hash': job['canonical_hash'], 'verified': True}
    ana = store.bootstrap_user('ana', PASSWORDS['ana'])
    for project, title in (('atlas', 'Proyecto Atlas'), ('brujula', 'Proyecto Brújula')):
        store.create_project(ana, {'id': project, 'title': title})
    store.set_policy(ana, 'atlas', {'capture_mode': 'summary', 'temporal_projection': True})
    store.set_policy(ana, 'brujula', {'capture_mode': 'full', 'temporal_projection': False})
    berto = store.create_user(ana, {'username': 'berto', 'password': PASSWORDS['berto'], 'project_ids': ['atlas'], 'scopes': ['read', 'write', 'admin']})
    carla = store.create_user(ana, {'username': 'carla', 'password': PASSWORDS['carla'], 'project_ids': ['atlas', 'brujula'], 'scopes': ['read']})
    store.set_user_disabled(ana, carla['id'], True)
    sessions = {name: auth.login(name, PASSWORDS[name], '192.0.2.10') for name in ('ana', 'berto')}
    try:
        auth.login('berto', 'not-the-password', '192.0.2.11')
    except Exception as refused:
        assert type(refused).__name__ == 'Unauthorized', refused
    owner, writer = (sessions[name]['actor'] for name in ('ana', 'berto'))
    # Tokens: synthetic-042-0, -1... are the two sessions with their CSRF; the test names the ones of the keys.
    keys = {name: store.create_key(who, {'name': name, 'project_ids': ['atlas'], 'scopes': scopes, 'expires_at': expires}) for name, who, scopes, expires in (
        ('ana reads', owner, ['read'], None), ('berto writes', writer, ['read', 'write'], None), ('dated', owner, ['read'], '2099-01-01T00:00:00Z'),
        ('to rotate', owner, ['read'], None), ('revoked', owner, ['read'], None))}
    keys['rotated'] = store.rotate_key(owner, keys['to rotate']['id'], 86400)
    store.revoke_key(owner, keys['revoked']['id'])
    for name in ('ana reads', 'berto writes'):
        auth.authenticate_bearer(keys[name]['token'])  # their last use
    store.embedding_enabled = store.extraction_enabled = True
    fencing = note('atlas', 'Decisión sobre el fencing', 'La proyección usa fencing antes de escribir.')
    store.ingest_event(ana, fencing)
    work('succeeded', vector(0))
    store.ingest_event(ana, note('atlas', 'Decisión sobre el fencing, corregida', 'La proyección usa fencing y un plazo.', item_id=fencing['item_id'], version=2))
    work('succeeded', vector(0))
    extracted = note('atlas', 'Captura con aprendizaje', 'Use fencing before projection', generate=True)
    store.ingest_event(ana, extracted)
    for _ in range(2):  # its vector and its extraction, in the order of the queue
        job = store.claim_job('worker-042', 600)
        receipt = vector(1)(job) if job['destination'] == 'embed' else extraction_receipt()
        assert store.complete_job(job['id'], job['fence'], receipt)
    work('succeeded', vector(2))  # the learning that came out of it
    guide, retired = next(ids), next(ids)

    def publish(document_id, version, title, content):
        store.publish_document(ana, 'atlas', {'document_id': document_id, 'version': version, 'title': title, 'content': content, 'category': 'guía', 'tags': ['despliegue'],
                                              'source': {'uri': 'fixture://guide', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
                                              'validation': {'status': 'validated', 'evidence': ['Revisada con datos sintéticos'], 'validated_by': 'ana'}})
    publish(guide, 1, 'Guía de despliegue', 'Primero la copia y después la migración.')
    work('succeeded', vector(3))
    publish(guide, 2, 'Guía de despliegue', 'Primero la copia, después la migración y al final la comprobación.')
    work('succeeded', vector(3))
    publish(retired, 1, 'Guía retirada', 'Un texto que ya no vale.')
    work('succeeded', vector(4))
    store.delete_document(ana, 'atlas', retired, 2)
    while job := store.claim_job('worker-042', 600):  # what the retirement queues, if anything
        assert store.complete_job(job['id'], job['fence'], {'status': 'deleted', 'verified': True, 'canonical_hash': job['canonical_hash']})
    # `running` is the worker that was stopped in the middle, as in an update: its lease has long expired when the test runs.
    for state, code, retry_at in (('failed', 'provider_error', None), ('pending', 'provider_unavailable', '2099-01-01T00:00:00Z'), ('running', None, None), ('unknown', 'provider_timeout', None)):
        store.ingest_event(ana, note('atlas', f'Trabajo {state}', f'Un trabajo que quedó {state}.'))
        work(state, code=code, retry_at=retry_at)
    store.ingest_event(ana, note('brujula', 'Nota de Brújula', 'El otro proyecto también conserva lo suyo.', session_id='session-brujula'))
    agent, extended = AgentStore(store), ExtendedStore(store)
    agent.work_write(ana, 'atlas', 'release', {'task': 'Preparar el índice', 'status': 'doing'}, 'request-1', 0)
    agent.work_write(ana, 'atlas', 'release', {'task': 'Preparar el índice', 'status': 'done'}, 'request-2', 1)
    extended.team_write(ana, 'atlas', 'equipo', {'task': 'Revisar la copia', 'status': 'todo'}, 'request-1')
    agent.build_corpus(ana, 'atlas', 'decisiones', 'Las decisiones de Atlas', query='fencing')
    agent.prime_corpus(ana, 'atlas', 'decisiones')
    agent.query_corpus(ana, 'atlas', 'decisiones', '¿Qué usa la proyección?')
    return berto


def main(dsn):
    from memory_platform.auth import Auth
    from memory_platform.store import Store
    store = Store(dsn)
    store.migrate()
    tokens = (f'synthetic-042-{number:02d}-' + 'x' * 40 for number in itertools.count())
    with patch('secrets.token_urlsafe', lambda *size: next(tokens)):
        seed(store, Auth(store))
    dump = subprocess.run(['pg_dump', '--dbname', dsn, '--inserts', '--no-owner', '--no-privileges'], check=True, capture_output=True, text=True, encoding='utf-8').stdout
    # What only psql understands, and what a test database already has.
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    sys.stdout.write(''.join(line for line in dump.splitlines(keepends=True) if not line.startswith(('\\restrict', '\\unrestrict'))))


if __name__ == '__main__':
    main(os.environ['MEMORY_TEST_DSN'])

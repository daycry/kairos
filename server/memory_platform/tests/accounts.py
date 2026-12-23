"""Accounts and sessions of the tests: nobody has a password (T-43), so a user enters with a Google identity, as after the callback (`Auth.google_login`).

The callback itself, with the simulated provider (`oidc_stub.py`), is `test_oidc_flow.py` and `test_oidc_negative.py`.
"""
import os
import unittest
import uuid

from memory_platform import oidc
from memory_platform.auth import Auth
from memory_platform.errors import Unauthorized
from memory_platform.store import Store


def link(store, username):
    """Give the user a Google identity (once) and return its validated claims."""
    subject = 'subject-of-' + username
    with store.transaction() as c:
        c.execute('INSERT INTO memory.actor_identities(issuer,subject,actor_id) SELECT %s,%s,id FROM memory.actors WHERE username=%s ON CONFLICT DO NOTHING', (oidc.ISSUER, subject, username))
    return {'sub': subject}


def open_session(auth, username, client_ip=''):
    """Only what the callback does: `{session_token}`, without using the session (a test that closes it at the same time would find it closed)."""
    token = auth.google_login(link(auth.store, username), client_ip)
    if token is None:
        raise Unauthorized()
    return {'session_token': token}


def sign_in(auth, username, client_ip=''):
    """A new session of the user: `{actor, session_token, csrf_token}`. `Unauthorized` when the callback would refuse it (an unknown or a disabled user)."""
    token = open_session(auth, username, client_ip)['session_token']
    actor = auth.authenticate_session(token)
    return {'actor': actor, 'session_token': token, 'csrf_token': auth.refresh_csrf(actor)}


class Fixture(unittest.TestCase):
    """A database of its own (a trigger or a disabled user must not touch the shared one), with the administrator `root-user`, the project `p1` and `ana`, who reads it."""
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn = psycopg, dsn
        self.name = 'acc_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.dsn = make_conninfo(dsn, dbname=self.name)
        self.addCleanup(self.drop_database)
        self.store = Store(self.dsn)
        self.store.migrate()
        self.auth = Auth(self.store, ['https://memory.example'])
        self.admin = self.store.bootstrap_user('root-user')
        self.store.create_project(self.admin, {'id': 'p1', 'title': 'Project 1'})
        self.store.create_user(self.admin, {'username': 'ana', 'project_ids': ['p1'], 'scopes': ['read']})

    def drop_database(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

"""T-08 and T-09 of ready-for-vps: a copy does not bring back what was withdrawn after it. Two real databases: the one in use and the one restored from its copy (here, a copy made by PostgreSQL)."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

from memory_platform import admin, erasure, restoring
from memory_platform.passwords import EXTERNAL_PASSWORD_HASH
from memory_platform.store import Store
from memory_platform.tests.test_store import event

GOOGLE = 'https://accounts.google.com'


class TwoDatabases(unittest.TestCase):
    def setUp(self):
        base = os.getenv('MEMORY_TEST_DSN')
        if not base:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        self.base, self.mark = base, uuid.uuid4().hex[:10]
        self.dsn = self.database('in_use_' + self.mark)
        self.store = Store(self.dsn)
        self.store.migrate()
        self.boss = self.user('boss', admin=True, identity='g-boss')
        self.ana, self.luis = self.user('ana', identity='g-ana'), self.user('luis', identity='g-luis')
        for project in ('p', 'q'):
            self.store.create_project(self.boss, {'id': project, 'title': project})
            self.store.set_policy(self.boss, project, {'capture_mode': 'summary', 'temporal_projection': False})
            self.sql("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,'read'),(%s,%s,'write') ON CONFLICT DO NOTHING", self.ana['id'], project, self.ana['id'], project)

    def database(self, name, template=None):
        with psycopg.connect(self.base, autocommit=True) as c:
            c.execute(f'CREATE DATABASE {name}' + (f' TEMPLATE {template}' if template else ''))
        self.addCleanup(self.drop, name)
        return make_conninfo(self.base, dbname=name)

    def drop(self, name):
        with psycopg.connect(self.base, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')

    def copy(self, name='memory_restore_', of=None):
        """The database as it is now, under the name of a restored one."""
        source = psycopg.conninfo.conninfo_to_dict((of or self.store).dsn)['dbname']
        return Store(self.database(f'{name}{uuid.uuid4().hex[:10]}', source))

    def sql(self, query, *values, store=None):
        with (store or self.store).transaction() as c:
            found = c.execute(query, values)
            return [dict(row) for row in found.fetchall()] if found.description else found.rowcount

    def one(self, query, *values, store=None):
        rows = self.sql(query, *values, store=store)
        return next(iter(rows[0].values())) if rows else None

    def user(self, name, admin=False, identity=None):
        actor = {'id': str(uuid.uuid4()), 'credential_type': 'bootstrap'}
        self.sql('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,%s)', actor['id'], name, EXTERNAL_PASSWORD_HASH, admin)
        if identity:
            self.sql('INSERT INTO memory.actor_identities(issuer,subject,actor_id,email) VALUES(%s,%s,%s,%s)', GOOGLE, identity, actor['id'], name + '@example.com')
        return actor

    def key(self, owner, **more):
        key = str(uuid.uuid4())
        self.sql("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes) VALUES(%s,%s,'k',%s,'mpo_','[\"p\"]','[\"read\"]')", key, owner['id'], hashlib.sha256(key.encode()).hexdigest())
        return key

    def command(self, target, *argv, store=None, code=None):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'target.dsn'
            file.write_text(target.dsn, encoding='utf-8')
            out = io.StringIO()
            with patch.dict(os.environ, {'MEMORY_DSN': (store or self.store).dsn}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                if code:
                    with self.assertRaises(SystemExit) as refused:
                        admin.main(['restore-withdrawn', '--target-dsn-file', str(file), *argv])
                    self.assertIn(code, str(refused.exception))
                    return None
                admin.main(['restore-withdrawn', '--target-dsn-file', str(file), *argv])
            return json.loads(out.getvalue())

    def saved(self, report):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        file = Path(folder.name) / 'restore-open.json'
        file.write_text(json.dumps(report['saved']), encoding='utf-8')
        return str(file)


class Access(TwoDatabases):
    def test_everything_that_was_withdrawn_after_the_copy_is_closed_and_the_rest_stays(self):
        kept, revoked, pruned, rotated = (self.key(self.ana) for _ in range(4))
        invitations = {name: str(uuid.uuid4()) for name in ('open', 'used', 'revoked')}
        links = {name: str(uuid.uuid4()) for name in ('open', 'consumed')}
        for name, invitation in invitations.items():
            self.sql("INSERT INTO memory.invitations(id,token_hash,created_by,expires_at) VALUES(%s,%s,%s,'2099-01-01')", invitation, invitation, self.boss['id'])
        for name, link in links.items():
            self.sql("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES(%s,%s,%s,%s,'2099-01-01')", link, self.ana['id'], name + '@example.com', self.boss['id'])
        self.sql("INSERT INTO memory.web_sessions(id,actor_id,token_hash,csrf_hash,expires_at) VALUES('s',%s,'t','c','2099-01-01')", self.ana['id'])
        self.sql("INSERT INTO memory.oauth_grants(id,flow,client_id,status,actor_id,expires_at) VALUES('g','code','c','approved',%s,'2099-01-01')", self.ana['id'])
        self.sql("INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,expires_at) VALUES('o','s','b','n','v','login','2099-01-01')")
        self.sql('UPDATE memory.projects SET owner_actor_id=%s,offer_to=%s,offer_by=%s,offer_at=clock_timestamp()', self.ana['id'], self.luis['id'], self.ana['id'])
        self.sql('UPDATE memory.actors SET is_admin=true WHERE id=%s', self.ana['id'])
        restored = self.copy()
        # After the copy, in the database in use:
        self.sql('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s', revoked)
        self.sql('DELETE FROM memory.api_keys WHERE id=%s', pruned)
        self.sql("UPDATE memory.api_keys SET expires_at='2030-01-01',replaced_by='another' WHERE id=%s", rotated)
        self.sql('UPDATE memory.invitations SET used_at=clock_timestamp(),used_by=%s WHERE id=%s', self.luis['id'], invitations['used'])
        self.sql('UPDATE memory.invitations SET revoked_at=clock_timestamp() WHERE id=%s', invitations['revoked'])
        self.sql('UPDATE memory.pending_links SET consumed_at=clock_timestamp() WHERE id=%s', links['consumed'])
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.luis['id'])
        self.sql('UPDATE memory.actors SET is_admin=false WHERE id=%s', self.ana['id'])
        self.sql("DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='q'", self.ana['id'])
        self.sql('UPDATE memory.actor_identities SET actor_id=%s WHERE subject=%s', self.boss['id'], 'g-luis')
        self.sql("UPDATE memory.projects SET owner_actor_id=%s,offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE id='q'", self.boss['id'])
        new = self.user('nueva', identity='g-nueva')
        self.sql("UPDATE memory.projects SET owner_actor_id=%s WHERE id='p'", new['id'])
        before = restoring.open_state(self.store)
        self.assertEqual(self.command(restored, '--dry-run')['close'], {'disabled': 1, 'demoted': 1, 'grants': 2, 'identities': 1, 'keys': 2, 'shortened': 1, 'invitations': 2, 'links': 1, 'offers': 1, 'owners': 2})
        report = self.command(restored)
        self.assertEqual(report['closed'], {'disabled': 1, 'demoted': 1, 'grants': 2, 'identities': 1, 'keys': 2, 'shortened': 1, 'invitations': 2, 'links': 1, 'offers': 1, 'owners': 2, 'applications': 1, 'sessions': 1})
        self.assertEqual(report['users_only_in_use'], 1)
        here = restoring.open_state(restored)
        self.assertEqual(set(here['keys']), {kept, rotated})
        self.assertEqual((here['keys'][rotated]['until'][:10], here['keys'][rotated]['replaced_by'], here['keys'][kept]['until']), ('2030-01-01', 'another', None))
        self.assertEqual((here['invitations'], here['links']), ([invitations['open']], [links['open']]))
        self.assertEqual(here['users'], {self.boss['id']: {'active': True, 'admin': True}, self.ana['id']: {'active': True, 'admin': False}, self.luis['id']: {'active': False, 'admin': False}})
        self.assertEqual({tuple(grant) for grant in here['grants']} & {(self.ana['id'], 'q', 'read'), (self.ana['id'], 'q', 'write')}, set())
        self.assertIn([self.ana['id'], 'p', 'read'], here['grants'])
        self.assertEqual({row[1] for row in here['identities']}, {'g-boss', 'g-ana'})
        self.assertEqual((here['owners'], list(here['offers'])), ({'q': self.boss['id']}, ['p']), 'the owner that the copy does not know is nobody')
        self.assertEqual([self.one(query, store=restored) for query in ('SELECT count(*) FROM memory.oidc_states', 'SELECT count(*) FROM memory.web_sessions WHERE revoked_at IS NULL', "SELECT status FROM memory.oauth_grants")], [0, 0, 'denied'])
        self.assertEqual(restoring.open_state(self.store), before, 'the database in use does not change')
        again = self.command(restored)['closed']
        self.assertEqual({name for name, count in again.items() if count}, set(), 'a second time finds nothing to close')

    def test_the_report_and_the_saved_state_hold_no_secret_and_no_address(self):
        self.key(self.ana)
        said = json.dumps(self.command(self.copy()))
        for secret in ('example.com', 'token_hash', self.one('SELECT token_hash FROM memory.api_keys')):
            self.assertNotIn(secret, said)

    def test_it_refuses_to_leave_nobody_who_administers(self):
        restored = self.copy()
        other = self.user('otra', admin=True, identity='g-otra')
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.boss['id'])
        self.assertTrue(other)
        self.command(restored, code='restore_no_admin')
        self.assertFalse(self.one('SELECT disabled FROM memory.actors WHERE id=%s', self.boss['id'], store=restored), 'nothing was closed')
        self.assertEqual(self.command(restored, '--accept-no-admin')['closed']['disabled'], 1)

    def test_a_server_only_for_agents_has_nobody_who_signs_in_and_can_be_restored(self):
        self.sql('DELETE FROM memory.actor_identities')
        restored = self.copy()
        self.assertEqual(self.command(restored)['status'], 'closed')

    def test_when_the_database_in_use_cannot_be_read_all_the_keys_go(self):
        key = self.key(self.ana)
        restored, other = self.copy(), self.copy()
        nowhere = Store(make_conninfo(self.base, dbname='not_there'))
        report = self.command(restored, '--unknown', store=nowhere)
        self.assertEqual((report['closed']['keys'], report['closed']['disabled']), (1, 0))
        self.assertEqual(self.command(other, '--unknown', '--keep-keys', store=nowhere)['closed']['keys'], 0)
        self.assertEqual(list(restoring.open_state(other)['keys']), [key])
        self.command(self.copy(), store=nowhere, code='restore_in_use_unreadable')

    def test_a_damaged_database_is_told_apart_from_one_that_does_not_answer(self):
        restored = self.copy()
        self.sql('ALTER TABLE memory.api_keys RENAME TO broken')  # fixtures of this test only
        self.command(restored, code='restore_in_use_unreadable')

    def test_what_a_database_that_does_not_know_everything_does_say_is_withdrawn(self):
        """N4 of the security review: its users, grants, keys and texts were not looked at."""
        never = self.user('never', identity='g-never')
        key, other = self.key(self.ana), self.key(self.boss)
        restored = self.copy()
        self.sql('DELETE FROM memory.actor_identities WHERE actor_id=%s', never['id'])
        self.sql('DELETE FROM memory.actors WHERE id=%s', never['id'])  # as if the database in use had never had this user
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.luis['id'])
        self.sql("DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='q'", self.ana['id'])
        self.sql('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s', key)
        report = self.command(restored, '--unknown', '--keep-keys')
        here = restoring.open_state(restored)
        self.assertEqual(report['read'], {'access': True, 'texts': True})
        self.assertEqual([here['users'][user['id']]['active'] for user in (self.boss, self.ana, self.luis, never)], [True, True, False, True])
        self.assertEqual({row[1] for row in here['grants'] if row[0] == self.ana['id']}, {'p'})
        self.assertEqual(list(here['keys']), [other])

    def test_only_a_database_put_aside_is_changed(self):
        self.command(self.store, code='2')
        self.command(self.copy('other_'), code='2')

    def test_a_database_of_an_earlier_schema_has_fewer_columns_and_tables(self):
        restored = self.copy()
        self.sql('ALTER TABLE memory.api_keys DROP COLUMN replaced_by')  # fixtures of this test only: a migration never drops anything
        self.sql('DROP TABLE memory.pending_links')
        self.sql('ALTER TABLE memory.projects DROP COLUMN offer_to')
        self.sql('ALTER TABLE memory.documents DROP COLUMN erased_at CASCADE')
        self.assertEqual(self.command(restored)['status'], 'closed')


class Texts(TwoDatabases):
    def note(self, project='p', item=None, version=1, text='texto cualquiera de prueba', store=None):
        item = item or str(uuid.uuid4())
        (store or self.store).ingest_event(self.boss, event(project, item_id=item, version=version, generate=False, payload={**event(project)['payload'], 'content': text}))
        return item

    def erase(self, store=None, **target):
        return erasure.erase(store or self.store, target, self.boss, 'text erased')

    def texts(self, item, store):
        return {row['version']: 'erased' not in row['body']['payload'] for row in self.sql('SELECT version,body FROM memory.item_versions WHERE item_id=%s', item, store=store)}

    def work(self, name, store=None):
        self.sql("INSERT INTO memory.team_work_lists(project_id,updated_by,name,version,canonical_hash,state) VALUES('p',%s,%s,1,'x','{\"tasks\":[1]}')", self.boss['id'], name, store=store)

    def lists(self, store):
        return [row['name'] for row in self.sql("SELECT name FROM memory.team_work_lists WHERE project_id='p' ORDER BY 1", store=store)]

    def test_what_was_erased_after_the_copy_is_erased_again(self):
        whole, part, before, stays = self.note(), self.note(), self.note(), self.note()
        self.note(item=part, version=2, text='otra cosa distinta')
        self.erase(kind='memory', project_id='p', id=before, version=None)
        restored = self.copy()
        self.erase(kind='memory', project_id='p', id=whole, version=None)
        self.erase(kind='memory', project_id='p', id=part, version=1)
        later = self.note()
        self.erase(kind='memory', project_id='p', id=later, version=None)
        self.assertEqual(self.command(restored, '--dry-run')['erase'], 3)
        self.assertEqual(self.command(restored)['erased'], 2, 'the third one is not in the copy')
        self.assertEqual([self.texts(item, restored) for item in (whole, part, before, stays)], [{1: False}, {1: False, 2: True}, {1: False}, {1: True}])
        self.assertEqual(self.command(restored)['erased'], 0)

    def test_a_project_erased_whole_loses_its_lists_of_work_as_well(self):
        item = self.note()
        self.work('Lista con un nombre')
        restored = self.copy()
        self.erase(kind='project', project_id='p')
        self.assertEqual(self.command(restored)['erased'], 1)
        self.assertEqual((self.texts(item, restored), self.lists(restored)), ({1: False}, ['erased']))

    def test_one_erased_before_the_copy_is_not_erased_again_with_what_was_written_since(self):
        self.note()
        self.work('Antigua')
        self.erase(kind='project', project_id='p')
        fresh = self.note(text='texto nuevo y legitimo')
        self.work('Nueva')
        restored = self.copy()
        self.assertEqual(self.command(restored)['erased'], 0)
        self.assertEqual((self.texts(fresh, restored), self.lists(restored)), ({1: True}, ['Nueva', 'erased']))

    def test_with_the_audit_pruned_the_empty_list_says_it_and_a_doubt_is_asked(self):
        item, other = self.note(), self.note('q')
        self.work('Lista')
        restored, undecided = self.copy(), self.copy()
        self.erase(kind='project', project_id='p')
        self.erase(kind='memory', project_id='q', id=other, version=None)
        self.sql('DELETE FROM memory.audit_events')
        report = self.command(undecided)
        self.assertEqual((report['status'], report['undecided']), ('undecided', ['q']))
        self.assertEqual(self.texts(item, undecided), {1: True}, 'nothing was changed until somebody decides')
        self.assertEqual(self.command(restored, '--project-kept', 'q')['erased'], 2)
        self.assertEqual((self.texts(item, restored), self.lists(restored), self.texts(other, restored)), ({1: False}, ['erased'], {1: False}))
        self.assertEqual(self.command(undecided, '--project-erased', 'q')['status'], 'closed')

    def test_going_back_does_not_erase_what_was_written_after_the_erasure(self):
        """N1 of the review: copy, the project is erased whole, new texts, restore (which erases it again), and back. The new texts have to be there."""
        self.note()
        restored = self.copy()
        self.erase(kind='project', project_id='p')
        fresh = self.note(text='texto nuevo y legitimo')
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        self.assertEqual(self.command(aside, '--since', saved, store=restored)['erased'], 0)
        self.assertEqual(self.texts(fresh, aside), {1: True})

    def test_going_back_erases_whole_a_memory_that_was_erased_whole_since(self):
        """I2 of the review: the database that comes back has a version that the copy never had."""
        item = self.note()
        restored = self.copy()
        self.note(item=item, version=2, text='una version que la copia no trae')
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        self.erase(restored, kind='memory', project_id='p', id=item, version=None)
        self.assertEqual(self.command(aside, '--since', saved, store=restored)['erased'], 1)
        self.assertEqual(self.texts(item, aside), {1: False, 2: False})

    def test_going_back_does_not_confuse_two_texts_with_the_same_number(self):
        """I5 of the security review: after the restore each database writes its own version 2."""
        item = self.note()
        restored = self.copy()
        self.note(item=item, version=2, text='la segunda de una')
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        self.note(item=item, version=2, text='la segunda de otra', store=restored)
        self.erase(restored, kind='memory', project_id='p', id=item, version=2)
        self.assertEqual(self.command(aside, '--since', saved, store=restored)['erased'], 0)
        self.assertEqual(self.texts(item, aside), {1: True, 2: True})
        self.erase(restored, kind='memory', project_id='p', id=item, version=1)
        self.assertEqual(self.command(aside, '--since', saved, store=restored)['erased'], 1)
        self.assertEqual(self.texts(item, aside)[1], False)

    def test_going_back_does_not_erase_what_was_extracted_from_another_text(self):
        """N3: the event of an extraction takes its identifier from the number of the version, so both databases have the same one, written at another instant."""
        item = self.note()
        restored = self.copy()
        saved = self.saved(self.command(restored))
        self.note(item=item, version=2, text='la segunda de una')
        aside = self.copy('agent_memory_before_')
        self.note(item=item, version=2, text='la segunda de otra', store=restored)
        mine, theirs = (self.one("SELECT id FROM memory.events WHERE body->>'item_id'=%s AND body->>'version'='2'", item, store=store) for store in (aside, restored))
        self.sql('UPDATE memory.events SET id=%s WHERE id=%s', mine, theirs, store=restored)
        self.sql('UPDATE memory.memory_items SET parent_item_id=%s WHERE id=%s', str(uuid.uuid4()), item, store=aside)
        self.erase(restored, kind='memory', project_id='p', id=item, version=2)
        report = self.command(aside, '--since', saved, store=restored)
        self.assertEqual((report['erased'], report['untold']), (0, []))
        self.assertEqual(self.texts(item, aside), {1: True, 2: True})

    def test_an_event_sent_again_to_the_second_database_is_the_same_text(self):
        """P2 of the third round: the first one kept it as it stopped, and the client, without an answer, sent it again."""
        item = self.note()
        restored = self.copy()
        saved = self.saved(self.command(restored))
        sent = event('p', item_id=item, version=2, generate=False)
        self.store.ingest_event(self.boss, sent)
        aside = self.copy('agent_memory_before_')
        restored.ingest_event(self.boss, sent)
        self.erase(restored, kind='memory', project_id='p', id=item, version=2)
        self.assertEqual(self.command(aside, '--since', saved, store=restored)['erased'], 1)
        self.assertEqual(self.texts(item, aside), {1: True, 2: False})

    def test_a_project_used_again_after_it_was_erased_is_not_erased_on_its_own(self):
        """P1 of the third round: the restore of an earlier copy wrote the erasure down again, and what came after the first one was lost."""
        self.note()
        earlier = self.copy()
        self.erase(kind='project', project_id='p')
        after = self.note(text='escrito despues de borrar el proyecto')
        self.command(earlier)
        kept, gone = self.copy(), self.copy()
        self.assertEqual(self.command(kept, '--unknown', store=earlier)['undecided'], ['p'])
        self.assertEqual(self.texts(after, kept), {1: True})
        self.command(kept, '--unknown', '--project-kept', 'p', store=earlier)
        self.command(gone, '--unknown', '--project-erased', 'p', store=earlier)
        self.assertEqual((self.texts(after, kept), self.texts(after, gone)), ({1: True}, {1: False}))

    def test_a_version_whose_event_was_pruned_is_named(self):
        """N2: nobody can tell whether the version 1 of the other database is the same text."""
        item = self.note()
        restored = self.copy()
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        self.note(item=item, version=2, text='otra', store=restored)
        self.sql("DELETE FROM memory.events WHERE body->>'item_id'=%s AND body->>'version'='1'", item, store=restored)
        self.erase(restored, kind='memory', project_id='p', id=item, version=1)
        report = self.command(aside, '--since', saved, '--dry-run', store=restored)
        self.assertEqual((report['erase'], report['untold']), (0, [['p', item, 1]]))

    def test_the_texts_that_a_database_that_does_not_know_everything_erased(self):
        """N4: by the event and by the project; what was erased before the two went apart, and written again since, stays."""
        self.note()
        self.erase(kind='project', project_id='p')
        old = self.note(text='escrito despues de borrar el proyecto')
        item, whole = self.note(), self.note(project='q')
        restored = self.copy()
        self.erase(kind='memory', project_id='p', id=item, version=1)
        self.erase(kind='project', project_id='q')
        self.command(restored, '--unknown')
        self.assertEqual((self.texts(old, restored)[1], self.texts(item, restored), self.texts(whole, restored)), (True, {1: False}, {1: False}))

    def test_what_was_opened_and_closed_again_since_is_closed_too(self):
        """I1 of the security review: neither of the two pictures has it, only the audit."""
        restored = self.copy()
        eva = self.user('eva', identity='g-eva')
        self.sql("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,'p','read'),(%s,'p','read')", eva['id'], self.luis['id'])
        kept = self.user('kept', identity='g-kept')
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        again = str(uuid.uuid4())  # eva is invited again: another identifier, the same Google account
        self.sql('INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)', again, 'eva-2', EXTERNAL_PASSWORD_HASH, store=restored)
        self.sql('INSERT INTO memory.actor_identities(issuer,subject,actor_id) VALUES(%s,%s,%s)', GOOGLE, 'g-eva', again, store=restored)
        with restored.transaction() as c:
            c.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (again,))
            c.execute("INSERT INTO memory.audit_events(action,resource_id) VALUES('user.disabled',%s)", (again,))
            c.execute("INSERT INTO memory.audit_events(action,project_id,resource_id) VALUES('member.removed','p',%s)", (json.dumps({'user': self.luis['id'], 'before': ['read']}),))
            c.execute("INSERT INTO memory.audit_events(action,project_id,resource_id) VALUES('member.removed','p',%s)", (json.dumps({'user': again, 'before': ['read']}),))
        report = self.command(aside, '--since', saved, store=restored)
        here = restoring.open_state(aside)
        self.assertEqual((here['users'][eva['id']]['active'], here['users'][kept['id']]['active']), (False, True))
        self.assertNotIn([self.luis['id'], 'p', 'read'], here['grants'])
        self.assertNotIn([eva['id'], 'p', 'read'], here['grants'], 'N5: taken from the identifier that this person has now')
        self.assertEqual(report['still_open']['disabled'], 1, 'the one that was never in the copy: whoever goes back is told')

    def test_only_a_project_in_doubt_can_be_said_to_be_erased(self):
        item = self.note()
        restored = self.copy()
        for option in ('--project-erased', '--project-kept'):
            self.command(restored, option, 'p', code='restore_project_not_in_doubt')
        self.assertEqual(self.texts(item, restored), {1: True})

    def test_going_back_closes_only_what_was_closed_since(self):
        reopened, closed_since, key = self.user('vuelve', identity='g-vuelve'), self.ana, self.key(self.ana)
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', reopened['id'])
        restored = self.copy()
        # After the copy: somebody who comes back, a new key, a new grant and a new administrator, none of them in the copy.
        self.sql('UPDATE memory.actors SET disabled=false WHERE id=%s', reopened['id'])
        self.sql('UPDATE memory.actors SET is_admin=true WHERE id=%s', self.luis['id'])
        self.sql("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,'p','read')", self.luis['id'])
        new = self.key(self.luis)
        saved = self.saved(self.command(restored))
        aside = self.copy('agent_memory_before_')
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', closed_since['id'], store=restored)
        self.sql('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s', key, store=restored)
        report = self.command(aside, '--since', saved, store=restored)
        self.assertEqual({name: count for name, count in report['closed'].items() if count}, {'disabled': 1, 'keys': 1})
        here = restoring.open_state(aside)
        self.assertEqual((here['users'][reopened['id']]['active'], here['users'][self.luis['id']]['admin'], list(here['keys'])), (True, True, [new]))
        self.assertIn([self.luis['id'], 'p', 'read'], here['grants'])


if __name__ == '__main__':
    unittest.main()

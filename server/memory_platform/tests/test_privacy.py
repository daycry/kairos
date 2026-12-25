import json
import hashlib
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, call, patch

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import privacy
from memory_platform.agent_store import AgentStore
from memory_platform.auth import Auth
from memory_platform.errors import Forbidden,MemoryError,NotFound
from memory_platform.store_ingest import IngestMixin
from memory_platform.store_documents import DocumentsMixin
from memory_platform.store_auth import AuthMixin
from memory_platform.privacy import has_sensitive,sanitize_payload,strip_private
from memory_platform.store_common import digest as privacy_digest
from memory_platform.tests.test_store import create_core,event,extraction_receipt


def budget_text(case):
    value = case['fill'] * case['repeat']
    for layer in case['layers']:
        if layer in {'object', 'ascii-object'}:
            value = {'body': value, 'status': 200}
        elif layer == 'padded-object':
            fill, count = case['padding']
            value = {'body': value, 'pad': fill * count}
        elif layer == 'key':
            value = {value: None}
        elif layer == 'capture':
            value = {'input': {'command': 'ls'}, 'result': value, 'status': 'completed', 'tool': 'bash'}
        value = json.dumps(value, ensure_ascii=layer == 'ascii-object', separators=(',', ':'))
    return value


class PrivacyUnitTests(unittest.TestCase):
    def _permission_store(self, *permissions):
        store = Mock()
        store.transaction.return_value = unittest.mock.MagicMock()
        store.require_permission = lambda *args: AuthMixin.require_permission(store, *args)
        store._require.side_effect = permissions
        return store

    def test_publication_permission_precedes_privacy_work(self):
        for permissions in ((Forbidden(),), (None, Forbidden())):
            with self.subTest(denied_check=len(permissions)):
                store = self._permission_store(*permissions)
                with patch('memory_platform.store_documents.has_sensitive', return_value=True) as scan:
                    with self.assertRaises(Forbidden):
                        DocumentsMixin.publish_document(store, {'id': 'reader'}, 'fixture', {'content': 'fixture'})
                scan.assert_not_called()

    def test_publication_scans_outside_transaction_and_rechecks_afterward(self):
        store = self._permission_store(None, None, Forbidden())
        context = store.transaction.return_value
        checkpoints = Mock()
        checkpoints.attach_mock(context.__enter__, 'enter')
        checkpoints.attach_mock(context.__exit__, 'leave')
        actor = {'id': 'publisher'}
        document = {
            'document_id': str(uuid.UUID(int=1)),
            'content': 'fixture',
            'source': {'sha256': hashlib.sha256(b'fixture').hexdigest()},
            'validation': {'evidence': ['fixture']},
        }
        with patch('memory_platform.store_documents.has_sensitive', return_value=False) as scan:
            checkpoints.attach_mock(scan, 'scan')
            with self.assertRaises(Forbidden):
                DocumentsMixin.publish_document(store, actor, 'fixture', document)
        self.assertEqual(checkpoints.mock_calls, [
            call.enter(), call.leave(None, None, None),
            call.enter(), call.leave(None, None, None),
            call.scan(document), call.enter(), call.leave(Forbidden, unittest.mock.ANY, unittest.mock.ANY),
        ])

    def test_denied_work_write_does_not_scan(self):
        self._assert_denied_agent_call('work_write', 'fixture', {'body': 'synthetic'}, 'request')

    def test_denied_build_corpus_does_not_scan(self):
        self._assert_denied_agent_call('build_corpus', 'fixture', 'synthetic')

    def test_denied_query_corpus_does_not_scan(self):
        self._assert_denied_agent_call('query_corpus', 'fixture', 'synthetic')

    def _assert_denied_agent_call(self, method, *args):
        for permissions in ((Forbidden(),), (None, Forbidden())):
            with self.subTest(denied_check=len(permissions)):
                store = self._permission_store(*permissions)
                with patch('memory_platform.agent_store.has_sensitive', return_value=True) as scan:
                    with self.assertRaises(Forbidden) as caught:
                        getattr(AgentStore(store), method)({'id': 'reader'}, 'fixture', *args)
                self.assertEqual(caught.exception.status, 403)
                scan.assert_not_called()

    def test_budget_only_limits_preserved_keys(self):
        with patch.object(privacy, 'MAX_TEXT', 16):
            self.assertFalse(has_sensitive({'structured': {'x' * 16: 1}}))
            with self.assertRaises(MemoryError) as caught:
                has_sensitive({'structured': {'x' * 17: 1}})
        self.assertEqual((caught.exception.status, caught.exception.code), (422, 'invalid_capture_text'))

    def test_shared_budget_cases_agree_for_ingest_and_detection(self):
        cases = json.loads((Path(__file__).resolve().parents[3] / 'docs/contracts/privacy-budget-cases.json').read_text(encoding='utf-8'))
        for case in cases:
            text = budget_text(case)
            payload = {'content': text, 'title': 'unrelated' * 10000}
            for scan, value, expected in (
                (sanitize_payload, payload, (payload, False)),
                (has_sensitive, payload, False),
                (has_sensitive, text, False),
            ):
                with self.subTest(case=case['name'], scan=scan.__name__, wrapped=isinstance(value, dict)):
                    if case['accept']:
                        self.assertEqual(scan(value), expected)
                    else:
                        with self.assertRaises(MemoryError) as caught:
                            scan(value)
                        self.assertEqual((caught.exception.status, caught.exception.code), (422, 'invalid_capture_text'))

    def test_metadata_uses_the_same_scan_budget_as_content(self):
        text = budget_text({'fill': 'x', 'repeat': 350, 'layers': ['string'] * 5})
        for payload in ({'structured': {'fixture': text}}, {'structured': {text: None}}):
            for scan in (sanitize_payload, has_sensitive):
                with self.subTest(field=next(iter(payload)), scan=scan.__name__):
                    with self.assertRaises(MemoryError) as caught:
                        scan(payload)
                    self.assertEqual((caught.exception.status, caught.exception.code), (422, 'invalid_capture_text'))

    def test_jwt_scanner_preserves_segment_and_unicode_boundaries(self):
        token = 'eyJa_b-cdef.a_bc-def.a-bc_def'
        for original, expected in (
            (token, '[REDACTADO]'),
            ('(' + token + ')', '([REDACTADO])'),
            ('x' + token, 'x' + token),
            ('é' + token, 'é' + token),
            ('EYJ' + token[3:], 'EYJ' + token[3:]),
            (token.replace('cdef.', 'cd\u00e9f.', 1), token.replace('cdef.', 'cd\u00e9f.', 1)),
            (token.replace('cdef.', 'cde.', 1), token.replace('cdef.', 'cde.', 1)),
            (token.replace('a_bc-def.', 'a_bc-de.', 1), token.replace('a_bc-def.', 'a_bc-de.', 1)),
            (token[:-1], token[:-1]),
            (token.rsplit('.', 1)[0], token.rsplit('.', 1)[0]),
        ):
            with self.subTest(text=original):
                self.assertEqual(sanitize_payload({'content': original})[0]['content'], expected)
        # A JSON string redacts token-shaped property names. Structured metadata
        # keeps its key identity and goes through the rejection predicate instead.
        content = json.dumps({token: 'public', 'password': 'synthetic-value'})
        cleaned, _ = sanitize_payload({'content': content})
        self.assertEqual(json.loads(cleaned['content']), {'[REDACTADO]': 'public', 'password': '[REDACTADO]'})
        metadata = {'structured': {token: 'public'}}
        self.assertEqual(sanitize_payload(metadata), (metadata, False))
        self.assertTrue(has_sensitive(metadata))

    def test_write_permission_precedes_privacy_work(self):
        store = Mock()
        store.require_permission.side_effect = Forbidden()
        with patch('memory_platform.store_ingest.sanitize_payload') as sanitize:
            with self.assertRaises(Forbidden):
                IngestMixin.ingest_event(store, {'id': 'reader'}, event('fixture'))
        store.require_permission.assert_called_once_with({'id': 'reader'}, 'fixture', 'write')
        sanitize.assert_not_called()

    def test_prefixed_assignments_nested_serialization_and_provider_formats(self):
        secret='V7m9R2t5N8q3C6b1K4w0Z9s2D5h8J6p3'
        texts=['DB_PASSWORD='+secret,'export AWS_SECRET_ACCESS_KEY="'+secret+'"','https://host/?GITHUB_TOKEN='+secret,
               json.dumps({'DB_PASSWORD':secret}),json.dumps({'text':json.dumps({'dbPassword':secret})}),
               'prefix '+json.dumps({'text':json.dumps({'GITHUB_TOKEN':secret})})+' suffix',
               'ghp_'+secret,'xoxb-'+secret,'AIza'+secret,
               '{"APP_\\u0054OKEN":"'+secret+'"}','prefix {"APP_\\u0054OKEN":"'+secret+'"} suffix',
               'APP_PASSWORD=alpha,beta;gamma','PGPASSWORD='+secret,'MYSQL_PWD='+secret,
               *[scheme+'://user:'+secret+'@example.invalid/path' for scheme in ['https','mongodb','mongodb+srv','amqp']],
               json.dumps({'PGPASSWORD':secret,'result':[{'MYSQL_PWD':secret}]}),'https://:'+secret+'@example.invalid/path']
        for text in texts:
            with self.subTest(representation=text[:20]):
                clean,changed=sanitize_payload({'content':text})
                self.assertTrue(changed)
                self.assertNotIn(secret,clean['content'])
                if 'alpha,beta' in text:
                    self.assertEqual(clean['content'], 'APP_PASSWORD=[REDACTADO]')  # fix 17: the first thing on a line is a .env value, `,` and `;` do not end it
                self.assertFalse(has_sensitive(clean))
                self.assertEqual(sanitize_payload(clean),(clean,False))
        self.assertTrue(has_sensitive({'result':[{'DB_PASSWORD':secret,'dbPassword':secret}]}))
        self.assertFalse(has_sensitive({'content':'https://example.invalid/path user@example.invalid'}))
        self.assertFalse(has_sensitive({'DB_PASSWORD':'REDACTED','GITHUB_TOKEN':'${TOKEN}'}))
        with self.assertRaises(MemoryError):
            sanitize_payload({'content':'safe','source':{'label':'DB_PASSWORD='+secret}})

    def test_private_blocks_are_literal_nested_and_balanced(self):
        self.assertEqual(strip_private('public <PrIvAtE>hidden <private>nested</private></PRIVATE> visible'),('public [PRIVADO] visible',True))
        self.assertEqual(strip_private('<b>Plain HTML</b>'),('<b>Plain HTML</b>',False))
        for text in ('stray </private>','<private data-x>hidden</private>','a </private','x <private data-x> y','a <private\u00a0>b'):
            with self.subTest(text=text),self.assertRaises(MemoryError):
                strip_private(text)

    def test_unclosed_private_block_discards_the_text_to_the_end(self):
        self.assertEqual(strip_private('before <private>never save'),('before [PRIVADO]',True))
        self.assertEqual(strip_private('a <private>x</private> b <PRIVATE>never\nsave\nmore'),('a [PRIVADO] b [PRIVADO]',True))
        self.assertEqual(strip_private('a <private>x <private>y</private> still hidden'),('a [PRIVADO]',True))
        self.assertEqual(strip_private('<private>everything'),('[PRIVADO]',True))

    def test_a_tag_cut_at_the_end_of_the_text_opens_a_block(self):
        # A tool output truncated in the middle of the tag: what the tag was going to hide is not known to be public.
        for text,expected in (('<private',('[PRIVADO]',True)),('tool out <private',('tool out [PRIVADO]',True)),
                              ('a <Private  ',('a [PRIVADO]',True)),('a <private data-x',('a [PRIVADO]',True)),
                              ('a <private>x</private> b <\tprivate',('a [PRIVADO] b [PRIVADO]',True)),
                              ('a <private>x </private',('a [PRIVADO]',True)),('<privately',('<privately',False))):
            with self.subTest(text=text):
                self.assertEqual(strip_private(text),expected)
        # A malformed tag in the middle, with a '>' after it, is still rejected.
        for text in ('a <private data-x> b','a <private\u00a0>b <private'):
            with self.subTest(text=text),self.assertRaises(MemoryError) as caught:
                strip_private(text)
            self.assertEqual((caught.exception.status,caught.exception.code),(422,'invalid_private_block'))

    def test_an_open_block_hides_every_later_field_of_the_payload_in_traversal_order(self):
        secret='hunter2'
        payload={'title':'login <private>','content':'pass '+secret,'problem':'p '+secret,'correction':'c '+secret,
                 'evidence':['a <private>',secret+' again'],'tags':['t '+secret],
                 'facts':[{'subject':'s '+secret,'predicate':'x','object':'y','evidence_quote':'q'}],
                 'source':{'uri':'fixture://public'}}
        report={}
        clean,changed=sanitize_payload(payload,report=report)
        self.assertTrue(changed and report=={'private':True})
        self.assertNotIn(secret,json.dumps(clean))
        self.assertEqual((clean['title'],clean['content'],clean['problem'],clean['correction']),('login [PRIVADO]',)+('[PRIVADO]',)*3)
        self.assertEqual((clean['evidence'],clean['tags'],clean['facts']),(['[PRIVADO]']*2,['[PRIVADO]'],[]))
        self.assertEqual(clean['source'],{'uri':'fixture://public'})
        # The block opens where it is read, not before: what precedes it stays, and a block opened later hides only what follows.
        clean,_=sanitize_payload({'title':'public','content':'before <private>x','evidence':['one','two']})
        self.assertEqual((clean['title'],clean['content'],clean['evidence']),('public','before [PRIVADO]',['[PRIVADO]']*2))
        clean,_=sanitize_payload({'title':'t','content':'c','evidence':['one','a <private>x','two'],'tags':['tag']})
        self.assertEqual((clean['evidence'],clean['tags']),(['one','a [PRIVADO]','[PRIVADO]'],['[PRIVADO]']))
        # A string already scanned as clear is not reused once a block is open.
        scanned=set()
        clean,_=sanitize_payload({'title':'same','content':'a <private>x','problem':'same'},scanned=scanned)
        self.assertEqual((clean['title'],clean['problem']),('same','[PRIVADO]'))
        # A closed block hides only itself, and nothing is carried between payloads.
        clean,changed=sanitize_payload({'title':'a <private>x</private>','content':'kept'})
        self.assertEqual((clean['content'],changed),('kept',True))
        self.assertEqual(sanitize_payload({'content':'kept'}),({'content':'kept'},False))

    def test_an_open_block_hides_the_later_values_of_a_json_string_in_document_order(self):
        secret='hunter2'
        text=json.dumps({'a':'x <private>','b':secret,'c':[secret,{'d':secret}]})
        clean,changed=privacy._sanitize_text(text)
        self.assertTrue(changed)
        self.assertNotIn(secret,clean)
        self.assertEqual(json.loads(clean)['a'],'x [PRIVADO]')
        # Document order: what comes before the block is kept.
        text=json.dumps({'before':'public','a':'<private>','b':secret})
        clean=json.loads(privacy._sanitize_text(text)[0])
        self.assertEqual((clean['before'],clean['a']),('public','[PRIVADO]'))
        self.assertNotIn(secret,json.dumps(clean))
        # The carry runs through the payload and into the JSON of a later field.
        clean,_=sanitize_payload({'title':'t <private>','content':json.dumps({'k':secret})})
        self.assertEqual(clean['content'],'[PRIVADO]')
        clean,_=sanitize_payload({'title':'t','content':json.dumps({'k':'v <private>'}),'problem':secret})
        self.assertEqual((json.loads(clean['content']),clean['problem']),({'k':'v [PRIVADO]'},'[PRIVADO]'))

    def test_a_block_opened_inside_a_redacted_value_stays_open_for_what_follows(self):
        secret='hunter2'
        cases=(
            {'content':'{"api_key":"<private> rest"}','evidence':['later '+secret]},
            {'content':'{"password":"x <private>","b":"'+secret+'"}','evidence':['after']},
            {'content':json.dumps(['curl','-u','user:pw <private>','later '+secret]),'evidence':['after']},
            {'content':json.dumps({'k':'Ab3dE6gH9jK2mN5pQ8sT1vW4x <private>'}),'evidence':['later '+secret]},
        )
        for payload in cases:
            with self.subTest(payload=payload):
                report={}
                clean,changed=sanitize_payload(payload,report=report)
                self.assertTrue(changed)
                self.assertEqual(report,{'private':True})
                self.assertNotIn(secret,json.dumps(clean))
                self.assertNotIn('rest',json.dumps(clean))
                self.assertEqual(clean['evidence'],['[PRIVADO]'])
        # A closed block inside the redacted value hides nothing after it and is not a private block of the payload.
        report={}
        clean,_=sanitize_payload({'content':'{"api_key":"<private>x</private>"}','evidence':['kept']},report=report)
        self.assertEqual((clean['evidence'],report),(['kept'],{}))

    def test_only_a_tag_cut_at_the_very_end_opens_a_block(self):
        for text in ('use <private-key b','a <private-x','<private-'):
            with self.subTest(text=text),self.assertRaises(MemoryError) as caught:
                strip_private(text)
            self.assertEqual((caught.exception.status,caught.exception.code),(422,'invalid_private_block'))
        for text in ('use <private-key b -> c','a <private x> b','a <private b <','a </private\t'):
            with self.subTest(text=text),self.assertRaises(MemoryError):
                strip_private(text)
        for text,expected in (('a <private',('a [PRIVADO]',True)),('a <private\n',('a [PRIVADO]',True)),
                              ('a <private k="v',('a [PRIVADO]',True))):
            with self.subTest(text=text):
                self.assertEqual(strip_private(text),expected)
        with self.assertRaises(MemoryError):
            sanitize_payload({'title':'use <private-key b','content':'whole content'})

    def test_duplicate_json_members_are_visited_in_document_order(self):
        secret='hunter2'
        text='{"z":"public","b":"<private>","b":"ok","c":"'+secret+'"}'
        clean=privacy._sanitize_text(text)[0]
        self.assertNotIn(secret,clean)
        self.assertEqual(json.loads(clean)['z'],'public')
        text='{"a":"x","b":"1","b":"<private>","c":"'+secret+'"}'
        clean=json.loads(privacy._sanitize_text(text)[0])
        self.assertEqual(clean['a'],'x')
        self.assertNotIn(secret,json.dumps(clean))
        # The emitted members keep the position of their first occurrence and the value of their last.
        clean=privacy._sanitize_text('{"b":"1","c":"x <private>","b":"2"}')[0]
        self.assertEqual(clean,'{"[PRIVADO]":"[PRIVADO]","c":"x [PRIVADO]"}')  # the last "b" comes after the block
        clean=privacy._sanitize_text('{"b":"1","c":"password=x","b":"2"}')[0]
        self.assertEqual(clean,'{"b":"2","c":"password=[REDACTADO]"}')

    def test_an_open_block_hides_the_strings_of_structured_after_the_facts(self):
        secret='hunter2'
        payload={'title':'t <private>','content':'c','structured':{'schema':'session-summary.v1','items':[secret,{'k':secret}],'n':3},
                 'category':'decision'}
        report={}
        clean,_=sanitize_payload(payload,report=report)
        self.assertEqual(report,{'private':True})
        self.assertNotIn(secret,json.dumps(clean))
        self.assertEqual(clean['structured'],{'schema':'[PRIVADO]','items':['[PRIVADO]',{'k':'[PRIVADO]'}],'n':3})
        self.assertEqual(clean['category'],'decision')
        # The block opened in the facts reaches it too, and a payload without a block keeps it as it was.
        clean,_=sanitize_payload({'facts':[{'subject':'s <private>','predicate':'p','object':'o'}],'structured':{'a':secret}})
        self.assertEqual(clean['structured'],{'a':'[PRIVADO]'})
        same={'title':'t','structured':{'a':secret,'b':[1,'x']}}
        self.assertEqual(sanitize_payload(same),(same,False))
        # A block closed before it hides nothing of structured.
        clean,_=sanitize_payload({'title':'a <private>x</private>','structured':{'a':'public'}})
        self.assertEqual(clean['structured'],{'a':'public'})
        # A malformed tag inside the metadata is still rejected.
        for payload in ({'category':'a </private>'},{'structured':{'a':'a </private>'}}):
            with self.subTest(payload=payload),self.assertRaises(MemoryError):
                sanitize_payload(payload)

    def test_capture_with_private_text_is_rejected_because_its_fingerprint_covers_it(self):
        pid='fixture-project'
        for content in ('public <private>hunter2</private> tail','public <private>hunter2 and the rest','cut <private'):
            payload={'title':'Safe title','content':content,'source':{'uri':'fixture://public'}}
            value=event(pid,payload=payload)
            value['capture']={'hook_event':'PostToolUse','mode':'full','fingerprint':privacy_digest(
                {'project':pid,'runtime':value['agent_id'],'session':value['session_id'],'event':'PostToolUse','payload':payload})}
            store=Mock()
            with self.subTest(content=content),self.assertRaises(MemoryError) as caught:
                IngestMixin.ingest_event(store,{'id':'writer'},value)
            self.assertEqual((caught.exception.status,caught.exception.code),(422,'invalid_private_block'))
            store.transaction.assert_not_called()
        # Without private text the capture goes on to the transaction, which the Mock store stops there.
        payload={'title':'Safe title','content':'public','source':{'uri':'fixture://public'}}
        value=event(pid,payload=payload)
        value['capture']={'hook_event':'PostToolUse','mode':'full','fingerprint':privacy_digest(
            {'project':pid,'runtime':value['agent_id'],'session':value['session_id'],'event':'PostToolUse','payload':payload})}
        store=Mock()
        try:
            IngestMixin.ingest_event(store,{'id':'writer'},value)
        except Exception:
            pass
        store.transaction.assert_called_once()

    def test_private_text_is_dropped_from_every_text_field_of_a_capture(self):
        secret='NEVER_SAVED_123'
        for tail in (f'<private>{secret}</private> public',f' public <private>{secret} and the rest'):
            body={'tool':'bash','status':'completed','detail':'Keep '+tail}
            payload={'title':'T '+tail,'content':json.dumps(body),'problem':'P '+tail,'correction':'C '+tail,'evidence':['E '+tail],'tags':['capture:full','g '+tail]}
            with self.subTest(tail=tail):
                clean,changed=sanitize_payload(payload)
                self.assertTrue(changed)
                self.assertNotIn(secret,json.dumps(clean))
                self.assertIn('[PRIVADO]',clean['title'])
                if secret in tail and '</private>' not in tail:
                    # The title opened a block that nothing closes: the rest of the payload is hidden with it.
                    self.assertEqual((clean['content'],clean['problem'],clean['evidence'],clean['tags']),('[PRIVADO]','[PRIVADO]',['[PRIVADO]'],['[PRIVADO]']*2))
                else:
                    self.assertEqual(json.loads(clean['content'])['tool'],'bash')
                self.assertFalse(has_sensitive(clean))

    def test_recognized_credentials_are_redacted_without_rewriting_placeholders(self):
        samples=['sk-proj-'+'Z'*48,'AKIA'+'Z'*16,'Bearer '+'Z'*42,'Bearer eyJ'+'z'*12+'.'+'q'*16+'.'+'r'*16,'-----BEGIN PRIVATE KEY-----\naGVsbG8=\n-----END PRIVATE KEY-----','password="longSyntheticCredential123"']
        for text in samples:
            with self.subTest(kind=text[:12]):
                payload,changed=sanitize_payload({'title':'Fixture','content':text})
                self.assertTrue(changed)
                self.assertNotIn(text,payload['content'])
                self.assertFalse(has_sensitive(payload))
        for text in ('password="REDACTED"','secret="example-placeholder-value"','nonsecret="ordinary descriptive prose"','<p>My ordinary documentation</p>'):
            self.assertEqual(sanitize_payload({'content':text}),({'content':text},False))

    def test_redaction_is_pure_idempotent_and_drops_removed_fact_quotes(self):
        value={'content':'before <private>hidden</private> after','evidence':['Bearer '+'Q'*48],'facts':[{'subject':'a','predicate':'b','object':'c','evidence_quote':'<private>hidden</private>'}]}
        original=json.dumps(value)
        sanitized,changed=sanitize_payload(value)
        self.assertTrue(changed)
        self.assertEqual(json.dumps(value),original)
        self.assertEqual(sanitized['facts'],[])
        self.assertEqual(sanitize_payload(sanitized),(sanitized,False))
        self.assertTrue(has_sensitive({'validation':{'evidence':['<private>hidden</private>']}}))

    def test_all_fact_text_fields_drop_sensitive_fact_and_source_metadata_rejects(self):
        token='sk-'+'A'*40
        for field in ('subject','predicate','object','evidence_quote'):
            fact={'subject':'service','predicate':'uses','object':'leases','evidence_quote':'Safe public evidence'}
            fact[field]=token
            sanitized,changed=sanitize_payload({'content':'Safe public evidence','facts':[fact]})
            self.assertTrue(changed)
            self.assertEqual(sanitized['facts'],[])
            self.assertNotIn(token,json.dumps(sanitized))
        for source in ({'uri':'https://fixture.invalid/?token='+token},{'uri':'fixture://safe','label':'Bearer '+'Q'*40}):
            with self.assertRaises(MemoryError) as caught:
                sanitize_payload({'content':'Safe','source':source})
            self.assertEqual(caught.exception.code,'sensitive_source_requires_review')
        ordinary={'title':'Plain','content':'<b>public</b>','source':{'uri':'fixture://safe','label':'Public source','sha256':hashlib.sha256(b'<b>public</b>').hexdigest()}}
        self.assertEqual(sanitize_payload(ordinary),(ordinary,False))


class PrivacyPostgresTests(unittest.TestCase):
    def scan_count(self, operation, fixture):
        with patch.object(privacy, '_sanitize_text', wraps=privacy._sanitize_text) as scan:
            result = operation()
        count = sum(call.args[0] == fixture and not call.kwargs.get('budget_only')
                    for call in scan.call_args_list)
        return result, count

    def test_ingest_reuses_the_scan_of_clear_payload_fields(self):
        store, actor, project = create_core()
        title = 'public scan fixture'
        value = event(project, generate=False, payload={'title': title, 'content': 'Fixture content', 'category': title})
        receipt, count = self.scan_count(lambda: store.ingest_event(actor, value), title)
        self.assertEqual(receipt['status'], 'accepted')
        self.assertEqual(count, 1)

    def test_job_completion_reuses_the_scan_before_materialization(self):
        store, actor, project = create_core(extraction=True)
        job = store.ingest_event(actor, event(project))['jobs'][0]
        with store.transaction() as connection:
            connection.execute(
                "UPDATE memory.jobs SET state='running', fence=1, "
                "lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s", (job,),
            )
        receipt = extraction_receipt()
        title = receipt['payload']['title']
        completed, count = self.scan_count(lambda: store.complete_job(job, 1, receipt), title)
        self.assertTrue(completed)
        # The validated payload is carried through materialization.
        self.assertEqual(count, 1)

    def test_redacted_strings_are_never_reused_as_clear_metadata(self):
        store, actor, project = create_core(extraction=True)
        secret = 'password=synthetic-fixture-value'
        for different_field in (
            {'content': secret},
            {'facts': [{'subject': secret, 'predicate': 'records', 'object': 'fixture'}]},
            {},
        ):
            with self.subTest(field=tuple(different_field)):
                payload = {'title': 'Fixture', 'content': 'Public', 'category': secret, **different_field}
                value = event(project, payload=payload, generate=False)
                with self.assertRaises(MemoryError) as rejected:
                    store.ingest_event(actor, value)
                self.assertEqual((rejected.exception.code, rejected.exception.status),
                                 ('sensitive_source_requires_review', 422))
                with store.transaction() as connection:
                    self.assertIsNone(connection.execute(
                        'SELECT id FROM memory.events WHERE id=%s', (value['event_id'],),
                    ).fetchone())

        job = store.ingest_event(actor, event(project))['jobs'][0]
        with store.transaction() as connection:
            connection.execute(
                "UPDATE memory.jobs SET state='running', fence=1, "
                "lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s", (job,),
            )
        extraction = extraction_receipt()
        extraction['payload'].update(category=secret, content=secret)
        with self.assertRaises(MemoryError) as rejected:
            store.complete_job(job, 1, extraction)
        self.assertEqual((rejected.exception.code, rejected.exception.status),
                         ('sensitive_source_requires_review', 422))
        with store.transaction() as connection:
            self.assertIsNone(connection.execute(
                'SELECT receipt FROM memory.projection_receipts WHERE job_id=%s', (job,),
            ).fetchone())

    def test_sensitive_fact_fields_drop_and_sensitive_identifiers_or_source_never_persist(self):
        store,actor,pid=create_core()
        token='sk-'+'A'*40
        value=event(pid,generate=False,payload={'title':'Safe note','content':'Safe public evidence','facts':[{'subject':'service','predicate':'uses','object':token,'evidence_quote':'Safe public evidence'}]})
        receipt=store.ingest_event(actor,value)
        self.assertTrue(receipt['redacted'])
        self.assertEqual(store.get_item(actor,pid,value['item_id'])['facts'],[])
        bad_sources=[{'uri':'https://fixture.invalid/?api_key='+token},{'uri':'fixture://safe','label':'Bearer '+'Q'*40}]
        for source in bad_sources:
            with self.assertRaises(MemoryError) as caught:
                store.ingest_event(actor,event(pid,generate=False,payload={'title':'Safe','content':'Safe public evidence','source':source}))
            self.assertEqual(caught.exception.code,'sensitive_source_requires_review')
        for field in ('session_id','agent_id'):
            for sensitive in (token,'<private>synthetic-identity-secret</private>'):
                with self.assertRaises(MemoryError) as caught:
                    store.ingest_event(actor,event(pid,generate=False,**{field:sensitive}))
                self.assertEqual(caught.exception.code,'sensitive_source_requires_review')
        with store.transaction() as c:
            events=c.execute('SELECT body,receipt FROM memory.events WHERE project_id=%s',(pid,)).fetchall()
            versions=c.execute('SELECT body FROM memory.item_versions WHERE project_id=%s',(pid,)).fetchall()
            items=c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s',(pid,)).fetchall()
            receipts=c.execute('SELECT receipt FROM memory.projection_receipts WHERE project_id=%s',(pid,)).fetchall()
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['body']['session_id'],value['session_id'])
        self.assertEqual(events[0]['body']['agent_id'],value['agent_id'])
        persisted=json.dumps([events,versions,items,receipts],default=str)
        for private in (token,'Q'*40,'synthetic-identity-secret'):
            self.assertNotIn(private,persisted)

    def test_activity_resume_includes_derived_learning_once_and_is_project_scoped(self):
        store,actor,pid=create_core(extraction=True)
        receipt=store.ingest_event(actor,event(pid))
        initial=store.list_activity(actor,pid,limit=1)
        self.assertEqual(len(initial['items']),1)
        with store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='running',fence=9,lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s",(receipt['jobs'][0],))
        extracted=extraction_receipt()
        extracted['payload']['content']+=' <private>model-generated-private</private>'
        self.assertTrue(store.complete_job(receipt['jobs'][0],9,extracted))
        generated=store.list_activity(actor,pid,initial['next_cursor'],limit=1)
        self.assertEqual(len(generated['items']),1)
        self.assertEqual(generated['items'][0]['event_type'],'learning')
        self.assertEqual(store.get_event_receipt(actor,generated['items'][0]['event_id'])['status'],'accepted')
        self.assertFalse(store.complete_job(receipt['jobs'][0],9,extraction_receipt()))
        self.assertEqual(store.list_activity(actor,pid,generated['next_cursor'])['items'],[])
        self.assertTrue(store.list_activity(actor,pid,limit=1)['has_more'])
        all_items=store.list_activity(actor,pid,limit=100)['items']
        self.assertEqual(len(all_items),2)
        with store.transaction() as c:
            persisted=c.execute('SELECT receipt FROM memory.projection_receipts WHERE job_id=%s',(receipt['jobs'][0],)).fetchone()['receipt']
        self.assertNotIn('model-generated-private',json.dumps(persisted))
        self.assertTrue(all(set(item)=={'id','event_id','project_id','event_type','ref','created_at','cursor'} for item in all_items))
        other=pid+'-foreign'
        store.create_project(actor,{'id':other,'title':'Foreign'})
        reader=Auth(store).authenticate_bearer(store.create_key(actor,{'name':'read','project_ids':[pid],'scopes':['read']})['token'])
        with self.assertRaises(NotFound):
            store.list_activity(reader,other,generated['next_cursor'])

    def test_unclosed_private_block_never_reaches_the_database_or_the_index(self):
        store,actor,pid=create_core()
        private='synthetic-unclosed-'+uuid.uuid4().hex
        value=event(pid,payload={'title':'Safe title','content':f'public <private>{private} and the rest of the text','evidence':['fixture://safe']})
        first=store.ingest_event(actor,value)
        self.assertTrue(first['redacted'])
        with store.transaction() as c:
            data={
                'events':c.execute('SELECT body,receipt FROM memory.events WHERE project_id=%s',(pid,)).fetchall(),
                'versions':c.execute('SELECT body FROM memory.item_versions WHERE project_id=%s',(pid,)).fetchall(),
                'items':c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s',(pid,)).fetchall(),
                'jobs':c.execute('SELECT * FROM memory.jobs WHERE project_id=%s',(pid,)).fetchall(),
            }
        persisted=json.dumps(data,default=str)
        self.assertNotIn(private,persisted)
        self.assertNotIn('the rest of the text',persisted)
        self.assertIn('public [PRIVADO]',persisted)
        # What was inside the block cannot be found: not as a phrase, not as a word, and not through the fields that follow it.
        for phrase in (f'{private} and the rest of the text',private,'rest of the text'):
            with self.subTest(search=phrase):
                self.assertEqual(self.store_search(store,actor,pid,phrase),[])

    def store_search(self,store,actor,pid,query):
        return list(store.search_items(actor,[pid],query))

    def test_an_open_block_hides_the_later_fields_and_both_observation_tools_apply_it(self):
        from memory_platform.extended_store import ExtendedStore
        store,actor,pid=create_core()
        extended=ExtendedStore(store)
        private='synthetic-open-'+uuid.uuid4().hex
        later='synthetic-later-'+uuid.uuid4().hex
        for tool,changes in ((extended.observation_add,{}),(extended.observation_record_event,{'event_type':'note'})):
            payload={'title':'Safe title <private>','content':f'{private} {later}','evidence':['fixture://safe',f'{later} again'],'tags':[later]}
            value=event(pid,generate=False,payload=payload,**changes)
            receipt=tool(actor,value)
            self.assertTrue(receipt['redacted'])
        with store.transaction() as c:
            data=json.dumps([c.execute('SELECT body,receipt FROM memory.events WHERE project_id=%s',(pid,)).fetchall(),
                             c.execute('SELECT body FROM memory.item_versions WHERE project_id=%s',(pid,)).fetchall(),
                             c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s',(pid,)).fetchall(),
                             c.execute('SELECT * FROM memory.jobs WHERE project_id=%s',(pid,)).fetchall()],default=str)
        for secret in (private,later):
            self.assertNotIn(secret,data)
            self.assertEqual(self.store_search(store,actor,pid,secret),[])
        self.assertTrue(self.store_search(store,actor,pid,'Safe title'))  # the text before the tag is still found

    def test_capture_redacts_before_canon_jobs_history_and_activity(self):
        store,actor,pid=create_core()
        private='synthetic-private-'+uuid.uuid4().hex
        key='sk-proj-'+uuid.uuid4().hex+uuid.uuid4().hex
        value=event(pid,payload={'title':'Safe title','content':f'public <private>{private}</private> token {key}','problem':'Issue','correction':'Keep privacy','evidence':['fixture://safe']})
        first=store.ingest_event(actor,value)
        self.assertTrue(first['redacted'])
        self.assertEqual(store.ingest_event(actor,value),first)
        replaced=dict(value,payload=dict(value['payload'],content=value['payload']['content'].replace(key,'sk-proj-'+'A'*64)))
        self.assertEqual(store.ingest_event(actor,replaced),first)
        with store.transaction() as c:
            data={
                'events':c.execute('SELECT body,receipt FROM memory.events WHERE project_id=%s',(pid,)).fetchall(),
                'versions':c.execute('SELECT body FROM memory.item_versions WHERE project_id=%s',(pid,)).fetchall(),
                'items':c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s',(pid,)).fetchall(),
                'audit':c.execute('SELECT * FROM memory.audit_events WHERE project_id=%s',(pid,)).fetchall(),
            }
        persisted=json.dumps(data,default=str)
        self.assertNotIn(private,persisted)
        self.assertNotIn(key,persisted)
        self.assertIn('[PRIVADO]',persisted)
        self.assertIn('[REDACTADO]',persisted)
        activity=store.list_activity(actor,pid,limit=1)
        self.assertEqual(len(activity['items']),1)
        self.assertFalse(any(key in activity['items'][0] for key in ('title','body','content','session_id','agent_id')))
        self.assertEqual(store.list_activity(actor,pid,activity['next_cursor'])['items'],[])
        other=pid+'-other'
        store.create_project(actor,{'id':other,'title':'Other'})
        with self.assertRaises(MemoryError):
            store.list_activity(actor,other,activity['next_cursor'])

    def test_validated_and_approved_sources_require_review_without_mutation(self):
        store,actor,pid=create_core()
        value=event(pid,generate=False,payload={'title':'Source','content':'<private>sensitive original</private>','validation_status':'validated','evidence':['fixture://review']})
        with self.assertRaises(MemoryError) as caught:
            store.ingest_event(actor,value)
        self.assertEqual(caught.exception.code,'sensitive_source_requires_review')
        content='password="sensitiveCredential123"'
        document={'document_id':str(uuid.uuid4()),'version':1,'title':'Approved source','content':content,'source':{'uri':'fixture://approved','sha256':hashlib.sha256(content.encode('utf-8')).hexdigest()},'validation':{'status':'validated','validated_by':'claim','evidence':['fixture://review']}}
        original=json.dumps(document)
        with self.assertRaises(MemoryError) as caught:
            store.publish_document(actor,pid,document)
        self.assertEqual(caught.exception.code,'sensitive_source_requires_review')
        self.assertEqual(json.dumps(document),original)
        with store.transaction() as c:
            self.assertEqual(c.execute('SELECT count(*) AS n FROM memory.events WHERE project_id=%s',(pid,)).fetchone()['n'],0)
            self.assertEqual(c.execute('SELECT count(*) AS n FROM memory.documents WHERE project_id=%s',(pid,)).fetchone()['n'],0)

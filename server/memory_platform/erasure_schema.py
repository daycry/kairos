"""What `admin erase-text` needs from the schema (T-15, K-01): the three marks of version 21 and the inventory of every column that can hold a text.

The inventory is what keeps the erasure complete: `tests/test_erasure.py` reads the catalog of a migrated database and fails when a column that can hold text or JSON is not here, so a later
migration has to say what `erasure.py` does with it."""

SCHEMA = """
-- erased-marks (schema version 21)
-- When the text of an event, a memory or a document was erased for good. NULL: never. Additive: three nullable columns without a default, so no table is rewritten; a previous release ignores them.
-- `memory_items.erased_at` and `documents.erased_at` also close the resource: no version, extraction or publication writes in it again.
-- After every earlier version, on purpose: the ACCESS EXCLUSIVE locks on three large tables are held to the COMMIT of the whole migration. When version 22 is pending too, its index of `memory_items`
-- is built under them, so coming from version 20 or earlier the readings wait as well. Skipped once applied: a repeated `admin migrate` takes no lock.
SET LOCAL lock_timeout = '5s';
DO $erasedmarks$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 21)
       AND (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'memory' AND table_name IN ('events', 'memory_items', 'documents') AND column_name = 'erased_at') = 3 THEN
        RETURN;
    END IF;
    ALTER TABLE memory.events ADD COLUMN IF NOT EXISTS erased_at timestamptz;
    ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS erased_at timestamptz;
    ALTER TABLE memory.documents ADD COLUMN IF NOT EXISTS erased_at timestamptz;
    INSERT INTO memory.schema_versions(version) VALUES (21) ON CONFLICT (version) DO NOTHING;
END
$erasedmarks$;
"""


def migrate_erased_marks(connection):
    """Version 21, after every earlier one. The caller owns the transaction and the advisory lock of the migration."""
    connection.execute(SCHEMA)


# Types that hold no text whatever is written in them. Every other type has to be classified below.
HARMLESS_TYPES = ('integer', 'bigint', 'smallint', 'boolean', 'date', 'timestamp with time zone')

# TEXT      what somebody wrote or a model made from it, and what is computed from it and gives it away (vectors, lexemes): erased.
# HASH      a digest of such a text, which can be guessed when the text is short: replaced by one of the identifiers.
# NAME      the identifier or the name a client chose for a thing (a session, an agent, a request). It stays: it is what a retry is recognised by.
# FIXED     identifiers of the server, closed codes and settings: nobody writes a memory there.
# ACCOUNT   people, keys, sign-ins and applications. Not the text of a memory: `unlink-identity`, `revoke-keys` and the retention windows are for them.
TEXT, HASH, NAME, FIXED, ACCOUNT = 'text', 'hash', 'name', 'fixed', 'account'
# The ones only `--whole-project` erases: they belong to the project and to no memory or document.
PROJECT_ONLY = {
    'projects': ('title',), 'agent_corpora': ('name', 'description', 'filters'), 'audit_events': ('resource_id',),
    'agent_work_lists': ('name', 'canonical_hash', 'state'), 'agent_work_entries': ('list_name', 'request_hash', 'fields', 'receipt'),
    'team_work_lists': ('name', 'canonical_hash', 'state', 'updated_credential'), 'team_work_entries': ('list_name', 'request_hash', 'fields', 'receipt'),
    'usage_batches': ('event_id',),
}
COLUMNS = {
    'memory_items': {'project_id': FIXED, 'id': FIXED, 'canonical_hash': HASH, 'event_type': FIXED, 'payload': TEXT, 'session_id': NAME, 'agent_id': NAME, 'superseded_by': FIXED,
                     'search_vector': TEXT, 'search_vector_es': TEXT, 'search_vector_en': TEXT, 'parent_item_id': FIXED, 'parent_hash': HASH},
    'item_versions': {'project_id': FIXED, 'item_id': FIXED, 'canonical_hash': HASH, 'body': TEXT},
    'events': {'id': FIXED, 'project_id': FIXED, 'canonical_hash': HASH, 'body': TEXT, 'receipt': HASH},  # the receipt keeps `capture_hash`, the digest of a capture
    'documents': {'project_id': FIXED, 'id': FIXED, 'canonical_hash': HASH, 'body': TEXT, 'search_vector': TEXT, 'search_vector_es': TEXT, 'search_vector_en': TEXT},
    'document_versions': {'project_id': FIXED, 'document_id': FIXED, 'canonical_hash': HASH, 'body': TEXT},
    'embeddings': {'project_id': FIXED, 'item_id': FIXED, 'resource_type': FIXED, 'canonical_hash': HASH, 'model': FIXED, 'vector': TEXT, 'embedding': TEXT},
    'embedding_chunks': {'project_id': FIXED, 'item_id': FIXED, 'resource_type': FIXED, 'canonical_hash': HASH, 'model': FIXED, 'embedding': TEXT},
    'jobs': {'id': FIXED, 'project_id': FIXED, 'item_id': FIXED, 'canonical_hash': HASH, 'resource_type': FIXED, 'destination': FIXED, 'operation': FIXED, 'state': FIXED,
             'worker_id': FIXED, 'error_code': FIXED},  # `fail_job` only stores closed codes, never the message of a provider
    'projection_receipts': {'job_id': FIXED, 'project_id': FIXED, 'item_id': FIXED, 'canonical_hash': HASH, 'destination': FIXED, 'receipt': TEXT},  # the one of `extract` is the whole extraction
    'sessions': {'project_id': FIXED, 'id': NAME, 'agent_id': NAME},
    'projects': {'id': FIXED, 'title': TEXT, 'policy': FIXED, 'mapping': FIXED, 'owner_actor_id': FIXED, 'offer_to': FIXED, 'offer_by': FIXED},
    'agent_corpora': {'id': FIXED, 'project_id': FIXED, 'actor_id': FIXED, 'name': TEXT, 'description': TEXT, 'filters': TEXT, 'canonical_hash': HASH, 'primed_hash': HASH, 'session_id': FIXED},
    'agent_corpus_entries': {'corpus_id': FIXED, 'item_id': FIXED, 'canonical_hash': HASH},
    'agent_corpus_queries': {'corpus_id': FIXED, 'session_id': FIXED, 'question_hash': HASH, 'result': TEXT},
    'corpus_answers': {'corpus_id': FIXED, 'project_id': FIXED, 'actor_id': FIXED, 'request_id': NAME, 'request_hash': HASH, 'session_id': FIXED, 'generation_hash': HASH, 'state': FIXED,
                       'question': TEXT, 'model': FIXED, 'result': TEXT, 'error_code': FIXED},
    'agent_work_lists': {'project_id': FIXED, 'actor_id': FIXED, 'name': TEXT, 'canonical_hash': HASH, 'state': TEXT},
    'agent_work_entries': {'project_id': FIXED, 'actor_id': FIXED, 'list_name': TEXT, 'request_id': NAME, 'request_hash': HASH, 'fields': TEXT, 'receipt': TEXT},
    'team_work_lists': {'project_id': FIXED, 'name': TEXT, 'canonical_hash': HASH, 'state': TEXT, 'updated_by': FIXED, 'updated_credential': TEXT},
    'team_work_entries': {'project_id': FIXED, 'actor_id': FIXED, 'list_name': TEXT, 'request_id': NAME, 'request_hash': HASH, 'fields': TEXT, 'receipt': TEXT},
    'item_usage': {'project_id': FIXED, 'item_id': FIXED},
    'usage_batches': {'project_id': FIXED, 'event_id': NAME},
    'review_queue': {'id': FIXED, 'project_id': FIXED, 'item_id': FIXED, 'kind': FIXED, 'status': FIXED},
    'review_runs': {'project_id': FIXED, 'error_code': FIXED},
    'audit_events': {'actor_id': FIXED, 'action': FIXED, 'project_id': FIXED, 'resource_id': TEXT},  # the audit of a work list names it
    'actors': {'id': ACCOUNT, 'username': ACCOUNT, 'password_hash': ACCOUNT},
    'actor_identities': {'issuer': ACCOUNT, 'subject': ACCOUNT, 'actor_id': ACCOUNT, 'email': ACCOUNT},
    'project_grants': {'actor_id': ACCOUNT, 'project_id': ACCOUNT, 'permission': ACCOUNT},
    'pending_links': {'id': ACCOUNT, 'actor_id': ACCOUNT, 'email': ACCOUNT, 'created_by': ACCOUNT, 'consumed_subject': ACCOUNT},
    'invitations': {'id': ACCOUNT, 'token_hash': ACCOUNT, 'created_by': ACCOUNT, 'email': ACCOUNT, 'grants': ACCOUNT, 'used_by': ACCOUNT},
    'api_keys': {'id': ACCOUNT, 'actor_id': ACCOUNT, 'name': ACCOUNT, 'token_hash': ACCOUNT, 'prefix': ACCOUNT, 'project_ids': ACCOUNT, 'scopes': ACCOUNT, 'replaced_by': ACCOUNT, 'limits': ACCOUNT,
                 'quota_root_id': ACCOUNT, 'kind': ACCOUNT, 'client_id': ACCOUNT, 'client_name': ACCOUNT, 'resource': ACCOUNT, 'grant_id': ACCOUNT},
    'web_sessions': {'id': ACCOUNT, 'actor_id': ACCOUNT, 'token_hash': ACCOUNT, 'csrf_hash': ACCOUNT, 'client_ip': ACCOUNT},
    'login_attempts': {'username': ACCOUNT, 'client_ip': ACCOUNT},
    'oidc_states': {'id': ACCOUNT, 'state_hash': ACCOUNT, 'binding_hash': ACCOUNT, 'nonce': ACCOUNT, 'code_verifier': ACCOUNT, 'purpose': ACCOUNT, 'invitation_id': ACCOUNT, 'return_to': ACCOUNT, 'client_ip': ACCOUNT},
    'oauth_clients': {'client_id': ACCOUNT, 'kind': ACCOUNT, 'client_name': ACCOUNT, 'redirect_uris': ACCOUNT, 'grant_types': ACCOUNT, 'metadata': ACCOUNT, 'registered_ip': ACCOUNT},
    'oauth_grants': {'id': ACCOUNT, 'flow': ACCOUNT, 'client_id': ACCOUNT, 'client_name': ACCOUNT, 'redirect_uri': ACCOUNT, 'client_state': ACCOUNT, 'code_challenge': ACCOUNT, 'resource': ACCOUNT,
                     'requested_scope': ACCOUNT, 'status': ACCOUNT, 'actor_id': ACCOUNT, 'project_ids': ACCOUNT, 'scopes': ACCOUNT, 'code_hash': ACCOUNT, 'device_code_hash': ACCOUNT,
                     'user_code_hash': ACCOUNT, 'key_id': ACCOUNT},
}

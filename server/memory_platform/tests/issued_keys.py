"""`Store.create_key` for the tests: an `mp_` key as a server up to 0.6.0 issued it. The server no longer issues one (R26: `POST /v1/keys` gives an `mpo_` token of a CI), but the ones
that exist go on working, so the tests still need them. Importing this module gives the method to `Store`:

    from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)

What those servers did is kept: the free expiry, `admin` on each project and each permission asked for of a session, and the limits and quota family of the issuer for a key issued by a key.
"""
import secrets

from memory_platform.auth import token_hash
from memory_platform.auth_scope import invalidate_auth
from memory_platform.store import Store
from memory_platform.store_auth import _require_public_metadata, audit_issuance_credential
from memory_platform.store_common import as_dict, canonical, new_id


def create_key(self, actor, key):
    data = as_dict(key)
    token, kid = 'mp_' + secrets.token_urlsafe(48), new_id()
    with self.transaction() as c:
        c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
        invalidate_auth(c)
        _, issuer = self._active(c, actor)
        if not issuer:
            self._delegate(c, actor, data['project_ids'], data['scopes'])
        _require_public_metadata(data['name'])
        expires = c.execute('SELECT %s::timestamptz AS at', (data.get('expires_at'),)).fetchone()['at']
        c.execute('INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at) VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s)',
                  (kid, actor['id'], data['name'], token_hash(token), token[:10], canonical(data['project_ids']), canonical(data['scopes']), expires))
        if issuer:
            c.execute('UPDATE memory.api_keys new SET limits=issuer.limits, quota_root_id=root.id, write_quota_day=root.write_quota_day, write_quota_used=root.write_quota_used '
                      'FROM memory.api_keys issuer JOIN memory.api_keys root ON root.id=COALESCE(issuer.quota_root_id,issuer.id) WHERE issuer.id=%s AND new.id=%s', (issuer['id'], kid))
        invalidate_auth(c)
        self._audit(c, actor, 'key.created', resource_id=kid)
        audit_issuance_credential(self._audit, c, actor, 'key.created', kid)
    return {'id': kid, 'name': data['name'], 'token': token, 'key': token, 'project_ids': data['project_ids'], 'scopes': data['scopes'],
            'expires_at': expires.isoformat() if expires else None}


Store.create_key = create_key

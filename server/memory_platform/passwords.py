"""Nobody has a password (CA-19, T-43): the login is Google's (`routes_identity.py`).

`actors.password_hash` stays because migrations only add. What earlier releases stored there is neither read nor changed, and every new account carries one of these markers, which no
release takes for a hash. `tests/test_no_password_reads.py` fails when something else of the service reads the column.
"""

SERVICE_PASSWORD_HASH = '!service-account'  # an account of the service itself: it has no login of any kind (`probe.py`, `store_access.provision_it_service`)
EXTERNAL_PASSWORD_HASH = '!external'  # a person: the login is an identity of `actor_identities`

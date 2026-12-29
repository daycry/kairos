**English** · [Español](operations-access.es.md)

# Keys, users and access limits

People enter the portal with Google. Agents use API keys. There are no passwords. The [identity guide](identity.md) explains each full procedure through the portal, the API and the console; this page gathers what the person who operates the server needs. The portal is in Spanish: this page gives its texts as they are, with a translation.

| I want… | Where |
|---|---|
| To cut off a leaked key | [Leaked key](#a-leaked-key-or-a-lost-machine) |
| To change a key without an interruption | [Rotate](#rotate-a-key) |
| To remove a person | [Remove a person](#remove-a-person) |
| To recover the access of the administrator | [Recover the administrator](#recover-the-access-of-the-administrator) |
| To understand a 429 | [Requests and quota](#request-limits-and-quota) or [logins](#login-limits-and-the-client-address) |
| To know who did what | [Audit](#audit) |

In the advanced deployment, the console commands of this page have this form:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin <command>
```

In the quick package, run the same commands inside `memory-api`. With the ZIP, leave out `-f kairos-compose.yaml`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin <command>
```

## Console commands

| Command | What it does |
|---|---|
| `list-identities [--username U]` | Users, their Google accounts and the pending links |
| `link-identity --username U --email E` | The Google account with that verified address will enter as `U`. It expires after 72 hours (`MEMORY_INVITE_TTL`) |
| `unlink-identity --username U --email E` (or `--all`) | Takes that Google account away and closes the sessions of `U` |
| `set-admin --username U [--off]` | Gives or takes away the global administration |
| `disable-user --username U`, `enable-user --username U` | Suspends or gives back the access |
| `revoke-keys --username U` | Revokes all their keys and tokens, and the approvals that an application has not used yet |
| `revoke-legacy-keys [--dry-run]` | [Retires every `mp_` key](#retire-the-earlier-keys) of a person |
| `set-key-limits --key-id ID …` | [Limits of its own](#give-a-key-its-own-limits) for a key |

They need no session, show no secrets and appear in the audit without an actor. A failure is printed as `<command>_failed: <code>`, with an exit code other than 0. `conflict` means that the command would leave Kairos without an administrator who can enter: it changes nothing.

## Keys of the agents

What you create today is a **CI token** (`mpo_…`), for a process without a browser. The `mp_…` keys of earlier versions still work, but no new ones are created. Here, "key" means either of the two.

A key is shown **only once**, when you create or rotate it. The portal manages them in **Proyecto → Claves** (Project → Keys). The list shows its name, type, first ten characters, projects, permissions, expiry and last use, and to the global administrator, also those of the others with their user. Everybody has their own, with the applications they connected, in **Mi cuenta → Aplicaciones conectadas** (My account → Connected applications). The owner of a project does not see those of the members.

- **Permissions.** A key can never do more than its owner. If you take a permission away from the owner, their keys lose it on the next request.
- **Who.** Only a portal session with `admin` on each project creates a token. A key can neither create nor rotate another one: it gets 403.
- **Level.** Read, write, or read and write. Any other set of permissions answers 422 `invalid_level`.
- **Expiry.** A token is valid for 90, 180 or 365 days. The `mp_…` keys keep theirs, or none. An expired key gets a 401, like a revoked one.
- **Last use.** It is a guide: it is saved at most once a minute. It does not prove that a key has *not* been used.
- **One key per machine or integration**, created from a portal session. That way you can cut one off without stopping the others.

### Rotate a key

The successor is a CI token: it keeps the owner, name, projects, permissions and limits, and it is valid for 90, 180 or 365 days from then. The old one stays valid during the grace period: 24 hours by default, from 0 to 604,800 seconds (7 days).

1. In **Proyecto → Claves**, set **Segundos que sigue valiendo la actual** (Seconds the current one still works) and **Caducidad del token nuevo** (Expiry of the new token), and press **Cambiar por un token nuevo** (Change it for a new token).
2. Write the new one in the private file of the client.
3. Check that the client still connects: ask it for its projects.
4. Revoke the old one, or let the grace period end.

Its owner or the global administrator can rotate it, from a session and with `admin` on its projects. A key that was already rotated, revoked or expired answers 409. So do the ones that are not rotated:

- The token of an application (`reconnect_required`): connect it again.
- The key of a service, such as the probe: its console command renews it.
- A key with `admin`: create a new token and revoke it.

### Retire the earlier keys

The `mp_…` keys of 0.6.0 and earlier still work, and many never expire. When you no longer need them:

1. See which ones are left and whose they are. It changes nothing:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-legacy-keys --dry-run
   ```

2. Change each program: connect it with OAuth or give it a CI token. **Do not forget the keys that you use as the administrator**, because they are retired too:
   - **The one of `--verify-key-file`.** As the general administrator, create a CI token in **Proyecto → Claves** with all the projects and the level **Lectura** (Read), save it in that file, and check it with `python scripts/deploy-memory.py --apply --verify-key-file <file>` in your next update. A token takes up to 100 projects. It expires, so replace it before then.
   - **The ones of your own scripts and scheduled tasks.** Give each one a CI token with only its projects and its level.
3. Retire them all at once:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-legacy-keys
   ```

They stop working at the next request, including those in the grace period of a rotation. It does not touch the tokens (`mpo_…`) nor the keys of the services of the server itself, such as the probe; `service_keys_skipped` counts those of a probe created by an earlier version, which `probe-provision` marks as its own when you run it again. **It cannot be undone.**

### A leaked key or a lost machine

1. **Revoke it**, or rotate it with a grace of 0. It stops being valid on the next request. With the default grace, whoever has it could use it for another 24 hours.
2. If you do not know what else was lost, run `disable-user`: it closes all the sessions and stops all the keys of that person.
3. Look in the [audit](#audit) for the keys or users that it issued: the event `access.credential` holds the identifier of the key that did it. Revoke those you do not recognize.
4. Enable the account again with `enable-user`. The keys that are not revoked work again.

## Users and sessions

### Remove a person

1. **Disable them** in **Diagnóstico → Usuarios** (Diagnostics → Users) or with `disable-user`. Their sessions and keys stop being valid on the next request. Their projects and memories are kept.
2. If they leave for good, also run `revoke-keys`, so that their keys do not come back if the account is ever enabled again.
3. **Transfer their projects.** Disabling does not change the ownership. Offer each project to another person, who must accept it ([identity](identity.md)). Until then, taking permissions away from them in their own project answers 409 `project_owner`.

If an integration uses a key of that person, first create another one in the name of its new owner.

### Close sessions

Each person sees their own in **Mi cuenta** (My account) and can press **Cerrar las demás sesiones** (Close the other sessions). A global administrator can close those of another person in **Diagnóstico → Usuarios**. A session lasts 12 hours at most (`MEMORY_SESSION_TTL`).

### Recover the access of the administrator

- **The account is disabled:** `enable-user --username admin`.
- **They lost their Google account:**

  1. `link-identity --username admin --email new@example.com`. Check the address well: whoever has it will enter as the administrator.
  2. Enter the portal with the new account.
  3. `unlink-identity --username admin --email old@example.com`. It closes all their sessions, also the new one: enter again.

Always have two global administrators. Kairos does not let you disable the last one.

## Request limits and quota

The limits apply per credential: a portal session or a key. Two of them apply per user, adding up all their credentials. Only the daily quota is exclusive to keys.

| Limit | Default | Variable |
|---|---|---|
| Requests per minute, and burst | 160 and 60 | `MEMORY_RATE_LIMIT_PER_MINUTE`, `MEMORY_RATE_LIMIT_BURST` |
| Queries to `GET /v1/auth/me` per minute, and burst | 12 and 12 | `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE`, `MEMORY_RATE_LIMIT_AUTH_ME_BURST` |
| Extra cost of a large write | One more request per 32 KiB | `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` |
| Writes of 32 KiB or more at the same time, in the whole server | 1 | `MEMORY_LARGE_BODY_CONCURRENCY` |
| Writes per key and day, until 00:00 UTC | 9,000 | `MEMORY_WRITE_QUOTA_PER_DAY` |
| Open activity streams per credential | 4 | `MEMORY_STREAMS_PER_CREDENTIAL` |
| Open activity streams per user | 12 | `MEMORY_STREAMS_PER_USER` |
| Activity streams in total | 50 | `MEMORY_STREAMS_MAX` |
| Reads of a user at the same time | 3 | `MEMORY_READS_PER_USER` |

Compose takes them from `.env`. A 0 turns the limit off. What to do about each 429 is in [troubleshooting](operations-troubleshooting.md#429-answers).

### Give a key its own limits

For example, to import many documents with one key without raising the limit of all of them:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin set-key-limits --key-id <id> --write-quota-per-day 50000 --rate-per-minute 600
```

- The options are `--rate-per-minute`, `--rate-burst`, `--write-quota-per-day` and `--streams-per-credential`. `0` turns that limit off for the key.
- **Each call replaces all the previous limits of its own.** Always write every one that you want to keep.
- `--clear` gives the general values back to the key.
- It applies on the next request. There is no control for this in the portal.

### Keys that share a limit

A rotated key and its successor share quota and rate. So do the ones that a key created in 0.6.0 or earlier: a single one can use up the room of the whole family. For a separate integration, create another token: it starts with its own counter.

For the same reason, there is no maximum per person. Someone with a session can create several keys, each with its quota. Review the list from time to time.

### The quota after a crash

The quota count is saved in batches of 32 writes and every minute. If the API crashes, it can forget up to one batch per family of keys. If PostgreSQL does not answer, the API keeps the count in memory, logs `quota_save_deferred`, and some writes get a 429 `rate_limited` with a `Retry-After` of 1 to 5 s.

A write that is refused because it contains a secret does not use quota.

## Login limits and the client address

Kairos limits the Google logins per IP address:

- **30 starts per minute.**
- **10 refused logins in 15 minutes** (`MEMORY_LOGIN_MAX_FAILURES`, `MEMORY_LOGIN_WINDOW`). Google accounts without a user in Kairos, or with an unverified address, count. Good logins, a login cancelled in Google, an expired start and a refused invitation do not.

Whoever goes over gets a 429 with `Retry-After`. A network that shares an address is blocked as a whole: an office behind NAT, the CGNAT of a mobile operator or an IPv6 /64 network. Known limit: several failures at the same time can go above 10, up to the 30 starts per minute.

The log shows `google_login_refused` and `kairos_login_user_failures_total` rises. If you see many and they are not mistakes of your users, limit the requests in your HTTPS proxy.

### If everybody gets a 429 at once

The API sees everybody with the IP address of the proxy. To check it, enter the portal from another machine through your domain and look in **Mi cuenta** at the address of the current session: it must be the public address of that machine.

The normal chain is: HTTPS proxy of the host → `memory-web` → `memory-api`. The API only believes the `X-Forwarded-For` header of the addresses in `MEMORY_TRUSTED_PROXIES`. Compose computes the two right ones: nginx (`10.245.237.2/32`) and the entry from the host (`10.245.237.9/32`).

1. Your HTTPS proxy must be on the same host, connect to `127.0.0.1:5173` and add the address of the client to `X-Forwarded-For`. There is an example in [`Caddyfile.example`](../server/memory_platform/Caddyfile.example).
2. Remove `MEMORY_TRUSTED_PROXIES` from `.env` if you do not need it: a value there replaces the computed ones. Never put a whole network or client addresses in it, because they could choose their own address.
3. On Linux use Docker Engine 28 or later and Compose 2.33.1 or later.
4. Behind Cloudflare, follow [remote server](server-install.md#cloudflare-in-front-of-the-server).

A program on the host itself that connects to `127.0.0.1:5173` can make up the header. This is not a problem on a server without other users.

## Way out to Google

The API reaches Google through `memory-egress`, a proxy that only accepts HTTPS connections to `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com`. `MEMORY_OAUTH_CIMD_HOSTS` adds other exact names, separated by commas, for the [documents of OAuth applications](configuration.md#oauth-applications); it is empty by default. After a change, recreate `memory-api` and `memory-egress`: both read it. `MEMORY_ALERT_WEBHOOK_HOST` adds the host of the [alerts by webhook](operations-monitoring.md#alerts-by-webhook), if you use them.

If nobody can enter and the portal says that Google is not available:

```sh
docker compose --profile memory ps memory-egress
docker compose logs --tail 100 memory-egress
```

| `result` | Meaning |
|---|---|
| 403 | A name that is not allowed, or one that resolves to a private address. Check the DNS of the host |
| 502 | It could not connect: network, DNS or firewall |
| 503 | The 32 connections are busy |
| 504 | The 5 s limit ran out |

The log contains no paths, headers or data.

## Audit

Each access change leaves a row in `memory.audit_events`. `actor_id` is who did it; empty means the console. `prune-tables` deletes those older than 365 days.

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT happened_at, actor_id, action, project_id, resource_id FROM memory.audit_events WHERE action <> 'event.accepted' ORDER BY happened_at DESC LIMIT 50"
```

| Event | What `resource_id` holds |
|---|---|
| `user.disabled`, `user.enabled`, `user.admin_granted`, `user.admin_withdrawn`, `sessions.revoked`, `keys.revoked` | The affected user |
| `identity.link_promised`, `identity.linked`, `identity.unlinked`, `identities.listed` | The affected user; empty if all were listed |
| `invitation.created`, `invitation.revoked`, `invitation.accepted`, `invitation.grant_omitted` | The invitation; never its link or its address |
| `key.created`, `key.revoked`, `key.limits_set`, `key.limits_cleared` | The key |
| `key.rotated` | The old key and the new one |
| `keys.legacy_revoked` | How many keys `revoke-legacy-keys` retired and how many of a service it left |
| `key.kind_set` | The key of the probe that `probe-provision` marked as of a service |
| `grants.replaced` | The user and their permissions before and after |
| `member.set`, `member.removed` | The member of the project and their permissions before and after |
| `project.offered`, `project.declined`, `project.offer_withdrawn`, `project.transferred` | Who receives the project; in a transfer, the old owner and the new one |
| `access.credential` | With which key or session something was issued, and what |
| `access.closed_after_restore` | How many keys, users and permissions a [restore](operations-backup.md#restore-and-put-into-service-with-one-order) closed again |
| `oauth.approved`, `oauth.denied`, `oauth.revoked`, `oauth.code_reused` | The sign-in of an application, or its token |
| `user.created`, `project.created`, `policy.updated` | The new user, or the project |
| `text.erased` | What [`erase-text`](operations-erase.md) erased: identifiers, rows and reason, never the text |

The same table also holds what was done with the content, such as `memory.archived`, `memory.restored`, `document.published` or `review.accepted`, always with identifiers and never with the text. It never contains keys, links or sessions.

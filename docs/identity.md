**English** · [Español](identity.es.md)

# Identity, teams and keys in Kairos

People enter the portal with their Google account. Kairos has no passwords. An application with OAuth connects by itself and gets its token when you approve it. A process without a browser uses a **CI token** (`mpo_…`), which a person creates and which always expires. The `mp_…` keys of earlier versions still work, but no new ones are created. In this guide, "key" means either of the two. The key of an AI provider, if you enable one, is a different thing: whoever installs the server configures it, and only the server uses it.

Create **one user per person, one key per machine and another one per integration**. Limit each key to the projects and permissions it needs. Write down its owner, its destination, its key identifier and its renewal date. Keep the secret value only in the private store of the destination.

| Use | Permissions in the project |
|---|---|
| Read information | `read` |
| Save notes and publish validated documents, without reading | `publish`, `validate`, `write` |
| Read, save notes and publish validated documents | `publish`, `read`, `validate`, `write` |

A CI token has exactly the permissions of one of these three rows: in the portal, **Lectura** (Read), **Escritura** (Write) or **Lectura y escritura** (Read and write).

Rules worth knowing:

- The capture policy of the project can restrict further what a key with `write` stores.
- `admin` lets you administer the project and delegate permissions. To administer the whole instance you need the session of a general administrator.
- A key always belongs to the user who issued it, even when someone else rotates it.
- Only a portal session creates or rotates keys. A key cannot: it gets 403.
- A key can never do more than its owner: the server applies the intersection of both sets of permissions. `admin` on a project counts as all of them, but a key only has the ones it was given, and never `admin` unless it says so. Give the account the permissions that its keys will use.

In this example **Lucía owns the project** `equipo-datos`. She shares it with Marta and is also responsible for the integration. When she leaves, both connections stop. If the integration must outlive her departure, its new owner must issue a key of their own and check the connection before she goes. Leave the issuing of keys to the people responsible for the project.

The portal is in Spanish. This page writes its labels as they appear, with a translation the first time. The code samples keep their Spanish variable names, so they are the same in both languages.

## Members of a project

Only the administrators of a project can list its members. A username can be an e-mail address when the person was invited with it. Any user with an open session can look up another person by exact username or address, and see their username. Whoever reads a project also sees the username of the last person who edited each team list, but only that person and the administrators of the project see the name of the application, token or key they used.

When you change the access level of a member with `PUT`, the member keeps the `admin` permission if they already had it. Check the `admin` field in the answer or in the list. To remove every permission on the project, `admin` included, use `DELETE` on that member.

## Preparation

Choose one way. In the portal, open **Proyecto** (Project). For the API, use a private Python 3 console with `httpx` installed, and keep the variables between blocks.

Start from an [installed server](server-install.md) with the [Google client configured](configuration.md#google-setup-in-memory-api). Run the console commands on the server, from the Kairos folder. Replace the `example.com` addresses with the real ones. If the installation is remote, replace the local origin with the HTTPS origin that it accepts. Give a directory that already exists, outside the repository, that only your account can open. On Windows check its access permissions before you go on.

```python
import os
from getpass import getpass
from pathlib import Path
from httpx import Client

origen = "http://127.0.0.1:5173"
directorio = Path(input("Directorio privado existente: ")).expanduser().resolve(strict=True)
proyecto = "equipo-datos"

cookie = "__Host-memory_session" if origen.startswith("https:") else "memory_session"

def entrar(titular):
    cliente = Client(base_url=origen, headers={"Origin": origen})
    cliente.cookies.set(cookie, getpass("Cookie " + cookie + " de " + titular + ": "))
    acceso = cliente.get("/v1/auth/me").raise_for_status().json()
    cliente.headers["X-CSRF-Token"] = acceso["csrf_token"]
    return cliente

def guardar(respuesta, campo="token"):
    dato = respuesta.raise_for_status().json()
    ruta = directorio / (dato["id"] + ".key")
    with open(ruta, "x", opener=lambda ruta, flags: os.open(ruta, flags, 0o600)) as fichero:
        fichero.write(dato[campo])
    return dato["id"], ruta

def emitir(cliente, nombre, permisos, dias=90):
    datos = {"name": nombre, "project_ids": [proyecto], "scopes": permisos,
             "ttl_days": dias}
    return guardar(cliente.post("/v1/keys", json=datos))
```

To use the API as a person, first enter the portal with Google and copy the value of the session cookie from the browser tools: `__Host-memory_session` with HTTPS, `memory_session` without it. It is a credential: type it only in your private console, and close the session when you finish. When the console reads it, it receives a new `X-CSRF-Token`, and the portal renews it too when it needs it. If the console then answers 403, read `GET /v1/auth/me` again.

Each client keeps its own cookie and CSRF header. If you call `GET /v1/auth/me` again with a session, update `X-CSRF-Token` with the new `csrf_token`. Keys and invitation links are shown only when you create them. If you lose the answer, or the file cannot be written, check the inventory and revoke the unsaved one before you repeat. Do not print the answers of the creation calls.

**With the quick package**, the assistant already created `admin`: skip step 1. In the console commands, replace `docker compose --profile memory-admin run --rm --no-deps memory-admin` with `docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin`. With the ZIP, leave out `-f kairos-compose.yaml`.

## 1. First administrator

`bootstrap` creates the first account, `admin`, in an empty database. With `--google-email`, the Google account that has that verified address enters as `admin` the first time it signs in, within the next 72 hours (`MEMORY_INVITE_TTL`). From then on the account is linked by its Google identifier, and the address no longer counts. If you installed with `deploy-memory.py --apply --fresh --google-email`, this step is already done.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin bootstrap --google-email admin@example.com
```

**If you upgrade from 0.5.0 or an earlier version**, do not run `bootstrap`: the accounts already exist and keep their permissions and keys, but none of them can enter the portal until it has a Google account. Link the administrator first and then the others with `link-identity`, as in [step 9](#9-recovery-of-the-administrator). The keys of the agents keep working in the meantime.

Open the portal, press **Entrar con Google** (Sign in with Google) and choose that account. To go on with the API, open the session in the console.

```python
general = entrar("administrador general")
```

## 2. Add a person

Nobody signs up alone. The general administrator creates a single-use link and sends it through a private channel; Kairos sends no e-mail. With an address, the link only works for the Google account that has it verified. Without one, it works for whoever receives the link. It expires after 72 hours, and you can revoke it while nobody has accepted it. Registration with a password was removed: `POST /v1/users` answers 410 `use_invitation`.

**Portal.** Open **Diagnóstico → Usuarios → Invitar a una persona** (Diagnostics → Users → Invite a person), fill in **Correo de Google** (Google address), choose the access to existing projects, press **Crear invitación** (Create invitation) and copy the link.

**API.** Each link goes to a private file. If the person must already have access to a project, add `"grants": [{"project_id": "id", "level": "read"}]` with the level `read`, `write` or `read_write`. Send each person their link, then delete both files.

```python
def invitar(correo):
    return guardar(general.post("/v1/invitations", json={"email": correo}), "url")

invitacion_lucia, enlace_lucia = invitar("lucia@example.com")
invitacion_marta, enlace_marta = invitar("marta@example.com")
```

The person opens the link and presses **Aceptar con Google** (Accept with Google). Their username is the address of that account. They receive a personal project, plus the offered access that the inviter can still give.

| Message on acceptance | Reason |
|---|---|
| «La invitación ya no sirve» (The invitation no longer works) | It is used, revoked or expired, its creator is no longer a general administrator, or a user with that name already exists |
| «La invitación es para otra cuenta de Google» (The invitation is for another Google account) | The address of the Google account is not the one of the invitation. The link still works |
| «Esa cuenta de Google ya tiene un usuario en Kairos» (That Google account already has a Kairos user) | That Google account is already linked. Use **Entrar con Google**; the link is not spent |

An existing user needs no invitation: the operator links their Google account with `link-identity`.

From here on, each person uses their own session in their own terminal. If you use separate consoles, repeat the preparation in each one and share only the identifiers you need.

## 3. Own and shared project

**Portal.** As Lucía, create the project in **Proyecto → Captura** (Project → Capture). Then open **Proyecto → Compartir** (Project → Share), write Marta's exact email, choose the level and press **Dar acceso** (Give access). From the same page you change her level or remove her access.

**API.** Whoever creates a project owns it and has every permission. Capture starts off; the example opens it to summaries so that the machine can save a note. Marta must have accepted her invitation.

The policy is set in its own call. If you send `capture_mode` or `temporal_projection` when you create the project, they are not applied: the answer names them in `ignored`. So a script never starts to save what people write without somebody choosing it.

```python
titular = entrar("lucia")
_ = titular.post("/v1/projects", json={"id": proyecto, "title": "Equipo de datos"}).raise_for_status()
_ = titular.put(f"/v1/projects/{proyecto}/policy", json={"capture_mode": "summary", "temporal_projection": False}).raise_for_status()
marta = titular.get("/v1/users/lookup", params={"q": "marta@example.com"}).raise_for_status().json()["actor_id"]
_ = titular.put(f"/v1/projects/{proyecto}/members/{marta}", json={"level": "read"}).raise_for_status()
```

## 4. Add a machine

**Portal.** As Lucía, open **Proyecto → Claves** (Project → Keys), type `lucia-portatil`, choose `equipo-datos`, the permissions **Lectura y escritura** (Read and write) and the expiry **90 días** (90 days). Press **Crear token** (Create token), save the value on the machine and press **Cerrar** (Close). Write down the name and the prefix shown under **Tokens y claves emitidos** (Issued tokens and keys). If you need the identifier for the API, look for that pair in `GET /v1/keys`.

**API.** `ttl_days` is required, and it is 90, 180 or 365. The permissions must be exactly those of a level, in any order. Configure the [client](install.md#connect-with-a-key) with the file in `equipo_ruta`. The file name is the identifier of the key.

```python
equipo_id, equipo_ruta = emitir(titular, "lucia-portatil", ["publish", "read", "validate", "write"])
```

## 5. Add an integration

**Portal.** In **Proyecto → Claves**, type `custom-agents`, choose `equipo-datos`, the permissions **Lectura y escritura** and the expiry. Press **Crear token** and save the value in the store of the integration.

**API.** Give the file in `integracion_ruta` only to the integration.

```python
integracion_id, integracion_ruta = emitir(titular, "custom-agents", ["publish", "read", "validate", "write"])
```

To check the MCP connection, call `projects` with `{}` and then `capture_policy` with `{"project_id":"equipo-datos"}`. The project must be in the list, and `capture_allowed` says whether the policy of the project lets that key save captures. See the [integration contract](integration.md) to test the publication.

**Applications that sign in by themselves.** An agent with OAuth needs no key: it [registers, asks for access and gets a token](configuration.md#oauth-applications). It opens a page of the portal in the browser. Sign in there, check which application asks and where it goes back to, choose **Nivel de acceso** (Access level), **Proyectos** (Projects) and **Duración del acceso** (Duration), and press **Permitir acceso** (Allow access) or **Rechazar** (Refuse). Allow it only if you have just started that connection. An application that registered itself is shown as not verified, even if it calls itself Kairos. The request is good for 10 minutes; if it expires, connect again from the program.

**A computer without a browser.** On a server, or over SSH, `kairos-mem` signs in with a code. You need Kairos 0.7.0 or later and `kairos-mem` 1.4.3 or later:

1. On that computer, run `kairos-mem login --device`. It shows an address (`/app/device` of your Kairos) and a code of 8 letters, such as `BCDF-GHJK`.
2. Open the address in the browser of any other device, such as your phone, and sign in with Google.
3. Write the code and press **Continuar** (Continue). If you opened the complete link, the code is already there.
4. Check that the code on the page is the one that the program shows. Choose the level, the projects and the duration, and press **Permitir acceso** (Allow access). The program goes on by itself in a few seconds.

Only write a code that a program you have just started gave you. If somebody sent you the link or the code, refuse it: with your approval, their computer would enter with your account. The code is good for 10 minutes. After five wrong codes you have to wait up to 15 minutes to write another one; the rest of the portal goes on working. Only `kairos-mem` can connect this way.

**Connected applications.** In **Mi cuenta** (My account), **Aplicaciones conectadas** shows everything that enters Kairos with your account: applications, CI tokens and earlier keys, with their type, how they start, projects, permissions, creation, expiry and last use. If you use the same program on several machines, compare **Empieza por** (Starts with) with the token that each one keeps. Press **Revocar** (Revoke) and confirm to cut one off: its next request gets a 401. You only see your own. The owner of a project **does not see the applications of the other members**; to cut their access, remove the person from the project. The general administrator sees and revokes those of everybody in **Proyecto → Claves**, with the user of each one. Connecting an application again does not revoke its earlier token: revoke it here.

## 6. Rotation

**Portal.** In **Proyecto → Claves**, find the key by name and prefix. Set **Segundos que sigue valiendo la actual** (Seconds the current one still works) and **Caducidad del token nuevo** (Expiry of the new token), and press **Cambiar por un token nuevo** (Change it for a new token). For an immediate cut, type 0 seconds and press **Confirmar** (Confirm) when asked. Save the new token and replace the file that the client uses.

**API.** The example cuts the old access at the next request. For a planned change choose between 1 and 604800 seconds; the default is 86400. The result is always a CI token, valid for `ttl_days` days (90, 180 or 365; 90 if you do not say), with the same owner, name, projects, permissions and limits. The token of an application, the key of a service and a key with `admin` cannot be rotated: they answer 409.

```python
anterior_id = equipo_id
equipo_id, nueva_ruta = guardar(titular.post(f"/v1/keys/{anterior_id}/rotate",
                                             json={"grace_seconds": 0}))
equipo_ruta = nueva_ruta.replace(equipo_ruta)
```

The last line replaces the file of step 4 in the same private directory. Keep the path that the client uses. If the replacement fails, keep the new file and finish the change before you go on. Check the connection from the installed client. If you gave a grace period, revoke the old identifier when the change is done. Keep both identifiers while both are active.

## 7. Lost laptop

From another trusted machine, use a session of the owner and the identifier of the lost laptop. Include any earlier key that is still in its grace period.

**Portal.** Press **Revocar** (Revoke) in **Proyecto → Claves** and confirm. In **Mi cuenta** (My account), press **Cerrar las demás sesiones** (Close the other sessions). If Lucía cannot enter, the general administrator can revoke the key and press **Cerrar sesiones** (Close sessions) in **Diagnóstico → Usuarios**. If you do not know how much was exposed, disable the account for a while.

**API.** With the owner connected from the trusted machine, replace `equipo_id` with the identifier you wrote down and run the three steps: the last one issues the key of the new machine. You do not need the lost file.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
_ = titular.post("/v1/auth/sessions/revoke-others").raise_for_status()
equipo_id, equipo_ruta = emitir(titular, "lucia-portatil-nuevo", ["publish", "read", "validate", "write"])
```

If the access to the Google account was lost too, recover it with Google and review the whole inventory. The [operating procedures](operations-access.md#keys-of-the-agents) explain how to check what was issued with the key.

## 8. Retire a machine

**Portal.** In **Proyecto → Claves**, select the key of the machine, press **Revocar** and confirm. Repeat with the earlier ones that are still in their grace period.

**API.** As the owner, retire the active key. A later request with that key receives 401. Check that the integration still works, and remove the file from the machine.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
```

<a id="9-recuperación-del-administrador"></a>

## 9. Recovery of the administrator

Kairos stores no password to recover. If the administrator loses their Google account and cannot recover it with Google, the operator links another one from the console of the server. The same commands work for any user. They need no session and no key, they show no secret, and each one leaves its event in the audit log, without an actor.

First see who can enter, then prepare the link. It lasts 72 hours (`MEMORY_INVITE_TTL`). It is spent by the first sign-in of a new Google account that has that verified address. It replaces the pending links of that user and of that address. Check the address with care: whoever has it will enter as the administrator.

**Use a Gmail or Google Workspace address.** Only in those two cases does Google answer for who has the address today. A Google account can also carry an address from another provider, for example one of your own domain whose mail is not at Google. That address counts as verified because its owner proved it one day, but it does not prove who has it now. The same is true for an invitation. If everybody uses Workspace, limit access to your domains with [`MEMORY_OIDC_ALLOWED_DOMAINS`](configuration.md#google-setup-in-memory-api). After the person enters, run `list-identities` again and check that the linked account is theirs.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin list-identities
docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin-nueva@example.com
```

Enter the portal with the new account. A Google account that already belongs to another user always enters as that user, and does not spend the link.

```python
general = entrar("administrador general")
```

Then remove the lost account. The command closes every session of the user, the new one too: enter again. With `--all` instead of `--email` it removes all of them. The keys of the user stay active until you revoke them.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin unlink-identity --username admin --email admin@example.com
```

`set-admin --username U` makes another person a general administrator, and `set-admin --username U --off` takes the role away. Neither that command nor `unlink-identity` can leave the instance without an active administrator who can enter: they end with `conflict` and change nothing. Always keep two general administrators.

If the account is disabled, enable it before you link it: another general administrator presses **Rehabilitar** (Enable) in **Diagnóstico → Usuarios**, or the operator uses `enable-user`. `POST /v1/auth/password` and `admin set-password` were removed: they answer `password_auth_removed` and change nothing.

## 10. Remove a person

**Portal.** As the general administrator, open **Diagnóstico → Usuarios** (Diagnostics → Users), find Lucía, press **Deshabilitar** (Disable) and confirm. In **Proyecto → Claves**, revoke the remaining keys of her inventory if the departure is final. Her projects are still hers: [transfer them](#transfer-the-ownership-of-a-project) if someone must go on with them.

Kairos answers 409 if you disable the last active administrator, or the only one with a linked Google account. Let another administrator enter first (`link-identity` and a first login).

**API.** Disabling closes every session and stops every key of the owner.

```python
general = entrar("administrador general")
usuarios = general.get("/v1/users").raise_for_status().json()["items"]
usuario_id = next(u["id"] for u in usuarios if u["username"] == "lucia@example.com")
_ = general.patch(f"/v1/users/{usuario_id}", json={"disabled": True}).raise_for_status()
```

**Console.** In a final departure also revoke all her keys, so that they do not work again if the account is enabled some day.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-keys --username lucia@example.com
```

**Rehabilitar** gives access back to the valid keys that were not revoked. Closed sessions stay closed. For a temporary suspension, skip the final revocations.

## When you finish

Close the general session and both clients. Lucía's session was already closed by her departure. If you stop the example earlier, also call `POST /v1/auth/logout` with every session that is still active.

```python
_ = general.post("/v1/auth/logout").raise_for_status()
general.close()
titular.close()
```

<!-- portal-parity -->

## What the portal, the API and the console can do

The capability column gives the action or the map that `GET /v1/auth/me` publishes. For content operations it gives the project permission or the access condition. The server checks every operation. The console column gives the equivalent `admin` command. A dash means that you use the portal or the API.

| Action | API operation | Capability or condition | Console command |
|---|---|---|---|
| Enter with Google or accept an invitation | `POST /v1/auth/google/start` | Active account with its Google identity linked, or the link of a valid invitation | — |
| See the account and its capabilities | `GET /v1/auth/me` | Session | — |
| Leave | `POST /v1/auth/logout` | Session | — |
| See my linked identities | `GET /v1/auth/identities` | `account.sessions` | — |
| See my sessions | `GET /v1/auth/sessions` | `account.sessions` | — |
| Close the other sessions | `POST /v1/auth/sessions/revoke-others` | `account.sessions` | — |
| See what an application asks for | `GET /v1/oauth/requests/{request_id}` | Session | — |
| Allow or refuse its access | `POST /v1/oauth/requests/{request_id}/decision` | Session, and every permission of the level in each chosen project | — |
| Write the code of a computer without a browser | `POST /v1/oauth/device/verify` | Session | — |
| List users | `GET /v1/users/directory` | `users.list` | — |
| Disable or enable | `PATCH /v1/users/{user_id}` | `users.manage` | `admin disable-user` / `admin enable-user` |
| Replace permissions | `PUT /v1/users/{user_id}/grants` | `users.manage` | — |
| See the invitations | `GET /v1/invitations` | `invites.manage` | — |
| Invite a person | `POST /v1/invitations` | `invites.manage` | — |
| Revoke an invitation | `DELETE /v1/invitations/{invitation_id}` | `invites.manage` | — |
| See the text generation in use | `GET /v1/generation` | General administrator, with a session | `admin generation-status` |
| Ask for a change of the text generation | `POST /v1/generation/requests` | General administrator, with a session | `admin generation-request` |
| Withdraw the change that waits | `DELETE /v1/generation/requests/{request_id}` | General administrator, with a session | `admin generation-cancel` |
| See the sessions of a user | `GET /v1/users/{user_id}/sessions` | `users.manage` | — |
| Close their sessions | `POST /v1/users/{user_id}/sessions/revoke` | `users.manage` | — |
| List applications, tokens and keys, with their last use (`?project_id=` filters) | `GET /v1/keys` | Your own, or all of them in the general administration | — |
| Create a CI token | `POST /v1/keys` | Session with `admin` on each project (`tokens.ci`) | — |
| Rotate a key | `POST /v1/keys/{key_id}/rotate` | Session of the owner or of the general administration, with `admin` on each project | — |
| Revoke an application, a token or a key | `DELETE /v1/keys/{key_id}` | Owner or administration of its projects | — |
| See projects (`?view=summary`, without counts) | `GET /v1/projects` | Visible projects | — |
| Create a project | `POST /v1/projects` | `projects.create` | — |
| See the policy | `GET /v1/projects/{project_id}/policy` | Read (the portal shows it to administrators) | — |
| Save the policy | `PUT /v1/projects/{project_id}/policy` | Project administration | — |
| See who may enter a project | `GET /v1/projects/{project_id}/members` | Project administration, with a session | — |
| Find a person by their exact email or username | `GET /v1/users/lookup` | Session | — |
| Give access or change the level | `PUT /v1/projects/{project_id}/members/{actor_id}` | Project administration, with a session | — |
| Remove an access, or leave | `DELETE /v1/projects/{project_id}/members/{actor_id}` | Project administration, with a session. To leave, the person itself with its session, if it is not the owner | — |
| Offer the project to another person | `PUT /v1/projects/{project_id}/owner` | Owner or general administration, with a session | — |
| Withdraw the offer | `DELETE /v1/projects/{project_id}/owner/offer` | Owner or general administration, with a session | — |
| Accept a project | `POST /v1/projects/{project_id}/owner/accept` | Session of whoever receives the offer | — |
| Decline a project | `POST /v1/projects/{project_id}/owner/decline` | Session of whoever receives the offer | — |
| See whether the server extracts facts | `GET /v1/projects/{project_id}/capture-policy` | Read (the portal shows it to administrators) | — |
| Extract what stopped while it was off | `POST /v1/projects/{project_id}/extraction/reprocess` | Project administration | — |
| See what is pending and what is new (Inicio) | `GET /v1/overview` | Read | — |
| Search | `POST /v1/search` | Read | — |
| Ask for context | `POST /v1/context` | Read | — |
| See the detail | `POST /v1/details` | Read | — |
| Explore the map | `POST /v1/graph` | Read | — |
| Save memory | `POST /v1/events` | Write and the capture policy | — |
| Read notes | `GET /v1/notes` | Read | — |
| Open the card of a memory, with its history | `GET /v1/notes/{item_id}/versions` | Read | — |
| See how much a memory is used, in its card | `GET /v1/notes/{item_id}/usage` | Read | — |
| See how much the memory of a project is used | `GET /v1/projects/{project_id}/usage` | Read | — |
| Say what was injected and used, with a key or a token | `POST /v1/projects/{project_id}/usage` | Read | — |
| See the proposals of “Revisión” | `GET /v1/projects/{project_id}/review` | Validate and read | — |
| Accept, snooze or dismiss a proposal | `POST /v1/projects/{project_id}/review/{review_id}` | Validate | — |
| Archive a memory | `POST /v1/notes/{item_id}/archive` | Validate | — |
| Take a memory out of the archive | `POST /v1/notes/{item_id}/unarchive` | Validate | — |
| See what was withdrawn, in “Papelera” | `GET /v1/projects/{project_id}/trash` | Write and read | — |
| Recover a withdrawn memory | `POST /v1/projects/{project_id}/trash/{item_id}/restore` | Write; also validate if it, or what was extracted from it, was validated | — |
| Read a memory whole, to validate or correct it | `POST /v1/projects/{project_id}/observations/get` | Read | — |
| See the rules | `GET /v1/rules` | Read | — |
| See work sessions | `GET /v1/sessions` | Read | — |
| See what a session did | `GET /v1/sessions/{session_id}/summary` | Read | — |
| See the history | `GET /v1/history` | Read | — |
| Follow the activity (`?start=now`, only what is new) | `GET /v1/activity` | Read | — |
| See the activity log | `GET /v1/activity-log` | Read | — |
| See the operations | `GET /v1/jobs` | Read | — |
| Retry an operation | `POST /v1/jobs/{job_id}/retry` | Write | — |
| Retry up to 50 operations of a project | `POST /v1/jobs/retry` | Write | — |
| See the queue, its workers, and how the last scheduled copy and the last probe ended | `GET /v1/queue` | General administration, with a session | — |
| See the documents in force | `GET /v1/projects/{project_id}/manifest` | Read | — |
| Publish a document | `POST /v1/projects/{project_id}/documents` | Publish and validate | — |
| Retire a document | `DELETE /v1/projects/{project_id}/documents/{document_id}` | Publish and, for validated documents, validate | — |
| Read own work | `GET /v1/projects/{project_id}/work-state` | Read | — |
| Save own work | `POST /v1/projects/{project_id}/work-state` | Read and write | — |
| Archive an own list or bring it back | `POST /v1/projects/{project_id}/work-state/archive` | Read and write | — |
| Read team work | `GET /v1/projects/{project_id}/team-work` | Read | — |
| Save team work | `POST /v1/projects/{project_id}/team-work` | Read and write | — |
| Archive a list of the team or bring it back | `POST /v1/projects/{project_id}/team-work/archive` | Read and write | — |
| See the corpora | `GET /v1/projects/{project_id}/corpora` | Read | — |
| Create a corpus | `POST /v1/projects/{project_id}/corpora` | Read and write | — |
| Prepare or restart a conversation | `POST /v1/projects/{project_id}/corpora/{name}/prime` | Read and write | — |
| Rebuild a corpus | `POST /v1/projects/{project_id}/corpora/{name}/rebuild` | Read and write | — |
| Ask the corpus | `POST /v1/projects/{project_id}/corpora/{name}/answers` | Read and write | — |
| See an answer | `GET /v1/projects/{project_id}/corpora/{name}/answers/{request_id}` | Read and write | — |

The portal calls `GET /v1/users/directory` to show the exact state and permissions of each project. `GET /v1/users` keeps the earlier summary. Delegated registration works without that list.

**Console only.** `admin set-key-limits` sets the individual limits of a key. `admin link-identity`, `admin unlink-identity`, `admin list-identities` and `admin set-admin` manage the Google accounts and the general administrator role. `admin revoke-keys` revokes all the keys of a user at once, and `admin revoke-legacy-keys` the `mp_` keys of [everybody](operations-access.md#retire-the-earlier-keys). Only the operator has them.

<a id="transferir-la-propiedad-de-un-proyecto"></a>

## Transfer the ownership of a project

**Portal.** In **Proyecto → Compartir** (Project → Share), choose one of the people with access and press **Ofrecer el proyecto** (Offer the project). They see the offer in **Inicio** (Home) and accept or decline it. Until then nothing changes, and you can press **Retirar la oferta** (Withdraw the offer). Removing the access of a person also withdraws an offer made to them, from the portal and with the API.

The owner or the general administrator can offer a non-personal project with `PUT /v1/projects/{id}/owner` and the body `{"actor_id":"id-of-the-receiver"}`. If the receiver already owns it, the server answers 409 `offer_to_owner`, keeps the earlier offer and records no event. If it accepts the offer, it answers 202 and replaces the earlier one. Until the receiver accepts, the project keeps its owner, its permissions and its place in the quota.

The session of the receiver only sees a valid offer in `capabilities.projects.<id>.owner_offer`, even though they have no access to the content yet. They can accept with `POST /v1/projects/{id}/owner/accept` or decline with `POST /v1/projects/{id}/owner/decline`. Keys and the bootstrap access cannot answer. Whoever may transfer the project can withdraw the offer with `DELETE /v1/projects/{id}/owner/offer`. Kairos withdraws it too when the receiver loses the access to the project or their account is disabled. A lower level does not withdraw it.

On acceptance the server checks again the authority of the sender and the quota of the receiver. If there is no room, the offer stays pending. The new owner gets `admin`, and the former one keeps their permissions. Disabling the receiver withdraws all their pending offers. Enabling them again does not bring the offers back.

**When an owner leaves.** Even if the account is disabled, `replace_grants` (`PUT /v1/users/{id}/grants`) refuses the whole replacement with 409 `project_owner` when it omits a project the user owns, or removes a permission on it. To remove those permissions, the general administrator offers each non-personal project to themselves or to another active user. The receiver accepts from their own session. Once the ownership has moved, the administrator can remove the permissions of the former owner.

## Known limits of the Google sign-in

- **Two tabs at once.** The browser keeps only one sign-in in progress. If you press **Entrar con Google** or **Aceptar con Google** in two tabs, only the last one counts: the other returns to the sign-in page with an error. Start again in one tab.
- **The invitation link in the history.** The link carries its code after `#`, so it never reaches the server or its logs, and the portal removes it from the address bar when it opens. Even so, the history of the browser, or its synchronisation between machines, can keep it. The code stops working when it is accepted, revoked or expired. Do not open the invitation on a shared computer, and revoke one that another person may have seen.

---
design: "identity-oauth"
titulo: "Identidad y autorización con OAuth (iniciativa identity-oauth)"
estado: aprobado              # borrador | aprobado | obsoleto
creado: "2026-12-16"
actualizado: "2026-12-16"
spec: spec.md
evaluacion: "evaluation.md"
plan: improvement-plan.md
adr: "pendiente"              # pasada 1: la decisión se propone a knowledge-curation en la pasada 2, con la opción validada
opcion_elegida: "O1"   # se fija SOLO con la validación del usuario (pasada 2)
generacion:
  inicio: 2026-12-16T18:06:52Z
  fin: 2026-12-16T18:35:31Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 60000, cache_creacion: 200000, cache_lectura: 3000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 0.87          # estimado: 260.000 facturables / 300.000 tok/h
  duracion: 29m           # reloj según usage-meter; pasada 1
  ratio_usado: 300000     # default no calibrado
---

# Diseño — Identidad y autorización con OAuth (iniciativa identity-oauth)

> **Spec:** [`spec.md`](spec.md) (aprobada; CA-15 ampliado en `89c0619`, K8 añadido en `f19a39e`) · **Evaluación:** [`evaluation.md`](evaluation.md) (go con condiciones, 4 hitos; no cubre K8) · **Plan:** [`improvement-plan.md`](improvement-plan.md) · **ADR:** pendiente (se propone en la pasada 2)

| | |
|---|---|
| **Estado** | aprobado |
| **Opción elegida** | **O1** — servidor de autorización propio dentro de `memory-api` (decisión delegada del usuario, `/goal` 2026-12-16: «implementa todo… de la forma más limpia posible»; sin dependencias nuevas, reversible a O3) |
| **Validada por el usuario** | pendiente |

## 1. Contexto y restricciones

La spec convierte a Kairos en su propio servidor de autorización OAuth 2.1, con Google solo como proveedor de identidad (K2, K4). Además:

- retira las contraseñas y da propietario a los proyectos (K1);
- reorganiza el portal (K7);
- corrige el MCP según el informe de Social Scheduler (K0);
- desde `f19a39e`, extrae el cliente `client/` a un repositorio nuevo, `kairos-mem`, que será el plugin de memoria e implementará el cliente OAuth de K5 (K8, CA-72 a CA-74).

La evaluación pide pasar por diseño antes del plan. Debe cerrar D-01 a D-08 y tres puntos más: la biblioteca JOSE, la marca de obsolescencia sin romper `test_contract_additive.py` y el tope de aristas del Mapa. El orquestador añade el contrato para custom-agents (CA-48) y, en `89c0619`, `capabilities.projects` con los permisos efectivos por proyecto (CA-15).

Este documento cierra todos esos puntos. Lo que no depende de la opción global va en «Decisiones comunes» (DC-01 a DC-17). El usuario solo elige dónde vive y cómo se construye el servidor de autorización (O1, O2 u O3).

**Qué hay hoy** (verificado sobre `f19a39e`, que respecto a `6d8590b` solo cambia la spec):

| Tema | Hecho | Dónde |
|---|---|---|
| Credenciales | `api_keys` no guarda tipo, cliente ni recurso; el Bearer se busca por hash | `server/memory_platform/schema.sql:6`, `server/memory_platform/auth.py:88-95` |
| Sesión del portal | Cookie `SameSite=Strict` y `HttpOnly`; el CSRF va por cabecera y origen | `server/memory_platform/app.py:427`, `app.py:346-357` |
| Errores 401 | `Unauthorized` no lleva cabeceras; `error()` solo añade `Retry-After` | `server/memory_platform/errors.py:14-16`, `app.py:313-326` |
| `kairos-mcp` | Sus dos caminos de 401 devuelven el cuerpo del MCP interno y ninguno envía `WWW-Authenticate` | `mcp/kairos_mcp/auth.py:60,93` |
| Validación MCP | `kairos-mcp` valida con el `inputSchema` del contrato, precompilado. Ningún esquema tiene `additionalProperties: false`, así que hoy un argumento desconocido se ignora | `mcp/kairos_mcp/tools.py:93-140` |
| Regla del contrato | Los diccionarios pueden crecer; las listas conservan su longitud; `required` debe ser idéntico; el texto también, salvo espacios. Las herramientas MCP se comparan clave a clave y cada adición tiene su propio filtro `without_*` | `server/memory_platform/tests/test_contract_additive.py:40-120` |
| Listas del contrato | En OpenAPI, `parameters` y cada `enum` son listas: con la regla actual, añadir un parámetro de consulta o un valor de vocabulario la rompe | misma regla; `docs/contracts/memory-platform.openapi.json` (`/v1/notes`, `Capabilities`) |
| Líneas base | `contracts_base` (6008da0) y `contracts_base_23ced03`; ninguna contiene `Capabilities` | `server/memory_platform/tests/contracts_base*/` |
| Parámetros MCP | `project` en 15 herramientas (obligatorio), `projectId` en 3 (obligatorio), `query` en 4 (obligatorio en `observation_search`) e `includeClosed` en 1. 22 herramientas tienen un `outputSchema` con solo `result` | `docs/contracts/kairos-mcp.json` |
| `structuredContent` | Una herramienta `-> str` devuelve `{"result": texto}`; las de lectura envuelven el objeto con `untrusted` y `warning` | `mcp/kairos_mcp/translate.py:166-174,218-222`, `mcp/kairos_mcp/untrusted.py` |
| JOSE | `memory-api` no declara ninguna biblioteca JOSE. Pero `mcp==1.27.1` depende de `pyjwt[crypto]>=2.10.1`, y la imagen de pruebas resuelve `PyJWT==2.15.1` y `cryptography==50.0.2` | `server/memory_platform/requirements.txt`, `mcp/requirements.txt:15,25`; metadatos de PyPI de `mcp` 1.27.1 |
| Migración | `migrate()` ejecuta `schema.sql` y después los esquemas de `agent_store`, `extended_store` y `corpus_answers`, en una sola transacción con candado | `server/memory_platform/store_auth.py:63-76` |
| Guarda aditiva | Prohíbe `DROP`, `TRUNCATE`, `DELETE`, `RENAME`, los cambios de tipo y `SET NOT NULL` en las fuentes de migración | `server/memory_platform/tests/test_migrations_additive.py:13-21` |
| Índices de listados | `memory_events_activity (project_id, created_at, id)` ya sirve a `activity-log` e `history`. `memory_items_recent` empieza por una expresión de validación y no sirve para ordenar solo por fecha. `sessions` y `jobs` no tienen índice por fecha | `schema.sql:58-63` |
| Listados | Todos ordenan por `id`, que es un UUID aleatorio | `store_documents.py:241-255`, `portal_store.py:51-88` |
| Mapa | Un enlace por hecho nativo; como mucho 100 enlaces y `limit` (≤ 100) nodos | `server/memory_platform/store_graph.py:67-106` |
| Capacidades | Vocabulario cerrado `Literal[...]`. `delegate` y `delegate_keys` se calculan preguntando al resolvedor, sin SQL propio | `server/memory_platform/models.py:118-127`, `store_auth.py:153-183` |
| Salida de red | `memory-api` sale por `webui`, como desviación declarada. La red `egress` solo la usa el proxy de Ollama | `docker-compose.yml:153-179,353-367`, `docs/operations.md:57` |
| nginx | La CSP lleva `form-action 'self'` y `frame-ancestors 'none'`. No hay ninguna ruta `/.well-known/` ni `/oauth/` | `web/nginx.conf:31-81` |
| Cliente | Paquete npm `@daycry/kairos` 0.4.2 con el binario `kairos`. Se conecta con `kairos mcp --key-file` y guarda en `credential.json` el último `/v1/auth/me`. Sus pruebas leen `../../docs/contracts/redaction-cases.json` del monorepo. El servidor depende del cliente en tres puntos: `export-contracts.py` escribe `client/lib/mcp-write-tools.json`, `test_chain_limits.py` usa la fixture `client/tests/chain-limits-fixture.mjs` y `deploy-memory.py` toma la versión de `client/package.json`. Hay dos ficheros de versión, `server/VERSION` y `mcp/VERSION` (los dos dicen 0.4.2) | `client/package.json:2-6`, `client/lib/config.mjs:86-88`, `client/lib/mcp.mjs:62-77,209-212`, `client/tests/redaction-cases.test.mjs:6`, `scripts/export-contracts.py:159`, `server/memory_platform/tests/test_chain_limits.py:25`, `scripts/deploy-memory.py:102` |
| Pruebas de integración del cliente | No existe `kairos-it.py` ni ningún fixture de contrato publicado para un repositorio externo | búsqueda en `git ls-files` |
| Portal | 13 vistas planas en `memory-portal.ts` (695 líneas). Ya hay paneles separados: `access-panel.ts`, `account-panel.ts`, `corpus-panel.ts`, `work-board.ts` y `memory-map.ts` | `web/src/memory-portal.ts:7-21` |
| Decisiones previas | Candidato de ADR «tres costuras» (O2 de access-control, elegido por el usuario): los escritores nuevos de tablas de permisos van en `store_access.py` y terminan en `_access_changed`; `capabilities` sale del resolvedor; los límites viven en memoria en `limits.py` | `docs/knowledge/candidates/pending/2026-11-20-access-seams-server-capabilities.md` |

**Restricciones que fijan el espacio de soluciones**

- Las migraciones solo añaden. La versión 16 se define entera en H1 y ningún hito la reabre (spec, fila «Esquema»).
- `kairos-mcp.json` solo crece: 34 herramientas con el mismo nombre y orden (CA-03, CA-52, `CLAUDE.md`).
- Ninguna prueba toca `knowledge-graphs-*`, ni Google real fuera de CA-55 (`CLAUDE.md`, CA-57).
- Las decisiones del usuario no se discuten:
  - Google solo identifica.
  - Los tokens son opacos (`mpo_`), sin refresh, con validez de 90, 180 o 365 días y ligados al recurso.
  - Se admiten CIMD y DCR, y el flujo de dispositivo.
  - El repositorio `kairos-mem` sale de extraer `client/`, y crearlo en GitHub requiere el OK explícito del usuario.
  - Todo «de la forma más limpia posible».
- Se respeta el candidato de ADR de las tres costuras: este diseño no lo reabre (DC-04 y DC-10 lo aplican a las tablas nuevas).
- **Hecho nuevo que acota la regla de contrato:** la API de Claude rechaza un `input_schema` con `oneOf`, `allOf` o `anyOf` en la raíz, y un servidor MCP con un esquema así rompe la sesión de Claude Code (issues 4886 y 27337 de `anthropics/claude-code`, consultadas el 2026-12-16). Por eso **no se puede usar** la propuesta de P-20, que era un `anyOf` con el nombre antiguo o el nuevo.
- El presupuesto es el de `evaluation.md`: 1.436 h base en cuatro hitos. K8 no está presupuestado (ver «Preguntas abiertas»). Este diseño no re-estima.
- No existen `docs/CONSTITUTION.md` ni ADR aprobados en `docs/knowledge/`.

**Invariantes, propiedad de los datos y estados:**

- **Invariante 1.** Toda credencial (sesión, clave heredada o token `oauth`, `ci` o `service`) pasa por el mismo resolvedor: `_active`, `_require` y `_delegate`. Una credencial retirada recibe 401 en la petición siguiente, en `/v1`, en `/mcp` y en un flujo abierto.
- **Invariante 2.** Ningún token lleva `admin`, ni más permisos de los que tenía quien lo aprobó cuando se emitió.
- **Invariante 3.** Kairos no guarda ningún token ni código de Google, y ningún módulo envía un token de Kairos o de Google a un host externo.
- **Invariante 4.** Un sujeto de Google desconocido no crea nada.
- **Invariante 5.** Cada sesión de agente tiene un solo dueño de la captura: con `kairos-mem` presente, custom-agents no envía sesiones (CA-74).
- **Propiedad de los datos:**
  - `memory-api` es el único que escribe identidades, invitaciones, clientes OAuth, concesiones y credenciales.
  - Los escritores de `actors`, `project_grants`, `api_keys`, `web_sessions`, `actor_identities` y `projects.owner_actor_id` viven en `store_access.py` y terminan en `_access_changed`.
  - `kairos-mcp` no guarda nada.
  - `memory-egress` no ve contenido: solo abre túneles TLS.
  - `kairos-mem` es dueño de su token y de su formato, que es privado (CA-73).
- **Estados:**
  - Concesión OAuth: `pending → approved → exchanged` y `pending → denied`. Caduca por tiempo, sin que se escriba nada. Si alguien reutiliza un código, la concesión no cambia de estado: se revoca el token emitido.
  - Invitación: `activa → usada` y `activa → revocada`. La caducidad se calcula.
  - Vínculo pendiente: `activo → consumido` y `activo → revocado`.
  - Estado de Google (`oidc_states`): `abierto → consumido`.
  - Token: `activo → caducado` y `activo → revocado`, sin vuelta.

## 2. Opciones (2-3)

### Decisiones comunes a las tres opciones

Estas diecisiete decisiones valen para O1, O2 y O3. Donde la opción cambia algo, se indica.

**DC-01 · Validación del `id_token` de Google: PyJWT 2.15.1 con JWKS propio (condición de la evaluación).**

| Candidata | Licencia | Mantenimiento (PyPI, 2026-12-16) | ¿Está ya en la imagen? | Veredicto |
|---|---|---|---|---|
| `PyJWT[crypto]` 2.15.1 | MIT | 2.12.1 (13-mar), 2.13.0 (21-may), 2.14.0 (11-sep), 2.15.0 (23-sep), 2.15.1 (28-sep). Hubo una serie de CVE en 2026 sobre `PyJWKClient` (amplificación con `kid` desconocido, redirecciones), corregida en 2.13 y 2.14 | **Sí**: es dependencia transitiva de `mcp==1.27.1`, y la imagen de pruebas resuelve 2.15.1 y `cryptography` 50.0.2 | **Elegida** |
| `joserfc` 1.8.0 | BSD-3-Clause | De 1.7.4 (julio) a 1.8.0 (3-nov); es la sucesora de `authlib.jose` | No: sería un paquete nuevo en la imagen y en el paquete sin conexión | Alternativa si PyJWT dejara de servir |
| `authlib.jose` | BSD-3-Clause | Authlib la declara obsoleta en favor de `joserfc` | No | Descartada para JOSE |
| Criptografía propia | — | — | — | Prohibida |

Se elige PyJWT por cuatro motivos:

- Cubre lo que hace falta: RS256, JWK, `aud`, `exp` e `iat`.
- Tiene licencia MIT.
- Publica versiones con frecuencia.
- **No añade ningún paquete.** El `requirements.txt` del servidor fija `PyJWT[crypto]==2.15.1` y `cryptography==50.0.2` como dependencias directas, con las versiones que la imagen ya resuelve. El paquete sin conexión no cambia.

Cómo se usa (`server/memory_platform/oidc.py`):

- **No se usa `PyJWKClient`**, porque es justo donde estaban los CVE de 2026. `oidc.py` descarga el JWKS con `httpx` a través de la salida controlada (DC-08) y construye la clave con las clases JWK de PyJWT.
- **Caché del JWKS** en la memoria del proceso:
  - Su vida es la de `Cache-Control: max-age`, acotada entre 5 min y 24 h.
  - Un `kid` desconocido provoca **como mucho una** recarga cada 5 min en todo el proceso, y nunca hay dos recargas en vuelo.
  - Si una descarga falla, se **conserva** la caché anterior.
  - El JWKS se acepta hasta 64 KB y 20 claves, y solo con claves RSA de firma.
- **Antes de buscar la clave**, la cabecera debe decir `alg: RS256`. Se rechazan `none`, `HS*` y cualquier otro valor. Las cabeceras `jku`, `x5u` y `jwk` se ignoran: nunca se descarga nada que indique el token.
- **Comprobaciones de PyJWT:** firma, algoritmo (lista `["RS256"]`), `aud` igual a `MEMORY_OIDC_GOOGLE_CLIENT_ID`, `exp` e `iat`, con 60 s de margen.
- **Comprobaciones de `oidc.py`, después:**
  - `iss` es uno de los dos valores que usa Google: `https://accounts.google.com` o `accounts.google.com`.
  - `azp`, si viene, es el cliente.
  - `nonce` es el guardado; se compara en tiempo constante.
  - `email_verified is True`, como booleano.
  - `hd` está en `MEMORY_OIDC_ALLOWED_DOMAINS`, si esa lista no está vacía.
- **Descubrimiento** de Google (`https://accounts.google.com/.well-known/openid-configuration`) en caché de 24 h. Su `issuer` debe ser `https://accounts.google.com`.
- El `id_token` llega del endpoint de token de Google por TLS. Aun así se valida la firma, como pide la spec.
- **Pruebas (CA-17)** con el proveedor simulado:
  - `alg: none`;
  - `HS256` firmado con la clave pública (confusión de algoritmo);
  - `kid` desconocido y clave fuera del JWKS;
  - `aud`, `iss`, `azp` y `nonce` ajenos;
  - `exp` vencido;
  - `email_verified` falso o como texto;
  - dominio fuera de la lista.

  Una prueba más cuenta las descargas de JWKS ante cien `kid` desconocidos: debe haber como mucho una.

**DC-02 · Flujo con Google: `state`, `nonce` y PKCE en una tabla de un solo uso, ligados al navegador (D-03).**

Se descarta la cookie firmada: obligaría a gestionar una clave de firma nueva, y sin estado en el servidor no garantiza el «un solo uso» de CA-38.

1. **`POST /v1/auth/google/start`.** No pide credencial y está limitado por IP. Cuerpo: `{purpose: "login" | "invitation", invitation_token?, return_to?}`.
   - Si hay invitación, la comprueba por su hash.
   - Crea una fila en `oidc_states` con el hash del `state`, el `nonce`, el verificador PKCE, el propósito, la invitación, `return_to` y 10 min de vida.
   - Pone la cookie del flujo: aleatoria, `HttpOnly`, `SameSite=Lax` y 600 s. Guarda su hash. Con HTTPS (`MEMORY_COOKIE_SECURE`) es `__Host-kairos_oidc`, `Secure` y con `Path=/`, para que otro subdominio no pueda plantarla; sin HTTPS es `kairos_oidc` con `Path=/oauth/google/`.
   - Responde `{authorize_url}`. Google recibe `response_type=code`, `scope=openid email profile`, `state`, `nonce`, `code_challenge` S256, `redirect_uri=<MEMORY_PUBLIC_URL>/oauth/google/callback` y `prompt=select_account`.
2. **El portal navega a `authorize_url`.** No se usa un enlace `GET`, porque el token de la invitación iría en la URL y en los registros. Tampoco un formulario: la CSP del portal tiene `form-action 'self'` y el navegador puede bloquear la redirección de un formulario a Google.
3. **`GET /oauth/google/callback`:**
   - Bloquea la fila por el hash del `state`. Exige que no esté consumida ni caducada y que el hash de la cookie coincida, para que un enlace de callback que envíe un atacante no sirva en otro navegador.
   - Marca la fila como consumida (`UPDATE`) y borra la cookie.
   - Intercambia el código con Google por la salida controlada, con el verificador y el secreto leído de `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE`.
   - Valida el `id_token` (DC-01).
   - En **una** transacción resuelve el caso:
     - identidad vinculada y usuario activo → sesión;
     - propósito invitación → aceptación (DC-03);
     - vínculo pendiente con ese correo verificado → vínculo y sesión;
     - cualquier otro caso → negación genérica.
4. **Respuesta: un 303 a `return_to`.** Si no es una ruta relativa válida del propio portal, se usa `/app`. Lleva la cookie de sesión de hoy (`SameSite=Strict`), `Cache-Control: no-store` y `Referrer-Policy: no-referrer`. La cookie `Strict` no viaja en esa navegación, que viene de Google, y no hace falta: `/app` es estático y su primer `fetch` a `/v1/auth/me` ya es del mismo sitio.
5. **Errores:** van a `/login?error=<código>`, con estos códigos: `access_denied` (el mensaje genérico de la spec), `email_unverified`, `invitation_invalid`, `invitation_other_account`, `already_registered` y `google_unavailable`.
6. **Límite de fallos.** Un fallo de validación cuenta como fallo de login de la IP en `login_attempts`, con el nombre `h1:` del marcador `oidc`, y pasa por el mismo limitador `LOGIN` de `limits.py`, solo si el callback gastó un `state` iniciado en ese navegador. Un `state` desconocido, repetido, caducado o de otro navegador se rechaza sin contar: cualquier página puede provocarlo y dejaría a sus visitantes sin login. Una precarga del navegador se rechaza sin gastar nada.
7. **Lo que no se guarda.** Ni el código, ni el `id_token`, ni ningún token de Google. `prune-tables` purga las filas de `oidc_states` consumidas o caducadas.

**DC-03 · Identidades, invitaciones, vínculos pendientes y recuperación.**

- **Identidad.** La clave es `(issuer, subject)`, con `issuer` normalizado a `https://accounts.google.com`. El correo se actualiza en cada login como dato informativo y nunca sirve de identidad (spec).
- **Cuenta nueva.** `username` es el correo verificado en minúsculas, y `password_hash = '!external'`, como `'!service-account'`. Si ese `username` ya existe, la aceptación falla con `invitation_invalid` y la invitación sigue sin usar (ver «Preguntas abiertas»).
- **Invitación:**
  - El token es `kinv_` seguido de 32 bytes aleatorios; la base solo guarda su hash.
  - El enlace es `<MEMORY_PUBLIC_URL>/app/invite#<token>`. El fragmento no llega al servidor ni a los registros.
  - Los accesos opcionales son una lista `{project_id, level}`. Se comprueban con `_delegate` del admin al crear la invitación y otra vez al aceptarla. Si el admin ya no puede delegar un acceso, se omite y queda auditado.
- **Aceptación atómica (CA-24).** Se ejecuta `UPDATE invitations SET used_at=…, used_by=… WHERE id=… AND used_at IS NULL AND revoked_at IS NULL AND expires_at > now() RETURNING id`. Va en la misma transacción que crea el usuario, la identidad, el proyecto personal y los permisos. Si no devuelve fila, no se crea nada. Antes, sin consumir la invitación:
  - un sujeto ya vinculado recibe `already_registered`;
  - un correo distinto del de la invitación recibe `invitation_other_account`.
- **Proyecto personal:**
  - id `personal-<8 hex aleatorios>`;
  - título «Personal de \<nombre\>», con el `name` de Google o, si falta, la parte local del correo;
  - `personal = true`;
  - propietario, el nuevo usuario, con los cinco permisos.
- **Vínculo pendiente:**
  - Lo crean `memory-admin link-identity --username U --email E` y `bootstrap --google-email E`.
  - Dura 72 h (`MEMORY_INVITE_TTL`) y revoca el vínculo activo anterior del mismo correo.
  - No imprime ningún secreto.
  - Lo consume el primer callback cuyo correo verificado sea E, sin distinguir mayúsculas, si ese sujeto no está unido ya a otro usuario.
- **Recuperación.** `set-admin`, `unlink-identity`, `list-identities` y `revoke-legacy-keys` llaman a los mismos escritores de `store_access.py` que `/v1` (DC-10 de access-control). Quitar el rol o la última identidad del último admin activo da error y no cambia nada. `admin set-password` sale con `password_auth_removed`.

**DC-04 · Proyectos con propietario, compartir y `capabilities` (D-05, CA-15 ampliado).**

- **Crear proyectos.** `POST /v1/projects` admite cualquier sesión.
  - Quien no es admin global tiene cuota: `MEMORY_PROJECTS_PER_USER`, 10. Se cuentan sus proyectos no personales bajo un candado consultivo por usuario.
  - El creador queda como propietario y con los cinco permisos.
  - Una clave o un token reciben 403.
- **Niveles** (vocabulario de la API). Ninguno incluye `admin`:
  - `read` → {read};
  - `write` → {write, publish, validate};
  - `read_write` → los cuatro.
- **Rutas (A8):**
  - `GET /v1/projects/{id}/members`.
  - `PUT /v1/projects/{id}/members/{actor_id}` con `{level}`: sustituye los permisos de ese miembro, salvo `admin`.
  - `DELETE /v1/projects/{id}/members/{actor_id}`: quita todos sus permisos. Con el propietario responde 409.
  - `PUT /v1/projects/{id}/owner` con `{actor_id}`: para el propietario o el admin global. La transferencia da `admin` al nuevo propietario; el anterior conserva sus permisos.
  - `GET /v1/users/lookup?q=`: busca un correo exacto (en `actor_identities`) o un usuario exacto y devuelve como mucho uno. Si no existe, responde 404 `user_not_found` con un cuerpo fijo. Exige sesión y tiene límite por usuario.
- **Escrituras.** Todas pasan por `_delegate(actor, [proyecto], permisos del nivel)` y viven en `store_access.py`, terminando en `_access_changed`.
- **`capabilities`** crece así, con todos los campos opcionales:

```json
{
  "actions": ["account.sessions", "apps.manage", "projects.create", "tokens.ci", "invites.manage", "users.list", "users.manage"],
  "delegate": {"…": ["…"]},
  "delegate_keys": {"…": ["…"]},
  "projects": {
    "kairos": {"permissions": ["read", "write", "publish", "validate"], "share": ["read", "write", "read_write"], "owner": true},
    "social": {"permissions": ["read"]}
  },
  "project_quota": {"used": 3, "limit": 10},
  "features": {"version": 1, "server_extraction": false, "fact_predicates": 1, "projects": {"kairos": {"temporal_projection": true}}}
}
```

- **`projects.<id>.permissions`** son los permisos efectivos de **esta credencial** (sesión, clave o token), de entre `read`, `write`, `publish` y `validate`.
  - Se calculan preguntando a `_require` permiso a permiso, sin SQL propio, como hoy se calcula `delegate`.
  - El portal y `kairos-mem` deciden `write`, `publish` y `validate` por proyecto con este campo, nunca con la unión de `actor.scopes`. Así se salda la deuda G5 de access-control.
  - `share` (los niveles que la sesión puede conceder, según `_delegate`) y `owner` solo aparecen con sesión.
- **Acciones nuevas:**
  - `invites.manage`: admin global con sesión;
  - `apps.manage`: toda sesión;
  - `tokens.ci`: sesión que puede delegar algún nivel;
  - `projects.create`: toda sesión.

  `account.password` deja de publicarse, aunque el valor sigue en el vocabulario del contrato. Para un Bearer, `delegate_keys` queda `{}`, porque una clave ya no emite claves (DC-10).
- **Pruebas.** `test_capabilities.py` cubre la tabla acción → ruta. Con un usuario que tiene `write` en A y solo `read` en B, comprueba que en B faltan los controles de publicar y validar.

**DC-05 · Esquema versión 16, aditivo y entero (D-04).**

La versión 16 va en un bloque `DO` de `schema.sql`, guardado por la versión 16 y con `SET LOCAL lock_timeout = '5s'`, como las versiones 13 a 15. Las dos columnas de las listas de trabajo van en los `SCHEMA` de `agent_store.py` y `extended_store.py`, porque esas tablas se crean después de `schema.sql`. Todo corre en la misma transacción de `migrate()`: o entra entero o no entra.

| Objeto | Columnas / definición | Para |
|---|---|---|
| `actor_identities` (nueva) | `issuer`, `subject`, `actor_id` → `actors`, `email`, `created_at`, `last_login_at`; PK `(issuer, subject)`; índices `(actor_id)` y `(lower(email))` | K2 y la búsqueda exacta (DC-04) |
| `pending_links` (nueva) | `id`, `actor_id` → `actors`, `email`, `created_by`, `created_at`, `expires_at`, `consumed_at`, `consumed_subject`, `revoked_at`; índice único parcial `(lower(email))` mientras no esté consumido ni revocado | K3 |
| `invitations` (nueva) | `id`, `token_hash` UNIQUE, `created_by` → `actors`, `email` NULL, `grants jsonb DEFAULT '[]'`, `created_at`, `expires_at`, `used_at`, `used_by` → `actors` NULL, `revoked_at` | K3 |
| `oidc_states` (nueva) | `id`, `state_hash` UNIQUE, `binding_hash`, `nonce`, `code_verifier`, `purpose` CHECK (`login`, `invitation`), `invitation_id` NULL, `return_to`, `client_ip`, `created_at`, `expires_at`, `consumed_at`; índice `(expires_at)` | DC-02 |
| `oauth_clients` (nueva) | `client_id` PK, `kind` CHECK (`dcr`, `cimd`), `client_name`, `redirect_uris jsonb`, `grant_types jsonb`, `metadata jsonb`, `registered_ip`, `created_at`, `fetched_at`, `fresh_until`, `last_token_at` | K4: DCR y la caché de CIMD. Los clientes propios son constantes (DC-06) |
| `oauth_grants` (nueva) | `id`, `flow` CHECK (`code`, `device`), `client_id`, `client_name`, `redirect_uri`, `client_state`, `code_challenge`, `resource`, `requested_scope`, `status` CHECK (`pending`, `approved`, `denied`, `exchanged`), `actor_id` NULL, `project_ids jsonb`, `scopes jsonb`, `ttl_days`, `code_hash` UNIQUE NULL, `device_code_hash` UNIQUE NULL, `user_code_hash` UNIQUE NULL, `interval_seconds`, `last_poll_at`, `created_at`, `expires_at`, `decided_at`, `exchanged_at`, `key_id` NULL; índice `(status, expires_at)` | K4 y K5. **Una** tabla y **un** estado para el código y el dispositivo, porque el consentimiento es el mismo. Sustituye a las tablas `oauth_codes` y `oauth_device_codes` que proponía la spec |
| `api_keys` (+ columnas) | `kind text NOT NULL DEFAULT 'legacy'` CHECK (`legacy`, `oauth`, `ci`, `service`), `client_id`, `client_name`, `resource`, `grant_id` | Una sola tabla de credenciales. Las filas de hoy quedan como `legacy` gracias a un `DEFAULT` constante, sin reescribir la tabla |
| `projects` (+ columnas) | `owner_actor_id` → `actors` NULL, `personal boolean NOT NULL DEFAULT false`; índice parcial `(owner_actor_id)` | K1 |
| `agent_work_lists`, `team_work_lists` (+ columna) | `archived_at timestamptz` NULL | CA-08 (6) |
| Índice del Mapa | `memory_items (project_id, superseded_by) WHERE superseded_by IS NOT NULL` | DC-12 |
| Índices de A2 y A3 (candidatos) | `memory_items (project_id, occurred_at, id) WHERE NOT deleted AND superseded_by IS NULL`; `sessions (project_id, started_at, id)`; `jobs (project_id, created_at, id)`; `jobs (project_id, state, created_at, id)` | DC-11. `activity-log` e `history` usan el índice que ya existe |

**Regla de los índices (CA-67, R-11).**

- **Medición.** La primera tarea de H1 mide en un PostgreSQL efímero, con un proyecto de 1 M de memorias, 2 M de trabajos y 200 k sesiones, más 20 proyectos pequeños. Mide el tiempo de `CREATE INDEX` y el p95 de las consultas de A1, A2 y A3, con y sin cada candidato.
- **Criterio de entrada.** Un candidato entra en la versión 16 si baja su consulta de más de 50 ms a menos de 10 ms de p95. Los umbrales son una propuesta; el `planner` puede ajustarlos antes de medir.
- **Sin vuelta atrás.** Un candidato que no entra no se crea en esta iniciativa: la versión no se reabre.
- **Bloqueo.** `CREATE INDEX` toma un bloqueo `SHARE` y detiene las escrituras mientras construye. `docs/operations.md` declara la ventana de mantenimiento a partir del tiempo medido y del tamaño real.

**DC-06 · Servidor de autorización: rutas, clientes, concesiones y emisión (D-02, D-06).**

Rutas públicas (nginx las envía a `memory-api`; ver DC-07):

| Ruta | Método | Credencial | Qué hace | Norma |
|---|---|---|---|---|
| `/.well-known/oauth-protected-resource` | GET | ninguna | Devuelve `resource` = `MEMORY_PUBLIC_URL`, `authorization_servers` = [`MEMORY_PUBLIC_URL`], `scopes_supported` = [`read`, `write`] y `bearer_methods_supported` = [`header`] | RFC 9728 |
| `/.well-known/oauth-protected-resource/mcp` | GET | ninguna | Lo mismo, con `resource` = `MEMORY_PUBLIC_URL/mcp` | RFC 9728 |
| `/.well-known/oauth-authorization-server` | GET | ninguna | Devuelve `issuer` y los endpoints, `response_types_supported` [`code`], `grant_types_supported` [`authorization_code`, `urn:ietf:params:oauth:grant-type:device_code`], `code_challenge_methods_supported` [`S256`], `token_endpoint_auth_methods_supported` [`none`], `scopes_supported`, `authorization_response_iss_parameter_supported: true`, `registration_endpoint` (si DCR está activo), `revocation_endpoint`, `device_authorization_endpoint` y `client_id_metadata_document_supported` | RFC 8414, RFC 9207 |
| `/oauth/register` | POST JSON | ninguna; 30 por hora e IP | DCR, solo de clientes públicos | RFC 7591 |
| `/oauth/authorize` | GET | ninguna | Valida, crea una concesión `pending` de 10 min y redirige con un 302 a `/app/connect?request=<id>` | RFC 6749 §4.1, RFC 7636, RFC 8707 |
| `/oauth/token` | POST form | ninguna (cliente público); límite por IP | Concesiones de código y de dispositivo; responde con `Cache-Control: no-store` | RFC 6749, RFC 7636, RFC 8628, RFC 8707 |
| `/oauth/revoke` | POST form | `client_id` | Revoca el token si es de ese cliente; responde 200 siempre | RFC 7009 |
| `/oauth/device_authorization` | POST form | ninguna; límite por IP | Crea una concesión `pending` de dispositivo | RFC 8628 |
| `/oauth/google/callback` | GET | cookie `kairos_oidc` | Ver DC-02 | OIDC |

Rutas `/v1` del portal, todas en el OpenAPI:

| Ruta | Credencial | Qué hace |
|---|---|---|
| `GET /v1/oauth/requests/{id}` | sesión; un Bearer recibe 403 (R1) | Datos del consentimiento: cliente (nombre, tipo y `redirect_uri`), flujo, nivel pedido, proyectos que se pueden ofrecer en cada nivel y validez |
| `POST /v1/oauth/requests/{id}/decision` | sesión + CSRF | Recibe `{approve, project_ids, level, ttl_days}`. En el flujo de código devuelve `{redirect_to}` con `code`, `state` e `iss`, o con `error=access_denied`. En el de dispositivo devuelve `{status}` |
| `POST /v1/oauth/device/verify` | sesión + CSRF; tras 5 fallos en 15 min por sesión, 429 | `{user_code}` → `{request_id}` |
| `POST /v1/auth/google/start` | ninguna; límite por IP | Ver DC-02 |
| `GET /v1/auth/identities` | sesión | Identidades propias, con correo y último acceso |

**Por qué así (D-02).** `/oauth/authorize` no mira la sesión: solo valida los parámetros del cliente y deja la decisión a una vista del portal que llama a `/v1` con sesión y CSRF. Así el consentimiento usa el CSRF, el origen y el resolvedor de siempre (CA-38, CA-39). Además, la cookie `SameSite=Strict` no tiene que viajar en una navegación iniciada por otra aplicación. Si no hay sesión, el portal ofrece «Entrar con Google» con `return_to` apuntando a la misma concesión.

**Clientes (D-06).** El `client_id` se resuelve en este orden:

1. **Constante** de `oauth_clients.py`: solo `kairos-mem` («Kairos Mem», el plugin de K8). **`custom-agents` no es un cliente** (corrección de T-04, 2026-12-16: custom-agents 5.0.0 no hace OAuth y usa `kairos-mem`): `client_id=custom-agents` se trata como desconocido.
   - Es público y admite los flujos de código y de dispositivo.
   - Su `redirect_uri` registrada es `http://127.0.0.1:{puerto}/callback` o `http://[::1]:{puerto}/callback`: ruta `/callback`, cualquier puerto.
   - La spec llamaba `kairos-cli` al primero; K8 lo convierte en `kairos-mem`.
2. **CIMD**, si el `client_id` es una URL HTTPS con ruta, su host está en `MEMORY_OAUTH_CIMD_HOSTS` y CIMD está activo:
   - El documento se descarga por la salida controlada, sin redirecciones, con 5 KB y 5 s como máximo.
   - Debe ser JSON, con `client_id` idéntico a la URL y la `redirect_uri` pedida en `redirect_uris`. Valen la regla de puerto libre en loopback y la tolerancia de `grant_types` del DCR: los documentos de Claude Code y Codex declaran la dirección sin puerto y `refresh_token` (T-54).
   - Se guarda en caché en `oauth_clients` según `Cache-Control`, entre 5 min y 24 h.
   - **Copia caducada (T-60 fix2, 2026-12-23).** Matiza la decisión 3 de T-60 («sin copia caducada»). Mientras el documento no se puede descargar (tope agotado, nadie responde, o 408, 429 o 5xx), vale la copia de menos de 24 h desde su descarga, si su host sigue en la lista. Sin esto, quien agotara el tope dejaba fuera a todos los clientes CIMD cuya copia caducara. El riesgo queda acotado: 24 h ya era la vida máxima de una copia. Un documento que se descarga y no es válido se rechaza y borra su copia, para que no vuelva a valer más tarde.
3. **Registro DCR** en `oauth_clients`:
   - `token_endpoint_auth_method` debe ser `none`; otro valor da `invalid_client_metadata`.
   - Los `grant_types` deben incluir al menos uno de los dos admitidos. Los demás se ignoran: la respuesta 201 devuelve solo los admitidos (RFC 7591 §3.2.1). Corrección de T-54 (2026-12-23): los tres clientes medidos envían además `refresh_token`, y un 400 los deja a todos sin entrar. No se emite ningún refresh.
   - `prune-tables` solo purga un registro sin token cuando tiene más de 30 días: Claude Code reutiliza el `client_id` guardado, también el de un login abandonado.
   - **Topes de los registros sin token (T-59 fix2, 2026-12-23).** 100 por IP (agrupada como en los límites) y 10.000 en total. Al llegar a un tope, el alta borra el más antiguo, de esa IP o de todas, que tenga más de 24 h y ninguna concesión viva. Si no hay ninguno, 429 para la IP o 503 para el total, con `Retry-After`. Antes, 10.000 altas anónimas cerraban el registro hasta 30 días y `prune-tables` no lo abría. El precio: con el tope lleno, un login abandonado hace más de un día puede perder su `client_id`, y el programa tiene que registrarse otra vez. Sin índice nuevo: con 10.000 registros y 5.000 concesiones, el alta tarda 21 ms (p50) y 31 ms (p95), frente a 9 y 14 ms con la tabla vacía.
   - Las `redirect_uris` deben ser de loopback, o HTTPS en un host de `MEMORY_OAUTH_REDIRECT_HOSTS`.

Una `redirect_uri` de loopback (RFC 8252 §7.3) coincide si el esquema es `http`, el host es `127.0.0.1` o `[::1]` (también `localhost`, para clientes de terceros registrados con él, aunque RFC 8252 §8.3 lo desaconseja) y la ruta es **idéntica** a la registrada; solo el puerto es libre. Otra ruta (`/cb`, `/callback/`) es una `redirect_uri` inválida. Las demás tienen que coincidir carácter a carácter.

**Autorización:**

- **Parámetros obligatorios:** `response_type=code`, `client_id`, `redirect_uri`, `code_challenge` con `code_challenge_method=S256`, `state` y `resource`. Si el método es `plain` o falta, se rechaza.
- **`resource`:** si falta, `invalid_request`; si es ajeno, `invalid_target` (RFC 8707).
- **`scope`:** es opcional; por defecto vale `read`.
- **Errores:** con una `redirect_uri` válida, el error vuelve a ella con `iss`. Con una inválida o un cliente desconocido, se muestra una página de error sin redirigir. Si el cliente es desconocido, la página dice que se cierre la sesión del MCP en el programa y se vuelva a conectar (T-54).

**Recurso:**

- **Normalización:** esquema y host en minúsculas, sin puerto por defecto, sin `/` final, sin consulta ni fragmento.
- **Recursos admitidos:** {`MEMORY_PUBLIC_URL`, `MEMORY_PUBLIC_URL/mcp`}. Los dos nombran el mismo Kairos y valen en `/v1` y en `/mcp`, porque `kairos-mcp` reenvía a `/v1`.
- **Recurso canónico:** `MEMORY_PUBLIC_URL`. `kairos-mem login` pide siempre `resource=<url>`, nunca `<url>/mcp`. `<url>/mcp` se admite como segundo nombre del mismo recurso porque la especificación de autorización de MCP hace que el cliente MCP nombre el endpoint que llama.
- **En `/oauth/token`:** si falta `resource`, se toma el de la concesión; si es distinto, `invalid_grant`.
- **En `/oauth/device_authorization`:** si falta, vale `MEMORY_PUBLIC_URL`.

**Consentimiento (CA-34).** Es un solo componente para los dos flujos.

- Muestra el nombre del cliente, su tipo y la `redirect_uri` completa, siempre como texto (R7).
- Preselecciona el nivel pedido, ningún proyecto y 90 días.
- Ofrece solo los proyectos donde la sesión tiene **todos los permisos del nivel** (CA-34, un `_require` por permiso). No exige `admin`: conectar un agente propio no reparte acceso a otra persona, y un miembro con lectura y escritura debe poder hacerlo. Corrección del 2026-12-23: antes decía `_delegate`, que sí lo exige.
- Al decidir, vuelve a comprobarlo.

**Emisión en `/oauth/token`, concesión de código:**

1. Bloquea la concesión por `code_hash`.
2. Exige todo esto:
   - `status = approved`, con `decided_at` de hace menos de 60 s;
   - el mismo `client_id`;
   - la misma `redirect_uri`, es decir, la cadena que se envió en la autorización;
   - `S256(code_verifier)` igual al desafío, comparado en tiempo constante;
   - un recurso válido.
3. Vuelve a comprobar que el usuario tiene los permisos del nivel en cada proyecto (la misma regla del consentimiento, sin `admin`). Si ha perdido alguno, responde `invalid_grant`.
4. En la misma transacción emite el token con `store_access.issue_token` (una fila `kind=oauth` en `api_keys`, que termina en `_access_changed`), marca la concesión como `exchanged` y anota `key_id`.
5. Si el código ya se había intercambiado, responde `invalid_grant`, **revoca** `key_id` y audita `oauth.code_reused` (CA-33).
6. Respuesta: `{access_token: "mpo_…", token_type: "Bearer", expires_in, scope}`, sin `refresh_token`.

El token es `mpo_` seguido de 32 bytes aleatorios en base64url y se guarda con hash SHA-256, como hoy.

**Reglas cerradas antes de programar la fase 17 (2026-12-23).** Salen de pasar la lente de seguridad sobre este diseño. Mandan sobre lo anterior si algo no coincide, y cada una necesita su prueba negativa.

- **R1 · Aprobar exige sesión, nunca un Bearer.** `GET /v1/oauth/requests/{id}`, `…/decision` y `device/verify` responden 403 si la credencial no es una sesión (`mp_`, `mpo_` o `ci`). Sin esto, un agente con un token de lectura se aprobaría a sí mismo otro de escritura para todos los proyectos de su dueño.
- **R2 · La revocación tiene que ocurrir de verdad.** El canje bloquea la concesión solo por `code_hash` y mira el estado después. La revocación por reutilización y su auditoría se confirman, y el error se responde fuera de la transacción. Usa un escritor propio que revoca por `key_id` sin pedir permisos de proyecto, porque `revoke_key` exige `admin` y fallaría en silencio para un miembro. Se prueba con un miembro sin `admin`, con un usuario desactivado y con dos canjes a la vez.
- **R3 · Permisos.** El GET, la decisión y el canje comprueban un `_require` por permiso y proyecto (CA-34), no `_delegate`.
- **R4 · La decisión es atómica.** `UPDATE … WHERE status='pending'` y sin caducar: solo la petición que gana recibe `redirect_to`. Una concesión decidida, caducada o inexistente responde el mismo 404. La página dice con qué cuenta se aprueba y pide aprobar solo si lo ha iniciado uno mismo, en los dos flujos.
- **R5 · `oauth_grants` no crece sin límite.** `state` admite 1.024 caracteres y `scope`, 256. Cada alta borra un lote de hasta 20 concesiones caducadas y `prune-tables` incluye la tabla. Una `exchanged` se conserva 24 h, para detectar la reutilización. `client_state` se borra al decidir.
- **R6 · Un solo plazo.** Al aprobar, `expires_at = decided_at + 60 s` en el flujo de código, y es lo único que se mira en el canje. Si el `UPDATE` de `last_token_at` de un cliente `dcr` no afecta a ninguna fila, `invalid_grant` y no se emite nada.
- **R7 · Reconocer a un impostor.** `dcr`: «Nombre que dice la aplicación, sin verificar». `cimd`: el host de su `client_id`. `first_party` no se presenta como «verificado», porque su `client_id` es público y cualquier programa local puede usarlo.
- **R8 · Cliente sin nombre.** `client_name` queda vacío y `api_keys.name` vale `Unnamed application`; el portal muestra «Aplicación sin nombre».
- **R9 · Usuario desactivado o sin permisos entre aprobar y canjear.** `Unauthorized`, `Forbidden` y `NotFound` durante el canje son `invalid_grant`, 400.
- **R10 · Orden de validación de `/oauth/authorize`.** Límite por IP, parámetros repetidos, cliente, `redirect_uri` con `Client.accepts`, y solo entonces los errores que vuelven al cliente con `state` e `iss`. Hasta la `redirect_uri`, todo error es una página, sin redirigir. Un cliente `dcr` con vuelta `https` recibe siempre la página, para que Kairos no sirva de redirector. `accepts` se repite al decidir. Corrección de T-62 fix3 (2026-12-23): rechazar siempre funciona y no descarga nada; si el cliente ya no se conoce o su vuelta ya no se admite, la concesión se cierra y `redirect_to` es `null`. Al aprobar, un documento que no se puede descargar ahora es 503 y la concesión sigue pendiente; 404 queda para el cliente que ya no es válido. La redirección a `/app/connect` sale de `MEMORY_PUBLIC_URL`, nunca de `Host`.
- **R11 · CIMD desde rutas sin credencial.** Tope global de 30 descargas por minuto. Antes se cobra otro de 5 por minuto e IP, solo si de verdad se va a descargar, para que una IP no agote el de todos (T-60 fix2). `/oauth/token` y `/oauth/revoke` nunca descargan: comparan con el `client_id` de la concesión o del token.
- **R12 · Forma de los valores.** `code_challenge`: 43 caracteres base64url. Verificador: de 43 a 128 caracteres del RFC 7636, comparado como bytes. `resource`: se rechazan usuario, consulta y fragmento, se admite una sola `/` final y se guarda una de las dos formas canónicas. En el canje, `<url>` y `<url>/mcp` son el mismo recurso: no es un `resource` distinto, y el token conserva el de la concesión.
- **R13 · Qué gasta el código y qué revoca.** Un verificador, cliente o `redirect_uri` incorrectos responden `invalid_grant`, pero ni gastan el código ni revocan. Un «segundo intercambio» (CA-33) es el que los trae correctos: solo ese revoca. Así, quien encuentre un código usado en un historial no puede desconectar al usuario.
- **R14 · Límites, errores y página.** `/oauth/revoke`: 60 por minuto e IP. Todo `/oauth/*` responde los errores como `{"error": "<texto>", "error_description"}`, también 413, 429 y 503. La página de error la emite la API con su propia CSP (`frame-ancestors 'none'`), que se comprueba también a través de nginx, y no repite ningún parámetro recibido.

**Reglas R15 a R34 (2026-12-23), para programar la fase 18.** Salen de una revisión de seguridad del diseño hecha antes de escribir el código. Cada una lleva su prueba negativa. Donde contradigan otro texto de este diseño, mandan ellas. R1, R4, R7 y R9 valen también aquí.

*Dispositivo:*

- **R15 · Solo el cliente propio.** `/oauth/device_authorization` y el sondeo admiten solo los clientes de `FIRST_PARTY`; cualquier otro recibe 401 `invalid_client`, sin consultar la base ni descargar nada. DCR y CIMD dejan de conceder el tipo de dispositivo; si solo piden ese, `invalid_client_metadata`. Con el código del navegador, una aplicación sin verificar solo puede volver al equipo del usuario o a un host permitido; con un dispositivo, el token iría a cualquier máquina.
- **R16 · Petición y crecimiento.** Las reglas de formulario, `scope` y `resource` de R10 y R12. Sin `resource` vale `<url>`; uno ajeno es `invalid_target`. 30 por minuto e IP, y cada alta borra hasta 20 caducadas. Sin tope global: un extraño lo usaría para cerrar el flujo a todos.
- **R17 · Códigos.** `device_code`: 32 bytes aleatorios. `user_code`: 8 letras de `BCDFGHJKLMNPQRSTVWXZ`. Al leerlo se pasa a mayúsculas y se quitan guiones y espacios. Si choca con otro se genera de nuevo, hasta tres veces, y después 503.
- **R18 · Intentos por usuario, no por sesión.** Cinco códigos bien formados y erróneos en 15 min dan 429 al usuario en todas sus sesiones, también con un código correcto. Se cuentan en la base, bajo bloqueo y antes de buscar, como `check_lookups`. Sin límite por IP ni total. El código de error es propio, `too_many_codes`: con `rate_limited`, el portal entero se pararía 15 minutos.
- **R19 · Un solo 404.** Código mal formado, desconocido, caducado o ya decidido: el mismo 404 y el mismo cuerpo. El mal formado no gasta intento.
- **R20 · La petición es de quien escribió el código.** `device/verify` guarda `actor_id` en la concesión pendiente; si otro la verifica después, pasa a ser suya. En `flow='device'`, ver y decidir exigen ese `actor_id`; si no, 404. Sin esto, alguien con cuenta verifica su propio código y manda a otro directamente al consentimiento, sin la página del código ni su aviso.
- **R21 · La página no hace nada sola y dice la verdad.** Sin sesión solo se ve el botón de Google, y el código sobrevive a la vuelta. Con `?user_code=` se rellena el campo, pero no se envía hasta pulsar. El consentimiento muestra el código y pide compararlo con el del aparato. Texto: «Lo pide un programa que dice ser Kairos Mem, quizá en otro equipo. Si alguien te ha enviado este enlace o este código, recházalo». Aquí no vale «Cualquier programa de tu equipo puede presentarse así».
- **R22 · Orden del sondeo.** Busca y bloquea la fila por el hash del `device_code`, y sigue este orden: otro cliente, `invalid_grant` sin cambiar nada; ya canjeada, `invalid_grant`, revoca el token y audita `oauth.code_reused` (como R13); rechazada, `access_denied`; caducada, `expired_token`; aprobada, emite, aunque el sondeo llegue antes de tiempo; pendiente, `slow_down` o `authorization_pending`. Si el usuario está desactivado o perdió algún permiso, `invalid_grant` y no se emite nada, tampoco con menos proyectos.
- **R23 · `slow_down` barato y sin castigo.** Un sondeo de una concesión pendiente hace un solo `UPDATE` de su fila, sin auditoría. Si llega pronto, el intervalo sube 5 s, hasta 30. Un código desconocido no escribe. El sondeo tiene su clase de IP, `device_poll`, 300 por minuto, separada de los 60 del canje: varios dispositivos tras una IP no pueden cortar los canjes de los demás.
- **R24 · Plazos.** Al aprobar, `expires_at = decided_at + 60 s`, como en R6. Las filas `device` pendientes, rechazadas o caducadas se conservan 10 min más, en el barrido y en `prune-tables`, para que `expired_token` no dependa del tráfico ajeno.

*Tokens de CI, claves y lista:*

- **R25 · Emitir y rotar exigen sesión.** `POST /v1/keys` y `…/rotate` dan 403 a cualquier Bearer antes de decir nada de la clave, y `delegate` y `delegate_keys` son `{}` para un Bearer. Una `mp_` robada con `admin` se renovaría sola para siempre.
- **R26 · Ninguna `mp_` nueva fuera del servicio.** Lista cerrada de los `INSERT` en `api_keys`: `issue_token`, la rotación y los escritores de servicio (sonda y `kairos-it`). `create_key` sale del servidor y queda como ayuda de pruebas.
- **R27 · Validación.** Primero 403, después 422. `ttl_days` ausente o distinto de 90, 180 o 365, o `expires_at` presente: `invalid_key_expiry`. Permisos que no son un nivel exacto: `invalid_level`. `admin` en cada proyecto.
- **R28 · Rotar conserva la identidad.** El sucesor `ci` tiene el mismo dueño, nombre, proyectos, permisos, límites y familia de cupo, aunque lo rote el administrador general. Los permisos se copian tal cual, sean o no un nivel. Una clave con `admin` responde 409: hay que emitir un token nuevo.
- **R29 · 409 antes que 403.** Para su dueño o el administrador general, rotar un `oauth` da 409 `reconnect_required`, y un `service`, 409 `conflict`, sin preguntar por `admin` en los proyectos. Para los demás, el 404 de hoy.
- **R30 · La sonda no es heredada.** `probe-provision` emite `kind='service'` y, si reutiliza una clave `legacy` suya, la cambia a `service`. `revoke-legacy-keys` salta además las claves de cuentas de servicio y dice cuántas saltó, sea cual sea el orden de los dos comandos.
- **R31 · Revocar en bloque.** `revoke-legacy-keys` actúa en una transacción, incluye las que están en gracia, no toca `oauth`, `ci` ni `service`, y audita el número. Con `--dry-run` lista nombre y dueño sin cambiar nada.
- **R32 · Quién ve qué.** Cada fila de `GET /v1/keys` gana el dueño (`id` y nombre). Un usuario ve solo las suyas, también si administra un proyecto. El administrador general ve todas, pero «Mi cuenta» muestra solo las propias. `project_id` filtra lo que ya se ve; uno ajeno o inexistente da lista vacía. Si los permisos no son un nivel, se muestran uno a uno.
- **R33 · La tabla no crece con cada login.** `prune-tables` borra las filas `oauth` revocadas o caducadas hace más de 90 días. Nunca `legacy`, `ci` ni `service`, que comparten cupo. Volver a entrar no revoca el token anterior en el servidor, porque varias máquinas usan el mismo `client_id`; lo hace el cliente.
- **R34 · Contrato y versión.** El OpenAPI solo crece: `ttl_days` opcional, `expires_at` obsoleto sin quitarlo, `project_id` al final, campos y respuestas nuevos. El comportamiento sí rompe (sin `ttl_days`, 422): va como cambio incompatible en el CHANGELOG, en la 0.7.0.

R1, R4 y R7 valen igual para el flujo de dispositivo de la fase 18.

**Dispositivo (K5)**, con las reglas R15 a R24:

- `device_code` y `user_code` son aleatorios, y la base solo guarda sus hashes. El `user_code` tiene 8 caracteres de un alfabeto sin vocales ni caracteres ambiguos, y se muestra como `XXXX-XXXX`.
- `verification_uri` es `MEMORY_PUBLIC_URL/app/device`; `verification_uri_complete` añade `?user_code=`.
- La concesión vive 600 s, con un intervalo de 5 s. Un sondeo antes de `last_poll_at + interval` responde `slow_down` y suma 5 s al intervalo, hasta 30.
- Las respuestas son `authorization_pending`, `access_denied`, `expired_token` y, tras aprobar, el token. El `device_code` es de un solo uso.

**`/oauth/revoke`.** Busca el token por su hash. Si es `oauth` y su `client_id` coincide con el que pide, lo revoca con el escritor propio de R2. Responde 200 siempre (CA-37), salvo 429 (R14).

**DC-07 · `kairos-mcp`, 401 de `memory-api`, nginx y Cloudflare.**

- **`memory-api`.** `Unauthorized` sabe si llegó un token. `error()` añade a **todo** 401 de `/v1` la cabecera `WWW-Authenticate: Bearer resource_metadata="<MEMORY_PUBLIC_URL>/.well-known/oauth-protected-resource"` y, si llegó un token, `, error="invalid_token"`. El cuerpo no cambia (CA-28). En el OpenAPI, la cabecera se documenta como un crecimiento de la respuesta (G4 de DC-09).
- **Validación del Bearer.** La consulta de `authenticate_bearer` añade `AND (k.kind <> 'oauth' OR k.resource = ANY(<recursos de la instancia>))`. Un token de otro recurso no se distingue de uno inválido (CA-36).
- **`kairos-mcp`:**
  - Tiene la variable obligatoria `KAIROS_PUBLIC_URL`, que Compose rellena desde `MEMORY_PUBLIC_URL`; sin ella no arranca.
  - Sus dos 401 de `RequireBearer` llevan la cabecera con `…/.well-known/oauth-protected-resource/mcp`, y `error="invalid_token"` cuando llegó un token o cuando `/v1` lo rechazó.
  - Sigue sin estado y reenvía solo el Bearer de la petición. El salto a `/v1` es interno al mismo recurso y se documenta en `docs/architecture.md`.
- **MCP interno de `memory-api` (obsoleto).** Acepta `mpo_` con el mismo `authenticate_bearer` y no anuncia OAuth: su 401 no cambia.
- **nginx:**
  - Ubicaciones exactas para las tres rutas de `/.well-known/` y el prefijo `/oauth/` hacia `memory-api:8790`, con `Host`, `X-Forwarded-For` y `X-Forwarded-Proto`.
  - Ubicaciones exactas `/app/connect`, `/app/device` y `/app/invite` hacia `portal.html`.
  - El resto de `/.well-known/` cae en `location /` y responde 404.
  - La CSP no cambia: ir a Google o al loopback es una navegación, no un `fetch` ni un formulario.
- **Cloudflare (CA-01).** La guía documenta la regla que apaga Browser Integrity Check en `/mcp`, `/.well-known/` y `/oauth/`. `memory-admin` y la sonda llaman «bloqueado por el proxy» a un 403 con la cabecera `cf-ray` y un código de error 1xxx de Cloudflare en el cuerpo. `kairos-mem doctor` hace lo mismo (DC-17).

**DC-08 · Salida controlada: servicio `memory-egress` (D-01).**

- **Qué es.** Un proxy `CONNECT` mínimo (`server/memory_platform/egress_proxy.py`) que corre como `memory-egress` desde la imagen `kairos-api`. No añade imagen ni paquete.
- **Qué deja pasar.** Solo `CONNECT` al puerto 443 de los hosts exactos de `MEMORY_EGRESS_ALLOW`. Compose compone esa lista con `accounts.google.com`, `oauth2.googleapis.com`, `www.googleapis.com` y los hosts de `MEMORY_OAUTH_CIMD_HOSTS`.
- **Protección contra SSRF.** Resuelve el nombre él mismo, rechaza toda dirección que no sea global (`ipaddress.is_global`) y conecta a la dirección comprobada, sin volver a resolver.
- **Límites y registros.** 5 s para conectar, 30 s de inactividad y 32 túneles como máximo. Registra el host y el resultado, nunca el contenido. TLS va de extremo a extremo y `httpx` verifica el certificado contra el nombre.
- **Redes.** `egress` para salir y una red interna nueva, `oidc-egress`, compartida con `memory-api`.
- **En `memory-api`.**
  - `MEMORY_EGRESS_PROXY=http://memory-egress:3128`.
  - Hay una sola fábrica de clientes, `egress.client()`: `httpx` con `proxy`, `trust_env=False`, `follow_redirects=False`, plazos y tope de cuerpo.
  - Solo la usan `oidc.py` y `oauth_clients.py` (CIMD).
  - Una prueba estática comprueba que ningún otro módulo crea clientes HTTP hacia hosts que no sean internos (parte de CA-36).
- **Guarda (CA-49).** Se comprueba sobre `docker compose config`: `memory-egress` es el único servicio nuevo con `egress`, y su lista coincide con los hosts declarados. `docs/operations.md` declara la desviación junto a la de la línea 57. La salida general de `memory-api` por `webui` sigue; cerrarla es de la Iniciativa 5.
- **Sin Internet (P-25).** Si `memory-egress` no tiene salida, el login responde «Google no responde» (503). Las sesiones y los tokens vigentes no dependen de Google.
- **Alternativa descartada: Squid.** Sería una imagen de terceros más que fijar, incluir en el paquete sin conexión y en Portainer, y parchear, para una función de unas 150 líneas con pruebas propias.

**DC-09 · Regla formal de compatibilidad de contratos, alias y `structuredContent` (P-20 y condición de la evaluación).**

La regla compara cada contrato con su línea base según la **dirección** de cada esquema:

- **Entrada**: cuerpos de petición, `parameters` e `inputSchema` de MCP.
- **Salida**: respuestas, `outputSchema` y `result_schemas`.
- **Ambas**: un componente al que se llega desde los dos lados. Le aplica la regla más estricta.

Se añade la línea base `contracts_base_6d8590b`, con los contratos que tenía `main` al empezar esta iniciativa. Las líneas base anteriores se conservan.

| ID | Se permite | Condición |
|---|---|---|
| G1 | Rutas y operaciones nuevas en OpenAPI | No hay herramientas MCP nuevas: siguen siendo 34, en el mismo orden |
| G2 | Propiedad opcional nueva en un objeto de entrada; parámetro opcional nuevo al final de `parameters` | Los `parameters` se emparejan por `(name, in)`. El nuevo no puede llevar `required: true` |
| G3 | **Alias** en MCP: propiedad nueva `A`, declarada en el `x-kairos-aliases` de la herramienta como `{A: O}` | (a) El esquema de `A` es el de `O` salvo anotaciones. (b) `O` recibe `deprecated: true` y una `description` **añadida** («Obsoleto: usa `A`»); nunca se cambia un texto que ya existe. (c) `required` solo puede perder `O`. (d) Las dos procedencias rechazan la llamada sin `A` ni `O` con **el mismo mensaje de hoy** (`Input validation error: 'O' is a required property`), y la llamada con los dos nombres y valores distintos, con un `Input validation error:`. (e) `x-kairos-endpoint.args` lleva `A` con el mismo destino que `O` |
| G4 | Campo nuevo, opcional u obligatorio, en un objeto de salida; código de respuesta nuevo; cabecera de respuesta nueva | — |
| G5 | Valor nuevo en un `enum` | En entrada, al final de la lista. En salida, solo si el campo lleva `x-kairos-open-enum: true`, que se añade una sola vez con la nota «ignora valores desconocidos». Aplica a `Capabilities.actions`, `KeyIdentity.kind`, `ordering` de los listados y `attention[].kind` de A1 |
| G6 | Anotaciones añadidas: `description`, `deprecated`, `examples` y claves `x-kairos-*` | Nunca cambia un texto que ya existe (los espacios siguen sin contar, como hoy) |
| G7 | Propiedad opcional nueva en el `outputSchema` de MCP | `result` sigue en `required` |

| ID | Sigue prohibido |
|---|---|
| F1 | Quitar o renombrar una ruta, operación, herramienta, propiedad, parámetro o valor de `enum` |
| F2 | Cambiar el tipo, `format`, `pattern`, `default`, los mínimos o máximos, o un texto que ya existe |
| F3 | Hacer más estricta una entrada: un `required` nuevo, un `enum` más corto, un `additionalProperties: false` nuevo |
| F4 | Quitar un campo de `required` en una salida |
| F5 | `oneOf`, `anyOf` o `allOf` en la **raíz** de un `inputSchema` de MCP, porque la API de Claude lo rechaza |
| F6 | Cambiar las `annotations`, el nombre o el orden de una herramienta |

- **Cómo se aplica.** Una sola función, `compatible(base, nuevo, dirección, registro)`, sustituye a `additive_violations` y a los filtros `without_*`.
  - El registro es un fichero declarativo, `server/memory_platform/tests/contract_growth.json`, con cada crecimiento de una herramienta MCP y su ID G.
  - Los filtros de hoy (`semantic_budget_ms`, `abstain`, `structured`, `x-kairos-endpoint`) pasan a ser entradas del registro. Así se mantiene la comparación exacta de las herramientas.
  - Las pruebas de mutación de la regla (`test_the_rule_detects…`) añaden un caso por cada G y cada F, y conservan todos los daños que detectan hoy.
- **Alias de K0 (CA-02).** Son 23 entradas en `x-kairos-aliases`:
  - `project` → `project_id`, en 15 herramientas;
  - `projectId` → `project_id`, en 3;
  - `query` → `q`, en 4;
  - `includeClosed` → `include_closed`, en 1.

  Una sola tabla, `server/memory_platform/mcp_aliases.py`, la usan el MCP interno y el exportador.
  - El MCP interno normaliza los argumentos antes de validarlos y reescribe su esquema publicado según G3, de modo que los dos esquemas siguen siendo iguales.
  - `kairos-mcp` lee la tabla del contrato y normaliza antes de su validación precompilada, que no cambia.
- **`structuredContent` (CA-04).** Afecta a las 22 herramientas `-> str`.
  - Si la respuesta cabe en el presupuesto, el contenido estructurado es el objeto (envuelto con `untrusted` y `warning` cuando ya se envuelve hoy) más `result` con el texto de hoy.
  - Si no cabe, solo lleva `result`, como hacen hoy las herramientas de objeto.
  - El `outputSchema` declara como opcionales (G7) los campos del modelo de respuesta de `/v1`.
  - Una prueba falla si alguno de esos modelos tiene un campo `result` propio.
  - Excepción (fix1 de la fase 3): una herramienta cuyo objeto ya tiene un campo `result` propio (`corpus_answer`, `corpus_answer_status`) da solo `{"result": texto}`, como cuando se recorta: el texto lleva la respuesta entera y no se pisa ni se inventa ningún campo. Igual en las dos procedencias.
  - El `outputSchema` es el mismo en el MCP interno y en el contrato exportado (`memory_platform.mcp.with_output_fields`); no escribe `additionalProperties` porque la regla de DC-09 rechaza una restricción nueva en un esquema de salida (y `true` es el valor por defecto).

**DC-10 · Credenciales: CI, heredadas, rotación, sonda y «Aplicaciones conectadas».**

- **Tipos.** `api_keys.kind` puede ser:
  - `legacy`: las claves `mp_` de hoy;
  - `oauth`;
  - `ci`;
  - `service`: la de `probe-provision`, que crea la CLI y escribe en un fichero.
- **`POST /v1/keys`** emite un token de CI `mpo_` (`kind=ci`). Sigue pasando por `_delegate` (`admin` en cada proyecto), como las claves de hoy.
  - Exige sesión: con un Bearer responde 403.
  - `KeyInput` gana `ttl_days` (90, 180 o 365). Es opcional en el esquema y obligatorio en el servidor: si falta, o si llega `expires_at`, la respuesta es 422 `invalid_key_expiry`.
  - Los `scopes` deben coincidir exactamente con un nivel. Con `admin`, 422.
  - El cambio se declara en el CHANGELOG.
- **`POST /v1/keys/{id}/rotate`.** Un `ci` o un `legacy` emiten un `ci` con `ttl_days` (90 por defecto). Un `oauth` responde 409 `reconnect_required`.
- **Una sola lista.** «Aplicaciones conectadas» y Proyecto › Claves usan `GET /v1/keys`.
  - Gana los campos `kind`, `client_name`, `client_id`, `project_ids`, `scopes`, `created_at`, `expires_at` y `last_used_at`, y el filtro opcional `project_id`.
  - Cada usuario ve las suyas; el admin global las ve todas.
  - Cualquier tipo se revoca con `DELETE /v1/keys/{id}`. No hay una ruta nueva de aplicaciones.
- **`/v1/auth/me`.** `key` gana `project_ids`, `scopes`, `kind` y `client_name`. `expires_at` también vale para `oauth`.
- **`memory-admin revoke-legacy-keys`** revoca todas las claves `legacy` activas y queda auditado.

**DC-11 · Portal K7: estructura y API aditiva A1 a A9 (D-07, D-08).**

| Entrada | Pestañas | Absorbe | Datos | Módulo |
|---|---|---|---|---|
| Inicio (por defecto) | — | (nueva) | A1, con los avisos de A4 | `web/src/home-panel.ts` |
| Buscar | Buscar · Contexto · Preguntar · Ver como mapa | `search`, `corpora`, `map` | `/v1/search`, `/v1/context`, rutas de corpus, `/v1/graph` | `memory-portal.ts` (búsqueda), `corpus-panel.ts`, `memory-map.ts` |
| Memoria | Memorias · Reglas · Documentos | `memory`, `observations`, `rules`, `history` | `/v1/notes` (A2, A3), `/v1/rules` (A3), `/v1/projects/{id}/manifest`; ficha con A6 | `memory-panel.ts`, `memory-card.ts` |
| Trabajo | Equipo · Mías | `work` | `team-work`, `work-state`, archivo | `work-board.ts` |
| Sesiones | — | `sessions`, `activity` | `/v1/sessions` (A2), A5, `/v1/activity-log` | `sessions-panel.ts` |
| Proyecto | Captura · Compartir · Claves · Conectar agente | `settings` | Política de captura con la extracción (DC-16), A8, `/v1/keys?project_id=`, órdenes sin clave (incluida la instalación de `kairos-mem`) | `project-panel.ts`, `members-panel.ts`, `apps-panel.ts` |
| Diagnóstico (solo admin global) | Operaciones · Entregas · Eventos · Usuarios · Salud | `operations`, usuarios | `/v1/jobs` (A2, A3), `/v1/activity-log`, `/v1/history`, `/v1/users`, `/v1/invitations`, A9 | `diagnostics-panel.ts`, `access-panel.ts` (Usuarios e invitaciones) |
| Mi cuenta (en la cabecera, fuera del menú) | Sesiones · Identidades · Aplicaciones conectadas | `account` | `/v1/auth/sessions`, `/v1/auth/identities`, `/v1/keys` | `account-panel.ts`, `apps-panel.ts` |

- `memory-portal.ts` se queda como armazón: menú, encaminado y montaje.
- Las páginas que quedan fuera del armazón (`/login`, `/app/connect`, `/app/device` y `/app/invite`) van en `web/src/entry-pages.ts`: el botón de Google, el consentimiento, el código de dispositivo y la invitación.
- Los controles salen de `capabilities` (DC-04), nunca de `actor.scopes`.
- **Redirecciones (D-08)**, con `history.replaceState`:

| `?view=` antiguo | Destino |
|---|---|
| `observations`, `memory` | `memory` › Memorias |
| `rules` | `memory` › Reglas |
| `history` | `memory` |
| `activity` | `sessions` |
| `corpora` | `search` › Preguntar |
| `map` | `search` › Ver como mapa |
| `operations` | `diagnostics` › Operaciones (quien no es admin va a Inicio) |
| `settings` | `project` |
| `account` | Mi cuenta |

| API | Ruta y parámetros | Permiso | Respuesta | Índice |
|---|---|---|---|---|
| A1 | `GET /v1/overview?since=&project_id=`. `project_id` se puede repetir; por defecto, todos los proyectos visibles con `read` | `read` en cada proyecto | Por proyecto: trabajos por estado con el pendiente más antiguo, memorias y reglas por estado de validación, trabajo `needs_input` y `doing`, y lo ocurrido desde `since` por agente. Además, `attention[]`: `{kind, project_id?, credential_id?, count?, action}` | Candidatos de DC-05 |
| A2 | `order=recent` y `since=` en `/v1/notes`, `/v1/sessions`, `/v1/jobs`, `/v1/activity-log` y `/v1/history`. Sin `order`, la respuesta es idéntica a la de hoy | El de hoy | `ordering: "recent"`; cursor `v: 2` con `(fecha, id)` y el orden dentro del `binding` | Fechas: `occurred_at`, `started_at`, `created_at`, `events.created_at` |
| A3 | `validation_status=` en `/v1/notes` y `/v1/rules`; `state=` en `/v1/jobs` | El de hoy | Filtro en el servidor | `jobs (project_id, state, created_at, id)`, si la medición lo admite |
| A4 | Dentro de A1: `attention[]` de tipo `token_expiring` (caduca en menos de 7 días) y `token_unused` (sin uso en 45 días) | Solo las credenciales que el solicitante ve en `GET /v1/keys` | — | — |
| A5 | `GET /v1/sessions/{session_id}/summary?project_id=` | `read` | Memorias, usos de herramienta agregados, tareas tocadas y documentos | Los que ya existen |
| A6 | `GET /v1/notes/{item_id}/versions?project_id=` | `read` | Versiones (`item_versions`) y cadena de sustitución | PK de `item_versions` |
| A8 | Rutas de DC-04, más `GET/POST /v1/invitations` y `DELETE /v1/invitations/{id}` | `admin` del proyecto / admin global | — | — |
| A9 | `GET /v1/queue` | admin global | Profundidad por estado, pendiente más antiguo y, por `worker_id`, trabajos en curso y último arriendo | `memory_jobs_claim`, `memory_jobs_running_lease` |

«Validar» en la ficha crea la versión siguiente con `POST /v1/events`, como hoy, sin la ruta A7.

**DC-12 · Mapa con relaciones: aristas, topes y coste (CA-69 a CA-71; condición de la evaluación).**

Cada enlace gana el campo `kind`; los que existen hoy pasan a `kind: "fact"`.

| `kind` | De → a | Fuente |
|---|---|---|
| `fact` | entidad → entidad | Hechos nativos, como hoy |
| `mentions` | memoria → entidad | Hechos de la memoria |
| `evidence` | memoria → documento | Referencias `documental:` de `evidence_refs` |
| `supersedes` | memoria → memoria sustituida | `superseded_by`. **Una** consulta por las ids de la página, con el índice parcial de DC-05 |
| `session` | memoria → nodo de sesión | `session_id` |
| `initiative`, `artifact` | memoria → nodo de etiqueta | Etiquetas `iniciativa:` y `artefacto:` |

Topes:

- `limit` (≤ 100) conserva su significado para los nodos de memoria, documento y entidad.
- Los nodos ancla (sesión, etiqueta y memoria sustituida) tienen su propio tope: `MAX_ANCHOR_NODES = 100`.
- Enlaces: `MAX_LINKS = 400`, de los que como mucho 100 son `fact`, como hoy.

Reparto de las aristas en dos pasadas:

1. Cada memoria recibe una arista: la que lleva a lo que más memorias comparten. A igualdad, la de más prioridad: `supersedes`, `evidence`, `mentions`, `session`, `initiative`, `artifact`. Una entidad que solo menciona esa memoria queda la última: se usa si la memoria no tiene otra relación.
2. Después se rellena por prioridad hasta llegar al tope.

Un documento citado o una entidad que ya no caben en los nodos pedidos ocupan un sitio entre las anclas si unen algo. `truncated.links` se marca también cuando hay más de 100 hechos, más memorias sustituidas que enlaces, o un hecho cuya entidad no cupo.

Así ninguna memoria con alguna relación queda aislada mientras haya sitio para sus anclas. Con 100 memorias, la primera pasada usa como mucho 100 enlaces y 100 anclas.

Más cambios en la respuesta y en el portal:

- `stats` gana `links_by_kind` y `truncated: {links, anchors}`. `partial` conserva su significado.
- Los predicados de la lista cerrada de CA-70 (`STRUCTURAL_PREDICATES` en `store_graph.py`, versión 1, documentada en `docs/integration.md`) marcan su enlace con `structural: true`. El portal les da estilo y filtro propios.

**Coste:**

- Una consulta indexada más por petición; el resto sale de las filas que ya se han leído.
- La respuesta crece como mucho en unos 300 enlaces, unos 100 KB en el peor caso.
- El dibujo pasa de ≤ 100 a ≤ 200 nodos y ≤ 400 enlaces, que el portal pinta sin cambiar de biblioteca.
- El esquema de respuesta de `/v1/graph` es libre (`{}`), así que el contrato no cambia.

**DC-13 · Contrato de clientes OAuth (CA-48), para publicar como borrador en cuanto se apruebe este diseño.**

El contrato va en `docs/contracts/kairos-oauth-clients.md`, con estado «borrador» hasta H3. Sus ejemplos comprobables van en `docs/contracts/kairos-oauth-clients.examples.json`, y la prueba de CA-48 compara cada uno con la respuesta del servidor aislado. El único implementador es `kairos-mem` (DC-17). custom-agents 5.0.0 no hace OAuth nunca: depende de `kairos-mem` y solo usa `kairos-mem status` y `kairos-mem call` (CA-73; corrección de T-04, 2026-12-16, que sustituye a «custom-agents cuando funcione sin `kairos-mem`» y a «pide el token con `kairos-mem token`»). Corte sin retrocompatibilidad: `kairos-mem` 1.0.0 solo usa tokens `mpo_` y custom-agents 5.0.0 solo llega a Kairos por `kairos-mem`, sin respaldo de clave `mp_`.

1. **Descubrimiento.** `GET <url>/.well-known/oauth-authorization-server`. `resource` es `<url>`, o `<url>/mcp` para el MCP.
2. **Cliente propio.** Solo `client_id=kairos-mem` (sustituye a `kairos-cli` de D-06): público, no se registra y admite loopback (`/callback`, cualquier puerto) y dispositivo. `client_id=custom-agents` no existe y se rechaza.
3. **Loopback:**
   - Autorización: `GET /oauth/authorize?response_type=code&client_id=<cliente>&redirect_uri=http://127.0.0.1:<puerto>/callback&code_challenge=<S256>&code_challenge_method=S256&state=<aleatorio>&scope=read%20write&resource=<url>`.
   - Vuelta: `?code&state&iss`. El cliente comprueba que `iss` sea `<url>`.
   - Intercambio: `POST /oauth/token` (formulario) con `grant_type=authorization_code`, `code`, `redirect_uri`, `client_id`, `code_verifier` y `resource`.
4. **Dispositivo:**
   - `POST /oauth/device_authorization` con `client_id`, `scope` y `resource`. Devuelve `{device_code, user_code, verification_uri, verification_uri_complete, expires_in: 600, interval: 5}`.
   - Sondeo: `POST /oauth/token` con `grant_type=urn:ietf:params:oauth:grant-type:device_code`, `device_code` y `client_id`, respetando `interval` y `slow_down`.
5. **Token.** `{access_token: "mpo_…", token_type: "Bearer", expires_in, scope}`, sin refresh. Vale 90, 180 o 365 días, según se elija en el consentimiento.
6. **Ámbitos.** `read`, `write` o los dos, que corresponden a Lectura, Escritura y Lectura y escritura. Ninguno da `admin`. Cada usuario tiene dos tokens:
   - el del MCP, que obtiene el propio cliente MCP;
   - el de `kairos-mem login` (`resource=<url>`), para sus hooks y procesos y para `kairos-mem call`, que pide `read write` solo si hay publicación o captura. custom-agents no tiene token: hay un único login, el de `kairos-mem`.
7. **`/v1/auth/me`** con Bearer:

```json
{
  "actor": {"id": "…", "username": "ana@ejemplo.org", "scopes": ["read", "write", "publish", "validate"], "project_ids": ["kairos"]},
  "csrf_token": "",
  "key": {"id": "…", "name": "Kairos Mem", "prefix": "mpo_AbCd", "expires_at": "2027-03-16T10:00:00Z",
          "kind": "oauth", "client_name": "Kairos Mem", "project_ids": ["kairos"], "scopes": ["read", "write", "publish", "validate"]},
  "capabilities": {"actions": [], "delegate": {}, "delegate_keys": {},
                   "projects": {"kairos": {"permissions": ["read", "write", "publish", "validate"]}},
                   "features": {"version": 1, "server_extraction": false, "fact_predicates": 1, "projects": {"kairos": {"temporal_projection": true}}}}
}
```

   - El cliente decide qué puede hacer en cada proyecto con `capabilities.projects.<id>.permissions`.
   - Si `features.projects.<id>.temporal_projection` es `false`, el cliente sabe que sus hechos se guardan pero no se dibujan.
   - El cliente debe ignorar las claves y los valores que no conozca (G4, G5).
8. **Caducidad y errores:**
   - Un 401 con `WWW-Authenticate: Bearer resource_metadata="…", error="invalid_token"` significa que hay que reconectar.
   - El cliente avisa 14 días antes de `key.expires_at`.
   - Errores de `/oauth/token`: `invalid_grant`, `invalid_client`, `invalid_request`, `invalid_target`, `authorization_pending`, `slow_down`, `expired_token` y `access_denied`.
   - Los límites por IP responden 429 con `Retry-After`.
9. **Predicados estructurales.** Lista de CA-70, versión 1 (`features.fact_predicates`).
10. **Artefactos de contrato que `kairos-mem` copia del monorepo**, anotando el commit de origen y el hash de cada fichero (cadena Kairos → `kairos-mem` → custom-agents; la lista completa está en el §12 del contrato):
    - `docs/contracts/kairos-mcp.json`;
    - `docs/contracts/mcp-write-tools.json`;
    - `docs/contracts/redaction-cases.json`;
    - los eventos «golden» de `docs/contracts/fixtures/`;
    - `scripts/kairos-it.py`, que se ejecuta con `--base-url`, `--credential-file` y `--project`, imprime un JSON y la línea «OK N comprobaciones», y corre contra la pila de la release fijada por digest con `--embed-stub` (DC-17).
11. **Versión del servidor.** Sale de `server/VERSION`; un cliente la compara con `kairos-mem version --json` solo a título informativo.

**DC-14 · Sustituida por DC-17.** El `kairos login` del cliente del monorepo (CA-47, P-24) pasa a ser `kairos-mem login`. `client/` no gana ningún código OAuth en este repositorio.

**DC-15 · Límites de las rutas sin credencial y costuras de prueba.**

- **Límites.** `limits.py` gana `IpWindow`, una ventana en memoria por IP y por clase, coherente con el candidato de ADR. Superarla da 429 con `Retry-After`. Valores:
  - `register`: 30 por hora (T-54: cada conexión de OpenCode gasta dos);
  - `authorize`, `google/start` y `device_authorization`: 30 por minuto;
  - `token`: 60 por minuto.
- **Clases de ruta.** Cada `operation_id` nuevo entra en `ROUTE_CLASSES`; la prueba de `unclassified` lo exige.
- **Reloj y servicios simulados.** Los módulos de OIDC, OAuth e invitaciones reciben el reloj inyectado. Las pruebas usan:
  - un proveedor OIDC simulado con su JWKS;
  - un servidor HTTPS simulado para CIMD;
  - un proxy simulado detrás de `egress.client()`.

**DC-16 · Resto de K0.**

- `GET /v1/projects/{id}/capture-policy` gana `extraction: {server_enabled, pending_jobs, disabled_jobs}`.
- `POST /v1/projects/{id}/extraction/reprocess` (`admin` del proyecto) devuelve a `pending`, con un solo `UPDATE`, los trabajos `failed` de ese proyecto con `error_code='extraction_disabled'`. Es idempotente. Si la extracción está apagada en el servidor, responde 409 y no cambia nada.
- `search` y `context` ganan `confidence`, opcional. La abstención por defecto se decide tras la medición de CA-07.
- Las rutas de contraseña responden 410, como dice la spec.

**DC-17 · K8: `kairos-mem`, el plugin de memoria fuera del monorepo (CA-72 a CA-74).**

- **Qué es.** `kairos-mem` es un repositorio nuevo, creado extrayendo `client/` con su historial (`git subtree split` o `filter-repo` sobre `client/`). Crearlo en GitHub y publicarlo en npm requiere el OK explícito del usuario. Se distribuye de dos formas:
  - como plugin de Claude Code, Codex y OpenCode, con el manifiesto de cada uno;
  - como paquete npm `@daycry/kairos-mem`, con el binario `kairos-mem`.

  Funciona con o sin custom-agents.
- **Corte sin retrocompatibilidad (decisión del orquestador).** Salen a la vez `kairos-mem` 1.0.0 y custom-agents 5.0.0.
  - Ninguno de los dos acepta una clave `mp_` de respaldo: solo usan tokens `mpo_` obtenidos con `login`.
  - No hay alias `kairos` ni migración automática de las entradas `kairos mcp --key-file`. La guía de actualización explica cómo reinstalar.
  - El servidor sigue aceptando las claves `mp_` que ya existen (CA-44); simplemente estos clientes dejan de usarlas.
- **Qué conserva de `client/`:** el instalador, los hooks de captura, el outbox, la redacción con `redaction-cases.json`, `doctor` y `code-analysis`.
- **Qué añade:**
  - **Registro del MCP** en cada cliente, con transporte HTTP hacia `<url>/mcp` y **sin cabecera**: el propio cliente hace OAuth (P-06).
  - **`kairos-mem login`**: por defecto, redirección a loopback con PKCE; con `--device`, el flujo de dispositivo. Usa el cliente preregistrado `kairos-mem`, que sustituye a `kairos-cli` de D-06, y el contrato de DC-13. Guarda el token en un fichero de su estado, con los permisos de fichero que hoy aplica `files.mjs`, y guarda lo que devuelve `/v1/auth/me` en su almacén privado; ni esa respuesta ni el token son una interfaz.
  - **`kairos-mem doctor`**: avisa 14 días antes de que caduque el token y detecta el bloqueo de Cloudflare (DC-07). Ningún mensaje muestra el token.
  - **Skills** para usar la memoria.
- **CLI de contrato entre plugins (CA-73).** Es la versión 1. Su esquema de entradas y salidas se publica en el repositorio de `kairos-mem`, en `contracts/cli/v1/` (esquemas JSON y ejemplos; el campo `contract` es la cadena `"1"`):

| Orden | Salida con éxito (stdout, JSON) | Fallo |
|---|---|---|
| `kairos-mem token --resource <url>` | `{"token": "mpo_…", "expires_at": "…"}` | Salida ≠ 0 y `{"error": "not_logged_in" \| "expired" \| "resource_mismatch"}` |
| `kairos-mem call <tool> --json` | El resultado MCP de la herramienta, con los argumentos leídos de stdin | Salida ≠ 0 y el error de la herramienta |
| `kairos-mem status --json --root <dir>` | `{logged_in, resource, project_id, scopes, expires_at, capture}` y, de forma aditiva, `kind`, `permissions` del proyecto enlazado, `features` (`server_extraction`, `fact_predicates`, `temporal_projection`) y `checked_at` | Salida con el código tipado de CA-73 |
| `kairos-mem version --json` | `{"version": "x.y.z", "contract": "1"}` | — |

  - **Descubrimiento**, en este orden: `KAIROS_MEM_BIN`, el `PATH` y `~/.kairos/install.json`.
  - **El formato del token y el sitio donde se guarda son privados** de `kairos-mem`. custom-agents solo llama a `status` y `call` (CA-73) y a las operaciones del proveedor de memoria (`contracts/memory/v1/`, CA-81), nunca a `token`, y nunca lee el fichero.
  - `resource_mismatch` aparece cuando el token guardado es de otro Kairos (DC-06, recurso normalizado).
- **Un solo dueño de la captura (CA-74).** Si `kairos-mem` está presente (lo dice `version --json`), custom-agents no envía sesiones. Solo envía el contenido curado, los hitos y las relaciones del ledger, con `kairos-mem call`. El servidor no cambia por esto, porque ya deduplica por `event_id`.
- **Pruebas entre repositorios.** El origen de todo es el monorepo de Kairos. `kairos-mem` copia lo que necesita en su propio repositorio, anotando el commit de origen y el hash de cada fichero.
  - **`scripts/kairos-it.py`** es una prueba de contrato del servidor y vive en el monorepo.
    - Argumentos: `--base-url`, `--credential-file` y `--project`.
    - Salida: un JSON con el resultado de cada comprobación y la línea final «OK N comprobaciones».
    - Credencial: una credencial de servicio (`kind=service`) que emite `memory-admin` solo para la pila aislada de la CI, con el alcance mínimo (un proyecto, el nivel que pidan las comprobaciones) y una caducidad corta. Nunca se usa contra el despliegue.
    - Pila: el compose de la release, con las imágenes de GHCR fijadas por digest y `--embed-stub` (`scripts/deploy-memory.py:67,507,534`).
    - La CI del monorepo la ejecuta en cada release. La CI de `kairos-mem` ejecuta su copia contra la misma pila.
  - **`mcp-write-tools.json`.** `scripts/export-contracts.py` deja de escribirlo en `client/lib/` (hoy en `export-contracts.py:159`) y lo escribe en `docs/contracts/mcp-write-tools.json`, junto a los demás contratos.
  - **Eventos «golden» en JSON.** Sustituyen a las fixtures `.mjs` del cliente que usa el servidor (`client/tests/chain-limits-fixture.mjs`, leída en `test_chain_limits.py:25`) y a `server/memory_platform/tests/lifecycle_probe.py`. Van en `docs/contracts/fixtures/`. Las pruebas del servidor los reproducen sin Node, y `kairos-mem` los copia para comprobar que su captura produce esos mismos eventos.
  - **Redacción.** Las pruebas del cliente que hoy leen `../../docs/contracts/redaction-cases.json` pasan a leer la copia de `kairos-mem`.
- **Un único origen de versión del servidor (decisión del orquestador).** El origen es `server/VERSION`, que hoy vale 0.4.2. De ahí leen `scripts/deploy-memory.py` (que hoy la toma de `client/package.json`, en `deploy-memory.py:102`), la etiqueta de las imágenes y la prueba de versión. Esa prueba es `test_versions.py` según el orquestador; hoy ese fichero prueba versiones de documentos, así que el `planner` decide si la añade allí o en un fichero propio. `mcp/VERSION` deja de ser un origen aparte: se iguala a `server/VERSION` o se deriva de él.
- **Qué queda en el monorepo:**
  - una nota de traslado en `client/README.md`; el resto de `client/` se mueve, y como no es una migración de esquema la regla aditiva no aplica;
  - `scripts/kairos-it.py` y los eventos «golden»;
  - las pruebas de contrato del servidor y la regla de DC-09.
- **Orden en los hitos (instrucción del orquestador: después de H1):**
  - **K8-a: extracción, CLI de contrato, `kairos-it`, eventos «golden», `mcp-write-tools.json` y `server/VERSION`.** Va tras H1 y en paralelo con H2, porque no depende de Google. Por el corte sin respaldo `mp_`, `token` responde `not_logged_in` hasta que exista `login`. Nada se publica en este paso.
  - **K8-b: `kairos-mem login`.** Va tras H3, porque necesita K4 y K5. Cierra CA-47 y la parte de cliente de CA-55.
  - **Publicación conjunta:** `kairos-mem` 1.0.0 y custom-agents 5.0.0 salen con Kairos 0.5.0, en H4.

**DC-18 · Cambiar la generación de texto después del alta: trabajo `reconfigure` (CA-76, T-106).**

- **Quién escribe.** Los volúmenes `settings` y `provider` siguen sellados: la API solo los lee. El portal guarda una **petición** y la aplica quien tiene Docker en el servidor, con `docker compose run --rm reconfigure`. Es un trabajo de root, como `configure-google`. Ningún contenedor recibe el socket de Docker.
- **Dónde vive la petición.** En `memory.audit_events` (`generation.requested`, `generation.cancelled` y `generation.applied`), sin migración. Cada cierre anota la última petición que había visto (`seen`): una posterior sigue pendiente. La pide o la retira el administrador general, con su fila bloqueada (`FOR SHARE`) y el rol comprobado otra vez en la misma transacción.
- **Por qué la clave no pasa por el portal.** Quedaría en la base de datos y en sus copias. La pide el trabajo por la terminal o por la entrada estándar, nunca en argumentos ni variables. La clave en uso se conserva solo si no cambian el proveedor ni la dirección: una sesión robada no puede enviarla a otro sitio.
- **Un solo paso.** `generation.json` guarda primero el proveedor en uso y el siguiente (`next`); el renombrado de `installed.json`, que lo nombra en `MEMORY_GENERATION`, es lo único que cambia la instalación; después queda solo el nuevo. Si se corta, al repetir el trabajo (o al arrancar, en `seal`) se termina o se descarta, y el trabajo dice cuál de las dos cosas.
- **Sellado.** Cada fichero se escribe nuevo, de root y en solo lectura, y se renombra. La marca `sealed` no se quita en ningún momento.
- **Aplicar.** API y worker vigilan `MEMORY_GENERATION` y terminan solos; `restart: unless-stopped` los arranca con lo nuevo. Con un flujo abierto, el portal tarda medio minuto o algo más.
- **Una sola validación**, `memory_platform/generation.py`, para el asistente, el trabajo, la API y la consola. En el despliegue avanzado manda `.env` y el panel solo lee.
- **Límites.** No se comprueba a qué resuelve un nombre público. Una clave sin prefijo conocido y de menos de 32 caracteres seguidos no se distingue de un modelo. La poda de auditoría (365 días) borra una petición tan antigua.

### O1 — Servidor de autorización propio dentro de `memory-api`

El protocolo se escribe en módulos nuevos y pequeños de `memory-api`, sin marco OAuth:

| Módulo | Qué contiene |
|---|---|
| `oauth_routes.py` | `APIRouter` con los metadatos y `/oauth/*` |
| `oauth_clients.py` | Clientes propios, DCR y CIMD |
| `store_oauth.py` | Mixin de concesiones y clientes |
| `oidc.py` | Google, con PyJWT (DC-01) |
| `store_identity.py` | Estados de Google, invitaciones y vínculos |
| `egress.py` | Fábrica del cliente HTTP |

- Las rutas `/v1` nuevas van en routers propios (`routes_identity.py`, `routes_overview.py`), no en `app.py`.
- Los escritores de tablas de permisos siguen en `store_access.py`.
- Los tokens son opacos y los clientes, públicos. Por eso no hay firma de tokens, refresh ni autenticación de clientes, y el protocolo se reduce a dos concesiones, DCR, revocación y metadatos.

| Criterio | Valoración |
|---|---|
| Complejidad | Media-alta. Unas diez reglas «MUST» por RFC escritas a mano, cada una con su prueba. Nada de criptografía propia |
| Riesgo | Medio. Un error en una validación propia (redirección, PKCE, reutilización del código) es un hallazgo de seguridad. Se mitiga con una lista de comprobación por RFC convertida en pruebas negativas (CA-33, CA-41) y con la revisión a 1,2× |
| Coste relativo | M. Es la base que presupuestó la evaluación («módulo nuevo de servidor de autorización», K4) |
| Reversibilidad | Alta. La superficie pública es estándar (RFC): cambiar la implementación más adelante no se nota en los clientes. Separarla en su propio proceso (O3) es mover el router y añadir un servicio |
| Dependencias nuevas | Ninguna |

### O2 — Marco OAuth de Authlib dentro de `memory-api`

Igual que O1, salvo que estas piezas usan las clases de servidor de Authlib (licencia BSD-3):

| Pieza | Clase de Authlib |
|---|---|
| Servidor | `AuthorizationServer` |
| Concesión de código con PKCE | `AuthorizationCodeGrant` con `CodeChallenge` |
| Flujo de dispositivo | `DeviceCodeGrant` |
| DCR | `ClientRegistrationEndpoint` |
| Revocación | `RevocationEndpoint` |

Los metadatos también salen de Authlib.

Lo que hay que escribir aparte:

- **Adaptador para FastAPI.** Authlib trae integración de servidor para Flask y Django, pero no para FastAPI. Hay que escribir el adaptador de petición y respuesta.
- **Ganchos de modelo** sobre `api_keys` y `oauth_grants`: `query_client`, `save_token` y `authenticate_user`.
- **Código propio** para lo que Authlib no cubre: RFC 8707 (recurso), el consentimiento en el portal y CIMD.

No se ha verificado si la versión actual de Authlib cubre RFC 9207.

| Criterio | Valoración |
|---|---|
| Complejidad | Alta. Adaptador de marco más extensiones; el modelo de Authlib supone refresh y tokens propios que aquí no existen |
| Riesgo | Medio. La validación genérica de las concesiones viene probada, pero lo más delicado sigue siendo código propio: recurso, CIMD, consentimiento, aprobación del dispositivo y emisión en `api_keys`. Además hay que seguir sus avisos de seguridad |
| Coste relativo | M-L. Adaptador y extensiones; la revisión tiene que cubrir también el adaptador |
| Reversibilidad | Media. El código queda atado a los ganchos de Authlib |
| Dependencias nuevas | Authlib: un paquete más en la imagen y en el paquete sin conexión |

### O3 — Servicio de autorización propio (`memory-auth`)

El protocolo de O1 corre en un contenedor aparte, `memory-auth`, con la misma imagen `kairos-api` y otra orden de arranque. Comparte la base de datos y el código del store.

- nginx envía `/.well-known/oauth-*`, `/oauth/` y las rutas de consentimiento a `memory-auth`.
- Solo `memory-auth` usa la salida controlada. `memory-api` no habla nunca con Google, y la Iniciativa 5 puede cerrar su salida sin excepciones.
- Las sesiones que se crean en el callback las escribe `memory-auth`, con los mismos escritores de `store_access.py`.

| Criterio | Valoración |
|---|---|
| Complejidad | Alta. Servicio nuevo en Compose, Portainer, despliegue, comprobaciones de salud y guarda de red. Dos procesos escriben las tablas de acceso, y los límites en memoria quedan repartidos entre ellos |
| Riesgo | Medio-alto en operación. Toca `docker-compose.yml`, `nginx.conf` y `deploy-memory.py` de la instalación viva (aprendizajes de las Iniciativas 2 y 3) y añade superficie de despliegue que revisar |
| Coste relativo | L. Desborda K6-a y parte de K4; obligaría a re-evaluar |
| Reversibilidad | Media-baja. Un servicio publicado en Compose y Portainer hay que mantenerlo |
| Dependencias nuevas | Ninguna en Python; un servicio más |

### Qué cambia de verdad entre opciones

| Pregunta | O1 | O2 | O3 |
|---|---|---|---|
| ¿Quién valida las concesiones? | Código propio, con pruebas por RFC | Authlib más extensiones propias | Código propio, como en O1 |
| ¿En qué proceso? | `memory-api` | `memory-api` | `memory-auth` |
| ¿Quién habla con Google? | `memory-api`, por `memory-egress` | `memory-api`, por `memory-egress` | Solo `memory-auth` |
| ¿Paquetes nuevos? | Ninguno | Authlib | Ninguno |
| ¿Servicios nuevos? | `memory-egress` | `memory-egress` | `memory-egress` y `memory-auth` |
| Coste frente a la evaluación | M (la base) | M-L | L (hay que re-evaluar) |

K8 (DC-17) es igual en las tres opciones: `kairos-mem` solo ve la superficie RFC.

## 3. Criterios de decisión

1. **Seguridad que se pueda revisar** (R-01, CA-56). K4 es el bloque de más riesgo, y la revisión es el 46 % del presupuesto. Gana la opción que deja menos código delicado y más fácil de leer para un revisor.
2. **«De la forma más limpia posible»** (decisión del usuario): una tabla de credenciales, un resolvedor, un consentimiento y las costuras del candidato de ADR de access-control.
3. **Coste frente a la evaluación.** Una opción que obliga a re-evaluar retrasa el plan.
4. **Reversibilidad.** La superficie pública (RFC, `/v1`, contrato MCP y CLI de `kairos-mem`) se mantiene para siempre. Lo interno se puede mover.
5. **Dependencias y despliegue.** Cada paquete o servicio nuevo cuesta en el paquete sin conexión, en Portainer y en parches.

## 4. Recomendación · opción elegida y por qué

**Recomendación del arquitecto:** O1 — Servidor de autorización propio dentro de `memory-api`.

- **Criterio 1.** El protocolo que hace falta es pequeño, porque los tokens son opacos y los clientes, públicos. Escrito a mano, cada regla es una función con su prueba negativa. En O2, lo más delicado (recurso, CIMD, consentimiento, dispositivo y emisión) sigue siendo código propio, y además hay que revisar un adaptador.
- **Criterio 2.** Un solo proceso escribe los datos de acceso, con los escritores de `store_access.py` y el resolvedor de siempre. O3 reparte esa escritura entre dos procesos.
- **Criterio 3.** O1 es la base de la evaluación; O3 obliga a re-evaluar.
- **Criterio 4.** Las rutas son estándar y el código vive en módulos propios. Pasar después a O3 cuesta poco, si la Iniciativa 5 lo pide al cerrar la salida de `memory-api`.
- **Criterio 5.** O1 no añade paquetes: PyJWT ya está en la imagen.

**Opción elegida:** pendiente de la validación del usuario (pasada 2).

Descartadas, si se valida O1:

- **O2 — Authlib.** No quita el código más delicado, y añade un adaptador y una dependencia (criterios 1 y 5).
- **O3 — `memory-auth`.** Aísla la salida hacia Google, pero lo paga con un servicio nuevo en la instalación viva y con una re-evaluación (criterios 3 y 5). Queda abierta como evolución.

Alternativas que no llegan a ser opción:

| Alternativa | Por qué no |
|---|---|
| Servidor de autorización externo (Keycloak, Ory Hydra, Dex) | Contradice la decisión del usuario: los tokens `mpo_` son opacos, viven en `api_keys` y los emite Kairos |
| Módulo de autorización del SDK de MCP (`mcp.server.auth`) | Está pensado para el proceso del servidor MCP, y aquí el recurso es `/v1` más `kairos-mcp`. En lo consultado no aparece el flujo de dispositivo |
| `anyOf` en la raíz para los alias (P-20 tal cual) | La API de Claude lo rechaza y rompe la sesión de Claude Code (F5) |
| Alias solo en los parámetros opcionales | No arregla el fallo del informe, que está justo en `project` y `projectId`, que son obligatorios |
| Cookie firmada para el `state` y el `nonce` de Google | Exige una clave de firma nueva y no garantiza de verdad el «un solo uso» (DC-02) |
| Formulario `POST` hacia Google | La directiva `form-action 'self'` de la CSP puede bloquear la redirección (DC-02) |
| Squid como salida controlada | Es una imagen de terceros más para una función pequeña (DC-08) |
| Mantener `client/` en el monorepo y añadir allí `kairos login` | Contradice K8, añadido por el usuario (CA-72) |

## 5. Impacto en módulos y ficheros

La tabla corresponde a la opción recomendada, O1. Con O3, `oauth_routes.py`, `oidc.py` y las rutas de consentimiento corren en `memory-auth`, y `docker-compose.yml` y `web/nginx.conf` ganan ese servicio.

| Módulo / fichero (ruta real) | Cambio | Nuevo / modificado |
|---|---|---|
| `server/memory_platform/schema.sql` | Versión 16 (DC-05) | modificado |
| `server/memory_platform/agent_store.py`, `server/memory_platform/extended_store.py` | `archived_at` en las listas; archivar sin borrar | modificado |
| `server/memory_platform/requirements.txt` | `PyJWT[crypto]==2.15.1` y `cryptography==50.0.2` pasan a ser dependencias directas | modificado |
| `server/memory_platform/oidc.py` | Descubrimiento, JWKS en caché y validación del `id_token` (DC-01) | nuevo |
| `server/memory_platform/egress.py` | Fábrica del cliente HTTP que sale por la salida controlada | nuevo |
| `server/memory_platform/egress_proxy.py` | Proxy `CONNECT` de `memory-egress` (DC-08) | nuevo |
| `server/memory_platform/oauth_routes.py` | Metadatos y `/oauth/*` (DC-06) | nuevo |
| `server/memory_platform/oauth_clients.py` | Cliente propio (`kairos-mem`), DCR y CIMD | nuevo |
| `server/memory_platform/store_oauth.py` | Concesiones y clientes (sin tablas de permisos) | nuevo |
| `server/memory_platform/store_identity.py` | `oidc_states`, invitaciones y vínculos pendientes | nuevo |
| `server/memory_platform/routes_identity.py` | `/v1/auth/google/start`, identidades, invitaciones, miembros, búsqueda, consentimiento y dispositivo | nuevo |
| `server/memory_platform/routes_overview.py` | A1, A5, A6 y A9 | nuevo |
| `server/memory_platform/store_access.py` | Escritores nuevos (identidades, cuentas invitadas, miembros, propietario y emisión de tokens), todos terminados en `_access_changed` | modificado |
| `server/memory_platform/store_auth.py` | `create_project` con cuota y propietario; `_capabilities` con `projects`, `project_quota` y `features` | modificado |
| `server/memory_platform/auth.py` | `kind` y `resource` en `authenticate_bearer`; sesión tras el login con Google; `login` responde 410 | modificado |
| `server/memory_platform/passwords.py` | Ninguna ruta verifica contraseñas | modificado |
| `server/memory_platform/errors.py`, `server/memory_platform/app.py` | `WWW-Authenticate` en los 401; respuestas 410; montaje de routers; `POST /v1/keys` como token de CI; `order`, `since` y filtros en los listados | modificado |
| `server/memory_platform/models.py` | `Capabilities`, `KeyIdentity`, `KeyInput`; modelos de OAuth, miembros, invitaciones y A1 a A9 | modificado |
| `server/memory_platform/limits.py` | `IpWindow` y las clases de las rutas nuevas | modificado |
| `server/memory_platform/config.py` | `MEMORY_PUBLIC_URL`, Google, dominios, cuota, TTL, hosts de CIMD y de redirección, DCR y salida; error `oidc_not_configured` | modificado |
| `server/memory_platform/admin.py` | `link-identity`, `set-admin`, `unlink-identity`, `list-identities`, `revoke-legacy-keys`, `bootstrap --google-email`; `set-password` termina en error; purga en `prune-tables` | modificado |
| `server/memory_platform/probe.py` | Credencial `kind=service`; detección de Cloudflare | modificado |
| `server/memory_platform/store_documents.py`, `server/memory_platform/portal_store.py` | `order=recent`, `since`, `validation_status` y `state` | modificado |
| `server/memory_platform/store_graph.py` | Aristas estructurales, topes y `STRUCTURAL_PREDICATES` (DC-12) | modificado |
| `server/memory_platform/mcp_aliases.py` | Tabla de alias de K0 | nuevo |
| `server/memory_platform/agent_tools.py`, `server/memory_platform/mcp.py` | MCP interno: alias normalizados y esquema publicado según G3 | modificado |
| `scripts/export-contracts.py` | `x-kairos-aliases`, los alias en `args` y `outputSchema` con campos opcionales; escribe `docs/contracts/mcp-write-tools.json` en vez de `client/lib/` | modificado |
| `docs/contracts/kairos-mcp.json`, `docs/contracts/memory-platform.openapi.json`, `mcp/contract/kairos-mcp.json` | Se regeneran y solo crecen | modificado |
| `server/memory_platform/tests/test_contract_additive.py` | Regla por dirección (DC-09) y registro de crecimientos | modificado |
| `server/memory_platform/tests/contract_growth.json`, `server/memory_platform/tests/contracts_base_6d8590b/` | Registro y línea base de esta iniciativa | nuevo |
| `server/memory_platform/tests/test_auth_cache.py` | Los módulos nuevos entran en el recorrido del resolvedor (CA-39) | modificado |
| `server/memory_platform/tests/test_migrations_additive.py` | Versión 16 en el catálogo | modificado |
| `server/memory_platform/tests/test_capabilities.py` | Acciones nuevas y `projects.<id>.permissions` | modificado |
| `mcp/kairos_mcp/auth.py`, `mcp/kairos_mcp/config.py` | `WWW-Authenticate`; `KAIROS_PUBLIC_URL` | modificado |
| `mcp/kairos_mcp/tools.py`, `mcp/kairos_mcp/translate.py` | Normalización de alias; `structuredContent` con el objeto | modificado |
| `web/nginx.conf` | `/.well-known/oauth-*`, `/oauth/`, `/app/connect`, `/app/device` y `/app/invite` | modificado |
| `web/src/memory-portal.ts` | Armazón: menú de 7 entradas, encaminado y redirecciones | modificado |
| `web/src/home-panel.ts`, `web/src/memory-panel.ts`, `web/src/memory-card.ts`, `web/src/sessions-panel.ts`, `web/src/project-panel.ts`, `web/src/members-panel.ts`, `web/src/apps-panel.ts`, `web/src/diagnostics-panel.ts`, `web/src/entry-pages.ts` | Vistas de K7 y páginas de entrada | nuevo |
| `web/src/account-panel.ts`, `web/src/access-panel.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/src/memory-map.ts`, `web/src/work-board.ts` | Mi cuenta sin contraseña; Usuarios e invitaciones; API; tipos; aristas; archivo | modificado |
| `client/` | K8-a: se extrae a `kairos-mem` con su historial; en el monorepo solo queda `client/README.md` con la nota de traslado | modificado (traslado) |
| `client/README.md` | Nota de traslado a `kairos-mem` | modificado |
| `.github/workflows/ci.yml` | Quita los trabajos de `client/`. Añade `kairos-it` contra la pila de la release fijada por digest, con `--embed-stub` | modificado |
| `server/VERSION`, `mcp/VERSION`, `scripts/deploy-memory.py`, `server/memory_platform/Dockerfile`, `.github/workflows/publish-images.yml` | Un único origen de versión, `server/VERSION` | modificado |
| `server/memory_platform/tests/test_chain_limits.py`, `server/memory_platform/tests/lifecycle_probe.py`, `server/memory_platform/tests/run_postgres.py` | Las fixtures `.mjs` y `lifecycle_probe` se sustituyen por eventos «golden» en JSON | modificado |
| `scripts/kairos-it.py`, `docs/contracts/fixtures/`, `docs/contracts/mcp-write-tools.json` | Prueba de contrato del servidor (`--base-url`, `--credential-file`, `--project`) y eventos «golden», que `kairos-mem` copia con su commit y su hash (CA-74) | nuevo |
| `docker-compose.yml` | `memory-egress`, red `oidc-egress`, variables nuevas y secreto de Google | modificado |
| `scripts/deploy-memory.py` | Secreto de Google en el directorio de secretos; `MEMORY_PUBLIC_URL` | modificado |
| `docs/architecture.md`, `docs/identity.md`, `docs/configuration.md`, `docs/operations.md`, `docs/integration.md`, `docs/manual.md`, `docs/release-cli.md`, `docs/install.md`, `CHANGELOG*.md` | Documentación de CA-53, CA-68, CA-70 y del traslado del cliente | modificado |
| `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.examples.json` | Contrato de clientes OAuth (DC-13) | nuevo |

Fuera de este repositorio, en `kairos-mem` (K8): manifiestos de plugin de los tres clientes, `login`, `token`, `call`, `version`, `contracts/cli/v1/`, `contracts/memory/v1/` (proveedor de memoria, CA-81), skills y una CI con `kairos-it` contra la imagen fijada por digest.

## 6. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Un esquema MCP con alias no carga en un cliente (Claude Code, Codex u OpenCode) | Media | Alto | F5 prohíbe los combinadores en la raíz. H1 incluye una comprobación de `tools/list` con los tres clientes antes de cerrar K0, sin esperar al prototipo de H3 |
| La regla nueva de contrato deja pasar algo que la anterior detectaba | Media | Alto | Las pruebas de mutación conservan todos los daños actuales y añaden uno por cada G y cada F. Se revisa como código de seguridad |
| Error en una validación propia del protocolo (O1) | Media | Alto | Lista de reglas «MUST» por RFC convertida en pruebas negativas; revisión a 1,2×; mutantes por control (CA-33, CA-41) |
| SSRF por CIMD o por la salida controlada | Media | Alto | CIMD apagado por defecto; lista exacta de hosts; el proxy resuelve y rechaza las direcciones no globales; sin redirecciones; prueba de SSRF (CA-31) |
| Amplificación de JWKS, como en los CVE de PyJWT de 2026 | Baja | Medio | Sin `PyJWKClient`; como mucho una recarga cada 5 min; la caché no se borra cuando falla una descarga |
| Login CSRF o fijación de sesión con el callback de Google | Baja | Alto | `state` de un solo uso, ligado a la cookie `kairos_oidc` del navegador (DC-02) |
| Los índices de la versión 16 bloquean las escrituras durante `admin migrate` (R-11) | Media | Medio | Medición en H1 con un criterio de entrada; ventana declarada en `docs/operations.md` |
| `store_access.py` crece mucho y se revisa peor | Media | Medio | Ahí solo van los escritores de tablas de permisos; el resto va en `store_identity.py` y `store_oauth.py`. Si supera unas 700 líneas, el `planner` puede partirlo en mixins hermanos que terminen en `_access_changed`, declarándolo como ampliación del candidato de ADR |
| access-control no está cerrada al empezar H1 (condición 1) | Media | Alto | H1 no toca `store_auth.py`, `store_access.py` ni `auth.py` hasta que se cierre |
| El esquema del MCP interno deja de coincidir con el de `kairos-mcp` por los alias | Media | Medio | Una sola tabla, `mcp_aliases.py`, y la prueba que compara las dos procedencias |
| Fallos en el proxy de salida propio | Baja | Medio | Código mínimo, con pruebas de lista, puerto, direcciones privadas y plazos; Squid queda como alternativa si la revisión lo pide |
| Un cliente MCP solo prueba `/.well-known/openid-configuration` | Baja | Medio | Prototipo de R-04 en H3. Si pasa, se añade esa ruta como crecimiento aditivo |
| K8 rompe a propósito las instalaciones actuales del cliente (`@daycry/kairos`, `kairos mcp --key-file`, claves `mp_`) | Alta | Alto | Corte declarado: `kairos-mem` 1.0.0 y custom-agents 5.0.0 salen juntos con Kairos 0.5.0; la guía de actualización en `CHANGELOG*.md` explica cómo reinstalar y hacer `login`. Las claves `mp_` siguen valiendo en el servidor para otros usos hasta que se revoquen |
| `kairos-it` en la CI necesita una credencial | Media | Alto | Credencial de servicio emitida por `memory-admin` solo en la pila aislada, con alcance mínimo y caducidad corta; nunca un secreto del despliegue |
| Los fixtures de `kairos-mem` se desvían del servidor | Media | Medio | Fixtures con el commit que los generó y su hash; CI de `kairos-mem` contra la imagen fijada por digest (CA-74) |
| Doble captura de sesiones durante la transición a `kairos-mem` | Media | Medio | custom-agents decide por `kairos-mem version --json`; el servidor ya deduplica por `event_id` |
| K8 no está presupuestado en la evaluación | Alta | Medio | Pedir al `evaluator` una adenda para K8 antes del plan, o que el `planner` lo estime aparte (ver «Preguntas abiertas») |

## 7. Preguntas abiertas

- **Elección del usuario:** O1, O2 u O3, o una variante. Hasta entonces el diseño queda en `borrador` y no se propone el ADR.
- **K8 sin presupuesto:** la evaluación es anterior a `f19a39e`. Hay que decidir si el `evaluator` añade una adenda o si el `planner` lo estima aparte.
- **Crear el repositorio `kairos-mem` y publicar `@daycry/kairos-mem`:** requiere el OK explícito del usuario. Falta además confirmar el nombre del paquete npm.
- **Prueba del origen de versión:** decidir si va en `test_versions.py`, que hoy prueba versiones de documentos, o en un fichero propio. También si `mcp/VERSION` se iguala a `server/VERSION` o se elimina.
- **Choque de nombres al aceptar una invitación**, cuando el correo verificado ya es el `username` de otro usuario. Propuesta: falla con `invitation_invalid`, la invitación sigue sin usar y el admin lo resuelve con `link-identity`.
- **Umbrales de la medición de índices** (DC-05): 50 ms y 10 ms de p95, y 60 s de construcción. Son una propuesta; el `planner` los fija antes de medir.
- **A5, «tareas tocadas»:** las entradas de trabajo no guardan `session_id`. El `planner` confirma si salen de las etiquetas de la memoria o se omiten. No se añade ninguna columna, porque la versión 16 no se reabre.
- **A9, latido de los trabajadores:** sin una tabla de latidos, un trabajador ocioso no aparece. Propuesta: se acepta y se declara; la alternativa sería añadir esa tabla a la versión 16.
- **`MEMORY_OAUTH_CIMD_HOSTS`:** qué URL de CIMD usa cada cliente se verifica en CA-55 (P-21).
- **Cliente OAuth de Google de prueba** para CA-55: lo crea el usuario.
- **Dependencias de la evaluación que siguen abiertas:** el cierre de access-control y la tarifa de tokens.

---

## Changelog

| Fecha | Cambio |
|---|---|
| 2026-12-24 | DC-18: cambiar la generación de texto después del alta con el trabajo `reconfigure` (T-106, CA-76) |
| 2026-12-23 | Reglas R15 a R34 del dispositivo, los tokens de CI y la lista de aplicaciones, escritas antes de programar la fase 18. Decisiones de producto tomadas con la recomendación del revisor: textos de R21, un Bearer ya no rota claves (R25), 409 al rotar una clave con `admin` (R28), el propietario de un proyecto no ve las aplicaciones de los miembros (R32) y 90 días para olvidar tokens terminados (R33) |
| 2026-12-23 | Reglas R1 a R14 de la autorización, escritas antes de programar la fase 17 a partir de una revisión de seguridad del diseño |
| 2026-12-23 | Consentimiento y emisión `oauth` siguen CA-34: bastan los permisos del nivel en el proyecto, sin `admin`. Los tokens `ci` siguen exigiendo `admin` (`_delegate`) |
| 2026-12-16 | T-04, correcciones de las sesiones custom-agents y kairos-mem: `kairos-mem` es el único cliente preregistrado (custom-agents 5.0.0 no hace OAuth; DC-06, DC-13); `redirect_uri` de loopback con ruta idéntica y puerto libre (`/callback` para `kairos-mem`); `<url>` como recurso canónico; `status` de CA-73 con `kind`, `permissions`, `features` y `checked_at`; sin `credential.json` como interfaz (DC-17) |
| 2026-12-16 | DC-17 y DC-13 ajustados según el orquestador: cliente preregistrado `kairos-mem`; corte sin retrocompatibilidad (`kairos-mem` 1.0.0 y custom-agents 5.0.0, sin respaldo `mp_`); `kairos-it.py` como prueba de contrato del servidor; `server/VERSION` como único origen de versión; `mcp-write-tools.json` en `docs/contracts/`; eventos «golden» en JSON |
| 2026-12-16 | Diseño creado (`borrador`) sobre `f19a39e`: DC-01 a DC-17 y opciones O1, O2 y O3, con O1 recomendada. Incluye la ampliación de CA-15 (`capabilities.projects`, `89c0619`) y K8 (`kairos-mem`, `f19a39e`). Opciones presentadas al usuario a través del orquestador |

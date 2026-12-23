---
spec: identity-oauth
descripcion: Identidad y autorización de Kairos con OAuth — login solo con Google en el portal y en el MCP, Kairos como servidor de autorización OAuth 2.1 con tokens opacos de validez fija, flujo de dispositivo, proyectos con propietario que se comparten, invitaciones de un solo uso, recuperación por CLI, las correcciones del informe de Social Scheduler (K0) y un portal orientado a tareas (K7).
estado: aprobada          # borrador | aprobada | implementada | obsoleta
creado: 2026-12-16
actualizado: 2026-12-16
evaluacion: evaluation.md
design: n/a
plan: improvement-plan.md
generacion:
  inicio: 2026-12-16T17:40:12Z
  fin: 2026-12-16T17:54:14Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 40000, cache_creacion: 150000, cache_lectura: 2000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 0.6           # estimado
  duracion: 14m
  ratio_usado: 300000     # default no calibrado
---

# Identidad y autorización con OAuth (iniciativa identity-oauth)

> **Evaluación:** [evaluation.md](evaluation.md) — go con condiciones, 4 hitos (2026-12-16)
> **Plan de implementación:** [improvement-plan.md](improvement-plan.md) — 107 tareas en 26 fases (H1 a H4 y K8), ledger en [tasks.md](tasks.md) (2026-12-16)
> **Origen:** decisiones del usuario del 2026-12-16 (sección «Decisiones del usuario»); análisis conjunto de las sesiones kairos y custom-agents del 2026-12-16, secciones 2, 3, 4, 6, 7, 9.2, 10 y 10.1; informe de cliente de Social Scheduler, sección «Equipo de Kairos»; análisis de utilidad del portal del 2026-12-16 (K7); especificación de autorización de MCP, revisión 2026-07-28. Si el análisis contradice una decisión del usuario, manda la decisión.
> **Base:** `main` en `6d8590b`, con access-control integrado (PR #9 y #10).

> **Terminología:**
> - **Usuario**: fila de `memory.actors`. Desde esta iniciativa entra **solo con Google**.
> - **Identidad externa**: par `(issuer, subject)` del `id_token` de Google, vinculado a un usuario. Un usuario puede tener varias.
> - **Token**: credencial opaca `mpo_…` emitida por Kairos. Se guarda con hash en `memory.api_keys`. Lleva proyectos, permisos, recurso y caducidad fija. No hay refresh token.
> - **Clave heredada**: credencial `mp_…` emitida antes de esta iniciativa. Sigue valiendo hasta que caduque o se revoque.
> - **Token de CI**: token `mpo_` emitido desde el portal para un proceso sin navegador ni usuario. Es el único que no sale de un flujo OAuth.
> - **Cliente OAuth**: aplicación que pide un token. Se identifica por CIMD (URL HTTPS), por DCR (RFC 7591) o como cliente propio preregistrado.
> - **Recurso**: URI canónica del Kairos concreto (RFC 8707), derivada de `MEMORY_PUBLIC_URL`.
> - **Nivel de acceso**: lo que se elige en el consentimiento y al compartir. **Lectura** = `read`. **Escritura** = `write`, `publish` y `validate`. **Lectura y escritura** = las cuatro. Ningún nivel incluye `admin`.
> - **Propietario**: usuario de `projects.owner_actor_id`. Tiene `admin` en su proyecto.
> - **Invitación**: enlace de un solo uso que crea una cuenta y su proyecto personal. **Vínculo pendiente**: autorización de un solo uso para unir una cuenta de Google a un usuario que ya existe.
> - **Hecho** (con `fichero:línea`, verificado el 2026-12-16 sobre `6d8590b`) frente a **hipótesis** o **propuesta** (marcadas así).
> - **Propuesta del analista**: decisión que el usuario no ha tomado y que la spec fija para poder presupuestar. El usuario la confirma o la cambia en la puerta de aprobación.

## Contexto y objetivo

Kairos ya controla bien el acceso: usuarios, sesiones, claves con caducidad, rotación, límites y un resolvedor único de permisos (iniciativa access-control). Pero tiene cuatro carencias para el uso real con varias personas y varios clientes de agentes:

1. **Las credenciales se copian a mano.** Cada máquina necesita una clave `mp_` pegada en un fichero o en una cabecera. Los clientes MCP (Claude Code, Codex, OpenCode) ya saben hacer OAuth, pero Kairos no lo ofrece.
2. **Las contraseñas son la única identidad.** El usuario ha decidido que nadie use contraseñas.
3. **Los proyectos no tienen dueño.** Solo el admin global crea proyectos y reparte permisos. Un usuario no puede crear el suyo ni compartirlo.
4. **Social Scheduler encontró fallos en el MCP y en el portal** que hacen fallar la primera llamada de cada agente o dan resultados vacíos.
5. **El portal pinta datos en vez de ayudar.** Las memorias aparecen en 8 sitios, no hay página de inicio y las listas no se pueden leer en orden cronológico (K7).

Estado de cada punto en el código de hoy:

| Punto | Estado hoy | Evidencia |
|---|---|---|
| Login | Solo usuario y contraseña. `password_hash` es `NOT NULL`. Existe el marcador `'!service-account'` para cuentas sin login | `schema.sql:3`, `app.py:421-428`, `passwords.py:32` |
| Credenciales de máquina | Claves `mp_` creadas a mano; caducidad opcional; una clave puede emitir otra | `store_auth.py:349-384` |
| Autenticación por Bearer | Busca el hash en `api_keys`, sin tipo de credencial, cliente ni recurso | `auth.py:88-95` |
| Identidad en `/v1/auth/me` | `key` = `{id, name, prefix, expires_at}`. No incluye proyectos ni permisos | `models.py:129-141`, `app.py:430-438` |
| Capacidades | Vocabulario cerrado: `account.password`, `account.sessions`, `projects.create`, `users.list`, `users.manage` | `models.py:122` |
| Proyectos | Sin propietario. `create_project` exige admin global | `schema.sql:4`, `store_auth.py:214-225` |
| 401 del MCP | Sin cabecera `WWW-Authenticate` en `kairos-mcp` ni en `memory-api` | `mcp/kairos_mcp/auth.py:60,76,93`; ninguna coincidencia de `WWW-Authenticate` en el código |
| Rutas públicas | nginx no enruta `/.well-known/` ni `/oauth/` | `web/nginx.conf:32-81` |
| Salida de red | `memory-api` ya sale por la red `webui`, como desviación declarada de la guarda de red (CA-33 de access-control); la Iniciativa 5 la cierra | `docs/operations.md:57`, `docker-compose.yml:179,357` |
| Diseño previsto | Identidades externas con emisor, sujeto y actor; sesión local; omitir `account.password` | `docs/architecture.md:137-145` |
| Parámetros MCP | `project_ids`, `project_id`, `project` y `projectId`; `q` y `query`; `includeClosed` e `include_closed` | `docs/contracts/kairos-mcp.json` (34 herramientas) |
| `structuredContent` | 22 herramientas devuelven `{"result": "<JSON como texto>"}`, y su `outputSchema` declara `result` obligatorio | `mcp/kairos_mcp/translate.py:166-174`, `kairos-mcp.json` |
| Extracción de hechos | Solo con `MEMORY_EXTRACT_ENABLED=1`; si no, el trabajo falla con `extraction_disabled` | `config.py:738`, `worker.py:337` |
| Abstención | Existe, apagada por defecto | `config.py:592-594`, `models.py:281` |
| Esquema | Última versión: 15 | `schema.sql:304-328` |

**Objetivo**: que cualquier persona invitada entre en Kairos con su cuenta de Google y que cada cliente obtenga su token con un flujo OAuth con consentimiento, sin copiar claves. Que el token diga para qué Kairos, qué proyectos, qué permisos y hasta cuándo vale, y que se pueda revocar desde el portal. Que cada usuario cree y comparta sus proyectos sin depender del admin. Que el MCP responda igual en todas sus herramientas. Y que el portal abra en un Inicio que diga qué ha pasado, qué necesita atención y qué está roto, con una sola casa para cada dato. Todo con migraciones aditivas, el contrato MCP solo creciendo y pruebas aisladas.

**Evidencia del problema**: informe de Social Scheduler (Kairos 0.4.2 detrás de Cloudflare: 403 1010 en `/mcp`, 0 entidades y 0 relaciones, búsqueda «Pinterest permisos» con un resultado ajeno); análisis conjunto, secciones 1 y 2. Que los tres clientes MCP completen el flujo OAuth contra un servidor propio con DCR y PKCE lo verificó social-scheduler el 2026-10-31; **supuesto** para Kairos hasta el ensayo de CA-55.

## Clasificación y primer oráculo

| Bloque | Clase | Primer oráculo (test que debe fallar antes del cambio) |
|---|---|---|
| K0 Informe de Social Scheduler | Defecto + capacidad nueva, **visible para clientes** | `work_state_read` con `project_id` en lugar de `project` es aceptado y devuelve un `structuredContent` con la lista como objeto |
| K1 Proyectos propios y compartir | Capacidad nueva | Un usuario sin `is_admin` crea un proyecto con su sesión y recibe 201 y `admin` en él |
| K2 Identidad con Google | Capacidad nueva + retirada de las contraseñas | El callback de Google con un `id_token` válido de un sujeto vinculado abre una sesión local |
| K3 Invitaciones y recuperación | Capacidad nueva | Aceptar una invitación con Google crea el usuario y su proyecto personal |
| K4 Servidor de autorización OAuth | Capacidad nueva, **visible para clientes** | `POST /mcp` sin Bearer responde 401 con `WWW-Authenticate: Bearer resource_metadata="…"` |
| K5 Dispositivo, CI y aplicaciones conectadas | Capacidad nueva | El flujo de dispositivo entrega un token tras aprobar el código en el portal |
| K7 Portal orientado a tareas | Capacidad nueva + reorganización de la interfaz | El portal abre en «Memoria» y el menú tiene 12 entradas; la prueba que espera «Inicio» como vista por defecto y 7 entradas falla |
| K6 Despliegue, ensayo y revisión | Proceso + documentación | La guarda de red (CA-33 de access-control) rechaza una salida hacia Google que no pase por la lista permitida |

## Decisiones de diseño

Las filas marcadas **(usuario)** son decisiones del usuario y no se discuten. Las marcadas **(propuesta)** las fija el analista y el usuario las confirma en la puerta de aprobación. Las demás salen del análisis conjunto.

| Decisión | Elección | Motivo |
|---|---|---|
| Quién identifica y quién autoriza | **Google solo identifica (OpenID Connect). Kairos es su propio servidor de autorización OAuth 2.1** y emite sus propios tokens | La especificación de MCP exige que el token tenga como audiencia el servidor MCP (RFC 8707) y prohíbe el *token passthrough*. Google no emite tokens para Kairos. Es el modelo de social-scheduler (análisis §2.1) |
| Login | **Solo Google, en el portal y en el MCP. Nadie usa contraseña** (usuario). `password_hash` se queda porque las migraciones son aditivas; las cuentas nuevas usan el marcador `'!external'`, como `'!service-account'`, y ningún código verifica contraseñas | Decisión del usuario; `passwords.py:32` |
| Rutas de contraseña | **(propuesta)** `POST /v1/auth/login`, `POST /v1/auth/password` y `POST /v1/users` siguen en el OpenAPI y responden **410** `password_auth_removed` (`use_invitation` en `POST /v1/users`). `admin set-password` termina con error `password_auth_removed` sin tocar la base | El contrato solo crece: añadir una respuesta 410 es aditivo; quitar la ruta no |
| Flujo web | OIDC Authorization Code con `state`, `nonce` y PKCE S256. Se valida el `id_token` (firma con el JWKS de Google, `iss`, `aud`, `exp`, `nonce`) y se exige `email_verified=true`. Ámbitos pedidos a Google: `openid email` (y `profile` para el nombre). Kairos **no pide ni guarda** tokens de acceso ni de refresco de Google | Análisis §2.2; pedir lo mínimo |
| Sesión del portal | Tras el callback se abre una `web_session` local, como hoy. Cookie, CSRF, `_active` y permisos no cambian | Análisis §2.2; `docs/architecture.md:141` |
| Identidad | Tabla nueva `actor_identities(issuer, subject, actor_id, email, created_at, last_login_at)`, única por `(issuer, subject)`. El correo solo sirve para el primer vínculo, nunca como identidad | `docs/architecture.md:141`; análisis §2.2 |
| Quién entra | Solo un sujeto ya vinculado, una invitación válida o un vínculo pendiente válido. Un sujeto desconocido no crea nada | Análisis §2.2 |
| Restricción por dominio | **(propuesta)** Ninguna por defecto: la invitación es la puerta. Variable opcional `MEMORY_OIDC_ALLOWED_DOMAINS` (comprueba `hd`) | Decisión abierta 3 del análisis; ver P-19 |
| Recuperación | **Solo por la CLI del servidor `memory-admin`**: vincular otra cuenta de Google a un usuario y dar o quitar el rol de admin. **No hay contraseña de emergencia** (usuario) | Decisión del usuario |
| Vínculo por CLI | **(propuesta)** `memory-admin link-identity --username U --email E` crea un **vínculo pendiente** de un solo uso, ligado al correo, que caduca a las 72 h. El primer login de Google con ese correo verificado lo consume y une el sujeto a U. No imprime ningún secreto. `bootstrap` admite `--google-email` y crea el admin con un vínculo pendiente. `memory-admin set-admin --username U [--off]`, `unlink-identity` y `list-identities` completan la recuperación | Sin secreto en la salida, como `probe-provision` y `set-password` de access-control |
| Invitaciones | **Solo las crea el admin global** (usuario). Enlace de un solo uso, **sin correo**: el portal muestra el enlace y el admin lo comparte (usuario). Caduca (72 h por defecto) y se puede revocar. Correo vinculado **opcional**: si existe, el `email_verified` de Google debe coincidir | Decisión del usuario; análisis §3.2 |
| Aceptar una invitación | Crea el usuario, su identidad y su **proyecto personal**, del que es propietario (usuario). **(propuesta)** El usuario se llama como el correo verificado; el proyecto personal tiene id `personal-<id corto>` y título «Personal de \<nombre\>». La invitación puede llevar, opcionalmente, acceso a proyectos del admin con un nivel de acceso | Decisión del usuario; análisis §3.2 |
| Proyectos propios | Columna `projects.owner_actor_id` (aditiva, admite NULL). **Cualquier usuario con sesión crea proyectos, con cuota** (usuario). El creador es propietario y recibe `admin`. **(propuesta)** Cuota por defecto 10 (`MEMORY_PROJECTS_PER_USER`); el proyecto personal no cuenta; el admin global no tiene cuota | Decisión del usuario; análisis §3.2 |
| Compartir | `PUT/DELETE /v1/projects/{id}/members/{actor}` para el propietario o un `admin` del proyecto. Niveles **Lectura**, **Escritura** o **Lectura y escritura** (usuario). **Nunca se concede más de lo que tiene quien comparte** (usuario): pasa por `_delegate`. El propietario no se puede quitar; existe la transferencia de propiedad | Decisión del usuario; análisis §3.2 |
| Buscar con quién compartir | Por correo o usuario **exacto**, sin listar el directorio. Si no existe, la respuesta lo dice e indica que el admin puede invitar | Análisis §3.2. Revela si existe un correo exacto: se acepta y se declara (R-07) |
| Proyectos existentes | Quedan sin propietario y los sigue gestionando el admin global, que puede asignar uno | Migración aditiva; análisis §3.2 |
| Tokens | **Opacos `mpo_…`, sin JWT y sin refresh, con validez fija de 90 días, 6 meses o 1 año** (usuario). Al caducar, el cliente recibe 401 y **reconecta** (usuario). **(propuesta)** 6 meses = 180 días y 1 año = 365 días | Decisión del usuario; análisis §10.1 |
| Dónde viven los tokens | **Se reutiliza `memory.api_keys`** con columnas aditivas: `kind` (`legacy`, `oauth`, `ci`, `service`), `client_id`, `resource`. Mismo resolvedor (`_require`), mismos límites y misma auditoría. Un usuario deshabilitado o sin un proyecto pierde a la vez sesiones, tokens y claves | Análisis §2.3 y §10; `docs/architecture.md:127-133` |
| Recurso ligado | **Token ligado al recurso** (RFC 8707) (usuario). `memory-api` solo acepta un token `oauth` cuyo `resource` sea el de esta instancia: `MEMORY_PUBLIC_URL` + `/mcp` o `MEMORY_PUBLIC_URL`. Otro recurso: 401 | Decisión del usuario; especificación MCP, «Token Handling» |
| `kairos-mcp` | Sigue sin estado y reenvía el Bearer a `/v1`. Ese salto es interno al mismo recurso Kairos y no es *token passthrough*; se documenta. Nunca reenvía un token que no haya emitido Kairos (los de Google no salen de `memory-api`) | Análisis §2.3; especificación MCP, «Token Handling» |
| Consentimiento | **Pide lo mínimo** (usuario): preselecciona el nivel que pidió el cliente (`scope`; `read` si no lo indica), ningún proyecto y 90 días. El usuario elige proyectos, nivel y validez. Solo ofrece proyectos donde el usuario ya tiene todos los permisos del nivel. **(propuesta)** Un token nunca lleva `admin` | Decisión del usuario; análisis §2.3 |
| Ámbitos OAuth | **(propuesta)** `scopes_supported` = `read` y `write`. `read` → Lectura; `write` → Escritura; los dos → Lectura y escritura | Una correspondencia 1:1 con los niveles de acceso |
| Registro de clientes | **CIMD (recomendado) y DCR (RFC 7591)** (usuario). Solo clientes públicos (`token_endpoint_auth_method: none`). `redirect_uri` en loopback (`127.0.0.1`, `[::1]`, `localhost`, cualquier puerto, RFC 8252) o en una lista permitida. Registro DCR limitado por IP. Cliente propio preregistrado: solo `kairos-mem` (antes `kairos-cli`; loopback y dispositivo). custom-agents 5.0.0 no es cliente OAuth: usa `kairos-mem` (T-04, 2026-12-16) | Decisión del usuario. La revisión 2026-07-28 declara DCR obsoleto pero lo mantiene al menos 12 meses; Claude Code, Codex y OpenCode lo usan hoy |
| CIMD y salida de red | **(propuesta)** CIMD solo descarga documentos de hosts de `MEMORY_OAUTH_CIMD_HOSTS`, a través de la salida controlada, sin redirecciones, con tope de tamaño y de tiempo y sin direcciones privadas. Con la lista vacía, los metadatos anuncian `client_id_metadata_document_supported: false` y los clientes usan DCR | CIMD obliga a descargar URL de terceros: riesgo SSRF y salida de red (R-03). Ver P-21 |
| Flujo de autorización | Authorization Code con **PKCE S256 obligatorio** (`plain` se rechaza). Código de un solo uso, 60 s, ligado a cliente, `redirect_uri`, recurso y desafío PKCE. Respuesta con `iss` (RFC 9207) y `authorization_response_iss_parameter_supported: true` | Especificación MCP, revisión 2026-07-28 |
| Flujo de dispositivo | **RFC 8628, además de la redirección a loopback** (usuario), para SSH, devcontainers y WSL. `/oauth/device_authorization` → código de usuario `XXXX-XXXX` y URL del portal. El usuario entra con Google, escribe el código y ve el mismo consentimiento. **(propuesta)** 10 min de vida, intervalo 5 s, `slow_down` si sondea antes | Decisión del usuario; análisis §10.1 |
| Metadatos | `/.well-known/oauth-protected-resource/mcp` y `/.well-known/oauth-protected-resource` (RFC 9728). `/.well-known/oauth-authorization-server` (RFC 8414). `kairos-mcp` y `memory-api` responden 401 con `WWW-Authenticate: Bearer resource_metadata="…"` | Decisión del usuario; especificación MCP |
| Revocación por protocolo | **(propuesta)** `/oauth/revoke` (RFC 7009) para que un cliente cierre su token al desconectarse | Pequeño y estándar |
| Clientes MCP interactivos | `claude mcp add --transport http kairos <url>/mcp`, `codex mcp login`, `opencode mcp auth`: **sin cabecera** (usuario) | Decisión del usuario |
| Procesos sin cabeza de custom-agents | Token obtenido en `/setup` con loopback y PKCE **o con el flujo de dispositivo** (usuario). Dos tokens por usuario: el del MCP de los agentes y el de `/setup`, que pide lectura y escritura solo si hay publicación o captura. La implementación en el plugin es de custom-agents; Kairos ofrece los flujos y el contrato. **Actualizado (T-04, 2026-12-16):** con K8 ese token es el de `kairos-mem login` (`resource=<url>`); custom-agents 5.0.0 no hace OAuth y solo usa `kairos-mem status` y `kairos-mem call` | Decisión del usuario; análisis §10.1 |
| Token de CI | **Solo la CI usa un token emitido desde el portal** (usuario). Mismo tipo `mpo_`, `kind=ci`, con validez obligatoria entre las tres, revocable. **(propuesta)** `POST /v1/keys` pasa a emitir este token, solo con sesión; una clave o un token que intenta emitir otro recibe 403 | Decisión del usuario; el contrato conserva la ruta |
| Claves heredadas | Las `mp_` existentes siguen valiendo hasta que caduquen o se revoquen (análisis §10). No se emiten nuevas. **(propuesta)** El portal las marca «heredada» y el admin puede revocarlas en bloque con `memory-admin revoke-legacy-keys`. Ver P-22 | La migración no cambia datos; las heredadas sin caducidad no caducarían nunca |
| Rotación | **(propuesta)** `POST /v1/keys/{id}/rotate` rota tokens de CI y claves heredadas y emite un token de CI `mpo_` con la validez pedida (90 días por defecto). Un token `oauth` no se rota: se reconecta (409) | Coherente con «sin refresh» |
| Clave de la sonda | **(propuesta)** La clave de `probe-provision` se mantiene como credencial de servicio (`kind=service`), creada por la CLI y escrita en fichero. No es una clave copiada a mano | La sonda del despliegue no tiene navegador ni usuario |
| Aplicaciones conectadas | Sección del portal que lista los tokens del usuario (cliente, tipo, proyectos, nivel, creación, caducidad y último uso) y los revoca (usuario). El admin global ve los de todos | Decisión del usuario; análisis §10 |
| `/v1/auth/me` | Añade de forma aditiva `key.project_ids` y `key.scopes` (K0). **(propuesta)** También `key.kind` y `key.client_name`. `key.expires_at` vale también para los tokens OAuth (usuario) | Decisión del usuario; informe de Social Scheduler |
| Capacidades | Acciones nuevas en el vocabulario cerrado: `invites.manage`, `apps.manage` y `tokens.ci`. `projects.create` se publica para cualquier usuario con sesión. `account.password` deja de publicarse; «Mi cuenta» se abre con `account.sessions` | `models.py:122`; `docs/architecture.md:145-147` |
| Funcionalidad de custom-agents | **Redacción, cola, curación, journal y `/doctor` se quedan en el plugin. No hay `diagnose` en Kairos** (usuario). Kairos conserva su redacción en el servidor y la idempotencia por `event_id` | Decisión del usuario; análisis §9.2 |
| Salida hacia Google | **(propuesta, a confirmar en `design.md`)** Un proxy de salida con lista permitida (`accounts.google.com`, `oauth2.googleapis.com`, `www.googleapis.com` y los hosts de CIMD). `memory-api` solo habla con Google a través de él. Es una **desviación declarada** de la guarda de red (CA-33 de access-control); cerrar la salida general de `memory-api` sigue siendo de la Iniciativa 5 | `docs/operations.md:57`; análisis §2.4 |
| Esquema | **(propuesta)** Una sola versión nueva, la **16**, aditiva y definida entera en el primer hito que toca el esquema: `actor_identities`, `pending_links`, `invitations`, `oauth_clients`, `oauth_codes`, `oauth_device_codes`, columnas de `api_keys` y `projects.owner_actor_id`. Ningún hito posterior la reabre | Aprendizaje de access-control (R-13: versión 13 entera en el hito A) |
| Forma de entregar | **«De la forma más limpia posible»** (usuario): una sola tabla de credenciales, un solo resolvedor, un solo consentimiento para todos los flujos y ninguna ruta privada del portal | Decisión del usuario |
| Versión | **(propuesta)** **0.5.0**: retirar las contraseñas rompe el acceso de quien no tenga Google vinculado. Los nombres antiguos de parámetros se retiran en una versión posterior. Ver P-23 | 0.5.0 estaba reservada para retirar el MCP interno (access-control, P-10) |

### K0 · Informe de Social Scheduler

| Punto | Elección | Motivo |
|---|---|---|
| Cloudflare | La guía de despliegue documenta la regla que apaga Browser Integrity Check para `/mcp`, `/.well-known/` y `/oauth/`. **(propuesta)** `memory-admin` o la sonda avisa si una respuesta de `/mcp` trae el JSON de error 1xxx de Cloudflare | Informe P1; análisis §6 |
| Alias de parámetros | Se aceptan los nombres unificados `project_id`/`project_ids`, `q` e `include_closed` como **alias aditivos**, y los antiguos se anuncian obsoletos. Los dos con valores distintos dan el error de argumentos inválidos actual. **(propuesta)** Para los parámetros que hoy son obligatorios (`project`, `projectId`, `query`) hace falta una regla nueva del test de contrato; ver P-20 | Informe P2. `test_contract_additive.py:45-63` exige que `required` no cambie |
| `structuredContent` | **(propuesta)** Las 22 herramientas que hoy devuelven `{"result": texto}` devuelven además el objeto: los campos del JSON se añaden como propiedades opcionales del `outputSchema`, y `result` se conserva (obsoleto) | Su `outputSchema` declara `result` obligatorio; quitarlo rompe el contrato |
| Extracción de hechos | El portal muestra el estado real (`MEMORY_EXTRACT_ENABLED`), avisa si la casilla del proyecto no tiene efecto y ofrece **reprocesar** los eventos guardados: reencola los trabajos en `extraction_disabled` del proyecto | Informe P2 |
| Abstención y confianza | `search` y `context` devuelven siempre `confidence` (campo opcional). Activar la abstención por defecto en el MCP solo si el banco de recuperación no pierde recall; se mide antes | Informe P2; análisis §6 |
| P3 del portal | Las seis mejoras de la interfaz (ver K0 en «Alcance»). **(propuesta)** El «asistente de clave de lectura» se sustituye por «Conectar un agente», con las órdenes de cada cliente sin clave. Las listas de trabajo se **archivan** (columna aditiva); no se borran | Informe P3; sin claves manuales |
| `/v1/auth/me` | `key.project_ids` y `key.scopes` aditivos | Informe; análisis §5 |

### K7 · Portal orientado a tareas

Petición del usuario (2026-12-16, a través del orquestador): «un Dashboard más útil, aparecen muchas memorias en diferentes partes del menú, más utilidad para un usuario, no tanto dato pintado». Fuente: análisis de utilidad del portal (2026-12-16, sobre `6d8590b`).

Hechos del portal de hoy:

| Hecho | Evidencia |
|---|---|
| 12 entradas planas en el menú, sin página de inicio; la vista por defecto es Memoria | `web/src/memory-portal.ts:7-21,34,144-148` |
| Las memorias vigentes aparecen en 8 sitios. Observaciones hace **la misma consulta** que Memoria y Reglas es un filtro de ella | `app.py:721,739`; `portal_store.py:83-88` |
| Las listas se paginan con `ORDER BY id` sobre UUID aleatorios: la primera página es una muestra al azar, y el cliente ordena solo lo cargado | `store_documents.py:244,250,255`; `portal_store.py:51,68,78,88`; `memory-portal.ts:501-506` |
| Los filtros de estado de Operaciones se aplican solo a las páginas cargadas | `memory-portal.ts:438-448` |
| Actividad muestra «Entrega {UUID}» sin título ni enlace; los contadores de Buscar no llevan a nada | `memory-portal.ts:204-213,534-540` |
| No hay vista de Documentos, aunque `GET /v1/projects/{id}/manifest` existe | `docs/contracts/memory-platform.openapi.json` |

| Punto | Elección | Motivo |
|---|---|---|
| Principio | **Cada tipo de dato tiene una sola casa.** Las demás vistas enlazan a ella. Lo técnico va a Diagnóstico | Petición del usuario |
| Inicio | Página nueva y **vista por defecto**: búsqueda; avisos accionables (cada uno con su botón); pendiente de ti; lo ocurrido desde la última visita, 24 h o 7 días, por agente; trabajo del equipo en curso; accesos rápidos | Responde a «qué ha pasado», «qué necesita mi atención» y «qué está roto» en una pantalla |
| Menú | **De 12 entradas a 7**: Inicio · Buscar (absorbe Corpus como «Preguntar» y Mapa como «Ver como mapa») · Memoria (pestañas Memorias, Reglas y Documentos; absorbe Observaciones) · Trabajo (Equipo y Mías) · Sesiones (absorbe Actividad) · Proyecto (Captura, Compartir, Claves, Conectar agente) · Diagnóstico (solo admin global: Operaciones, Entregas, Eventos, Usuarios, Salud) | Una casa por dato |
| Multiusuario en el portal | **Proyecto › Compartir** (miembros, niveles, transferencia; invitaciones para el admin), **Proyecto › Claves** (tokens de CI y aplicaciones conectadas con acceso al proyecto), **Proyecto › Conectar agente** (órdenes sin clave, K0), **Mi cuenta** sin contraseña y con «Aplicaciones conectadas» del usuario. Invitaciones del admin en Diagnóstico › Usuarios | Integra K1, K3 y K5 en el menú nuevo |
| Ficha de memoria | **Una sola ficha** con contenido, estado de validación, origen (agente, sesión enlazada, fecha), historial de versiones y las acciones **Validar**, **Corregir** (nueva versión) y **Retirar**. Sustituye a la vista Historia para el usuario | Una casa para el detalle |
| Validar | **(propuesta)** «Validar» crea la versión siguiente por el camino actual de eventos, sin la ruta A7 | El orquestador no incluye A7; evita una ruta nueva |
| Ruido | Fuera los contadores de Buscar, «＋ Nueva memoria» y «Publicar» de las vistas que no son Memoria ni Inicio; la barra de actividad en vivo pasa a un indicador; versión, hash y SHA solo en el detalle | Datos sin acción |
| API | **Solo aditiva**: A1 `overview?since=`; A2 `order=recent` y `since=` en los listados, con índices; A3 filtros `validation_status` y `state` en el servidor; A4 aviso de claves que caducan o no se usan; A5 resumen de sesión; A6 versiones de una memoria; A8 miembros e invitaciones (las mismas rutas de K1 y K3); A9 salud de la cola. El valor por defecto de cada listado no cambia | El contrato solo crece |
| Contrato | Los endpoints `observations`, `rules`, `activity-log` y `history` **se conservan** sin cambios: los usan el MCP y los agentes. Solo cambia el portal | Restricción del orquestador; CLAUDE.md |
| Índices | **(propuesta, a confirmar en `design.md`)** Índices de `(project_id, created_at, id)` dentro de la versión 16, medidos antes sobre una tabla grande. `admin migrate` es transaccional y no admite `CREATE INDEX CONCURRENTLY` (`docs/operations.md`, «Imagen PostgreSQL») | Coste de migración (R-11) |
| Manual | Se reescriben sus secciones afectadas (`docs/manual.md:32-49,73-81,116-127`) | Lo que hoy explica Observaciones y los contadores deja de existir |

## Configuración / parámetros

| Parámetro | Clave / mecanismo | Default hoy | Valor objetivo |
|---|---|---|---|
| URL pública | `MEMORY_PUBLIC_URL` (nuevo) | — | Obligatoria. Fija emisor, `redirect_uri` de Google y recurso |
| Cliente de Google | `MEMORY_OIDC_GOOGLE_CLIENT_ID` y `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE` (nuevos; secreto en fichero) | — | Obligatorios. Sin ellos, `memory-api` no arranca (`oidc_not_configured`) |
| Dominios permitidos | `MEMORY_OIDC_ALLOWED_DOMAINS` (nuevo) | — | Vacío: sin restricción (propuesta, P-19) |
| Proyectos por usuario | `MEMORY_PROJECTS_PER_USER` (nuevo) | Solo el admin crea | **10** (propuesta) |
| Vida de una invitación o vínculo | `MEMORY_INVITE_TTL` (nuevo) | — | **72 h** |
| Vida del código de autorización | constante | — | **60 s** |
| Flujo de dispositivo | constantes | — | **600 s** de vida, intervalo **5 s** (propuesta) |
| Validez de un token | elección en el consentimiento | caducidad opcional y libre | **90, 180 o 365 días**; por defecto 90 |
| `redirect_uri` no loopback | `MEMORY_OAUTH_REDIRECT_HOSTS` (nuevo) | — | Vacío: solo loopback (propuesta) |
| Hosts de CIMD | `MEMORY_OAUTH_CIMD_HOSTS` (nuevo) | — | Vacío: CIMD desactivado (propuesta, P-21) |
| Registro DCR | `MEMORY_OAUTH_DCR` y límite por IP (nuevos) | — | Activado; 30 registros por hora e IP (T-54) |
| Salida controlada | `MEMORY_EGRESS_PROXY` (nuevo) | — | Proxy con lista permitida (propuesta, D-01) |
| Aviso de caducidad del cliente | `/doctor` de custom-agents y `kairos doctor` | 14 días | **14 días** (análisis §10) |

## Arquitectura y componentes

- **Servidor (`server/memory_platform/`)** — reutiliza: `auth.py` (Bearer y sesión; ahora comprueba `kind` y `resource`), `store_auth.py` (resolvedor, `_delegate`, `_capabilities`, alta de credenciales), `store_access.py` (revocación, rotación, `_access_changed`), `limits.py`, `admin.py`, `config.py`. **Nuevo**: un módulo OIDC para Google (descubrimiento, JWKS en caché, validación del `id_token`), un módulo de servidor de autorización (metadatos, registro, autorización, token, dispositivo, revocación), invitaciones y vínculos pendientes, propietarios y miembros. `schema.sql`: versión 16, aditiva.
- **`kairos-mcp` (`mcp/kairos_mcp/`)**: `WWW-Authenticate` en los 401; alias de parámetros; `structuredContent` con el objeto. Sigue sin credenciales propias.
- **Portal (`web/src/`)**: login con Google; página de consentimiento; página de código de dispositivo; «Aplicaciones conectadas»; invitaciones (admin); proyectos propios, miembros y transferencia; «Mi cuenta» sin contraseña y con identidades vinculadas (solo lectura); estado y reproceso de la extracción; mejoras P3; y la reorganización de K7 (Inicio, menú de 7 entradas, ficha de memoria única, Proyecto y Diagnóstico). Cada acción usa una ruta de `/v1` documentada.
- **Proxy web (`web/nginx.conf`)**: enruta `/.well-known/oauth-*` y `/oauth/` a `memory-api`.
- **Cliente (`client/`)**: **(propuesta, P-24)** `kairos login` obtiene un token con loopback y PKCE o con el flujo de dispositivo y lo guarda donde hoy va la clave, con las mismas comprobaciones de permisos. `kairos doctor` avisa 14 días antes de que caduque.
- **Despliegue**: `docker-compose.yml` (proxy de salida, variables nuevas), `scripts/deploy-memory.py` (secreto de Google en el directorio de secretos), guarda de red de access-control (CA-33) actualizada.
- **Contratos**: `memory-platform.openapi.json` y `kairos-mcp.json` solo crecen. Nuevo documento de contrato de clientes OAuth para `kairos-mem`: flujos, ámbitos, `/v1/auth/me` y errores.
- **Docs**: `docs/architecture.md` (identidades, servidor de autorización, salto interno de `kairos-mcp`), `docs/identity.md` (alta por invitación, compartir, recuperación por CLI), `docs/operations.md` y `docs/configuration.md` (Google, URL pública, Cloudflare, salida), `CHANGELOG*.md`.

## Flujo (paso a paso)

1. **Arranque de una instancia**: el operador configura `MEMORY_PUBLIC_URL` y el cliente de Google → `memory-admin bootstrap --google-email E` → el admin entra con Google y consume su vínculo pendiente.
2. **Invitar**: el admin crea una invitación en el portal (correo opcional, acceso opcional a sus proyectos) → copia el enlace y lo envía por su cuenta → la persona abre el enlace, entra con Google → se crean su usuario, su identidad y su proyecto personal → la invitación queda usada.
3. **Login web**: botón «Entrar con Google» → Google → callback con `state`, `nonce` y PKCE → `(issuer, subject)` vinculado y usuario activo → sesión local.
4. **Proyecto propio y compartir**: el usuario crea un proyecto (cuota) → busca a otra persona por correo exacto → elige nivel → esa persona lo ve en su lista.
5. **Cliente MCP interactivo**: `claude mcp add … /mcp` → primera llamada: 401 con `resource_metadata` → el cliente lee los metadatos, se registra (CIMD o DCR) → abre el navegador en `/oauth/authorize` con PKCE y `resource` → login con Google si no hay sesión → consentimiento (proyectos, nivel, validez) → código → token `mpo_` → llamadas a `/mcp`.
6. **Proceso sin cabeza**: `kairos-mem login` (custom-agents no hace OAuth: usa el de `kairos-mem`) → loopback con PKCE; o, sin navegador local, dispositivo: muestra URL y código → el usuario lo aprueba desde cualquier navegador → el proceso sondea `/oauth/token` y guarda el token fuera del repo.
7. **CI**: el usuario emite un token de CI en el portal (proyectos, nivel, validez) → lo pega como secreto del runner.
8. **Caducidad o revocación**: el token deja de valer → 401 con `WWW-Authenticate` → el cliente reconecta desde el navegador. `/doctor` avisa 14 días antes.
9. **Recuperación**: el operador ejecuta `memory-admin link-identity` o `set-admin` en el servidor → la persona entra con la cuenta de Google indicada.

## Alcance

- **Dentro (esta iniciativa):**
  - **K0 · Informe de Social Scheduler (sección «Equipo de Kairos»)**:
    - documentar Cloudflare (`/mcp`, `/.well-known/`, `/oauth/`);
    - alias aditivos de parámetros MCP;
    - `structuredContent` siempre con el objeto;
    - estado real y reproceso de la extracción de hechos;
    - `confidence` y abstención medida en la búsqueda;
    - los seis P3 del portal: sesiones con iniciativa, título y fecha; casilla de contenido completo solo cuando aplica; «Conectar un agente»; importar reglas desde Markdown; autoría con nombre de credencial y dueño; archivar listas;
    - `key.project_ids` y `key.scopes` aditivos en `/v1/auth/me`.
  - **K1 · Proyectos propios y compartir**: propietario, creación con cuota, miembros con tres niveles, transferencia, búsqueda exacta, capacidades nuevas.
  - **K2 · Identidad con Google**: OIDC en el portal, `actor_identities`, retirada de todo uso de contraseñas, «Mi cuenta» sin contraseña.
  - **K3 · Invitaciones y recuperación**: invitaciones del admin, proyecto personal, vínculos pendientes y comandos de `memory-admin`.
  - **K4 · Servidor de autorización OAuth 2.1**: metadatos RFC 9728 y RFC 8414; CIMD y DCR; clientes propios; Authorization Code con PKCE S256 y `iss`; consentimiento; tokens `mpo_` ligados al recurso; `WWW-Authenticate` en `kairos-mcp` y `memory-api`; revocación RFC 7009.
  - **K5 · Dispositivo, CI y aplicaciones conectadas**: RFC 8628; token de CI; «Aplicaciones conectadas»; claves heredadas; rotación; `kairos login` en el cliente (si P-24 se confirma).
  - **K7 · Portal orientado a tareas**: Inicio por defecto; menú de 7 entradas con una casa por dato; ficha de memoria única; integración de Compartir, invitaciones, Aplicaciones conectadas y Mi cuenta sin contraseña; API aditiva A1, A2, A3, A4, A5, A6, A8 y A9; manual reescrito en sus secciones afectadas.
  - **K6 · Despliegue, ensayo y revisión**: salida controlada y su guarda, URL pública, guía de Cloudflare, ensayo aislado de extremo a extremo con Claude Code, Codex y OpenCode, revisión de seguridad.
- **Fuera:**
  - **Centralizar en Kairos la funcionalidad de custom-agents**: redacción en el cliente, cola, curación, journal e hitos, `/doctor` (usuario). **No hay `diagnose`**, ni clasificación de hitos en el servidor, ni vista de candidatos (análisis §9.2).
  - La implementación en el plugin custom-agents (`/setup`, `mcp-client.py`, `/doctor`): es de su repositorio. Aquí solo se publica el contrato que usará.
  - Refresh tokens, JWT, introspección (RFC 7662) y *token exchange*.
  - Contraseñas de cualquier tipo, incluida la de emergencia; segundo factor propio; envío de correo (SMTP).
  - Otros proveedores de identidad (GitHub, Microsoft) y SSO empresarial. Quedan posibles con la misma tabla `actor_identities`.
  - Invitaciones creadas por usuarios que no son admin; autorregistro.
  - Nivel de acceso con `admin` en tokens o al compartir; roles o grupos.
  - Borrar usuarios, proyectos o credenciales; quitar columnas o tablas (`password_hash`, `login_attempts`).
  - Paso a 403 `insufficient_scope` con autorización incremental (*step-up*) en el MCP: los errores de permiso siguen siendo errores de herramienta.
  - Categoría `DECISION` de los hitos: el plugin usa `learning` y etiquetas (análisis §6).
  - Retirar los nombres antiguos de parámetros y el MCP interno: versión posterior.
  - Cerrar la salida general de `memory-api`, HTTPS público, despliegue real y corte al VPS (Iniciativa 5, con autorización expresa).
  - Publicar en registros externos sin el usuario.
  - Portal: la ruta A7 de validación en un clic, retirar los endpoints `observations`, `rules`, `activity-log` y `history`, y un rediseño visual (colores, tipografía) más allá de la reorganización.
  - Compresión de observaciones en el cliente con el agente del usuario (paridad con claude-mem): queda para `kairos-mem` 1.x, opcional y nunca por defecto. Para entonces el servidor necesitará un campo de origen del resumen (p. ej. `summary_source: client_llm|heuristic`) y no volver a extraer un resumen que ya viene del cliente.

## Manejo de errores

| Caso | Comportamiento |
|---|---|
| `POST /v1/auth/login`, `POST /v1/auth/password` | 410 `password_auth_removed`; no se consulta ninguna contraseña |
| `POST /v1/users` | 410 `use_invitation` |
| `admin set-password` | Sale con error `password_auth_removed`; la base no cambia |
| Callback de Google con `state` o `nonce` que no coincide, firma inválida, `aud` o `iss` ajeno, `exp` vencido | Sin sesión; página de error genérica; cuenta como fallo de login de la IP |
| `email_verified=false` | Sin sesión ni vínculo; mensaje «Google no ha verificado este correo» |
| Sujeto de Google desconocido, sin invitación ni vínculo pendiente | Sin sesión y sin crear nada; «No tienes acceso a este Kairos. Pide una invitación al administrador» |
| Usuario deshabilitado | Mismo mensaje que un sujeto desconocido |
| Dominio fuera de `MEMORY_OIDC_ALLOWED_DOMAINS` | Sin sesión; mismo mensaje genérico |
| Google no responde (timeout o 5xx) | Página «Google no responde, inténtalo más tarde»; 503 en la API; ninguna sesión a medias |
| Invitación usada, caducada o revocada | «Esta invitación ya no es válida»; no se crea nada |
| Invitación con correo y otro correo verificado en Google | «Esta invitación es para otra cuenta»; la invitación sigue sin usar |
| Cuenta de Google ya vinculada que abre una invitación | «Ya tienes cuenta»; la invitación sigue sin usar |
| Cuota de proyectos agotada | 409 `project_quota_exceeded` |
| Compartir un nivel que quien comparte no tiene | 403; nada cambia |
| Quitar al propietario de su proyecto | 409; nada cambia |
| Buscar un correo o usuario que no existe | 404 `user_not_found`, con el mismo cuerpo y tiempo que cualquier otro inexistente |
| Quitar la última identidad o el rol del último admin activo | 409; nada cambia |
| Petición a `/mcp` o `/v1` sin Bearer o con un token inválido, caducado o revocado | 401 con `WWW-Authenticate: Bearer resource_metadata="<url>"` (y `error="invalid_token"` si llegó un token) |
| Token `oauth` de otro recurso | 401 `invalid_token`, sin distinguirlo de un token inválido |
| `/oauth/authorize` sin PKCE, con `plain`, con `redirect_uri` no registrada o sin `resource` | Si la `redirect_uri` es válida, redirección con `error=invalid_request` e `iss`; si no, página de error sin redirigir |
| Usuario que rechaza el consentimiento | Redirección con `error=access_denied` e `iss` |
| Código reutilizado | `invalid_grant`; el token emitido con ese código se revoca |
| Verificador PKCE incorrecto, código caducado o de otro cliente | `invalid_grant` |
| Dispositivo: sondeo antes de aprobar / demasiado rápido / caducado / rechazado | `authorization_pending` / `slow_down` / `expired_token` / `access_denied` |
| Código de usuario del dispositivo incorrecto | Mensaje en el portal; tras 5 fallos en 15 min por sesión, 429 |
| Registro DCR con `redirect_uri` no permitida o cliente confidencial | 400 `invalid_redirect_uri` o `invalid_client_metadata` |
| Demasiados registros DCR desde una IP | 429 con `Retry-After` |
| Documento CIMD de un host no permitido, con redirección, demasiado grande, con `client_id` distinto de su URL o inaccesible | `invalid_client`; no se descarga nada fuera de la lista |
| Rotar un token `oauth` | 409; hay que reconectar |
| Clave o token que intenta emitir un token de CI | 403 |

## Criterios de aceptación

Todos se comprueban con fixtures aislados: PostgreSQL efímero del target `test`, un **proveedor OIDC simulado** con su propio JWKS en lugar de Google, servidores HTTP y proxy simulados, navegador de pruebas y un proyecto Compose con nombre distinto de `knowledge-graphs`. Nunca contra la base, los contenedores, los volúmenes ni las redes `knowledge-graphs-*`, ni contra Google real salvo en el ensayo manual de CA-55.

**K0 · Informe de Social Scheduler — visible para clientes**

- [ ] CA-01 — La guía de despliegue documenta la regla de Cloudflare (hostname, rutas `/mcp`, `/.well-known/` y `/oauth/`, Browser Integrity Check apagado) y el síntoma (403 con error 1010). La sonda o `memory-admin` reconoce una respuesta 403 con el JSON de error 1xxx de Cloudflare y la nombra como «bloqueado por el proxy», no como credencial rechazada (test con respuesta simulada).
- [ ] [GWT] CA-02 — Dada cada herramienta que hoy usa `project`, `projectId`, `query` o `includeClosed`, Cuando se llama con el nombre unificado (`project_id`, `q`, `include_closed`) y cuando se llama con el antiguo, Entonces las dos llamadas devuelven el mismo resultado. Con los dos nombres y valores distintos, devuelve el error de argumentos inválidos actual. La descripción de los antiguos dice «obsoleto». No debe cambiar el resultado de ninguna llamada que hoy funciona.
- [ ] CA-03 — `test_contract_additive.py` pasa para `kairos-mcp.json` y `memory-platform.openapi.json` con los alias, con la regla que fije P-20. Siguen existiendo las 34 herramientas, con el mismo nombre y orden.
- [ ] [GWT] CA-04 — Dadas las 22 herramientas cuyo `outputSchema` declara solo `result`, Cuando devuelven datos, Entonces `structuredContent` lleva los campos del objeto y además `result` con el texto actual. El `outputSchema` declara esos campos como opcionales. No debe desaparecer `result` en esta versión.
- [ ] CA-05 — `/v1/projects/{id}` (o la política de captura) expone el estado real de la extracción: activada en el servidor o no, trabajos pendientes y trabajos en `extraction_disabled`. El portal avisa cuando la casilla «Conservar hechos y relaciones» no tiene efecto porque `MEMORY_EXTRACT_ENABLED` está apagado (tests de servidor y portal).
- [ ] [GWT] CA-06 — Dado un proyecto con trabajos de extracción en `extraction_disabled` y la extracción ya encendida, Cuando un `admin` del proyecto pide reprocesar, Entonces esos trabajos vuelven a la cola y producen hechos. Pedirlo de nuevo no duplica trabajos. Sin la extracción encendida responde 409 y no cambia nada. No debe reprocesar trabajos de otro proyecto.
- [ ] CA-07 — `search` y `context` devuelven `confidence` en cada respuesta (campo opcional). El plan mide con el banco de recuperación el efecto de activar la abstención por defecto en el MCP **antes** de decidir y lo deja en el ledger. Si se activa, la consulta del informe («Pinterest permisos» sobre un fixture sin esa entrada) devuelve `abstained: true` o una `confidence` por debajo del umbral, y el recall del banco no baja.
- [ ] CA-08 — P3 del portal (se entregan dentro de la estructura de K7): (1) las sesiones y agentes muestran iniciativa, título y fecha además del UUID; (2) la casilla de revisión de contenido completo solo aparece con ese modo de captura; (3) «Conectar un agente» muestra las órdenes de Claude Code, Codex y OpenCode sin ninguna clave; (4) se importan reglas desde un Markdown, con vista previa antes de guardar; (5) «Última edición» muestra el nombre de la credencial y su dueño, nunca un UUID; (6) una lista de trabajo se archiva y deja de verse por defecto, sin borrar filas (tests de portal en los dos niveles de A-08 de access-control).
- [ ] [GWT] CA-09 — Dada una clave o un token con proyectos y permisos, Cuando llama a `/v1/auth/me`, Entonces `key` incluye `project_ids`, `scopes` y `expires_at` (también para un token OAuth), y nunca el token. Una sesión sigue sin `key`.

**K1 · Proyectos propios y compartir**

- [ ] [GWT] CA-10 — Dado un usuario sin `is_admin` con sesión, Cuando crea un proyecto, Entonces es su propietario, tiene `admin` en él, queda auditado `project.created` y `capabilities.actions` incluía `projects.create`. Al superar la cuota recibe 409 `project_quota_exceeded`. El proyecto personal no cuenta y el admin global no tiene cuota. Una clave o un token no crea proyectos (403).
- [ ] [GWT] CA-11 — Dado el propietario de un proyecto, Cuando comparte con otro usuario con Lectura, Escritura o Lectura y escritura, Entonces ese usuario recibe exactamente `read`, `write`+`publish`+`validate` o los cuatro, y lo ve en `/v1/projects`. Al quitarle el acceso, su sesión y sus tokens reciben 404 o 403 en ese proyecto en la petición siguiente. No debe recibir nunca `admin` por compartir.
- [ ] CA-12 — Quien comparte no concede más de lo que tiene (pasa por `_delegate`): un usuario sin `admin` en el proyecto recibe 403; quitar al propietario responde 409; transferir la propiedad cambia `owner_actor_id`, da `admin` al nuevo y queda auditado (tests).
- [ ] CA-13 — La búsqueda de con quién compartir solo acepta un correo o usuario exacto y devuelve como mucho uno. No existe ninguna ruta nueva que liste usuarios a quien no es admin global. Un inexistente responde 404 `user_not_found` con el mismo cuerpo (test).
- [ ] CA-14 — Los proyectos existentes quedan sin propietario y el admin global los sigue gestionando como hoy; el admin global asigna propietario (test con datos sembrados de 0.4.2).
- [ ] CA-15 — `capabilities` publica las acciones nuevas y, por proyecto, si el solicitante puede compartir. El portal muestra los controles a partir de ellas y el servidor rechaza la acción aunque se llame a mano. `test_capabilities.py` cubre la tabla de correspondencia. Además `capabilities.projects` (aditivo) publica, por proyecto, los permisos efectivos de la credencial (`read`/`write`/`publish`/`validate`), y el portal decide write, publish y validate por proyecto con él, no con la unión de `actor.scopes` (salda la deuda declarada en el cierre de access-control, G5 de T-86).

**K2 · Identidad con Google**

- [ ] [GWT] CA-16 — Dado un usuario con una identidad vinculada, Cuando entra con Google (proveedor simulado) y el callback trae `state`, `nonce` y verificador PKCE correctos, Entonces se abre una sesión local con cookie y CSRF como hoy, y se actualiza `last_login_at`. No debe guardarse el `id_token`, el código de Google ni ningún token de Google.
- [ ] CA-17 — El callback rechaza, sin abrir sesión: `state` ajeno o repetido, `nonce` distinto, firma con una clave fuera del JWKS, `iss` o `aud` ajenos, `exp` vencido, `email_verified=false` y un dominio fuera de la lista configurada. Cada caso tiene su test con el proveedor simulado. Cuenta como fallo de login de la IP si el callback gastó un `state` iniciado en ese navegador; un `state` desconocido, repetido, caducado o de otro navegador se rechaza sin contar, porque cualquier página puede provocarlo.
- [ ] CA-18 — Un sujeto de Google desconocido, sin invitación ni vínculo pendiente, no crea usuario, identidad ni proyecto. Recibe el mismo mensaje y el mismo código que un usuario deshabilitado (test).
- [ ] CA-19 — Ninguna ruta ni comando verifica una contraseña. `POST /v1/auth/login` y `POST /v1/auth/password` responden 410 `password_auth_removed`; `POST /v1/users`, 410 `use_invitation`; `admin set-password` sale con error sin cambiar la base. Un test recorre el paquete del servidor y falla si algo nuevo lee `password_hash` fuera de la migración (tests).
- [ ] CA-20 — `capabilities` deja de publicar `account.password`. «Mi cuenta» se abre con `account.sessions`, muestra las identidades vinculadas (correo, último acceso) y no tiene formulario de contraseña (tests de portal en los dos niveles).
- [ ] CA-21 — Con `MEMORY_PUBLIC_URL` o el cliente de Google sin configurar, `memory-api` no arranca y dice `oidc_not_configured`. El secreto de Google se lee de fichero, no aparece en logs ni en `docker compose config` y el despliegue lo coloca en el directorio de secretos (tests).

**K3 · Invitaciones y recuperación**

- [ ] [GWT] CA-22 — Dado el admin global con sesión, Cuando crea una invitación (sin correo o con correo, y con acceso opcional a sus proyectos), Entonces el portal muestra el enlace una sola vez, la base guarda solo su hash y queda auditado. Un usuario que no es admin global recibe 403 y no ve el control. No debe enviarse ningún correo.
- [ ] [GWT] CA-23 — Dada una invitación válida, Cuando alguien la abre y entra con Google, Entonces se crean el usuario (con el correo verificado como nombre), su identidad, su proyecto personal (propietario y `admin`) y los accesos que llevara la invitación. La invitación queda usada. Abrirla de nuevo no crea nada.
- [ ] CA-24 — Una invitación caducada, revocada o usada, o con un correo distinto del verificado, no crea nada y sigue sin usarse en el caso del correo distinto. Una cuenta de Google ya vinculada no consume la invitación. Dos aceptaciones simultáneas de la misma invitación crean como mucho un usuario (tests, uno de concurrencia).
- [ ] [GWT] CA-25 — Dado un usuario sin acceso a su cuenta de Google, Cuando el operador ejecuta `memory-admin link-identity --username U --email E` y la persona entra con Google con E verificado, Entonces la nueva identidad queda unida a U y el vínculo pendiente se consume. La salida del comando no contiene ningún secreto. Pasadas 72 h, el vínculo ya no sirve.
- [ ] CA-26 — `memory-admin set-admin --username U` y `--off`, `unlink-identity` y `list-identities` funcionan y quedan auditados. Quitar el rol o la última identidad del último admin activo responde con error y no cambia nada. `bootstrap --google-email` crea el admin con un vínculo pendiente (tests).
- [ ] CA-27 — Un test sigue la guía de identidad actualizada: arranque con `bootstrap`, invitación, aceptación, proyecto propio, compartir, recuperación por CLI y baja (deshabilitar). Tras la baja, la sesión y todos los tokens del usuario reciben 401.

**K4 · Servidor de autorización OAuth 2.1 — visible para clientes**

- [ ] [GWT] CA-28 — Dado `kairos-mcp` detrás del proxy web, Cuando recibe una petición sin Bearer o con un token inválido, Entonces responde 401 con `WWW-Authenticate: Bearer resource_metadata="<MEMORY_PUBLIC_URL>/.well-known/oauth-protected-resource/mcp"` y, si llegó un token, `error="invalid_token"`. `memory-api` hace lo mismo en `/v1`. El cuerpo del 401 no cambia.
- [ ] CA-29 — `/.well-known/oauth-protected-resource/mcp` y `/.well-known/oauth-protected-resource` devuelven `resource`, `authorization_servers` y `scopes_supported` (RFC 9728). `/.well-known/oauth-authorization-server` devuelve `issuer`, los endpoints, `code_challenge_methods_supported: ["S256"]`, `grant_types_supported` (código y dispositivo), `token_endpoint_auth_methods_supported: ["none"]`, `authorization_response_iss_parameter_supported: true`, `registration_endpoint` y `client_id_metadata_document_supported` según la configuración (RFC 8414). Todos los valores derivan de `MEMORY_PUBLIC_URL`, nunca de la cabecera `Host` (tests).
- [ ] CA-30 — DCR (RFC 7591) registra solo clientes públicos con `redirect_uri` en loopback (cualquier puerto) o en `MEMORY_OAUTH_REDIRECT_HOSTS`; rechaza lo demás con el error del RFC; limita los registros por IP con 429. Los clientes registrados que nunca obtienen un token se purgan con `prune-tables` (tests).
- [ ] CA-31 — CIMD: con un host en `MEMORY_OAUTH_CIMD_HOSTS`, un `client_id` HTTPS se resuelve descargando su documento a través de la salida controlada; se exige que `client_id` coincida con la URL, que sea JSON válido con `client_name` y `redirect_uris`, y que la `redirect_uri` pedida esté en él. Sin redirecciones, con tope de tamaño y tiempo, sin direcciones privadas ni loopback, y con caché que respeta las cabeceras HTTP. Un host fuera de la lista no se descarga nunca (tests con servidor simulado, incluido un intento de SSRF).
- [ ] [GWT] CA-32 — Dado un cliente registrado, Cuando inicia `/oauth/authorize` con PKCE S256, `state` y `resource`, el usuario entra con Google y aprueba el consentimiento, Entonces vuelve a la `redirect_uri` con `code`, `state` e `iss`; el intercambio en `/oauth/token` con el verificador correcto devuelve `access_token` `mpo_…`, `token_type: Bearer` y `expires_in` según la validez elegida, sin `refresh_token`.
- [ ] CA-33 — El código de autorización es de un solo uso y vale 60 s. Un segundo intercambio responde `invalid_grant` y revoca el token emitido. Un verificador incorrecto, otro cliente, otra `redirect_uri` u otro `resource` responden `invalid_grant`. `plain`, un desafío ausente o un `resource` ausente o ajeno se rechazan en la autorización (tests).
- [ ] [GWT] CA-34 — Dado el consentimiento, Cuando se abre, Entonces muestra el nombre del cliente y su `redirect_uri`, preselecciona el nivel pedido (Lectura si no pide nada), ningún proyecto y 90 días, y solo ofrece proyectos donde el usuario tiene todos los permisos del nivel. El token emitido lleva solo los proyectos y el nivel elegidos. No debe llevar nunca `admin` ni un proyecto que el usuario no puede ver.
- [ ] CA-35 — Un token `mpo_` se guarda con hash en `api_keys` con `kind=oauth`, `client_id`, `resource`, proyectos, permisos y `expires_at`. Pasa por el mismo resolvedor, los mismos límites (tasa, cuota y flujos) y la misma auditoría que una clave. Al caducar, revocarse, deshabilitar al usuario o quitarle un proyecto, la petición siguiente recibe 401 o 404/403 en `/v1`, en ambos `/mcp` y en un flujo abierto (tests).
- [ ] CA-36 — Un token `oauth` cuyo `resource` no es el de esta instancia recibe 401 `invalid_token` en `/v1` y en `/mcp`. `kairos-mcp` solo reenvía a `/v1` el Bearer de la petición y nunca otro token. Un test comprueba que ningún módulo envía a un host externo un token de Kairos o de Google.
- [ ] CA-37 — `/oauth/revoke` (RFC 7009) revoca un token del cliente que lo pide y responde 200 también ante un token desconocido. La petición siguiente con ese token recibe 401 (test).
- [ ] CA-38 — Las rutas `/oauth/*` que cambian estado con sesión exigen origen permitido y CSRF. La página de autorización no se puede incrustar en un marco (`frame-ancestors 'none'`). El `state` de Google y el de la autorización viven poco y son de un solo uso (tests).
- [ ] CA-39 — El resolvedor sigue siendo el único sitio que decide permisos: el test estático de CA-38 de access-control pasa con los módulos nuevos (OIDC, servidor de autorización, invitaciones, miembros), cada excepción nueva con su justificación.

**K5 · Dispositivo, CI y aplicaciones conectadas**

- [ ] [GWT] CA-40 — Dado un cliente propio sin navegador, Cuando pide `/oauth/device_authorization`, Entonces recibe `device_code`, `user_code` `XXXX-XXXX`, `verification_uri`, `verification_uri_complete`, `expires_in` 600 e `interval` 5. Cuando el usuario entra con Google, escribe el código y aprueba el mismo consentimiento de CA-34, el siguiente sondeo de `/oauth/token` devuelve el token. Antes de aprobar devuelve `authorization_pending`; sondear antes del intervalo, `slow_down`; tras 600 s, `expired_token`; si lo rechaza, `access_denied`. Cualquier otro cliente recibe 401 `invalid_client`.
- [ ] CA-41 — El `device_code` es de un solo uso: un segundo sondeo correcto tras la emisión revoca el token. Tras cinco códigos de usuario incorrectos en 15 min, el usuario, en todas sus sesiones, recibe 429. La página de aprobación avisa de que solo se apruebe un código que la propia persona ha iniciado y muestra el nombre del cliente (tests).
- [ ] [GWT] CA-42 — Dado un usuario con sesión en el portal, Cuando emite un token de CI con proyectos, nivel y validez de 90, 180 o 365 días, Entonces el token `mpo_` se muestra una sola vez, `kind=ci`, y caduca en la fecha indicada. Sin validez, o con otra, responde 422. Una clave o un token que llama a `POST /v1/keys` recibe 403.
- [ ] [GWT] CA-43 — Dado un usuario con tokens OAuth, de CI y claves heredadas, Cuando abre «Aplicaciones conectadas», Entonces ve cada uno con cliente, tipo, proyectos, nivel, creación, caducidad y último uso, y no ve los de otros. Al revocar uno, la petición siguiente con él recibe 401. El admin global ve y revoca los de todos. Pide confirmación antes de revocar.
- [ ] CA-44 — Las claves `mp_` emitidas antes de la migración siguen valiendo sin cambios hasta que caduquen o se revoquen, y el portal las marca «heredada». No se emite ninguna clave `mp_` nueva, salvo las de servicio. `memory-admin revoke-legacy-keys` las revoca y queda auditado (tests con datos de 0.4.2).
- [ ] CA-45 — Rotar un token de CI o una clave heredada emite un token de CI con la validez pedida (90 días por defecto) y conserva dueño, permisos, límites y cupo. Rotar un token `oauth`, uno de servicio o una clave con `admin` responde 409 (tests).
- [ ] CA-46 — La clave de la sonda (`probe-provision`) sigue funcionando como credencial de servicio y el despliegue `verify` pasa (test del despliegue con dobles).
- [ ] CA-47 — Si P-24 se confirma: `kairos login` obtiene un token con loopback y PKCE o, con `--device`, con el flujo de dispositivo; lo guarda donde hoy va la clave, con las comprobaciones de permisos del fichero de access-control; `kairos doctor` avisa 14 días antes de la caducidad y, ante un 401 con el token caducado, dice «token caducado: ejecuta `kairos login`». Ningún mensaje contiene el token (tests del cliente con servidor simulado y reloj controlado).
- [ ] CA-48 — Hay un contrato de clientes OAuth en `docs/contracts/` con: flujos (loopback, dispositivo), cliente propio `kairos-mem` (el único preregistrado; `client_id=custom-agents` no existe y se rechaza), ámbitos, `resource`, forma de `/v1/auth/me` y códigos de error. Un test comprueba que los ejemplos del contrato coinciden con las respuestas del servidor.

**K6 · Despliegue, ensayo y revisión**

- [ ] CA-49 — Un test sobre `docker compose config` comprueba que `memory-api` solo habla con Google y con los hosts de CIMD a través del proxy de salida, cuya lista permitida contiene exactamente los hosts declarados. La desviación de la guarda de red (CA-33 de access-control) se declara en `docs/operations.md` junto a la existente (`docs/operations.md:57`).
- [ ] CA-50 — `web/nginx.conf` enruta `/.well-known/oauth-protected-resource*`, `/.well-known/oauth-authorization-server` y `/oauth/` a `memory-api`, con `X-Forwarded-For` como el resto. Ninguna otra ruta de `/.well-known/` se expone (test).
- [ ] CA-51 — La migración de la versión 16 solo añade tablas, columnas e índices. `test_migrations_additive.py` pasa. Tras actualizar desde 0.4.2 con usuarios, sesiones, claves y proyectos sembrados, las claves y los proyectos siguen valiendo y los usuarios existentes pueden vincular Google con un vínculo pendiente.
- [ ] CA-52 — `memory-platform.openapi.json` y `kairos-mcp.json` solo crecen frente a su base; las 34 herramientas MCP se conservan; `CHANGELOG*.md` declara la retirada de las contraseñas, los alias obsoletos y el cambio de `POST /v1/keys`, con nota para custom-agents.
- [ ] CA-53 — Documentación: `docs/architecture.md` (identidades, servidor de autorización, salto interno de `kairos-mcp`), `docs/identity.md` (invitar, compartir, conectar clientes, CI, recuperación), `docs/configuration.md` y `docs/operations.md` (Google, URL pública, salida, Cloudflare) y una tabla de paridad portal ↔ `/v1` ↔ `memory-admin` comprobada por test.
- [ ] CA-54 — Pruebas de portal de K1 a K5 en los dos niveles de access-control (DOM de frontera en la CI y Chromium real en Docker local, fuera de la CI) para: login con Google (proveedor simulado), consentimiento, dispositivo, aplicaciones conectadas, invitaciones, proyectos y miembros.
- [ ] CA-55 — Ensayo aislado de extremo a extremo, en una instancia de prueba con cliente de Google de prueba y nunca contra el despliegue: Claude Code, Codex y OpenCode se registran **sin cabecera**, completan el flujo, llaman a `context` y, tras revocar el token en el portal, reciben 401 y reconectan. Un proceso sin cabeza obtiene su token por dispositivo. Versiones de cliente y resultado en el ledger. Si un cliente no completa el flujo, queda como hallazgo con su causa.
- [ ] CA-56 — Una revisión de seguridad hecha por un revisor distinto del implementador, sobre el diff completo y la superficie (OIDC, servidor de autorización, CIMD, invitaciones, tokens, recurso, salida de red), termina con **cero hallazgos altos abiertos**; cada hallazgo medio tiene decisión registrada en `review.md`. Cada fix de revisión se revisa como código nuevo.
- [ ] CA-57 — Al cerrar: migraciones solo aditivas; ninguna prueba contra recursos `knowledge-graphs-*` ni contra Google real fuera de CA-55; nada publicado en registros externos sin el usuario; suites de servidor, MCP, cliente y portal con 0 fallos y 0 omitidos.

**K7 · Portal orientado a tareas**

Los criterios de portal se prueban en los dos niveles de access-control (DOM de frontera en la CI y Chromium real en Docker local), con API de fixture.

- [ ] [GWT] CA-58 — Dado un usuario con sesión, Cuando abre el portal sin ruta, Entonces ve **Inicio**: la búsqueda, los avisos (solo si hay alguno), «Pendiente de ti», «Desde tu última visita» con selector 24 h / 7 d, el trabajo del equipo en curso y los accesos rápidos. La búsqueda lleva a Buscar con la consulta. Sin avisos, el bloque no aparece.
- [ ] [GWT] CA-59 — Dado un proyecto con trabajos fallidos, captura `off`, hechos desactivados, un token que caduca en menos de 7 días y otro sin uso en 45 días, Cuando se abre Inicio, Entonces cada aviso aparece con su botón (Revisar o Reintentar, Activar, Rotar, Revocar) y el botón lleva a la vista filtrada o ejecuta la acción con confirmación. No debe mostrarse a un usuario un aviso de un proyecto que no puede leer, ni Reintentar sin `write`.
- [ ] CA-60 — El menú tiene exactamente 7 entradas en este orden: Inicio, Buscar, Memoria, Trabajo, Sesiones, Proyecto y Diagnóstico. Diagnóstico solo aparece al admin global, y sus rutas responden 403 a los demás aunque se llamen a mano. Ninguna lista de memorias se repite en dos entradas: Observaciones, Reglas, Historia, Actividad, Corpus y Mapa ya no son entradas propias. Buscar tiene Buscar, Contexto, Preguntar y Ver como mapa; Memoria, Memorias, Reglas y Documentos.
- [ ] [GWT] CA-61 — Dada una memoria con tres versiones, Cuando se abre su ficha desde Memoria, Buscar, Sesiones o Inicio, Entonces es la misma ficha, con estado de validación, origen (agente, sesión enlazada, fecha), historial v3 · v2 · v1 y las acciones Validar, Corregir y Retirar según los permisos. Validar crea la versión siguiente validada sin pedir el formulario completo. No debe ofrecer acciones para las que el usuario no tiene permiso.
- [ ] [GWT] CA-62 — Dados 200 elementos creados en orden conocido con identificadores aleatorios, Cuando se pide `order=recent` (y `since=`) en `/v1/notes`, `/v1/sessions`, `/v1/jobs`, `/v1/activity-log` y `/v1/history`, Entonces la primera página trae los más recientes en orden y el cursor continúa sin repetir ni saltar. Sin `order` la respuesta es idéntica a la de hoy (A2).
- [ ] CA-63 — `GET …/overview?since=` (A1) devuelve, con permiso `read` y solo de proyectos visibles, trabajos por estado con el pendiente más antiguo, memorias y reglas por estado de validación, trabajo `needs_input` y `doing`, y lo ocurrido desde `since` por agente. Los números coinciden con los de los listados filtrados del mismo fixture (test).
- [ ] CA-64 — `validation_status=` en `/v1/notes` y `/v1/rules`, y `state=` en `/v1/jobs` (A3), filtran en el servidor: un fallo en la página 7 de la lista sin filtro aparece en la primera página filtrada (test).
- [ ] CA-65 — A4: el aviso de tokens que caducan o no se usan solo incluye credenciales que el solicitante puede ver (las suyas; todas para el admin global). A5: `GET /v1/sessions/{id}/summary` devuelve memorias, usos de herramienta agregados, tareas tocadas y documentos de esa sesión, y la ficha de sesión los muestra. A6: las versiones de una memoria respetan los permisos del proyecto. A9: la salud de la cola (profundidad, pendiente más antiguo, latido de los trabajadores) solo la ve el admin global (tests).
- [ ] [GWT] CA-66 — Dado el propietario de un proyecto, Cuando abre Proyecto › Compartir, Entonces comparte, cambia el nivel, quita y transfiere con el efecto de CA-11 y CA-12 (A8). En Proyecto › Claves ve los tokens de CI y las aplicaciones conectadas con acceso al proyecto, con el efecto de CA-42 y CA-43. El admin global crea y revoca invitaciones desde Diagnóstico › Usuarios con el efecto de CA-22. «Mi cuenta» muestra sesiones, identidades vinculadas y «Aplicaciones conectadas», sin contraseña.
- [ ] CA-67 — Los endpoints `observations`, `rules`, `activity-log` y `history` siguen en el OpenAPI con las mismas respuestas; las rutas nuevas y los parámetros nuevos son aditivos y opcionales; `test_contract_additive.py` pasa. Los índices nuevos están en la versión 16, su coste se mide antes sobre una tabla grande y se declara en `docs/operations.md`.
- [ ] CA-68 — `docs/manual.md` describe el menú nuevo, Inicio, la ficha de memoria, Proyecto y Diagnóstico; ya no menciona Observaciones como vista ni los contadores de Buscar. Un test comprueba que cada entrada del menú tiene su sección en el manual. La tabla de paridad de CA-53 incluye las acciones nuevas.
- [ ] CA-69 — El Mapa dibuja aristas estructurales sin LLM: memoria → entidad que menciona (sus `facts`), memoria → documento (`evidence_refs`), versión → versión anterior (`superseded_by`), memoria → sesión y memoria → iniciativa/artefacto (etiquetas `iniciativa:` y `artefacto:`). Una memoria con alguna de esas relaciones nunca aparece como nodo aislado; un test por tipo de arista falla si se retira.
- [ ] CA-70 — Los hechos que envían los clientes usan una lista cerrada y versionada de predicados estructurales (acordada con custom-agents: `tiene_tarea`, `toca`, `pertenece_a`, `tiene_artefacto`, `se_apoya_en`, `afecta_a`), documentada en `docs/integration.md`; un predicado desconocido se acepta como texto libre (aditivo), pero solo los de la lista reciben estilo y filtro propios en el Mapa.
- [ ] CA-71 — El estado de proyección es visible: el portal (Proyecto y aviso en Inicio) y `GET /v1/auth/me` (`capabilities.features`, aditivo) indican si el proyecto proyecta hechos (`temporal_projection`) y si la extracción del servidor está activa, para que un cliente sepa que sus hechos se guardan pero no se dibujan.
- [ ] CA-72 — (K8) El cliente `client/` se extrae a un repositorio propio `kairos-mem`: plugin instalable en Claude Code, Codex y OpenCode (manifiestos de plugin), usable con o sin custom-agents; conserva instalador, hooks de captura, outbox, redacción con `redaction-cases.json`, `doctor` y añade el registro del MCP, `kairos-mem login` (PKCE loopback y dispositivo, CA-40 a CA-48) y skills de uso de memoria. El monorepo conserva una nota de traslado y las pruebas de contrato del servidor.
- [ ] CA-73 — (K8) Contrato entre plugins versionado: `kairos-mem token --resource <url>` (JSON `{token, expires_at}` o error tipado `not_logged_in`/`expired`/`resource_mismatch` con exit ≠ 0), `kairos-mem call <tool> --json` y `kairos-mem version --json` (`{version, contract}`); descubrimiento por `KAIROS_MEM_BIN`, PATH y `~/.kairos/install.json`. El formato del token es privado de `kairos-mem`. Además `kairos-mem status --json --root <dir>` → `{logged_in, resource, project_id, scopes, expires_at, capture}`, más, de forma aditiva, `kind`, `permissions` del proyecto enlazado, `features` (`server_extraction`, `fact_predicates`, `temporal_projection`) y `checked_at` (T-04, 2026-12-16): custom-agents no llama a `/v1/auth/me`; códigos de salida comunes: 0 ok, 2 `not_logged_in`, 3 `expired`, 4 `resource_mismatch`, 5 `transient`, 6 `insufficient_scope`, 7 `rejected`, 8 `uncertain`, 64 uso. custom-agents usa `status` y `call`, nunca `token` (acordado entre las sesiones kairos-mem y custom-agents).
- [ ] CA-74 — (K8) Un único dueño de la memoria de agente: custom-agents 5.0.0 no captura sesiones ni guarda journal propio (reparto del 2026-12-17); a Kairos solo envía, a través del proveedor de memoria, el canon curado, los hitos y las relaciones del ledger. Fixtures de contrato y `kairos-it.py` se generan en el repo de Kairos con su commit; `kairos-mem` las vendoriza con commit y hash y su CI corre `kairos-it` contra la imagen del servidor fijada por digest.
- [ ] CA-75 — (K8) `kairos-mem` se instala y funciona solo, sin custom-agents: su repo publica su propio marketplace (Claude Code y Codex) y paquete npm (OpenCode); login, registro del MCP, captura, cola, redacción, `doctor` y skills de uso de memoria no dependen de custom-agents. Prueba de aceptación: instalación limpia de solo `kairos-mem` en los tres clientes con login, captura y búsqueda funcionando. Con custom-agents presente, este solo añade lo suyo por la CLI de CA-73.
- [ ] CA-76 — (K7) El admin cambia la generación de texto después del alta sin deshacer el sellado: un panel «Generación de texto» en la configuración del portal muestra proveedor, modelo, extracción y respuestas, y si hay clave (nunca la clave), y pide el cambio; lo aplica un trabajo `reconfigure` con privilegios que reabre `provider` y `settings`, valida, escribe, vuelve a sellar con la marca `sealed` y reinicia `memory-api` y `memory-worker`. La API nunca escribe esos volúmenes. El operador hace lo mismo con `memory-admin` en el servidor. Sesión de admin, CSRF y auditoría sin la clave. Prueba de aceptación: en el paquete standalone, activar la extracción con un proveedor simulado tras el alta, comprobar que `sealed()` vuelve a ser verdadero y que una captura con `generate: true` crea su trabajo `extract`; un usuario no admin recibe 403.
- [ ] CA-77 — (K0) El servidor descarta `<private>…</private>` antes de guardar o indexar, como defensa en profundidad frente a clientes antiguos o de terceros: se aplica en `remember`, `observation_add`, `observation_record_event` y la ingesta de eventos (prompt, entrada y salida de herramientas, resumen), y una etiqueta sin cerrar descarta hasta el final del texto. Los casos `<private>` se añaden a `docs/contracts/redaction-cases.json` y el servidor y `kairos-mem` pasan el mismo corpus. Prueba de aceptación: un evento con un bloque `<private>` y otro sin cerrar se guarda sin ese texto, y una búsqueda de una frase de dentro no devuelve nada.
- [ ] CA-78 — (K8) `kairos-mem` es local primero, como claude-mem: sin cuenta guarda, busca e inyecta contexto con un almacén local en el disco del usuario (journal de sesiones, captura de turnos con `<private>`, reinyección al arrancar y búsqueda por área, ID o fichero), sin servidor. Con el login de Google (CA-47) sincroniza con Kairos: sube lo local por la cola con `event_id` idempotente y, desde otra máquina, busca también en el servidor. Sin servidor accesible, la cola guarda y reenvía. Prueba de aceptación: sin login, una sesión deja su entrada y la siguiente la recibe como contexto; tras el login, la misma entrada aparece en Kairos una sola vez y se encuentra desde una segunda máquina.
- [ ] CA-79 — (K8) Journal útil (informe de Social Scheduler, P1): `kairos-mem` no crea entradas para sesiones de subagentes, peticiones internas de la app ni sesiones de un turno sin cambios en el repo; el resumen nunca es el texto de un turno; un comando `depurar` limpia el journal existente; e importa una vez el journal de custom-agents (`docs/knowledge/journal/`). Nada se sincroniza con Kairos hasta pasar estos filtros.
- [ ] CA-80 — (K8) Curación de memoria en `kairos-mem`, distinta del canon: validar o corregir una observación (`validation_status`), promoverla a regla o flujo importante, deduplicar, sustituir lo obsoleto y olvidar, también desde el portal de Kairos. Detecta candidatas a lección (patrones repetidos en varias sesiones) y, si custom-agents está instalado, se las ofrece a `knowledge-curator`, que es el único que decide si entran en `docs/knowledge/approved/`. `kairos-mem` nunca escribe ni modifica el canon curado.
- [ ] CA-81 — (K8) Proveedor de memoria intercambiable: custom-agents 5.0.0 habla con «el proveedor de memoria» por un contrato versionado (guardar, buscar, contexto, estado y candidatas), que cumplen `kairos-mem` (nativo, CLI de CA-73) y claude-mem (adaptador del lado de custom-agents). Sin proveedor, custom-agents sigue funcionando con su ledger y su canon, sin memoria de sesión. La redacción de secretos y la cola existen en los dos plugins de forma deliberada (custom-agents las usa fuera de la memoria) y ambos pasan el mismo corpus `docs/contracts/redaction-cases.json`.

## Pruebas

- Suite del servidor en PostgreSQL aislado (target `test`), con reloj controlado para caducidades (tokens, códigos, dispositivo, invitaciones, vínculos).
- **Proveedor OIDC simulado** (servidor HTTP local con descubrimiento, JWKS y emisión de `id_token` firmados) para K2, K3 y K4. Casos negativos de CA-17 con claves y reclamaciones manipuladas.
- Cliente OAuth de pruebas que recorre CIMD, DCR, código con PKCE, dispositivo y revocación contra la API aislada (CA-28 a CA-41).
- Servidor HTTPS simulado para CIMD, incluidos redirección, tamaño excesivo, `client_id` distinto y direcciones privadas (CA-31).
- Suite de `kairos-mcp` con `/v1` simulado para `WWW-Authenticate`, alias y `structuredContent` (CA-02, CA-04, CA-28).
- Banco de recuperación para la abstención y `confidence` (CA-07), con la medición en el ledger antes de decidir.
- Portal en dos niveles (CA-54), como en access-control.
- `docker compose config` y dobles de `subprocess` para salida, nginx y despliegue (CA-46, CA-49, CA-50).
- Test estático del resolvedor con los módulos nuevos (CA-39) y test de que nada lee `password_hash` (CA-19).
- Ensayo manual aislado con los tres clientes reales y Google real (CA-55), registrado en el ledger.
- Los criterios [GWT] se traducen 1:1 a casos del plan de pruebas con el mismo ID.

## Preguntas abiertas

**Decididas por el usuario el 2026-12-16** (literal del encargo; no se discuten):

| ID | Pregunta | Decisión | Origen |
|---|---|---|---|
| P-01 | ¿Iniciativa nueva o mantenimiento? | **Iniciativa nueva tras cerrar access-control**, con spec, evaluación y plan | Usuario; análisis §8.5 y §10 |
| P-02 | ¿Cómo se entra? | **Solo con OAuth de Google, en la web y en el MCP.** Nadie tiene contraseña. `password_hash` se conserva sin uso | Usuario; análisis §8.2 |
| P-03 | ¿Cómo se recupera el acceso? | **Por la CLI `memory-admin`**: vincular otra cuenta de Google y dar admin. Sin contraseña de emergencia | Usuario |
| P-04 | ¿Quién invita? | **Solo el admin** | Usuario; análisis §8.1 |
| P-05 | ¿Hay API keys manuales? | **No.** Todo token sale del flujo OAuth con consentimiento: proyectos, permisos y validez de 90 días, 6 meses o 1 año. Al caducar se reconecta. Mismo modelo que social-scheduler | Usuario |
| P-06 | ¿Cómo se conectan los clientes MCP interactivos? | `mcp login`/`auth`, **sin cabecera** | Usuario |
| P-07 | ¿Y los procesos sin cabeza de custom-agents? | Token en `/setup` con loopback y PKCE **y también con el flujo de dispositivo (RFC 8628)** | Usuario; análisis §10.1 |
| P-08 | ¿Quién usa un token emitido en el portal? | **Solo la CI** | Usuario |
| P-09 | ¿Qué forma tiene el token? | **Opaco `mpo_…`, sin JWT ni refresh, validez fija.** `/v1/auth/me` → `key.expires_at` también para OAuth | Usuario; análisis §10.1 |
| P-10 | ¿El token está ligado a algo? | **Al recurso (`resource`, RFC 8707). El consentimiento pide lo mínimo** | Usuario |
| P-11 | ¿Qué ve el usuario de sus tokens? | **«Aplicaciones conectadas»: listar y revocar** | Usuario |
| P-12 | ¿Quién crea proyectos? | **Cualquier usuario, con cuota. Los proyectos tienen propietario** | Usuario |
| P-13 | ¿Cómo se comparte? | **Por proyecto: lectura, escritura o las dos, sin dar más de lo que tiene quien comparte** | Usuario |
| P-14 | ¿Cómo es la invitación? | **Enlace de un solo uso, sin correo, que crea la cuenta y su proyecto personal** | Usuario |
| P-15 | ¿Se centraliza en Kairos la funcionalidad cliente de custom-agents? | **No**: redacción, cola, curación, journal y `/doctor` se quedan en el plugin. **No hay `diagnose`** | Usuario; análisis §9.2 |
| P-16 | ¿Cómo se implementa? | **«De la forma más limpia posible»** | Usuario |
| P-17 | ¿Qué entra del informe de Social Scheduler? | **Toda la sección «Equipo de Kairos», como K0** | Usuario |
| P-18 | ¿Se acepta salida de red hacia Google? | **Sí, como desviación declarada de la guarda de red (CA-33 de access-control)** (lo implica P-02) | Encargo del orquestador; análisis §8.4 |

**Abiertas** (propuesta del analista; las confirma el usuario):

| ID | Pregunta | Propuesta | Por qué importa |
|---|---|---|---|
| P-19 | ¿Se restringe el login a un dominio de Google? | **No**: la invitación es la puerta; `MEMORY_OIDC_ALLOWED_DOMAINS` opcional y vacío | Decisión abierta 3 del análisis, sin respuesta |
| P-20 | Los alias de parámetros que hoy son obligatorios (`project`, `projectId`, `query`) no caben en la regla actual del contrato, que exige `required` idéntico. ¿Cómo se resuelve? | **Ampliar la regla de `test_contract_additive.py`**: un nombre puede salir de `required` solo si el esquema pasa a exigir «uno de los dos» (`anyOf` con el antiguo o el nuevo). Ninguna llamada de hoy deja de valer. Alternativa: alias solo en los parámetros opcionales | Toca la regla que protege el contrato MCP (CLAUDE.md) |
| P-21 | ¿Se activa CIMD y con qué hosts? | **Implementado y apagado por defecto** (lista vacía). Se activa por host tras verificar en CA-55 qué URL usa cada cliente | CIMD descarga URL de terceros: SSRF y salida de red; la especificación lo recomienda y los clientes usan DCR hoy |
| P-22 | ¿Qué pasa con las claves `mp_` heredadas sin caducidad? | **Siguen valiendo** hasta que se revoquen; el portal las marca y `memory-admin revoke-legacy-keys` las retira. Sin fecha automática | Sin fecha, una clave heredada no caduca nunca, contra el espíritu de P-05 |
| P-23 | ¿Qué versión sale? | **0.5.0** (retirar contraseñas rompe el acceso sin Google). Los nombres antiguos de parámetros y el MCP interno se retiran después | 0.5.0 estaba reservada para retirar el MCP interno |
| P-24 | ¿Entra el cliente propio de Kairos (`client/`, `kairos login`)? | **Sí**: sin él, el cliente de Kairos seguiría necesitando una clave copiada a mano | P-05 dice «todo token sale del flujo OAuth»; el encargo solo nombra custom-agents |
| P-25 | ¿Instalaciones sin Internet o solo locales? | **Siguen funcionando los tokens ya emitidos, pero el portal y los flujos nuevos necesitan llegar a Google**; se documenta como requisito | El repo publica un paquete para instalaciones Docker sin conexión (`6dbb2c1`) |

### Entrada para `design.md`

| ID | Punto | Default provisional | Criterio |
|---|---|---|---|
| D-01 | Forma de la salida controlada | Proxy de salida con lista permitida; `memory-api` lo usa solo para Google y CIMD | CA-49 |
| D-02 | Quién sirve los metadatos y `/oauth/authorize` | `memory-api` sirve metadatos y endpoints; `/oauth/authorize` comprueba la sesión y redirige a una vista del portal que llama a `/v1` | CA-29, CA-32 |
| D-03 | Dónde viven `state`, `nonce` y PKCE de Google | Tabla de un solo uso dentro de la versión 16, o cookie firmada de vida corta | CA-16, CA-17 |
| D-04 | Lista cerrada de la versión 16 | Tablas y columnas de la fila «Esquema» | CA-51 |
| D-05 | Forma de `capabilities` para compartir | Mapa opcional por proyecto con los niveles que se pueden compartir | CA-15 |
| D-06 | Cómo se presentan los clientes propios preregistrados | Constantes del servidor con loopback y dispositivo | CA-40, CA-48 |
| D-07 | Forma de A1 (`overview`) e índices de A2 | `GET /v1/projects/{id}/overview?since=` o una ruta multiproyecto; índices `(project_id, created_at, id)` en la versión 16 | CA-62, CA-63, CA-67 |
| D-08 | Redirección de las rutas antiguas del portal | Cada vista retirada redirige a su casa nueva (por ejemplo, Observaciones → Memoria) | CA-60, R-12 |

## Riesgos

| ID | Riesgo | Mitigación |
|---|---|---|
| R-01 | Kairos pasa a ser un servidor de autorización: un fallo afecta a todo el acceso | Revisión de seguridad propia (CA-56); bibliotecas probadas para JWKS y `id_token`; pruebas negativas exhaustivas (CA-17, CA-33) |
| R-02 | Quedarse fuera al retirar las contraseñas | `bootstrap --google-email` y `link-identity` antes del corte; guía de actualización; prueba de CA-51 con usuarios de 0.4.2 |
| R-03 | SSRF y salida abierta por CIMD | Lista de hosts, proxy de salida, sin redirecciones ni direcciones privadas; apagado por defecto (P-21) |
| R-04 | Un cliente MCP no completa el flujo (cambios en Codex u OpenCode desde el 2026-10-31) | Verificar al inicio de K4 con un prototipo; CA-55; DCR mantenido |
| R-05 | Phishing del flujo de dispositivo | Aviso en la página, nombre del cliente, vida de 10 min, límite de intentos (CA-41) |
| R-06 | Fricción por reconexión al caducar | Aviso a 14 días en `/doctor` y `kairos doctor`; validez de hasta 1 año |
| R-07 | La búsqueda exacta revela si existe un correo | Solo usuarios con sesión, coincidencia exacta, límite de tasa; se declara |
| R-08 | Dependencia de Google y de Internet | Se declara en P-25 y en la guía; las sesiones y tokens vigentes no dependen de Google |
| R-09 | El contrato MCP y la regla de `required` | P-20 antes de planificar K0 |
| R-11 | Los índices de A2 bloquean escrituras durante `admin migrate` en tablas grandes (no admite `CREATE INDEX CONCURRENTLY`) | Medir antes (CA-67); ventana declarada en `docs/operations.md` |
| R-12 | El rediseño del menú rompe pruebas de portal existentes y hábitos del usuario | Las rutas antiguas del portal redirigen a su casa nueva; pruebas de los dos niveles actualizadas a la vez |
| R-10 | Tamaño de la iniciativa (análisis: 18–25 días de IA en K0–K5) | Entrega por hitos; K0 y K1 no dependen de Google y pueden ir primero |

## Referencias

- `server/memory_platform/schema.sql:3-7` (actores, proyectos, permisos, claves, sesiones), `:304-328` (versión 15).
- `server/memory_platform/auth.py:31` (`KEY_EXPIRY_MAX`), `:88-120` (Bearer y sesión), `:124` (login).
- `server/memory_platform/store_auth.py:88-184` (resolvedor y `_capabilities`), `:214-225` (`create_project`), `:257` (`_delegate`), `:281` (`create_user`), `:349-384` (`create_key`).
- `server/memory_platform/store_access.py:62-346` (cambios de acceso, rotación).
- `server/memory_platform/models.py:118-141` (`Capabilities`, `KeyIdentity`, `Identity`), `:281` (`abstain`).
- `server/memory_platform/app.py:367-380` (`identity()`), `:421-438` (login y `/v1/auth/me`), `:469`, `:501`, `:608`, `:626`.
- `server/memory_platform/passwords.py:32`; `config.py:592-594,661,738-743`; `worker.py:111,337`; `admin.py:365-420`.
- `mcp/kairos_mcp/auth.py:3-5,60,76,93`; `mcp/kairos_mcp/errors.py:15-17`; `mcp/kairos_mcp/translate.py:162-174,198-212`.
- `web/nginx.conf:32-81`; `web/src/` (`memory-portal.ts`, `account-panel.ts`, `access-panel.ts`, `work-board.ts`, `memory-types.ts`).
- `docs/architecture.md:127-147`; `docs/operations.md:57`; `docker-compose.yml:179,354-367`.
- `docs/contracts/kairos-mcp.json` (34 herramientas; 22 con `outputSchema` de solo `result`); `server/memory_platform/tests/test_contract_additive.py:45-63`.
- `docs/roadmap/2026-11-19-access-control/spec.md` (P-01, P-03, CA-38, CA-33, A-08).
- Especificación de autorización de MCP, revisión 2026-07-28: <https://modelcontextprotocol.io/specification/draft/basic/authorization> y «Client Registration» (CIMD recomendado, DCR obsoleto pero mantenido, `client_id_metadata_document_supported`, RFC 9207).
- RFC 6750, 7009, 7591, 8252, 8414, 8628, 8707, 9207 y 9728; borrador OAuth 2.1.

## Decisiones del usuario (2026-12-16)

- Separación sin compatibilidad hacia atrás (2026-12-16): «vamos a hacerlo limpio y bien con una versión v5.0.0 [custom-agents] y v1.0.0 para kairos-mem». custom-agents 5.0.0 depende de kairos-mem 1.0.0 sin modo de respaldo con clave `mp_`; kairos-mem no conserva alias del cliente 0.4.x; el monorepo deja solo una nota de traslado.

- Repo `kairos-mem` (propuesta del usuario vía la sesión de custom-agents, 2026-12-16): plugin instalable con todo lo de la memoria de Kairos, incluido el OAuth de Google, con o sin custom-agents; se construye extrayendo `client/` (K8, CA-72 a CA-74). Crear el repositorio en GitHub requiere el OK explícito del usuario.

- Mapa con relaciones (2026-12-16, a raíz de «el mapa donde están las bolitas no hay relaciones»): aristas estructurales en Kairos (CA-69 a CA-71) y hechos deterministas enviados por custom-agents desde su ledger (iniciativa nueva del plugin, bloque F2), sin LLM.
- Reparto de la memoria (2026-12-17): «custom-agents no gestionara nada de memoria de agentes cloud ni local y que se encargara kairos-mem»; `kairos-mem` «trabaja la memoria en local como hace custom-agents ahora, y si se utiliza el login de google oauth sincronizarla con kairos»; custom-agents puede usar «kairos-mem o claude-mem». Resultado: journal, captura, reinyección, búsqueda, depuración del journal y curación de memoria pasan a `kairos-mem`; el canon curado (`docs/knowledge/approved/`), `knowledge-curator`, categorías, ledger, hitos y training se quedan en custom-agents. Referencia de producto: `kairos-mem` ≈ claude-mem y Kairos ≈ cmem.ai. CA-74 y CA-78 a CA-81.

Recibidas a través del orquestador, con prioridad sobre el análisis: P-01 a P-17 de «Preguntas abiertas», y la petición del portal de K7 («un Dashboard más útil, aparecen muchas memorias en diferentes partes del menú, más utilidad para un usuario, no tanto dato pintado»). **Aprobada el 2026-12-16 por decisión delegada del usuario** (`/goal`: «implementa todo incluyendo el análisis de oauth», «de la forma más limpia posible»): P-19 a P-25 quedan resueltas con la propuesta de su fila; el usuario puede cambiar cualquiera antes de implementar su bloque.

## Supuestos

- **Hecho técnico:** `password_hash` es `NOT NULL` y existe el marcador `'!service-account'` para cuentas sin login — `schema.sql:3`, `passwords.py:32`.
- **Hecho técnico:** el Bearer se resuelve por hash en `api_keys` sin tipo ni recurso — `auth.py:92`.
- **Hecho técnico:** ni `kairos-mcp` ni `memory-api` envían `WWW-Authenticate` — búsqueda sin coincidencias en `server/memory_platform/*.py`, `mcp/kairos_mcp/*.py` y `web/nginx.conf`.
- **Hecho técnico:** `memory-api` ya tiene salida por `webui`, declarada como desviación de la guarda de red (CA-33 de access-control) — `docs/operations.md:57`.
- **Hecho técnico:** la regla de contrato exige listas `required` idénticas — `test_contract_additive.py:45-63`.
- **Hecho técnico:** 22 herramientas declaran un `outputSchema` con solo `result` (texto) — `kairos-mcp.json`.
- **Hecho técnico:** la última versión de esquema es la 15 — `schema.sql:304-328`.
- **Hecho técnico:** la revisión 2026-07-28 de la especificación MCP recomienda CIMD, declara DCR obsoleto con al menos 12 meses de vida, y recomienda `iss` en la respuesta de autorización (RFC 9207) — documentación oficial consultada el 2026-12-16.
- **Hipótesis:** Claude Code, Codex y OpenCode completan hoy el flujo con DCR y PKCE contra un servidor propio — lo verificó social-scheduler el 2026-10-31; lo confirma CA-55.
- **Hipótesis:** el MCP interno de `memory-api` (obsoleto) acepta los tokens `mpo_` por la misma función de Bearer; no anuncia OAuth — lo confirma el test de CA-35.
- **Hipótesis:** custom-agents no necesita `admin` en sus tokens (la política de captura se gestiona en el portal) — la confirmaría el equipo de custom-agents.
- **Restricción de negocio (confirmada por el usuario, access-control P-01):** el usuario y de 2 a 5 personas más.
- **Restricción de negocio (supuesto hasta confirmar):** todos los usuarios tienen una cuenta de Google — la confirmaría el usuario (P-25).
- **Restricciones del proyecto (CLAUDE.md):** nunca pruebas destructivas contra la base desplegada, solo fixtures aislados de PostgreSQL, HTTP y navegador; migraciones aditivas; se conserva el contrato de las herramientas MCP (`docs/contracts/kairos-mcp.json`).
- Docker en primer plano y de uno en uno, como en las iniciativas anteriores.

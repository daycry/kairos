[English](kairos-oauth-clients.md) · **Español**

# Contrato de clientes OAuth de Kairos

| | |
|---|---|
| **Estado** | **estable** desde el servidor 0.7.0 (hito H3 de la iniciativa identity-oauth). Un cambio que rompa a un cliente sube la versión del contrato |
| **Versión del contrato** | 1 |
| **Origen** | [`design.md` DC-13](../roadmap/2026-12-16-identity-oauth/design.md), con CA-09, CA-15, CA-28 a CA-48, CA-70, CA-71 y CA-73 de [`spec.md`](../roadmap/2026-12-16-identity-oauth/spec.md) |
| **Ejemplos** | [`kairos-oauth-clients.examples.json`](kairos-oauth-clients.examples.json) |
| **Prueba** | CA-48: `server/memory_platform/tests/test_oauth_contract_examples.py` compara cada ejemplo con la respuesta de un servidor aislado |
| **Quién lo implementa** | `kairos-mem` (DC-17), el único cliente propio. custom-agents 5.0.0 no lo implementa (véase «Corte limpio») |
| **Contratos relacionados** | CLI v1 (`contracts/cli/v1/`) y proveedor de memoria v1 (`contracts/memory/v1/README.md`), los dos publicados por [`daycry/kairos-mem`](https://github.com/daycry/kairos-mem), no por este repositorio |

> La edición en inglés es la que copia `kairos-mem`. Si las dos difieren, vale la inglesa.

Este contrato describe cómo obtiene y usa un token OAuth un cliente de Kairos. Está escrito para el único cliente propio, `kairos-mem`. Los clientes MCP de terceros (Claude Code, Codex, OpenCode) siguen los mismos RFC, pero se registran con CIMD o DCR (CA-30, CA-31), que este contrato no cubre.

Todos los valores de este documento y de los ejemplos son sintéticos: `https://kairos.example.test` representa la URL pública de una instancia (`MEMORY_PUBLIC_URL`), y ningún token, código o identificador pertenece a un despliegue real.

## Corte limpio, sin alternativa

`kairos-mem`, desde la 1.0.0, solo usa tokens `mpo_` obtenidos con los flujos que siguen y nunca recurre a una clave `mp_`. El servidor sigue aceptando las claves `mp_` (CA-44).

**Cómo llega custom-agents 5.x a Kairos** depende de la configuración del proyecto, no de si `kairos-mem` está instalado:

- **Sin `read_key_file` ni `write_key_file`**, todo pasa por la CLI de `kairos-mem` (contrato `cli` v1). Si `kairos-mem` falta o falla, custom-agents informa del error y nunca recurre a una clave.
- **Con alguno de esos dos campos**, mantiene el modo anterior: llama a Kairos directamente con la clave `mp_`. Existe para que las configuraciones actuales sigan funcionando, y este contrato no lo cubre. Quitar los dos campos es el paso manual al primer modo.

**custom-agents nunca ejecuta OAuth**, con o sin `kairos-mem`: no tiene `client_id`, ni inicio de sesión ni token propios. La versión 5.0.0 usa tres órdenes de la CLI v1: `version`, `status` y `call`. Una versión posterior hablará con un **proveedor de memoria**, y el resto de esta sección describe ese acuerdo, que la 5.0.0 todavía no incluye. El proveedor responde mediante un contrato versionado acordado entre `kairos-mem` y custom-agents (CA-81): guardar, buscar, contexto, estado y candidatos (con `ack`), más la extensión del enriquecedor. Ese contrato pertenece al repositorio `kairos-mem`, que lo publica en `contracts/memory/v1/README.md` (borrador acordado en el commit `0e3496a` de `daycry/kairos-mem`, o posterior); este documento no lo duplica. `kairos-mem` es el proveedor nativo; claude-mem es el alternativo, con un adaptador del lado de custom-agents, y nunca llega a Kairos. Sin proveedor, custom-agents sigue funcionando con su ledger y su canon curado, sin memoria de sesión.

Lo que este contrato necesita de aquel contrato de proveedor, y nada más:

- **Local primero (CA-78).** Iniciar sesión es opcional. `kairos-mem` guarda, busca e inyecta contexto en el disco del usuario sin cuenta, y sincroniza con Kairos solo después de `kairos-mem login`. `logged_in: false` es un estado normal de la memoria solo local, nunca un error, y las operaciones del proveedor nunca devuelven `expired`, `insufficient_scope`, `rejected` ni `uncertain`: un problema de sincronización se ve en `status.sync` y en `kairos-mem doctor`, y no bloquea a custom-agents.
- **Qué envía custom-agents a Kairos (CA-74).** custom-agents ya no envía sesiones. Solo el canon curado, los hitos y las relaciones del ledger llegan a Kairos, siempre a través del proveedor y con un `event_id` idempotente. El canon pasa por `kairos-mem call publish_document` (CLI v1); los hitos y las relaciones, por `memory save`, que el proveedor traduce a `facts` (§11) y `payload.category`.
- **Descubrimiento y llamadas.** custom-agents encuentra `kairos-mem` como dice la CLI v1, negocia con `kairos-mem version --json` (`contracts.memory: "1"`) y sigue usando `kairos-mem status --json --root <dir>` (§9) y `kairos-mem call <tool> --json` para lo que solo tiene sentido con Kairos. Nunca llama a `kairos-mem token`, nunca llama a `/v1/auth/me` y nunca lee el almacén donde `kairos-mem` guarda su token. El formato del token y el lugar donde se guarda son privados de `kairos-mem`.
- **De quién es cada contrato.** El contrato de la CLI (`contracts/cli/v1/`, `contract: "1"`) y el del proveedor de memoria (`contracts/memory/v1/`) pertenecen al repositorio `kairos-mem`, no a este documento.

> DC-13 decía que custom-agents pide el token con `kairos-mem token` y que ejecuta OAuth por su cuenta, con su propio `client_id`, cuando falta `kairos-mem`. CA-73 (commit `b140fcb`) sustituyó lo primero por `status` y `call`, y la sesión de custom-agents del 2026-12-16 descartó lo segundo: custom-agents 5.0.0 no hace nada de OAuth. El acuerdo del 2026-12-17 (CA-81) puso después un contrato de proveedor de memoria entre custom-agents y `kairos-mem`, así que en la versión que lo adopte el adaptador de custom-agents llamado `kairos` pasa a ser el proveedor `kairos-mem`. Este contrato sigue las tres decisiones.

## 1. Descubrimiento

| Petición | Respuesta |
|---|---|
| `GET <url>/.well-known/oauth-authorization-server` | Metadatos del servidor de autorización (RFC 8414): `issuer`, los endpoints, `response_types_supported: ["code"]`, `grant_types_supported` (código de autorización y código de dispositivo), `code_challenge_methods_supported: ["S256"]`, `token_endpoint_auth_methods_supported: ["none"]`, `scopes_supported: ["read", "write"]`, `authorization_response_iss_parameter_supported: true`, y `registration_endpoint` y `client_id_metadata_document_supported` según la configuración |
| `GET <url>/.well-known/oauth-protected-resource` | Metadatos del recurso protegido de `/v1` (RFC 9728): `resource: "<url>"`, `authorization_servers: ["<url>"]`, `scopes_supported: ["read", "write"]`, `bearer_methods_supported: ["header"]` |
| `GET <url>/.well-known/oauth-protected-resource/mcp` | Lo mismo para el MCP: `resource: "<url>/mcp"` |

- Todos los valores derivan de `MEMORY_PUBLIC_URL`, nunca de la cabecera `Host` (CA-29). `issuer` es `<url>`.
- Un cliente lee los endpoints de los metadatos en lugar de construirlos. Las rutas de este documento son las de DC-06.
- Los metadatos pueden llevar más campos de los RFC que los que se listan aquí. Un cliente ignora lo que no conoce.

## 2. Recurso

- El parámetro `resource` (RFC 8707) es `<url>` para un token que se usa contra `/v1` (los hooks y procesos de `kairos-mem`, y `kairos-mem call`) y `<url>/mcp` para el que usa un cliente MCP. Los dos nombran el mismo Kairos, así que un token de cualquiera de ellos se acepta en `/v1` y en `/mcp`: `kairos-mcp` reenvía a `/v1`.
- **`<url>` es el recurso canónico de Kairos.** `kairos-mem login` pide siempre `resource=<url>`, la base del servidor, nunca `<url>/mcp`. `<url>/mcp` se acepta como segundo nombre del mismo recurso porque la especificación de autorización de MCP hace que un cliente MCP nombre el endpoint al que llama; el servidor trata los dos como esta instancia (DC-06).
- El servidor lo normaliza (esquema y host en minúsculas, sin puerto por defecto, sin `/` final, sin consulta ni fragmento) y ata el token a él.
- En la autorización, si falta `resource` es `invalid_request`, y si es ajeno, `invalid_target` (CA-33).
- En la autorización de dispositivo, si falta `resource` significa `<url>`; si es ajeno, es `invalid_target`.
- En `/oauth/token`, si falta `resource` se toma el de la concesión; si difiere del de la concesión, es `invalid_grant`.
- Un token cuyo `resource` no es esta instancia recibe 401 `invalid_token` en `/v1` y en `/mcp`, igual que un token inválido (CA-36).
- `kairos-mcp` solo reenvía a `/v1` el Bearer de la petición que recibió, nunca otro token.

## 3. Clientes propios

| `client_id` | Quién | Tipo | Flujos |
|---|---|---|---|
| `kairos-mem` | El plugin y la CLI `kairos-mem` (sustituye al `kairos-cli` de D-06) | Público, prerregistrado, sin secreto | Loopback con PKCE, dispositivo |

- `kairos-mem` es el único cliente propio. Es una constante del servidor: no se registra con DCR y no tiene `client_secret` (`token_endpoint_auth_method: none`).
- **No se emite `custom-agents`.** No es un cliente de este servidor y no existe `client_id=custom-agents`. `/oauth/authorize` con él muestra la página de error de un cliente desconocido y no redirige (ejemplo `authorize-custom-agents-refused`); `/oauth/device_authorization` y `/oauth/token` responden 401 `invalid_client` (ejemplos `device-custom-agents-refused`, `token-custom-agents-refused`).
- **URI de redirección a loopback (RFC 8252 §7.3).** Una URI de redirección a loopback coincide con una registrada cuando el esquema es `http`, el host es `127.0.0.1` o `[::1]` (también se acepta `localhost`, para los clientes de terceros registrados con él, aunque RFC 8252 §8.3 lo desaconseja) y la ruta es **idéntica** a la registrada. **Solo el puerto es libre**, porque el cliente lo elige al ejecutarse. Cualquier otra ruta, esquema u host es una URI de redirección inválida.
- **La ruta registrada de `kairos-mem` es `/callback`.** Sus URI de redirección son `http://127.0.0.1:<puerto>/callback` y `http://[::1]:<puerto>/callback`, con cualquier puerto. `kairos-mem` usa `127.0.0.1` y recurre a `[::1]` solo cuando no puede escuchar en IPv4. `/callback/`, `/cb` o cualquier otra ruta se rechaza: una ruta exacta aparta el código de cualquier otro proceso que escuche en la máquina.
- La página de consentimiento muestra el nombre del cliente (`Kairos Mem`, o el nombre de un cliente de terceros) y su URI de redirección.

## 4. Flujo de loopback con PKCE (por defecto)

1. `kairos-mem` escucha en `127.0.0.1` con un puerto libre, en la ruta `/callback` (§3), y crea un `state` aleatorio y un verificador PKCE (RFC 7636, de 43 a 128 caracteres).
2. Abre el navegador en:

   ```
   GET <url>/oauth/authorize?response_type=code&client_id=kairos-mem&redirect_uri=http://127.0.0.1:<port>/callback
       &code_challenge=<BASE64URL(SHA256(verifier))>&code_challenge_method=S256&state=<random>&scope=read%20write&resource=<url>
   ```

3. El servidor comprueba los parámetros y redirige (302) a la página de consentimiento del portal, `<url>/app/connect?request=<id>`. El usuario entra con Google si no hay sesión y aprueba el consentimiento (CA-34): nivel, proyectos y validez. La concesión pendiente dura 10 min.
4. El navegador vuelve a `http://127.0.0.1:<port>/callback?code=<code>&state=<state>&iss=<url>`. El cliente comprueba que `state` es el suyo y que `iss` es exactamente `<url>`; si no, descarta la respuesta.
5. Canjea el código:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=authorization_code&code=<code>&redirect_uri=http://127.0.0.1:<port>/callback&client_id=kairos-mem&code_verifier=<verifier>&resource=<url>
   ```

Reglas del servidor (CA-33):

- `code_challenge_method=plain`, un desafío ausente o un `resource` ausente o ajeno se rechazan en la autorización. Con una `redirect_uri` válida, el error vuelve a ella con `state` e `iss`; con una inválida o un cliente desconocido, el servidor responde 400 con una página de error y sin `Location`: no redirige.
- El código es de un solo uso y dura 60 s. Un segundo canje responde `invalid_grant` y revoca el token emitido con el primero.
- Un verificador erróneo, otro cliente, otra `redirect_uri` u otro `resource` responden `invalid_grant`. No gastan el código ni revocan nada: solo lo hace un segundo canje con todo correcto. `<url>` y `<url>/mcp` son aquí el mismo `resource`, y el token conserva el de la autorización.
- Si el usuario rechaza, el navegador vuelve con `error=access_denied`, `error_description`, `state` e `iss` (RFC 6749 §4.1.2.1).
- `state` es obligatorio: de 1 a 1.024 caracteres ASCII imprimibles. `scope` tiene como máximo 256, y el servidor ignora los que no conoce. Un parámetro sin valor cuenta como ausente, y uno repetido recibe la página de error.
- `resource` puede acabar en una sola `/`. Un cliente que se registró solo (DCR) con una dirección de vuelta `https` recibe siempre la página de error, y no un error en su dirección.

### Consentimiento del usuario

El portal muestra la petición y responde por el usuario. Las dos rutas necesitan sesión: cualquier token Bearer recibe 403, sea de quien sea. Están en el [OpenAPI](memory-platform.openapi.json) con todos sus campos.

`GET /v1/oauth/requests/{request_id}` responde 200:

```json
{
  "id": "synthetic-request-0001",
  "flow": "code",
  "client": {"name": "Kairos Mem", "kind": "first_party", "host": null},
  "redirect_uri": "http://127.0.0.1:53682/callback",
  "level": "read_write",
  "projects": [{"id": "demo", "title": "Demo", "levels": ["read", "write", "read_write"]}],
  "ttl_days": [90, 180, 365],
  "default_ttl_days": 90,
  "account": "lucia",
  "expires_at": "2026-01-01T00:10:00Z"
}
```

- `client.name` es lo que la aplicación dice de sí misma, o `null`. `client.kind` dice cuánto fiarse: `first_party` (`kairos-mem`; su identificador es público, así que lo puede usar cualquier programa), `cimd` (`host` publica su documento) o `dcr` (nadie lo ha comprobado).
- `projects` solo trae los proyectos en los que el usuario puede dar algo, con los niveles que puede dar en cada uno. Puede estar vacío. `level` es lo que pide la aplicación.

`POST /v1/oauth/requests/{request_id}/decision` necesita el origen y el token CSRF de la sesión:

```json
{"approve": true, "project_ids": ["demo"], "level": "read", "ttl_days": 90}
```

Para rechazar basta con `{"approve": false}`. Responde 200 con `{"status": "approved", "redirect_to": "http://127.0.0.1:53682/callback?code=…&state=…&iss=…"}`, o con `"status": "denied"` y la dirección con `error=access_denied`. El navegador va allí enseguida. `redirect_to` es `null` en el flujo de dispositivo. También lo es cuando el usuario rechaza una aplicación que el servidor ya no conoce o no permite: la petición se cierra y el navegador no va a ningún sitio. Rechazar no descarga nada, así que funciona también mientras no se pueda leer el documento de la aplicación.

| Estado | `error.code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | No hay sesión |
| 403 | `forbidden` | La credencial no es una sesión, el origen o el token CSRF no son correctos, o el usuario no puede dar ese nivel en alguno de los proyectos. La petición sigue pendiente |
| 404 | `not_found` | La petición no existe, caducó (10 min) o ya se decidió, o el usuario aprueba una aplicación que ya no está permitida. La aplicación tiene que empezar de nuevo. También para la petición de un dispositivo cuyo código no escribió este usuario el último (sección 5) |
| 422 | `invalid_request` | El cuerpo no es correcto: falta algo para aprobar, hay un proyecto repetido o `ttl_days` no es 90, 180 ni 365 |
| 429 | `rate_limited`, `quota_exceeded` | Como en el resto de `/v1`, con `Retry-After` |
| 503 | `temporarily_unavailable` | Solo al aprobar: el documento de la aplicación no se puede descargar ahora, con `Retry-After`. La petición sigue pendiente |

## 5. Flujo de dispositivo (`--device`, RFC 8628)

Para un cliente sin navegador en la misma máquina. Solo puede usarlo `kairos-mem`: cualquier otro cliente, también uno de DCR o CIMD, recibe 401 `invalid_client` aquí y al preguntar, y un registro que solo pide esta concesión es `invalid_client_metadata`. Con navegador, una aplicación que nadie ha comprobado solo puede recibir la respuesta en el equipo del usuario o en un host permitido; con un dispositivo, el token iría a cualquier máquina.

1. Petición:

   ```
   POST <url>/oauth/device_authorization
   Content-Type: application/x-www-form-urlencoded

   client_id=kairos-mem&scope=read%20write&resource=<url>
   ```

2. Respuesta: `{device_code, user_code, verification_uri, verification_uri_complete, expires_in: 600, interval: 5}`. `user_code` tiene la forma `XXXX-XXXX`, con 8 letras de `BCDFGHJKLMNPQRSTVWXZ`: sin vocales ni caracteres ambiguos (CA-40). Cuando el usuario lo escribe, dan igual las minúsculas, los espacios y los guiones. `verification_uri` es `<url>/app/device`, y `verification_uri_complete` añade `?user_code=<user_code>`.
3. El cliente muestra `verification_uri` y `user_code` (o `verification_uri_complete`). El usuario entra con Google, escribe el código y aprueba el mismo consentimiento que en el flujo de loopback. Con `verification_uri_complete` el código ya está en el campo, pero no se envía nada hasta que el usuario pulsa el botón. La página de aprobación avisa de que solo se apruebe un código que haya iniciado uno mismo, y muestra el nombre del cliente y el código, para compararlo con el del cliente (CA-41).
4. El cliente pregunta periódicamente. Aquí `resource` es opcional; uno que no es esta instancia es `invalid_grant`:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=urn:ietf:params:oauth:grant-type:device_code&device_code=<device_code>&client_id=kairos-mem
   ```

   | Respuesta | Significado | Qué hace el cliente |
   |---|---|---|
   | 200 con el token | Aprobado | Lo guarda; deja de preguntar |
   | 400 `authorization_pending` | Aún sin aprobar | Espera `interval` segundos y vuelve a preguntar |
   | 400 `slow_down` | Preguntó antes del intervalo | Suma 5 s a su intervalo para esta y las siguientes consultas (RFC 8628 §3.5). El servidor hace lo mismo, hasta 30 s |
   | 400 `expired_token` | Han pasado 600 s sin respuesta, o 60 s desde que el usuario aprobó | Para; vuelve a empezar desde el paso 1 |
   | 400 `access_denied` | El usuario rechazó | Para |
   | 400 `invalid_grant` | El `device_code` ya se usó, es desconocido o es de otro cliente, o el usuario perdió un permiso después de aprobar | Para |
   | 429 `rate_limited`, 503 | El límite de la IP, o el servidor no puede responder ahora | Espera lo que diga `Retry-After` y vuelve a preguntar |

- El `device_code` es de un solo uso (CA-41). Una consulta posterior a la que dio el token revoca ese token, porque alguien más tiene el código. Un cliente que perdió la respuesta vuelve a empezar desde el paso 1.
- Una vez aprobado, la siguiente consulta recibe el token, aunque llegue antes del intervalo. El cliente tiene 60 s para preguntar.
- El servidor recuerda 10 min más una petición que terminó. Después, su `device_code` es desconocido: `invalid_grant`.
- Tras cinco códigos de usuario erróneos en 15 min, el usuario que los escribe recibe 429 en todas sus sesiones, también con un código correcto (CA-41).

El portal envía el código a `POST /v1/oauth/device/verify`, con la sesión, su origen y su token CSRF: `{"user_code": "BCDF-GHJK"}`. Responde 200 con `{"request_id": "…"}`, para el consentimiento de la sección 4. Desde ese momento solo ese usuario ve la petición y la decide; si otro usuario escribe el código después, la petición pasa a ser suya.

| Estado | `error.code` | Cuándo |
|---|---|---|
| 401 | `unauthorized` | No hay sesión |
| 403 | `forbidden` | La credencial no es una sesión, o el origen o el token CSRF no son correctos |
| 404 | `not_found` | Ninguna petición espera con este código. La respuesta es la misma si el código está mal formado, es desconocido, ha caducado o ya se ha respondido; el mal formado no cuenta como intento |
| 429 | `too_many_codes` | Cinco códigos erróneos en 15 min, con `Retry-After`. No detiene nada más del usuario |
| 429 | `rate_limited`, `quota_exceeded` | Como en el resto de `/v1`, con `Retry-After` |

## 6. Token

```json
{"access_token": "mpo_…", "token_type": "Bearer", "expires_in": 7776000, "scope": "read write"}
```

- No hay `refresh_token`. Cuando el token caduca o se revoca, el cliente vuelve a ejecutar el flujo.
- Validez: **90, 180 o 365 días**, que el usuario elige en el consentimiento (90 viene preseleccionado). `expires_in` va en segundos: 7 776 000, 15 552 000 o 31 536 000.
- El servidor guarda solo un hash del token, con `kind=oauth`, `client_id`, `resource`, proyectos, permisos y `expires_at` (CA-35). El token no aparece nunca en `/v1/auth/me`, en una lista, en un evento ni en un log.
- El token va en `Authorization: Bearer <token>`. Pasa por el mismo resolvedor, límites de ritmo, cuotas y auditoría que una clave.
- `POST <url>/oauth/revoke` (RFC 7009) con `token` y `client_id` revoca un token de ese cliente. Responde 200 con `{}` incluso con un token desconocido, uno de otro cliente o una petición sin token. Solo un límite (429) o un fallo (503) responden otra cosa. La siguiente petición con el token revocado recibe 401 (CA-37).
- Un usuario también puede revocarlo desde «Aplicaciones conectadas» en el portal (CA-43). Un token `oauth` no se puede rotar: rotarlo responde 409 `reconnect_required` (CA-45).

### Otros tipos de credencial

Los clientes de este contrato solo tienen tokens `oauth`. Aun así pueden encontrar los demás tipos en `key.kind` y deben aceptarlos:

| `key.kind` | Prefijo | Origen |
|---|---|---|
| `oauth` | `mpo_` | Los flujos de este contrato |
| `ci` | `mpo_` | Emitido en el portal para una CI, con proyectos, nivel y una validez de 90, 180 o 365 días (CA-42) |
| `legacy` | `mp_` | Una clave emitida antes de la migración; marcada como «heredada» en el portal (CA-44) |
| `service` | `mp_` | La clave de la sonda del despliegue (`probe-provision`, CA-46) |

## 7. Ámbitos y permisos

| `scope` de OAuth | Nivel en el consentimiento | Permisos por proyecto (`key.scopes`, `capabilities.projects.<id>.permissions`) |
|---|---|---|
| `read` | Lectura | `read` |
| `write` | Escritura | `write`, `publish`, `validate` |
| `read write` | Lectura y escritura | `read`, `write`, `publish`, `validate` |

- El usuario puede aprobar un nivel menor que el pedido. El token lleva entonces el nivel aprobado y el `scope` de la respuesta dice cuál es: un cliente que pidió `read write` y recibió `scope: "read"` tiene un token de solo lectura (ejemplo `token-scope-reduced`). El cliente decide con la respuesta, nunca con lo que pidió.
- Una petición sin `scope` preselecciona Lectura. Ningún ámbito da nunca `admin`, y ningún token crea proyectos (CA-10) ni claves (CA-42).
- El consentimiento empieza sin ningún proyecto seleccionado y solo ofrece los proyectos donde el usuario tiene todos los permisos del nivel (CA-34). El token lleva solo los proyectos y el nivel que eligió el usuario.
- El `scope` de la respuesta es el ámbito OAuth concedido; `key.scopes` en `/v1/auth/me` es la lista de permisos a la que equivale.
- Cada usuario tiene como máximo dos tokens en una máquina, para un Kairos, y pertenecen a dos clientes distintos:
  - **el token de `kairos-mem`**, de `kairos-mem login`, con `resource=<url>`. Es el único token de `kairos-mem` y sirve a sus hooks, su outbox, sus procesos y `kairos-mem call`. Pide `read write`, porque sincronizar es capturar (sube la memoria local por la outbox) y, cuando el usuario cura, necesita además los permisos de «Curación de memoria» de este §7. Un usuario que nunca inicia sesión conserva la memoria solo en local (CA-78) y no tiene ningún token;
  - **el token del MCP**, que el cliente MCP (Claude Code, Codex, OpenCode) obtiene por sí mismo con su propio OAuth, como cliente de terceros. `kairos-mem` registra el MCP sin cabecera y nunca le entrega su token (DC-17).
- **custom-agents no tiene token.** Su `/setup` no ejecuta OAuth: pregunta al proveedor de memoria por su estado, comprueba el inicio de sesión con `kairos-mem status` y llega a Kairos a través del proveedor y de `kairos-mem call`, que usan el token de `kairos-mem`. Con claude-mem como proveedor no hay ningún token de Kairos.
- **Curación de memoria (CA-80).** Validar o corregir una observación, sustituir lo obsoleto y olvidarla, desde `kairos-mem`, pide a Kairos `validate` (para cambiar `validation_status`) y el permiso que cubre el borrado en el proyecto, que el usuario debe tener y aprobar en el consentimiento. Hoy ese permiso es `write`, porque un borrado es un evento de tipo `delete`; si CA-80 añade un permiso de borrado aparte, esta tabla y el consentimiento lo recogerán. Un token aprobado con un nivel menor recibe 403 en esas llamadas, y la respuesta es exit 6 `insufficient_scope` (§10). Ascender un candidato al canon no es una acción de Kairos: solo `knowledge-curator` escribe `docs/knowledge/approved/`.
- **Hay exactamente un inicio de sesión: `kairos-mem login`.** Ningún otro plugin, hook o proceso implementa un segundo inicio de sesión, un segundo `client_id` o una copia del token; el que necesite Kairos fuera del MCP pasa por `kairos-mem call`.

## 8. Endpoints

| Método y ruta | Autenticación | Para qué | Límite por IP (DC-15) |
|---|---|---|---|
| `GET /.well-known/oauth-authorization-server` | ninguna | Metadatos (RFC 8414) | — |
| `GET /.well-known/oauth-protected-resource` | ninguna | Metadatos del recurso `/v1` (RFC 9728) | — |
| `GET /.well-known/oauth-protected-resource/mcp` | ninguna | Metadatos del recurso MCP | — |
| `GET /oauth/authorize` | ninguna (la página de consentimiento `/app/connect` necesita sesión) | Autorización; redirige al consentimiento | 30/min |
| `POST /oauth/device_authorization` | ninguna | Inicia el flujo de dispositivo | 30/min |
| `GET /app/device` (`verification_uri`) | sesión del navegador (Google) | El usuario escribe y aprueba el código | 5 códigos erróneos en 15 min por usuario: 429 |
| `POST /oauth/token` | ninguna (cliente público) | Canje del código y del código de dispositivo | 60/min; las consultas de un dispositivo, aparte, 300/min |
| `POST /oauth/revoke` | ninguna (cliente público) | Revocación (RFC 7009) | 60/min |
| `POST /oauth/register` (`registration_endpoint`, solo si DCR está activado) | ninguna | DCR (RFC 7591), solo para clientes de terceros | 30/h |
| `GET /v1/auth/me` | Bearer | Identidad, clave y capacidades | cubo de identidad por credencial |
| `/mcp` | Bearer | El servidor MCP (`kairos-mcp`) | como cualquier llamada a una herramienta |

`web/nginx.conf` enruta `/.well-known/oauth-protected-resource*`, `/.well-known/oauth-authorization-server` y `/oauth/` a `memory-api` (CA-50). Si la instancia está detrás de Cloudflare, Browser Integrity Check debe estar apagado para `/mcp`, `/.well-known/` y `/oauth/` (CA-01); un 403 con `cf-ray` y un error 1xxx de Cloudflare significa «bloqueado por el proxy», no una credencial rechazada.

## 9. `GET /v1/auth/me` con un Bearer

```json
{
  "actor": {"id": "…", "username": "ana@ejemplo.org", "scopes": ["read", "write", "publish", "validate"], "project_ids": ["kairos"]},
  "csrf_token": "",
  "key": {"id": "…", "name": "Kairos Mem", "prefix": "mpo_AbCd", "expires_at": "2027-03-16T10:00:00Z",
          "kind": "oauth", "client_name": "Kairos Mem", "project_ids": ["kairos"], "scopes": ["read", "write", "publish", "validate"]},
  "capabilities": {"actions": [], "delegate": {}, "delegate_keys": {},
                   "projects": {"kairos": {"permissions": ["read", "write", "publish", "validate"]}},
                   "features": {"version": 1, "server_extraction": false, "fact_predicates": 1,
                                "projects": {"kairos": {"temporal_projection": true}}}}
}
```

| Campo | Significado |
|---|---|
| `actor` | El usuario que hay detrás del token. `actor.scopes` y `actor.project_ids` son los del usuario, no los del token: un cliente nunca decide con ellos |
| `csrf_token` | Siempre vacío con un Bearer |
| `key.id`, `key.name`, `key.prefix` | La credencial, nunca el token. `prefix` es un comienzo corto del token, para que una persona lo reconozca |
| `key.expires_at` | ISO 8601 en UTC. Siempre presente en `oauth` y `ci`; `null` solo en una clave `legacy` o `service` sin caducidad (CA-09) |
| `key.kind` | `oauth`, `ci`, `legacy` o `service` (§6) |
| `key.client_name` | El nombre del cliente que se mostró en el consentimiento; solo en `oauth` |
| `key.project_ids` | Los proyectos a los que llega el token (CA-09) |
| `key.scopes` | Los permisos del token (§7) (CA-09) |
| `capabilities.actions` | Acciones de la instancia; vacío con un Bearer, que nunca crea proyectos, usuarios ni claves |
| `capabilities.delegate`, `capabilities.delegate_keys` | `{}` con un Bearer: un token nunca emite claves (DC-10) |
| `capabilities.projects.<id>.permissions` | Los permisos efectivos de la credencial en cada proyecto (CA-15). **El cliente decide lo que puede hacer en cada proyecto con este campo**, no con `actor.scopes` |
| `capabilities.features.version` | Versión del objeto `features`: `1` |
| `capabilities.features.server_extraction` | Si el servidor extrae hechos por sí mismo (`MEMORY_EXTRACT_ENABLED`) |
| `capabilities.features.fact_predicates` | Versión de la lista cerrada de predicados estructurales (§11): `1` |
| `capabilities.features.projects.<id>.temporal_projection` | Si el proyecto proyecta hechos. Con `false`, los hechos que envía un cliente se guardan pero no se dibujan en el Mapa (CA-71) |
| `capabilities.features.usage`, `.review`, `.trash`, `.search_dates`, `.search_highlight`, `.observation_state`, `.tool_profiles` | Lo que este servidor ofrece además: faltan en uno más antiguo. Qué significa cada una está en [`docs/integration.es.md`](../integration.es.md) |

- Una sesión (cookie) no recibe `key` (CA-09).
- **Un cliente ignora las claves y los valores que no conoce** (G4, G5): todos los objetos de esta respuesta pueden crecer.
- `kairos-mem` guarda esta respuesta, y el token, en su almacén privado; ninguno de los dos es una interfaz.
- **custom-agents no llama a `/v1/auth/me`.** Lo que necesita le llega por `kairos-mem status --json --root <dir>` (CA-73), que `kairos-mem` rellena con esta respuesta para el proyecto vinculado a `<dir>`:
  - `permissions`: `capabilities.projects.<id>.permissions` de ese proyecto;
  - `features`: `server_extraction`, `fact_predicates` (de `capabilities.features.fact_predicates`) y `temporal_projection` (de `capabilities.features.projects.<id>.temporal_projection`);
  - `kind` y `expires_at`: `key.kind` y `key.expires_at`;
  - `checked_at`: cuándo leyó `kairos-mem` esta respuesta por última vez.

  La forma exacta de `status` pertenece al contrato de la CLI de `kairos-mem` (`contracts/cli/v1/`), no a este documento.

## 10. Caducidad y errores

### Caducidad y reconexión

- Un 401 con `WWW-Authenticate: Bearer resource_metadata="<url>/.well-known/oauth-protected-resource[/mcp]", error="invalid_token"` significa que el token caducó, se revocó o pertenece a otra instancia, o que su usuario está deshabilitado. El cliente vuelve a ejecutar el flujo. Sin token, la cabecera no lleva `error` (CA-28).
- El cuerpo del 401 es el habitual de Kairos: `{"error": {"code": "unauthorized", "message": "Authentication required"}, "request_id": "…"}`.
- **Perder el acceso a un proyecto** no es un 401: el token sigue siendo válido para sus otros proyectos. La siguiente petición en ese proyecto recibe (CA-11, CA-35):
  - **404** `not_found` cuando el proyecto no está en `key.project_ids` del token, o cuando el usuario ya no tiene ningún permiso en él (acceso retirado, proyecto transferido o borrado). El 404 no distingue un proyecto desconocido de uno que la credencial no puede ver;
  - **403** `forbidden` cuando el usuario conserva algún permiso en el proyecto pero no el que pide la petición (se bajó el nivel, por ejemplo de Lectura y escritura a Lectura).
- **Un 404 o un 403 de ese tipo es un rechazo definitivo de ese envío, no un fallo transitorio**: `kairos-mem` termina con exit 7 (`rejected`, CA-73), no con exit 5 (`transient`), y no lo reintenta, porque la misma petición recibe la misma respuesta hasta que alguien vuelva a compartir el proyecto. Iniciar sesión otra vez no lo cambia, salvo que el proyecto se haya vuelto a compartir y se apruebe en un consentimiento nuevo. **Lo que la cola ya tiene de ese proyecto se conserva en local y nunca se borra**: las entradas siguen en el almacén local (CA-78), se pueden buscar y se inyectan como contexto igual que antes, y el cliente las marca como rechazadas para el servidor en lugar de descartarlas. Solo vuelven a subir si se recupera el acceso al proyecto. Un 403 con `cf-ray` y un cuerpo 1xxx de Cloudflare es el proxy (§8), no este caso.
- **403 `capture_disabled`** significa que la política del proyecto tiene la captura desactivada. Pausa la captura hasta que cambie la política. El MCP interno y `kairos-mcp` añaden `[code=capture_disabled]` al error de la herramienta. Un inicio de sesión nuevo no puede activar la captura.
- **Un 403 por falta de un permiso del token** (`key.scopes` no incluye lo que pide la petición, por ejemplo un token aprobado con Lectura que se usa para escribir o validar) **no** es el caso anterior: es exit 6 `insufficient_scope`, y lo resuelve un inicio de sesión nuevo con «Lectura y escritura» (`kairos-mem login --scope write`). El cliente distingue los dos 403 con los permisos que ya tiene (`key.scopes` y `capabilities.projects.<id>.permissions` de `/v1/auth/me`), nunca con el texto del cuerpo.
- **Sin un token válido, `kairos-mem` sigue en local.** Un token caducado o revocado (401, exit 3 `expired`), o la falta de token (exit 2 `not_logged_in`), detiene la sincronización, no la memoria: los hooks siguen capturando, la búsqueda y el contexto siguen funcionando sobre el almacén local y la cola conserva todo pendiente hasta el siguiente `kairos-mem login`. El inicio de sesión es opcional y `logged_in: false` es un estado normal (CA-78), no un error que haya que mostrar al usuario.
- El cliente avisa **14 días antes de `key.expires_at`** (`kairos-mem doctor`). Ningún mensaje muestra nunca el token.

### Errores de `/oauth/token` (RFC 6749 §5.2, RFC 8628 §3.5, RFC 8707)

Cuerpo: `{"error": "<code>", "error_description": "…"}`, con `Cache-Control: no-store`.

| `error` | HTTP | Cuándo |
|---|---|---|
| `invalid_request` | 400 | Falta un parámetro obligatorio, está repetido o mal formado |
| `invalid_client` | 401 | `client_id` desconocido, o un cliente que no puede usar esta concesión |
| `invalid_grant` | 400 | Código desconocido, usado o caducado; verificador erróneo; otro cliente, `redirect_uri` o `resource` que los de la concesión (también uno que no es esta instancia); `device_code` ya usado; el usuario perdió un permiso de la concesión antes del canje |
| `unsupported_grant_type` | 400 | Otro `grant_type`, como `refresh_token`: no hay |
| `authorization_pending` | 400 | Flujo de dispositivo: aún sin aprobar |
| `slow_down` | 400 | Flujo de dispositivo: preguntó antes del intervalo |
| `expired_token` | 400 | Flujo de dispositivo: pasaron 600 s sin respuesta, o 60 s desde la aprobación |
| `access_denied` | 400 | Flujo de dispositivo: el usuario rechazó |

Todo `/oauth/` responde los errores con esta forma, también `rate_limited` (429), `body_too_large` (413) y `store_busy`, `store_timeout` o `service_unavailable` (503). Un 503 no dice nada del código: el cliente puede repetir dentro de sus 60 s.

`error_description` es para personas: un cliente decide solo con `error`.

### Límites de ritmo

Los límites por IP de §8 responden 429 con `Retry-After` en segundos enteros. Un cliente espera al menos ese tiempo y decide con el estado y la cabecera, no con el cuerpo.

## 11. Predicados estructurales

Los hechos que envían los clientes usan una lista cerrada y versionada de predicados estructurales (CA-70). La versión 1 está documentada en [`docs/integration.md`](../integration.es.md#predicados-estructurales-versión-1), y `capabilities.features.fact_predicates` dice qué versión conoce el servidor. Un predicado desconocido se acepta como texto libre; solo los de la lista tienen estilo y filtro propios en el Mapa.

**Versiones.** Un cliente envía solo los predicados de la versión que conoce, aunque el servidor anuncie una mayor. Si el servidor anuncia una menor, el cliente los envía igualmente: los que el servidor no conoce se guardan como texto libre. No hay negociación.

## 12. Artefactos del contrato que copia `kairos-mem`

La cadena de copia es **Kairos → `kairos-mem` → custom-agents**. `kairos-mem` copia estos ficheros de este repositorio en `vendor/kairos/`. Su `SOURCE.json` guarda el commit de origen, el sha256 de cada fichero y el digest de las imágenes de GHCR contra las que corren sus pruebas:

- `docs/contracts/kairos-mcp.json`;
- `docs/contracts/mcp-write-tools.json` y `docs/contracts/mcp-tool-permissions.json`;
- `docs/contracts/redaction-cases.json` (custom-agents no lo recibe a través de `kairos-mem`: véase más abajo);
- `docs/contracts/privacy-budget-cases.json`;
- `mcp/tests/limit-messages.json` (se puede copiar de ahí; `kairos-mem` 1.14.1 no lo copia);
- este contrato, `docs/contracts/kairos-oauth-clients.md`, y su `docs/contracts/kairos-oauth-clients.examples.json`;
- los esquemas `docs/contracts/observation.v1.schema.json`, `docs/contracts/session-summary.v1.schema.json` y `docs/contracts/session-journal.v1.schema.json`;
- los eventos de referencia de `docs/contracts/fixtures/` (su primera versión sale de este repositorio; desde K8-b, la CI de `kairos-mem` los regenera y este repositorio los copia de vuelta, D-P5);
- `scripts/kairos-it.py`: se ejecuta con `--base-url`, `--credential-file` y `--project`; imprime un JSON con cada comprobación y la línea final `OK N comprobaciones`; corre contra el stack de la release fijado por digest con `--embed-stub` (DC-17).

custom-agents copia lo que necesita de `kairos-mem` (el contrato de la CLI `contracts/cli/v1/` y el de memoria `contracts/memory/v1/`), con su propio registro del commit de origen y los hashes. Ninguno de los dos repositorios ejecuta el código del otro en su CI.

**La excepción es `redaction-cases.json`.** custom-agents también redacta secretos fuera de la memoria (CA-81), con su propia redacción, así que debe superar el mismo corpus aunque `kairos-mem` no esté instalado. Por eso copia `docs/contracts/redaction-cases.json` **directamente de este repositorio**, con su propio registro del commit de origen y el sha256, y no lo lee del `vendor/kairos/` de `kairos-mem`. Los dos plugins superan el mismo corpus, de la misma fuente, y un cambio en el corpus llega a cada uno por su propia copia.

## 13. Versión del servidor

La versión del servidor sale de `server/VERSION`. Un cliente puede compararla con `kairos-mem version --json`, solo a título informativo: la compatibilidad la deciden este contrato y el hecho de ignorar los campos desconocidos, no el número de versión.

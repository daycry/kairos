[English](operations-access.md) · **Español**

# Claves, usuarios y límites de acceso

Las personas entran al portal con Google. Los agentes usan claves de API. No hay contraseñas. La [guía de identidad](identity.es.md) explica cada procedimiento completo por el portal, la API y la consola; esta página reúne lo que necesita quien opera el servidor.

| Quiero… | Dónde |
|---|---|
| Cortar una clave filtrada | [Clave filtrada](#una-clave-filtrada-o-un-equipo-perdido) |
| Cambiar una clave sin corte | [Rotar](#rotar-una-clave) |
| Dar de baja a alguien | [Baja de una persona](#dar-de-baja-a-una-persona) |
| Recuperar el acceso del administrador | [Recuperar al administrador](#recuperar-el-acceso-del-administrador) |
| Entender un 429 | [Peticiones y cuota](#límites-de-peticiones-y-cuota) o [accesos](#límites-de-acceso-y-ip-del-cliente) |
| Saber quién hizo qué | [Auditoría](#auditoría) |

En el despliegue avanzado, las órdenes de consola de esta página tienen esta forma:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin <orden>
```

En el paquete rápido, ejecuta las mismas órdenes dentro de `memory-api`. Con el ZIP, omite `-f kairos-compose.yaml`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin <orden>
```

## Órdenes de consola

| Orden | Qué hace |
|---|---|
| `list-identities [--username U]` | Usuarios, sus cuentas de Google y los vínculos pendientes |
| `link-identity --username U --email E` | La cuenta de Google con esa dirección verificada entrará como `U`. Caduca a las 72 horas (`MEMORY_INVITE_TTL`) |
| `unlink-identity --username U --email E` (o `--all`) | Quita esa cuenta de Google y cierra las sesiones de `U` |
| `set-admin --username U [--off]` | Da o quita la administración general |
| `disable-user --username U`, `enable-user --username U` | Suspende o devuelve el acceso |
| `revoke-keys --username U` | Revoca todas sus claves y tokens, y las aprobaciones que una aplicación aún no ha usado |
| `revoke-legacy-keys [--dry-run]` | [Retira todas las claves `mp_`](#retirar-las-claves-anteriores) de las personas |
| `set-key-limits --key-id ID …` | [Límites propios](#dar-límites-propios-a-una-clave) de una clave |

No necesitan sesión, no muestran secretos y quedan en la auditoría sin actor. Un fallo se imprime como `<orden>_failed: <código>`, con salida distinta de 0. `conflict` significa que la orden dejaría a Kairos sin un administrador que pueda entrar: no cambia nada.

## Claves de los agentes

Lo que se crea hoy es un **token de CI** (`mpo_…`), para un proceso sin navegador. Las claves `mp_…` de versiones anteriores siguen valiendo, pero ya no se crean. Aquí, «clave» es cualquiera de las dos.

Una clave se muestra **una sola vez**, al crearla o rotarla. El portal las gestiona en **Proyecto → Claves**. La lista enseña su nombre, tipo, sus diez primeros caracteres, proyectos, permisos, caducidad y último uso, y al administrador general, también las de los demás con su usuario. Cada persona tiene las suyas, con las aplicaciones que ha conectado, en **Mi cuenta → Aplicaciones conectadas**. El propietario de un proyecto no ve las de los miembros.

- **Permisos.** Una clave nunca puede más que su dueño. Si le quitas un permiso, sus claves lo pierden en la petición siguiente.
- **Quién.** Solo una sesión del portal con `admin` en cada proyecto crea un token. Una clave no puede crear ni rotar otra: recibe 403.
- **Nivel.** Lectura, escritura o lectura y escritura. Otra combinación de permisos responde 422 `invalid_level`.
- **Caducidad.** Un token vale 90, 180 o 365 días. Las claves `mp_…` conservan la suya, o ninguna. Una clave caducada recibe 401, igual que una revocada.
- **Último uso.** Es orientativo: se guarda como mucho una vez por minuto. No prueba que una clave *no* se haya usado.
- **Una clave por equipo o integración**, creada desde una sesión del portal. Así puedes cortar una sin parar las demás.

### Rotar una clave

La sustituta es un token de CI: conserva dueño, nombre, proyectos, permisos y límites, y vale 90, 180 o 365 días desde ese momento. La antigua sigue valiendo durante la gracia: 24 horas por defecto, de 0 a 604.800 segundos (7 días).

1. En **Proyecto → Claves**, ajusta **Segundos que sigue valiendo la actual** y **Caducidad del token nuevo**, y pulsa **Cambiar por un token nuevo**.
2. Escribe el nuevo en el fichero privado del cliente.
3. Comprueba que el cliente sigue conectando: pídele sus proyectos.
4. Revoca la antigua, o deja que venza la gracia.

Pueden rotarla, desde una sesión, su dueño o el administrador general, con `admin` en sus proyectos. Una clave ya rotada, revocada o caducada responde 409. También responden 409 las que no se rotan:

- El token de una aplicación (`reconnect_required`): vuelve a conectarla.
- La clave de un servicio, como la sonda: la renueva su orden de consola.
- Una clave con `admin`: crea un token nuevo y revócala.

### Retirar las claves anteriores

Las claves `mp_…` de la 0.6.0 y versiones anteriores siguen valiendo, y muchas no caducan. Cuando ya no las necesites:

1. Mira cuáles quedan y de quién son. No cambia nada:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-legacy-keys --dry-run
   ```

2. Cambia cada programa: conéctalo con OAuth o dale un token de CI. **No olvides las claves que usas como administrador**, porque también se retiran:
   - **La de `--verify-key-file`.** Como administrador general, crea en **Proyecto → Claves** un token de CI con todos los proyectos y el nivel **Lectura**, guárdalo en ese fichero y compruébalo con `python scripts/deploy-memory.py --apply --verify-key-file <fichero>` en tu próxima actualización. Un token admite hasta 100 proyectos. Caduca, así que cámbialo antes.
   - **Las de tus propios guiones y tareas programadas.** Da a cada uno un token de CI solo con sus proyectos y su nivel.
3. Retíralas todas a la vez:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-legacy-keys
   ```

Dejan de valer en la petición siguiente, también las que están en la gracia de una rotación. No toca los tokens (`mpo_…`) ni las claves de los servicios del propio servidor, como la sonda; `service_keys_skipped` cuenta las de una sonda creada por una versión anterior, que `probe-provision` marca como propias al volver a ejecutarlo. **No se puede deshacer.**

### Una clave filtrada o un equipo perdido

1. **Revócala**, o rótala con gracia 0. Deja de valer en la petición siguiente. Con la gracia por defecto, quien la tenga podría usarla otras 24 horas.
2. Si no sabes qué más se perdió, ejecuta `disable-user`: cierra todas las sesiones y para todas las claves de esa persona.
3. Mira en la [auditoría](#auditoría) qué claves o usuarios emitió: el evento `access.credential` lleva el identificador de la clave que lo hizo. Revoca los que no reconozcas.
4. Vuelve a activar la cuenta con `enable-user`. Las claves no revocadas vuelven a funcionar.

## Usuarios y sesiones

### Dar de baja a una persona

1. **Deshabilítala** en **Diagnóstico → Usuarios** o con `disable-user`. Sus sesiones y claves dejan de valer en la petición siguiente. Sus proyectos y memorias se conservan.
2. En una baja definitiva, ejecuta también `revoke-keys`, para que sus claves no vuelvan si algún día se rehabilita.
3. **Transfiere sus proyectos.** Deshabilitar no cambia la propiedad. Ofrece cada proyecto a otra persona, que debe aceptarlo ([identidad](identity.es.md)). Hasta entonces, quitarle permisos en su propio proyecto responde 409 `project_owner`.

Si una integración usa una clave de esa persona, crea antes otra a nombre de su nuevo responsable.

### Cerrar sesiones

Cada persona ve las suyas en **Mi cuenta** y puede pulsar **Cerrar las demás sesiones**. Un administrador general puede cerrar las de otra persona en **Diagnóstico → Usuarios**. Una sesión dura 12 horas como máximo (`MEMORY_SESSION_TTL`).

### Recuperar el acceso del administrador

- **Está deshabilitado:** `enable-user --username admin`.
- **Perdió su cuenta de Google:**

  1. `link-identity --username admin --email nueva@example.com`. Comprueba bien la dirección: quien la tenga entrará como administrador.
  2. Entra al portal con la cuenta nueva.
  3. `unlink-identity --username admin --email anterior@example.com`. Cierra todas sus sesiones, también la nueva: vuelve a entrar.

Ten siempre dos administradores generales. Kairos no deja deshabilitar al último.

## Límites de peticiones y cuota

Los límites se aplican por credencial: una sesión del portal o una clave. Dos se aplican por usuario, sumando todas sus credenciales. Solo la cuota diaria es exclusiva de las claves.

| Límite | Por defecto | Variable |
|---|---|---|
| Peticiones por minuto, y ráfaga | 160 y 60 | `MEMORY_RATE_LIMIT_PER_MINUTE`, `MEMORY_RATE_LIMIT_BURST` |
| Consultas a `GET /v1/auth/me` por minuto, y ráfaga | 12 y 12 | `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE`, `MEMORY_RATE_LIMIT_AUTH_ME_BURST` |
| Coste extra de una escritura grande | Una petición más por cada 32 KiB | `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` |
| Escrituras de 32 KiB o más a la vez, en todo el servidor | 1 | `MEMORY_LARGE_BODY_CONCURRENCY` |
| Escrituras por clave y día, hasta las 00:00 UTC | 9.000 | `MEMORY_WRITE_QUOTA_PER_DAY` |
| Flujos de actividad abiertos por credencial | 4 | `MEMORY_STREAMS_PER_CREDENTIAL` |
| Flujos de actividad abiertos por usuario | 12 | `MEMORY_STREAMS_PER_USER` |
| Flujos de actividad en total | 50 | `MEMORY_STREAMS_MAX` |
| Lecturas de un usuario a la vez | 3 | `MEMORY_READS_PER_USER` |

Compose los toma de `.env`. Un 0 desactiva el límite. Qué hacer ante cada 429 está en [problemas](operations-troubleshooting.es.md#respuestas-429).

### Dar límites propios a una clave

Por ejemplo, para importar muchos documentos con una clave sin subir el límite de todas:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin set-key-limits --key-id <id> --write-quota-per-day 50000 --rate-per-minute 600
```

- Las opciones son `--rate-per-minute`, `--rate-burst`, `--write-quota-per-day` y `--streams-per-credential`. `0` desactiva ese límite para la clave.
- **Cada llamada sustituye todos los límites propios anteriores.** Escribe siempre todos los que quieras conservar.
- `--clear` devuelve la clave a los valores generales.
- Se aplica en la petición siguiente. No hay un control para esto en el portal.

### Claves que comparten límite

Una clave rotada y su sucesora comparten cuota y ritmo. Lo mismo ocurre con las que una clave creó en la 0.6.0 o antes: una sola puede agotar el margen de toda la familia. Para una integración aparte, crea otro token: empieza con su propio contador.

Por la misma razón, no hay un máximo por persona. Alguien con sesión puede crear varias claves, cada una con su cuota. Revisa la lista de vez en cuando.

### La cuota tras una caída

La cuenta de la cuota se guarda por lotes de 32 escrituras y cada minuto. Si la API se cae, puede olvidar hasta un lote por familia de claves. Si PostgreSQL no responde, la API la guarda en memoria, lo registra como `quota_save_deferred` y algunas escrituras reciben 429 `rate_limited` con `Retry-After` de 1 a 5 s.

Una escritura rechazada por contener un secreto no gasta cuota.

## Límites de acceso y IP del cliente

Kairos limita los accesos con Google por dirección IP:

- **30 inicios por minuto.**
- **10 accesos rechazados en 15 minutos** (`MEMORY_LOGIN_MAX_FAILURES`, `MEMORY_LOGIN_WINDOW`). Cuentan las cuentas de Google sin usuario en Kairos o con el correo sin verificar. No cuentan los accesos correctos, cancelar en Google, un inicio caducado ni una invitación rechazada.

Quien se pasa recibe 429 con `Retry-After`. Una red que comparte dirección se bloquea entera: una oficina tras NAT, CGNAT de un operador móvil o una red /64 IPv6. Límite conocido: varios fallos simultáneos pueden pasar de 10, hasta los 30 inicios por minuto.

El registro deja `google_login_refused` y `kairos_login_user_failures_total` sube. Si ves muchos y no son errores de tus usuarios, limita las peticiones en tu proxy HTTPS.

### Si todos reciben 429 a la vez

La API está viendo a todo el mundo con la IP del proxy. Para comprobarlo, entra al portal desde otro equipo por tu dominio y mira en **Mi cuenta** la IP de la sesión actual: debe ser la IP pública de ese equipo.

La cadena normal es: proxy HTTPS del equipo → `memory-web` → `memory-api`. La API solo cree la cabecera `X-Forwarded-For` de las direcciones de `MEMORY_TRUSTED_PROXIES`. Compose calcula las dos correctas: nginx (`10.245.237.2/32`) y la entrada desde el equipo (`10.245.237.9/32`).

1. Tu proxy HTTPS debe estar en el mismo equipo, conectar a `127.0.0.1:5173` y añadir la IP del cliente a `X-Forwarded-For`. Hay un ejemplo en [`Caddyfile.example`](../server/memory_platform/Caddyfile.example).
2. Quita `MEMORY_TRUSTED_PROXIES` de `.env` si no la necesitas: un valor ahí sustituye a los calculados. Nunca pongas una red entera ni direcciones de clientes, porque podrían elegir su IP.
3. En Linux usa Docker Engine 28 o posterior y Compose 2.33.1 o posterior.
4. Detrás de Cloudflare, sigue [servidor remoto](server-install.es.md#cloudflare-delante-del-servidor).

Un programa del propio equipo que conecte a `127.0.0.1:5173` puede inventarse la cabecera. No es un problema en un servidor sin otros usuarios.

## Salida hacia Google

La API llega a Google a través de `memory-egress`, un proxy que solo admite conexiones HTTPS a `accounts.google.com`, `oauth2.googleapis.com` y `www.googleapis.com`. `MEMORY_OAUTH_CIMD_HOSTS` añade otros nombres exactos, separados por comas, para los [documentos de las aplicaciones OAuth](configuration.es.md#aplicaciones-oauth); está vacía por defecto. Tras un cambio, recrea `memory-api` y `memory-egress`: los dos la leen. `MEMORY_ALERT_WEBHOOK_HOST` añade el host de los [avisos por webhook](operations-monitoring.es.md#avisos-por-webhook), si los usas.

Si nadie puede entrar y el portal dice que Google no está disponible:

```sh
docker compose --profile memory ps memory-egress
docker compose logs --tail 100 memory-egress
```

| `result` | Significado |
|---|---|
| 403 | Un nombre no permitido, o uno que resuelve a una dirección privada. Revisa el DNS del equipo |
| 502 | No pudo conectar: red, DNS o cortafuegos |
| 503 | Las 32 conexiones están ocupadas |
| 504 | Se agotó el plazo de 5 s |

El registro no contiene rutas, cabeceras ni datos.

## Auditoría

Cada cambio de acceso deja una fila en `memory.audit_events`. `actor_id` es quien lo hizo; vacío significa la consola. `prune-tables` borra las de más de 365 días.

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT happened_at, actor_id, action, project_id, resource_id FROM memory.audit_events WHERE action <> 'event.accepted' ORDER BY happened_at DESC LIMIT 50"
```

| Evento | Qué guarda `resource_id` |
|---|---|
| `user.disabled`, `user.enabled`, `user.admin_granted`, `user.admin_withdrawn`, `sessions.revoked`, `keys.revoked` | El usuario afectado |
| `identity.link_promised`, `identity.linked`, `identity.unlinked`, `identities.listed` | El usuario afectado; vacío si se listaron todos |
| `invitation.created`, `invitation.revoked`, `invitation.accepted`, `invitation.grant_omitted` | La invitación; nunca su enlace ni su correo |
| `key.created`, `key.revoked`, `key.limits_set`, `key.limits_cleared` | La clave |
| `key.rotated` | La clave antigua y la nueva |
| `keys.legacy_revoked` | Cuántas claves retiró `revoke-legacy-keys` y cuántas de un servicio dejó |
| `key.kind_set` | La clave de la sonda que `probe-provision` marcó como de servicio |
| `grants.replaced` | El usuario y sus permisos antes y después |
| `member.set`, `member.removed` | El miembro del proyecto y sus permisos antes y después |
| `project.offered`, `project.declined`, `project.offer_withdrawn`, `project.transferred` | Quién recibe el proyecto; al transferir, el dueño anterior y el nuevo |
| `access.credential` | Con qué clave o sesión se emitió algo, y qué |
| `access.closed_after_restore` | Cuántas claves, usuarios y permisos volvió a cerrar una [restauración](operations-backup.es.md#restaurar-y-poner-en-servicio-con-una-orden) |
| `oauth.approved`, `oauth.denied`, `oauth.revoked`, `oauth.code_reused` | La entrada de una aplicación, o su token |
| `user.created`, `project.created`, `policy.updated` | El usuario nuevo, o el proyecto |
| `text.erased` | Lo que borró [`erase-text`](operations-erase.es.md): identificadores, filas y motivo, nunca el texto |

La misma tabla guarda también lo que se hizo con el contenido, como `memory.archived`, `memory.restored`, `document.published` o `review.accepted`, siempre con identificadores y nunca con el texto. Nunca contiene claves, enlaces ni sesiones.

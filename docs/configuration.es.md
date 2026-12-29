[English](configuration.md) · **Español**

# Configuración de Kairos

Hay dos formas de ejecutar el servidor y cada una se configura a su manera:

- El **paquete rápido** (Docker o Portainer) funciona con sus valores por defecto. Solo tienes que leer [sus variables](#variables-del-paquete-rápido) y la [conexión con Google](#configuración-de-google-en-memory-api).
- El **despliegue avanzado** usa el Compose del repositorio y las variables `MEMORY_*`. El resto de la página es para él.

La configuración del servidor, la política de cada proyecto y la configuración de un cliente son cosas distintas. Cambiar una no cambia las otras.

## Variables del paquete rápido

Puedes arrancar con los valores predeterminados. Si necesitas cambios, crea un archivo `.env` junto a `kairos-compose.yaml`. En el paquete sin conexión puedes copiar `variables.env` a `.env` junto a `compose.yaml`. En Portainer usa las variables del stack.

| Variable | Valor inicial | Cuándo cambiarla |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | Si el proxy HTTPS conecta desde otro equipo, elige una IP privada accesible desde él |
| `KAIROS_PORT` | `5173` | Cuando el puerto esté ocupado |
| `KAIROS_NET` | `10.245.238` | Si las redes terminadas en `.0/29` y `.8/29` se solapan con otra red |
| `KAIROS_EMBED_THREADS` | `2` | Para ajustar la CPU de la búsqueda entre 1 y 32 hilos |
| `KAIROS_TRUSTED_PROXIES` | `<KAIROS_NET>.2/32,<KAIROS_NET>.9/32` | Solo si tu proxy llega con otra dirección y quieres registrar la IP real del cliente. Sigue las reglas de [`MEMORY_TRUSTED_PROXIES`](#proxies-y-redes-del-portal) |

`MEMORY_OAUTH_DCR`, `MEMORY_OAUTH_REDIRECT_HOSTS` y `MEMORY_OAUTH_CIMD_HOSTS` también funcionan aquí, igual que en el despliegue avanzado: consulta [aplicaciones OAuth](#aplicaciones-oauth).

También las de sesiones, plazos, trabajos, conexiones con la base, el archivo, la limpieza de vectores y la memoria de búsquedas iguales. La [guía del paquete](../packaging/standalone/README.es.md#variables-opcionales) las enumera, y [Opciones avanzadas de los procesos](#opciones-avanzadas-de-los-procesos) las explica.

Decide la dirección definitiva antes del alta: el asistente guarda el origen con el que abres el navegador, y cambiar después el puerto o el dominio impide iniciar sesión hasta que ejecutes [`configure-google`](../packaging/standalone/README.es.md#cambiar-de-cliente-de-correo-o-de-dirección) con la dirección nueva.

### Elegir el proveedor

La búsqueda usa el modelo Multilingual E5 Small en la CPU y no necesita ningún proveedor. Deja **Generación de texto** desactivada para trabajar solo con recuperación. Si activas respuestas o extracción, las dos comparten el modelo que elijas.

| Opción | Qué introducir |
|---|---|
| Servidor compatible | URL base con la ruta de API, por ejemplo `http://host.docker.internal:8080/v1`, e ID de modelo. Si usas clave, exige HTTPS |
| OpenAI | Clave de API y modelo que admita Chat Completions y esquemas JSON |
| Anthropic | Clave de API y modelo Claude con uso de herramientas |
| OpenCode Cloud | Clave de Console e ID de pago sin prefijo que admita Chat Completions y `json_schema` |

Las respuestas envían al proveedor la pregunta y las fuentes seleccionadas. La extracción le envía el texto de la captura. El alta no hace llamadas de pago, así que no comprueba saldo ni compatibilidad: prueba la primera respuesta con datos de ejemplo. La clave queda en el volumen privado `provider`, sin cifrado de aplicación.

## Configuración del despliegue avanzado

El servidor son `memory-api` y `memory-worker`; [kairos-mcp](#kairos-mcp) (`memory-mcp`) tiene su propia configuración mínima. Todo se declara en `docker-compose.yml` y se ajusta con `.env`.

### Archivos que se conservan

| Archivo | Uso | ¿Se publica en Git? |
|---|---|---|
| `docker-compose.yml` | Única definición de servicios, redes, volúmenes y secretos de la distribución | Sí |
| `.env.example` | Plantilla sin credenciales para una instalación | Sí |
| `.env` | Preferencias de esta instalación | No |
| `.private/memory-platform.env` | Referencia privada generada al directorio de secretos; la utiliza el despliegue | No |
| Directorio de secretos externo | Contraseña de PostgreSQL, DSN y secreto del cliente de Google | No |

Define `MEMORY_SECRETS_DIR` antes de usar Docker Compose, también para `docker compose config`. Elige un directorio privado fuera del repositorio y de carpetas sincronizadas. El despliegue resuelve los enlaces y rechaza una ubicación insegura con `secrets_dir_unsafe` antes de empezar. Reconoce OneDrive, Dropbox, Google Drive (también My Drive, Mi unidad y las unidades compartidas) e iCloud Drive, por su nombre y por la configuración de esas aplicaciones en el equipo.

El script lee `.env` y después `.private/memory-platform.env`. Si el directorio de secretos ya está configurado, pasar otra ruta por `--secret-dir` provoca un rechazo: no se sustituyen credenciales. Borrar la carpeta del código no es motivo para borrar volúmenes ni secretos.

### Acceso desde el portal

La [guía de identidad](identity.es.md) explica cómo gestionar personas, proyectos y claves. El portal obtiene de `GET /v1/auth/me` las acciones disponibles y los permisos que puedes delegar. Para configurar una clave en un cliente externo, usa el origen que copia **Proyecto → Conectar agente**. La entrada web dirige `/mcp/` a kairos-mcp y `/v1/` a la API.

## Configuración de Google en `memory-api`

Las personas entran solo con Google. En el paquete rápido estos datos se dan durante la instalación; sigue [Instalar el servidor](server-install.es.md). En el despliegue avanzado son variables de `memory-api`:

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_PUBLIC_URL` | Vacía | Origen público fijo, por ejemplo `https://kairos.example.com`. `localhost` y `127.0.0.1` se declaran con HTTP; cualquier otro nombre, con HTTPS. Puede incluir puerto. Se eliminan la barra final y el puerto habitual del esquema (`:443` con HTTPS, `:80` con HTTP). Se rechazan credenciales, rutas, consultas y fragmentos. De él salen los [metadatos de OAuth](#metadatos-de-oauth) |
| `MEMORY_OIDC_GOOGLE_CLIENT_ID` | Vacía | Identificador público del cliente web de Google, por ejemplo `123-abc.apps.googleusercontent.com` (ficticio) |
| `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE` | Sin ruta fuera de Compose | Compose fija `/run/secrets/memory_google_client_secret` solo en la API. Es la ruta dentro del contenedor |
| `MEMORY_OIDC_ALLOWED_DOMAINS` | Vacía | Dominios de Google Workspace que pueden entrar, separados por comas, por ejemplo `example.com`. Se compara con el dominio (`hd`) que declara Google, exacto y sin subdominios. Una cuenta de Gmail no tiene dominio, así que queda fuera. Vacía: sin restricción. Un valor inválido detiene el arranque |

Pon `MEMORY_PUBLIC_URL` y `MEMORY_OIDC_GOOGLE_CLIENT_ID` en `.env`. En la consola de Google registra como URI de redirección ese origen más `/oauth/google/callback`, por ejemplo `https://kairos.example.com/oauth/google/callback`. Una URL inválida detiene el arranque con un error que nombra la variable.

La entrada con Google termina siempre en `MEMORY_PUBLIC_URL`, así que ese origen también debe estar en `MEMORY_ALLOWED_ORIGINS`. Si alguien abre el portal en otro host permitido (por ejemplo `localhost` cuando la URL pública usa `127.0.0.1`), el botón le lleva a la URL pública y allí lo pulsa otra vez.

**El secreto va en un fichero.** Guárdalo en `google_client_secret` dentro de `MEMORY_SECRETS_DIR`, solo el valor, en una línea de texto UTF-8 sin BOM. Usa un gestor de secretos o un editor privado: no lo pegues en comandos, variables de entorno ni archivos de Compose. Si el fichero falta, `deploy-memory.py` y `memory-admin.py prepare` crean uno vacío; si existe, conservan su valor. Para ponerlo más tarde o rotarlo, sustituye el fichero y vuelve a desplegar la API.

**Permisos.** En Linux usa un directorio exclusivo del propietario (`0700`). Con el secreto puesto, el despliegue se detiene si no lo es; con el fichero vacío solo avisa. El despliegue deja el fichero en solo lectura (`0444`) para que el usuario del contenedor (UID 10001) pueda leerlo. En Windows restringe la ACL del directorio al propietario y permite el acceso de Docker Desktop.

**Sin Google nadie entra en el portal.** La API arranca igual, pero si falta el origen, el identificador o un secreto válido, **Entrar con Google** responde 503 `oidc_not_configured`. Las sesiones abiertas duran hasta su caducidad y las claves de API siguen funcionando.

**Salida a Internet.** `memory-api` no sale directamente: habla con Google a través de `memory-egress`, un proxy que solo admite `accounts.google.com`, `oauth2.googleapis.com` y `www.googleapis.com`, más los hosts que añadas con `MEMORY_OAUTH_CIMD_HOSTS` y `MEMORY_ALERT_WEBHOOK_HOST`. El Compose lo configura solo; ver [operaciones](operations-access.es.md#salida-hacia-google).

### Metadatos de OAuth

Un cliente OAuth averigua dónde entrar con tres documentos públicos, que no piden credencial: `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp` y `/.well-known/oauth-authorization-server`. Todas sus direcciones salen de `MEMORY_PUBLIC_URL`, nunca de la petición. Mientras esté vacía, los tres responden 404. Cualquier otra ruta de `/.well-known/` también es un 404.

Cada 401 de `/v1` y de `/mcp/` lleva la cabecera `WWW-Authenticate: Bearer resource_metadata="…"`, que envía al cliente a esos documentos, y añade `error="invalid_token"` cuando llegó un token. El cuerpo no cambia. Sin `MEMORY_PUBLIC_URL`, la cabecera no nombra ningún documento.

Un token emitido por OAuth (`mpo_`) solo vale en la dirección para la que se emitió: `MEMORY_PUBLIC_URL` o esa dirección más `/mcp`. En cualquier otra es un token desconocido. Si cambias la dirección, cada aplicación tiene que conectarse de nuevo. Los tokens de CI y las claves `mp_` no dependen de ella.

### Aplicaciones OAuth

Una aplicación necesita un identificador antes de pedir acceso a un usuario. `kairos-mem` tiene uno fijo. Las demás se registran solas en `POST /oauth/register` (RFC 7591), sin credencial, o usan la dirección de un documento que publican (CIMD). Ninguna de las dos cosas da acceso.

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_OAUTH_DCR` | `1` | `0` cierra el registro: la ruta responde 404 y los metadatos no la anuncian. Las aplicaciones ya registradas se quedan |
| `MEMORY_OAUTH_CIMD_HOSTS` | Vacía | Hosts cuyos documentos puede descargar el servidor, separados por comas y con nombres exactos. Vacía: ninguno, y los metadatos lo dicen. Un valor no válido detiene el arranque |
| `MEMORY_OAUTH_REDIRECT_HOSTS` | Vacía | Hosts a los que una aplicación puede devolver el navegador, separados por comas, por ejemplo `app.example.com`. Nombres exactos, con HTTPS en su puerto habitual. Vacía: solo el equipo del usuario (`http://127.0.0.1`, `http://[::1]` y `http://localhost`, con cualquier puerto). Un valor no válido detiene el arranque |

- **Qué se admite.** Solo aplicaciones públicas (`token_endpoint_auth_method: none`), hasta 10 direcciones de vuelta (2.048 caracteres en total, y ninguna con `code`, `state`, `iss` o `error` en su consulta) y un nombre de hasta 120 caracteres, con alguna letra o cifra y sin caracteres invisibles. Lo demás recibe 400 `invalid_redirect_uri` o `invalid_client_metadata`. De los `grant_types`, el servidor se queda con los que da e ignora el resto, como `refresh_token`.
- **Cursor.** Según su documentación, registra a la vez dos direcciones de vuelta: una en el equipo del usuario y `https://www.cursor.com/agents/mcp/oauth/callback`. El servidor rechaza el registro entero (400 `invalid_redirect_uri`) si una de ellas no está permitida, así que Cursor necesita `MEMORY_OAUTH_REDIRECT_HOSTS=www.cursor.com`. Con ese host, cualquier aplicación que se registre puede pedir volver a ese sitio; la página del portal enseña a dónde vuelve. Probado con un registro como ese, no con un Cursor real.
- **Límites.** 30 registros por hora e IP; 30 accesos (`/oauth/authorize`), 60 canjes (`/oauth/token`), 60 revocaciones (`/oauth/revoke`) y 30 códigos para un [equipo sin navegador](identity.es.md#5-alta-de-integración) (`/oauth/device_authorization`) por minuto e IP; después, 429 con `Retry-After`. Mientras espera, ese equipo pregunta en `/oauth/token` con un límite propio, 300 por minuto e IP. Un usuario que escribe cinco códigos erróneos en 15 minutos recibe 429 `too_many_codes` en los siguientes, y no se le detiene nada más. OpenCode gasta dos registros en cada entrada. El servidor descarga como máximo 5 documentos por minuto para cada IP, y 30 en total.
- **Limpieza.** Las que nunca obtuvieron un token se borran a los 30 días: lo hacen [`prune-tables`](operations-tuning.es.md) y, de 20 en 20, cada registro nuevo. Puede haber 100 de esas por cada IP y 10.000 en total. Cuando no queda sitio, un registro nuevo ocupa el de la más antigua que tenga más de un día y ninguna entrada en curso; si no hay ninguna, recibe 429 (la IP) o 503 (el total), con `Retry-After`. `prune-tables` no hace sitio antes de los 30 días. `kairos-mem`, los documentos y las aplicaciones que ya se usan siguen funcionando.
- **Documentos (CIMD).** El servidor descarga `https://<host>/<ruta>` solo si el host está en la lista, a través de [`memory-egress`](operations-access.es.md#salida-hacia-google), que rechaza las direcciones privadas. No sigue redirecciones y admite como máximo 5 KB y 5 segundos. El `client_id` del documento tiene que ser su propia dirección. La copia dura lo que diga su host, entre 5 minutos y 24 horas. Un documento que no es válido, o que su host dice que ya no tiene (404 o 410), deja fuera a su aplicación. Mientras un documento no se puede descargar (su host no responde o da cualquier otra respuesta, como el 403 de un cortafuegos, o el límite está agotado), una copia caducada sirve hasta 24 horas después de su descarga; si no la hay, el usuario ve que Kairos no puede responder ahora.
- **Antes de rellenar `MEMORY_OAUTH_CIMD_HOSTS`.** El anuncio es para todos: Claude Code y Codex pasan a usar su documento, y se queda fuera el que no tenga su host en la lista. Pon los hosts de los dos, `claude.ai,chatgpt.com`, y deja `MEMORY_OAUTH_DCR` activo para OpenCode, que solo se registra. Con solo uno de los dos, el servidor escribe al arrancar el aviso `oauth_cimd_host_missing` en su registro, con el host que falta en `code`.
- **Si vacías `MEMORY_OAUTH_CIMD_HOSTS` después de haberla usado.** Claude Code sigue usando el identificador que tenía, y no entra cuando tiene que volver a pedir acceso. Cada usuario tiene que cerrar la sesión del servidor MCP de Kairos en Claude Code y volver a entrar: entonces se registra solo, si `MEMORY_OAUTH_DCR` está activo.
- **El token.** El usuario elige los proyectos, el nivel y 90, 180 o 365 días. No hay token de renovación: cuando caduca, la aplicación vuelve a pedirlo. El código que lleva el navegador de vuelta sirve una vez, durante 60 segundos; si alguien lo usa otra vez, el token deja de valer. La aplicación puede terminar su propio token en `/oauth/revoke`, y el usuario puede revocarlo como una clave.
- **Si una aplicación muestra «Kairos no conoce esta aplicación».** Su registro se borró, o se vació `MEMORY_OAUTH_CIMD_HOSTS`. Cierra la sesión del servidor MCP de Kairos en ese programa y vuelve a conectarlo: se registra otra vez.
- **Si muestra «Kairos no admite esta aplicación en este servidor».** El host de su documento no está en `MEMORY_OAUTH_CIMD_HOSTS`. Volver a conectar no cambia nada: quien administra el servidor tiene que añadir el host.

## Opciones disponibles en `.env`

Son las opciones que más se cambian. El Compose las lee de `.env`: después de cambiarlas vuelve a desplegar los servicios; no basta con recargar el navegador.

| Variable | Valor por defecto | Significado |
|---|---|---|
| `MEMORY_SECRETS_DIR` | Obligatoria, por ejemplo `C:/docker-secrets/knowledge-memory` | Carpeta externa de secretos. En Linux, una ruta del servidor |
| `MEMORY_ALLOWED_ORIGINS` | `http://127.0.0.1:5173,http://localhost:5173` | Orígenes exactos separados por comas, sin rutas ni barra final |
| `MEMORY_COOKIE_SECURE` | `0` | Pon `1` con HTTPS. Un origen remoto exige HTTPS y este valor. La cookie de sesión se llama entonces `__Host-memory_session`; sin él, `memory_session` |
| `MEMORY_EMBEDDING_MODEL` | `nomic-embed-text` | Modelo de embeddings. Sus vectores deben ser compatibles con los índices existentes |
| `OLLAMA_UPSTREAM` | `host.docker.internal:11434` | Destino `host:puerto` al que conecta el proxy interno de Ollama |
| `OLLAMA_ALLOW_CHAT` | `0` | Con `0`, el proxy solo deja pasar `/api/embed` y `/api/version`; el resto recibe 403. Con `1`, también `/api/chat` |
| `MEMORY_LLM_MODEL` | Sin valor | Modelo de lenguaje para extracción y respuestas generadas |
| `MEMORY_EXTRACT_ENABLED` | `0` | Extracción de aprendizajes en el servidor (`0` o `1`) |
| `MEMORY_CORPUS_ANSWER` | `off` | Respuestas generadas de corpus (`on` u `off`) |
| `MEMORY_MOUNT_MCP` | `1` | El [MCP interno en desuso](integration.es.md#el-mcp-interno-en-desuso-se-retira-en-la-100) de `memory-api`. Está en desuso desde la 0.4.0 y se retirará en la 1.0.0. Con `0` no se monta y `/mcp` de la API responde 404. No afecta a `/mcp/` del portal, que sirve kairos-mcp |

Cambiar el modelo de embeddings no convierte los vectores ya guardados: planifica y comprueba una migración del índice antes de hacerlo. El proxy de Ollama no inicia sesión ni descarga modelos; el proveedor debe tenerlos preparados.

### Servidor sin modelo de lenguaje

Por defecto el servidor solo usa el modelo de embeddings: ni extrae ni genera texto. Tres variables lo gobiernan:

- **`MEMORY_EXTRACT_ENABLED=0`.** Un evento con `generate: true` se acepta con 202, se guarda tal cual y no crea trabajo `extract`; el recibo añade `extraction: "disabled"`. Los trabajos `extract` que ya estaban en cola quedan `failed` con `error_code` `extraction_disabled`, sin llamar a ningún proveedor. Si activas la extracción más adelante, `POST /v1/jobs/{id}/retry` los devuelve a la cola.
- **`MEMORY_CORPUS_ANSWER=off`.** `corpus_answer` sigue en la lista de herramientas, pero una petición nueva responde `corpus_answer_disabled`. `corpus_answer_status` sigue leyendo las respuestas guardadas. Repetir un `request_id` guardado con la misma petición y el mismo `MEMORY_LLM_MODEL` devuelve su respuesta; con otra petición u otro modelo es un conflicto.
- **`MEMORY_LLM_MODEL` sin valor.** Es obligatorio solo si activas una de las dos anteriores: sin él, `memory-api` y `memory-worker` no arrancan y el mensaje nombra la variable.

Si activas alguna de las dos funciones, pon también `OLLAMA_ALLOW_CHAT=1`: sin ello el proxy interno responde 403 a `/api/chat`. Un valor distinto de los admitidos impide arrancar.

El portal muestra estos valores, en solo lectura, en **Diagnóstico → Salud**. Para cambiarlos, edita `.env` y vuelve a desplegar. En el paquete rápido no son variables: un administrador pide el cambio en ese panel y lo aplica [`reconfigure`](../packaging/standalone/README.es.md#cambiarla-después-del-alta).

## Opciones avanzadas de los procesos

Las interpreta `server/memory_platform/config.py`. Los valores por defecto sirven para la mayoría de las instalaciones. Un valor inválido o fuera del rango que indica cada tabla impide arrancar y el mensaje nombra la variable, salvo que se diga otra cosa.

### Qué variables llegan a los contenedores

Pon el valor en `.env` y [recrea el servicio](operations-tuning.es.md#cómo-cambiar-un-valor). El Compose pasa cada variable solo a los servicios que la leen:

| Variables | Servicio |
|---|---|
| Las de [`.env`](#opciones-disponibles-en-env), `MEMORY_INVITE_TTL`, `MEMORY_EMBED_BATCH`, `MEMORY_EMBED_BATCH_TIMEOUT`, `MEMORY_EMBED_JOB_MAX_TIMEOUT`, `MEMORY_CHUNK_*`, `MEMORY_VECTOR_*`, `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`, `MEMORY_FUSION_*`, `MEMORY_ABSTAIN_*`, `MEMORY_METRICS` y `MEMORY_LOG_LEVEL`, salvo las de las filas de abajo | Todos los del servidor; `MEMORY_LOG_LEVEL`, también `memory-alerts` |
| `MEMORY_ARCHIVE_AFTER_DAYS`, `MEMORY_PROVIDER_TIMEOUT`, `MEMORY_POOL_*`, `MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS` y `MEMORY_TCP_*` | `memory-api` y `memory-worker` |
| Las de Google, `MEMORY_OAUTH_DCR`, `MEMORY_OAUTH_REDIRECT_HOSTS`, `MEMORY_SESSION_TTL`, `MEMORY_REQUEST_TIMEOUT`, `MEMORY_MAX_BODY_BYTES`, `MEMORY_EMBED_QUERY_*`, `MEMORY_LOGIN_*`, `MEMORY_TRUSTED_PROXIES`, `MEMORY_PROJECTS_PER_USER` y todas las de [límites de peticiones](#límites-de-peticiones-cuota-y-flujos) | `memory-api` |
| `MEMORY_OAUTH_CIMD_HOSTS` | `memory-api` y `memory-egress` |
| `MEMORY_LEASE_SECONDS`, `MEMORY_MAX_ATTEMPTS`, `MEMORY_WORKER_*` y `MEMORY_EMBED_WORKER_TIMEOUT` | `memory-worker` |
| `MEMORY_RETENTION_*_DAYS` | `memory-admin` y `memory-backup` |
| `MEMORY_PRUNE_VECTORS_DAYS` | `memory-api`, `memory-worker`, `memory-admin` y `memory-backup` |
| `MEMORY_BACKUP_*` | `memory-backup` |
| `MEMORY_PROBE_URL`, `MEMORY_PROBE_INTERVAL`, `MEMORY_PROBE_TIMEOUT` y `MEMORY_QUEUE_STUCK_SECONDS` | `memory-admin` y `memory-probe`; la última, también `memory-alerts` |
| `MEMORY_ALERT_WEBHOOK_URL`, `MEMORY_ALERT_NAME` y `MEMORY_ALERT_REMINDER_HOURS` | `memory-alerts` |
| `MEMORY_ALERT_WEBHOOK_HOST` | `memory-alerts` y `memory-egress` |
| `OLLAMA_UPSTREAM` y `OLLAMA_ALLOW_CHAT` | Solo `ollama` |
| `MEMORY_PUBLIC_URL` | `memory-api` y `memory-mcp` |
| `MEMORY_ALLOWED_ORIGINS` | Todos los del servidor, y `memory-mcp` |
| `KAIROS_API_TIMEOUT`, `KAIROS_MAX_BODY_BYTES` y `KAIROS_VALIDATION_THREADS` | `memory-mcp` |

**Hasta la 0.8.0, muchas de estas no hacían nada en `.env`.** Si escribiste alguna y la olvidaste, cuenta a partir de la versión siguiente. Revisa las tuyas antes de actualizar:

- **Una `MEMORY_RETENTION_*_DAYS` borra datos.** El siguiente `prune-tables`, o `backup-cycle --prune-tables`, borra las filas más antiguas que tu valor, y no se puede deshacer. Quita la variable si no lo quieres, o mira antes cuánto borraría:

  ```bash
  docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
  ```

- **Un valor fuera de rango impide arrancar.** `deploy-memory.py` los comprueba antes de migrar y nombra el que está mal.

**Las `MEMORY_BACKUP_*` de `.env` son solo para la copia programada.** `memory-admin` no las recibe: con ellas, una copia hecha a mano fallaría por no tener las claves públicas, o `--prune` conservaría otro número de copias. Para usar una en una copia a mano, dala con `-e`; [cifrar una copia manual](operations-backup.es.md#cifrar-una-copia-manual) tiene la orden completa.

Estas no salen de `.env`: `MEMORY_DSN_FILE`, `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE`, `MEMORY_PROJECT_MAP_FILE`, `MEMORY_OLLAMA_URL`, `MEMORY_EMBED_ENABLED`, `MEMORY_STATUS_DIR`, `MEMORY_ALERT_SECRET_FILE` y `MEMORY_ALERT_PRIVATE`, que fijan los ficheros Compose, y las rutas de la sonda, que son opciones de su orden.

En una orden suelta de `memory-admin`, `-e` manda sobre `.env`:

```bash
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-admin prune-tables --dry-run
```

### Base, sesiones y proveedores

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_DSN_FILE` | `/run/secrets/memory_dsn` en Compose | Archivo montado que contiene el DSN |
| `MEMORY_PROJECT_MAP_FILE` | `projects.example.json` en Compose | Mapa JSON del servidor. No sustituye los permisos de proyecto |
| `MEMORY_OLLAMA_URL` | `http://ollama:11434` | URL del proveedor. En Compose es el proxy interno y el valor es fijo |
| `MEMORY_SESSION_TTL` | `43200` segundos (60 a 31536000) | Duración de una sesión del portal (12 horas) |
| `MEMORY_REQUEST_TIMEOUT` | `30` segundos (0,1 a 3600) | Plazo de una búsqueda. La entrada web corta cualquier petición a los 45 segundos, así que un valor mayor no cambia nada allí |
| `MEMORY_PROVIDER_TIMEOUT` | `180` segundos (0,1 a 3600) | Plazo del modelo de lenguaje. Las respuestas de corpus lo limitan a 180 segundos como máximo |
| `MEMORY_MAX_BODY_BYTES` | `262144` bytes (1024 a 104857600) | Tamaño máximo de un cuerpo HTTP. Es también el límite de la entrada web, así que un valor mayor no cambia nada allí |

### Archivo de memorias sin uso

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_ARCHIVE_AFTER_DAYS` | `180` días (0, o de 90 a 365) | Días sin que nadie la cite ni la abra tras los que una memoria se propone para el archivo. `0` no propone nada; se puede seguir archivando a mano y decidir lo que ya estaba propuesto |
| `MEMORY_PRUNE_VECTORS_DAYS` | `7` días (0 a 36500) | Días desde que se calculó un vector tras los que el worker lo borra, **solo si ya no es de nada vigente**. `0` no borra ninguno. No se pierde ningún texto: [cómo funciona](operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie) |

Kairos solo propone, una vez al día, y solo en los proyectos cuyos clientes envían lo que inyectan y citan. Decide una persona: mira [la cola de revisión](integration.es.md#archivar-lo-que-nadie-usa).

### Trabajos del worker

Lo que ocurre cuando la base cae está en [operaciones](operations-tuning.es.md#el-trabajador-y-sus-reintentos).

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_LEASE_SECONDS` | `240` segundos (1 a 86400) | Tiempo que el worker tiene concedido un trabajo antes de que vuelva a la cola |
| `MEMORY_MAX_ATTEMPTS` | `3` (1 o más) | Intentos de un trabajo. Si su concesión caduca y ya gastó todos, pasa a `failed` con `attempts_exhausted`. No reintenta respuestas generadas de corpus |
| `MEMORY_WORKER_WRITE_RETRY_SECONDS` | El de `MEMORY_LEASE_SECONDS` (1 a 86400) | Tiempo durante el que el worker repite la escritura de un resultado tras un fallo de la base, con un máximo de 5 fallos seguidos. Después suelta el trabajo (`job_write_abandoned`), que vuelve a la cola. Si esperas caídas largas, sube `MEMORY_LEASE_SECONDS` |
| `MEMORY_WORKER_DB_BACKOFF_MAX` | `60` segundos (1 a 3600) | Espera máxima entre dos intentos mientras la base no responde: crece 1, 2, 4… segundos hasta este tope |
| `MEMORY_WORKER_LANES` | `2` (1 o 2) | Trabajos que hace el worker a la vez. Con `2`, un carril hace las extracciones y el otro todo lo demás, así que una memoria nueva no las espera. Con `1`, un solo trabajo, del tipo que sea. [Cuándo elegir `1`](operations-tuning.es.md#uno-o-dos-carriles) |

### Conexiones y plazos de la base

API y worker tienen un pool cada uno; `admin` conecta sin pool. Cómo se clasifica cada fallo está en [operaciones](operations-tuning.es.md#conexiones-y-plazos-de-la-base).

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_POOL_MIN` | `1` (1 a `MEMORY_POOL_MAX`) | Conexiones que cada pool mantiene abiertas |
| `MEMORY_POOL_MAX` | `10` (1 a 100) | Máximo de conexiones de cada pool. Una búsqueda híbrida usa hasta 3 a la vez. Si lo subes, comprueba `max_connections` de PostgreSQL: API y worker suman hasta el doble de este valor |
| `MEMORY_POOL_TIMEOUT` | `5` segundos (0,1 a 300) | Espera máxima por una conexión libre. Agotada con la base sana, la API responde 503 `store_busy`; si la base no contesta, 503 `service_unavailable`. Debe diferir de `MEMORY_CONNECT_TIMEOUT` en al menos 1 segundo |
| `MEMORY_CONNECT_TIMEOUT` | `3` segundos (2 a 120, enteros) | Plazo para abrir una conexión |
| `MEMORY_STATEMENT_TIMEOUT_MS` | `15000` en la API y `30000` en el worker (100 a 3600000) | Plazo de cada consulta. Con un valor, el mismo en los dos. Una consulta cancelada es 503 `store_timeout`. No afecta a `admin` ni a la búsqueda vectorial y de trigramas, que fijan el suyo |
| `MEMORY_TCP_KEEPALIVES_IDLE` | `30` segundos (1 a 7200) | Inactividad tras la que se comprueba si la conexión sigue viva |
| `MEMORY_TCP_KEEPALIVES_INTERVAL` | `10` segundos (1 a 600) | Intervalo entre comprobaciones sin respuesta |
| `MEMORY_TCP_KEEPALIVES_COUNT` | `3` (1 a 20) | Comprobaciones fallidas tras las que se da por muerta (unos 60 segundos en total por defecto) |
| `MEMORY_TCP_USER_TIMEOUT_MS` | `30000` ms (1000 a 3600000) | Cuánto puede quedar un dato enviado sin confirmar antes de cortar la conexión |

### Inicio de sesión e invitaciones

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_LOGIN_MAX_FAILURES` | `10` (1 a 1000) | Entradas con Google rechazadas desde una misma IP que la bloquean: el siguiente intento recibe 429 `rate_limited` con `Retry-After`. El bloqueo es por IP, nunca por usuario, y una entrada correcta no borra los fallos |
| `MEMORY_LOGIN_WINDOW` | `900` segundos (60 a 86400) | Ventana en la que cuentan esos fallos |
| `MEMORY_LOGIN_IPV6_PREFIX` | `64` (32 a 128) | Las direcciones IPv6 que comparten estos bits comparten el bloqueo. IPv4, IPv4-mapped, 6to4 y Teredo cuentan por su dirección IPv4 |
| `MEMORY_INVITE_TTL` | `259200` segundos, 72 horas (300 a 2592000) | Vigencia de una invitación y de un vínculo creado con `link-identity`. Cambiarla no altera los que ya existen |
| `MEMORY_PROJECTS_PER_USER` | `10` (0 a 10000; `0` lo desactiva) | Proyectos no personales que puede tener en propiedad quien no es administrador general. El siguiente recibe 409 `project_quota_exceeded`, también al aceptar una transferencia |

### Límites de peticiones, cuota y flujos

Protegen el servidor de un cliente que insiste demasiado. Qué debe hacer el cliente está en [Reintentar tras un 429](integration.es.md#reintentar-tras-un-429); cómo diagnosticarlos, en [operaciones](operations-troubleshooting.es.md#respuestas-429).

- **Quién comparte límite.** Cada sesión del portal tiene el suyo. Una clave lo comparte con sus sucesoras de rotación. Los dos límites por usuario suman todas las sesiones y claves de la persona.
- **Fichas.** Cada credencial tiene un cubo de fichas en la memoria de `memory-api`. Cada petición gasta una y las fichas se reponen con el tiempo. Sin fichas, 429 `rate_limited`.
- **Exentas.** `/health/*`, `/metrics` y el inicio y cierre de sesión. `GET /v1/auth/me` tiene un cubo propio.
- **Por clave.** `admin set-key-limits` da a una clave sus propios valores.

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_RATE_LIMIT_PER_MINUTE` | `160` (0 a 1000000; `0` lo desactiva) | Fichas que se reponen por minuto |
| `MEMORY_RATE_LIMIT_BURST` | `60` (0 a 1000000; `0` lo desactiva) | Tamaño del cubo: peticiones seguidas antes de esperar |
| `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE` | `12` (0 a 1000000; `0` lo desactiva) | Fichas por minuto del cubo de `GET /v1/auth/me`, que usa kairos-mcp para comprobar la clave |
| `MEMORY_RATE_LIMIT_AUTH_ME_BURST` | `12` (0 a 1000000; `0` lo desactiva) | Tamaño de ese cubo |
| `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` | `32768` bytes (0 a 1048576; `0` lo desactiva) | Una escritura gasta una ficha más por cada bloque entero de este tamaño (una de 262.144 bytes gasta 9), sin pasar de la ráfaga. Las lecturas gastan una |
| `MEMORY_LARGE_BODY_CONCURRENCY` | `1` (0 a 1000; `0` lo desactiva) | Escrituras de 32 KiB o más que la API atiende a la vez, entre todas las credenciales. Otra espera hasta 1 segundo y después recibe 429 `rate_limited` con `Retry-After: 2`. No lo subas para ganar rendimiento: la redacción de textos grandes usa toda la CPU del proceso, y un hueco más retrasa las lecturas de los demás |
| `MEMORY_WRITE_QUOTA_PER_DAY` | `9000` (0 a 2147483647; `0` la desactiva) | Escrituras de una clave por día UTC. No se aplica a las sesiones del portal. Agotada, 429 `quota_exceeded` hasta las 00:00 UTC; las lecturas siguen. Ver [cuota durante la rotación](operations-access.es.md#claves-que-comparten-límite) |
| `MEMORY_WRITE_QUOTA_BATCH` | `32` (1 a 10000) | Cada cuántas escrituras se guarda la cuenta en la base. También se guarda al agotarse la cuota, cada minuto y en una parada ordenada. Tras una caída brusca pueden perderse hasta las escrituras de un lote |
| `MEMORY_STREAMS_PER_CREDENTIAL` | `4` (0 a 10000; `0` lo desactiva) | Flujos de actividad abiertos a la vez por una credencial. El portal abre uno por cada pestaña que se ve y sigue la actividad de un proyecto; una pestaña oculta suelta el suyo a los 10 segundos. Por encima, 429 `too_many_streams` |
| `MEMORY_STREAMS_PER_USER` | `12` (0 a 10000; `0` lo desactiva) | Lo mismo para un usuario, sumando todas sus sesiones y claves. El límite propio de una clave no lo sube |
| `MEMORY_STREAMS_MAX` | `50` (0 a 100000; `0` lo desactiva) | Flujos simultáneos en total |
| `MEMORY_READS_PER_USER` | `3` (0 a 1000; `0` lo desactiva) | Lecturas de un usuario que la API atiende a la vez, sumando todas sus sesiones y claves. Otra espera su turno hasta 12 segundos y después recibe 429 `rate_limited` con `Retry-After: 2`. Nunca pasa de un tercio de `MEMORY_POOL_MAX` menos una, para que un usuario deje siempre conexiones a los demás: para subirlo, sube los dos |

Los rechazos se cuentan en `/metrics` como `kairos_limit_rejections_total{class, reason}`, sin clave ni usuario. El log registra `limit_rejected` con el id de la clave, como mucho una vez por minuto, credencial y motivo.

### Proxies y redes del portal

**`MEMORY_TRUSTED_PROXIES`** dice de qué proxies se cree la cabecera `X-Forwarded-For`, es decir, qué IP se registra y se bloquea.

- **Por defecto**, en Compose, son nginx y la pasarela de entrada: `10.245.237.2/32,10.245.237.9/32`. Fuera de Compose está vacía y vale la IP de la conexión.
- **Un valor tuyo sustituye la lista completa.** Usa las direcciones concretas de tus proxies. Se admiten redes CIDR alineadas de /24 o más estrechas en IPv4 y de /64 o más estrechas en IPv6.
- **Cómo elige.** Recorre hasta 16 saltos desde la derecha y toma la primera IP que no está en la lista. Si no puede decidir, usa la IP de la conexión.
- **Los errores posibles.** Si incluyes a clientes, pueden elegir su IP registrada y escapar del bloqueo. Si omites al proxy, todos sus clientes comparten la suya. No pongas la subred entera de `portal-edge`.
- **Límite conocido.** Con el valor por defecto, un proceso del propio servidor que conecte a `127.0.0.1:5173` puede elegir su IP. Es aceptable en un VPS sin otros usuarios locales.

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_TRUSTED_PROXIES` | `10.245.237.2/32,10.245.237.9/32` | Proxies cuya `X-Forwarded-For` cuenta, con las reglas de arriba |
| `MEMORY_PORTAL_SUBNET`, `MEMORY_PORTAL_GATEWAY`, `MEMORY_PORTAL_WEB_IP`, `MEMORY_PORTAL_API_IP` | `10.245.237.0/29`, `10.245.237.1`, `10.245.237.2`, `10.245.237.3` | Red interna `portal-api`, entre nginx y la API |
| `MEMORY_PORTAL_EDGE_SUBNET`, `MEMORY_PORTAL_EDGE_GATEWAY` | `10.245.237.8/29`, `10.245.237.9` | Red de entrada `portal-edge`, por donde llega tu proxy HTTPS |

Si se solapan con otra red de Docker o del servidor, elige segmentos libres y fija direcciones distintas dentro de ellos. Recrea `memory-api` y `memory-web`, y revisa tu lista de confianza si la tienes.

### Embeddings y fragmentos

Cómo se parten los textos largos está en [operaciones](operations-tuning.es.md#búsqueda-y-fragmentos).

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_EMBED_ENABLED` | `1`, fijo en Compose | Indexación semántica |
| `MEMORY_EMBED_QUERY_TIMEOUT` | `10` segundos (0,1 a 3600) | Plazo de los embeddings de una búsqueda. Déjalo por debajo de 12 segundos: la búsqueda conserva su turno mientras tanto (`MEMORY_READS_PER_USER`), y eso es lo que espera otra lectura del mismo usuario |
| `MEMORY_EMBED_QUERY_SLOTS` | `1` búsqueda (1 a 8) | Cuántas búsquedas a la vez piden su vector a Ollama. Más de 1 solo ayuda si Ollama atiende varias, con `OLLAMA_NUM_PARALLEL`: [búsquedas a la vez](operations-tuning.es.md#varias-búsquedas-a-la-vez). En el paquete rápido no existe |
| `MEMORY_EMBED_QUERY_CACHE_SECONDS` | `300` segundos (0 a 3600) | Tiempo durante el que una búsqueda igual de la misma persona, con la misma aplicación, no vuelve a calcular su vector. `0` lo calcula siempre |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` segundos (0,1 a 3600) | Plazo de un embedding de texto único en el worker |
| `MEMORY_EMBED_BATCH` | `8` (1 a 64) | Fragmentos por petición a `/api/embed` |
| `MEMORY_EMBED_BATCH_TIMEOUT` | `60` segundos (1 a 600) | Plazo de cada lote |
| `MEMORY_EMBED_JOB_MAX_TIMEOUT` | `900` segundos (1 a 3600; no menor que el de un lote) | Tope de las peticiones de fragmentos de un trabajo. El trabajo entero puede durar algo más: hasta 1.030 segundos con los valores por defecto |
| `MEMORY_CHUNK_CHARS` | `1500` (200 a 6000) | Tamaño de un fragmento, en caracteres |
| `MEMORY_CHUNK_OVERLAP` | `200` | Solape entre fragmentos; menos de la mitad de `MEMORY_CHUNK_CHARS` |
| `MEMORY_CHUNK_MAX` | `200` (1 a 500) | Fragmentos por recurso. Un texto que lo supera lo declara en el recibo (`chunks_truncated`) |
| `MEMORY_VECTOR_INDEXES` | `nomic-embed-text:768` | Pares `modelo:dimensiones`, separados por comas, con índice HNSW (1 a 2.000 dimensiones). Vacío es lo mismo que el valor por defecto. Para no tener ningún índice, y todo por la ruta exacta, escribe una sola coma: `,` |
| `MEMORY_VECTOR_EXACT_FALLBACK_MS` | `1500` (1 a 600000) | Tope de la comprobación exacta que sigue a una respuesta corta del índice. Ver [Búsqueda vectorial](#búsqueda-vectorial-pgvector) |
| `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM` | `256MB` | Memoria con la que `admin migrate` construye los índices HNSW, por ejemplo `1GB` |

El paquete rápido usa sus propios valores: E5 Small de 384 dimensiones, lotes de 4 y fragmentos de 750 caracteres con 110 de solape.

### Registro y métricas del servidor

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_METRICS` | `internal` | Quién puede leer `GET /metrics`. `internal`: solo peticiones que no llegan por un proxy. `admin`: una credencial de administrador. `off`: nadie. nginx nunca lo publica |
| `MEMORY_LOG_LEVEL` | `INFO` | Nivel de los logs JSON propios (`DEBUG`, `INFO`, `WARNING` o `ERROR`; otro valor equivale a `INFO`). Las librerías nunca bajan de `INFO`, porque en `DEBUG` una de ellas escribiría las consultas |

Ver [observabilidad](operations-monitoring.es.md#registros).

### Retención de tablas

**Hasta la 0.8.0 no hacían nada en `.env`; ahora borran.** Ninguna de estas tablas se borra sola, a diferencia de [los vectores que ya no usa nadie](operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie). Estas variables valen cuando ejecutas `admin prune-tables` o `backup-cycle --prune-tables`. Admiten de 1 a 36500 días. Un valor inválido detiene la orden con código 2 sin borrar nada; la API y el worker siguen arrancando. Lee [operaciones](operations-tuning.es.md#borrar-datos-antiguos-prune-tables) antes de usarlas.

| Variable | Por defecto | Qué borra |
|---|---|---|
| `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` | `30` días | Intentos de inicio de sesión |
| `MEMORY_RETENTION_WEB_SESSIONS_DAYS` | `30` días | Sesiones del portal caducadas o revocadas, nunca una viva |
| `MEMORY_RETENTION_AUDIT_EVENTS_DAYS` | `365` días | Auditoría |
| `MEMORY_RETENTION_JOBS_FAILED_DAYS` | `90` días | Trabajos `failed` huérfanos: los que no cita ningún recibo ni pertenecen a la versión actual de un documento o nota |
| `MEMORY_RETENTION_EVENTS_DAYS` | Sin valor: no se podan | Eventos de captura. **Cambia respuestas visibles**: `event_status`, la actividad, `get_tool_uses` y el reconocimiento de reintentos. Actívala solo si lo has decidido |

### Copias

Las leen `backup`, `verify-backup` y `backup-cycle`. Desde `.env` solo llegan a `memory-backup`; en una orden de `memory-admin`, usa `-e`. Los comandos y la restauración están en [operaciones](operations-backup.es.md#hacer-una-copia-ahora).

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_BACKUP_RECIPIENTS_FILE` | Sin valor: la copia queda en claro | Ruta, dentro del contenedor, de un fichero de claves **públicas** `age`, una por línea. En `memory-backup` es siempre `/config/recipients.txt`. En `memory-admin`, dala con `-e`, con el fichero en `/backups` o montado con `-v`. Con él, la copia se cifra y se publica como `<nombre>.age`. Un fichero ilegible, sin claves o con una clave privada detiene la copia. La clave privada no va al servidor ni al repositorio |
| `MEMORY_BACKUP_REQUIRE_ENCRYPTION` | `0` | Con `1`, `backup` falla (`backup_encryption_required`) si no hay destinatarios. `backup-cycle` los exige siempre. La copia que hace `deploy-memory.py` antes de migrar no usa ninguna de estas dos variables: queda siempre en claro, dentro del volumen |
| `MEMORY_BACKUP_KEEP` | `7` (1 a 100000) | Copias locales que conserva `backup --prune` sin `--keep N`. Nunca borra otros ficheros ni la última copia verificada |
| `MEMORY_BACKUP_DESTINATION` | Sin valor: `backup-cycle` no se ejecuta | Destino externo: `dir:<ruta absoluta>` o `rclone:<remoto>:<ruta>`. **Exclusivo de una instalación**, porque la retención borra por los manifiestos que encuentra. Solo recibe copias cifradas |
| `MEMORY_BACKUP_INTERVAL` | `24h` | Tiempo entre dos ciclos de `backup-cycle --loop`: un entero con `s`, `m`, `h` o `d`, de 1 segundo a 30 días |
| `MEMORY_BACKUP_REMOTE_KEEP` | `30` (1 a 100000) | Copias que se conservan en el destino externo. Solo se borra después de comprobar la copia recién subida |

### Copia externa programada (`memory-backup`)

Servicio opcional del perfil `backup`. En cada ciclo hace una copia cifrada, la verifica, la sube al destino, comprueba allí su sha256 y aplica la retención local y remota. No publica puertos.

```bash
docker compose --profile backup up -d memory-backup
```

| Variable de `.env` | Por defecto | Uso |
|---|---|---|
| `MEMORY_BACKUP_DESTINATION`, `MEMORY_BACKUP_INTERVAL`, `MEMORY_BACKUP_REMOTE_KEEP`, `MEMORY_BACKUP_KEEP` | Los de la tabla anterior | El Compose las pasa a este servicio |
| `MEMORY_BACKUP_REQUIRE_ENCRYPTION` | `1` en este servicio | Se niega a escribir una copia en claro |
| `MEMORY_BACKUP_CONFIG_DIR` | `./backup-config` | Directorio del servidor montado de solo lectura en `/config`: `recipients.txt` y, con `rclone:`, `rclone.conf` |
| `MEMORY_BACKUP_OFFSITE_DIR` | `./offsite` | Directorio del servidor montado en `/offsite`, para `dir:/offsite` |

**Un destino `rclone:` necesita salida a Internet**, y este servicio no la tiene. Añádela con el fichero aparte; sin él, el ciclo falla con `backup_offsite_failed`:

```bash
docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup
```

**`rclone.conf` contiene credenciales.** Debe leerlo solo el usuario del contenedor (UID 10001), nunca `644` ni `666`:

```bash
chown 10001:10001 backup-config backup-config/rclone.conf
chmod 0500 backup-config
chmod 0400 backup-config/rclone.conf
```

El directorio es de solo lectura, así que no sirve un remoto que renueve su token reescribiendo el fichero (Google Drive, Dropbox, OneDrive): caduca y el ciclo falla. Usa credenciales estáticas (S3 compatible, SFTP, B2 o WebDAV), o renueva el token en el servidor con `rclone config reconnect` y copia el fichero.

**Si algo falla**, no se borra ninguna copia local y el ciclo siguiente envía lo que falte. `kairos_backup_offsite_success` pasa a 0 en `kairos-offsite.prom`, dentro del volumen de copias; `memory-api` no lo expone. La clave privada `age` no está en ningún servicio: el servidor cifra y no puede descifrar.

### Sonda de ida y vuelta (`admin probe`)

Escribe una nota de prueba, espera a que se indexe, la busca y la retira. El servicio `memory-probe` (perfil `probe`) la repite y recibe de `.env` las cuatro primeras variables, igual que `memory-admin`. Las tres rutas son opciones de la orden. Las etapas, los códigos y el alta de su clave están en [operaciones](operations-monitoring.es.md#sonda-de-ida-y-vuelta-y-cola).

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_PROBE_URL` | `http://memory-api:8790` | Dónde responde `/v1`, sin ruta ni credenciales. Opción `--url` |
| `MEMORY_PROBE_INTERVAL` | `300` segundos (enteros, de 10 a 86400) | Espera entre el final de una ejecución de `probe --loop` y el comienzo de la siguiente |
| `MEMORY_PROBE_TIMEOUT` | `120` segundos (de 1 a 3600) | Presupuesto del recorrido. Una ejecución dura como mucho `MEMORY_PROBE_TIMEOUT` + 20 s, más la purga que sigue (como mucho 25 s en total) |
| `MEMORY_QUEUE_STUCK_SECONDS` | `900` segundos | Cuánto puede esperar el trabajo más antiguo de la cola antes de que la sonda avise con `queue_stuck`. Un valor que no es un número positivo se ignora |
| `MEMORY_PROBE_KEY_FILE` | `/backups/probe/kairos-probe.key` | Fichero con la clave de la sonda, que escribe `probe-provision`. Opción `--key-file` |
| `MEMORY_PROBE_METRICS_FILE` | `/backups/probe/kairos-probe.prom` | Fichero de métricas para Prometheus. Opción `--metrics-file`; vacío: no se escribe |
| `MEMORY_PROBE_HEARTBEAT_FILE` | `/backups/probe/kairos-probe.heartbeat` | Fichero que toca `probe --loop` y que lee el healthcheck del servicio. Opción `--heartbeat-file` |

Los presupuestos de las respuestas generadas no son variables: están en `AnswerLimits`, en `corpus_answers.py`. Consulta [respuestas sobre corpus](corpus-generated-answers.es.md).

### Avisos por webhook (`memory-alerts`)

Apagados por defecto. El servicio opcional `memory-alerts` (perfil `alerts`) avisa de los fallos a un webhook tuyo; cómo arrancarlo y qué envía está en [supervisión](operations-monitoring.es.md#avisos-por-webhook). Una dirección o un host inválidos paran este servicio y ningún otro; sin lo demás sigue, y lo registra. Ni el portal ni la API pueden leer ni cambiar nada de esto.

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_ALERT_WEBHOOK_URL` | Vacía: no avisa a nadie | Dirección del webhook, con `https://`, un nombre de host y el puerto 443. Trátala como un secreto: puede llevar un token. No aparece nunca en los registros |
| `MEMORY_ALERT_WEBHOOK_HOST` | Vacía | El host de esa dirección, como `hooks.example.com`: solo el nombre. Es el único que `memory-egress` añade para los avisos, así que recréalo si lo cambias. Si no es un nombre de host, `memory-egress` lo ignora y lo registra, y la entrada con Google sigue. Vacía con un webhook privado |
| `MEMORY_ALERT_NAME` | Vacía | Nombre de la instalación en los avisos: como mucho 60 letras, cifras, espacios, puntos, guiones o paréntesis |
| `MEMORY_ALERT_REMINDER_HOURS` | `24` | Horas entre recordatorios mientras dura el fallo, de 0 a 999. `0`: ninguno |
| `MEMORY_ALERT_SECRET_FILE` | `/run/secrets/memory_alert_webhook_secret` | La fija el Compose: es el fichero `alert_webhook_secret` de `MEMORY_SECRETS_DIR`, que tiene que existir. Vacío: sin firma. Los avisos se firman con lo que tenga: usa al menos 16 caracteres |
| `MEMORY_ALERT_PRIVATE` | Apagada | La pone `docker-compose.alert-private.yml`, para un webhook de tu red privada |

El servicio usa además `MEMORY_QUEUE_STUCK_SECONDS`, de la tabla anterior. `MEMORY_STATUS_DIR` (`/status`, que fija el Compose) es donde `memory-backup` y `memory-probe` escriben cómo han terminado, para los avisos y el portal.

## Límites de memoria y CPU de los servicios

Cada servicio del Compose tiene dos variables: `MEMORY_<SERVICIO>_MEM_LIMIT` (un tamaño como `512m` o `2g`) y `MEMORY_<SERVICIO>_CPUS` (un decimal como `0.5`). Si un contenedor supera su memoria, Docker lo mata y lo reinicia.

Por defecto no hay cuota de CPU (`0`), así que el conjunto arranca en cualquier máquina. Si pones en `cpus` un valor por encima de las CPU del equipo, Docker rechaza el contenedor y el servicio no arranca.

La columna del VPS es una propuesta para 4 GB de memoria y 2 vCPU. Una instalación ya desplegada recoge los cambios en su próximo `up`.

| Variable | Por defecto (equipo de 32 GB) | VPS pequeño (4 GB, 2 vCPU) | Servicio |
|---|---|---|---|
| `MEMORY_OLLAMA_MEM_LIMIT` | `256m` | `128m` | `ollama`: el proxy interno, no el modelo |
| `MEMORY_OLLAMA_CPUS` | `0` | `0.5` | |
| `MEMORY_POSTGRES_MEM_LIMIT` | `4g` | `1536m` | `memory-postgres`: ver «Relleno» |
| `MEMORY_POSTGRES_CPUS` | `0` | `1.5` | |
| `MEMORY_MIGRATE_MEM_LIMIT` | `512m` | `384m` | `memory-migrate`: el cliente de la migración |
| `MEMORY_MIGRATE_CPUS` | `0` | `1` | |
| `MEMORY_BOOTSTRAP_MEM_LIMIT` | `256m` | `128m` | `memory-bootstrap`: el alta inicial |
| `MEMORY_BOOTSTRAP_CPUS` | `0` | `0.5` | |
| `MEMORY_FILES_MEM_LIMIT` | `128m` | `64m` | `memory-files`: ajusta el propietario del volumen de copias |
| `MEMORY_FILES_CPUS` | `0` | `0.25` | |
| `MEMORY_EGRESS_MEM_LIMIT` | `128m` | `128m` | `memory-egress`: el proxy de salida hacia Google |
| `MEMORY_EGRESS_CPUS` | `0` | `0.5` | |
| `MEMORY_API_MEM_LIMIT` | `2g` | `1g` | `memory-api`: ver «Memoria de `memory-api`» |
| `MEMORY_API_CPUS` | `0` | `1` | |
| `MEMORY_MCP_MEM_LIMIT` | `1g` | `512m` | `memory-mcp`: con menos de `512m`, una respuesta muy grande puede matarlo |
| `MEMORY_MCP_CPUS` | `0` | `1` | Con media CPU, una respuesta grande retrasa el doble a las demás |
| `MEMORY_WORKER_MEM_LIMIT` | `1g` | `512m` | `memory-worker`: ver «Relleno» |
| `MEMORY_WORKER_CPUS` | `0` | `1` | |
| `MEMORY_WEB_MEM_LIMIT` | `256m` | `128m` | `memory-web`: nginx con el portal y el manual |
| `MEMORY_WEB_CPUS` | `0` | `0.5` | |
| `MEMORY_ADMIN_MEM_LIMIT` | `1g` | `512m` | `memory-admin`: copias, restauraciones y mantenimiento |
| `MEMORY_ADMIN_CPUS` | `0` | `1` | |
| `MEMORY_BACKUP_MEM_LIMIT` | `1g` | `512m` | `memory-backup` (perfil `backup`) |
| `MEMORY_BACKUP_CPUS` | `0` | `0.5` | |
| `MEMORY_PROBE_MEM_LIMIT` | `256m` | `256m` | `memory-probe` (perfil `probe`) |
| `MEMORY_PROBE_CPUS` | `0` | `0.5` | |
| `MEMORY_ALERTS_MEM_LIMIT` | `128m` | `128m` | `memory-alerts` (perfil `alerts`) |
| `MEMORY_ALERTS_CPUS` | `0` | `0.5` | |

**Los límites son topes, no reservas.** Docker no aparta esa memoria. En la columna del VPS los servicios de larga duración suman 4,5 GB de topes (4 GB sin `memory-backup`), más de lo que tiene el equipo, y es a propósito: los picos no coinciden. En reposo el conjunto ocupa del orden de 1,3 GB, y el peor caso realista ronda los 3,2 GB. En un VPS de 4 GB añade 1-2 GB de *swap* y no lances el relleno de vectores durante un uso intenso. Con menos de 4 GB, haz las copias en otra máquina y no bajes `memory-postgres` de `1536m` ni `memory-worker` de `512m`.

**Relleno (`memory-postgres` y `memory-worker`).** Si un límite mata a uno de los dos mientras se crean los vectores, el trabajo vuelve a la cola y puede repetirse sin fin. PostgreSQL necesita unos 1,5 GB mientras construye los índices con 256 MB de `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`. Si subes esa variable o `MEMORY_CHUNK_MAX`, sube también estos dos límites.

**Memoria de `memory-api`.** La respuesta más grande posible (200 observaciones de unos 300 KB) es un JSON de unos 120 MB, con un pico de unos 360 MB mientras se construye. El límite tolera unas 14 de esas respuestas a la vez con `2g` y unas 5 con `1g`, de sobra para un uso normal. **El pool de conexiones no acota esa cuenta**: la conexión se suelta antes de construir la respuesta. Para acotarla, limita en tu proxy las peticiones simultáneas por cliente.

Los healthchecks, la rotación de logs (3 ficheros de 10 MB por servicio) y el caso de `host.docker.internal` en Linux están en [operación](operations-monitoring.es.md#healthchecks-de-los-servicios).

## kairos-mcp

El servicio `memory-mcp` del Compose no tiene secretos, DSN ni variables `MEMORY_*`. Escucha en el puerto `8791` de una red interna. Esta es toda su configuración, y todas menos la primera salen de `.env`:

| Variable | Por defecto | Uso |
|---|---|---|
| `KAIROS_API_URL` | `http://memory-api:8790`, fijo en el Compose | URL base de la API. Obligatoria |
| `KAIROS_PUBLIC_URL` | El valor de `MEMORY_PUBLIC_URL` | Dirección del servidor para sus clientes. Con ella cada 401 nombra los [metadatos de OAuth](#metadatos-de-oauth). Obligatoria: sin la variable, kairos-mcp no arranca. Vacía es válida: el 401 no nombra entonces ningún metadato |
| `KAIROS_API_TIMEOUT` | `30` segundos | Plazo de cada petición a la API (como máximo 600). Una llamada completa dura como mucho 4 veces este plazo |
| `KAIROS_ALLOWED_ORIGINS` | El valor de `MEMORY_ALLOWED_ORIGINS` | Orígenes cuyos nombres de host se aceptan |
| `KAIROS_MAX_BODY_BYTES` | `262144` bytes (16 MiB como máximo) | Tamaño máximo de una petición. Iguálalo a `MEMORY_MAX_BODY_BYTES`, que admite más: por encima de 16 MiB `memory-mcp` no arranca |
| `KAIROS_VALIDATION_THREADS` | `1` (1 a 64) | Entradas grandes que se validan a la vez |

El detalle está en el [README de kairos-mcp](../mcp/README.es.md) y lo que ve un cliente en [Integración](integration.es.md#conectar-con-kairos-mcp).

## Búsqueda vectorial (pgvector)

La búsqueda semántica compara vectores por su distancia coseno con la extensión pgvector. Hay dos rutas, según el modelo y la dimensión del vector:

- **Ruta del índice (HNSW).** Para cada par de `MEMORY_VECTOR_INDEXES` hay un índice parcial. El escaneo sigue leyendo hasta completar los aciertos aunque los filtros de permisos, versión, categorías y etiquetas descarten filas, con un tope de 20.000 tuplas. Sus parámetros (`ef_search` 100, `relaxed_order`) son constantes de `config.py`.
- **Ruta exacta.** Cualquier otro modelo o dimensión calcula el coseno exacto sobre los primeros 10.000 candidatos vigentes, en orden estable.

**Si el índice devuelve menos aciertos de los pedidos**, se recorre una vez la ruta exacta sobre los vectores autorizados que cumplen los filtros, porque un índice aproximado puede no alcanzar vectores muy repetidos. Hasta 10.000 candidatos, ese resultado sustituye al del índice. Por encima, o si agota `MEMORY_VECTOR_EXACT_FALLBACK_MS`, se devuelven las filas del índice con `candidates_truncated: true` y `backends.semantic` en `partial`. `candidate_limit` indica el tope de la ruta usada.

**Cambiar los índices.** Ejecuta `admin migrate` para crear los nuevos y elimina a mano los que sobren. Construir uno bloquea las escrituras de embeddings mientras dura. Por encima de unas 65.000 filas de 768 dimensiones, sube `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`: el índice deja de caber en 256 MB y tarda mucho más. Ver [operación](operations-upgrade.es.md#imagen-de-postgresql-y-pgvector).

## Fusión de capas de la búsqueda

La búsqueda combina las capas por fusión de rangos recíprocos: cada acierto suma `peso / (k + posición)` por capa y, si está validado y vigente, una bonificación. Las tres variables llegan desde `.env`.

| Variable | Por defecto | Efecto |
|---|---|---|
| `MEMORY_FUSION_VALIDATED_BONUS` | `0.0001` (0 a 1) | Lo que suma un acierto validado y no sustituido. `0` quita la preferencia por lo validado. Con los demás valores por defecto, por encima de 0,0667 lo validado va siempre primero |
| `MEMORY_FUSION_K` | `60` (1 a 1000) | Constante `k` |
| `MEMORY_FUSION_WEIGHTS` | Vacío: peso 1 en todas | Pesos `capa=peso,...`, con las capas `episodic`, `documental`, `temporal` y `semantic` y pesos mayores que 0 y hasta 10 |

Los valores salen de `server/memory_platform/tests/retrieval_eval/fusion-tuning.json`. Comprueba cualquier cambio con la puerta [`retrieval-eval`](operations-tuning.es.md#medir-la-calidad-de-recuperación-retrieval-eval), que exige recall@5 ≥ 0,80, MRR ≥ 0,60 y que ningún subconjunto pierda más de 2 puntos de recall@5.

### Abstención

Con la abstención, la búsqueda puede responder «nada relevante» (`items: []`, `abstained: true`) en lugar de sus mejores resultados flojos. Ocurre cuando la mejor similitud semántica queda por debajo del umbral del modelo y ninguna capa léxica aportó nada. Está apagada por defecto y **ningún modelo trae umbral**.

| Variable | Predeterminado | Efecto |
|---|---|---|
| `MEMORY_ABSTAIN_DEFAULT` | `off` | Con `on`, abstiene también cuando la petición no trae `abstain`. Si lo trae, manda la petición |
| `MEMORY_ABSTAIN_THRESHOLDS` | vacío (sin umbrales) | Umbral por modelo, `modelo=umbral,...`, entre -1 y 1 (coseno). Un modelo repetido o un nombre mal escrito impide arrancar |

- El nombre del modelo se compara sin el sufijo `:latest` en los dos lados. Otra etiqueta (`:v2`) es otro modelo.
- Con `abstain` y sin umbral para el modelo, la búsqueda responde normal y añade `abstention: "uncalibrated"`.
- Si alguna capa está apagada, incompleta o ha fallado, no hay señal fiable y nunca se abstiene.
- Cambiarlas exige volver a desplegar `memory-api`. Las reglas completas están en [arquitectura](architecture.es.md#abstención-la-señal-diseño-de-t-81).

#### Calibración de `nomic-embed-text` (T-89, 2026-11-18)

Se midió con el modelo real, en un Ollama aislado (`kairos-calib-*`), con 72 preguntas que tienen respuesta y 24 que no. La herramienta es `python -m memory_platform.tests.retrieval_eval.measure_abstention`, desde `server/`. Una abstención es **correcta** si la pregunta no tenía respuesta y **falsa** si la tenía:

| Umbral | 0,45 | 0,50 | 0,55 | 0,60 | 0,65 | 0,70 | 0,75 |
|---|---|---|---|---|---|---|---|
| Correcta | 4,2 % | 20,8 % | 33,3 % | 50,0 % | 62,5 % | 95,8 % | 95,8 % |
| Falsa | 0 % | 0 % | 1,4 % | 2,8 % | 8,3 % | 13,9 % | 16,7 % |

Ningún umbral cumple las dos metas (correcta ≥ 70 % y falsa ≤ 5 %), así que el modelo queda **`uncalibrated`**. Puedes aceptar tú el compromiso, por ejemplo con `MEMORY_ABSTAIN_THRESHOLDS=nomic-embed-text=0.60`: es una decisión tuya, no un valor recomendado. Son solo 96 preguntas sintéticas: la tabla orienta, no garantiza.

**Riesgo R-07: los embeddings simulados no sirven para calibrar.** La puerta `retrieval-eval` de la CI usa embeddings simulados y su propio umbral (`abstention.simulated`: 0,2022, en `thresholds.json`). No vale para un modelo real.

## Proyectos, categorías y permisos

Quien tiene `admin` en un proyecto lo gestiona en **Proyecto**: **Captura** y **Compartir**. Las categorías salen del contenido.

- **Política de captura.** `off` no admite capturas nuevas, `summary` admite resúmenes y `full` exige consentimiento explícito para el contenido completo. Cambiarla no borra registros ni colas pendientes.
- **Permisos.** `read`, `write`, `publish`, `validate` y `admin`, limitados a los proyectos de la clave. Usa una clave por integración con los permisos mínimos. Una clave de agente no abre el portal.
- **Revocación.** Vale desde la siguiente operación con la base de cualquier petición. Ver [arquitectura](architecture.es.md#permisos-por-transacción).
- **Caducidad de una clave.** No hay variable de entorno: un token de CI vale 90, 180 o 365 días (`ttl_days`), y las claves `mp_` anteriores conservan la suya, o ninguna. Al rotar una, la antigua vale 24 horas más, o la gracia que indiques (de 0 a 7 días). Ver [claves y acceso](operations-access.es.md#claves-de-los-agentes).
- **Categorías y etiquetas.** Proceden de los metadatos del contenido; mantén nombres consistentes. Las reglas son notas con la etiqueta exacta `kairos:rule`: no son instrucciones ejecutables ni se validan solas.

## Configuración de clientes

Las opciones de un cliente están en el cliente. Este servidor solo decide qué puede hacer su credencial, la política de captura del proyecto y [los límites](#límites-de-peticiones-cuota-y-flujos).

- [`kairos-mem`](https://github.com/daycry/kairos-mem) es el plugin recomendado para los agentes. Sus variables y ficheros están en [su configuración](https://github.com/daycry/kairos-mem/blob/main/docs/configuration.es.md).
- Sin el plugin, [conecta el agente](install.es.md) iniciando sesión o con una clave.
- El cliente anterior, `@daycry/kairos`, sigue conectando con su clave. Sus opciones están en la [configuración de la versión 0.8.0](https://github.com/daycry/kairos/blob/v0.8.0/docs/configuration.es.md#configuración-de-clientes), y [así se deja](install.es.md#dejar-el-cliente-anterior).

[Integración](integration.es.md) define herramientas, identidades, recibos y reintentos.

## Redacción de secretos

Kairos busca datos con aspecto de secreto y los sustituye por un marcador antes de guardar. El cliente lo hace antes de encolar una captura; el servidor, al recibirla. Los documentos aprobados y los campos de trabajo con datos sensibles no se modifican: se rechazan. Qué se hace en cada ruta está en [operaciones](operations-troubleshooting.es.md#redacción-en-rutas-de-escritura) y los códigos de rechazo en [Integración](integration.es.md#rechazos-de-la-redacción).

**Es una red de seguridad, no una garantía.** No pongas secretos en la memoria. Los casos de prueba compartidos por cliente y servidor están en `docs/contracts/redaction-cases.json`.

### Tokens y formatos reconocidos

| Prefijo o formato | Longitud mínima y alfabeto del cuerpo |
|---|---|
| `sk-`, `sk-proj-`, `sk-svcacct-` | 32 caracteres ASCII alfanuméricos, guion o guion bajo |
| `sk_live_`, `sk_test_`, `rk_live_` | 24 caracteres ASCII alfanuméricos |
| `glpat-` | 20 caracteres ASCII alfanuméricos, guion o guion bajo |
| `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` | 20 caracteres ASCII alfanuméricos |
| `github_pat_` | 20 caracteres ASCII alfanuméricos o guion bajo |
| `hf_` | 30 caracteres ASCII alfanuméricos |
| `npm_` | 36 caracteres ASCII alfanuméricos |
| `xoxb-`, `xoxa-`, `xoxp-`, `xoxr-`, `xoxs-` | 16 caracteres ASCII alfanuméricos o guion |
| `AKIA` | 16 mayúsculas ASCII o dígitos |
| `AIza` | 30 caracteres ASCII alfanuméricos, guion o guion bajo |
| `mp_` (clave de Kairos), `mpo_` (token OAuth de Kairos), `kinv_` (invitación de Kairos) | 43 caracteres ASCII alfanuméricos, guion o guion bajo |
| `GOCSPX-` (secreto de un cliente de Google) | 20 caracteres ASCII alfanuméricos, guion o guion bajo |
| `Bearer` seguido de espacio o tabulador | 16 caracteres de token, o un JWT del formato siguiente |
| JWT con primer segmento `eyJ` | 8 caracteres base64url después de `eyJ` y 8 en cada uno de los dos segmentos restantes |

El token debe empezar al principio del texto o tras una frontera reconocida: un espacio, un delimitador o una secuencia de escape como `\n`, `\xNN`, `\uNNNN`, `%NN` o `%25NN`. Una letra pegada delante puede impedirlo. Qué es una letra depende de la versión de Unicode de Python y de Node, así que cliente y servidor pueden diferir con caracteres muy recientes.

También se protegen los bloques `<private>`, las claves privadas PEM, los bloques `PGP PRIVATE KEY BLOCK` y los DSN con credenciales.

### Asignaciones, órdenes y ficheros reconocidos

**Nombres.** `password`, `passwd`, `pwd`, `passphrase`, `secret`, `token`, `credential`, `api_key`, `access_key`, `client_secret`, `private_key`, `authorization`, `cookie`, `connection_string`, `dsn`, `PGPASSWORD` y los que terminan en `*_key` o `*_pass`, sin distinguir mayúsculas, camelCase, puntos ni guiones. No cuentan `public_key`, `cache_key`, `partition_key`, `foreign_key`, `idempotency_key`, `primary_key`, `sort_key`, `hash_key`, `range_key`, `row_key` ni `cluster_key`, ni un `*_pass` con valor `true` o `false`.

**Dónde se reconocen:**

| Forma | Ejemplos |
|---|---|
| Asignaciones | `password=valor`, `password: valor`, `token => valor`, `NOMBRE += valor`, `os.environ['NOMBRE'] = valor`, `ENV["X"] \|\|= valor` |
| JSON y YAML | Miembros con cualquier tipo de comillas, bloques `\|` y `>`, listas de elementos y contenedores `[…]` o `{…}` completos |
| Llamadas | `setenv`, `putenv`, `os.Setenv("NOMBRE", "valor")`, `System.setProperty(…)`, `os.getenv("X", valor)`, `ENV.fetch` |
| Shell y PowerShell | `export`, `set -gx NOMBRE valor`, `setx NOMBRE valor`, `SET "NOMBRE=a b"`, `Set-Item Env:NOMBRE valor`, `${env:NOMBRE} = valor`, `${X:-token=valor}` |
| Docker, XML y HTML | `ENV NOMBRE valor`, `ARG NOMBRE valor`, `<password>valor</password>`, `<add key="NOMBRE" value="valor"/>`, `<property name="db.password">valor</property>`, `<meta name="csrf-token" content="valor">` |
| Opciones de línea de órdenes | `--password=valor`, `--token valor`, `-Dspring.datasource.password=valor` |
| Programas conocidos | `curl -u usuario:contraseña` (también `--user`, `--proxy-user` y listas argv), `mysql -pvalor` y su familia, `docker login -p`, `sshpass -p`, `openssl -pass pass:valor`, `npm config set`, `yarn config set`, `aws configure set` |
| Ficheros | Líneas de `.pgpass`, `.netrc` y `.env` |
| Cabeceras | `Authorization`, `Proxy-Authorization` y `X-*-Authorization` con `Basic`, `Bearer`, `Token`, `ApiKey`, `Negotiate`, `SharedKey`… Con `Digest`, `Hawk`, `OAuth` y `AWS4-HMAC-SHA256`, todo el resto de la línea |

**Hasta dónde llega el valor:**

- El valor es la palabra completa de la shell: incluye las partes entre comillas pegadas (`"a"'b'`), los blancos escapados, `$(…)` y `${…}`.
- En una línea que empieza por la asignación (`.env`, ini, YAML), una coma o un punto y coma pegados forman parte del valor. En texto en línea lo terminan `, ) } ]`.
- Lo que no se sabe dónde acaba (una comilla o un `$(` sin cerrar) se redacta hasta el siguiente separador o el final de la línea. Ante la duda se redacta de más.
- Un nombre seguido de `[` o `{` redacta el valor entero hasta su cierre; si no cierra, hasta el final del texto.
- Una lista YAML bajo un nombre de secreto se redacta elemento a elemento, conservando los guiones.
- Un nombre con marcas de Markdown, en negrita, en cursiva o como código, se lee como el nombre sin ellas, aunque se cierren después de los dos puntos (`**password**: valor`, `**password:** valor`). También se leen la línea siguiente, los bloques de código, las citas (`>`) y las listas (`-`, `*`, `+`, `•`, `1.`, `1)`) que siguen al nombre. La marca o la viñeta que va justo delante del valor puede quedar dentro de `[REDACTADO]`.
- El ancla (`&a`) y la etiqueta (`!t`) de YAML pueden ir en líneas propias entre el nombre y el valor, con comentarios y líneas en blanco entre ellas.
- Una línea bajo un nombre que es a su vez un campo (`user: ana`) no es el valor de ese nombre. Una palabra que solo inicia una frase (`` `token`: el valor de… ``) tampoco, ni el tipo de un campo (`` `token`: string, required ``; `opcional`, `obligatorio`, `boolean` y otras palabras de una lista cerrada) si es todo el valor hasta el siguiente signo de puntuación.
- Bajo el título de un procedimiento que acaba en un nombre (`**Create a token:**`, `How to rotate the token:`; empieza por una fórmula o un verbo de una lista cerrada, en inglés o español) van sus pasos: en las listas numeradas o con `*`, los bloques de código y la línea siguiente se conservan las líneas con tres palabras corrientes o más y sin nada que parezca un valor. Las demás se redactan. Cualquier otra palabra delante del nombre es parte de él (`New password:`).
- Un marcador como `${PW}` se conserva solo si ocupa todo el valor.

### Límites conocidos de la redacción

Cuando no entiende un texto, la redacción lo rechaza, lo oculta o borra de más. Pero no lo cubre todo. Las pruebas de `server/memory_platform/tests/test_privacy_cost.py` declaran estos límites con detalle.

**Lo que queda en claro:**

- Contraseñas que otros programas toman en una opción: `redis-cli -a`, `ldapsearch -w`, `ssh-keygen -N`, `unzip -P`, `7z -p`, `htpasswd -b`, `smbclient -U usuario%clave`, `net use`, `mongosh -p`, `mysql -p valor` (con espacio), `rclone config create`, `openssl -pass "pass:a b"` y las que se dan por la entrada estándar.
- `set` con un nombre en minúsculas (`set password valor`) y la orden escrita `Set`.
- Las llamadas cuyo valor es una variable, `ENV.store('NOMBRE', valor)` y `os.environ.__setitem__('NOMBRE', valor)`.
- XML: un elemento `<NOMBRE>` con hijos o comentarios dentro del texto, el que va con comillas escapadas dentro de una cadena, los prefijos compuestos (`<a:b:password>`) y un `value` entre dos atributos `key` o `name`.
- Markdown sin un separador junto al nombre: una fila de tabla (`| password | valor |`), un encabezado con el valor debajo, `**password** - valor`, `**password (prod):** valor` y la prosa.
- Markdown: un nombre como código que termina en `=` (`` `password=` valor ``), un nombre entre comillas dentro de la negrita con los dos puntos también dentro (`**"password:"** "valor"`), y las líneas siguientes de un bloque de código o de una cadena que empieza con sangría bajo `*nombre:*` y sigue sin ella.
- Nombres de dos palabras, como `**API key:** valor`, salvo que los delate la [entropía](#entropía-contextual) del valor.
- Markdown: una clave JSON que lleva las marcas dentro de sus comillas, espacios de anchura cero junto a las marcas y viñetas distintas de las citadas arriba.
- Un bloque de código bajo un nombre cuya primera línea es un campo: del resto solo se leen los nombres que contenga.
- Un valor que empieza por `&` se lee como un ancla de YAML.
- Una frase de tres palabras corrientes o más bajo el título de un procedimiento: se toma por texto.
- El tipo de un campo tras un nombre (`**password**: required`): lo que siga en las líneas de debajo, aunque lleve sangría, no se lee como su valor.
- De más: la primera palabra de una descripción que no está en la lista de tipos ni en la de palabras que inician una frase se redacta, y con ella los pasos de una o dos palabras bajo el título de un procedimiento. Una publicación con un caso así se rechaza.
- Coste: un texto denso de nombres con formato tarda varias veces lo que el mismo texto sin ellos, hasta unos diez segundos de procesador con 240 KB. Crece en proporción al tamaño y no se rechaza por ello.
- Nombres con comillas escapadas en texto crudo (`[\"NOMBRE\"] =`).
- Un valor YAML escrito como comentario sin espacio (`#valor`) entre el nombre y sus elementos, o un elemento con una sangría de tabulador que queda a la izquierda del nombre.

**Lo que se lee de otra forma:**

- Tras cerrar un tramo de código de Markdown, lo que sigue es texto: `` `set -x K a Qx7a`Wv8b `` deja `Wv8b`.
- Una continuación de línea (barra invertida y salto de línea) no se une, y un `eval` con comillas escapadas anidadas no se reconstruye.
- Una instrucción `ENV` de Dockerfile solo se reconoce al principio de una línea.
- Una comilla o un apóstrofo de prosa dentro de `[…]` puede abrir una cadena y mover el final del valor, sobre todo en líneas de log.
- Con más de 200 espacios de sangría no se aplican las reglas de principio de línea.
- Se redacta de más algún texto inocente, como `compose.yaml:7:image:redis:7`, que se parece a `.pgpass`.

**Coste:**

- Cada texto tiene un presupuesto de trabajo proporcional a su tamaño (256 unidades por carácter más 20.000). Un texto que lo agota recibe 422 `redaction_budget_exceeded` y no se guarda nada. No depende del reloj: el mismo texto acaba siempre igual. Los textos corrientes gastan menos de la mitad.
- El peor texto admitido tarda unos 4 segundos por MB en las pruebas: poco más de 1 segundo para el cuerpo máximo de 256 KiB.
- Las reglas leen como máximo 4.096 caracteres desde el inicio de cada forma. Lo que pasa de ahí se trata como sin cerrar.
- Un fallo inesperado de la redacción también falla cerrado: 422 en una captura, línea sustituida en un log. Se cuenta en `kairos_redaction_unexpected_errors_total` y `kairos_redaction_budget_exceeded_total`.

### Entropía contextual

Detecta claves sin prefijo conocido. Se aplica junto a `key`, `auth`, `sig`, `signature`, `hmac`, `pat` o `credential`, en miembros JSON o asignaciones con `=`, `=>`, `%3D` o `:`. Redacta un valor de 24 o más caracteres de un alfabeto tipo base64, con al menos dos clases entre mayúsculas, minúsculas y dígitos, si su entropía de Shannon es al menos `0,84 × log2(min(n,64))` bits por carácter.

Se excluyen las cadenas hexadecimales, los UUID, los ULID, las rutas y los valores formados en su mayoría por palabras reconocibles. Un hash en base64 o un KSUID pueden redactarse. En la calibración quedaron sin detectar entre el 1 y el 4 % de los tokens aleatorios, según el alfabeto.

### Logs

Cada línea del log pasa por las mismas reglas, también los nombres de propiedad y el JSON que lleva dentro.

- Se analizan hasta 4.096 caracteres y se escriben hasta 2.000, sin partir un token por la mitad.
- Una línea con forma de JSON de más de 4.096 caracteres se sustituye entera por el marcador.
- El marcador es `[REDACTADO]` en el servidor y `[REDACTED]` en el cliente. Si dos claves de un objeto coinciden tras redactarlas, reciben los sufijos `#2`, `#3`…
- Si el formateador falla, nunca escribe el texto original.

**JSON dentro de un texto.** Cuando una captura contiene JSON como cadena, se abre y se redacta por dentro:

- Se admiten 8 niveles de JSON dentro de JSON y 10.000 nodos, con un presupuesto de lectura de cuatro veces el tamaño del texto. Al agotarlo, 422 `invalid_capture_text`. Un JSON pequeño con objetos anidados como cadenas y claves repetidas puede agotarlo.
- También se revisan los miembros con la misma clave, que un analizador normal descartaría.
- Un entero de más de 4.300 dígitos recibe `invalid_capture_text`. Un texto con demasiada profundidad, como miles de `[` sin cerrar, recibe `capture_tree_too_large`.
- Un JSON con un error de sintaxis se trata como texto normal, y ahí un escape `\uXXXX` puede ocultar parte de un nombre.
- El cliente rechaza claves de más de 500 bytes; el servidor las admite.
- Cliente y servidor escriben algunos números de otra forma (`1e-6`). En casos raros el cliente oculta una captura que el servidor conservaría.

### Intentos de inicio de sesión

`memory.login_attempts` guarda la IP y la hora de cada entrada con Google rechazada, con el nombre fijo `oidc` resumido (`h1:` es un SHA-256): nunca la dirección ni el nombre de quien lo intentó. También cuenta ahí cuántas veces busca cada usuario a otras personas. Las filas de versiones anteriores, que tenían contraseña, pueden conservar el resumen de lo que alguien escribió en el campo de usuario. Se borran al ejecutar [`admin prune-tables`](#retención-de-tablas); sin poda permanecen.

## Aplicar y verificar cambios

1. Guarda una copia privada de la configuración y revisa qué procesos leen cada opción.
2. Ejecuta `python scripts/deploy-memory.py` para revisar el plan. No cambia nada.
3. Aplica con `python scripts/deploy-memory.py --apply`.
4. Comprueba el resultado final, la lista de herramientas MCP y una búsqueda conocida. El estado de salud solo confirma que los servicios responden.

No ejecutes `down -v` para cambiar la configuración: borra los volúmenes. Las copias, la restauración y el diagnóstico están en [operación](operations.es.md).

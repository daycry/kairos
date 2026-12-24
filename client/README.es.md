[English](README.md) · **Español**

# Kairos CLI

Instalador Node y puente MCP local para **Claude Code, Codex CLI y OpenCode**. Cada agente inicia un proceso stdio pequeño que habla con el MCP autenticado de Kairos mediante una clave. La extracción, los índices y la memoria se quedan en el servidor.

> **Este es el cliente anterior.** El plugin recomendado para los agentes es [`kairos-mem`](https://github.com/daycry/kairos-mem), que guarda la memoria en tu equipo. Desde la 0.7.0 también la sincroniza con el servidor. Este cliente conecta un agente con una clave, para programas que no saben [iniciar sesión](../docs/install.es.md#conectar-iniciando-sesión-sin-clave).

Requiere **Node.js 20.12 o posterior**. No tiene dependencias npm, no necesita Python y no ejecuta scripts de instalación de terceros.

## Estado de distribución

- Se llama `@daycry/kairos`, versión `0.4.2`, con el ejecutable `kairos`. Funciona con el servidor 0.8.0.
- **No está publicado en npm.** Un nombre parecido en el registro no es este proyecto. `npx @daycry/kairos install` solo servirá cuando se publique.
- **El repositorio no contiene el paquete**: `artifacts/` está en `.gitignore`, así que tienes que generarlo.

Desde esta carpeta, genera el paquete (no publica nada) y comprueba su versión sin consultar el registro. En Linux y macOS, usa `mkdir -p artifacts` en lugar de `New-Item …`:

```powershell
New-Item -ItemType Directory -Force ./artifacts | Out-Null
npm pack --ignore-scripts --offline --pack-destination ./artifacts
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos --version
```

## Preparación

1. Si acabas de instalar el servidor, completa el asistente y crea el proyecto.
2. En el portal, abre **Proyecto → Claves** y crea un token limitado a los proyectos necesarios, con los permisos **Lectura y escritura** si el agente también guarda memoria. Con un servidor 0.7.0 la página es **Configuración → Tokens y claves**. Con la 0.6.0 o anterior se llama **Claves para agentes** y crea una clave.
3. Guarda solo el valor de la clave en un archivo privado **fuera del proyecto**, por ejemplo `C:\Private\kairos-agent.key`. No uses la cookie del portal.
4. Anota la URL base y el ID del proyecto. En local la URL es `http://127.0.0.1:5173`; desde otro ordenador, la dirección HTTPS del servidor.
5. Si vas a capturar memoria, activa la política del proyecto en el servidor. La instalación básica no captura nada, y el instalador no cambia una política `off`.

## Instalar

En una terminal interactiva, el comando pregunta lo que falte y muestra una vista previa antes de aplicar:

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos install
```

Sin preguntas y para los tres clientes, primero solo la vista previa:

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/laragon/www/mi-proyecto --url http://127.0.0.1:5173 --project mi-proyecto --key-file C:/Private/kairos-agent.key --opencode-version 2 --dry-run
```

Revisa el resultado y cambia `--dry-run` por **`--yes`** para aplicar. El `--yes` anterior a `--package` es de npx; el que va después de `install` es del instalador de Kairos.

| Opción | Uso |
|---|---|
| `--client claude\|codex\|opencode\|all` | Clientes que se configuran. Claude significa Claude **Code**, no Claude Desktop |
| `--root DIRECTORIO` | Proyecto consumidor, que ya debe existir. Por defecto, la carpeta actual |
| `--url URL` | URL base, sin `/app/`, `/v1` ni `/mcp/`. Fuera del propio equipo exige HTTPS |
| `--project ID` | ID de un proyecto existente y autorizado |
| `--key-file ARCHIVO` | Archivo privado con la clave, fuera del proyecto. Su contenido no se copia a la configuración |
| `--opencode-version 1\|2` | Formato de OpenCode. Obligatorio si es nuevo; si ya hay configuración, se deduce de ella |
| `--capture off\|summary\|full` | Captura automática. Ver [Automatización opcional](#automatización-opcional) |
| `--context off\|auto` | Contexto automático al empezar a trabajar |
| `--state-dir DIRECTORIO` | Otra carpeta privada para la cola de capturas |
| `--code-analysis off\|on` | Herramientas locales de lectura de código, apagadas por defecto. Ver [análisis local](../docs/code-analysis.es.md) |
| `--dry-run` | Vista previa, sin cambios ni red. Gana a `--yes` |
| `--yes` | Aplica el plan sin preguntar |
| `--replace` | Sustituye una entrada o un runtime de Kairos en conflicto, con copia previa |

Sin terminal interactiva y sin `--yes`, solo hay vista previa. El instalador no se conecta al servidor, no crea proyectos ni claves y no arranca los agentes.

## Qué se escribe

| Cliente | Archivo | Entrada |
|---|---|---|
| Claude Code | `.mcp.json` | `mcpServers.kairos`, transporte `stdio` |
| Codex | `.codex/config.toml` | Tabla `[mcp_servers.kairos]`, con `command` y `args` |
| OpenCode 1 | `opencode.json` | `mcp.kairos`, tipo `local`, `enabled: true` |
| OpenCode 2 | `opencode.json` | `mcp.servers.kairos`, tipo `local`, `disabled: false` |

- Cada entrada apunta al Node con el que instalaste y a una copia estable de este paquete en `.kairos/runtime/0.4.2/`. No depende de la caché de npx ni de variables de entorno.
- `.kairos/installation.json` guarda la URL, el proyecto, la ruta del archivo de la clave y los hashes del runtime. Nunca la clave: el puente la lee de su archivo en cada solicitud y la envía como `Authorization: Bearer`.
- Las copias de la configuración anterior quedan en `.kairos/backups/`, y `.kairos/.gitignore` las excluye de Git. Pueden contener otros ajustes sensibles que ya tuvieras: protege la carpeta y no la sincronices.
- Los demás servidores MCP y ajustes se conservan. Un JSONC o un TOML que no se pueda editar con seguridad se rechaza antes de tocar nada.

El agente puede pedirte que apruebes el servidor o que confíes en el proyecto. El instalador no desactiva esas comprobaciones.

## Comprobar

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos doctor --root C:/laragon/www/mi-proyecto
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos doctor --root C:/laragon/www/mi-proyecto --online
```

El primero es local. `--online` llama a `GET /v1/auth/me` con la clave y, por MCP, a `initialize`, `notifications/initialized`, `tools/list` y a la herramienta `projects`. Exige las once herramientas básicas de Kairos; si falta alguna, el estado es `degraded` con `missing_tools`. No guarda ninguna nota ni activa la captura.

`ready` confirma el transporte, el catálogo y el acceso al proyecto. No prueba las escrituras, la extracción, el worker ni la conexión dentro de cada agente: ábrelo y revisa su lista de herramientas MCP.

### Avisos de `doctor`

Los de la clave caducada y la cola atascada dejan el estado en `degraded`, y el comando sale con 1.

| Aviso | Qué pasa | Qué hacer |
|---|---|---|
| `key_expires_soon` | A la clave le quedan menos de 14 días | Rótala en el portal o con `POST /v1/keys/{id}/rotate` y sustituye el archivo. Ver [operaciones](../docs/operations-access.es.md#claves-de-los-agentes) |
| `key_expired` | La clave ya venció | Crea o rota otra y sustituye el archivo |
| `key_file_synced` | El archivo de la clave está en una carpeta sincronizada (OneDrive, Dropbox, Google Drive, iCloud Drive) | Muévelo a una carpeta que no se sincronice |
| `key_file_acl_open` | En Windows, los permisos del archivo dan acceso a un grupo amplio (Todos, Usuarios, Invitados, Red…), no hay DACL, está vacía o no se puede interpretar | Deja acceso solo a tu usuario |
| `key_file_acl_unknown` | En Windows no se han podido leer los permisos o el propietario | Compruébalos a mano |
| `capture_queue_stale` | La captura más antigua lleva más de 900 s sin entregarse | Mira `kairos status`; reintenta con `queue-retry` o retira con `queue-retire` |

**Error de permisos en Linux y macOS.** Si el archivo de la clave da algún permiso al grupo o a otros, `install`, `doctor` y el puente se detienen con `key_file_too_open` antes de enviar nada. Usa `chmod 600 /ruta/a/la/clave`.

**Caducidad de la clave.** Cuando el servidor acepta la clave, `doctor --online` guarda en la carpeta de estado un `credential.json` con `key_id`, `prefix`, `expires_at` y `checked_at`, nunca la clave. Con ese dato, `doctor` avisa también sin red. Si cambias la clave, el dato deja de valer hasta la siguiente comprobación con `--online`. Ante un 401 termina con `key_expired` si ese dato dice que ya venció, y con `key_invalid` en cualquier otro caso: el servidor responde igual a una clave caducada y a una revocada.

**Permisos en Windows.** Se leen con `icacls /save` y, si hace falta, el propietario con `Get-Acl` de PowerShell, que tarda unos segundos. Los grupos se reconocen por su SID, así que el idioma de Windows no importa. Un propietario que sea uno de esos grupos también cuenta como acceso abierto, salvo que la entrada `OW` (derechos del propietario) se lo quite.

**Cola de capturas.** `doctor` la lee sin escribir ni bloquear nada, y sin enviar nada al servidor. Si hay capturas sin entregar añade `capture_queue` con `pending`, `oldest_pending_seconds`, `threshold_seconds` y `stale`. `KAIROS_QUEUE_STALE_SECONDS` cambia el umbral. Una cola ilegible aparece como `"capture_queue": {"status": "unreadable"}` y no cambia el estado.

## Recuperar una instalación interrumpida

El instalador comprueba todos los destinos antes de escribir, cambia cada archivo de forma atómica y lleva un diario. El conjunto no es una transacción: si falla una escritura pueden quedar cambios a medias, señalados con `partial_installation_recovery_required`.

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos recover --root C:/laragon/www/mi-proyecto --dry-run
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos recover --root C:/laragon/www/mi-proyecto --yes
```

- La recuperación comprueba hashes, copias y destinos antes de tocar nada. Si alguien modificó un destino, se niega para no perder ese cambio.
- No borres a mano el diario ni las copias para forzar otra instalación.
- Si un proceso murió y dejó `install.lock`, añade `--unlock` a la recuperación. Solo lo quita si el proceso registrado ya no existe.

## Puente MCP

`mcp` es el proceso que arrancan los agentes:

```text
node .kairos/runtime/0.4.2/bin/kairos.mjs mcp --url URL_BASE --key-file ARCHIVO_PRIVADO
```

- Habla JSON-RPC 2.0, un mensaje por línea. `stdout` lleva solo el protocolo; los diagnósticos, sin datos privados, van a `stderr`.
- Solo se conecta a `/mcp/` bajo la URL configurada y no sigue redirecciones. Limita el tamaño, la concurrencia y el tiempo.
- No convierte un error HTTP en un éxito. Antes de repetir una escritura incierta, compruébala con las herramientas de Kairos.

## Automatización opcional

Añade `--capture summary --context auto` a `install --dry-run`. Para cambiar una instalación, selecciona todos sus clientes y usa `--replace`.

| Opción | Qué hace |
|---|---|
| `--capture summary` | Guarda metadatos técnicos y resúmenes explícitos. No fabrica resúmenes leyendo conversaciones |
| `--capture full` | Añade las entradas, los resultados y los mensajes disponibles. Exige también el consentimiento del servidor |
| `--context auto` | Busca memoria del proyecto y la entrega al agente: hasta cinco fuentes y 5.000 caracteres, sin los eventos técnicos automáticos |

Entre el cliente y el servidor gana la política más restrictiva. Para apagarlo todo, instala con `--capture off --context off --replace` para todos los clientes; los recibos y los ajustes ajenos se conservan.

La automatización usa hooks en `.claude/settings.json` y `.codex/hooks.json`, o un adaptador en `.opencode/plugins/`. Los hooks escritos dentro de la configuración de Codex hay que unirlos a mano, y Codex en la nube no los ejecuta.

### La cola local

Las capturas pasan por una cola privada fuera del proyecto: `%LOCALAPPDATA%/Kairos/memory/` en Windows y `~/.local/state/Kairos/memory/` en Linux y macOS. No la sincronices ni la compartas. Un proceso propio, el dispatcher, la envía en segundo plano y se cierra tras quince minutos sin trabajo.

| Orden | Uso |
|---|---|
| `kairos sync --root PROYECTO` | Arranca el dispatcher y pide el envío |
| `kairos status --root PROYECTO` | Estado del dispatcher activo: los totales por fase, los últimos 20 registros (`recent`) y hasta 20 fallidos (`attention`), sin el contenido |
| `kairos queue-retry --event-id UUID --yes` | Vuelve a comprobar y enviar el mismo evento |
| `kairos queue-retire --event-id UUID --yes` | Lo abandona en local. No borra nada del servidor, ni confirma que no llegara |

Fases: `pending` espera el envío; `unknown`, una comprobación; `accepted`, los trabajos del servidor; `complete` ha terminado; `retired` se abandonó o sustituyó; `failed` necesita que intervengas. Si el dispatcher no responde, verás `dispatcher_unavailable`.

- **Sin duplicados.** Cada evento conserva su UUID y su fecha, y se consulta en el servidor antes de repetirlo. El contenido local se borra cuando el servidor lo acepta.
- **Límites en disco.** 200 capturas con contenido, 10.000 registros y 8 MiB; cinco envíos por evento. Una cola llena rechaza capturas nuevas, pero no descarta las pendientes.
- **Límites en memoria.** 64 capturas y 8 MiB. Si se superan, responde `ipc_busy`, y el descarte aparece en `status` y `doctor` (`capture_discarded`).
- **Cambio de permisos.** Si retiras o reduces el consentimiento, el siguiente envío retira las capturas afectadas y borra su contenido (`capture_not_authorized` o `capture_policy_downgraded`).
- **Texto que el servidor rechaza.** Un 422 `invalid_capture_text` se cuenta y se retira sin reintento.
- **Otra conexión, otra cola.** Si cambias la URL o la clave, los envíos inciertos no se trasladan.
- **Comunicación local.** El hook y el dispatcher cifran sus mensajes con AES-256-GCM. El contenido en disco depende de los permisos de tu carpeta.

### Plazos

- El agente espera como máximo 1 s a que se admita una captura. El dispatcher la guarda en memoria, responde y comprueba el permiso después.
- `SessionEnd` de Codex tiene 3 s para todo, incluido el arranque de Node. En diez arranques en frío la mediana fue de 1,9 s y el peor caso de 4,2 s: si pasa de 3 s, esa captura se pierde.
- Un lote admitido puede usar la política anterior hasta 5 s después de cambiarla.
- El contexto automático hace una sola petición de búsqueda y espera 1,8 s. Pide también la búsqueda por significado con `semantic_budget_ms: 1100`: si no llega a tiempo, el servidor responde solo con las coincidencias de palabras y lo indica en `degraded`. Cualquier otro fallo deja al agente sin contexto; no se usa una copia antigua.

### Actualizar o volver atrás

1. Actualiza primero el servidor.
2. Cierra los agentes y espera a que termine el dispatcher. Si aparece `dispatcher_upgrade_requires_stop`, repite la instalación después de la parada.
3. Instala con `--replace` para todos los clientes. Sirve desde la 0.1.0. Se conservan el runtime anterior y la cola.

**Volver a un cliente antiguo.** Las versiones que no conocen la fase `admission_pending` no pueden leer una cola que la contenga, ni siquiera como entrada histórica. Que `kairos status` la muestre a cero no basta: mantén el cliente actual hasta que la cola se procese y se guarde de nuevo. No borres ni edites sus archivos.

El procedimiento completo está en [instalación](../docs/install.es.md).

## Desarrollo y entrega local

```powershell
npm test
npm run release:check
```

`release:check` ejecuta las mismas pruebas que `npm test`, instala el paquete sin red con una caché vacía y compara sus archivos con los del repositorio. No publica nada; ver [entrega de la CLI](../docs/release-cli.es.md). Si tu entorno bloquea los subprocesos de Node, `node tests/run.mjs` ejecuta las pruebas en un solo proceso.

El paquete contiene solo `bin/`, `lib/`, los dos README, la licencia y `package.json`.

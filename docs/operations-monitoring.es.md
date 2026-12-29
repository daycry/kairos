[English](operations-monitoring.md) · **Español**

# Supervisión y alertas

Kairos publica estado, registros y métricas. Por defecto **no envía avisos a nadie**: activa los [avisos por webhook](#avisos-por-webhook) o conecta esas señales a tu propio sistema. Esta página es para el despliegue avanzado; el paquete rápido solo tiene los healthchecks y los registros de Docker.

## Qué vigilar

| Señal | Cuándo avisar | Qué suele pasar |
|---|---|---|
| Estado de los servicios (`docker compose ps`) | Alguno en `unhealthy` | Véanse los [healthchecks](#healthchecks-de-los-servicios) |
| `kairos_probe_success` | 0 durante 10 minutos | El recorrido escribir, indexar, buscar y retirar falla |
| `kairos_probe_last_run_timestamp_seconds` | No avanza en tres intervalos | `memory-probe` está parado |
| `kairos_jobs_oldest_pending_seconds` | Más de 900 s | `memory-worker` está parado o no llega a la base o a los embeddings |
| `kairos_jobs_failed` | Crece | Mira su etiqueta `code` en [problemas](operations-troubleshooting.es.md#trabajos-fallidos) |
| `kairos_http_requests_total{status="5xx"}` | Crece durante varios minutos. Un cliente que corta cuenta en `aborted`, no aquí | Falla la API o su base; véase [503](operations-troubleshooting.es.md#respuestas-503) |
| `kairos_http_request_seconds` | Su percentil 95 sube por encima de lo habitual en tu instalación | API lenta: véase [conexiones](operations-tuning.es.md#conexiones-y-plazos-de-la-base) |
| `kairos_jobs_queue_scrape_success` | 0 durante 10 minutos | `/metrics` no puede leer la base |
| `kairos_backup_offsite_success` | 0 | La [copia externa](operations-backup.es.md#qué-pasa-cuando-falla) falló |
| `kairos_backup_offsite_last_run_timestamp_seconds` | No avanza en dos intervalos de copia | `memory-backup` está parado |
| `kairos_login_user_failures_total` | Sube de golpe | Muchos accesos rechazados; véase [accesos](operations-access.es.md#límites-de-acceso-y-ip-del-cliente) |
| Espacio libre del disco | Según tu margen | La base, las copias y las migraciones lo necesitan |

Que `/health/ready` responda no demuestra que Kairos recuerde: un trabajador parado no lo cambia. Para eso está la [sonda](#sonda-de-ida-y-vuelta-y-cola).

## Healthchecks de los servicios

`docker compose ps` muestra el estado de cada servicio:

| Servicio | Qué comprueba | `interval` | `timeout` | `retries` | `unhealthy` tras |
|---|---|---|---|---|---|
| `ollama` | `GET /api/version` del Ollama de destino, a través del proxy | 10 s | 6 s | 12 | 120 s |
| `memory-postgres` | `pg_isready` | 5 s | 3 s | 12 | 60 s |
| `memory-api` | `GET /health/ready` (base incluida) | 15 s | 5 s | 6 | 90 s |
| `memory-mcp` | `GET /health/live` | 15 s | 5 s | 6 | 90 s |
| `memory-web` | `GET /health/live` del propio nginx; no llama a la API | 15 s | 5 s | 6 | 90 s |
| `memory-probe` | El latido del bucle es reciente; margen de arranque de 120 s | 60 s | 5 s | 3 | 180 s |
| `memory-alerts` | Su bucle miró hace menos de 240 s; margen de arranque de 60 s | 60 s | 5 s | 3 | 180 s |
| `memory-worker` | No ha pasado el plazo escrito en `/tmp/kairos-worker-heartbeat`; margen de arranque de 60 s | 30 s | 5 s | 3 | 90 s tras el plazo del último latido |

«`unhealthy` tras» es `interval × retries`, más lo que tarde cada comprobación. **Docker no reinicia un contenedor `unhealthy`**: es una señal para ti.

Para ver por qué falla uno:

```sh
docker inspect --format '{{json .State.Health.Log}}' <contenedor>
```

- **`memory-worker`** escribe el plazo de su siguiente latido solo si ha llegado a la base en los últimos 120 s. Con los valores por defecto, un bucle parado o una base inaccesible se ve en unos 210 s. Durante un trabajo largo renueva el latido, así que un trabajo lento no lo marca. Con dos carriles, basta con que se pare uno. Las líneas de los trabajos dicen el suyo en `lane`: `extract` o `index`.
- **`memory-api`** sigue sana cuando todas sus conexiones están ocupadas: lo registra como `readiness_pool_saturated`. Si la base no contesta responde 503 `not_ready`. El resultado se comparte durante 1 s entre todas las peticiones.
- **`memory-web`** en `unhealthy`, con `memory-api` y `memory-mcp` sanos, apunta al propio nginx.

El ensayo `python scripts/rehearse-reliable-operations.py --project-name kairos-ops-salud --embed-stub --stage rollback` para el bucle del trabajador en un proyecto aislado, comprueba que pasa a `unhealthy` a tiempo y da las duraciones (`failed_probe_seconds`).

## Registros

Lee los de un servicio con `docker compose logs --tail 100 memory-api`. `memory-api`, `memory-worker` y `memory-mcp` escriben una línea JSON por evento. Docker conserva tres ficheros de 10 MB por contenedor y borra los más antiguos: si necesitas más historia, recógelos en otro sitio.

Cada línea lleva `ts`, `level` y `event`. Según el evento añade otros campos cerrados: `request_id`, `layer`, `duration_ms`, `status`, `method`, `route`, `destination`, `code`, `kind`, `reason`, `count`, `exc_type`, `stage`, `lane`, `key_id` o `user_id`.

- **Para seguir una petición**, busca su `request_id`. Es el de la cabecera `X-Request-ID` de la respuesta y une el acceso con cada capa de la búsqueda y con los fallos.
- Un fallo registra el **tipo** de error, nunca su mensaje. No aparecen consultas, contenido, claves ni nombres de proyecto.
- Las comprobaciones de salud se registran solo si fallan.
- `MEMORY_LOG_LEVEL=DEBUG` las incluye todas. Úsalo poco tiempo. Las librerías externas nunca bajan de `INFO`, para que no vuelquen argumentos de las herramientas.

Aun así, revisa cualquier registro antes de compartirlo.

### Eventos que importan

| Evento | Servicio | Qué significa |
|---|---|---|
| `readiness_failed` | API | La comprobación de la base falla |
| `readiness_pool_saturated` | API | Todas las conexiones están ocupadas; véase [conexiones](operations-tuning.es.md#conexiones-y-plazos-de-la-base) |
| `store_busy`, `store_timeout` | API | Una petición recibió un 503; véase [503](operations-troubleshooting.es.md#respuestas-503) |
| `layer_failed` | API | Una capa de la búsqueda falló y la respuesta salió parcial |
| `unhandled_exception` | API | Error no previsto. Guarda el `request_id` para una incidencia |
| `oauth_cimd_host_missing` | API, al arrancar | `MEMORY_OAUTH_CIMD_HOSTS` tiene uno de `claude.ai` y `chatgpt.com` y le falta el otro, que va en `code`: [sus programas no entran](configuration.es.md#aplicaciones-oauth) |
| `limit_rejected` | API | Un límite rechazó una petición: `code`, `kind` y el `key_id` o `user_id` |
| `quota_save_deferred` | API | No se pudo guardar la cuenta de la cuota |
| `google_login_refused` | API | Google contestó, pero Kairos no dejó entrar. `stage` dice dónde (`state`, `token` o `account`) y `code`, por qué |
| `google_exchange_failed`, `google_download_failed`, `google_callback_failed` | API | No se pudo hablar con Google o procesar su respuesta; revisa la [salida a Internet](operations-access.es.md#salida-hacia-google) |
| `mcp_legacy_used` | API | Un cliente usa el [MCP interno](operations-upgrade.es.md#retirar-el-mcp-interno) |
| `metrics_queue_unavailable`, `metrics_failed_unavailable` | API | `/metrics` da los últimos valores buenos de la cola |
| `metrics_review_unavailable` | API | `/metrics` da los últimos valores buenos de las métricas `kairos_review_*` |
| `review_proposed` | Trabajador | La búsqueda diaria de memorias sin uso propuso algunas. `count` dice cuántas |
| `review_failed` | Trabajador | Esa búsqueda falló en un proyecto, o no pudo empezar. Se repite al día siguiente. Con `code` `57014` necesitaba más de sus 60 segundos: puede pasar cada día en un proyecto con varios cientos de miles de memorias, y entonces allí no se propone nada. Se puede seguir archivando a mano |
| `vectors_pruned` | Trabajador | La limpieza diaria borró vectores que ya no usa nadie. `count` dice cuántos |
| `vectors_prune_failed` | Trabajador | Esa limpieza falló. Se repite al día siguiente; mientras tanto solo ocupan sitio |
| `job_completed`, `job_failed` | Trabajador | Fin de un trabajo, con `destination` y `code` |
| `worker_lane_failed`, `worker_stop_timeout` | Trabajador | Un [carril](operations-tuning.es.md#uno-o-dos-carriles) falló y para el trabajador entero, o no terminó su trabajo a tiempo al parar |
| `store_unavailable`, `store_retry` | Trabajador | La base no responde o dio un error pasajero. `count` son los fallos seguidos |
| `lease_lost`, `job_cancelled`, `job_write_abandoned` | Trabajador | Perdió el trabajo o no pudo guardar el resultado. El trabajo se repetirá |
| `heartbeat_failed`, `heartbeat_file_failed` | Trabajador | No pudo renovar su turno o escribir el latido |
| `worker_loop_error` | Trabajador | Error no previsto. Espera y sigue |
| `operation_status_failed` | Copia, sonda | No pudo escribir cómo terminó: el portal y los avisos no se enteran |
| `erase_statistics_failed`, `erase_watch_failed` | `memory-admin erase-text` | Tras [borrar un texto](operations-erase.es.md), la tabla de `reason` puede conservar muestras; o no se pudo avisar a un cliente que esperaba para que repita |
| `alert_sent`, `alert_failed` | Avisos | Un aviso, con su tipo en `kind`; `alert_sent` dice en `outcome` cómo acabó. Un fallo añade `code`, `status` y cuántos intentos van (`count`) |
| `alerts_disabled` | Avisos | No hay dirección: no avisa a nadie |
| `alert_setting_ignored` | Avisos | Un ajuste prescindible no vale (`code`); sigue sin él |
| `alert_check_unreadable` | Avisos | No puede leer la cola, la copia o la sonda (`reason`). Si dura, avisa |
| `alert_kind_failed` | Avisos | Lo que sabía de un tipo (`kind`) lo hizo fallar. Empieza ese tipo de nuevo y los demás siguen |
| `alert_state_unreadable` | Avisos | `alerts.json` está dañado. Lo que ya se avisó puede repetirse |
| `alerts_standby` | Avisos | Otro proceso ya avisa; este espera |
| `alert_state_failed` | Avisos | No puede escribir en `memory-status`. Sigue avisando, pero un reinicio puede repetir un aviso |
| `alerts_turn_failed` | Avisos | Error no previsto. Espera y sigue |
| `backup_cycle_failed`, `backup_offsite_failed` | Copia | Véanse las [copias](operations-backup.es.md#códigos-de-error) |

## Avisos por webhook

El servicio opcional `memory-alerts` envía un aviso a una dirección tuya cuando algo falla, y otro cuando se acaba. Es un proceso propio: sigue en marcha si caen la API, el trabajador o la base, y un webhook lento no los frena.

| `type` | Cuándo avisa |
|---|---|
| `database_down` | PostgreSQL lleva 2 minutos sin contestar |
| `queue_stuck` | Un trabajo espera más de `MEMORY_QUEUE_STUCK_SECONDS`, ningún trabajo termina bien desde hace 10 minutos y sigue así otros 10. Si terminan trabajos pero la cola no se pone al día, avisa a las 6 horas |
| `backup_failed` | El último ciclo de `memory-backup` falló, o el servicio se niega a arrancar por un ajuste |
| `backup_late` | Han pasado más de dos intervalos y una hora sin que termine una copia. Espera 15 minutos más |
| `probe_failed` | `memory-probe` lleva 10 minutos fallando |
| `probe_late` | La sonda no ha terminado en tres intervalos. Espera 15 minutos más |
| `unreadable` | Lleva 15 minutos sin poder leer la cola o el resultado de la copia o de la sonda, o ese resultado tiene una fecha futura o ha desaparecido. Su registro dice cuál (`alert_check_unreadable`) |

La base y la sonda avisan además cuando fallan menos tiempo pero varias veces:

- Tres fallos en una hora, o cinco en 24 horas, por cortos que sean.
- Dos fallos cortos separados por menos de 5 minutos, si desde el primero pasan más de 2 minutos en la base o 10 en la sonda: un momento sin fallar no reinicia la cuenta.

**Antes de un mantenimiento largo, para `memory-alerts`** con `docker compose --profile alerts stop memory-alerts`, y arráncalo al terminar.

**Usa también la sonda.** La copia y la sonda cuentan solo si usas sus servicios. Sin `memory-probe`, nadie vigila la API, la búsqueda ni los embeddings: este servicio solo mira la base y la cola. Los trabajos que fallan tampoco cuentan como cola atascada; quien lo nota es la sonda.

### Activarlos

1. Escribe en `.env` la dirección y su host:

   ```dotenv
   MEMORY_ALERT_WEBHOOK_URL=https://hooks.example.com/services/tu-ruta
   MEMORY_ALERT_WEBHOOK_HOST=hooks.example.com
   MEMORY_ALERT_NAME=Oficina 1
   ```

2. Crea el fichero `alert_webhook_secret` en `MEMORY_SECRETS_DIR`, junto a los demás y con los mismos permisos. Déjalo vacío si no quieres firma.
3. Envía una prueba y, cuando llegue, arranca el servicio:

   ```sh
   docker compose up -d memory-egress
   docker compose --profile alerts run --rm --no-deps memory-alerts test
   docker compose --profile alerts up -d memory-alerts
   ```

La prueba imprime `"status": "sent"`, y `signed` dice si va firmada. Si falla, sale con `alert_test_failed` y un código: `egress_refused` (el host no está en `MEMORY_ALERT_WEBHOOK_HOST`, falta recrear `memory-egress` o la dirección es privada), `timeout`, `unreachable` o `http_status` con el estado que dio el webhook.

**Webhook en una red privada.** Por defecto solo se admite `https` hacia una dirección pública. Para uno tuyo, dentro de tu red, añade el fichero aparte; admite también `http` y cualquier puerto, y no pasa por `memory-egress`:

```sh
docker compose -f docker-compose.yml -f docker-compose.alert-private.yml --profile alerts run --rm --no-deps memory-alerts test
docker compose -f docker-compose.yml -f docker-compose.alert-private.yml --profile alerts up -d memory-alerts
```

En este caso deja `MEMORY_ALERT_WEBHOOK_HOST` vacía.

**Quién puede ver la dirección.** Está en `.env` y en el entorno del contenedor, así que quien puede usar Docker en el servidor la ve con `docker inspect`. Esa persona también puede leer tus secretos; desde el portal o la API no se llega a ella.

**La salida es compartida.** `memory-egress` deja salir hacia el host del webhook a todos los servicios que lo usan, así que `memory-api` también podría llegar a él. Solo abre ese nombre exacto, en el puerto 443.

### Qué envía

Un `POST` con un JSON pequeño y nada más: ningún texto de memorias, título, proyecto, usuario, dirección interna ni mensaje de error.

```json
{"type": "database_down", "state": "firing", "since": "2026-12-26T10:00:00Z", "version": "0.10.0", "text": "Kairos (Oficina 1): the database does not answer, since 2026-12-26T10:00:00Z.", "installation": "Oficina 1"}
```

`state` es `firing` (falla), `reminder` (recordatorio), `resolved` (se acabó) o `test`. `since` es cuándo empezó el fallo, en UTC. `installation` solo está si pusiste un nombre. Cualquier respuesta de la clase 2xx cuenta como recibida; no se siguen redirecciones.

- **Un aviso por incidente.** Llega un recordatorio cada 24 horas (`MEMORY_ALERT_REMINDER_HOURS`). Se da por acabado tras 5 minutos sin fallar. Si vuelve a fallar antes de una hora, avisa enseguida, y entonces tiene que pasar una hora sin fallar para darse por acabado: así algo que va y viene no te inunda. Tras cinco fallos en 24 horas tienen que pasar 6 horas sin fallar.
- **Si el webhook no contesta**, lo intenta de nuevo a los 30 s, 1 min, 2 min... hasta una vez por hora. Si el fallo termina mientras tanto, solo recibes el aviso de que se acabó, con la hora en que empezó. Un webhook que no contesta nunca solo se ve en el registro (`alert_failed`).
- **Un reinicio no repite nada**: lo enviado se guarda en el volumen `memory-status`. Con dos procesos, solo uno envía. Si el servicio muere justo entre enviar y anotarlo, ese aviso puede llegar dos veces.
- **Con la base caída** solo se avisa de la base: la cola y la sonda esperan.

**Slack** acepta el aviso tal cual en un webhook entrante: enseña `text`. **Microsoft Teams** pide una tarjeta adaptable, así que necesita un flujo que reciba el JSON y escriba `text` en el canal. Para cualquier otro, lee los campos.

**Firma.** Con un secreto, cada aviso lleva `X-Kairos-Timestamp` y `X-Kairos-Signature`. La segunda es `sha256=` y el HMAC-SHA256, en hexadecimal, de la marca de tiempo, un punto y el cuerpo tal como llega. Compárala en tiempo constante y rechaza las marcas antiguas.

### Si dejas de usar la copia o la sonda

Parar `memory-backup` o `memory-probe` para siempre parece un retraso, y borrar su fichero de `memory-status` parece una pérdida. Díselo a Kairos, con `backup` o `probe`:

```sh
docker compose --profile alerts run --rm --no-deps memory-alerts forget backup
```

### Qué no puede ver

`docker compose ps` tiene que mostrar `memory-alerts` en `healthy`. Si un ajuste esencial está mal (la dirección o su host), se reinicia sin parar y no avisa a nadie. Un error en el nombre, el recordatorio o el secreto no lo para. Registra `alert_setting_ignored` y sigue; `test` sí lo rechaza:

- Un nombre o un recordatorio inválidos: sigue sin nombre, o recuerda cada 24 horas.
- Un secreto de menos de 16 caracteres: firma con él igualmente. Cámbialo por uno más largo.
- Un secreto que no se puede leer: los avisos salen sin firma y el contenedor aparece `unhealthy` hasta que lo arregles y lo recrees.

Una copia que termina bien no avisa aunque haya fallado la poda de filas antiguas que la acompaña (`--prune-tables`). Eso solo se ve en la salida de `memory-backup`.

Tampoco aparece una copia o una sonda que nunca ha llegado a arrancar porque Docker no puede crear su contenedor: no hay con qué compararla. Comprueba los dos servicios al activarlos.

Si cae la máquina entera, Docker o su salida a Internet, nadie avisa. Vigila también la dirección pública desde fuera. Tampoco mira el espacio libre del disco ni los certificados.

### En el portal

**Diagnóstico › Salud** enseña a un administrador general cuándo terminaron la última copia programada y la última sonda, si fueron bien y si van con retraso. Una instalación sin esos servicios lo dice, y no es un fallo. Las copias hechas a mano no aparecen.

## Métricas

`GET /metrics` de `memory-api` usa el formato de Prometheus. No sale por nginx ni por el proxy HTTPS: ahí siempre es 404. Kairos no incluye un servidor Prometheus.

| `MEMORY_METRICS` | Quién puede leerlas |
|---|---|
| `internal` (por defecto) | Quien llegue directo a la API sin cabeceras de proxy: el propio equipo por `127.0.0.1:8790` y los contenedores de sus redes |
| `admin` | Solo una credencial de administrador general |
| `off` | Nadie: la ruta no existe |

En un servidor compartido, o con contenedores ajenos en esas redes, usa `admin` u `off`. El modo `internal` no comprueba la dirección de origen.

```sh
curl -s http://127.0.0.1:8790/metrics
```

| Métrica | Qué mide |
|---|---|
| `kairos_jobs_queue_depth{state,destination}` | Trabajos en espera, en curso, por conciliar y fallidos |
| `kairos_jobs_oldest_pending_seconds` | Segundos que espera el trabajo más antiguo que ya podía correr; 0 con la cola vacía |
| `kairos_jobs_failed{destination,code}` | Trabajos fallidos que siguen en la tabla. Baja al [podarla](operations-tuning.es.md#borrar-datos-antiguos-prune-tables) |
| `kairos_jobs_queue_scrape_success` | 1 si la última lectura de la cola funcionó |
| `kairos_http_request_seconds{route,method}` | Segundos hasta que la API empieza a responder. Del flujo de actividad y del MCP interno solo mide el arranque |
| `kairos_http_requests_total{route,method,status}` | Respuestas de la API; `status` es la clase (`2xx`, `4xx`, `5xx`), o `aborted` si el cliente se fue antes de terminar de enviar la petición |
| `kairos_retrieval_layer_seconds{layer}` | Duración de cada capa de la búsqueda |
| `kairos_provider_errors_total{provider,code}` | Errores de embeddings en las búsquedas de la API. Los del trabajador están en `kairos_jobs_failed` |
| `kairos_embedding_wait_seconds`, `kairos_embedding_slots_in_use` | Espera y ocupación de los turnos de embeddings de la API |
| `kairos_query_vectors_total` | Vectores que pidieron las búsquedas, por `outcome`: `hit`, ya lo tenía; `shared`, se estaba calculando para otra igual; `miss`, hubo que calcularlo |
| `kairos_limit_rejections_total{class,reason}` | Peticiones rechazadas por un límite |
| `kairos_login_user_failures_total` | Accesos con Google rechazados por Kairos |
| `kairos_redaction_budget_exceeded_total`, `kairos_redaction_unexpected_errors_total` | Textos que la redacción de secretos no pudo revisar |
| `kairos_usage_dropped_total` | Aperturas de memorias que no se contaron: se llegó a un límite, o no se pudieron guardar antes de que acabara el día siguiente |
| `kairos_usage_flush_failures_total` | Veces que falló guardar las aperturas de memorias o limpiar los recuentos antiguos. Lo intenta otra vez a los 30 segundos |
| `kairos_usage_flush_age_seconds` | Segundos desde la última vez que se guardaron las aperturas de memorias. Por encima de 120 algo va mal; leer y buscar siguen |
| `kairos_review_last_run_seconds` | Cuánto tardó la última búsqueda diaria de memorias sin uso, en el proyecto donde más tardó |
| `kairos_review_last_run_proposed` | Memorias que propuso la última búsqueda de cada proyecto, sumadas |
| `kairos_review_last_run_failed` | Proyectos cuya última búsqueda falló o se interrumpió. Se repite al día siguiente; busca `review_failed` en los registros de `memory-worker`. Las tres valen 0 con `MEMORY_ARCHIVE_AFTER_DAYS=0` |
| `kairos_log_format_failures_total` | Líneas de registro que no se pudieron escribir |

En las dos `kairos_http_*`, `route` es la ruta tal como la declara la API (`/v1/jobs/{job_id}`), `mcp` para el MCP interno o `unmatched` si ninguna ruta atiende la petición, también cuando la ruta existe pero no con ese método (405). La dirección real, con sus identificadores, no aparece nunca. Para ver qué rutas van lentas:

```promql
histogram_quantile(0.95, sum by (le, route) (rate(kairos_http_request_seconds_bucket[5m])))
```

Los datos de la cola se leen de la base con una caché de 10 s. Los contadores viven en la memoria de la API y vuelven a 0 al reiniciar. `memory-worker` no sirve métricas por HTTP: míralo por la cola y por sus registros.

Las métricas de la sonda y de las copias están en **ficheros** del volumen `memory-backups`: `probe/kairos-probe.prom` y `kairos-offsite.prom`. Léelos con el colector de ficheros de texto de node_exporter.

## Sonda de ida y vuelta y cola

`admin probe` recorre el camino completo de un recuerdo con una clave que solo sirve para eso: escribe una nota, espera a que se indexe, la busca y la retira. Usa el proyecto `kairos-probe`, separado de los tuyos.

### Ponerla en marcha

Prepara una sola vez el proyecto y la clave. Necesita que ya exista un administrador:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin probe-provision
docker compose --profile memory-admin run --rm --no-deps memory-admin probe
```

La segunda orden hace una ejecución: sale con **0** e imprime `probe_ok`, o sale con **1** e imprime `probe_failed` con la etapa y el código. Para repetirla sola, arranca el servicio:

```sh
docker compose --profile probe up -d memory-probe
```

El servicio ejecuta `admin probe --loop`: una ejecución y una espera de `MEMORY_PROBE_INTERVAL` segundos, 300 por defecto, de 10 a 86400. Así, el periodo real es la duración de la ejecución más el intervalo.

`probe-provision` crea el proyecto `kairos-probe` (título `Kairos round-trip probe`, captura `summary`), una cuenta de servicio `kairos-probe` que no puede entrar al portal y una clave con permisos `read` y `write` solo en ese proyecto. La guarda en `/backups/probe/kairos-probe.key` y no la imprime. Puedes repetir la orden: reutiliza la clave si aún vale, y si no, crea otra y revoca la anterior. Usa `--as <usuario>` para elegir qué administrador firma la auditoría (`project.created`, `user.created`, `grant.created`, `probe.key_issued`).

| Error de `probe-provision` | Qué hacer |
|---|---|
| `project_foreign`, `actor_foreign` | Ya existe un proyecto o un usuario `kairos-probe` que no es de la sonda. Renómbralo o quítalo |
| `actor_disabled` | La cuenta de servicio está deshabilitada: actívala con `enable-user` |
| `operator_unknown`, `no_admin` | No hay un administrador activo con ese nombre, o no hay ninguno |
| `key_file_unsafe` | El fichero de la clave es un enlace o un directorio: quítalo |
| `busy` | Otra preparación está en marcha: espera |

### Etapas y códigos

| Etapa | Qué comprueba |
|---|---|
| `setup` | La configuración, antes de la primera petición |
| `write` | La API acepta la nota |
| `index` | El trabajador la indexa |
| `search` | La búsqueda por significado la encuentra. La consulta no comparte palabras con la nota, y una búsqueda solo léxica no debe encontrarla |
| `retire` | La nota se retira y deja de aparecer |

| Código | Qué significa | Qué hacer |
|---|---|---|
| `unreachable` | No hay conexión con `MEMORY_PROBE_URL` | Mira `memory-api` y la red |
| `unauthorized` | La clave no vale | Repite `probe-provision` |
| `rejected` | La API rechazó la petición; `http_status` dice cómo | Mira la política y los límites de esa clave |
| `blocked_by_proxy` | Un proxy de Cloudflare la bloqueó. No es la clave | Corrige la regla ([servidor remoto](server-install.es.md#cloudflare-delante-del-servidor)) |
| `server_error`, `bad_answer` | La API falló o contestó algo inesperado | Registros de `memory-api` |
| `timeout` | Se agotó `MEMORY_PROBE_TIMEOUT`. En `index`, casi siempre es el trabajador parado | `docker compose ps memory-worker` y sus registros |
| `job_failed`, `no_embed_job`, `not_found` | El trabajo de embeddings falló, no se creó o no se encuentra | Registros de `memory-worker` y Ollama |
| `semantic_unavailable`, `no_result` | La búsqueda semántica no está disponible o no encontró la nota | Ollama y `MEMORY_EMBEDDING_MODEL` |
| `still_active` | La nota sigue apareciendo después de retirarla | Guarda el informe para una incidencia |
| `key_unreadable`, `url_invalid`, `timeout_invalid` | Falta la clave o un ajuste no es válido | Corrige el ajuste o repite `probe-provision` |
| `busy` | Otra sonda está en marcha (`<MEMORY_PROBE_KEY_FILE>.lock`) | Espera |
| `interrupted` | Se detuvo con Ctrl-C o SIGTERM | Nada |
| `internal_error` | Error no previsto de la sonda | Guarda el informe para una incidencia |

En el informe, `retired` dice si la nota se retiró: `false` si no pudo y `null` si no se había escrito. `swept` son las notas que dejó una ejecución anterior y `purged` las filas borradas.

### Ajustes

| Variable | Opción | Por defecto |
|---|---|---|
| `MEMORY_PROBE_URL` | `--url` | `http://memory-api:8790` |
| `MEMORY_PROBE_TIMEOUT` | | 120 s, de 1 a 3600 |
| `MEMORY_PROBE_INTERVAL` | | 300 s. Un valor inválido termina con `interval_invalid` |
| `MEMORY_QUEUE_STUCK_SECONDS` | | 900 s por defecto. Un valor inválido se ignora con el aviso `probe_setting_ignored` |
| `MEMORY_PROBE_KEY_FILE` | `--key-file` | `/backups/probe/kairos-probe.key` |
| `MEMORY_PROBE_METRICS_FILE` | `--metrics-file` | `/backups/probe/kairos-probe.prom` |
| `MEMORY_PROBE_HEARTBEAT_FILE` | `--heartbeat-file` | `kairos-probe.heartbeat`, junto a las métricas |
| `MEMORY_PROBE_MEM_LIMIT`, `MEMORY_PROBE_CPUS` | | `256m` y `0` (sin límite) |

El servicio `memory-probe` toma de `.env` los cuatro primeros y los límites. `memory-admin` toma también los cuatro primeros, así que una ejecución a mano comprueba lo mismo que el servicio. Para otro valor en una sola ejecución, usa la opción o `-e`.

### Cuánto puede durar

- Todo el recorrido cabe en `MEMORY_PROBE_TIMEOUT`.
- La retirada tiene un presupuesto propio de **20 s**, con un plazo corto por petición (10 s). Una ejecución dura como mucho `MEMORY_PROBE_TIMEOUT` + 20 s.
- Después borra las filas de sus notas: 10 s para conectar y **15 s para toda la purga**, con un tope total propio de **25 s**. Si no llega, no borra nada y registra `probe_purge_failed` con `purge_timeout`.
- Al detener el servicio, la retirada tiene **8 s**. El Compose declara `stop_grace_period: 15s`; pon lo mismo si ejecutas la sonda en otro servicio.

El healthcheck (`python -m memory_platform.probe health`) mira el latido del bucle, `kairos-probe.heartbeat`. Admite `MEMORY_PROBE_INTERVAL` + `MEMORY_PROBE_TIMEOUT` + 20 s de retirada + 10 s de conexión + 15 s de purga + 2 s de lectura de la cola, más 60 s. Una sonda que falla no marca el contenedor como `unhealthy`; que el bucle se pare, sí. Vigila las dos cosas.

Una parada termina con `probe_interrupted` (salida 1) en **cualquier punto del ciclo**. Si el recorrido ya había salido bien, conserva el resultado ya escrito.

### Qué escribe y qué borra

- Al empezar retira las notas que dejara una ejecución anterior, como mucho 20 por ejecución. Si no puede, registra `probe_sweep_failed` y sigue.
- Al terminar borra de la base sus notas retiradas: la de esta ejecución y las retiradas hace más de 10 minutos. Solo en `kairos-probe`, y solo si ese proyecto es el de la sonda (`project_foreign` si no lo es).
- Quedan las filas de auditoría de la cuenta de servicio, unas 580 al día con el intervalo por defecto. Las borra [`prune-tables`](operations-tuning.es.md#borrar-datos-antiguos-prune-tables).
- Si no puede crear el fichero de bloqueo, sigue sin él y avisa con `probe_lock_unavailable` (`lock_unavailable`).

El servicio solo ve el subdirectorio `probe` del volumen `memory-backups` (`volume.subpath`), no tus copias. Necesita además el secreto de la base para la purga y la cola. **Sobre `memory_dsn`:** es el mismo acceso que usa la API, porque la instalación no tiene un rol con menos permisos.

Un despliegue recrea `memory-probe` si estaba en marcha (`probe_recreated`). A mano: `docker compose --profile probe up -d --force-recreate memory-probe`. Si hay ficheros `kairos-probe.*` en la raíz del volumen, son de una versión antigua: ejecuta `probe-provision` y bórralos.

### Métricas de la sonda

| Métrica | Qué dice |
|---|---|
| `kairos_probe_success` | 1 si la última ejecución salió bien |
| `kairos_probe_stage_seconds{stage}` | Duración de cada etapa |
| `kairos_probe_last_run_timestamp_seconds` | Cuándo terminó la última |
| `kairos_probe_last_success_timestamp_seconds` | Cuándo terminó la última que salió bien; 0 si ninguna |

Si no puede escribir el fichero, el informe dice `metrics_written: false`, registra `probe_metrics_failed` con `metrics_unwritable` y sale con 1 aunque el recorrido fuera bien. Un fichero viejo parecería sano.

### Cola atascada

`kairos_jobs_oldest_pending_seconds` crece cuando el trabajador no avanza, aunque la API siga sana. No cuenta los trabajos que esperan su reintento ni los que están en curso con su turno vigente.

La sonda lee lo mismo al acabar. Si pasa de `MEMORY_QUEUE_STUCK_SECONDS`, registra `queue_stuck` y sale con un código distinto de 0, aunque el recorrido fuera bien. En ese caso:

1. `docker compose ps memory-worker` y `docker compose logs --tail 100 memory-worker`.
2. `store_unavailable` apunta a la base; `job_failed` con `provider_*`, a Ollama.
3. Si acabas de importar muchos documentos, puede ser solo trabajo pendiente: mira si `kairos_jobs_queue_depth` baja.

### Reglas de ejemplo para Prometheus

[`docs/examples/prometheus-rules.yml`](examples/prometheus-rules.yml) trae `KairosProbeFailing`, `KairosProbeSilent`, `KairosQueueStuck`, `KairosQueueScrapeBroken` y `KairosJobsFailed`. Cárgalo con `rule_files:` y ajusta los umbrales. Mantén el de `KairosQueueStuck` igual a `MEMORY_QUEUE_STUCK_SECONDS`.

### La cola de cada cliente

Cada equipo con `kairos-mem` guarda en disco sus entradas hasta que el servidor las acepta. **El servidor no ve esa cola.** Compruébala en el equipo, dentro del repositorio:

- `kairos-mem doctor --online` dice cuántas entradas esperan y si el proyecto las admite.
- `kairos-mem sync` las envía, y dice cuántas rechazó Kairos y por qué.

Las causas y soluciones están en su página de [resolver problemas](https://github.com/daycry/kairos-mem/blob/main/docs/troubleshooting.es.md). Un equipo que aún tenga el cliente anterior usa `kairos doctor`: consulta [su guía en la versión 0.8.0](https://github.com/daycry/kairos/blob/v0.8.0/client/README.es.md).

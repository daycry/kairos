[English](operations-tuning.md) · **Español**

# Límites, rendimiento y ajuste

Los valores por defecto sirven para una instalación pequeña. Cambia uno solo si has visto un síntoma, de uno en uno, y mide antes y después con los mismos datos. Subir plazos o concurrencia a ciegas suele esconder el problema. Esta página es para el despliegue avanzado.

La lista completa de variables está en [configuración](configuration.es.md). Los límites de peticiones por clave están en [claves y acceso](operations-access.es.md#límites-de-peticiones-y-cuota).

## Cómo cambiar un valor

1. Pon la variable en `.env`. La [tabla por servicio](configuration.es.md#qué-variables-llegan-a-los-contenedores) dice quién la lee.
2. Recrea los servicios que la leen, que están en [esta tabla](configuration.es.md#qué-variables-llegan-a-los-contenedores). Por ejemplo:

   ```sh
   docker compose --profile memory up -d memory-api memory-worker
   ```

3. Comprueba qué recibe:

   ```sh
   docker compose exec memory-api env
   ```

Un valor fuera de rango impide arrancar, y el registro nombra la variable. `memory-admin` lee `.env` en cada orden, así que no hay nada que recrear.

### Cambios que no son una variable

Para otro puerto, red o etiqueta puedes escribir un `docker-compose.override.yml`. Compose lo lee por sí solo, pero **`deploy-memory.py` no lo usa nunca**. Despliega lo que dice el repositorio, y así un fichero olvidado no puede abrir un puerto ni cambiar un volumen en mitad de una actualización.

No lo ignora en silencio. Si hay uno, avisa en el plan, al empezar y al terminar, y el informe guarda el aviso en `warnings`. Después de cada despliegue o `--rollback`, vuelve a aplicar tu fichero. Sin nombres de servicio, para no dejarte `ollama`:

```sh
docker compose --profile memory up -d
```

Lo mismo vale para `docker-compose.override.yaml`, `compose.override.yml` y `compose.override.yaml`.

## Conexiones y plazos de la base

La API y el trabajador comparten sus conexiones en un grupo por proceso. Las órdenes de `memory-admin` se conectan aparte y sin límite de duración.

| Variable | Por defecto | Qué limita |
|---|---|---|
| `MEMORY_POOL_MIN`, `MEMORY_POOL_MAX` | `1`, `10` | Conexiones por proceso, hasta 100 |
| `MEMORY_POOL_TIMEOUT` | `5` s | Espera por una conexión libre. Al agotarse: 503 `store_busy` |
| `MEMORY_CONNECT_TIMEOUT` | `3` s | Espera para abrir una conexión |
| `MEMORY_STATEMENT_TIMEOUT_MS` | `15000` en la API, `30000` en el trabajador | Duración de una consulta. Al agotarse: 503 `store_timeout` |
| `MEMORY_TCP_KEEPALIVES_IDLE`, `MEMORY_TCP_KEEPALIVES_INTERVAL`, `MEMORY_TCP_KEEPALIVES_COUNT`, `MEMORY_TCP_USER_TIMEOUT_MS` | `30`, `10`, `3`, `30000` | Cuánto tarda en descartar una conexión que dejó de responder |

- **Cuántas hacen falta.** Una búsqueda completa usa hasta tres conexiones a la vez: diez cubren unas tres búsquedas simultáneas. El resto espera.
- **Antes de subir `MEMORY_POOL_MAX`**, mira si hay consultas lentas que retienen conexiones. PostgreSQL admite 100 en total: si las sumas de los servicios se acercan, sube también `max_connections` y deja sitio para `memory-admin`.
- **`MEMORY_POOL_TIMEOUT` y `MEMORY_CONNECT_TIMEOUT` deben diferir al menos en 1 s.** Si no, el proceso no arranca.
- **Mantén `MEMORY_STATEMENT_TIMEOUT_MS` por debajo de `MEMORY_REQUEST_TIMEOUT`** (30 s). La búsqueda semántica tiene sus propios plazos.

Para ver qué consultas están en marcha:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pid, state, wait_event_type, now() - query_start AS duracion, left(query, 80) FROM pg_stat_activity WHERE datname = 'agent_memory' AND state <> 'idle' ORDER BY query_start"
```

Tras una caída de la base, la API y el trabajador se recuperan solos. No hace falta reiniciarlos.

## El trabajador y sus reintentos

| Variable | Por defecto | Qué controla |
|---|---|---|
| `MEMORY_MAX_ATTEMPTS` | `3` | Intentos de un trabajo antes de darlo por fallido |
| `MEMORY_LEASE_SECONDS` | `240` s | Turno de un trabajo. El trabajador lo renueva cada tercio |
| `MEMORY_WORKER_WRITE_RETRY_SECONDS` | Igual que el turno | Cuánto insiste en guardar un resultado ya calculado |
| `MEMORY_WORKER_DB_BACKOFF_MAX` | `60` s | Espera máxima entre intentos con la base caída |
| `MEMORY_WORKER_LANES` | `2` | Trabajos a la vez: [uno o dos carriles](#uno-o-dos-carriles) |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` s | Plazo de un texto que cabe en un fragmento |
| `MEMORY_EMBED_BATCH_TIMEOUT` | `60` s | Plazo de cada lote de fragmentos |
| `MEMORY_EMBED_JOB_MAX_TIMEOUT` | `900` s | Tope de todos los lotes de un trabajo |

- **Base caída.** El trabajador sigue vivo, espera 1, 2, 4… segundos hasta el máximo y registra `store_unavailable`. Conserva en memoria el resultado que no pudo guardar.
- **Una caída más larga que el turno** puede costar un intento. Si esperas cortes largos, sube `MEMORY_LEASE_SECONDS`.
- **Fallo del proveedor.** Un error pasajero se reintenta hasta `MEMORY_MAX_ATTEMPTS`; uno definitivo queda fallido. Los códigos están en [trabajos fallidos](operations-troubleshooting.es.md#trabajos-fallidos).
- **Un solo trabajo a la vez en cada carril.** Lo que escribe una persona o un agente va antes que el relleno, pero no interrumpe el trabajo en curso.
- **Al parar, con dos carriles.** Cada carril termina el trabajo que tiene entre manos si puede en 35 s. Si no, lo suelta: el trabajo vuelve a la cola cuando acaba su turno, y el intento se gasta.
- **Si un carril falla con un error no previsto**, el trabajador entero para con `worker_lane_failed` y Docker lo vuelve a arrancar.

### Uno o dos carriles

El trabajador hace dos trabajos a la vez: las extracciones en un carril y todo lo demás en el otro. Una memoria nueva se encuentra por significado sin esperar a las extracciones que tiene delante.

- **Deja `2`** en el paquete rápido, donde los embeddings tienen su propio servicio, y siempre que la extracción use otro equipo o un servicio en la nube.
- **Pon `MEMORY_WORKER_LANES=1`** si un mismo Ollama o una misma tarjeta gráfica hace las dos cosas y no puede tener cargados los dos modelos. Cargaría uno y luego el otro en cada trabajo, y los dos tardarían más. Un embedding puede incluso agotar sus intentos y quedar fallido: [reinténtalo](operations-troubleshooting.es.md#trabajos-fallidos) después de poner `1`. Se nota porque aparece `provider_timeout` o porque sube `duration_ms` en `job_completed` en los dos carriles.

Con `1`, el trabajador hace un solo trabajo cada vez, del tipo que sea, como hasta la 0.12.1. Sin extracción, los dos valores indexan igual.

### Documentos largos

Un documento muy largo puede ocupar su carril unos 1.030 s con los valores por defecto. En un equipo sin GPU, 200 fragmentos tardaron entre 5 y 7 minutos. Si ves `provider_timeout` en documentos largos, sube `MEMORY_EMBED_BATCH_TIMEOUT` o baja `MEMORY_EMBED_BATCH` antes de tocar el tope global.

## Búsqueda y fragmentos

Cada búsqueda combina coincidencia de palabras y búsqueda por significado.

- **Palabras:** ignora tildes y reconoce formas en español e inglés. Si encuentra menos resultados de los pedidos, añade títulos parecidos para tolerar erratas, detrás de los exactos y con `lexical_match: "trigram"`.
- **Significado:** divide los textos largos en fragmentos y compara su vector. `matched_chunk` dice qué parte coincidió.

| Variable | Por defecto | Qué controla |
|---|---|---|
| `MEMORY_CHUNK_CHARS` | `1500` | Tamaño del fragmento, de 200 a 6.000 caracteres |
| `MEMORY_CHUNK_OVERLAP` | `200` | Solape. Debe ser menos de la mitad del tamaño |
| `MEMORY_CHUNK_MAX` | `200` | Fragmentos por texto, hasta 500. Lo que sobra no se busca por significado, y el recibo del trabajo lo dice con `chunks_truncated` |
| `MEMORY_EMBED_BATCH` | `8` | Fragmentos por petición a Ollama, hasta 64 |
| `MEMORY_VECTOR_INDEXES` | `nomic-embed-text:768` | Modelos y dimensiones con índice. Un cambio se aplica al [migrar](operations-upgrade.es.md#qué-bloquea-cada-migración) |
| `MEMORY_VECTOR_EXACT_FALLBACK_MS` | `1500` ms | Tiempo para la búsqueda exacta cuando el índice da pocos resultados |

**`partial` en una respuesta no es un fallo.** Significa que una capa no respondió a tiempo o que se alcanzó un tope (`candidates_truncated`). Si ocurre a menudo con filtros poco frecuentes, subir `MEMORY_VECTOR_EXACT_FALLBACK_MS` da más resultados y más espera. Reducir proyectos, capas o categorías ayuda más.

Cambiar el tamaño de los fragmentos no rehace los que ya existen.

### Varias búsquedas a la vez

Para buscar por significado, cada búsqueda necesita el vector de lo que se escribe. Kairos evita que se estorben:

- **No repite cálculos.** Durante 5 minutos, una búsqueda igual de la misma persona, con la misma aplicación, usa el vector que ya tiene, por ejemplo con **Ver más**. Solo guarda el vector, en memoria y nunca el texto. Los permisos y los resultados se miran cada vez.
- **En el paquete rápido, quien busca no espera a la indexación.** Medido con 2 procesadores y un documento largo indexándose: el vector de una búsqueda pasó de tardar 2,8 segundos a 0,1, y con ocho a la vez, de 12 a 0,8. Una búsqueda de más de unos 1.500 caracteres sí espera a la tanda en curso, para no gastar más memoria.
- **En el despliegue avanzado manda Ollama.** `MEMORY_EMBED_QUERY_SLOTS` dice cuántas búsquedas le piden el vector a la vez. Súbelo solo si Ollama atiende varias peticiones, con [`OLLAMA_NUM_PARALLEL`](https://docs.ollama.com/faq), y si `kairos_embedding_wait_seconds` muestra esperas. En el paquete rápido no existe: allí no serviría de nada.

Detrás hay otro tope, que no se cambia: la base de datos atiende dos búsquedas por significado a la vez.

### Rellenar los fragmentos que faltan

El despliegue lo hace solo en la fase `backfill`. A mano:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backfill-chunks
```

Encola un trabajo por cada documento o nota vigente sin fragmentos. Puedes repetirlo sin riesgo. `--max-jobs N` lo hace por tandas, `--project ID` lo limita y `--retry-failed` incluye los que fallaron.

`remaining: 0` significa que todo está *encolado*; `pending` dice cuántos faltan por terminar. Mientras tanto la búsqueda sigue funcionando. Calcula unos 2 s para encolar 1.000 recursos; el tiempo de verdad lo pone Ollama.

### No responder cuando nada encaja

La abstención hace que una búsqueda diga que no hay nada relevante en vez de devolver lo menos malo. Está apagada (`MEMORY_ABSTAIN_DEFAULT=off`) y necesita un umbral por modelo en `MEMORY_ABSTAIN_THRESHOLDS`. Sin umbral, una petición que la pida responde normal, con `abstention: "uncalibrated"`. `nomic-embed-text` no tiene hoy un umbral recomendado; véase [configuración](configuration.es.md).

## Borrar datos antiguos (`prune-tables`)

Algunas tablas solo crecen. **Kairos solo poda unas pocas cosas por sí solo:** los restos de las entradas con OAuth, según llegan otras nuevas; los [vectores que ya no usa nadie](#los-vectores-que-ya-no-usa-nadie), cada día, y los recuentos de [cuánto se usa cada memoria](operations-erase.es.md#qué-se-conserva), que borra a los 400 días, con los recibos de los lotes que los traen a los 90. Esta orden no toca los recuentos. Lo demás lo borras tú. Mira primero cuánto borraría:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
```

Después ejecútalo sin `--dry-run`. **El borrado es definitivo**: haz antes una [copia](operations-backup.es.md#hacer-una-copia-ahora).

| Tabla | Qué borra | Antigüedad por defecto | Variable |
|---|---|---|---|
| `login_attempts` | Intentos de acceso | 30 días | `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` |
| `web_sessions` | Sesiones caducadas o revocadas; nunca una viva | 30 días | `MEMORY_RETENTION_WEB_SESSIONS_DAYS` |
| `audit_events` | Auditoría | 365 días | `MEMORY_RETENTION_AUDIT_EVENTS_DAYS` |
| `oidc_states` | Accesos con Google ya usados o caducados | En cada ejecución | — |
| `oauth_clients` | Aplicaciones OAuth que se registraron y nunca obtuvieron un token. Los registros también limpian esta tabla: [límites](configuration.es.md#aplicaciones-oauth) | 30 días, fijos | — |
| `oauth_grants` | Accesos de aplicaciones OAuth ya terminados: los que no se completaron, y los demás 24 horas después de dar un token. Los de un equipo sin navegador, 10 minutos más tarde | En cada ejecución | — |
| `api_keys` | Solo tokens de aplicaciones OAuth caducados o revocados, si ninguna otra clave los necesita todavía para su cuota diaria. Nunca una clave `mp_`, un token de CI ni la clave de un servicio | 90 días, fijo | — |
| `events` | Capturas recibidas | **No se borran** salvo que lo pidas | `MEMORY_RETENTION_EVENTS_DAYS` |
| `jobs` | Trabajos fallidos que ningún cliente puede consultar ya | 90 días | `MEMORY_RETENTION_JOBS_FAILED_DAYS` |
| `embeddings` | [Vectores que ya no usa nadie](#los-vectores-que-ya-no-usa-nadie), con sus fragmentos | 7 días desde que se calcularon | `MEMORY_PRUNE_VECTORS_DAYS` |
| `invitations`, `pending_links` | Nada: **guardan el correo** de la persona, también cuando ya se han usado, revocado o caducado | **No se borran nunca**, tampoco con esta orden | — |

Cada `MEMORY_RETENTION_*` acepta de 1 a 36500 días; `MEMORY_PRUNE_VECTORS_DAYS` acepta también `0`, que no borra ninguno. Ponlas en `.env`, o en una sola orden con `-e`. **Hasta la 0.8.0 las de `.env` no hacían nada. Ahora borran**, también cuando se ejecuta `backup-cycle --prune-tables`, así que después de actualizar mira antes `--dry-run`.

```sh
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-admin prune-tables
```

- Memorias, documentos y versiones no se tocan nunca. De los vectores, solo los que ya no usa nadie. Para quitar un texto usa [`erase-text`](operations-erase.es.md); los identificadores de los eventos que borró no se podan nunca.
- **Piénsalo antes de activar `MEMORY_RETENTION_EVENTS_DAYS`.** Un evento borrado deja de aparecer en la actividad, y si un cliente lo reenvía se trata como nuevo. La antigüedad debe superar con holgura cualquier reenvío.
- `--table` limita la orden a una tabla y se puede repetir. `--batch` cambia las filas por transacción: 1.000 por defecto, hasta 5.000.
- Si se interrumpe, repítelo: lo ya borrado queda borrado y no hay lotes a medias. Cada ejecución deja una fila `retention_prune` en la auditoría.
- El fichero de la base no encoge. PostgreSQL reutiliza el espacio. Tras la primera poda grande conviene `VACUUM (ANALYZE) memory.<tabla>`. `VACUUM FULL` sí encoge, pero bloquea la tabla entera.
- En tablas de millones de filas no está medido: hazlo en una hora tranquila.

Para programarlo, usa cron o el programador de tu equipo. El servicio `memory-backup` no poda tablas, salvo que añadas `--prune-tables` a su orden; entonces también respeta el tope diario de vectores.

### Los vectores que ya no usa nadie

Un vector es lo que permite encontrar un texto por su significado. Al corregir una memoria, retirarla o publicar otra versión de un documento, el vector anterior ya no sirve para nada. **El worker borra esos vectores una vez al día**, con sus fragmentos, cuando hace más de 7 días que se calcularon. En una prueba con tres versiones por memoria, sobraban dos de cada tres, y buscar por significado tardó un 20 % menos sin ellos.

- **No se pierde ningún texto.** Un vector se vuelve a calcular a partir de él.
- **Lo que recuperas de la papelera** se encuentra por sus palabras en el acto, y por su significado en cuanto el worker lo indexa otra vez.
- **Lo archivado conserva los suyos**, porque se puede buscar.
- Cada día borra 10.000 como mucho, para que PostgreSQL no pase horas compactando el índice. Medido con 40.000 memorias: unos 9 minutos por tabla, y las búsquedas tardaron lo mismo mientras tanto. Con `prune-tables --table embeddings` los borras todos de una vez. Ahí cada vector cuenta uno, con todos sus fragmentos.
- `MEMORY_PRUNE_VECTORS_DAYS` cambia el plazo, de 0 a 36500 días. `0` no borra ninguno, ni cada día ni con la orden.
- Cada pasada deja una fila `vectors_prune` en la auditoría, con cuántos borró. Si falla, queda [`vectors_prune_failed`](operations-monitoring.es.md) en los registros de `memory-worker` y se repite al día siguiente.

## Topes de las lecturas del portal

El portal lee una parte acotada de los datos. Cuando un tope corta algo, la respuesta lo dice:

| Lectura | Como mucho | Cómo lo dice |
|---|---|---|
| Resumen (`GET /v1/overview`) | 100 proyectos. Por proyecto, 500 trabajos de cada estado, 5.000 memorias (20.000 en total) y 2.000 eventos (10.000 en total) | `jobs.capped`, `truncated` y `attention_more` |
| Proyectos (`GET /v1/projects`) | Los 100 primeros por `id` | `truncated` y `total`, solo con `?view=summary` |
| Listas recientes | 100 por página | `has_more` y `next_cursor` |
| Listas filtradas por validación | 10.000 memorias revisadas por página; una página puede venir vacía y tener siguiente | `has_more` y `next_cursor` |
| Sesiones, trabajos, historial y actividad filtrados por texto (`q`, solo en la API) | 10.000 filas revisadas por página, de la misma forma | `scan_limited`, `has_more` y `next_cursor` |
| Hechos buscados por texto | Los de las 10.000 memorias más recientes, hasta 2 millones de caracteres: entre ellas, primero las validadas. Una más antigua queda fuera aunque esté validada | `stats.truncated` en el mapa, `scan_limited` en la búsqueda |
| Resumen de una sesión | 2.000 memorias leídas, 50 mostradas | `truncated` |
| Mapa | 100 nodos de partida, 400 relaciones y 100 hechos | `stats.truncated` |

En una base de prueba con 598.000 memorias, el resumen de 100 proyectos tardó 1,1 s de mediana y las listas recientes, menos de 35 ms. El Mapa de un proyecto de 400.000 memorias tarda varios segundos. Si va lento, filtra por proyecto o categoría.

## Conectar con Ollama

El servicio `ollama` del Compose **no** es Ollama: es un proxy hacia tu servidor, el de `OLLAMA_UPSTREAM` (por defecto `host.docker.internal:11434`). Solo deja pasar `POST /api/embed` y `GET /api/version`. Todo lo demás, incluidos `/api/pull` y `/api/delete`, recibe 403.

`/api/chat` solo pasa con `OLLAMA_ALLOW_CHAT=1`, y solo hace falta con la extracción o las respuestas de corpus activadas. Tras cambiarlo:

```sh
docker compose --profile memory up -d --force-recreate ollama
```

En Windows y macOS, Docker Desktop resuelve `host.docker.internal` y no hay que hacer nada más.

### Ollama en un equipo Linux

El Compose añade `extra_hosts: ["host.docker.internal:host-gateway"]`, que apunta a la pasarela de `docker0`, normalmente `172.17.0.1`. Ollama debe escuchar ahí, y eso **no es seguro por sí solo**: cualquier contenedor puede llegar a una dirección del equipo, sin pasar por el proxy, y usar `/api/pull` o `/api/delete`. `DOCKER-USER` no lo evita, porque solo filtra `FORWARD`; este tráfico entra por `INPUT`.

1. **Haz que Ollama escuche solo en esa pasarela**: `OLLAMA_HOST=172.17.0.1:11434`. Compruébala con `docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'`. No escuches en todas las interfaces: abrirías también el puerto por IPv6, que estas reglas no cubren. Arranca Ollama después de Docker.
2. **Lee la subred de `egress`**, por la que sale el proxy. `<proyecto>` es `knowledge-graphs` salvo que uses otro:

   ```sh
   SUBNET=$(docker network inspect <proyecto>_egress --format '{{(index .IPAM.Config 0).Subnet}}')
   ```

3. **Acepta solo el propio equipo y esa subred.** Con `iptables`:

   ```sh
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -j DROP
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -s "$SUBNET" -j ACCEPT
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -i lo -j ACCEPT
   sudo netfilter-persistent save
   ```

   O con `ufw`, en este orden:

   ```sh
   sudo ufw allow from "$SUBNET" to any port 11434 proto tcp
   sudo ufw deny 11434/tcp
   ```

4. **Comprueba las dos cosas.** Esto debe agotar el plazo:

   ```sh
   docker run --rm --network knowledge-graphs_webui alpine wget -qO- -T 3 http://172.17.0.1:11434/api/version
   ```

   Y `ollama` debe seguir `healthy` en `docker compose ps`.

- **Las reglas dependen de la subred.** Si `docker compose down` borra la red y al volver tiene otra subred, quita la regla vieja y pon la nueva. Si no, el proxy recibirá `502` y la subred antigua seguirá aceptada.
- La regla admite a **todo** contenedor de `egress`. Con `docker-compose.backup-rclone.yml`, `memory-backup` también está ahí. Si no lo aceptas, usa un destino `dir:`.
- Nadie más llegará a ese Ollama. Si otro equipo debe usarlo, añade su dirección antes del descarte.

## Servidor sin modelo de lenguaje

Kairos no necesita un modelo de lenguaje: solo el de embeddings. La extracción (`MEMORY_EXTRACT_ENABLED`) y las respuestas de corpus (`MEMORY_CORPUS_ANSWER`) vienen apagadas. Si las activas, elige `MEMORY_LLM_MODEL` y pon `OLLAMA_ALLOW_CHAT=1`.

Al apagar la extracción, los trabajos `extract` en cola quedan fallidos con `extraction_disabled`. Si la vuelves a activar, un administrador del proyecto los recupera con `POST /v1/projects/{id}/extraction/reprocess`.

## Medir la calidad de recuperación (`retrieval-eval`)

Esta sección es para quien cambia el código de búsqueda, los fragmentos o el modelo de embeddings. La puerta mide si 72 preguntas inventadas encuentran su documento, en una base temporal:

```sh
docker build --target test -f server/memory_platform/Dockerfile -t kairos-test:local .
docker run --rm --network none -e MEMORY_RETRIEVAL_EVAL=1 kairos-test:local python -m memory_platform.tests.run_postgres
```

Sale con 1 si no llega a los umbrales de [`thresholds.json`](../server/memory_platform/tests/retrieval_eval/thresholds.json): recall@5 de 0,80 y MRR de 0,60, entre otros. Usa embeddings simulados: comprueba el código, no la calidad de un modelo.

**Con un modelo real**, usa un Ollama desechable, nunca el de tu instalación: un contenedor propio en una red propia, con el modelo ya descargado. Añade `-e MEMORY_RETRIEVAL_EVAL_PROVIDER=ollama -e MEMORY_RETRIEVAL_EVAL_OLLAMA_URL=http://<contenedor>:11434` y la red. Sin GPU tarda decenas de minutos. Con `nomic-embed-text` se midieron recall@5 1,00 y MRR 0,99. La puerta no queda en verde por una comprobación: en los textos largos, la búsqueda combinada ordena algo peor que la semántica sola. Es una deuda conocida.

**La abstención** se mide a la vez: la **abstención correcta** es la parte de 24 preguntas sin respuesta en las que se abstiene, y la **falsa**, la parte de las 72 con respuesta en las que también lo hace. Un exceso de falsas deja la puerta en rojo con `abstention_false`. Para buscar el umbral de un modelo real, desde `server/`:

```sh
python -m memory_platform.tests.retrieval_eval.measure_abstention --ollama-container kairos-calib-ollama --port 21434 --eval-image kairos-test:local
```

Crea su propio Ollama temporal, nunca el Ollama del equipo, y lo borra al terminar. Tarda unos 45 minutos en CPU. El resultado es un umbral o `uncalibrated` con el motivo.

Las demás pruebas y la integración continua están en el [README](../README.es.md).

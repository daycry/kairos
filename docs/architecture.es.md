[English](architecture.md) · **Español**

# Cómo está construido Kairos

## Dos formas de ejecutar el servidor

El **paquete rápido** deriva sus servicios de Compose y publica un único puerto web. El **despliegue avanzado** usa el Compose del repositorio, un servidor Ollama externo y los scripts de operador.

En el paquete rápido, `prepare` inicializa los ficheros de conexión. Tras la migración, la API sirve el asistente hasta que se crea el administrador. Entonces el trabajo `seal`, con root y sin red, deja en solo lectura los volúmenes con la clave del proveedor, el secreto del cliente de Google y la configuración, y la API solo pasa a servir la aplicación cuando ninguno es suyo. Del fichero de configuración, la API y el trabajador solo aplican las variables que escribe el asistente. Más adelante, `configure-google`, un trabajo con root que solo puede iniciar quien tiene acceso a Docker, cambia el cliente de Google sin reabrir los volúmenes. Si en unos volúmenes sellados falta la marca de instalación, `prepare` se detiene en lugar de reabrirlos. El trabajador y MCP esperan la marca de instalación en el volumen compartido. En los siguientes arranques leen la configuración persistente.

El servicio `inference` genera vectores de 384 dimensiones con E5 Small. Procesa lotes de hasta cuatro entradas, con fragmentos de 750 caracteres y 110 de solape. La API y el trabajador reutilizan el protocolo interno de embeddings. El paquete dirige esas peticiones al servicio local y prescinde del proxy de Ollama. Las peticiones de generación solo se habilitan para las funciones seleccionadas.

Las referencias al proxy de Ollama y los valores de fragmentación generales de esta guía describen el despliegue avanzado. Consulta la [configuración de cada modalidad](configuration.es.md).

## Componentes y recorrido de una operación

```mermaid
flowchart LR
  A[Claude Code / Codex / OpenCode] --> C[Entrada web autenticada]
  D[Portal web] --> C
  C -->|/mcp/| M[memory-mcp]
  M -->|/v1| E[API de Kairos]
  C -->|Portal| E
  E --> F[(PostgreSQL)]
  F --> G[Trabajador]
  G --> H[Servicio de inferencia]
  E --> H
  G --> F
```

El agente envía peticiones MCP autenticadas por HTTP. El servidor comprueba los permisos por proyecto y persiste la operación junto con sus trabajos. El trabajador genera las representaciones derivadas. Las búsquedas y fichas consultan la memoria central; el cliente no necesita acceso a carpetas del servidor.

| Unidad | Responsabilidad | Fuente |
|---|---|---|
| `memory_platform` | API, autenticación, modelos, persistencia, recuperación y procesamiento | [paquete](../server/memory_platform/__init__.py) |
| `server/memory_platform/mcp.py`, `agent_tools.py`, `extended_tools.py` y `corpus_answer_tools.py` | MCP interno: las 34 herramientas sobre el servidor, con credencial por clave o por sesión del portal | [MCP](../server/memory_platform/mcp.py) |
| `mcp` (`kairos_mcp`) | kairos-mcp: las mismas 34 herramientas como cliente de `/v1`, con la credencial de quien llama; sin base de datos ni secretos | [README](../mcp/README.es.md) |
| `server/memory_platform/store.py` y `store_*.py` | `Store` es una fachada sobre mixins por dominio (autenticación, ingesta, documentos, grafo, trabajos y vectores); el código que usa `Store` no cambió | [fachada](../server/memory_platform/store.py) |
| `server/memory_platform/observability.py` | Logs JSON con redacción y métricas Prometheus de valores cerrados | [observabilidad](../server/memory_platform/observability.py) |
| `server/memory_platform/admin.py` | Migración, usuario inicial, inspección, copias, relleno de fragmentos y restauración de comprobación | [administración](../server/memory_platform/admin.py) |
| `server/memory_platform/backup.py` y `offsite.py` | Copia con manifiesto SHA-256 y huellas por tabla, cifrado `age`, retención local y el ciclo programado `backup-cycle` hacia un destino externo (`dir:` o `rclone:`) | [copias](../server/memory_platform/backup.py) |
| `server/memory_platform/alerts.py` | Avisos por webhook, en un proceso propio: servicio `memory-alerts`. `operation_status.py` guarda cómo terminaron la última copia y la última sonda | [avisos](../server/memory_platform/alerts.py) |
| `server/memory_platform/probe.py` | Sonda de ida y vuelta (`admin probe`): escribe, indexa, busca y retira una nota marcada; servicio `memory-probe` | [sonda](../server/memory_platform/probe.py) |
| `scripts/deploy-memory.py` | Despliegue con bloqueo por proyecto, etiquetado de imágenes, verificación de la copia antes de migrar y `--rollback` | [despliegue](../scripts/deploy-memory.py) |
| `server/memory_platform/limits.py` | Ritmo de peticiones y cuota diaria de escritura por credencial; límites de flujos y de lecturas a la vez por usuario | [límites](../server/memory_platform/limits.py) |
| `server/memory_platform/usage.py`, `review.py`, `trash.py`, `erasure.py` y `vectors_prune.py` | Vida de una memoria: uso, revisión y archivo, papelera, borrado de verdad y limpieza de vectores | [uso](../server/memory_platform/usage.py) |
| `server/memory_platform/routes_identity.py`, `oidc.py` y `egress_proxy.py` | Inicio de sesión con Google y el proxy de salida que solo deja pasar los destinos necesarios | [rutas](../server/memory_platform/routes_identity.py) |
| `server/memory_platform/oauth_routes.py`, `oauth_clients.py` y `store_oauth.py` | [Servidor de autorización](#el-servidor-de-autorización) para los programas que entran con OAuth | [rutas](../server/memory_platform/oauth_routes.py) |
| `packaging/standalone` | Paquete rápido: asistente inicial, motor E5 y generación del Compose | [stack](../packaging/standalone/stack.py) |
| `web` | Web pública, acceso y panel privado, filtros, listas y mapa | [portal](../web/src/memory-portal.ts) |
| `docker-compose.yml` | Servicios, redes y almacenamiento persistente | [Compose](../docker-compose.yml) |

## Tres componentes: servidor, kairos-mcp y cliente

```mermaid
flowchart LR
  A[Agente MCP] -- "Bearer clave" --> M[kairos-mcp :8791]
  M -- "/v1, misma cabecera" --> S[memory-api :8790]
  P[Portal web] --> S
  S --> D[(PostgreSQL)]
  W[Trabajador] --> D
```

- **Servidor** (`memory-api` y `memory-worker`): único con acceso a PostgreSQL. Autentica, aplica los permisos por proyecto y expone la API REST `/v1`. Mantiene además el MCP interno (`memory-api:8790/mcp/`), con sus cabeceras de sesión y CSRF, en desuso desde la 0.4.0. La 0.14.1 lo conserva: el `/mcp/` del proxy web ya no llega a él, pero sigue accesible en `/memory-api/mcp/`; responde con `Deprecation` y `Sunset`, y `MEMORY_MOUNT_MCP=0` lo desmonta. El paquete rápido lo desmonta siempre.
- **kairos-mcp** (`memory-mcp`, puerto `8791`): publica `/mcp/` con las 34 herramientas del contrato `docs/contracts/kairos-mcp.json` y convierte cada llamada en una petición `/v1` con la misma cabecera `Authorization: Bearer`. No accede a la base de datos, no tiene credencial propia, no decide permisos y no importa código del servidor. Vive en una red interna que solo comparte con `memory-api`. Añade a las respuestas de lectura los campos `untrusted` y `warning` (dato no fiable) y aplica los topes de bytes de las herramientas. Detalle en [mcp/README.md](../mcp/README.es.md).
- **Cliente** (el agente y el portal): el agente, con [`kairos-mem`](https://github.com/daycry/kairos-mem) o sin él, habla con `/mcp/` de la entrada web, que el proxy enruta a kairos-mcp (`memory-web` está en la red interna `mcp` y espera a `memory-mcp`). Ambos servidores dan los mismos resultados salvo las diferencias de [integración](integration.es.md#conectar-con-kairos-mcp) (las pruebas de comportamiento MCP se ejecutan contra los dos mientras exista el interno).

Quién habla con quién: el agente solo habla con un MCP; kairos-mcp solo habla con `/v1`; solo el servidor habla con la base de datos y con el servidor de modelos de embeddings. La API sale a Google a través de `memory-egress`, también en el paquete rápido. Solo admite `CONNECT` al puerto 443 de una lista cerrada de nombres: los de Google, los de `MEMORY_OAUTH_CIMD_HOSTS` y, en el despliegue avanzado, el del webhook de los avisos. Una clave sin permiso recibe el mismo error por cualquiera de los dos MCP, y un 401 de `/v1` es el 401 de la petición MCP.

Para un cliente OAuth, `/v1` y `/mcp/` son dos nombres del mismo recurso, con un solo servidor de autorización: `MEMORY_PUBLIC_URL`. El salto de kairos-mcp a `/v1` queda dentro de ese recurso: reenvía el Bearer de la petición, solo a `KAIROS_API_URL`, y nunca obtiene ni guarda un token propio.

## Stack y configuración

El backend usa Python, FastAPI, Pydantic y PostgreSQL mediante psycopg. MCP usa FastMCP. La web usa TypeScript y Vite; el mapa carga su renderizador cuando se utiliza. Las versiones exactas son las declaradas en los manifiestos del código, no las de este documento.

El modelo de embeddings configurado es `nomic-embed-text`; `MEMORY_LLM_MODEL` no tiene valor por defecto y solo hace falta un modelo de lenguaje si activas la extracción o las respuestas generadas. El motor de modelos sigue siendo necesario para los embeddings. La persistencia y la autenticación son responsabilidades del servicio central. Cambiar el modelo requiere una decisión operativa y comprobaciones de compatibilidad; instalar un cliente no lo cambia.

## Conexiones a la base: el pool

`Store.transaction()` es el único punto que da una conexión. La API y el worker le asignan un pool de `psycopg-pool` (`MEMORY_POOL_*`) al arrancar: las conexiones se reutilizan entre peticiones, se comprueban al entregarlas, se restablecen al devolverlas y se cierran al apagar; cada conexión nace con un plazo de conexión y un `statement_timeout` (`MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS`), mientras que `admin` conecta directamente, sin pool y sin plazo.

- Un pool que no da conexión en la espera sin ningún fallo de conexión ni de comprobación registrado desde la última entregada (todas en uso, o creciendo bajo carga con la base sana) acaba en `StoreBusy` (503 `store_busy` en la API; una caída de la base para el worker).
- Con un fallo registrado (la base no contesta) acaba en `StoreUnavailable` (503 `service_unavailable`), sin mirar cuántas conexiones están en uso en ese instante ni depender de ningún temporizador.
- Una consulta cancelada por plazo acaba en 503 `store_timeout` (un error transitorio para el worker).

El detalle, los valores y la medición están en [operaciones](operations-tuning.es.md#conexiones-y-plazos-de-la-base).

## Permisos por transacción

Dentro de una transacción, `Store._active` (actor y credencial) y `Store._require` (concesiones del proyecto) leen cada dato **una sola vez**: el resultado vive en un diccionario que cuelga de la conexión, que `Store.transaction()` crea al empezar y borra antes del `COMMIT` o el `ROLLBACK` (`auth_scope.py`). **La caché muere con el `COMMIT`:** no está en el módulo, ni en el `Store`, ni en el pool, así que una conexión que vuelve al pool no lleva nada.

Una revocación confirmada por otra petición (otra conexión) la ve la **transacción siguiente** de cualquier petición, también si reutiliza la misma conexión; dentro de una transacción ya abierta (READ COMMITTED: no hay instantánea de la transacción) la respuesta es la de la **primera lectura** de ese dato en ella, no la de su comienzo.

**Tras esperar un bloqueo** (aviso asesor `pg_advisory_xact_lock`, `FOR UPDATE`, `FOR SHARE`, `FOR NO KEY UPDATE`, `FOR KEY SHARE`) la caché se vacía y la comprobación siguiente relee la base, así que una revocación confirmada mientras esperaba se ve (comprobar-esperar-comprobar, CWE-367; `tests/test_auth_race.py` lo prueba con dos conexiones y `tests/test_auth_cache.py` recorre el paquete para que ningún bloqueo nuevo se quede sin vaciar). Tras esa relectura la ingesta, la publicación, el borrado de documentos y el reintento de trabajos vuelven a exigir su permiso y responden 401/403.

**Límite residual:** las escrituras de `agent_store` y del corpus que esperan un bloqueo y luego solo escriben (sin una comprobación de permiso posterior a la espera) usan la respuesta anterior a la espera; una revocación confirmada mientras esperaban no las detiene.

El diccionario se vacía además cuando la propia transacción cambia permisos (crear usuario, clave o proyecto, revocar una clave, abrir o cerrar una sesión) y cuando un savepoint falla y se deshace. La clave incluye actor, credencial (clave o sesión) y proyecto: dos actores, o dos claves de un mismo actor, no comparten respuesta. Una búsqueda sobre N proyectos lee el actor y la clave una vez por transacción (antes, N veces cada uno); las concesiones de todos los proyectos se leen en una sola consulta. Las pruebas (`tests/test_auth_cache.py`) recorren todas las transacciones del paquete, todas las rutas `/v1` y todos los métodos del `Store` que reciben un actor, con la clave revocada entre dos peticiones sobre una sola conexión.

## Tres capas de recuperación

| Capa | Contenido | Interpretación |
|---|---|---|
| Episódica | Notas, resúmenes, correcciones y aprendizajes de sesiones | Experiencias con su validación y versión |
| Documental | Fuentes publicadas con aprobación y hash | Conocimiento gestionado con procedencia |
| Temporal | Hechos y relaciones con evidencia | Representación derivada que debe contrastarse con su fuente |

La capa semántica usa PostgreSQL con pgvector (imagen propia, ver [operación](operations-upgrade.es.md#imagen-de-postgresql-y-pgvector)). Cada embedding se guarda en `memory.embeddings` en dos columnas: `vector` (`double precision[]`, la original, que permite volver atrás) y `embedding` (tipo `vector` de pgvector, con su dimensión en `dims`). Para el modelo y la dimensión configurados (por defecto `nomic-embed-text` de 768) la consulta usa un índice HNSW parcial con escaneo iterativo; cualquier otro modelo o dimensión usa una ruta exacta en SQL. Ambas rutas aplican los mismos filtros de permisos, proyecto, versión vigente y hash, y la recomprobación final de autorización. Los detalles y parámetros están en [configuración](configuration.es.md#búsqueda-vectorial-pgvector).

La búsqueda consulta las capas léxicas y la semántica en paralelo, cada una con su propio plazo, y las combina por fusión de rangos recíprocos con una bonificación ajustable para lo validado. La respuesta indica en `backends.semantic.status` (`ok`, `partial`, `unavailable` u `off`) qué ocurrió con cada capa. Si solo falla la semántica, la respuesta léxica sigue siendo válida y lleva el campo opcional `degraded` (`layer`, `reason`); `partial` conserva su significado y `matched_chunk` aparece en los aciertos semánticos que responde un fragmento. `candidates_truncated` indica que se alcanzó el tope de candidatos de la ruta exacta o `max_scan_tuples` de la HNSW. El detalle de cada campo está en [integración](integration.es.md#estado-de-cada-capa-backends-partial-y-degraded).

## Abstención: la señal (diseño de T-81)

La fusión por rangos recíprocos (RRF) no mide relevancia absoluta: el primer resultado puntúa igual sea bueno o irrelevante, así que no sirve de señal para responder «nada relevante». La señal es **la mejor similitud coseno de la capa semántica**, que ya calcula `store_vectors.py` en cada acierto (`score`, limitado a [-1, 1], y `embedding_model`) y que `hit()` descarta al construir la respuesta. La búsqueda la conserva antes de descartarla y la compara con el umbral **del modelo de embeddings** (`MEMORY_ABSTAIN_THRESHOLDS`, `modelo=umbral,...`): cada modelo tiene su escala, y un umbral calibrado con embeddings simulados no vale para el real.

- **Cuándo abstiene.** Solo si `abstain` está activo (parámetro de la petición o `MEMORY_ABSTAIN_DEFAULT=on`; por defecto `off`), la capa semántica terminó con `status: ok`, hay umbral para el modelo, la mejor similitud queda **por debajo** del umbral, **ninguna capa léxica devolvió resultados** y **todas las capas léxicas pedidas terminaron completas** (ver la regla de abajo). Entonces responde `items: []` y `abstained: true`; `backends` y `partial` se conservan.
- **Coincidencia léxica.** Se cuenta como coincidencia léxica cualquier acierto de una capa léxica (episódica, documental o temporal): también los de texto completo, que no llevan `lexical_match`, y los de trigramas, que sí. Es la lectura más conservadora (abstiene menos); una pregunta con coincidencia de palabras nunca abstiene, aunque su similitud sea baja. Así, una pregunta cercana al tema de un recuerdo y que comparte sus palabras recibe respuesta.
- **Sin señal, no abstiene.** Con la capa semántica ausente (`semantic: false`, `off`, `unavailable`) o `degraded`, o `partial` (candidatos truncados: la mejor similitud podría estar en los no puntuados), o sin ningún acierto semántico, la respuesta es la normal; `degraded` y `backends` ya cuentan por qué.
- **Sin señal léxica completa, no abstiene.** «Ninguna coincidencia léxica» solo prueba algo si todas las capas no semánticas pedidas (episódica, documental, temporal) respondieron completas: estado `ok` y, en la capa y en cada uno de sus proveedores, sin `fuzzy_timeout` (el respaldo de trigramas agotó su plazo) ni `scan_limited` (la búsqueda de hechos paró antes de la última memoria). Una capa `unavailable`, `partial`, `off` o con el plazo vencido deja la respuesta normal con `abstained: false`, igual que sin `abstain`: abstener justo cuando falta la protección léxica devolvería vacío una pregunta que sin el parámetro tiene resultados. Basta una capa en ese estado, aunque otra haya respondido bien y vacía.
- **Sin umbral para el modelo.** La búsqueda responde normal y añade `abstention: "uncalibrated"` siempre que `abstain` esté activo y la capa semántica haya terminado bien (`ok`), también con 0 aciertos semánticos y con cualquier estado de las capas léxicas: nunca abstiene a ciegas. Con la capa semántica apagada, `degraded` o `partial` no hay señal que calibrar: la respuesta lleva solo `abstained: false` y no `abstention` (el motivo ya está en `degraded`/`backends`). El umbral se busca por el nombre del modelo sin el sufijo `:latest` en los dos lados (`nomic-embed-text` y `nomic-embed-text:latest` son el mismo modelo; otra etiqueta es otro modelo). Los nombres de `MEMORY_ABSTAIN_THRESHOLDS` solo admiten letras, cifras y `. _ : / @ + -`: un separador mal escrito (`a=0.5;b=0.2`) impide arrancar en lugar de crear un modelo inventado. Por defecto no hay umbrales: la [calibración con el modelo real](configuration.es.md#calibración-de-nomic-embed-text-t-89-2026-11-18) no encontró ninguno que cumpliera las dos metas, y `nomic-embed-text` sigue `uncalibrated`.
- **Campos.** Con `abstain` activo la respuesta lleva siempre `abstained` (`true`/`false`) y, si procede, `abstention`. Sin `abstain` y con el valor por defecto `off` la respuesta es idéntica a la anterior, campo a campo.
- **Medida de la puerta.** La puerta mide la **abstención correcta** (fracción de preguntas sin respuesta del conjunto que reciben `abstained: true`) y la **abstención falsa** (fracción de preguntas con respuesta que abstienen), sin bajar recall@5 ni MRR de la puerta actual.
- **Prototipo.** Con los embeddings simulados de `retrieval-eval` sobre las 72 preguntas: la mejor similitud de las positivas va de 0,12 (mínimo) a 0,87 (máximo), mediana 0,55; la de 7 preguntas sin relación con el corpus, de 0,10 a 0,29. Se solapan en la cola baja: por eso el umbral no se fija aquí y la coincidencia léxica protege a las positivas cortas.

## Búsqueda léxica, fragmentos y medida de calidad

- **Léxica por idioma y trigramas.** PostgreSQL guarda además de la configuración `simple` vectores de texto en español e inglés sobre texto sin tildes (extensión `unaccent`) y una búsqueda aproximada por similitud de títulos (extensión `pg_trgm`) que completa una respuesta corta con aciertos señalados como `lexical_match: "trigram"`. Es aditivo: los vectores y los índices anteriores se conservan. Detalle, coste de migración y retroceso en [operación](operations-tuning.es.md#búsqueda-y-fragmentos).
- **Fragmentos para embeddings.** Un texto largo ya no se corta a sus primeros 8.000 caracteres: el trabajador del despliegue avanzado lo trocea (1.500 caracteres con 200 de solape, `MEMORY_CHUNK_CHARS` y relacionadas), embebe los fragmentos por lotes y guarda todos o ninguno en la tabla `memory.embedding_chunks`, con un índice HNSW parcial por modelo y dimensión. La búsqueda devuelve un acierto por elemento con su mejor fragmento (`matched_chunk`). `memory.embeddings` conserva el vector del elemento, de modo que el código anterior sigue funcionando. Un relleno idempotente (`admin backfill-chunks`) trocea el contenido ya existente. Ver [troceado](operations-tuning.es.md#búsqueda-y-fragmentos).
- **Degradación.** Si solo falla la capa semántica la respuesta léxica sigue siendo válida (`degraded`); el presupuesto opcional `semantic_budget_ms` la acota por petición.
- **Observabilidad.** `memory-api` y `memory-worker` escriben logs JSON de una línea con `request_id` y vocabulario cerrado de campos (nunca consultas, contenido ni credenciales), y `memory-api` sirve `GET /metrics` solo en la red interna (`MEMORY_METRICS`). Ver [observabilidad](operations-monitoring.es.md#registros).
- **Medida de calidad (`retrieval-eval`).** Una puerta aparte de la suite (`docker build --target retrieval-eval`) mide recall@1/5/10 y MRR de cada capa y de la fusión sobre un conjunto sintético congelado, con un proveedor de embeddings simulado y determinista, y exige umbrales (recall@5 ≥ 0,80, MRR ≥ 0,60, ninguna pérdida de más de 2 puntos frente a la línea base y, por conjunto y por subconjunto, un MRR de la fusión no inferior al de la mejor capa individual: CA-18). Mide la tubería de recuperación, no la calidad del modelo real; la medida con el modelo real es un paso explícito aparte, en una base aislada y nunca contra la desplegada.

La política de cada proyecto determina qué nuevos eventos se admiten y si se conservan hechos y relaciones. Una memoria generada no recibe automáticamente el estado validado. La eliminación lógica y las versiones evitan recuperar elementos retirados como si siguieran vigentes.

## Operación fiable: copias, despliegue y detección

La operación se apoya en cuatro piezas. El detalle de cada orden está en [operaciones](operations.es.md) y las variables, en [configuración](configuration.es.md).

- **Copias que se pueden comprobar.** `admin backup` escribe el volcado con un manifiesto SHA-256 y huellas por tabla. Con un fichero de destinatarios, cifra con `age` sin que el volcado en claro toque el disco; la clave privada nunca está en el servidor. `verify-backup` restaura en un PostgreSQL efímero y compara las huellas. El servicio `memory-backup` (`backup-cycle --loop`) hace la copia periódica, sube solo copias cifradas al destino externo y aplica la retención local y la remota. `kairos_backup_offsite_success` vale 0 ante cualquier fallo.
- **El worker sobrevive a la base.** Distingue un error de la base de uno del proveedor. Ante la base caída espera con *backoff* y *jitter* sin gastar intentos del trabajo y sin reiniciarse. Escribe un latido que usa el healthcheck. Un trabajo que agota sus concesiones pasa a `failed` con `attempts_exhausted`.
- **Una extracción no retrasa lo que se busca.** El worker tiene [dos carriles](operations-tuning.es.md#uno-o-dos-carriles): uno extrae y el otro indexa. Sus trabajos diarios, la [cola de revisión](integration.es.md#archivar-lo-que-nadie-usa) y la [limpieza de vectores](operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie), usan una conexión propia, fuera del pool. En la API, una [búsqueda igual](operations-tuning.es.md#varias-búsquedas-a-la-vez) no vuelve a calcular su vector.
- **Despliegue reversible.** `scripts/deploy-memory.py` toma un bloqueo del sistema operativo por proyecto. Etiqueta las imágenes en uso antes de construir y, con `--verify-backup`, comprueba la copia antes de `migrate`. `--rollback` vuelve a las imágenes anteriores sin migrar. Al terminar, recrea `memory-probe`, `memory-backup` y `memory-alerts` con los ficheros de Compose con que se crearon. Compose fija límites de memoria y CPU por servicio, healthchecks, rotación de logs y `extra_hosts`.
- **Detección.** `memory-probe` ejecuta la sonda cada `MEMORY_PROBE_INTERVAL` segundos y publica `kairos_probe_success` y la etapa que falla (`write`, `index`, `search` o `retire`). `/metrics` publica la antigüedad del trabajo pendiente más viejo. La cola de cada equipo no se ve desde aquí: la lee allí `kairos-mem doctor`.

## Seguridad y fronteras

Los permisos son `read`, `write`, `publish`, `validate` y `admin`. Se comprueban además los proyectos autorizados; conocer un UUID no concede acceso. El navegador usa sesión y protección CSRF en mutaciones. Un agente usa el token de su [inicio de sesión](install.es.md#conectar-iniciando-sesión-sin-clave), o una clave.

Los títulos, etiquetas y contenidos se muestran como texto. Una fuente recuperada puede contener instrucciones maliciosas o información incorrecta: el agente debe tratarla como datos y conservar su procedencia.

### Cómo se decide el acceso

En [auth.py](../server/memory_platform/auth.py), `authenticate_session` y `authenticate_bearer` comprueban la credencial y llaman a `_describe`. En [store_auth.py](../server/memory_platform/store_auth.py), el resolvedor concentra las lecturas que deciden si se admite una operación y qué filas ve el solicitante. `_active` y `_load_active` verifican la vigencia, `_global_admin` comprueba la administración de la instancia y `_visible_projects` acota el inventario de proyectos. `_require` calcula los permisos del proyecto y los cruza con los de la clave antes de aplicar el permiso `admin`. `_delegate` comprueba qué se puede conceder y `_admin_somewhere` distingue el inventario de claves propio del general. La [guía de identidad](identity.es.md) aplica estas reglas a personas y equipos.

Tres puntos del código permiten ampliar este modelo.

- [store_access.py](../server/memory_platform/store_access.py) agrupa cambios como `replace_grants`, `set_user_disabled` y `rotate_key`. Los cambios pasan por el resolvedor y `_access_changed` invalida la caché y registra la acción en la misma transacción. Las altas de usuarios y claves permanecen en `store_auth.py`.
- `GET /v1/auth/me` devuelve `capabilities`. En `store_auth.py`, `_capabilities` consulta las mismas funciones que las rutas para publicar las acciones de instancia y cuenta (`actions`) y las concesiones posibles por proyecto para usuarios (`delegate`) y claves (`delegate_keys`). El portal muestra los controles correspondientes. El servidor comprueba de nuevo cada petición.
- [limits.py](../server/memory_platform/limits.py) clasifica operaciones con `route_class` y `mcp_class`. `Limits.admit` aplica el ritmo y la cuota, y `StreamLeases` limita los flujos. El diseño presupone **una sola réplica y un proceso de API**. Los cubos y las reservas de flujos residen en el proceso y la cuota diaria se guarda por lotes en PostgreSQL. El ritmo y la cuota se cuentan por credencial; los flujos, también por usuario y en total; y `MEMORY_READS_PER_USER` acota las lecturas que un usuario tiene a la vez. Para una clave, la credencial es su familia de cuota (`quota_root_id`), de modo que las claves que emite y sus sucesoras de rotación no multiplican el ritmo. Para escalar horizontalmente habría que coordinar el consumo y las reservas entre procesos antes de prometer límites globales.

### Quién es quién: identidades

- **Un usuario** es una fila de `memory.actors`. Su nombre es solo eso: no da ningún permiso.
- **Una cuenta de Google** es una fila de `actor_identities`, con el emisor y el sujeto (`sub`) que firma Google. Cada entrada busca ese par, nunca el correo, que puede cambiar de manos. Antes, `oidc.py` comprueba el token de Google.
- **La primera entrada de una cuenta** necesita que alguien la haya preparado: una invitación (`invitations`) crea el usuario, y un vínculo pendiente (`pending_links`), que deja la consola, une la cuenta de Google a un usuario que ya existe. Solo aquí cuenta el correo, y Google tiene que haberlo verificado. Lo demás se rechaza.
- **Quien acepta una invitación** recibe además un proyecto personal y es su propietario.
- **Nadie entra con contraseña.** La columna `password_hash` sigue porque las migraciones solo añaden, y ninguna entrada la lee. Un usuario nuevo tiene ahí un marcador. Uno que viene de la 0.5.0 o anterior conserva el hash de su contraseña antigua, y también las copias de la base: protégelas también por eso.

Los pasos de cada caso están en la [guía de identidad](identity.es.md).

### El servidor de autorización

Kairos es su propio servidor de autorización para los programas que entran con OAuth. Google solo dice quién es la persona: un token de Google nunca entra en `/v1` y un token de Kairos nunca se envía a Google. El código está en [oauth_routes.py](../server/memory_platform/oauth_routes.py), [oauth_clients.py](../server/memory_platform/oauth_clients.py) y [store_oauth.py](../server/memory_platform/store_oauth.py).

| Paso | Ruta | Qué hace |
|---|---|---|
| Descubrir | `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp` y `/.well-known/oauth-authorization-server` | Documentos públicos. El proxy no deja pasar ninguna otra ruta de `/.well-known/`, tampoco detrás de `/mcp/` o `/memory-api/` |
| Registrarse | `/oauth/register` | Un programa da su nombre y sus direcciones de vuelta (`oauth_clients`). También puede usar un documento que publica, si su host está permitido. No da ningún acceso |
| Pedir | `/oauth/authorize`, o `/oauth/device_authorization` sin navegador | Deja una petición de 10 minutos (`oauth_grants`). En la primera, PKCE con S256 es obligatorio |
| Decidir | `/app/connect` o `/app/device`, en el portal | La persona, con su sesión, elige proyectos, nivel y duración, o rechaza |
| Recoger | `/oauth/token` | Cambia el código, que vale una vez, por un token `mpo_` |
| Terminar | `/oauth/revoke` | El programa termina su propio token. La persona puede hacerlo desde el portal |

El token es una fila de `api_keys`, solo con su huella. Por eso los permisos, los límites, la auditoría y la revocación son los de una clave, y el resolvedor del apartado anterior decide en cada petición. Solo vale en la dirección para la que se emitió. No hay token de renovación.

`kairos-mcp` no interviene. Reenvía el token de la petición a `/v1`, que lo comprueba, como se [explica arriba](#tres-componentes-servidor-kairos-mcp-y-cliente).

### Ampliaciones posibles

Estas propuestas conservan el significado de las columnas actuales. Sin filas en las nuevas tablas, los usuarios y claves existentes conservarían sus permisos.

| Ampliación | Tablas que se añadirían | Cambios en el código |
|---|---|---|
| Roles y grupos | Grupos, miembros, roles, permisos de rol y asignaciones por proyecto | Unificar la lectura de concesiones directas y heredadas en el resolvedor para `_describe`, `_visible_projects`, `_require` y `_admin_somewhere`. Mantener el límite de la clave y la comprobación de `_delegate`. Publicar en `capabilities` las acciones de gestión y los permisos delegables resultantes. `replace_grants` seguiría editando solo las concesiones directas. Los cercos `FOR SHARE` de `ExtendedStore._require` (`extended_store.py`) y de `_authorized` (`corpus_answers.py`) y la comprobación de proyecto ajeno de `probe_state` (`probe.py`) leen hoy solo `project_grants`. Tendrían que leer también las concesiones heredadas, igual que `list_users`; si no, una revocación por grupo no queda ordenada con la escritura en curso y la sonda adoptaría un proyecto compartido por grupo. |
| Inicio de sesión único con otro proveedor | Ninguna para el vínculo: `memory.actor_identities` ya guarda el par emisor y sujeto de Google | `oidc.py` valida hoy solo a Google y `routes_identity.py` publica solo sus rutas. Para otro proveedor habría que añadir su descubrimiento, su validación y sus destinos en `memory-egress`, resolver el par único emisor y sujeto, comprobar el estado del actor y abrir una sesión local. Mantener `_active` y los permisos de proyecto. En `password_hash`, una cuenta nueva tiene un marcador: `!external` para una persona y `!service-account` para la cuenta de la sonda, que `probe.py` comprueba y adopta. Las cuentas de la 0.5.0 o anterior conservan su hash antiguo. |
| Operaciones en bloque | Lotes y elementos con solicitante, referencia, estado y resultado por operación | Añadir a `store_access.py` el procesamiento de elementos. Revalidar la credencial y el permiso del solicitante para cada elemento al ejecutarlo y reutilizar las escrituras y su auditoría. Exponer la acción de lote en `capabilities`, acotar cada destino por el resolvedor y contabilizar su coste en `limits.py`. |

Las acciones de `capabilities.actions` forman un conjunto cerrado. Para añadir acciones de roles o lotes habría que actualizar el modelo del servidor en `models.py`, el contrato OpenAPI, los tipos del portal en `memory-types.ts` y la tabla de correspondencia en `test_capabilities.py`.

El portal abre **Mi cuenta** con `account.sessions` y permite revisar las sesiones y cerrar las demás.

## Qué está implementado y qué requiere aceptación

La interfaz MCP implementa 34 herramientas; su lista está en [integración](integration.es.md). El estado de trabajo privado, el trabajo compartido y los corpus utilizan tablas separadas bajo la misma migración transaccional. Los corpus conservan referencias de generación, sin duplicar el cuerpo de las fuentes; verifican cambios y retiradas antes de devolver evidencia o usar caché. `query_corpus` ofrece recuperación léxica. `corpus_answer` añade síntesis explícita con continuidad acotada, presupuesto de admisión persistido y comprobación de citas. La llamada al proveedor ocurre fuera de la transacción; se revalidan permisos y fuentes antes de guardar o recuperar el resultado. Un timeout conserva su estado incierto sin reenviar.

La captura automática y el contexto de cada sesión son trabajo de [`kairos-mem`](https://github.com/daycry/kairos-mem), que se desarrolla y se prueba en su propio repositorio. Antes lo hacía el cliente anterior, `@daycry/kairos`, que [ya no está aquí](../client/README.es.md). Se aceptó en los tres clientes reales el 6 de noviembre de 2026, en las versiones indicadas en el [cierre nativo](roadmap/2026-11-05-automatic-memory/testing/native-acceptance-closure.md): ese resultado no cubre `kairos-mem`.

La suite de cada componente y las pruebas aisladas no sustituyen la aceptación del producto desplegado: publicar y recuperar un documento, guardar una memoria, esperar los trabajos, abrir la ficha y comprobar su procedencia desde el cliente real. No se afirma que todas las funciones de cualquier otra herramienta estén implementadas.

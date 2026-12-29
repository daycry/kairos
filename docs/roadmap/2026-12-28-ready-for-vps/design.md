# Kairos listo para el VPS — diseño

| | |
|---|---|
| **Estado** | aprobado |
| **Fecha** | 2026-12-28 |
| **Plan** | [`improvement-plan.md`](improvement-plan.md) · **Tareas**: [`tasks.md`](tasks.md) |

Este documento manda sobre el plan. `mp/` es `server/memory_platform/`. Leído en el código de la 0.13.0 (`45c0e3bb`). Sin migración: la base sigue en la versión 24 del esquema.

## 1. Vectores que ya no usa nadie (T-02 y T-03)

### Qué es «no vigente»

Lo que ya dice `current_resource(include_archived=True)`, la condición que usan la búsqueda y `STALE_UNCHUNKED`: la versión y la huella no son las actuales, o la memoria está retirada o sustituida, o la memoria de la que se extrajo ya no es la misma. **Lo archivado es vigente**, y conserva sus vectores. No se escribe una segunda condición.

El plazo se cuenta con `embeddings.created_at` y `embedding_chunks.created_at`, cuándo se calculó el vector. La base no guarda cuándo algo dejó de estar vigente, y no hace falta añadirlo: todo lo que vuelve pide su vector otra vez.

### Cómo vuelve algo, y quién pide su vector

| Camino | Qué pasa | Quién lo pide |
|---|---|---|
| Recuperar una memoria de la papelera | Versión nueva | `trash._restore`, con `store._jobs` |
| Recuperar lo que se extrajo de ella | **La misma versión** | `trash._bring_back`, siempre, con `BACKFILL_ENQUEUE` |
| Volver a extraer | Versión nueva | `store_ingest._materialize_extract` |
| Versión nueva de la memoria de origen que no quita nada | El enlace de lo extraído se mueve en la misma transacción: nunca deja de estar vigente | No hace falta |
| Desarchivar | Nunca dejó de ser vigente | No hace falta |
| Publicar otra versión de un documento | Versión nueva | `publish_document` |
| Recuperar algo con los embeddings apagados | No se pide nada | `backfill-chunks`, en el siguiente despliegue o a mano |

Retirar una corrección no devuelve lo que corregía, y un documento retirado no vuelve. El único camino delicado es el segundo, porque la fila que se borra y la que se vuelve a escribir tienen la misma clave.

### Cómo se borra

`prune_tables` recorre tablas con una clave de una columna. Estas tienen cinco y seis, y van juntas, así que lleva una función propia, `prune_vectors`, en `mp/vectors_prune.py` (nuevo). El informe de `prune-tables` las enseña como una entrada más, `embeddings`, que cuenta grupos.

**La unidad es el grupo** `(project_id, item_id, resource_type, version, model)`: un vector y todos sus fragmentos. Su antigüedad es la fecha **más reciente** de todos ellos. Se borra entero o no se toca. Hace falta porque, al recalcular, un vector igual conserva su fecha y los fragmentos se escriben de nuevo.

Por cada lote, en una transacción con `lock_timeout` de 1 segundo:

1. **Elegir** hasta 200 grupos no vigentes y con plazo cumplido, en orden de clave y a partir del último. Se miran las dos tablas: puede haber fragmentos sin vector.
2. **Bloquear** con `FOR NO KEY UPDATE SKIP LOCKED` las filas de `memory_items` o `documents` de esos recursos y las de sus memorias de origen; el origen primero, como los demás. Lo que otro tiene bloqueado, y lo extraído de un origen bloqueado, se deja para el día siguiente. `FOR SHARE` no serviría: es el que usa el worker, y los dos entrarían a la vez.
3. **Borrar en otra sentencia**, que repite la condición entera y el plazo del grupo. Con `READ COMMITTED`, una sentencia nueva ve lo confirmado antes de empezar, y el bloqueo impide que cambie después.

**Por qué no basta una sola sentencia.** La limpieza puede ver retirada una memoria extraída; alguien la recupera con la misma versión; el worker reescribe su vector; y la limpieza borraría la fila nueva, porque PostgreSQL solo vuelve a mirar la fila bloqueada, no las otras tablas. Quedarían fragmentos sin vector, y `backfill-chunks` no lo arregla.

**Interbloqueos.** La limpieza no bloquea ningún trabajo y nunca espera por una memoria. El worker escribe vectores con la memoria bloqueada (`FOR SHARE`), que choca con `FOR NO KEY UPDATE`: o la tiene él y la limpieza se la salta, o la tiene la limpieza y él espera a que acabe el lote.

**Tope: 10.000 grupos por pasada diaria**, con 50 ms entre lotes. Medido: borrar 10.000 vectores cuesta 0,4 segundos, pero compactar después el índice, 56. Lo hace `autovacuum` a su ritmo, y el tope evita que la primera limpieza de una base grande lo tenga ocupado horas. La orden manual no tiene tope.

### Quién la ejecuta

- **Sola, cada día:** una clase nueva, `vectors_prune.Daily`, con la forma de `review.Maintenance`: hilo y conexión propios, transacciones cortas que `stop` puede cancelar, y nunca lanza un error. **No comparte su interruptor**: funciona aunque `MEMORY_ARCHIVE_AFTER_DAYS` sea 0. Al parar, las dos se detienen a la vez, no una tras otra, para caber en los 45 segundos.
- **Una vez al día:** en **una** transacción toma `pg_try_advisory_xact_lock` y, **en otra sentencia**, busca la última fila `vectors_prune` entre las 100.000 más nuevas de `audit_events` y, si tiene más de 24 horas o no hay, inserta la suya con el estado `interrupted`. Esa fila excluye a otro worker y sobrevive a un corte: se vuelve a intentar al día siguiente. Al acabar la completa con las filas borradas o el código del fallo.
- **Sin recorrer la auditoría:** la tabla no tiene índice por acción. Por eso solo se miran las 100.000 filas más nuevas, por `id`. Si en un día hubiera más, la limpieza se repetiría, y no encontraría nada que borrar.
- **A mano:** `prune-tables`, con `--dry-run`.

`MEMORY_PRUNE_VECTORS_DAYS`: 7 por defecto; de 0 a 36500; 0 apaga la diaria **y** hace que la orden diga `no_window`, como `events` sin plazo. Va en el bloque del servicio (worker y API, porque en el paquete rápido la orden se ejecuta dentro de la API) y en el de retención (`memory-admin` y copia).

### Trabajos terminados: no se borran

Medido con 40 memorias y 40 documentos de tres versiones: de 480 trabajos terminados, 360 los cita una captura que no se borra, 40 son de la versión vigente y solo 80 se podrían quitar, los de versiones viejas de documentos. Son filas pequeñas. No compensa el riesgo ni otra variable. Quien quiera menos ya tiene `MEMORY_RETENTION_EVENTS_DAYS`.

## 2. Búsquedas simultáneas (T-04 y T-05)

Medido en el servicio del paquete, con 2 procesadores y el equipo cargado, con `measure_query_embeddings.py`:

| Mediana de la espera por el vector | Hoy | Con dos turnos y la conexión abierta |
|---|---|---|
| 1 búsqueda, sin indexación | 126 a 166 ms, según la carga del equipo | 150 a 194 ms |
| 1 búsqueda, con un documento indexándose | 2.768 ms | 224 ms |
| 4 a la vez, con indexación | 7.481 ms | 475 ms |
| 8 a la vez, con indexación | 12.183 ms, más que el plazo de 10 s: se responden sin la parte semántica | 1.055 ms |
| Lotes de indexación por minuto | 22 | 18 |

### Un turno para quien busca y otro para la indexación

- La API manda la cabecera `X-Kairos-Caller: query`. Sin ella, la petición es de indexación. El servicio no mira el texto, y Ollama no lee esa cabecera.
- En `inference.py` hay dos `asyncio.Lock` en lugar de un cerrojo de hilo. `onnxruntime` admite llamar a la misma sesión desde varios hilos. Así corren como mucho dos cálculos a la vez: uno de cada clase.
- Con el turno tomado, una búsqueda mira `await request.is_disconnected()` antes de calcular: la que se abandonó mientras esperaba no se calcula. Esperar no ocupa ningún hilo.
- Las tandas son las de hoy: los vectores no cambian y no hay que reindexar.
- **Se descartó** un solo turno con prioridades: con la API pidiendo de una en una, la búsqueda siguiente aún no ha llegado cuando se decide quién entra, y se alternaría como hoy.
- Una búsqueda abandonada cuando ya se está calculando termina: son unos 150 ms y no frena la indexación.
- **Solo va en paralelo una búsqueda de una ventana** (512 tokens, unos 1.500 caracteres: casi todas). Una más larga necesita tanta memoria como una tanda de indexación, así que toma los dos turnos, primero el de búsquedas y luego el de indexación, y mira si se abandonó con los dos ya tomados. No hay interbloqueo: la indexación nunca pide el de búsquedas. Se tokeniza antes de pedir turno.
- La indexación suelta su turno entre una tanda y la siguiente, así que una búsqueda larga espera como mucho a la tanda en curso.
- **Memoria máxima**, con búsquedas de una ventana llena, búsquedas de 8.000 caracteres y tandas llenas a la vez: 665 MB hoy y 671 MB así (+1 %). Sin la regla anterior eran 791 (+18 %), y quitar la reserva de memoria de `onnxruntime` la subía a 826.

### Conexión

`Embeddings` guarda un `httpx.AsyncClient`, creado en la primera petición. Medido: 138 ms con una conexión nueva y 63 ms con una abierta. Casi todo es crear el cliente, que carga los certificados del sistema cada vez.

- Las conexiones inactivas se sueltan a los 3 segundos (`keepalive_expiry`), antes de los 5 con los que el servidor las cierra: nunca se usa una que se esté cerrando. El cliente sigue vivo, que es lo que cuesta crear. Sin reintentos propios.
- Si el bucle actual no es el que creó el cliente, como en algunas pruebas, se crea otro.
- `Ollama` (`/api/chat`) sigue igual: nadie lo pide, y un fallo ahí deja el trabajo en duda.
- Se cierra al parar la API y el worker.

### No repetir

`QueryVectors`, en `mp/providers.py`, delante de `Embeddings` y solo para búsquedas:

- **Clave:** cuenta (`actor['id']`), credencial (`key_id`), modelo y texto, todo en un SHA-256. La credencial, para que una aplicación no averigüe por el tiempo qué buscó su dueño con otra. El texto no se guarda.
- **Tope:** 256 entradas y 5 minutos. `MEMORY_EMBED_QUERY_CACHE_SECONDS`, de 0 a 3600; 0 la apaga.
- **Dos iguales a la vez:** el cálculo va en una tarea propia con el plazo del proveedor. Cada búsqueda la espera con el suyo, protegida con `asyncio.shield`.
- **Cuando se va la última**, la entrada sale del mapa **antes** de cancelar la tarea: quien llegue en ese instante empieza otra y no recibe una cancelación ajena. La excepción de una tarea sin nadie esperando se recoge.
- **Un fallo no se guarda.** Lo reciben quienes esperaban, y la siguiente lo vuelve a intentar.
- **Métrica:** `kairos_query_vectors_total{outcome}`, con `hit`, `shared` y `miss`. Sin cuenta ni texto.
- Solo se guarda el vector. `require_each` sigue comprobando los permisos en cada búsqueda.

### Cuántas a la vez

`MEMORY_EMBED_QUERY_SLOTS`, de 1 a 8 y 1 por defecto: el hueco de las búsquedas en la API. El worker mantiene el suyo de 1. En el paquete rápido subirlo no acelera nada, porque su servicio calcula las búsquedas de una en una; en el avanzado sirve si Ollama tiene `OLLAMA_NUM_PARALLEL` mayor que 1. Detrás hay otro tope de 2 búsquedas vectoriales en la base (`mp/retrieval.py`), que no cambia.

## 3. Reintento en bloque (T-06 y T-07)

`POST /v1/jobs/retry`, operación `memory_retry_jobs`, clase `write`.

```json
{"project_id": "p", "state": "failed", "limit": 50, "cursor": null}
```

- `state`: `failed`, que coge los que cumplen `RETRYABLE` (los mismos que `GET /v1/jobs?retryable=true`), o `unknown`. `limit`: de 1 a 50.
- Respuesta: `{"retried": 48, "skipped": 2, "has_more": true, "next_cursor": "…"}`. `skipped` son los que otro tenía bloqueados o ya habían cambiado.
- **Página:** por `(created_at, id)` descendente, con el cursor de `portal_store` ligado al proyecto y al estado. Los de `unknown` siguen siendo `unknown` hasta que el worker los comprueba, así que sin cursor se repetirían los mismos. `next_cursor` sale de la página **elegida**, no de la bloqueada: si no, los saltados se repetirían.
- **Bloqueo:** se eligen sin bloquear y se bloquean **por `id`** con `SKIP LOCKED`, el orden de la papelera y de `erase-text`. Después se repite el estado, se invalida el permiso guardado y se vuelve a comprobar, como en `retry_job`.
- Mismo cambio de estado que `retry_job`: `failed` pasa a `pending`, `unknown` se queda. `attempts` no se toca.
- Sin permiso, o con un proyecto que no existe, el mismo error que hoy.
- Se añade a la tabla de clases de `mp/limits.py`. No lleva aviso en `features`: el portal se publica con el servidor.

En el portal, `resend` hace una petición. Diagnóstico sigue reintentando de uno en uno.

## 4. Restaurar con una orden (T-08 y T-09)

```sh
python scripts/restore-memory.py --copy <fichero> [--identity <clave privada>] [--apply]
python scripts/restore-memory.py --undo [--apply]
```

`<fichero>` es una ruta, o `volume:<nombre>` para una copia del volumen `memory-backups`. Importa `deploy-memory.py` como módulo, con una sola instancia de `Deployment`, un solo `prepare()` y su mismo bloqueo. No lo lanza como proceso, porque se negaría: el bloqueo ya está cogido.

`Deployment.apply()` se parte en dos métodos sin cambiar lo que hace un despliegue:

- **`build_phase`**: registrar la versión en marcha, etiquetar las imágenes anteriores, construir y `check_settings`, en ese orden. **Acaba ahí.** Así `--rollback` sigue teniendo a dónde volver, y un ajuste rechazado se descubre con el servicio en marcha.
- **`start_phase`**: levantar PostgreSQL, preparar los volúmenes, mirar si hay usuarios, calcular la huella de antes, copia, migración, cuenta inicial, relleno, arranque y comprobación. Todo eso tiene que ver la base **ya intercambiada**: antes, la huella sería la de la vieja y la orden fallaría al comparar. La copia y las comparaciones del contenido son opcionales: un despliegue las hace y la restauración las apaga.

### Pasos

| # | Paso | Servicio |
|---|---|---|
| 1 | Bloqueo, restos de un corte, copia y manifiesto, versión del esquema (no mayor que la del código) y sitio en disco | En marcha |
| 2 | `build_phase` | En marcha |
| 3 | Con `--identity`, descifrar en un contenedor sin red | En marcha |
| 4 | Crear `memory_restore_<marca>`, restaurar y comparar con el manifiesto | En marcha |
| 5 | Poner al día el esquema de la restaurada | En marcha |
| 6 | Apuntar qué estaba en marcha y parar todo lo que usa la base | **Parado** |
| 7 | En la restaurada: repetir los borrados y **después** cerrar accesos; comprobar que queda quien administre | Parado |
| 8 | Intercambiar los nombres, en una transacción | Parado |
| 9 | `start_phase`, y los servicios opcionales que estaban en marcha | Vuelve |

- **Los pasos 4 y 5 usan el PostgreSQL que está en marcha**, sin recrearlo: con la imagen nueva, `up` cortaría el servicio antes de comprobar la copia. Solo se levanta si estaba parado o con `--fresh`.
- **Marca:** la fecha y seis letras al azar. La base anterior pasa a llamarse `agent_memory_before_<marca>`. Los nombres se comprueban con una expresión fija antes de usarlos en SQL.
- **Dirección de la base restaurada:** en un fichero, por `MEMORY_DSN_FILE`. Nunca en los argumentos ni con `-e`.
- **Sitio en disco:** se pide libre tres veces el tamaño de la base actual más el del volcado; sin base actual, diez veces el volcado, que está comprimido. Es una estimación, y la orden lo dice.
- **En el paso 9 no hay otra copia** de las que hace un despliegue: la copia de origen y la base anterior ya están, y alargaría la parada. El contenido tampoco se vuelve a leer con el servicio parado: ya se comparó con su manifiesto y se migró en los pasos 4 y 5. Después de arrancar no se compara, porque los clientes envían lo que tenían pendiente y la huella cambia con razón.
- **Una base grande:** los índices de los vectores se construyen con la memoria de la migración (256 MB) y sin paralelo, porque el contenedor tiene 64 MB de memoria compartida. Al acabar se ejecuta `ANALYZE`. Cada orden tiene una hora, y `--backup-timeout` la cambia.
- **Volver a arrancar lo que había**, cuando algo falla antes del intercambio, es `docker start` de los mismos contenedores, buscados por sus etiquetas: `docker compose start` pide también los servicios de los que dependen, y `memory-migrate` no existe en un despliegue hecho con `deploy-memory.py`. Con `up` se crearían otra vez con las imágenes nuevas sobre una base sin migrar.
- **Los opcionales** se arrancan con `up` y los ficheros de `recorded_compose_files`, también si la comprobación final falla. Si la sonda estaba en marcha y su clave no vino en la copia, se ejecuta `probe-provision`.

### Lo que se retiró después de la copia

**La regla: todo lo que en la copia da acceso y en la actual no está, o está más limitado, se cierra. Solo se quita, nunca se da.** Es una sola orden de `memory-admin`, `restore-withdrawn`, que lee la base actual y escribe en la restaurada, como `restore-check` con sus dos direcciones. Todo va en una transacción de la restaurada, menos los borrados, que tienen las suyas. Los permisos y proyectos de una clave no se comparan: no cambian nunca después de crearla.

La lógica está en `mp/restoring.py`. Las escrituras de permisos van en `store_access.py`, que es la puerta que admite `test_auth_cache`; las lecturas nuevas se añaden a su lista con el motivo.

| Qué | Cómo se sabe | Qué se hace en la restaurada |
|---|---|---|
| Claves revocadas, y claves que ya no existen | Por `id` | `revoked_at` |
| Claves rotadas o con menos plazo | `replaced_by`, `expires_at` | Se copian el plazo **menor** y `replaced_by` |
| Sesiones del portal | **Todas** | Se cierran. Volver a entrar cuesta un clic |
| Usuarios desactivados | `disabled` | `disabled` |
| Administradores que dejaron de serlo | `is_admin` | Se quita |
| Permisos | Los que la actual no tiene | Se quitan |
| Identidades de Google | Las que la actual no tiene con el **mismo usuario** | Se quitan |
| Invitaciones y enlaces | Los que no están **abiertos** en la actual: usados, consumidos, revocados o ausentes | Se revocan |
| Autorizaciones de aplicaciones | Todas las `pending` y `approved` | `denied`; `oidc_states` se vacía |
| Ofertas de propiedad | Las que no son iguales en la actual | Se vacían |
| Dueño de un proyecto | Es otro en la actual | El actual si existe en la restaurada; si no, ninguno |

Un usuario de la actual que no está en la copia no aparece. La orden lo dice con un número, igual que avisa de que la política de captura y los límites de cada clave vuelven a los de la copia.

**Siempre queda quien administre.** Si después de cerrar no hay ningún administrador activo con una identidad de Google, la orden se detiene antes del intercambio, vuelve a arrancar lo que había y enseña las órdenes para arreglarlo. Con `--accept-no-admin` sigue.

### Los borrados para siempre

Se saben por las marcas que dejan, no por la auditoría, que se poda. Van **antes** que los accesos, porque `erase-text` necesita un administrador activo.

- **Memorias y documentos:** las versiones con la marca `erased` en la actual y sin ella en la restaurada, agrupadas por memoria. Una versión que no está en la copia se salta.
- **Un proyecto entero:** borra además listas de trabajo, colecciones, títulos y datos de la auditoría. Se repite entero cada fila `text.erased` de proyecto de la auditoría actual que **no está en la auditoría de la restaurada**, comparando proyecto y `happened_at`. No se comparan fechas con la de la copia: la del manifiesto es la del final del volcado, y un borrado hecho mientras se copiaba se perdería. La lista se lee antes de repetir ningún borrado.
- **Si la auditoría actual se podó** (su fila más antigua es posterior a la copia), esa comparación no basta. Entonces cuenta también la lista de trabajo `erased` con el estado vacío y la huella `BLANK`, si en la copia no estaba así.
- **Si queda duda**, no se decide sola: un proyecto con memorias o documentos borrados en la actual, con la auditoría podada y sin esa lista, sale por su nombre, y la orden se detiene antes de parar nada. Se sigue con `--project-erased <id>` o `--project-kept <id>` para cada uno.
- Llama a las funciones de `erase-text` con el motivo fijo `text erased`, hecho solo de palabras admitidas. El `ANALYZE` de sus tablas, una vez al final.
- **Los proyectos retirados del todo** (`kairos-it-retire`) no se repiten: son de pruebas de integración. Sus claves sí se cierran.

### Si la base actual no lo sabe todo

Pasa cuando no se puede leer, cuando está vacía y cuando **la copia se hizo en un tiempo que la base en uso no vivió**, porque entonces se usaba otra. Para saberlo, el estado guarda esos tiempos (`missing`) y cada orden se los pasa a la siguiente:

- **Al restaurar:** los de la base en uso, más el que va de la fecha de la copia al intercambio. Si no se sabía todo, ese empieza en el principio.
- **Al volver atrás:** los que tenía la base anterior, más el que va del intercambio de la restauración al del `--undo`.

Una copia de dentro de un tiempo así no se conoce. Si es el de la última restauración y su base apartada existe, esa sí lo sabe: la orden pide volver atrás primero.

Solo una base dañada es ilegible (`restore_in_use_unreadable`). Un fallo de Docker o un plazo agotado no lo es: la orden se detiene sin cambiar nada.

La orden lo dice y se detiene antes de parar nada. Con `--accept-unknown` sigue: cierra sesiones, invitaciones, enlaces, ofertas y autorizaciones, y **revoca todas las claves** salvo que se añada `--keep-keys`. Además retira lo que la base en uso sí dice, solo de los usuarios y proyectos que están en las dos, y repite los borrados que puede reconocer. No cambia ningún dueño. Un proyecto borrado entero que en la copia ya consta como borrado queda en duda, porque pudo seguir usándose: se decide con `--project-erased` o `--project-kept`. Antes de parar avisa de lo que no puede saber: usuarios desactivados, permisos e identidades retirados, y textos borrados. Recuerda repetir los `erase-text` apuntados. Una base ilegible tampoco se renombra si PostgreSQL no lo permite: entonces la restaurada entra en un volumen nuevo solo con la guía manual, y la orden lo dice.

### Volver atrás

`--undo` pone otra vez en servicio la base anterior, con los pasos 5 a 9 y estas diferencias:

- Comprueba `content-manifest` de la anterior **antes** de migrarla. Si no lo supera, se niega y no para nada.
- **Solo repite lo que pasó después del intercambio.** La anterior es más nueva que la copia: tiene claves, permisos, identidades y textos que la restaurada nunca tuvo, y no hay que quitarlos. Por eso, justo antes del intercambio, la restauración guarda en `open-<marca>.json` el momento y lo que quedó **abierto** en la restaurada: usuarios activos, administradores, permisos, identidades con su usuario, dueños, claves con su plazo, invitaciones, enlaces y ofertas. Solo la restauración escribe ese fichero; un `--undo` que falla no lo cambia.
- `--undo` cierra en la anterior lo que **pasó de abierto a cerrado desde entonces**, y también lo que se abrió y se cerró después, que solo dice la auditoría. A una persona invitada otra vez la reconoce por su cuenta de Google. Un cierre que ya venía de la copia no cuenta: alguien pudo reabrirlo antes de restaurar. El plazo menor de una clave que está en las dos sí se copia siempre.
- **Los borrados** salen de lo que la base en uso borró desde ese momento. Una versión se busca por su evento, nunca por su número: cada base pudo escribir su propia versión 2. El evento de una extracción sale de ese número, así que en ella cuenta también **el instante**; el de una persona o un cliente, no, porque pudo enviarse a las dos. Una memoria o un proyecto borrados enteros se borran enteros.
- **Si el evento se podó**, nadie puede saberlo: la orden nombra las versiones y se detiene antes de parar nada. Con `--accept-unknown` sigue y las deja.
- Lo que está abierto en la anterior y no en la que se usa se queda, y la orden dice cuánto es.
- Las sesiones del portal se cierran todas.
- **Si falta `open-<marca>.json`, se niega.** Con la regla general podría borrar texto legítimo.
- El fichero tiene identificadores, estados y fechas; ningún texto, correo ni huella de clave.
- Antes de seguir dice cuántas memorias y documentos se escribieron desde la restauración, porque dejarán de verse.
- La restaurada se conserva, con el nombre `agent_memory_undone_<marca>`.

### Cortes

`status.json`, en `restore-<proyecto>`, dentro del **directorio de los secretos**, que ya es privado y está fuera del repositorio y de la nube. Guarda la orden (`copy` o `undo`), la marca, el paso, los servicios que estaban en marcha con sus ficheros de Compose, y la última restauración que acabó bien. Se escribe **antes** de cada paso y acaba en `complete`. No tiene direcciones ni claves.

Al repetir cualquier orden con un estado sin completar, primero para los contenedores que siguieran trabajando para la que se cortó. Después manda lo que hay en PostgreSQL: en `copy`, existe `agent_memory_before_<marca>`; en `undo`, `agent_memory_undone_<marca>`.

- **Si existe, el intercambio se hizo:** acaba esa orden por el paso 9 y dice que se repita la nueva. `--undo` sigue y la deshace.
- **Si no, no se intercambió nada:** arranca lo que había, con la lista del primer intento, borra la `memory_restore_<marca>` **de ese intento** y su volcado, y empieza de nuevo, con la copia que sea. `--undo` termina ahí: nunca deshace una restauración anterior a la que se cortó.
- Un intento que falla no quita la vuelta atrás de la última restauración que acabó bien.

### La clave privada y el volcado

- Todo lo que se monta pasa por esa carpeta, con permisos 0700: el volcado, también si llegó sin cifrar, su manifiesto y las direcciones de las bases. Cada fichero va en 0444 y se monta **él solo**, no la carpeta: así lo lee el usuario 10001 de los contenedores, y nadie más del equipo. Es lo que ya se hace con los secretos (`scripts/memory-admin.py`).
- La clave se monta de solo lectura en un contenedor sin red, que en Linux y macOS se ejecuta con el usuario del dueño del fichero, sin cambiarle los permisos. Recibe la copia cifrada por la entrada estándar y devuelve el volcado por la salida. Una copia de `volume:` la lee antes el usuario 10001.
- La salida del descifrado se escribe directamente a un fichero, en binario: `Deployment.run` la leería como texto.
- La carpeta se borra **al final, también si algo falla**, y al empezar si quedó de un corte.
- La carpeta, `restore-<proyecto>/work`, está dentro del directorio de los secretos, que ya se rechaza si se sincroniza con la nube.

### Servidor nuevo

Con `--fresh`, la orden acepta que no haya volumen de datos. **No hace la instalación vacía completa:** construye, crea los secretos que falten y levanta solo PostgreSQL, sin migrar, crear cuentas ni arrancar servicios. Así ningún cliente encuentra un Kairos vacío, y repetir la orden tras un corte no la confunde. Restaura, cierra accesos, intercambia y arranca.

**Se niega si `agent_memory` ya tiene usuarios** y no es la de un intento suyo sin acabar. Como no hay con qué comparar, necesita `--accept-unknown`. La guía dice qué guardar aparte: `.env`, los secretos y la clave privada.

### Lo que no hace

No borra la base anterior, la deshecha ni ninguna copia. **Esas bases conservan sus textos:** un `erase-text` hecho después no las toca. La orden lo dice al acabar, junto a la orden para borrarlas, y la guía también. No toca el paquete rápido. No restaura una copia de una versión posterior al código.

## 5. Riesgos que quedan

- **Un documento muy largo** sigue ocupando el carril del worker, aunque ya no hace esperar a quien busca.
- **La misma memoria vuelta a crear con el mismo identificador** en el instante en que se borran los vectores de una que ya no tenía fila: el identificador es un UUID al azar, y no se protege.
- **Con `--keep-keys` y la base ilegible**, una clave revocada después de la copia vuelve a valer. La orden lo dice antes.
- **Una memoria extraída y borrada entera después de restaurar**, si las dos bases la extrajeron de textos distintos con el mismo número de versión, se borra también en la anterior al volver atrás. El texto de la persona se conserva.
- **Repetir muchos borrados** alarga la parada: cada uno recorre los textos de su proyecto. Medido con 40.000 memorias: 9 segundos en la 0.14.0 y menos de 2 desde la 0.14.1, que no compila sus consultas (un índice de los eventos ahorraría 0,3 más, y no compensa). La orden dice cuántos son antes de parar. También se vuelve a leer, ya parado, lo borrado en la base en uso. Se podría adelantar parte con Kairos en marcha.
- **Compactar el índice de una base muy grande** tarda más: con 40.000 memorias y 10.000 vectores borrados, unos 9 minutos por tabla, al ritmo de `autovacuum`. Las búsquedas tardaron lo mismo mientras tanto (mediana de 3,5 ms). `autovacuum` junta varios días de limpieza.
- **Restaurar una base grande** (`measure_restore.py`, 2 procesadores, equipo muy cargado): con 40.000 memorias, 284 s de carga, frente a 766 con la memoria que PostgreSQL da por defecto, y 432 de comparación. Con 100.000, 1.785 s con 256 MB y 1.086 con 1 GB, y 800 de comparación.
- **Una búsqueda de más de 1.500 caracteres** mientras se indexa un documento hace esperar a las demás, como en la 0.13.0.
- **Un proyecto borrado entero, con la auditoría podada y sin ninguna memoria en la actual ni lista `erased`**, no se reconoce. Hace falta una copia de más de un año, con el plazo por defecto.
- **En un servidor de un solo procesador** los dos turnos comparten el único que hay: la búsqueda tardará más que en las medidas, hechas con dos.

## 6. Revisión

Primera vuelta, 2026-12-28, antes de programar: 4 Critical, todos en la sección 4, y 15 Important. Este texto los recoge. Segunda vuelta, el mismo día: secciones 1 y 3 aprobadas; 1 Critical nuevo en `--undo` y 7 Important, recogidos también. Tercera vuelta: **aprobado**, sin ningún Critical; los 2 Important que quedaban están escritos. Revisión del código, 2026-12-29, por dos revisores independientes: 3 Critical en la primera vuelta y ninguno en la segunda, con 4 Important de seguridad. Todos están corregidos, cada uno con su prueba. Revisión de rendimiento, el mismo día, por otro: ningún Critical y 2 Important, las dos en la restauración de bases grandes (los índices y la lectura con el servicio parado), corregidas; de lo menor, lo que no se arregló está en la sección 5.

Lo que se quitó por innecesario: el bloqueo de sesión, el reintento de conexión, el fichero intermedio de la restauración, la copia extra al restaurar y el borrado de trabajos terminados.

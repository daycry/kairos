---
design: "2026-12-17-memory-learning"
titulo: "Memoria que mejora con el uso — uso, contexto con presupuesto, cola y archivado"
estado: borrador              # borrador | aprobado | obsoleto
creado: "2026-12-26"
actualizado: "2026-12-26"
spec: spec.md
evaluacion: evaluation.md
plan: improvement-plan.md
adr: pendiente                # se propone cuando el diseño esté aprobado
opcion_elegida: "R1 y C1, recomendadas; pendientes del usuario"
generacion:
  fuente: estimado            # sin medida de tokens
---

# Diseño — uso, contexto con presupuesto, cola y archivado

> **Spec:** [`spec.md`](spec.md) · **Plan:** [`improvement-plan.md`](improvement-plan.md) · **Tareas que dependen de esto:** T-03, T-04, T-11 y T-13 en Kairos; T-09 y T-15 en `kairos-mem`.

`mp/` es `server/memory_platform/`. Donde este documento y el contrato del plan no coincidan, **manda este**; las diferencias están juntas en [4.6](#46-qué-cambia-del-contrato-del-plan).

## 1. Contexto y restricciones

Kairos no sabe hoy qué memorias se usan. Hay que contarlo sin frenar la lectura, sin guardar quién ni qué texto, y sin que un borrado definitivo deje rastro. Sobre esa cuenta se apoya después una cola que propone archivar y revisar.

- Las migraciones solo añaden, y ningún módulo de esquema puede llevar un `DELETE`.
- El MCP sigue con 34 herramientas y ningún texto publicado cambia.
- `Store` tiene la superficie congelada: lo nuevo va en módulos nuevos y se activa con un atributo de instancia.
- Hoy hay un proceso de API y uno de worker. El diseño vale con varios.

**Invariantes**

1. Ninguna fila de uso o de la cola nombra una memoria que ya no vive y cuyo texto se borró con `erase-text`.
2. Contar no añade sentencias a una lectura ni la hace esperar a que se guarde la cuenta. Leer un corpus ya bloqueaba sus memorias: puede esperar a un lote (4.3).
3. Solo una credencial con `validate` cambia el archivado. Lo automático son cuentas y propuestas.
4. Ninguna respuesta distingue lo que no existe de lo que está en otro proyecto.

## 2. Opciones

### Recuento al leer

| | R1 — Acumular en memoria y volcar | R2 — Escribir una fila tras cada lectura |
|---|---|---|
| Complejidad | Media: topes, volcado y cierre | Baja |
| Riesgo | Una caída brusca pierde hasta 30 s de aperturas | Una conexión más por lectura, y el pool tiene 10 |
| Medido | Anotar: 1,6 µs | 8,2 ms por lectura (p95, 22) frente a 2,4 (p95, 4,2) |
| Coste relativo | M | S |
| Reversibilidad | Alta | Alta |

### Dónde vive la cola

| | C1 — Tabla propia | C2 — Calcularla al abrirla | C3 — Reutilizar `memory.jobs` |
|---|---|---|---|
| Complejidad | Media: tarea diaria | Baja | Media |
| Riesgo | Propuestas que envejecen un día | Segundos de espera cada vez que se abre. Incumple CA-09, que pide una entrada creada por el mantenimiento | Un worker anterior reclama la propuesta y la marca fallida |
| Coste relativo | M | S | M |
| Reversibilidad | Alta | Alta | Baja |

## 3. Criterios de decisión

1. Que el borrado definitivo sea demostrable.
2. Que leer cueste lo mismo que en la 0.10.0.
3. Que cumpla los criterios ya aprobados y, entre lo que cumpla, tenga menos piezas.

## 4. Decisión

**R1 y C1.** R2 no cumple el invariante 2. C2 incumple CA-09 y tarda segundos en un proyecto grande. C3 rompe la vuelta a la versión anterior.

### 4.1 Esquema

Dos módulos, `mp/usage_schema.py` (versión 22) y `mp/review_schema.py` (versión 23), detrás de la 21. Cada uno es un bloque `DO` que no hace nada si su versión y sus objetos ya están, como los anteriores, con `lock_timeout` de 5 s.

```sql
-- 22, uso
CREATE TABLE IF NOT EXISTS memory.item_usage(
    project_id text NOT NULL, item_id text NOT NULL, day date NOT NULL,
    injected integer NOT NULL DEFAULT 0, cited integer NOT NULL DEFAULT 0, opened integer NOT NULL DEFAULT 0,
    PRIMARY KEY(project_id, item_id, day),
    FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE,
    CHECK(injected >= 0 AND cited >= 0 AND opened >= 0));
CREATE INDEX IF NOT EXISTS item_usage_measured ON memory.item_usage(project_id, day) WHERE injected > 0 OR cited > 0;
CREATE TABLE IF NOT EXISTS memory.usage_batches(
    project_id text NOT NULL REFERENCES memory.projects(id) ON DELETE CASCADE,
    event_id uuid NOT NULL, received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project_id, event_id));

-- 23, cola y archivado
CREATE TABLE IF NOT EXISTS memory.review_queue(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id text NOT NULL, item_id text NOT NULL,
    kind text NOT NULL CHECK(kind ~ '^[a-z_]{1,40}$'),
    status text NOT NULL DEFAULT 'open' CHECK(status ~ '^[a-z_]{1,40}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), decided_at timestamptz, quiet_until timestamptz,
    FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE);
CREATE UNIQUE INDEX IF NOT EXISTS review_queue_item ON memory.review_queue(project_id, item_id) WHERE kind IN ('archive', 'review');
CREATE INDEX IF NOT EXISTS review_queue_page ON memory.review_queue(project_id, status, created_at, id);
CREATE TABLE IF NOT EXISTS memory.review_runs(
    project_id text PRIMARY KEY REFERENCES memory.projects(id) ON DELETE CASCADE,
    ran_at timestamptz NOT NULL, duration_ms integer, proposed integer,
    error_code text CHECK(error_code ~ '^[a-z_]{1,40}$'));
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS archived_at timestamptz;
CREATE INDEX IF NOT EXISTS memory_items_archived ON memory.memory_items(project_id, occurred_at DESC, id DESC) WHERE archived_at IS NOT NULL;
```

- **`ON DELETE CASCADE`**: la 0.10.0 borra filas de `memory_items` y `projects` en su sonda. Sin la cascada, eso fallaría al volver atrás.
- **Los `CHECK` fijan la forma, no la lista**, que una migración aditiva no podría ampliar. El código solo admite `archive` y `review`, y los estados `open`, `snoozed`, `accepted` y `rejected`.
- **El índice único es parcial** para que quepan las contradicciones de la entrega 4, que van por pares.
- **`item_usage_measured`** da `measured_since` en 0,2 ms con 679.000 filas. Encarece la subida unos 8 ms (4.9).

**Tamaño.** Unos 190 bytes por fila de uso, con sus índices. Un proyecto que usa 500 memorias distintas al día crece unos 35 MB al año.

**Clasificación para el borrado** (`COLUMNS`, en `mp/erasure_schema.py`). `event_id` es `NAME`. El resto de las columnas de texto y `uuid` de las cuatro tablas es `FIXED`: ids y códigos. Nada es `TEXT` ni `HASH`. `PROJECT_ONLY` gana `usage_batches`.

**Encaje con lo que ya existe**

| Pieza | Qué hay que hacer |
|---|---|
| `test_migrations_additive.py` | Añadir los dos módulos a `MIGRATION_SOURCES` y a `sections()` |
| `schema_history.py`, `test_erasure.py` | Congelar el esquema 21; leer la última versión en vez de escribir «21» |
| Retención | Las limpiezas son de `mp/usage.py`, no de `prune-tables` |
| Copia, restauración y vuelta a la 0.10.0 | Nada: la copia lee el catálogo, y la 0.10.0 ignora lo nuevo |

**Migrar con los servicios parados.** Todo el esquema va en una sola transacción que bloquea varias tablas, también los `CREATE INDEX IF NOT EXISTS` de siempre. Con escritores activos **puede acabar en un interbloqueo**: falla entera, no cambia nada y se puede repetir. Es así desde antes; para esta versión se piden los servicios parados.

- **Despliegue avanzado:** `deploy-memory.py --apply --stop-services-before-migrate`.
- **Paquete rápido:** su guía ya ejecuta `docker compose stop` antes de la copia, y `up -d` migra antes de arrancar la API. **Con Portainer** la guía no pide parar nada: hay que añadirlo en las notas de esta versión.

### 4.2 Contar al leer

**Qué cuenta como apertura.** Una credencial de clave o de OAuth que pide el texto completo de una memoria por su id:

| Lectura | ¿Cuenta? |
|---|---|
| `details` y `POST /v1/details`, con un `ref` `episodic:` que se devuelve | Sí |
| `get_observations` y `…/observations/get`, sin `include_state` y con contenido | Sí |
| Las mismas con `include_state` (así sincroniza `kairos-mem`) o sin contenido | No |
| Cualquiera con sesión del portal | No |
| Búsqueda, contexto, cronología, Mapa, corpus, listados, documentos y hechos | No |

Cuenta **una vez por credencial, memoria y día UTC**. La credencial es la familia de cuota (`limits.credential_of`): rotar una clave no vuelve a contar.

**Dónde se acumula.** `UsageCounter`, en `mp/usage.py`, uno por proceso, colgado de `store.usage` por `create_app`. Sin él (worker, `admin`, pruebas) no se cuenta. Se anota con la transacción de la lectura ya cerrada, y nunca lanza un error.

| Tope | Valor | Al llegar |
|---|---|---|
| Aperturas recordadas por **persona** (`actor.id`) y día, con todas sus credenciales | 2.000 | No cuenta más de esa persona ese día |
| Aperturas recordadas en el proceso | 50.000 | No cuenta nuevas hasta el día siguiente |
| Aperturas pendientes de guardar | 50.000 | Se pierden las nuevas |
| Cuenta de una fila | 1.000 por columna | Se queda en 1.000 |

Con todo lleno son 14,5 MB. Lo que no se cuenta por un tope sube `kairos_usage_dropped_total`.

**Volcado.** Cada 30 s, en el bucle que ya guarda la cuota (`save_counts`), y al parar. En lotes de 500, con una transacción por lote y `lock_timeout` de 1 s:

```sql
WITH incoming AS MATERIALIZED (SELECT * FROM unnest(%s::text[], %s::text[], %s::date[], %s::int[]) AS t(project_id, item_id, day, opened)),
alive AS MATERIALIZED (
    SELECT i.project_id, i.id FROM memory.memory_items i
    WHERE (i.project_id, i.id) IN (SELECT project_id, item_id FROM incoming) AND NOT i.deleted
    ORDER BY i.project_id, i.id FOR NO KEY UPDATE OF i SKIP LOCKED)
INSERT INTO memory.item_usage AS u(project_id, item_id, day, opened)
SELECT n.project_id, n.item_id, n.day, LEAST(n.opened, 1000)
FROM incoming n JOIN alive a ON a.project_id = n.project_id AND a.id = n.item_id ORDER BY 1, 2, 3
ON CONFLICT(project_id, item_id, day) DO UPDATE SET opened = LEAST(u.opened + EXCLUDED.opened, 1000)
RETURNING u.project_id, u.item_id, u.day
```

Una sola regla: **solo sale de la lista lo que vuelve en `RETURNING`**. Lo demás se reintenta en los volcados siguientes hasta que acaba el día después del suyo, y entonces se tira y se cuenta en la métrica. Si un lote falla, el volcado para ahí y sigue 30 s después.

**Qué se pierde.** Con una caída brusca, hasta 30 s de aperturas. Al parar, lo que la base no acepte en 5 s. En marcha, lo que pase de un tope o no se consiga guardar en un día. Tras reiniciar, una credencial puede contar otra vez la misma memoria.

**Varios procesos.** Las sumas se añaden. Una credencial repartida entre N procesos puede contar N veces: evitarlo exigiría guardar quién abrió qué.

**Limpieza**, una vez al día en el mismo bucle, en lotes de 1.000 con `SKIP LOCKED`: recibos de más de 90 días y uso de más de 400.

**Métricas:** aperturas perdidas, volcados fallidos (`kairos_usage_flush_failures_total`) y segundos desde el último completo (`kairos_usage_flush_age_seconds`).

### 4.3 Subida por lotes y borrado definitivo

**Subida**, una transacción con `lock_timeout` de 1 s:

1. Comprueba el permiso.
2. Inserta el recibo con `ON CONFLICT DO NOTHING`. Si ya estaba, responde `duplicate: true` con ceros. Dos envíos a la vez del mismo `event_id` se ordenan aquí.
3. Ejecuta la sentencia del volcado con las tres columnas y **`NOWAIT`** en vez de `SKIP LOCKED`: entra el lote entero o nada.

Con una fila ocupada responde 503 `store_busy` y `Retry-After: 1`. El servidor no reintenta: el cliente ya repite el mismo lote ante un 5xx, y no se cuenta dos veces.

**Orden de bloqueos.** Es el de `mp/erasure.py`, con el uso al final:

| Quién | Proyecto | Trabajos y colecciones | Memorias | Uso y cola |
|---|---|---|---|---|
| `erase-text` | `NO KEY UPDATE` | `UPDATE` | `UPDATE`, por id | borra |
| Subida | `KEY SHARE`, por la clave del recibo | — | `NO KEY UPDATE NOWAIT`, por id | inserta |
| Volcado | — | — | `NO KEY UPDATE SKIP LOCKED`, por id | inserta |
| Mantenimiento de la cola | — | — | `NO KEY UPDATE SKIP LOCKED`, por fecha | inserta, reabre o borra |
| Decidir, archivar o desarchivar | — | — | `NO KEY UPDATE`, una | escribe una |
| Alta o corrección de una memoria | `SHARE` | — | `UPDATE`, una o dos | — |
| Worker al cerrar un trabajo (ya es así) | — | `UPDATE` de su trabajo | `SHARE`, una | — |
| Leer un corpus (ya es así) | — | `UPDATE` de su colección | `SHARE`, por id | — |

**Por qué no hay interbloqueos.** La subida, el volcado y el mantenimiento nunca esperan a una memoria. Quien toca una fila de uso o de la cola ya tiene bloqueada su memoria, así que nadie más compite por ella. La limpieza diaria tampoco espera: salta lo ocupado.

**Por qué el bloqueo es exclusivo.** Con `FOR SHARE`, dos clientes que suben sin parar el mismo lote dejaron una corrección esperando **los 15 s de la prueba**. `erase-text` se rinde a los 10: alguien con permiso de lectura habría podido impedir un borrado. Con `FOR NO KEY UPDATE`, quien espera tiene turno, y un borrado con cuatro clientes atacando esperó 34 ms como mucho.

**Por qué una señal tardía no vuelve a crear la fila.** Todo lo que inserta bloquea antes la memoria con `NOT deleted`:

- **Llega antes que el borrado:** el borrado espera esa memoria y su `DELETE`, posterior, se lleva la fila.
- **Llega durante:** la memoria está bloqueada. El volcado y el mantenimiento la saltan; la subida responde 503.
- **Llega después:** `NOT deleted` es falso. PostgreSQL lo vuelve a comprobar al tomar el bloqueo.

La clave foránea no basta, porque `erase-text` no borra la fila de la memoria. Probado en los dos casos: sin el bloqueo, la fila de uso y la entrada de la cola reaparecen.

**Coste para un corpus.** Leerlo puede esperar a un lote que tenga sus memorias: 45 ms (p95, 81), y 1 s como mucho.

**Pasos nuevos en `erasure.py`**, después de bloquear las memorias. Entran en el ensayo, el recuento y el informe.

| Objetivo | `item_usage` y `review_queue` | `usage_batches` |
|---|---|---|
| Una memoria o una versión | Borra las de las memorias en `withdrawn` y las de cualquier otra **alcanzada que ya esté en `deleted`** | No la toca |
| `--whole-project` | Todas | Todas; el recuento no exige cero, porque puede llegar un recibo sin memorias |

La segunda mitad de la primera fila cubre un caso probado: retirar una memoria crea una versión nueva, y al borrar después la anterior `withdrawn` queda vacío. Una versión antigua de algo que sigue vivo conserva sus cuentas.

**Borrar con la 0.10.0.** Si se borra antes de actualizar, las tablas nacen vacías. Si se actualiza, se vuelve, se borra y se sube otra vez, quedan ids y números hasta subir. `admin migrate` termina siempre con `forget_erased`, **en otra transacción** y sin mirar la versión del esquema. Bloquea por id, como el borrado, las memorias en `deleted` con alguna versión borrada, y quita su uso y su cola. No vale mirar `erased_at`: lo extraído se borra sin esa marca. Tardó 1,6 s con 114.000 memorias.

Un límite: si la 0.10.0 borra algo extraído y su origen se vuelve a extraer antes de subir, la memoria nueva hereda esas cuentas. Son números, no texto. Retirar sin borrar conserva el uso, que volvería con la memoria.

### 4.4 Archivado y cola

**Archivar** pone `archived_at`. No cambia versión, hash, contenido ni relaciones.

| Lecturas | Con lo archivado |
|---|---|
| Búsqueda, contexto, cronología, Mapa, listados, sesiones, resumen, recuentos y corpus nuevos | Lo ocultan |
| `details`, `get_observations` por id y versiones | Lo enseñan, con `archived: true` y `state: "live"` |
| Corpus ya construido que la contiene | Pide reconstruirlo, como con lo retirado |
| `backfill` de embeddings | Lo incluye, para que vuelva igual |
| `history` | Enseña el texto que llegó, sin marca: es el registro de eventos, y también conserva lo retirado. |
| `subject` de `history`, `activity-log` y `jobs` (T-14) | Dice de qué trata la fila, con el título **de hoy** y `state: "archived"`. Lo retirado y lo borrado dan `state: "removed"`, sin título. Fuera de eso, `activity-log` y `jobs` dan solo identificadores |
| Extracción | No se extrae de algo archivado, ni al darlo de alta ni al reclamar el trabajo. **Lo ya extraído sigue visible**: es otra memoria |

Una versión nueva de algo archivado **sigue archivada**. El recibo del alta lo dice con `archived: true`.

**Decidir**

| Acción | Queda | Calla hasta |
|---|---|---|
| `snooze` | `snoozed` | 30 días, o lo pedido |
| `reject` | `rejected` | el doble del plazo |
| `accept` de `archive` | `accepted`, y archiva | mientras siga archivada |
| `accept` de `review` | `accepted` | el doble del plazo |
| Archivar a mano | `accepted`, si tenía propuesta | mientras siga archivada |
| Desarchivar | `rejected`; **si no tenía fila, la crea** | el doble del plazo |

- Se decide sobre `open` y `snoozed`. Lo ya resuelto de otra forma responde 409.
- **Al aceptar un `archive` se vuelve a comprobar** que la memoria no esté validada, sustituida ni citada en el plazo. Si no, 409 y no archiva. **Abrirla desde el día de la propuesta no cuenta**: la cola solo da títulos, y quien decide la lee antes. Para el mantenimiento sí es un uso, y al día siguiente puede quitar la propuesta.
- La lista solo enseña memorias vivas y sin archivar. Retirar una la quita al momento, y el siguiente mantenimiento borra su entrada.
- **Auditoría**, con autor e id de la memoria: `review.accepted`, `review.snoozed`, `review.rejected`, `memory.archived` y `memory.unarchived`. La cola no guarda quién.

**Mantenimiento.** Una tarea propia del worker, con su conexión: los trabajos no esperan. Recorre los proyectos de uno en uno y, por cada uno:

1. **Lo reclama** en `review_runs`: `ON CONFLICT … DO UPDATE … WHERE ran_at < now() - interval '1 day'`. Si no devuelve fila, otro worker ya lo hizo. Queda con `error_code = 'interrupted'` hasta que acaba.
2. **Ejecuta una sola sentencia**, con `statement_timeout` de 60 s. Lee la evidencia una vez, quita las propuestas que ya no se cumplen e inserta las más antiguas hasta completar 500. Bloquea las memorias al final, ya elegidas.
3. **Anota** duración, propuestas y error. `/metrics` lo lee de ahí, sin etiqueta de proyecto. Un fallo se repite al día siguiente.

Con 102.000 memorias tarda de 6 a 9 s; con 10.000, de 2 a 5.

**Qué propone.** Tiene que cumplirse todo, con `MEMORY_ARCHIVE_AFTER_DAYS` de plazo: 180 por defecto, de 90 a 365, y 0 lo apaga.

- **El proyecto se mide de verdad.** En `item_usage`, con `injected + cited > 0`: el primer día es anterior al plazo, hay 30 días distintos dentro de él y alguno en los últimos 30.
- **La memoria es antigua.** Lo son `occurred_at` y el evento que la trajo; en lo extraído, el de su origen. **Si la retención ya borró ese evento, no se propone**: no se sabe cuándo llegó.
- **No se ha citado ni abierto en el plazo.** Que se inyecte no es uso: lo decide el programa.
- **Para `archive`**, además, no está validada, ninguna memoria viva la cita como evidencia ni se extrajo de ella, y ella no sustituyó a otra. Lo validado va como `review`.
- **Hay menos de 500 abiertas**, contando todas las que se ven. El hueco de las que se quitan se llena al día siguiente.

### 4.5 Permisos y abuso

| Acción | Permiso | Sesión | Clave | OAuth |
|---|---|---|---|---|
| Subir uso | `read` | **403 siempre** | 403 sin él | 403 sin él |
| Leer el uso | `read` | 403 sin él | 403 sin él | 403 sin él |
| Ver la cola | `validate` **y** `read` | 403 si falta uno | 403 si falta uno | 403 si falta uno |
| Decidir, archivar y desarchivar | `validate` | 403 sin él, o sin CSRF | 403 sin él | 403 sin él |

- Sin credencial, 401. Un proyecto que no existe y uno sin acceso dan el mismo 404, como hoy.
- **El nivel `write` de OAuth incluye `validate`**: un agente conectado así puede archivar. Hay que decirlo en la guía. Ese nivel no lleva `read`, y la cola enseña títulos: por eso pide los dos.
- Las sesiones no suben uso porque no tienen cuota diaria.

**Sin oráculos.** `ignored` suma lo inexistente, lo ajeno, lo retirado, lo borrado y lo que cae fuera de fecha, sin decir cuáles. Cada id se busca por `(project_id, id)` en la clave primaria: lo ajeno y lo que no existe son el mismo fallo, también en tiempo. El 503 solo sale por memorias del propio proyecto. Uso, cola y archivado dan el mismo 404 en todos esos casos.

**Qué puede hacer alguien con `read`**

| Abuso | Qué lo limita | Qué queda |
|---|---|---|
| Inflar una memoria | 100 por envío, 1.000 por memoria y día | Que no se proponga archivarla. No cambia ningún resultado; la entrega 3 necesitará un techo |
| Hacer que otra parezca sin uso | Nada resta, y el tope es por persona: agotar el propio no afecta a los demás | Harían falta 25 personas en su tope para llenar el del proceso. También se puede leer sin parar un corpus que la contenga: su bloqueo hace que el volcado la salte |
| Fingir que un proyecto se mide | 30 días distintos, más de 180 días de antigüedad y actividad reciente | Un lote puede traer 30 días de golpe: con dos bien elegidos basta. Decide una persona y archivar es reversible |
| Llenar la tabla de uso | Solo memorias vivas y 32 días | 10.000 memorias × 32 días: 60 MB |
| Llenar los recibos | 9.000 escrituras por clave y día; se borran a los 90 | Unos 100 MB por clave en el peor caso (calculado) |
| Llenar la cola | No escribe en ella; 500 por proyecto | — |

### 4.6 Qué cambia del contrato del plan

| # | Plan | Queda | Por qué |
|---|---|---|---|
| 1 | Un `day` fuera de fecha da 422 | Cuenta en `ignored` | Un lote repetido tras la medianoche UTC haría que el cliente tirase 200 cuentas buenas |
| 2 | Sube cualquiera con `read` | Solo clave u OAuth | Las sesiones no tienen cuota diaria |
| 3 | — | 503 `store_busy` con `Retry-After` | Hay una memoria ocupada. El cliente repite |
| 4 | — | Un repetido devuelve `duplicate: true` y ceros | El recibo no guarda cuentas |
| 5 | `last_used_at` y `measured_since` sin tipo | Fechas, `2026-12-26` | Solo se guarda el día |
| 6 | `max_tokens` de 200 a 8.000 | De **800** a 8.000 | Lo fijo ocupa de 413 a 499 tokens; con 700 ya falta un grupo en el peor caso |
| 7 | `items` con `excerpt: ""` | `items: []` | Repetir cada memoria deja 5 en 800 tokens; así caben 15 |
| 8 | Ver la cola pide `validate` | `validate` y `read` | Enseña títulos |
| 9 | 409 si alguien decidió otra cosa | Igual, y también si la memoria se validó o usó | La propuesta ya no vale |
| 10 | `include_archived` en `/v1/notes` | `archived=only` en `/v1/notes`; `include_archived` en búsqueda y contexto | T-12 necesita la lista de lo archivado, no una mezcla |

### 4.7 Contrato exacto

Ningún modelo admite otros campos: 422. Las claves de `capabilities.features` y las versiones cruzadas quedan como en el plan.

```
POST /v1/projects/{project_id}/usage                                   clase `write`
  {event_id: uuid, items: [1..200 de {item_id: texto 1..200, day: fecha, injected|cited|opened: entero 0..100 = 0}]}
      422 si se repite (item_id, day) o si las tres cuentas son 0
  200 {event_id, accepted, ignored, duplicate: bool}                   accepted + ignored = nº de items, o 0 y 0 si es un repetido
      day de hoy − 30 a hoy + 1, en UTC; lo demás, a ignored

GET /v1/projects/{project_id}/usage?days=30                            1..180
  {project_id, days, measured_since: fecha|null, injected, cited, opened, items_used, rate: 0..1|null}
GET /v1/notes/{item_id}/usage?project_id=…
  {item_id, measured_since: fecha|null, injected, cited, opened, last_used_at: fecha|null}

POST /v1/context y herramienta `context`, con max_tokens: entero 800..8000, opcional
  {items: [], backends: {capa: {status, reason?}}, partial, context, warnings: [1], truncated,
   budget: {max_tokens, estimated_tokens, chars_per_token, split: {recent|validated|relevant: {items, tokens}}},
   degraded?, confidence?, abstained?, abstention?}

GET  /v1/projects/{project_id}/review?status=open&limit=50&cursor=…
  {items: [{id, kind, status, item_id, title, validation_status, reason: "unused", created_at, snoozed_until|null}],
   next_cursor|null, has_more, measured_since: fecha|null, archive_after_days: entero (0 = apagado)}
POST /v1/projects/{project_id}/review/{id}
  {action: accept|snooze|reject, snooze_days?: 1..365}                 snooze_days sin snooze: 422
  200 {id, kind, status, item_id, snoozed_until|null}                  repetir la misma decisión: 200
  409 {error: {code: "review_conflict"|"review_stale", message, status}, request_id}
POST /v1/notes/{item_id}/archive?project_id=…  ·  …/unarchive
  200 {item_id, archived, archived_at|null}
```

- El mismo `event_id` con otro cuerpo también es un repetido. Los recibos duran 90 días y las fechas valen 30: un lote viejo no cuenta dos veces.
- `measured_since` es el primer día guardado con algo inyectado o citado. Con `null` hay que decir «aún sin medir», aunque `opened` sea mayor que 0: eso lo cuenta Kairos solo.
- `items_used` y `last_used_at` miran lo citado o abierto. `rate` es citadas entre inyectadas, 1 como mucho.

**Regla de crecimiento del MCP, comprobada** con `compatible()` y las tres bases guardadas:

| Cambio | Resultado |
|---|---|
| `max_tokens` en `context`, con dos entradas en `contract_growth.json`: G2 en `inputSchema.properties.max_tokens` y G6 en `x-kairos-endpoint.args.max_tokens` | Sin violaciones (sin ellas, F2) |
| `archived` dentro de `states` de `get_observations` | Sin violaciones y sin entrada nueva |

`test_contract_additive.py` tiene escrita a mano la lista de lo que gana `context`: **T-04 tiene que tocarlo**. La descripción de la herramienta no cambia.

### 4.8 Contexto con `max_tokens`

**Tres grupos.** La búsqueda de hoy da lo relevante. Una transacción más, después de la búsqueda, da el resto.

| Grupo | De dónde sale | Cupo |
|---|---|---|
| Reciente | Las 20 memorias vivas más nuevas de cada proyecto, sin capturas técnicas | 20 % |
| Validado | Las 20 validadas más nuevas, mirando 2.000 memorias **en total**, repartidas entre los proyectos | 30 % |
| Relevante | Los resultados de la búsqueda, hasta `limit` | 50 % |

Los grupos respetan permisos, categorías, etiquetas y exclusiones. Una memoria sale una vez, con prioridad relevante, validado y reciente. Cada una es una línea, con el título cortado a 100 caracteres:

```
[episodic:mi-proyecto:6f1d…:3] Orden de bloqueos del borrado · 2026-12-20 · validated · ~120 tokens
[documental:mi-proyecto:guia:2] Guía de despliegue · documento · ~900 tokens
```

Un documento no tiene fecha ni estado: pone `documento`. Un hecho pone `hecho`, sin tamaño.

**Reparto**

1. Se resta lo que rodea al texto.
2. **Primero, una línea de cada grupo que no esté vacío.**
3. Cada grupo llena su cupo con líneas enteras. Lo que sobra pasa a relevante, validado y reciente.
4. Si aún sobra, se añaden extractos de hasta 300 caracteres en ese orden.

Se cortan primero los extractos y después las últimas líneas de cada grupo. Nunca media línea. Si algo queda fuera, `truncated: true`.

**Estimación.** `ceil(caracteres / CHARS_PER_TOKEN)`, sobre **la forma más larga en que se envía**: la del MCP, con su aviso y sangría de dos espacios. `/v1` manda lo mismo compacto, unos 360 caracteres menos, pero no puede distinguir quién llama: `kairos-mcp` pide por `/v1` y añade después el aviso y la sangría. Así ninguna puerta se pasa. El MCP repite además la respuesta como dato estructurado, que no se cuenta: el cliente usa una de las dos.

`CHARS_PER_TOKEN = 2`, en una sola constante de `mp/context_budget.py`; `kairos-mem` usa el mismo valor. **Lo calibró T-01** (2026-12-26) con el recuento real del proveedor: 4 se quedaba corto un 42 % en español. Con 2, las líneas de índice se quedan cortas un 8 % (español) y un 2 % (inglés). Falta medir las líneas propias de Kairos, con su referencia más larga. Con el divisor nuevo, el mínimo de `max_tokens` pasó de 400 a 800.

Con `max_chars`, además, `context` no pasa de esos caracteres. Sin `max_tokens` se ejecuta el código de hoy, sin tocar.

### 4.9 Lo medido

PostgreSQL 17 en un contenedor desechable, sin red ni volúmenes y con la configuración por defecto, en una máquina de 12 CPU con otros contenedores en marcha. Son funciones SQL: no incluyen Python, HTTP ni red. **Sirven para comparar, no como garantía.** «10» es un proyecto con 10.000 memorias vivas y «102», uno con 102.000, eventos, versiones, evidencias y 679.000 filas de uso.

| Prueba | Base | p50 | p95 | Máximo |
|---|---|---|---|---|
| Volcado de 10.000 memorias, filas nuevas | 10 | 1,10 s | 1,34 s | 1,35 s |
| El mismo, con borrados de 200 ms a la vez | 10 | 1,04 s | 1,32 s | 1,33 s |
| Subida de 200, un cliente | 102 | 23 ms | 39 ms | 71 ms |
| La misma, sin el índice `item_usage_measured` | 102 | 15 ms | 24 ms | 39 ms |
| Subida de 200, 8 clientes (2,5 % acaba en 503) | 102 | 39 ms | 73 ms | 413 ms |
| Espera de un borrado, con 4 clientes subiendo su mismo lote | 10 | 13 ms | 25 ms | 34 ms |
| Espera de un borrado, con el mantenimiento sin parar | 10 | 2 ms | 4 ms | 45 ms |

- **Mantenimiento con 880 borrados a la vez**, elegidos entre sus propias candidatas: ninguna entrada de una memoria borrada y ningún interbloqueo.
- **Mantenimiento con 102.000:** de 5,9 a 8,8 s en cinco pasadas. La mitad es leer la evidencia. La revisión midió de 1,9 a 3,6 s la consulta sola, que PostgreSQL reparte entre procesos; al escribir en la misma sentencia no puede.
- **Contexto de 1.600 tokens** (800 con el divisor 4 del primer cálculo), con títulos de 56 caracteres: 15 memorias, frente a 4 con texto. Con 800 salen 4, con los tres grupos.
- El borrado era una **imitación** con los mismos bloqueos y el mismo orden, no `erase-text`.
- **Sin medir:** la API completa y `context` de extremo a extremo (T-10), varios procesos de API y más de 102.000 memorias.

### 4.10 Papelera (T-13)

Ver lo que una persona retiró y recuperarlo como versión nueva. **No hace falta ninguna tabla**: el texto sigue en `item_versions`, porque retirar crea una versión nueva encima y no borra la anterior. Aquí N es la versión que tiene el texto y N+1, la retirada.

**Qué es «retirado» hoy**

| Caso | Cómo queda en la base | En la papelera |
|---|---|---|
| Retirada desde el portal, `/v1`, MCP u olvidada en `kairos-mem` | `deleted`, `event_type = 'delete'`, versión N+1, casi siempre con un título y sin contenido | **Sí.** Vuelve la versión N |
| Extraída que cayó con su origen | `deleted`, con su texto y otro `event_type` | No aparece sola: vuelve con el origen |
| Extraída que cayó porque se corrigió el origen | Igual, pero enlazada a una versión anterior a la N | No. Puede repetir lo que se corrigió |
| Extraída que alguien retiró por sí misma | Como la primera fila, con `parent_item_id` | Sí, si su origen vive y conserva lo que ella leyó |
| Sustituida por otra | `superseded_by` | No. Se ve desde la que la sustituyó |
| Documento | `documents.deleted` | No. Se vuelve a publicar desde su fuente |
| Borrada con `erase-text` | `payload.erased` en las versiones alcanzadas | **Nunca** |

Una memoria está en la papelera si cumple el predicado del índice. **Si la N está borrada, no se ofrece una más antigua**: nadie pidió volver a ella. Una retirada que llegó como versión 1 no tiene nada debajo: ni se lista ni se recupera.

**Esquema 24**, en `mp/trash_schema.py`, detrás de la 23. Un índice y dos correcciones de filas:

```sql
CREATE INDEX IF NOT EXISTS memory_items_trash ON memory.memory_items(project_id, occurred_at DESC, id DESC)
    WHERE deleted AND event_type = 'delete' AND superseded_by IS NULL AND version > 1 AND NOT payload ? 'erased';

-- 1. Extraídas que volvieron a extraerse después de que alguien las retirara
UPDATE memory.memory_items i SET event_type = v.body->>'event_type' FROM memory.item_versions v
    WHERE i.parent_item_id IS NOT NULL AND i.event_type = 'delete' AND v.project_id = i.project_id AND v.item_id = i.id AND v.version = i.version
      AND i.event_type <> v.body->>'event_type';
-- 2. Retiradas cuya versión N se borró antes de la 0.12.0
UPDATE memory.memory_items i SET payload = i.payload || '{"erased": true}' FROM memory.item_versions v
    WHERE i.deleted AND i.event_type = 'delete' AND i.superseded_by IS NULL AND i.version > 1 AND NOT i.payload ? 'erased'
      AND v.project_id = i.project_id AND v.item_id = i.id AND v.version = i.version - 1 AND v.body->'payload' ? 'erased';
```

- **Por qué la 1.** `_materialize_extract` conserva el `event_type` de la fila que sustituye. Una extraída retirada por alguien y extraída otra vez queda viva y con `delete`: al retirar su origen entraría sola en la papelera y no volvería con él. Se añade `event_type = EXCLUDED.event_type` a esa sentencia y la migración corrige las que ya estén así.
- **Por qué la 2.** Desde esta versión, borrar la N marca también la N+1. Con lo anterior ya marcado, **en el índice no queda nada borrado**: las páginas salen siempre llenas y el cursor nunca lleva el id de algo borrado.
- Las dos se ejecutan **en cada `admin migrate`**, fuera de la guarda de versión, porque una vuelta a la 0.11.0 puede dejar filas nuevas así. Repetidas, no cambian nada.

Descartadas: una tabla de papelera, que habría que limpiar en cada borrado y nacería vacía para lo ya retirado; y leer la auditoría, que se borra al año.

**La lista se lee en dos pasos.** Primero, `limit + 1` filas del índice en un `WITH … AS MATERIALIZED`; después, su versión N y lo extraído por clave, con `LATERAL … OFFSET 0`. En una sola consulta con `JOIN`, PostgreSQL recorre `item_versions` entera **aunque exista el índice**: 1 s con 51.000 retiradas. El cursor sale de la última fila leída. El portal añade páginas con «Cargar más», no en bucle.

**Contrato**

```
GET /v1/projects/{project_id}/trash?limit=50&cursor=…                  limit 1..100 · clase `read`
  {items: [{item_id, version, title, validation_status, withdrawn_at, extracted_from|null,
            source: "live"|"gone"|null, extracted: "returns"|"stays_out"|null}],
   next_cursor|null, has_more}
POST /v1/projects/{project_id}/trash/{item_id}/restore                 clase `write`
  {version: entero, extract: bool = false}                             version: la de la retirada, que da la lista
  200 {item_id, version, event_id, extracted: "restored"|"requested"|"disabled"|"stays_out"|null, archived: bool}
  403 capture_disabled, o falta `validate`  ·  404 not_found  ·  409 trash_conflict | trash_source_changed
  422 sensitive_source_requires_review  ·  503, repetible: espera agotada o interbloqueo
```

- `title` y `validation_status` son los de la versión N. No se manda el texto: para leerlo, se recupera.
- `withdrawn_at` es la fecha que declaró quien la retiró.
- `source` es `live` si el origen no está retirado **ni sustituido**, como lo mira la extracción.
- La lista no pasa el filtro de secretos: `returns` puede acabar en `stays_out` al recuperar.
- `capabilities.features` gana `trash: true`. El MCP no cambia.

**Permisos**

| Acción | Permiso (sesión, clave y OAuth) | Sin él |
|---|---|---|
| Ver | `write` **y** `read` | 403 |
| Recuperar | `write`; además `validate` si la versión N, o lo extraído que vuelve, estaba validado | 403 |

- Se pide `read` para ver, como en la cola: el nivel `write` de OAuth no lo lleva y la lista enseña títulos.
- **Un solo 404, con el mismo mensaje**, para lo que no existe, lo de otro proyecto, lo que no está en la papelera, lo que no tiene versión N y lo borrado con `erase-text`. **Se decide antes que cualquier 409.** No se usa `Erased`, cuyo mensaje dice que un administrador lo borró.
- El permiso se comprueba otra vez después de esperar los bloqueos, como en la ingesta.
- **Quien puede recuperar puede devolver a la vista lo que retiró otra persona.** Queda en auditoría con su autor. Es la razón de lo que dice el apartado de privacidad.

**Recuperar**, en una transacción:

1. Bloqueo consultivo `item:<proyecto>:<id>`, proyecto en `FOR SHARE`, permisos otra vez.
2. **El trabajo `embed` de lo extraído, en `FOR UPDATE`.** Va antes que las memorias porque el worker bloquea así: primero su trabajo y después la memoria.
3. Si es extraída, su origen en `FOR SHARE`. Después la memoria en `FOR UPDATE` y lo extraído de ella.
4. **¿Existe?** Si no está, está borrada o no es de la papelera, 404. **¿Ya se hizo?** Si la versión `version + 1` lleva `restored_from`, responde lo mismo que entonces. Si está en la papelera con otra `version`, 409.
5. Pasa el texto de la N por el filtro de secretos **de hoy**. **Si cambia algo, 422 siempre.** Una copia limpia engañaría: la N conserva el original, y borrar la N se llevaría la copia.
6. Respeta la política: con la captura desactivada, `capture_disabled`; una captura completa solo vuelve si el proyecto la admite.
7. Escribe la versión N+2 con el tipo, la fecha, la sesión y el contenido de la N, su evento, el trabajo `embed` (salvo en capturas técnicas) y la auditoría `memory.restored`. `validated_by` es quien recupera. De `capture` se conservan `mode` y `hook_event`, sin `fingerprint`, que era de otro envío.

No se reutiliza `ingest_event`, que rechaza cualquier evento sobre algo retirado: esa regla sigue. Sus piezas comunes se sacan a funciones de módulo; `Store` no cambia.

- **Repetir no duplica** porque lo decide la clave primaria de `item_versions`. El primer prototipo usaba un id de evento calculado, y cualquiera con `write` podía ocuparlo antes e impedir la recuperación para siempre. La respuesta se rehace con el cuerpo de esa versión y no con el evento, que `prune-tables` puede haber borrado.
- **`restored_from: N`** va en el cuerpo del evento y de la versión, con `restored_extracted`, lo que se respondió. Los escribe solo el servidor: el modelo de entrada no los admite. Sirve al borrado y a la ficha («recuperada de la versión N»).
- `supersedes` se conserva, pero no se vuelve a aplicar. `provenance` también: sin él, el borrado dejaría de tratarla como extraída.

**Lo extraído.** Kairos hace **como mucho una** memoria de cada origen, con un id calculado. Mientras el origen vive, está enlazada a su versión actual. Por eso cayó con la retirada si cumple `parent_version = N`, `parent_hash` igual al de N y `event_type <> 'delete'`. Vuelve sin versión nueva, con `deleted = false` y el enlace a N+2, si además **ninguna versión suya está borrada y el filtro de hoy no le cambia nada**.

- **Su vector.** Se encola **siempre** (con los embeddings activos), con el `ON CONFLICT … pending` de `BACKFILL_ENQUEUE`. Hace falta: si se retiró el origen con ese trabajo en cola, quedó `failed/superseded` y nadie lo repetiría. Que haya una fila en `memory.embeddings` no basta: puede estar sin fragmentos o ser de otro modelo. Un vector bueno sigue sirviendo mientras el trabajo espera.
- **Ya sustituida.** Una extraída que otra memoria sustituyó no se veía antes de la retirada: se responde `null` y no se toca.
- **Su fecha.** Vuelve sin evento propio, así que `updated_at` de `get_observations` toma además la fecha del evento que recuperó su origen (`r.version <= parent_version` en `CHILD_DATES`; con `=` retrocedería al validar el origen). `kairos-mem` no usa esa fecha.
- Vale también para **lo retirado antes de la 0.12.0**: no depende de ninguna marca nueva. Va más allá de lo que pedía el criterio.
- **Volver a extraer.** `stays_out` quiere decir que hubo una extraída, o que la N la pidió, y que no vuelve. Entonces `extract: true` crea el evento con `generate: true`. Si vuelve, `extract` no hace nada.
- **`null`, sin ofrecer nada:** no la hubo ni se pidió, alguna versión suya está borrada, o no vuelve y ella o el origen están archivados. En esos casos `extract` tampoco pide la extracción.
- Una extraída que alguien retiró por sí misma exige que su origen viva y que `keeps_extracted`, la regla de T-90, se cumpla entre la versión que leyó y la actual. Si no, 409 `trash_source_changed`.

**Carrera con `erase-text`: gana el borrado.** El borrado toma el proyecto en `NO KEY UPDATE` y recuperar en `SHARE`: nunca están los dos dentro.

- **Recuperar entra primero:** el borrado espera, vuelve a calcular su plan y se lleva también la versión N+2 y lo extraído.
- **El borrado entra primero:** recuperar espera, ve la versión borrada y responde 404. Si la espera pasa de 2 s sobre una fila, el vigilante de `erase-text` cancela la sentencia: 503 `store_timeout`, y el 404 llega al repetir.
- **Para qué es el `SHARE` del proyecto.** Que no quede texto lo aseguran ya los bloqueos de las filas y el plan que el borrado rehace al tenerlas. El proyecto evita que se crucen dos órdenes de bloqueo (el borrado, por identificador; recuperar, el origen antes que la extraída), es decir, un interbloqueo, y fija la política. Lo vigila una prueba: con el proyecto tomado como lo toma el borrado, recuperar no retiene ninguna memoria ni trabajo.
- **El `version` de la papelera es el de la retirada.** `erase-text --memory ID --version` con él solo borra el aviso: el ensayo y el resultado lo dicen (`warning`, `text_left`). Para borrar algo de la papelera, `--memory` sin `--version`.

**`erasure.py` tiene que cambiar.** `--memory` ya alcanza todas las versiones. Con `--version` o `--event` hay que seguir dos enlaces más en `_with_same_text`, antes de su salida temprana y hasta que no crezca:

| Enlace | Por qué |
|---|---|
| `restored_from`, en los dos sentidos | La copia N+2 se quedaba con el texto en 29 de 30 pruebas |
| De la N a su retirada N+1, no al revés | La retirada puede llevar texto: el portal mandaba el título de la memoria, y `/v1` admite cualquiera |

- Con esto, borrar la N de algo retirado marca también la memoria, que sale de la papelera.
- `_KEPT` conserva `restored_from`, para no perder la cadena si se borra una de las copias.
- El portal manda desde ahora un título fijo, «Retirada en el portal», como ya hace `kairos-mem`.

**Interbloqueo con un corpus.** Leer una colección bloquea sus memorias por id; recuperar, el origen antes que la extraída. Si coinciden, PostgreSQL corta a uno, que recibe un 503 y puede repetir. No se invierte el orden: es el de la ingesta y el de la extracción.

**Efecto en lo demás**

| Pieza | Qué pasa al recuperar |
|---|---|
| Búsqueda | Por texto, al confirmar. Por vectores, cuando acabe `embed`; lo extraído, al momento |
| Uso | Sus cuentas no se borraron al retirar: vuelven con ella |
| Archivado | `archived_at` se conserva: si estaba archivada, vuelve archivada y el recibo lo dice |
| Cola | Empieza de cero. No se propone archivarla hasta que pase el plazo desde el evento nuevo |
| Colecciones | Como con cualquier versión nueva, hay que reconstruirlas para que entre |
| `kairos-mem` 1.9 a 1.11 | Recibe `live` con una versión mayor. Actualiza versión y validación, pero **la sigue ocultando** en ese equipo hasta T-16, porque su marca `remote_deleted` no se quita. No la borra ni la duplica |
| Un olvido de `kairos-mem` que aún no había subido | Lleva la versión vieja: 409. Espera y se ve en `rejections`. No retira lo recuperado |
| Volver a la 0.11.0 | Lo recuperado es una versión normal y sigue visible. El índice sobra y no molesta. **Allí hay que borrar con `--memory`**: su `--version` no sigue la copia ni la retirada, aunque las nombra en `not_included` |

Lo de `kairos-mem` está leído en su código, no ejecutado. T-16 debe probarlo.

**Desvíos aceptados al construirlo**

- El cuerpo de la versión recuperada lleva además `restored_archived`: repetir responde lo que se respondió, aunque después se desarchive.
- «La cola empieza de cero» se cumple borrando su fila al recuperar (`review.forget_proposals`).
- El 503 del vigilante de `erase-text`, de arriba.
- Repetir solo exige `write`, no `validate`: no escribe nada.
- `ended_at` de la sesión no retrocede al recuperar un `session_end` antiguo.

**Límites**

- Quien solo tiene `write` y repite una recuperación recibe el recibo entero.
- El filtro de secretos pasa con los bloqueos ya tomados: un texto largo alarga lo que esperan los demás.
- Una extracción pendiente que venía de una versión anterior (la N es, por ejemplo, una validación y no la pidió) se da por `null`: no se ofrece volver a extraer.
- Un `erase-text --version` de la 0.11.0 o anterior puede dejar el título en la retirada; `docs/operations-upgrade(.es).md` dice cómo encontrarlo y borrarlo.

**Privacidad y plazo.** La papelera no guarda nada que no se guarde ya. Lo retirado **se conserva sin plazo**, y ese es el comportamiento documentado de Retirar. La pantalla de retirar, `docs/manual(.es).md` y `docs/operations-erase(.es).md` dicen lo mismo:

- Retirar quita la memoria de las listas y de las búsquedas. No borra su texto.
- Quien puede leer el proyecto sigue viendo sus versiones en el historial de cambios.
- Quien puede escribir en él puede recuperarla.
- Para borrar el texto de forma definitiva, un administrador usa `erase-text`.

**Pantalla**, para T-13 y T-12. Una sección «Papelera» por proyecto, visible con `write` y `read`. Cada fila lleva título, fecha de la retirada, estado y, si procede, «extraída».

| Momento | Texto |
|---|---|
| Al retirar una memoria | «Deja de salir en las listas y en las búsquedas, pero su texto no se borra. Quien lee este proyecto lo sigue viendo en el historial, y quien escribe puede recuperarla desde la papelera. Para borrarlo de forma definitiva, pídelo a un administrador (`erase-text`).» |
| Cabecera | «Lo retirado se guarda sin plazo. Un administrador puede borrarlo para siempre con `erase-text`.» |
| Vacía | «No hay memorias retiradas.» |
| Confirmar | «Vuelve como versión nueva, con el texto que tenía al retirarla.» Más «Vuelve también lo que Kairos extrajo de ella.» o la casilla «Volver a extraer» |
| Hecho | «Memoria recuperada.» con enlace a la ficha. Si procede: «Estaba archivada y sigue archivada.» o «Lo que Kairos extrajo de ella no ha vuelto.» |
| Falta `validate` | «Estaba validada, o lo está algo que se extrajo de ella. Para recuperarla necesitas permiso para validar.» |
| Captura desactivada | «Este proyecto tiene la captura desactivada. Actívala para recuperar memorias.» |
| 409 `trash_conflict` | «Ha cambiado mientras la mirabas.» y recarga la lista |
| 409 `trash_source_changed` | Con `source: "gone"`, «La memoria de la que se extrajo no está. Si sigue en la papelera, recupérala antes.»; si no, «La memoria de la que se extrajo ha cambiado desde entonces, así que esta ya no puede volver.» |
| 422 | «El filtro de secretos encuentra en ella algo que hoy no se guardaría, así que no puede volver. Guarda en una memoria nueva lo que necesites, sin ese dato, y pide a un administrador que borre esta de forma definitiva.» |
| 503 | «Kairos está ocupado. Inténtalo otra vez.» Repetir no crea otra copia |
| 404 | «Ya no está en la papelera.» No dice por qué. La lista se relee: si ya no hay acceso al proyecto, se vacía y lo dice |

**Lo medido** (2026-12-26). PostgreSQL 17 en un contenedor desechable sin red, con 4 CPU y 3 GB. Un proyecto de 100.000 memorias con 1,2 KB de texto cada una; en la consulta final, 10.000 son extraídas. Tiempos de la consulta desde Python, sin HTTP. Entre filas de tandas distintas, la máquina varía: comparar solo dentro de cada tanda.

| Lista | p50 | p95 | Máximo |
|---|---|---|---|
| Una consulta con `JOIN`, sin índice, 51.000 retiradas | 1.026 ms | 1.621 ms | 2.107 ms |
| La misma, **con índice** | 1.049 ms | 1.463 ms | 1.550 ms |
| **La elegida**, 900 retiradas, sin índice | 326 ms | 601 ms | 829 ms |
| **La elegida**, 900 retiradas, con índice | 3 ms | 8 ms | 11 ms |
| **La elegida**, 50.000 retiradas, sin índice | 247 ms | 392 ms | 463 ms |
| **La elegida**, 50.000 retiradas, con índice | 4 ms | 14 ms | 29 ms |
| Revisión de rendimiento: sin índice frente a con él | 104–117 ms frente a 8–12 ms | — | — |
| La misma, con la base recién restaurada | 811 ms frente a 32 ms | — | — |

- **Migración:** crear el índice, de 0,2 a 0,4 s. Corregir 1.000 `event_type`, 0,5 s; marcar 5.000 borradas, 1,4 s. Repetida sin nada que cambiar, de 0,2 a 0,6 s cada una.
- **Carrera**, con `erase-text` y la ingesta reales más los cambios de este capítulo, y una recuperación prototipo: 100 rondas (los dos órdenes, forzados, con `--memory` y con `--version`), siempre con una extraída y **con el título en la N+1**. Ninguna tabla conservó el texto.
- **Cadena de dos recuperaciones:** borrar la versión 1, la 3 o la 5 alcanza las cinco.
- **`event_type`:** con la corrección, y también con una fila antigua migrada, la extraída no entra sola en la papelera y vuelve con su origen.
- **Vector en cola:** el trabajo quedó `failed/superseded` al retirar, `pending` al recuperar y con su vector al acabar. **Con el worker cerrando ese trabajo a la vez**, 20 interbloqueos de 20 si no se bloquea antes, y ninguno si se bloquea.
- **Corpus a la vez**, con el cruce forzado: interbloqueo solo si el id de la extraída es el menor. PostgreSQL cortó la lectura del corpus las 5 veces, y recuperar terminó. La API responde 503 a ese error.
- **Repetir:** 25 rondas de 8 recuperaciones a la vez dieron el mismo recibo y una sola versión nueva. Con los eventos ya podados, la respuesta es la misma.
- **Sin medir:** la ruta completa por HTTP, la recuperación con escritores a la vez en el mismo proyecto y el tiempo del filtro sobre textos muy largos.

## 5. Impacto en módulos y ficheros

| Módulo / fichero | Cambio | Nuevo / modificado |
|---|---|---|
| `server/memory_platform/usage.py`, `server/memory_platform/usage_schema.py` | Contador, volcado, subida, lecturas, limpieza, `forget_erased` y versión 22 | Nuevo (T-03) |
| `server/memory_platform/agent_store.py`, `server/memory_platform/retrieval.py` | Una llamada al contador tras leer | Modificado (T-03) |
| `server/memory_platform/store_auth.py` | Migraciones, `forget_erased` en otra transacción y capacidades | Modificado (T-03, T-11) |
| `server/memory_platform/erasure.py`, `server/memory_platform/erasure_schema.py` | Pasos y clasificación | Modificado (T-03, T-11) |
| `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py`, `server/memory_platform/observability.py` | Rutas, modelos, clases, volcado y métricas | Modificado (T-03, T-04, T-11) |
| `server/memory_platform/context_budget.py` | Grupos, reparto y estimación | Nuevo (T-04) |
| `server/memory_platform/review.py`, `server/memory_platform/review_schema.py` | Cola, archivado, mantenimiento y versión 23 | Nuevo (T-11) |
| `server/memory_platform/worker.py` | Tarea diaria aparte del bucle de trabajos | Modificado (T-11) |
| `server/memory_platform/store_ingest.py`, `server/memory_platform/store_jobs.py` | No extraer de lo archivado; `archived` en el recibo | Modificado (T-11; faltan en su lista) |
| `server/memory_platform/tests/test_migrations_additive.py`, `server/memory_platform/tests/test_contract_additive.py` | Módulos nuevos; lo que gana `context` | Modificado (T-03 y T-11; T-04. Faltan en sus listas) |
| `server/memory_platform/trash.py`, `server/memory_platform/trash_schema.py` | Lista, recuperación y versión 24 | Nuevo (T-13) |
| `server/memory_platform/erasure.py` | `_with_same_text` sigue `restored_from` y la retirada N+1; `_KEPT` conserva la marca | Modificado (T-13) |
| `server/memory_platform/store_ingest.py` | Funciones comunes con la recuperación; `event_type` en `_materialize_extract` | Modificado (T-13) |
| `server/memory_platform/admin.py`, `server/memory_platform/store_jobs.py` | `BACKFILL_ENQUEUE` pasa a `store_jobs.py`, para usarlo desde los dos sitios | Modificado (T-13; faltan en su lista) |
| `server/memory_platform/routes_overview.py`, `web/src/memory-card.ts` | «Recuperada de la versión N», el aviso y el título fijo al retirar | Modificado (T-13; faltan en su lista) |

Las tareas condicionadas siguen siendo posibles: T-08 usa `/v1/notes` como está, T-13 es la versión 24 (4.10), T-14 no comparte tablas y T-16 se apoya en `state`, que no cambia.

## 6. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Alguien suaviza el bloqueo o inserta sin pasar por él | Media | Alto | Pruebas de T-03 y T-11: carrera con el borrado a medias y borrado con subidas continuas. Una prueba busca otros `INSERT` a esas tablas |
| Muchos 503 si varios equipos suben lo mismo a la vez | Media | Bajo | El cliente repite. T-10 cuenta cuántos hay |
| Casi nada se cita y todo parece sin uso | Alta | Medio | Las aperturas cuentan y decide una persona. T-01 mide la señal antes de T-11 |
| El mantenimiento no cabe en 60 s con muchas más memorias | Baja | Medio | Falla sin tocar nada y se ve en `/metrics`. Entonces, leer la evidencia en una consulta aparte |
| **Papelera.** Borrar una versión deja su copia recuperada, o su título en la retirada | Alta sin el cambio | Alto | Los dos enlaces de `_with_same_text` (4.10). Prueba en `test_erasure.py` con `--version`, `--event`, el título en la N+1 y dos recuperaciones seguidas |
| **Papelera.** Recuperar encola el vector de lo extraído y se cruza con el worker | Alta sin el orden | Medio | El trabajo se bloquea antes que las memorias. Prueba con el worker cerrando ese trabajo |
| **Papelera.** Alguien recupera lo que otra persona retiró por privacidad | Media | Alto | Se avisa al retirar, queda en auditoría y la guía manda a `erase-text` |
| **Papelera.** La lista vuelve a escribirse con un `JOIN` directo y recorre todas las versiones | Media | Medio | Una prueba mira el plan: sin recorridos completos de `item_versions` |
| **Papelera.** Una regla nueva de la ingesta no llega a la recuperación | Media | Alto | Funciones compartidas y una prueba que pasa los mismos casos por las dos: permisos, filtro, política y capturas |

## 7. Preguntas abiertas

- **Para el usuario.** `items: []` va más allá de P-23, que solo quitaba el extracto. Quien coordina lo ha confirmado; falta su visto bueno al aprobar el diseño.
- **Medición fingida.** Las 30 fechas distintas caben en un solo lote, porque se admiten 30 días atrás. Si preocupa, basta pedir además algún día en cada tramo de 30 del plazo: obliga a subir durante meses, pero un proyecto parado un mes entero dejaría de recibir propuestas hasta que ese hueco salga del plazo.
- **Para quien coordina.** El plan y `tasks.md` no se han tocado: faltan los diez cambios de 4.6 en el primero y los ficheros señalados en el apartado 5 en el segundo.
- **Papelera, resuelto.** Quien coordina ha adoptado las tres recomendaciones: lo retirado no caduca, la ven quienes tienen `write` y `read`, y los documentos no entran.
- **`tasks.md`, para quien coordina.** A «Archivos» de T-13 le faltan `mp/routes_overview.py`, `mp/store_jobs.py`, `mp/admin.py`, `mp/tests/test_erasure.py` y `web/src/memory-card.ts`. El rol que escribe este diseño no puede tocar ese fichero.
- **Resuelto por T-01.** `CHARS_PER_TOKEN` es 2 y el mínimo de `max_tokens`, 800.

## Hallazgos de las dos revisiones

| Hallazgo | Resolución |
|---|---|
| S-I1 · Dos lotes valían como 180 días de medición | Cobertura con `item_usage` (4.4); queda el límite de 4.5 |
| S-I2 · Una persona agotaba el tope de todos | Tope por persona (4.2) |
| S-M1 · Retirar y borrar la versión anterior dejaba uso y cola | Paso ampliado y `forget_erased` por versiones (4.3) |
| S-M2 · Interbloqueo al migrar con escritores | Servicios parados y `forget_erased` aparte (4.1, 4.3) |
| S-M3, R-M6 · Volcados que fallan | Una regla: solo sale lo guardado (4.2) |
| S-M4, S-M5 · Propuestas ocultas y desarchivar sin fila | Solo cuentan las visibles; se crea la fila (4.4) |
| S-M6, S-M7, S-M8 · Auditoría, extracción y evento ausente | 4.4 y 4.5 |
| R-I1, R-I3 · Mantenimiento que no avanzaba ni se veía | Una sentencia por proyecto y día, y `review_runs` (4.4) |
| R-I2 · Con 400–600 tokens faltaban grupos | Primero, una línea por grupo (4.8) |
| R-M1 a R-M4 · Forma enviada, calibrado, validadas y documentos | 4.8 |
| R-M5 · Lista de lo archivado | Índice parcial (4.1) |

### Papelera (4.10)

0 Critical, 7 Important y 11 Minor entre las dos revisiones.

| Hallazgo | Resolución |
|---|---|
| Una extraída vuelta a extraer sigue marcada `delete` | `event_type` en `_materialize_extract` y corrección en la migración 24 |
| La retirada N+1 puede llevar texto | Borrar la N la alcanza; título fijo en el portal |
| Lo extraído volvía sin pasar el filtro de hoy | Lo pasa; si cambia algo, `stays_out` |
| Recuperar una copia limpia engañaba | 422 siempre que el filtro cambie algo |
| El aviso al retirar era incompleto | Mismo texto en la pantalla, el manual y la guía |
| Lo extraído podía volver sin vector para siempre | Se encola, con el trabajo bloqueado antes que las memorias |
| 409 antes que 404; «origen vivo» sin definir; extraer lo que tiene algo borrado o archivado | Orden, definición y `null` en 4.10 |
| `capture`, retirada como versión 1, recibo podado, `restored_from` tras borrar | 4.10 |
| La lista leía 200 filas y el cursor podía llevar el id de algo borrado | `limit + 1`; en el índice no queda nada borrado |
| Vuelta a la 0.11.0 e interbloqueo con un corpus | Borrar allí con `--memory`; 503 repetible |

**Se aplica solo en parte:** no volver a materializar una extraída con alguna versión borrada. La papelera ni lo ofrece ni lo pide, pero la extracción normal sigue igual. Si no, borrar una versión antigua impediría para siempre renovar una extraída que sigue viva, y que siga viva es lo que comprueba `test_what_was_extracted_from_a_later_version_stays`.

## Changelog

| Fecha | Cambio |
|---|---|
| 2026-12-26 | Diseño creado (`borrador`), con prototipo medido |
| 2026-12-26 | Corregido tras las revisiones de seguridad y de rendimiento: 0 Critical, 5 Important y 14 Minor |
| 2026-12-26 | Capítulo 4.10, papelera (T-13), con prototipo medido |
| 2026-12-26 | 4.10 corregido tras las dos revisiones: 0 Critical, 7 Important y 11 Minor. Comprobado otra vez con prototipo |

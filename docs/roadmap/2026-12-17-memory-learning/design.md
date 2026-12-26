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
opcion_elegida: "R1 y C1, recomendadas; pendientes de las dos revisiones y del usuario"
generacion:
  fuente: estimado            # sin medida de tokens
---

# Diseño — uso, contexto con presupuesto, cola y archivado

> **Spec:** [`spec.md`](spec.md) · **Plan:** [`improvement-plan.md`](improvement-plan.md) · **Tareas que dependen de esto:** T-03, T-04 y T-11 en Kairos; T-09 y T-15 en `kairos-mem`.

`mp/` es `server/memory_platform/`. Donde este documento y el contrato del plan no coincidan, **manda este**; las diferencias están juntas en [4.6](#46-qué-cambia-del-contrato-del-plan).

## 1. Contexto y restricciones

Kairos no sabe hoy qué memorias se usan. Hay que contarlo sin frenar la lectura, sin guardar quién ni qué texto, y sin que un borrado definitivo deje rastro. Sobre esa cuenta se apoya después una cola que propone archivar y revisar.

- Las migraciones solo añaden. `mp/tests/test_migrations_additive.py` rechaza además cualquier `DELETE` en un módulo de esquema.
- El MCP sigue con 34 herramientas y ningún texto publicado cambia.
- `Store` tiene la superficie congelada (`store_surface.json`): lo nuevo va en módulos nuevos y se activa con un atributo de instancia.
- El despliegue tiene hoy un solo proceso de API y uno de worker. El diseño tiene que valer con varios.

**Invariantes**

1. Una fila de uso o de la cola nunca nombra una memoria cuya versión actual se borró con `erase-text`.
2. Contar no añade ninguna sentencia a una lectura, ni la hace esperar a que se guarde la cuenta. Hay una excepción heredada: leer un corpus ya toma `FOR SHARE` sobre sus memorias, así que puede esperar a un lote del volcado o de una subida (4.3).
3. Solo una persona con `validate` cambia el archivado. Lo automático son cuentas y propuestas.
4. Ninguna respuesta distingue lo que no existe de lo que está en otro proyecto.

## 2. Opciones

### Recuento al leer

| | R1 — Acumular en memoria y volcar | R2 — Escribir una fila después de cada lectura |
|---|---|---|
| Cómo | La lectura anota en un diccionario del proceso. Cada 30 s, un hilo lo vuelca por lotes | La lectura responde y deja una escritura pendiente en otro hilo |
| Complejidad | Media: topes, volcado y cierre | Baja |
| Riesgo | Una caída brusca pierde hasta 30 s de aperturas | Cada lectura gasta una conexión más, y el pool tiene 10. Una memoria muy leída pone en fila a sus lectores |
| Medido | Anotar: 1,6 µs | 8,2 ms por lectura (p95, 22 ms) frente a 2,4 ms (p95, 4,2 ms), con 8 clientes |
| Coste relativo | M | S |
| Reversibilidad | Alta: es un módulo y dos llamadas | Alta |

### Dónde vive la cola

| | C1 — Tabla propia | C2 — Calcularla al abrirla | C3 — Reutilizar `memory.jobs` |
|---|---|---|---|
| Cómo | El worker escribe propuestas; una persona las resuelve | `GET /review` busca candidatas en el momento y solo se guardan las decisiones | Una propuesta es un trabajo con otro destino |
| Complejidad | Media: tarea periódica | Baja | Media |
| Riesgo | Propuestas que envejecen | Cada apertura recorre el proyecto. No cumple CA-09, que pide una entrada creada por el mantenimiento, y no sirve para contradicciones | Un worker anterior la reclama y la marca fallida; `erase-text` conserva los trabajos en vez de borrarlos |
| Coste relativo | M | S | M |
| Reversibilidad | Alta: la tabla se queda sin usar | Alta | Baja: mezcla decisiones humanas con la cola técnica |

## 3. Criterios de decisión

1. Que el borrado definitivo sea demostrable.
2. Que leer cueste lo mismo que en la 0.10.0.
3. Que cumpla los criterios ya aprobados.
4. Entre lo que cumpla, lo que menos piezas tenga.

## 4. Decisión

**R1 y C1.** R2 no cumple el invariante 2: mete una transacción por lectura en un pool de 10. C2 es más sencilla, pero incumple CA-09 y habría que rehacerla en la entrega 4. C3 rompe la vuelta a la versión anterior.

### 4.1 Esquema

**Versión 22, uso** (`mp/usage_schema.py`), detrás de la 21:

```sql
SET LOCAL lock_timeout = '5s';
DO $itemusage$
BEGIN
    IF EXISTS (SELECT 1 FROM memory.schema_versions WHERE version = 22)
       AND to_regclass('memory.item_usage') IS NOT NULL
       AND to_regclass('memory.usage_batches_received') IS NOT NULL THEN
        RETURN;
    END IF;
    CREATE TABLE IF NOT EXISTS memory.item_usage(
        project_id text NOT NULL, item_id text NOT NULL, day date NOT NULL,
        injected integer NOT NULL DEFAULT 0, cited integer NOT NULL DEFAULT 0, opened integer NOT NULL DEFAULT 0,
        PRIMARY KEY(project_id, item_id, day),
        FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE,
        CHECK(injected >= 0 AND cited >= 0 AND opened >= 0));
    CREATE TABLE IF NOT EXISTS memory.usage_batches(
        project_id text NOT NULL REFERENCES memory.projects(id) ON DELETE CASCADE,
        event_id uuid NOT NULL,
        accepted smallint NOT NULL DEFAULT 0, ignored smallint NOT NULL DEFAULT 0,
        received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(project_id, event_id));
    CREATE INDEX IF NOT EXISTS usage_batches_received ON memory.usage_batches(project_id, received_at);
    INSERT INTO memory.schema_versions(version) VALUES (22) ON CONFLICT (version) DO NOTHING;
END
$itemusage$;
```

**Versión 23, cola y archivado** (`mp/review_schema.py`), detrás de la 22, con la misma guarda (versión 23, tabla, índices y columna):

```sql
CREATE TABLE IF NOT EXISTS memory.review_queue(
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id text NOT NULL, item_id text NOT NULL,
    kind text NOT NULL CHECK(kind ~ '^[a-z_]{1,40}$'),
    reason text NOT NULL CHECK(reason ~ '^[a-z_]{1,40}$'),
    status text NOT NULL DEFAULT 'open' CHECK(status ~ '^[a-z_]{1,40}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), decided_at timestamptz, quiet_until timestamptz,
    FOREIGN KEY(project_id, item_id) REFERENCES memory.memory_items(project_id, id) ON DELETE CASCADE);
CREATE UNIQUE INDEX IF NOT EXISTS review_queue_item ON memory.review_queue(project_id, item_id) WHERE kind IN ('archive', 'review');
CREATE INDEX IF NOT EXISTS review_queue_page ON memory.review_queue(project_id, status, created_at, id);
ALTER TABLE memory.memory_items ADD COLUMN IF NOT EXISTS archived_at timestamptz;  -- la última: toma ACCESS EXCLUSIVE
```

Por qué es así:

- **La clave foránea lleva `ON DELETE CASCADE`.** La 0.10.0 borra filas de `memory_items` y de `projects` en su prueba de integración y en la sonda. Sin la cascada, esas órdenes fallarían al volver atrás.
- **`event_id` es `uuid` y no texto**: no admite una frase.
- **Los `CHECK` de la cola fijan la forma, no la lista.** Una lista cerrada no se puede ampliar sin quitar la restricción. La lista la comprueba el código: `kind` es `archive` o `review`; `reason`, `unused`; `status`, `open`, `snoozed`, `accepted` o `rejected`.
- **El índice único es parcial** para que las contradicciones de la entrega 4, que van por pares, quepan después.
- **La cola no guarda quién decide.** Eso lo dice la auditoría.
- **No hay índice por día.** Sumar 30 días de un proyecto con 90.000 filas pasa de 73 a 48 ms con él: no compensa escribirlo.

**Qué bloquea migrar.** Las claves foráneas toman `SHARE ROW EXCLUSIVE` en `memory_items` y `projects`: las escrituras esperan y las lecturas no. La columna de la 23 toma `ACCESS EXCLUSIVE` un instante, como la 21. Las tablas nacen vacías: en el prototipo, 30 ms en total para la 22.

**Tamaño.** 90.000 filas de uso ocupan 16 MB, unos 180 bytes cada una con su índice. Un proyecto en el que se usan 500 memorias distintas al día crece unos 33 MB al año.

**Clasificación para el borrado** (`COLUMNS`, en `mp/erasure_schema.py`). `uuid` no está entre los tipos inofensivos, así que también se clasifica:

| Tabla | `FIXED` | `NAME` |
|---|---|---|
| `item_usage` | `project_id`, `item_id` | — |
| `usage_batches` | `project_id` | `event_id` |
| `review_queue` | `id`, `project_id`, `item_id`, `kind`, `reason`, `status` | — |

Ninguna es `TEXT` ni `HASH`. `PROJECT_ONLY` gana `'usage_batches': ('event_id',)`, porque solo `--whole-project` toca esa tabla.

**Encaje con lo que ya existe**

| Pieza | Qué hay que hacer |
|---|---|
| `test_migrations_additive.py` | Añadir los dos módulos a `MIGRATION_SOURCES` y a `sections()`. Si no, sus sentencias no se comprueban |
| `schema_history.py` | Guardar congelado el esquema 21, para migrar desde él con datos |
| `test_erasure.py` | Tiene escrito que la última versión es la 21; pasa a leer la más alta |
| Retención | Las dos limpiezas son de `mp/usage.py`, no de `prune-tables` (ver 4.2) |
| Copia y restauración | Nada: `pg_dump` y el recuento por tabla leen el catálogo |
| Volver a la 0.10.0 | Ignora las tablas y la columna. No hay que deshacer nada |

### 4.2 Contar al leer

**Qué cuenta como apertura.** Una credencial de clave o de OAuth que pide el texto completo de una memoria por su id:

| Lectura | ¿Cuenta? |
|---|---|
| `details` y `POST /v1/details`, con un `ref` `episodic:` que se devuelve | Sí |
| `get_observations` y `…/observations/get`, sin `include_state` y con contenido | Sí |
| Las mismas con `include_state` (la sincronización de `kairos-mem` siempre lo envía) o con `include_content=false` | No |
| Cualquiera con sesión del portal | No |
| `search`, `context`, `timeline`, `observation_search`, `observation_context`, Mapa, corpus y listados | No: enseñan, no abren |
| Documentos y hechos sueltos | No: no son memorias |

Cuenta **una vez por credencial, memoria y día UTC**. La credencial es la familia de cuota (`limits.credential_of`): rotar una clave no vuelve a contar.

**Dónde se acumula.** `UsageCounter`, en `mp/usage.py`, uno por proceso. `create_app` lo cuelga de `store.usage`; sin él (worker, `admin`, pruebas) no se cuenta nada. Se anota al final de la lectura, con la transacción ya cerrada, y nunca lanza un error.

| Tope | Valor | Al llegar |
|---|---|---|
| Aperturas recordadas por credencial y día | 2.000 | No cuenta más de esa credencial ese día |
| Aperturas recordadas en total | 50.000 | No cuenta nuevas hasta el día siguiente; sube `kairos_usage_dropped_total` |
| Memoria del proceso | 14,5 MB medidos con las dos listas llenas | — |
| Cuenta de una fila (memoria y día) | 1.000 por columna | Se queda en 1.000 |

**Cuándo se vuelca.** Cada 30 s, en el bucle que ya guarda la cuota (`save_counts`, en `mp/app.py`), y al parar, con 5 s como mucho. En lotes de 500, una transacción por lote y `lock_timeout` de 1 s, para que un bloqueo largo de la tabla de uso no retenga memorias:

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

Lo que no vuelve en `RETURNING` estaba bloqueado o ya no vive: se prueba en el volcado siguiente y después se tira. Si falla la base de datos, el lote entero se conserva.

**Qué se pierde.** Con una caída brusca, hasta 30 s de aperturas, más lo que tarde el volcado en curso. Con una parada ordenada, nada, salvo que la base no responda. Tras reiniciar, una credencial puede contar otra vez la misma memoria ese día.

**Varios procesos.** Cada uno vuelca lo suyo y las sumas se añaden. Una credencial repartida entre N procesos puede contar N veces. No se corrige: haría falta guardar quién abrió qué.

**Limpieza.** El mismo bucle, una vez al día y por lotes de 1.000:

- Recibos de más de 90 días, **menos el más antiguo de cada proyecto**. Su fecha es `measured_since`: no hace falta otra tabla.
- Filas de uso de más de 400 días. La lectura más larga pide 180, y el plazo de archivo no pasa de 365.

### 4.3 Subida por lotes y borrado definitivo

**Subida**, una transacción con `lock_timeout` de 1 s:

1. Comprueba el permiso.
2. `INSERT` del recibo con `ON CONFLICT DO NOTHING`. Si ya estaba, lee sus cuentas y responde `duplicate: true`. Dos envíos a la vez del mismo `event_id` se ordenan aquí.
3. La sentencia del volcado, con las tres columnas y **`NOWAIT`** en vez de `SKIP LOCKED`: o entra todo el lote o no entra nada.
4. Escribe `accepted` e `ignored` en el recibo.

Si una fila está ocupada, la transacción se deshace, devuelve la conexión y se repite a los 0,1 y 0,3 s. A la tercera, 503 `store_busy` con `Retry-After: 1`: el cliente repite el mismo lote y no se cuenta dos veces.

**Orden de bloqueos.** Es el de `mp/erasure.py`, con el uso al final:

| Quién | Proyecto | Trabajos y colecciones | Memorias | Uso y cola |
|---|---|---|---|---|
| `erase-text` | `NO KEY UPDATE` | `UPDATE` | `UPDATE`, por id | `DELETE` |
| Subida | `KEY SHARE`, por la clave del recibo | — | `NO KEY UPDATE NOWAIT`, por id | inserta por id y día |
| Volcado | — | — | `NO KEY UPDATE SKIP LOCKED`, por id | inserta por id y día |
| Alta o corrección de una memoria | `SHARE` | — | `UPDATE`, una o dos | — |
| Decidir o archivar | — | — | `NO KEY UPDATE`, una | `UPDATE`, una |
| Mantenimiento de la cola | — | — | `NO KEY UPDATE SKIP LOCKED`, por id | inserta, reabre o borra |
| Leer un corpus (ya es así hoy) | — | — | `SHARE`, por id | — |

**Por qué no hay interbloqueos.** Hace falta que dos se esperen a la vez. La subida, el volcado y el mantenimiento no esperan nunca a una memoria. Quien llega a una fila de uso o de la cola ya tiene bloqueada su memoria, así que nadie más compite por ella. `KEY SHARE` y `NO KEY UPDATE` son compatibles, luego la subida tampoco espera al proyecto. Las limpiezas solo tocan filas que nadie escribe: uso de más de 400 días, recibos de más de 90 y memorias ya borradas.

**El mantenimiento necesita el mismo bloqueo que el volcado.** Con el `KEY SHARE` de la clave foránea no basta: esperaría a que el borrado confirmase y después insertaría la entrada de una memoria borrada. Primero bloquea las memorias que va a proponer, reabrir o quitar, con `NOT deleted`, y luego toca la cola.

**Por qué el bloqueo es exclusivo.** La primera versión usaba `FOR SHARE`, y el prototipo la descartó. Dos clientes que suben sin parar el mismo lote encadenan bloqueos compartidos: una corrección esperó **15 s, todo lo que duró la prueba**. `erase-text` se rinde a los 10, así que **alguien con permiso de lectura habría podido impedir un borrado**. Con `FOR NO KEY UPDATE`, quien espera tiene turno: con cuatro clientes atacando, el borrado esperó 13 ms (p95, 25; máximo, 34).

**Leer un corpus.** Su `FOR SHARE` choca con el bloqueo exclusivo. En el prototipo, un lote retiene sus memorias 45 ms (p95, 81). Si la tabla de uso está bloqueada, 1 s como mucho.

**Por qué una señal tardía no vuelve a crear la fila.** Los dos únicos sitios que insertan uso pasan por `alive`:

- **Llega antes que el borrado.** El borrado espera esa memoria y su `DELETE`, que es una sentencia posterior, ve la fila y se la lleva.
- **Llega durante el borrado.** La memoria está bloqueada: el volcado la salta y la subida se repite.
- **Llega después.** `NOT i.deleted` ya es falso. PostgreSQL vuelve a evaluar la condición al tomar el bloqueo, también si la sentencia empezó antes de que el borrado confirmase.

La clave foránea sola no basta, porque `erase-text` no borra la fila de la memoria. Se comprobó: sin el bloqueo, la fila reaparece. `FOR KEY SHARE` tampoco sirve: deja pasar una retirada en curso.

**Pasos nuevos en `erasure.py`**

| Objetivo | `item_usage` y `review_queue` | `usage_batches` |
|---|---|---|
| Una memoria | Borra las filas con `item_id = ANY(withdrawn)`: la pedida y lo que Kairos extrajo de ella, si se borra su versión actual | No la toca: no nombra memorias |
| Una versión antigua | Se quedan: la memoria sigue viva con otro texto | No la toca |
| `--whole-project` | Borra todas las del proyecto | Borra todas; la medición empieza de cero |

Van **después** del bloqueo de las memorias y entran en el ensayo, en el recuento final y en el informe, como los demás. Con `--whole-project`, un recibo puede confirmarse entre el paso y el recuento, si su lote no trae ninguna memoria del proyecto. Por eso el recuento de `usage_batches` no exige cero: el recibo solo lleva un UUID y dos números.

**Borrar con la 0.10.0.** Esa versión no conoce las tablas nuevas:

| Caso | Qué pasa |
|---|---|
| Se borró con la 0.10.0 y luego se actualiza | No hay nada que limpiar: las tablas nacen vacías |
| Se actualiza, se vuelve a la 0.10.0, se borra y se sube otra vez | Quedan ids, días y números hasta subir. `admin migrate` termina siempre con `forget_erased`, que los borra |

`forget_erased` está en `mp/usage.py`, no en el esquema, y corre **fuera de la guarda de versión**, en cada `migrate`. Su condición es `i.deleted AND i.payload->'erased' = 'true'`. **No vale mirar solo `erased_at`**: lo extraído de una memoria se borra sin esa marca. Sobre 23.000 memorias tarda 44 ms. La versión 23 añade ahí la cola.

Un límite: si la 0.10.0 borra algo extraído y su origen se vuelve a extraer antes de subir, la memoria nueva hereda las cuentas de la anterior. Son números, no texto.

Retirar una memoria sin borrarla no toca su uso ni su cola: dejan de verse y volverían con ella. T-13 lo aprovecha sin cambiar nada.

### 4.4 Archivado y cola

**Archivar** pone `archived_at`. No cambia versión, hash, contenido ni relaciones, y no crea evento. La auditoría guarda `memory.archived` o `memory.unarchived`, con quién y el id.

| Lecturas | Con lo archivado |
|---|---|
| Búsqueda, contexto, cronología, Mapa, listados, sesiones, resumen, recuentos, corpus nuevos y candidatas de vectores | Lo ocultan |
| `details`, `get_observations` por id y versiones | Lo enseñan, con `archived: true` y `state: "live"` |
| Corpus ya construido que la contiene | Pide reconstruirlo, igual que si se hubiera retirado |
| `backfill` de embeddings | Lo incluye, para que vuelva igual al desarchivar |

Los índices parciales de `memory_items` siguen sirviendo: el filtro se añade sobre ellos. Una versión nueva de algo archivado **sigue archivada**, porque desarchivar exige una persona con `validate`; el recibo del alta lo dice con `archived: true`.

**Estados de una propuesta**

| Desde | Acción | Queda | Calla hasta |
|---|---|---|---|
| `open`, `snoozed` | `snooze` | `snoozed` | 30 días, o lo pedido |
| `open`, `snoozed` | `reject` | `rejected` | el doble del plazo |
| `open`, `snoozed` | `accept` de `archive` | `accepted`, y archiva | no vuelve mientras esté archivada |
| `open`, `snoozed` | `accept` de `review` | `accepted` | el doble del plazo |
| cualquiera | desarchivar | `rejected` | el doble del plazo; si no, se propondría otra vez al día siguiente |
| cerrada y pasado su plazo | el mantenimiento, si aún se cumple | `open` | — |

La lista solo enseña propuestas de memorias vivas y sin archivar. Aceptar algo ya retirado responde 404.

**Mantenimiento.** Una vez al día, en el worker, en lotes de 500 memorias. Hace **un lote entre dos trabajos**, con `statement_timeout` de 1 s: ningún trabajo espera más que eso. Cada lote toma `pg_try_advisory_xact_lock`; si otro worker lo tiene, se salta. No guarda por dónde iba: al reiniciar repite, y repetir no crea nada. Buscar candidatas en un lote de 500 tardó 109 ms, con 10.000 memorias **sin evidencias**: el coste de leerlas está sin medir.

Se propone cuando se cumple todo:

- El proyecto ha enviado algún lote en los últimos 30 días y mide desde hace más de `MEMORY_ARCHIVE_AFTER_DAYS`: 180 por defecto, de 30 a 365, y 0 lo apaga.
- La memoria es anterior a ese plazo. Cuenta la fecha **más reciente** entre `occurred_at` y la de su último evento: sin eso, algo antiguo importado ayer se propondría hoy.
- No se ha citado ni abierto en ese plazo. **Que se inyecte no es uso**: lo decide el programa, no el agente.
- Para `archive`, no está validada, ninguna otra la cita como evidencia, se extrajo de ella ni fue sustituida por ella. Lo validado va como `review`.
- Hay menos de 500 abiertas en el proyecto. Primero, las más antiguas.

Una propuesta abierta que deja de cumplirlo, porque alguien la usó, se borra en la pasada siguiente.

### 4.5 Permisos y abuso

| Acción | Permiso | Sesión | Clave | OAuth |
|---|---|---|---|---|
| Subir uso | `read` | **403 siempre** | 403 sin él | 403 sin él |
| Leer el uso del proyecto o de una memoria | `read` | 403 sin él | 403 sin él | 403 sin él |
| Ver la cola | `validate` **y** `read` | 403 si falta uno | 403 si falta uno | 403 si falta uno |
| Decidir, archivar y desarchivar | `validate` | 403 sin él, o sin CSRF | 403 sin él | 403 sin él |
| Proponer | nadie: solo el worker | — | — | — |

- Sin credencial, 401. Un proyecto que no existe y uno al que no se tiene acceso dan el mismo 404, como hoy (`_require`).
- **La cola pide también `read`.** Un permiso de OAuth de nivel `write` lleva `validate` sin `read`, y la cola enseña títulos.
- **Subir uso no admite sesión.** Las sesiones no tienen cuota diaria, y el portal nunca sube uso.
- El administrador general ve y decide en todos los proyectos con su sesión, como hoy.

**Sin oráculos**

| Dónde | Por qué no se distingue |
|---|---|
| `ignored` | Suma lo inexistente, lo de otro proyecto, lo retirado, lo borrado y lo que cae fuera de fecha. No dice cuáles |
| Tiempo de la subida | Cada id se busca por `(project_id, id)` en la clave primaria. Lo de otro proyecto y lo que no existe son el mismo fallo de búsqueda: esa fila no se llega a leer |
| 503 por fila ocupada | Solo puede deberse a memorias del propio proyecto |
| Uso de una memoria | El mismo 404 para inexistente, ajena, retirada o borrada, no el «borrada» de otras rutas |
| Cola y archivado | Se busca por proyecto e id: 404 igual |

Sí se nota si un id del **propio** proyecto está vivo. Quien tiene `read` ya puede verlo.

**Qué puede hacer alguien con `read`**

| Abuso | Qué lo limita | Qué queda |
|---|---|---|
| Inflar una memoria | 100 por envío y 1.000 por memoria y día | Que no se proponga archivarla. En estas entregas no cambia ningún resultado. La entrega 3 tendrá que ponerle un techo |
| Hacer que otra parezca sin uso | No se puede: nada resta | — |
| Llenar la tabla de uso | Solo crea filas de memorias vivas y en 32 días | 10.000 memorias × 32 días: 58 MB. Seguir así 400 días serían unos 720 MB |
| Llenar los recibos | 9.000 escrituras por clave y día, y se borran a los 90 | Unas 810.000 filas por clave en el peor caso; tamaño sin medir |
| Llenar la cola | No escribe en ella. 500 por proyecto | Puede iniciar la medición de un proyecto que nadie mide. A los 180 días habría propuestas, y decide una persona |
| Frenar a otros | No espera a nadie, y el bloqueo exclusivo respeta el turno | Una escritura de ese proyecto espera decenas de milisegundos |
| Agotar el contador del proceso | 2.000 por credencial | Con 25 credenciales, las aperturas de ese día dejan de contarse. Se ve en la métrica |

### 4.6 Qué cambia del contrato del plan

| # | Plan | Queda | Por qué |
|---|---|---|---|
| 1 | Un `day` fuera de fecha da 422 | Cuenta en `ignored` | Un lote repetido tras la medianoche UTC daría 422 y el cliente tiraría 200 cuentas buenas |
| 2 | Sube cualquiera con `read` | Solo clave u OAuth | Las sesiones no tienen cuota diaria |
| 3 | — | 503 `store_busy` con `Retry-After` | Sale del `NOWAIT`. El cliente ya repite ante un 5xx |
| 4 | — | Un repetido devuelve las cuentas del primero | El recibo ya las tiene |
| 5 | `last_used_at` sin tipo | Una fecha, `2026-12-26` | Solo se guarda el día |
| 6 | `max_tokens` de 200 a 8.000 | De **400** a 8.000 | Lo que rodea al texto ocupa unos 620 caracteres. Con 200 tokens cabe una memoria |
| 7 | `items` con `excerpt: ""` | `items: []` | Repetir cada memoria deja 5 en 800 tokens; sin repetir caben 17 (calculado con títulos de unos 55 caracteres y sin extractos). Va más allá de P-23, que solo quitaba el extracto |
| 8 | Ver la cola pide `validate` | `validate` y `read` | Enseña títulos |
| 9 | 409 si alguien decidió otra cosa | Igual, con `expected_status` opcional y `review_conflict` | Decidir sobre algo ya pospuesto es legítimo desde la lista de pospuestas |
| 10 | `include_archived` en `/v1/notes` | `archived=only` en `/v1/notes`; `include_archived` en búsqueda y contexto | T-12 necesita la lista de lo archivado, no una mezcla |

### 4.7 Contrato exacto

Ningún modelo admite otros campos: 422. Las claves de `capabilities.features`, los límites que no están arriba y la tabla de versiones cruzadas quedan como en el plan.

**Subir** — `POST /v1/projects/{project_id}/usage`, clase `write`

```
Petición  {event_id: uuid, items: [1..200]}
  item    {item_id: texto 1..200, day: fecha, injected|cited|opened: entero 0..100 = 0}
          422 si se repite (item_id, day) o si las tres cuentas son 0
200       {event_id, accepted, ignored, duplicate: bool}      accepted + ignored = nº de items
Fecha     de hoy − 30 a hoy + 1, en UTC; fuera de ahí, a ignored
```

El mismo `event_id` con otro cuerpo también es un repetido: no se guarda ningún resumen para compararlo. Los recibos duran 90 días y las fechas valen 30, así que un lote muy viejo no se puede contar dos veces.

**Leer** — permiso `read`

```
GET /v1/projects/{project_id}/usage?days=30     (1..180)
  {project_id, days, measured_since: instante|null, injected, cited, opened, items_used, rate: 0..1|null}
GET /v1/notes/{item_id}/usage?project_id=…
  {item_id, measured_since: instante|null, injected, cited, opened, last_used_at: fecha|null}
```

- `measured_since` es la primera subida del proyecto. Con `null` hay que decir «aún sin medir», aunque `opened` sea mayor que 0: esas las cuenta Kairos solo.
- `items_used` y `last_used_at` miran lo citado o abierto. `rate` es citadas entre inyectadas, 1 como mucho.
- Las cuentas de una memoria suman lo guardado: 400 días como mucho.

**Contexto** — `max_tokens`: entero de 400 a 8.000, opcional, en `/v1/context` y en la herramienta `context`

```
{items: [], backends: {capa: {status, reason?}}, partial, context, warnings: [1], truncated,
 budget: {max_tokens, estimated_tokens, chars_per_token,
          split: {recent|validated|relevant: {items, tokens}}},
 degraded?, confidence?, abstained?, abstention?}
```

**Cola y archivado**

```
GET  /v1/projects/{project_id}/review?status=open&limit=50&cursor=…
  {items: [{id, kind, status, item_id, title, validation_status, reason, created_at, snoozed_until|null}],
   next_cursor|null, has_more, measured_since|null}
POST /v1/projects/{project_id}/review/{id}
  {action: accept|snooze|reject, snooze_days?: 1..365, expected_status?: open|snoozed = open}
  200 {id, kind, status, item_id, snoozed_until|null}
  409 {error: {code: "review_conflict", message, status}, request_id}
POST /v1/notes/{item_id}/archive?project_id=…   ·   …/unarchive
  200 {item_id, archived, archived_at|null}
```

- Repetir la misma decisión da 200. Si la propuesta ya no está en `expected_status` y la decisión es otra, 409 con el estado actual. `snooze_days` sin `snooze` da 422.
- `measured_since` va en la lista para que, vacía, diga cuándo puede llegar la primera propuesta.

**Regla de crecimiento del MCP, comprobada** con `compatible()` y las tres bases guardadas:

| Cambio | Resultado |
|---|---|
| `max_tokens` en `context`, sin registrar | Rechazado: F2 |
| Con dos entradas en `contract_growth.json`: G2 en `inputSchema.properties.max_tokens` y G6 en `x-kairos-endpoint.args.max_tokens` | Sin violaciones |
| `archived` dentro de `states` de `get_observations` | Sin violaciones y sin entrada nueva: G4 ya cubre `states` |
| Una herramienta nueva | Rechazado: G1 |

`test_contract_additive.py` tiene además escrita a mano la lista de lo que gana `context`: **T-04 tiene que tocar ese fichero**, que no está en su lista. La descripción publicada de la herramienta no cambia.

### 4.8 Contexto con `max_tokens`

**Tres grupos.** La búsqueda de hoy da lo relevante. Una transacción más, después de la búsqueda, da lo reciente, lo validado, y la fecha y el tamaño de lo relevante. No ocupa más conexiones a la vez.

| Grupo | De dónde sale | Cupo |
|---|---|---|
| Reciente | Las 20 memorias vivas más nuevas de cada proyecto, sin capturas técnicas. 0,3 ms | 20 % |
| Validado | Las 20 validadas más nuevas, entre las 2.000 últimas. De 0,2 a 5,8 ms | 30 % |
| Relevante | Los resultados de la búsqueda, hasta `limit` | 50 % |

Los grupos respetan permisos, categorías, etiquetas y exclusiones de la petición. Sin la capa `episodic`, los dos primeros van vacíos. Una memoria sale una vez, con prioridad relevante, validado y reciente.

**Cada memoria es una línea**, con el título cortado a 100 caracteres. La primera de cada grupo lleva debajo hasta 200 caracteres de extracto:

```
[episodic:mi-proyecto:6f1d…:3] Orden de bloqueos del borrado · 2026-12-20 · validated · ~120 tokens
```

**Reparto**

1. Se resta lo que rodea al texto, incluido el aviso que añade el MCP.
2. Cada grupo llena su cupo con líneas enteras.
3. Lo que sobra pasa a relevante, luego a validado y luego a reciente.
4. Si aún sobra, se añaden extractos de hasta 300 caracteres en ese mismo orden.

**Qué se corta primero:** los extractos del paso 4, después los de cabecera y por último las líneas del final de cada grupo. Nunca media línea. Si algo queda fuera, `truncated: true`.

**Estimación.** `ceil(caracteres del JSON compacto de la respuesta entera / CHARS_PER_TOKEN)`. `CHARS_PER_TOKEN = 4` es **provisional**: lo fija T-01, es una constante de `mp/context_budget.py` y va en la respuesta. Si baja, el mínimo de 400 sube en la misma proporción. Los avisos por memoria se sustituyen por el estado escrito en cada línea.

Con `max_chars`, además, `context` no pasa de esos caracteres. Sin `max_tokens` se ejecuta el código de hoy, sin tocar.

### 4.9 Lo que no se diseña aquí

Las tareas condicionadas siguen siendo posibles. **T-08** usa `/v1/notes` tal como está. **T-13** sería la versión 24, y el uso y la cola de lo retirado se conservan. **T-14** no comparte tablas. **T-16** se apoya en `state`, que conserva sus valores.

### 4.10 Lo medido

Prototipo desechable en PostgreSQL 17, en un contenedor sin red ni volúmenes, con la configuración por defecto (`shared_buffers` 128 MB, `fsync` activo). Eran dos proyectos con 10.000 memorias vivas cada uno, el esquema real de la 0.10.0 y las tablas de la 22. La máquina tenía 12 CPU y otros contenedores en marcha: **sirve para comparar, no como garantía**.

| Prueba | p50 | p95 | Máximo |
|---|---|---|---|
| Volcado de 10.000 memorias, 20 lotes, filas nuevas | 1,10 s | 1,34 s | 1,35 s |
| El mismo, filas que ya existen | 0,95 s | 1,60 s | 1,74 s |
| El mismo, con borrados de 200 ms a la vez | 1,04 s | 1,32 s | 1,33 s |
| Subida de 200, un cliente | 12 ms | 21 ms | 55 ms |
| Subida de 200, 8 clientes a la vez | 20 ms | 36 ms | 142 ms |
| Subida de 200, con volcado, borrados y correcciones en el mismo proyecto | 20 ms | 37 ms | 179 ms |
| Lo que espera un borrado, con 4 clientes subiendo su mismo lote | 13 ms | 25 ms | 34 ms |

- Las subidas son las que entran a la primera. En la prueba con todo a la vez, de 2.632 hicieron falta reintentos en 144, y 38 (1,4 %) acabaron en 503.
- En todas las pruebas: ningún interbloqueo y ninguna fila de uso de una memoria borrada con los bloqueos elegidos.
- El borrado era una **imitación**: los mismos bloqueos y el mismo orden, no `erase-text`.
- El prototipo eran funciones SQL dentro de la base: las cifras no incluyen Python, HTTP ni red.
- **Sin medir:** la API completa, `search` y `context` de extremo a extremo (T-10), varios procesos de API, el mantenimiento de la cola a la vez que un borrado, la lectura de corpus durante un volcado y el tamaño de los recibos. Que una lectura conteste con la tabla de uso bloqueada sale del diseño, porque no la toca; lo prueba T-03.

## 5. Impacto en módulos y ficheros

| Módulo / fichero | Cambio | Nuevo / modificado |
|---|---|---|
| `server/memory_platform/usage.py` | Contador, volcado, subida, lecturas, limpieza y `forget_erased` | Nuevo (T-03) |
| `server/memory_platform/usage_schema.py` | Versión 22 | Nuevo (T-03) |
| `server/memory_platform/agent_store.py`, `server/memory_platform/retrieval.py` | Una llamada al contador tras leer | Modificado (T-03) |
| `server/memory_platform/store_auth.py` | Migraciones 22 y 23, `forget_erased` al final y capacidades | Modificado (T-03, T-11) |
| `server/memory_platform/erasure.py`, `server/memory_platform/erasure_schema.py` | Pasos y clasificación | Modificado (T-03, T-11) |
| `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py` | Rutas, modelos, clases y volcado en `save_counts` | Modificado (T-03, T-04, T-11) |
| `server/memory_platform/context_budget.py` | Grupos, reparto y estimación | Nuevo (T-04) |
| `server/memory_platform/tests/test_contract_additive.py` | Lista de lo que gana `context` | Modificado (T-04; falta en su lista) |
| `server/memory_platform/tests/test_migrations_additive.py` | Módulos de esquema nuevos | Modificado (T-03, T-11; falta en la lista de T-03) |
| `server/memory_platform/review.py`, `server/memory_platform/review_schema.py` | Cola, archivado y versión 23 | Nuevo (T-11) |
| `server/memory_platform/worker.py` | Un lote de mantenimiento entre trabajos | Modificado (T-11) |

## 6. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Alguien cambia el bloqueo a `FOR SHARE` o a `KEY SHARE` | Media | Alto | Pruebas de T-03: borrado con subidas continuas del mismo lote, y carrera con la confirmación a medias |
| Una inserción nueva en `item_usage` se salta `alive` | Baja | Alto | Una sola constante SQL en `usage.py`; una prueba busca otros `INSERT` a esas tablas |
| Muchos 503 si varios equipos suben a la vez lo mismo | Media | Bajo | El cliente repite. Si T-10 lo ve a menudo, un reintento más |
| Casi nada se cita y todo parece sin uso | Alta | Medio | Las aperturas cuentan, el tope es 500 y decide una persona. Si T-01 mide poca señal, T-11 debe revisarlo antes de proponer |
| Lo archivado deja huérfano a quien escribe una versión nueva | Baja | Medio | `archived: true` en el recibo y en `states` |

## 7. Preguntas abiertas

- **Para seguridad.** ¿Basta comprobar el permiso al empezar la subida? No espera más de 1 s, pero no lo vuelve a mirar después, como sí hace el alta.
- **Para seguridad.** Cualquiera con `read` puede iniciar la medición de un proyecto. ¿Se acepta, o hace falta `write`? Pedir `write` dejaría sin contar a los equipos de solo lectura.
- **Para rendimiento.** El volcado comparte el pool de la API: una conexión, 45 ms por lote y hasta 1,7 s con 10.000 memorias. ¿Hace falta una pausa entre lotes?
- **Para seguridad.** Leer un corpus ya encadena `FOR SHARE` sobre sus memorias. ¿Puede alguien con `read` retrasar así un borrado, hoy mismo? No se ha probado, y no es de esta iniciativa.
- **Para rendimiento.** El mantenimiento relee la evidencia de todo el proyecto en cada lote. Con muchas memorias y evidencias podría no caber en 1 s. T-11 tiene que medirlo.
- **Para el usuario, en T-04.** `items: []` va más allá de lo acordado en P-23. Si se prefiere conservarlos sin extracto, caben unas 5 memorias en 800 tokens y CA-16 queda en riesgo.
- **Para el usuario, en T-11.** ¿Una versión nueva de algo archivado debe seguir archivada? Aquí, sí.
- **Para quien coordina.** El rol que escribe este diseño no puede cambiar el texto del plan ni el ledger. En el plan solo hay un aviso que enlaza aquí: falta pasar a sus tablas los diez cambios de 4.6. En `tasks.md` falta añadir `test_contract_additive.py` a T-04 y `test_migrations_additive.py` a T-03 y a T-11.
- **Pendiente de T-01.** El valor de `CHARS_PER_TOKEN` y, con él, el mínimo de `max_tokens`.

---

## Changelog

| Fecha | Cambio |
|---|---|
| 2026-12-26 | Diseño creado (`borrador`), con prototipo medido. Pendiente de las revisiones de seguridad y de rendimiento |

---
generacion:
  inicio: 2026-12-28T20:20:00Z
  fin: 2026-12-28T21:00:00Z
  fuente: estimado        # sin medida de tokens en esta sesión
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: 300000     # default no calibrado
verificacion: obligatoria
---

# Kairos listo para el VPS — tareas

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-12-28 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md) |

> **Ledger canónico de progreso.** Cada tarea se marca aquí. Los ledgers propios son espejo.

**Cómo leerlo.** `mp/` es `server/memory_platform/`. Las horas llevan el margen del 20 %. Un fichero marcado «nuevo» lleva un nombre propuesto. Las [reglas para implementar](./improvement-plan.md#reglas-para-quien-lo-implemente) están en el plan.

**Aprobado por el usuario el 2026-12-28**, con las diez tareas. Las [dos preguntas del plan](./improvement-plan.md#las-dos-preguntas-del-plan) ya están decididas.

## Resumen de progreso

| Fase | Completadas | Total | Progreso | H. humanas (real/est) | H. IA ejec. (real/est) | Supervisión (real/est) | Tokens (real/est) |
|---|---|---|---|---|---|---|---|
| Fase 1 — Límite al crecimiento | 3 | 3 | 100.0% | 0 / 67,2h | 0 / 6,9h | 0 / 1,7h | 0 / 2,07M |
| Fase 2 — Búsquedas simultáneas | 2 | 2 | 100.0% | 0 / 38,4h | 0 / 3,9h | 0 / 1,0h | 0 / 1,17M |
| Fase 3 — Reintento en bloque | 2 | 2 | 100.0% | 0 / 21,6h | 0 / 2,2h | 0 / 0,6h | 0 / 0,66M |
| Fase 4 — Restaurar con una orden (despliegue avanzado) | 2 | 2 | 100.0% | 0 / 100,8h | 0 / 10,3h | 0 / 2,6h | 0 / 3,09M |
| Fase 5 — Cierre | 1 | 1 | 100.0% | 0 / 14,4h | 0 / 3,6h | 0 / 0,9h | 0 / 1,08M |
| **TOTAL** | **10** | **10** | **100.0%** | **0 / 242,4h** | **0 / 26,9h** | **0 / 6,7h** | **0 / 8,07M** |

---

## Fase 1 — Límite al crecimiento

**Estado**: completado · **Estimado**: 67,2h · **Real**: — · **Coste est.**: 3.360 € · **Tokens est.**: 2,07M

### T-01 — Diseño y punto de partida

- **Descripción**: Un `design.md` corto cierra lo que este plan deja abierto en las cuatro mejoras. Antes de tocar nada se mide lo que hay, porque la auditoría de la que salen no midió tiempos.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 1,5h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,41M in / 0,04M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: —
- **Archivos**: `docs/roadmap/2026-12-28-ready-for-vps/design.md` (nuevo), `mp/tests/measure_growth.py` (nuevo), `mp/tests/measure_query_embeddings.py` (nuevo)
- **Verificación**: las dos medidas contra un PostgreSQL aislado y el servicio `inference` del paquete → cifras en «Valores medidos» del plan
- **Evidencia**: [`design.md`](design.md), `measure_growth.py`, `measure_query_embeddings.py` y las cifras en «Valores medidos» del plan. **Diseño revisado el 2026-12-28, antes de empezar T-02**, en tres vueltas: 4 Critical en la primera, 1 en la segunda y ninguno en la tercera. La sección del reintento quedó aprobada en la primera, y T-06 empezó entonces. Los vectores salen idénticos en el prototipo de T-05.

**Criterios de aceptación**
- [x] El diseño lista todos los caminos por los que una memoria o un documento que ya no está vigente vuelve a estarlo (papelera, volver a extraer, cambio de la memoria de origen, desarchivar) y dice, para cada uno, quién vuelve a pedir su vector.
- [x] Está medido, con 15.000 vectores de 5.000 memorias, cuánto ocupan los vectores no vigentes y cuánto cambia la búsqueda por significado al quitarlos.
- [x] Está medido qué parte de los trabajos terminados se puede borrar sin tocar lo que un cliente todavía consulta.
- [x] Está medido cuánto espera una búsqueda por su vector con 1, 4 y 8 búsquedas a la vez, con y sin indexación en marcha, y cuánto de ese tiempo es abrir la conexión.
- [x] Otro Opus 5.6 revisa el diseño **antes de que empiece T-02**, sin ningún Critical. La fecha de la revisión queda en la evidencia.

### T-02 — Borrar los vectores que ya no usa nadie (servidor)

- **Descripción**: `prune-tables` aprende dos tablas: `embeddings` y `embedding_chunks`. Borra los vectores de lo que ya no está vigente (versiones anteriores, lo retirado y lo sustituido) si se calcularon hace más días que el plazo. Todos se pueden volver a calcular desde el texto. Lo archivado conserva los suyos, porque se puede buscar.
- **Estado**: completado
- **Tiempo humano**: est. 33,6h · real —
- **Tiempo IA (ejec.)**: est. 3,4h · real —
- **Supervisión**: est. 0,8h (≈25 % IA) · real —
- **Previsión IA**: 0,94M in / 0,08M out tok · 1.680 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/admin.py`, `mp/config.py`, `mp/store_vectors.py`, `mp/tests/test_prune_vectors.py` (nuevo), `mp/tests/test_compose_environment.py`, `docker-compose.yml`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/operations-tuning.md`, `docs/operations-tuning.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_prune_vectors` · `retrieval-eval` → igual antes y después de limpiar
- **Evidencia**: `mp/vectors_prune.py` y `test_prune_vectors.py`. Probado con cada estado, con una memoria que vuelve de la papelera entre la mirada y el borrado, y 12 segundos con la papelera, el worker y la limpieza a la vez: ninguna memoria vigente queda sin su vector. Con el índice, la búsqueda acierta el 99,88 % de la exacta antes de limpiar y el 100 % después (`measure_growth.py`, 9.000 vectores). **Vuelta a la 0.13.0**, ensayada el 2026-12-29 con el paquete, después de borrar 10.000 vectores: funciona sin pasos extra y sin perder nada.

**Criterios de aceptación**
- [x] Nunca borra el vector de algo vigente ni de algo archivado. Se prueba con cada estado posible, y también mientras otra conexión la recupera de la papelera **y el worker termina de reindexarla**.
- [x] Por cada lote bloquea primero la memoria o el documento, y su origen, y repite la condición en otra sentencia antes de borrar. El vector y sus fragmentos se borran juntos: nunca queda uno sin los otros.
- [x] La búsqueda exacta da los mismos resultados y en el mismo orden antes y después de limpiar. La aproximada, que usa el índice, no acierta menos que antes frente a la exacta.
- [x] Una memoria recuperada de la papelera después de limpiar vuelve a encontrarse por significado sin que nadie haga nada. Mientras tanto se encuentra por texto.
- [x] Con `--dry-run` cuenta y no borra. Con el plazo a 0, la orden tampoco borra vectores. Trabaja por lotes; si se corta, repetirlo termina el trabajo.
- [x] Volver a la 0.13.0 después de limpiar funciona sin pasos extra. No hay migración, salvo que T-01 mida que hace falta un índice; en ese caso solo añade.

### T-03 — Limpieza diaria sola

- **Descripción**: El worker limpia los vectores una vez al día, también en el paquete rápido, donde hoy nadie ejecuta `prune-tables`. Borrar los trabajos terminados se descartó: T-01 midió que liberaría muy poco.
- **Estado**: completado
- **Tiempo humano**: est. 19,2h · real —
- **Tiempo IA (ejec.)**: est. 2,0h · real —
- **Supervisión**: est. 0,5h (≈25 % IA) · real —
- **Previsión IA**: 0,55M in / 0,05M out tok · 960 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02
- **Archivos**: `mp/vectors_prune.py`, `mp/worker.py`, `mp/config.py`, `mp/observability.py`, `mp/tests/test_daily_prune.py` (nuevo), `docker-compose.yml`, `packaging/standalone/stack.py`, `packaging/standalone/README.md`, `packaging/standalone/README.es.md`, `docs/operations-tuning.md`, `docs/operations-tuning.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_daily_prune` · ensayo del paquete con el reloj adelantado
- **Evidencia**: `vectors_prune.Daily` y `test_prune_vectors.EachDay` (7 pruebas): una vez al día aunque el worker se reinicie, dos a la vez lo hacen una, y se para en menos de 10 segundos. Borrar trabajos terminados se descartó con la medida de T-01. **La cola**, medida en el ensayo del paquete: con la limpieza en marcha, una memoria nueva queda indexada en 3,4 segundos como mucho. La primera después de reiniciar el worker tarda entre 10 y 16, y sin limpieza entre 10 y 13: es sobre todo el arranque. **Corregido antes de publicar:** dos workers a la vez podían hacer la limpieza dos veces; lo encontró GitHub, y el test provoca ahora la coincidencia.

**Criterios de aceptación**
- [x] Se ejecuta como mucho una vez al día aunque el worker se reinicie, y dos workers a la vez no hacen el trabajo dos veces. Cada pasada deja una fila en la auditoría, también si no borra nada o falla: así se sabe cuándo fue la última, sin migración.
- [x] No depende de otra variable: con `MEMORY_ARCHIVE_AFTER_DAYS=0` sigue funcionando. Al parar el servicio se interrumpe dentro de los 45 segundos de hoy.
- [x] No retrasa la cola: con la limpieza en marcha, una memoria nueva queda indexada en menos de 5 segundos, como en la 0.13.0.
- [x] Si falla, el worker sigue trabajando, queda en el registro y se vuelve a intentar al día siguiente.
- [x] `MEMORY_PRUNE_VECTORS_DAYS=0` la apaga. Lo que borra sola son solo vectores: ninguna otra tabla se limpia sin que alguien lo pida, como hoy.
- [x] Hay un tope de 10.000 grupos por pasada diaria, para que compactar el índice después no ocupe la base durante horas. La orden manual no lo tiene.
- [x] La guía del paquete rápido explica `prune-tables`, que ya funciona ahí y no está documentada, y dice que PostgreSQL reutiliza el sitio liberado pero no encoge el fichero. Se corrigen las frases de las guías y de `docker-compose.yml` que hoy dicen que nada se limpia solo y que los vectores no se tocan.

---

## Fase 2 — Búsquedas simultáneas

**Estado**: completado · **Estimado**: 38,4h · **Real**: — · **Coste est.**: 1.920 € · **Tokens est.**: 1,17M

### T-04 — No calcular dos veces el mismo vector

- **Descripción**: La API recuerda unos minutos el vector de las últimas búsquedas. «Ver más» y «Preparar contexto» repiten hoy el cálculo con el mismo texto. Si llegan a la vez dos búsquedas iguales de la misma cuenta, se calcula una sola.
- **Estado**: completado
- **Tiempo humano**: est. 16,8h · real —
- **Tiempo IA (ejec.)**: est. 1,7h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,47M in / 0,04M out tok · 840 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/providers.py`, `mp/retrieval.py`, `mp/config.py`, `mp/observability.py`, `mp/tests/test_query_cache.py` (nuevo), `docker-compose.yml`, `docs/configuration.md`, `docs/configuration.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_query_cache` · `measure_query_embeddings` → una búsqueda repetida no llama al servicio de embeddings
- **Evidencia**: `providers.QueryVectors` y `test_query_cache.py` (15 pruebas), con un servicio HTTP real que se reinicia a mitad. La conexión abierta baja el vector de una búsqueda de 137 a 65 ms.

**Criterios de aceptación**
- [x] Una búsqueda repetida por la misma cuenta, con la misma credencial, dentro del plazo no llama al servicio de embeddings y da el mismo resultado.
- [x] Lo recordado es solo de esa cuenta: si otra busca el mismo texto, se vuelve a llamar al servicio.
- [x] Vive solo en memoria, con tope de tamaño y de tiempo, y guarda una huella del texto, no el texto. Nada va al registro.
- [x] Cada búsqueda conserva su propio plazo: si una de dos iguales se cancela o se queda sin tiempo, la otra termina bien. Si se van todas, el cálculo se cancela. Un fallo no se recuerda.
- [x] Cambiar de modelo no devuelve nunca un vector del anterior.
- [x] Los permisos se comprueban en cada búsqueda, como hoy: solo se recuerda el vector, nunca los resultados.

### T-05 — Quien busca no espera a la indexación

- **Descripción**: En el paquete rápido, la API y el worker comparten un servicio que calcula de uno en uno, y un lote de indexación hace esperar a quien busca. Habrá un turno para las búsquedas y otro para la indexación. En el despliegue avanzado, el número de búsquedas a la vez contra Ollama será ajustable.
- **Estado**: completado
- **Tiempo humano**: est. 21,6h · real —
- **Tiempo IA (ejec.)**: est. 2,2h · real —
- **Supervisión**: est. 0,6h (≈25 % IA) · real —
- **Previsión IA**: 0,61M in / 0,05M out tok · 1.080 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-04
- **Archivos**: `packaging/standalone/inference.py`, `packaging/standalone/stack.py`, `mp/providers.py`, `mp/config.py`, `docker-compose.yml`, `scripts/tests/test_standalone_inference.py` (nuevo), `docs/operations-tuning.md`, `docs/operations-tuning.es.md`
- **Verificación**: `measure_query_embeddings` con indexación en marcha, antes y después, alternando las dos versiones · suite de `scripts` → 0 fallos
- **Evidencia**: `inference.py` y `test_standalone_inference.py` (6 pruebas, con el servicio real por HTTP). Medido con el codificador real: durante la indexación, una búsqueda pasa de 2.768 a 135 ms, y ocho a la vez, de 12.183 a 763. La indexación, de 22 a 17 lotes por minuto. Memoria máxima, +1 %. La huella de los vectores es la misma.

**Criterios de aceptación**
- [x] Con un documento largo indexándose, una búsqueda de una ventana (512 tokens) no espera a la indexación, y una más larga espera como mucho a la tanda en curso. Se mide la mejora frente a la 0.13.0.
- [x] La API dice con una cabecera qué petición es una búsqueda, sin mirar el texto. Ollama la ignora: se comprueba. Una búsqueda abandonada antes de empezar no se calcula.
- [x] La indexación no se queda parada: con búsquedas continuas, sigue avanzando.
- [x] `MEMORY_EMBED_QUERY_SLOTS` (1 por defecto) ajusta cuántas búsquedas van a la vez a Ollama. La guía dice cuándo subirlo y que en el paquete rápido no aporta nada. También dice que después hay otro tope de 2 búsquedas por significado a la vez en la base de datos.
- [x] Con los valores por defecto y la misma carga de `measure_query_embeddings`, la memoria máxima del servicio no sube más de un 10 %.
- [x] La conexión con el servicio de embeddings se reutiliza: T-01 midió que abrirla era la mitad del tiempo. Si el servicio la cierra o se reinicia, la búsqueda siguiente funciona sin error.
- [x] Los vectores son los mismos que en la 0.13.0: no hay que reindexar.

---

## Fase 3 — Reintento en bloque

**Estado**: completado · **Estimado**: 21,6h · **Real**: — · **Coste est.**: 1.080 € · **Tokens est.**: 0,66M

### T-06 — Reintentar varios trabajos con una petición (servidor)

- **Descripción**: `POST /v1/jobs/retry` reintenta los trabajos fallidos, o comprueba los de resultado desconocido, de un proyecto: hasta 50 por petición y con cursor para seguir. La petición de uno en uno se queda como está.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 1,5h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,41M in / 0,04M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/app.py`, `mp/models.py`, `mp/store_jobs.py`, `mp/limits.py`, `mp/tests/test_retry_batch.py` (nuevo), `docs/contracts/memory-platform.openapi.json`, `docs/integration.md`, `docs/integration.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_retry_batch` · contrato regenerado con `scripts/export-contracts.py`
- **Evidencia**: `mp/job_retry.py` y `test_retry_batch.py` (9 pruebas): 8 segundos con el worker, la papelera y dos reintentos a la vez, sin bloqueos ni trabajos repetidos; una clave revocada a mitad no cambia nada; un proyecto ajeno y uno que no existe responden igual. El contrato solo añade; `kairos-mcp.json` no cambia.

**Criterios de aceptación**
- [x] Pide permiso de escritura en ese proyecto y lo comprueba dentro de la transacción. Un proyecto ajeno da el mismo error que hoy, sin decir si existe.
- [x] Coge los mismos que hoy enseña el portal como reintentables: no toca los que fallaron porque ya no hacían falta. Un trabajo en marcha o ya terminado no cambia, y el número de intentos no vuelve a cero. La respuesta dice cuántos se han reintentado, cuántos no y si quedan más.
- [x] En los de resultado desconocido, el worker comprueba primero si el contenido ya llegó, igual que de uno en uno.
- [x] Mientras el worker reparte trabajos y alguien recupera algo de la papelera o borra un texto, no hay bloqueos cruzados ni trabajos repetidos. Se prueba muchas veces en PostgreSQL.
- [x] Gasta una petición del límite y una escritura de la cuota.
- [x] Las 34 herramientas MCP y `kairos-mcp.json` no cambian.

### T-07 — Reintento en bloque en el portal

- **Descripción**: Los botones «Reintentar» y «Conciliar resultado» de Inicio hacen una petición en lugar de una por trabajo.
- **Estado**: completado
- **Tiempo humano**: est. 7,2h · real —
- **Tiempo IA (ejec.)**: est. 0,7h · real —
- **Supervisión**: est. 0,2h (≈25 % IA) · real —
- **Previsión IA**: 0,19M in / 0,02M out tok · 360 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-06
- **Archivos**: `web/src/home-panel.ts`, `web/src/memory-api.ts`, `web/tests/home-panel.test.mjs`, `mp/tests/e2e_portal.py`
- **Verificación**: pruebas del portal → 0 fallos · recorrido de navegador en GitHub
- **Evidencia**: `home-panel.test.mjs` (31 pruebas) y `E2E-07-home-retry-in-one-request`. Con 50 trabajos, una sola petición de escritura. Tras un 429 se sigue desde el mismo sitio.

**Criterios de aceptación**
- [x] Con 50 trabajos fallidos, pulsar el botón hace una sola petición de escritura.
- [x] Los mensajes son los de hoy: cuántos están en marcha, cuántos no se pudieron y si quedan más.
- [x] Si se llega al límite de peticiones, lo dice y se puede seguir donde se quedó.

---

## Fase 4 — Restaurar con una orden (despliegue avanzado)

**Estado**: completado · **Estimado**: 100,8h · **Real**: — · **Coste est.**: 5.040 € · **Tokens est.**: 3,09M

### T-08 — La orden que restaura y pone en servicio

- **Descripción**: `scripts/restore-memory.py` hace los pasos manuales de la guía: comprueba la copia, la restaura en una base nueva junto a la actual, compara tabla a tabla, vuelve a aplicar los borrados y las retiradas de acceso posteriores a la copia, intercambia los nombres y despliega. La base anterior se conserva siempre. El paquete rápido ya tiene su orden, `kairos-backup restore`, y no cambia.
- **Estado**: completado
- **Tiempo humano**: est. 62,4h · real —
- **Tiempo IA (ejec.)**: est. 6,4h · real —
- **Supervisión**: est. 1,6h (≈25 % IA) · real —
- **Previsión IA**: 1,77M in / 0,15M out tok · 3.120 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `scripts/restore-memory.py` (nuevo), `scripts/deploy-memory.py` (solo lo que se comparta), `mp/admin.py`, `mp/restoring.py` (nuevo), `mp/tests/test_restoring.py` (nuevo), `scripts/tests/test_restore_memory.py` (nuevo)
- **Verificación**: suites de `scripts` y del servidor → 0 fallos · ensayo en un proyecto `kairos-ops-*` aislado, con Docker
- **Evidencia**: `scripts/restore-memory.py`, `mp/restoring.py`, `test_restore_memory.py` (40 pruebas) y `test_restoring.py` (24, con PostgreSQL). Ensayo del 2026-12-29 en un proyecto aislado, con Docker: 17 pasos en verde, sin dejar contenedores, volúmenes ni redes. Revisado por dos que no lo escribieron, uno de ellos de seguridad en tres vueltas: sin Critical, y todo lo Important corregido. El ensayo encontró además que PostgreSQL se reiniciaba con el equipo muy cargado: corregido con `init: true`.

**Criterios de aceptación**
- [x] Sin `--apply` solo enseña lo que haría, como `deploy-memory.py`. Usa su mismo bloqueo: no pueden coincidir un despliegue y una restauración.
- [x] Comprueba la copia, el manifiesto, la versión y el sitio en disco, construye las imágenes, restaura y compara **antes** de parar nada. Si algo falla ahí, el servicio no se ha interrumpido.
- [x] Solo intercambia los nombres si la restaurada coincide con el manifiesto en todas las tablas. Los dos cambios de nombre van en una transacción: nunca queda a medias.
- [x] Con la base actual legible, vuelve a aplicar en la restaurada, antes de que nadie la use, lo que se hizo después de la copia: textos borrados para siempre, claves revocadas, sesiones cerradas, usuarios desactivados y permisos quitados. Dice cuántos son, sin enseñar ningún contenido.
- [x] Si la base actual no se puede leer, dice que no puede saberlo y no arranca nada sin una confirmación explícita. Ofrece revocar todas las claves y cerrar todas las sesiones.
- [x] Nunca borra la base anterior ni una copia. Cada base anterior lleva un nombre con su fecha, y al final se enseña la orden para borrarla y la orden para volver.
- [x] Al terminar, vuelve a arrancar la copia programada, la sonda y los avisos que estaban en marcha.
- [x] Ninguna contraseña, clave ni dirección de la base de datos con su contraseña sale en pantalla, en los argumentos de un proceso ni en un registro.

### T-09 — Volver atrás, servidor nuevo, ensayo y guía

- **Descripción**: `--undo` devuelve la base anterior. El ensayo automático recorre la restauración entera, con cortes a propósito, y también en un servidor vacío. La guía pasa de ocho pasos a una orden y deja los manuales como alternativa.
- **Estado**: completado
- **Tiempo humano**: est. 38,4h · real —
- **Tiempo IA (ejec.)**: est. 3,9h · real —
- **Supervisión**: est. 1,0h (≈25 % IA) · real —
- **Previsión IA**: 1,08M in / 0,09M out tok · 1.920 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-08
- **Archivos**: `scripts/restore-memory.py`, `scripts/deploy-memory.py`, `scripts/rehearse-restore.py`, `scripts/tests/test_restore_memory.py`, `scripts/tests/test_rehearse_restore.py`, `scripts/tests/test_restore_guides.py`, `docs/operations-backup.md`, `docs/operations-backup.es.md`
- **Verificación**: `rehearse-restore.py` en un proyecto aislado → termina en verde y no deja nada · suite de `scripts` → 0 fallos
- **Evidencia**: `rehearse-restore.py` y `test_rehearse_restore.py` (19 pruebas). Dos ensayos el 2026-12-29, en 342 y 424 s. Entre los dos cortaron la orden en sus seis pasos (`restore`, `compare`, `stop`, `withdraw`, `exchange` y `start`) y la vuelta atrás en `exchange`: repetirla terminó siempre bien. El segundo, con el código que se publicó; el primero (`withdraw` y `exchange`), con el anterior a la revisión de rendimiento, que no cambió esos dos pasos.

**Criterios de aceptación**
- [x] El ensayo hace una copia, cambia datos, borra un texto y revoca una clave, restaura con la orden, comprueba que vuelven los datos de la copia y que ni el texto ni la clave vuelven.
- [x] `--undo` cuenta antes lo escrito desde la restauración, aplica a la base anterior los borrados y las retiradas de acceso hechos desde entonces, la pone al día si su versión es más antigua y conserva la restaurada. Si la anterior no supera la comprobación, se niega y deja en marcha la que hay.
- [x] Con un corte en cada paso (restauración, parada, intercambio, despliegue), repetir la orden o usar `--undo` deja un Kairos que funciona. Lo hecho queda apuntado antes de cada paso, sin secretos. Ningún corte pierde la base anterior.
- [x] En un servidor vacío, con el `.env` y los secretos en su sitio, una sola orden instala, restaura y arranca. La guía dice qué hay que tener guardado para eso, porque no va en la copia.
- [x] Con la ruta de la clave privada, la copia cifrada se descifra en un contenedor sin red. La clave solo se lee, sin cambiar sus permisos ni copiarla. El volcado en claro se borra al final, también si algo falla, y los restos de un corte se limpian al volver a empezar. Sin esa ruta, la orden pide una copia ya descifrada y no busca la clave.
- [x] El ensayo solo funciona en proyectos `kairos-ops-*`. Nunca toca una instalación real.
- [x] La guía, en los dos idiomas, dice cuánto tardó en el ensayo.

---

## Fase 5 — Cierre

**Estado**: completado · **Estimado**: 14,4h · **Real**: — · **Coste est.**: 720 € · **Tokens est.**: 1,08M

### T-10 — Cierre y publicación de Kairos 0.14.0

- **Descripción**: Revisión del conjunto, ensayo del paquete y publicación, con el recorrido de las versiones anteriores. El número es una propuesta.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 3,6h · real —
- **Supervisión**: est. 0,9h (≈25 % IA) · real —
- **Previsión IA**: 0,99M in / 0,09M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02 a T-09
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/server-install.md`, `docs/server-install.es.md`, `packaging/standalone/README.md`, `packaging/standalone/README.es.md`
- **Verificación**: CI y navegador en verde sobre el commit que se publica · ensayo del ZIP · descarga sin cuenta → arranca y busca
- **Evidencia**: [PR 42](https://github.com/daycry/kairos/pull/42) y [Kairos 0.14.0](https://github.com/daycry/kairos/releases/tag/v0.14.0). GitHub y el navegador, en verde sobre `876099d6`; `main` tiene el mismo contenido. **Revisiones** de seguridad (tres vueltas) y de rendimiento, por quien no lo escribió: sin Critical, los Important corregidos y lo menor corregido o declarado en la sección 5 del diseño. **Paquete:** instalación nueva sana en 91 s; subida desde la 0.13.0 con datos, vuelta después de limpiar y otra subida, sin perder nada. **`kairos-mem`** 1.13.1 y 1.14.1 funcionan sin cambios; la recomendada sigue siendo la 1.13.1, porque la 1.14 deja de admitir OpenCode 1. **Descarga sin cuenta:** los ficheros y las cinco imágenes se descargan, arrancan y buscan.

**Criterios de aceptación**
- [x] Una revisión de seguridad y otra de rendimiento, por quien no lo escribió, sin Critical y sin ninguna abierta.
- [x] Ensayo: instalación nueva; 0.13.0 → 0.14.0 con datos; vuelta a la 0.13.0 después de una limpieza, y otra subida.
- [x] El `kairos-mem` recomendado funciona sin cambios contra la 0.14.0. La 1.14.1 se prueba también, y su resultado queda escrito.
- [x] Los «Valores medidos» del plan están completos.

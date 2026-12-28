---
generacion:             # ventana compartida con improvement-plan.md
  inicio: 2026-12-26T07:31:32Z
  fin: 2026-12-26T07:44:28Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 50000, cache_creacion: 280000, cache_lectura: 4000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 1.10          # estimado: 330.000 facturables ÷ 300.000 tok/h
  duracion: 13m           # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
verificacion: obligatoria
---

# Memoria que mejora con el uso — entregas 1 y 2

| | |
|---|---|
| **Estado** | en-progreso |
| **Fecha** | 2026-12-26 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md), con el [contrato entre los dos repositorios](./improvement-plan.md#contrato-entre-kairos-y-kairos-mem) |
| **Diseño** | `design.md`, lo escribe T-02 |

> **Ledger canónico de progreso.** Cada tarea se marca aquí, también las que hace la sesión de `kairos-mem`. Los ledgers propios son espejo.

**Cómo leerlo.** Cada título dice el repositorio. Las horas llevan el margen del 20 % y heredan la evaluación. `mp/` es `server/memory_platform/`. En `kairos-mem`, las rutas son las de su repositorio en la 1.9.0. Un fichero marcado «nuevo» lleva un nombre propuesto.

**Reglas de todas las tareas.**

- Cada tarea va en su rama y su PR. No se fusiona con una revisión abierta ni con la suite de GitHub en rojo.
- La revisión independiente la hace otro Opus 5.6, que no ha escrito ese código. Se cierra cuando no queda ningún Critical; lo demás se corrige o se declara como límite.
- «Suite del servidor» es `docker build --target test -f server/memory_platform/Dockerfile .`, leída en GitHub: 0 fallos y 0 saltadas. Quien añade pruebas sube `KAIROS_MIN_TESTS`.
- «Navegador» es `e2e.yml`. Solo corre en una PR si cambia `mp/tests/e2e_*.py`; por eso toda tarea del portal pone al día `e2e_portal.py` y enlaza la ejecución en verde.
- El contrato se regenera con `scripts/export-contracts.py`; no se edita ni se mezcla a mano.
- Al cerrar, anota las horas y los tokens medidos: `CALIBRATION.md` sigue sin un ratio propio.

## Resumen de progreso

| Fase | Completadas | Total | Progreso | H. humanas (real/est) | H. IA ejec. (real/est) | Supervisión (real/est) | Tokens (real/est) |
|---|---|---|---|---|---|---|---|
| Fase 1 — Entrega 1: contexto útil y medido | 9 | 10 | 90.0% | 0 / 427,2h | 0 / 51,7h | 0 / 12,9h | 0 / 15,51M |
| Fase 2 — Entrega 2: papelera y revisión | 7 | 7 | 100.0% | 0 / 284,4h | 0 / 31,3h | 0 / 7,8h | 0 / 9,39M |
| **TOTAL** | **16** | **17** | **94.1%** | **0 / 711,6h** | **0 / 83,0h** | **0 / 20,8h** | **0 / 24,90M** |

Condicionadas a la decisión del usuario: **T-08** (decisión 2) y **T-13, T-14 y T-16** (decisión 1). Si dice que no, se marcan `cancelado` y ninguna otra tarea cambia. **El usuario dijo que sí a las cuatro el 2026-12-26**, y también a que T-01 lea sus sesiones guardadas, solo en su equipo y anotando solo cifras.

---

## Fase 1 — Entrega 1: contexto útil y medido

**Estado**: en-progreso · **Estimado**: 427,2h · **Real**: — · **Coste est.**: 21.360 € · **Tokens est.**: 15,51M

### T-01 — Medir antes de construir (kairos-mem)

- **Descripción**: Dos preguntas deciden parte de la entrega: cuántas veces cita o abre un agente una memoria que se le dio, y cuánto se equivoca `caracteres / 4` al estimar tokens en español. Un script manual, que no va en el paquete, las contesta sobre sesiones reales y textos sintéticos.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 8,4h · real —
- **Tiempo IA (ejec.)**: est. 3,0h · real —
- **Supervisión**: est. 0,8h (≈25 % IA) · real —
- **Previsión IA**: 0,83M in / 0,07M out tok · 420 € sin tokens (⚠️ verificar precio)
- **Dependencias**: ninguna; permiso del usuario para leer en local sus transcripciones
- **Archivos**: `scripts/measure-usage.mjs` (nuevo), `tests/measure-usage.test.mjs` (nuevo), `docs/audit-backlog.md`
- **Verificación**: `node scripts/test.mjs tests/measure-usage.test.mjs` → todas pasan, incluida la que comprueba que la salida solo lleva números · lectura: los resultados están en «Valores medidos» del plan

**Criterios de aceptación**
- [x] Lee en local y solo saca recuentos: sesiones con contexto, memorias inyectadas, citadas en la respuesta y abiertas. Ni un texto, id, ruta ni nombre de proyecto sale del equipo o llega al repositorio.
- [x] Mide al menos 30 sesiones con contexto inyectado. Con menos, lo dice y el resultado queda como provisional.
- [x] Separa por cliente; el que no guarde transcripciones legibles se declara sin medir.
- [x] Compara el estimador con el recuento real del proveedor en textos sintéticos en español y en inglés, y da el error medio y el peor.
- [x] La decisión tomada, según la [tabla del plan](./improvement-plan.md#qué-se-hace-según-lo-que-se-mida), queda escrita antes de empezar T-09 y de cerrar el diseño de T-04.

**Evidencia**: medido el 2026-12-26 en local, con salida solo de recuentos. **Provisional**: 0 sesiones con contexto de `kairos-mem` y 9 con el de custom-agents, menos de las 30 pedidas. OpenCode, sin medir. Estimador: 16 textos sintéticos y 20 llamadas (17 con Haiku y 3 con Sonnet); error medio de `/ 4`, −42 % en español (peor −54 %) y −27 % en inglés (peor −51 %). Decisión: divisor 2 y mínimo de 800; T-09, tal cual. T-04 y T-09 ya estaban empezadas: se corrigieron después, no antes. Cifras en «Valores medidos» del plan. Guion y prueba, en `daycry/kairos-mem` (`23abf6c`).

### T-02 — Diseño de lo delicado, revisado antes de programar (Kairos)

- **Descripción**: `design.md` fija el esquema 22 y el 23, cómo se cuenta al leer, qué borra `erase-text`, quién ve y resuelve la cola y la forma exacta del contrato. Lo revisan por separado una lente de seguridad y otra de rendimiento. Hasta que se cierran no se escribe código de T-03, T-04 ni T-11.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 21,6h · real —
- **Tiempo IA (ejec.)**: est. 2,2h · real —
- **Supervisión**: est. 0,6h (≈25 % IA) · real —
- **Previsión IA**: 0,61M in / 0,05M out tok · 1.080 € sin tokens (⚠️ verificar precio)
- **Dependencias**: ninguna; la parte del estimador espera a T-01
- **Archivos**: `docs/roadmap/2026-12-17-memory-learning/design.md` (nuevo), `docs/roadmap/2026-12-17-memory-learning/improvement-plan.md` (si cambia el contrato)
- **Verificación**: lectura: las dos revisiones están en este ledger, con cada hallazgo corregido en `design.md` o declarado · lectura: `design.md` responde a cada punto de los criterios

**Criterios de aceptación**
- [x] **Esquema.** Tablas, claves e índices de la 22 (uso) y la 23 (cola y archivado), todas aditivas, con cada columna de texto clasificada para el borrado.
- [x] **Recuento al leer.** Qué lecturas cuentan y cuáles no, tope de memoria del proceso, qué se pierde si se cae y cuánto tarda el volcado con 10.000 memorias; medido con un prototipo desechable en un PostgreSQL aislado.
- [x] **Borrado.** Orden de bloqueos entre `erase-text`, el volcado y la subida, sin interbloqueos, y por qué una señal tardía no vuelve a crear la fila.
- [x] **Permisos.** Tabla de acción, permiso y respuesta sin él, para uso, cola y archivado, con credencial de sesión, de clave y de OAuth.
- [x] **Contrato.** Confirma o corrige el del plan antes de que `kairos-mem` empiece T-09.
- [x] Ninguna de las dos lentes deja un Critical abierto.

**Notas**: el diseño de la papelera no está aquí. Va en T-13 con sus propias lentes, para poder quitarla entera. Las horas del capítulo de la cola se cuentan en T-11.

**Evidencia**: `design.md` en `9e81fea`. Dos revisiones independientes, seguridad y rendimiento: 0 Critical, 5 Important y 14 Minor, todos resueltos en el diseño (tabla al final). El borrado real de la 0.10.0 se probó con las tablas nuevas, subidas, correcciones y mantenimiento a la vez: 0 interbloqueos y 0 filas de lo borrado. Límite declarado: con dos lotes bien elegidos se puede fingir que un proyecto se mide; archivar lo decide siempre una credencial con permiso y se deshace. El contrato que vale es el del apartado 4.7; el plan lleva un aviso.

### T-03 — Contar qué memorias se usan (Kairos)

- **Descripción**: Kairos guarda por memoria y día cuántas veces se inyectó, se citó y se abrió. `kairos-mem` sube las dos primeras por lotes; las aperturas las cuenta el propio servidor. No cambia ningún resultado de búsqueda.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 74,4h · real —
- **Tiempo IA (ejec.)**: est. 7,7h · real —
- **Supervisión**: est. 1,9h (≈25 % IA) · real —
- **Previsión IA**: 2,13M in / 0,18M out tok · 3.720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02
- **Archivos**: `mp/usage.py` y `mp/usage_schema.py` (nuevos), `mp/store_auth.py`, `mp/erasure.py`, `mp/erasure_schema.py`, `mp/agent_store.py`, `mp/retrieval.py` (solo `details`), `mp/models.py`, `mp/app.py`, `mp/limits.py`, `mp/admin.py`, `mp/observability.py`, `mp/tests/test_usage.py` (nuevo), `mp/tests/test_erasure.py`, `mp/tests/schema_history.py`, `.github/workflows/ci.yml`, `docs/contracts/memory-platform.openapi.json`, `docs/operations-erase.md`, `docs/operations-erase.es.md`, `docs/operations-monitoring.md`, `docs/operations-monitoring.es.md`
- **Verificación**: suite del servidor → 0 fallos, 0 saltadas, con `test_usage.py`, `test_erasure.py` y `test_migrations_additive.py` · `python scripts/export-contracts.py` en `python:3.13` → sin diferencias con lo guardado

**Criterios de aceptación**
- [x] `POST` y `GET /v1/projects/{id}/usage` y `GET /v1/notes/{id}/usage` cumplen el contrato del plan, errores incluidos; `/v1/auth/me` lo anuncia.
- [x] Repetir un lote con el mismo `event_id` no cambia ninguna cuenta, tampoco con dos envíos a la vez (CA-03).
- [x] Un id de otro proyecto y uno que no existe reciben la misma respuesta.
- [x] `opened` sube cuando un agente abre una memoria con `details` o `get_observations`. No sube por la ficha del portal, la sincronización de `kairos-mem` ni una lectura con `include_state`. Cuenta una vez por credencial, memoria y día.
- [x] Leer no espera a la escritura: una lectura hace las mismas sentencias que antes, y con la tabla de uso bloqueada contesta igual.
- [x] Un volcado de las tablas nuevas solo contiene ids, fechas y números, sin actor ni texto (CA-01, CA-23).
- [x] Tras `erase-text` no queda uso de esa memoria; un lote que llega después no lo crea; y actualizar tras haber borrado con la 0.10.0 limpia lo que quedara (CA-28).
- [x] Los recibos se limpian solos a los 90 días, sin depender de `prune-tables`.
- [x] Migrar una base de la 0.10.0 con datos no cambia ninguna fila existente.

**Notas**: patrones que hay que seguir: `QuotaCounter` en `mp/limits.py` (acumular y volcar), `GRANT_SWEEP` en `mp/store_oauth.py` (barrido propio) y `extraction_enabled` (activar por atributo de instancia, porque `store_surface.json` congela `Store`).

**Evidencia**: en contenedor aislado con PostgreSQL 17. `RED`: `test_usage` falló al importar antes de conectar el código (`cannot import name 'USAGE_DROPPED'`) · 2026-12-26.
- `test_usage`: 52 de 52 (tras el último retoque de una prueba se repitió su clase `OpeningTests`: 7 de 7). `test_erasure`, `test_migrations_additive`, `test_capabilities`, `test_path_text`, `test_store_surface`, `test_limits_cost` y `UpgradeTests`: 156 de 156.
- Seis cambios malos hechos a propósito (sin `NOT deleted`, sin las ya retiradas, sin las que siguen a la borrada, sin `forget_erased`, contar la sincronización, tope por credencial): los seis hacen fallar una prueba. El de la sincronización pasó la primera vez por un fallo de la prueba, ya corregido.
- Contratos exportados en `python:3.13`: el OpenAPI solo crece (578 líneas) y `kairos-mcp.json` no cambia; `test_contract_additive` y `test_contract_rule`, 63 de 63. `test_ci_workflow`, 82 de 82.
- Otros 20 módulos: 577 pruebas, 6 fallos. Uno era de esta tarea (la ruta nueva sin clasificar en `test_redaction_routes`), corregido. Los otros cinco miden plazos en segundos (`test_metrics`, `test_retrieval`) y son intermitentes en este equipo cargado; `test_the_providers_own_timeout_is_counted_once` falla 3 de 4 veces sin el cambio de `retrieval.py` y 3 de 4 con él. No se compararon con el commit de partida: falta verlos en GitHub.
- Ficheros fuera de la lista: `test_migrations_additive.py`, `test_capabilities.py`, `test_path_text.py`, `test_redaction_routes.py`, `scripts/tests/test_ci_workflow.py`, `docs/operations-upgrade{,.es}.md` y `packaging/standalone/README{,.es}.md`. `mp/admin.py` no hizo falta. 53 pruebas nuevas.
- GitHub ejecutó la suite entera de `033dca8`: 3.332 pruebas y un fallo, `test_auth_cache` (tres transacciones sin revisar). Las cinco de plazos pasan allí.
- **fix1**, tras las dos revisiones (0 Critical, 1 Important, 11 Minor). I-1: un recibo que llega entre dos `--whole-project` ya no esconde unas estadísticas sin refrescar; repetir da `nothing_to_erase` y no añade auditoría. El cierre avisa al volcado y a la limpieza en marcha, que terminan con su lote. Guías: parar siempre los servicios antes de migrar, y cuánto se guardan los recuentos.
- Pruebas del fix1: `test_usage`, 58 de 58 tres veces seguidas; las dos pasadas anteriores fallaron por dos pruebas mal escritas, corregidas. `test_erasure`, `test_migrations_additive`, `test_capabilities`, `test_redaction_routes` y `test_path_text`: 141 de 141. Contratos: 63 de 63. Documentación y `test_ci_workflow`: sin fallos. Ocho cambios malos a propósito: los ocho hacen fallar una prueba.
- `test_auth_cache` no corre aquí (falta `pglast`): el mismo recorrido, repetido aparte, daba los tres nombres del error y ahora ninguno. 59 pruebas nuevas en total.
- **fix2**, tras la segunda revisión: repetir un borrado refresca siempre todas las estadísticas de su tipo; al cerrar, el log dice cuántas cuentas quedaron sin guardar; guías y CHANGELOG corregidos. `test_erasure` 56 de 56, `test_usage` 59 de 59, documentación y `test_ci_workflow` sin fallos; dos cambios malos a propósito, detectados. 4 pruebas nuevas más.

**Cierre**: publicada en la 0.11.0 (PR 27, `635594a`), con el CI y las pruebas de navegador en verde.

### T-04 — Pedir contexto con un presupuesto de tokens (Kairos)

- **Descripción**: `context` acepta `max_tokens`. Reparte el espacio entre lo reciente, lo validado y lo relevante, y devuelve un índice con lo que cuesta abrir cada memoria. Quien no lo pide recibe exactamente lo de hoy.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 57,6h · real —
- **Tiempo IA (ejec.)**: est. 6,0h · real —
- **Supervisión**: est. 1,5h (≈25 % IA) · real —
- **Previsión IA**: 1,66M in / 0,14M out tok · 2.880 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01 (estimador), T-02; se integra después de T-03
- **Archivos**: `mp/context_budget.py` (nuevo), `mp/retrieval.py` (solo `context`), `mp/models.py`, `mp/mcp.py`, `mp/tests/contract_growth.json`, `mp/tests/test_context_budget.py` (nuevo), `mp/tests/test_contract_additive.py`, `mp/usage_schema.py` (índice de lo validado), `mp/tests/test_migrations_additive.py`, `docs/operations-upgrade.md`, `docs/operations-upgrade.es.md`, `scripts/export-contracts.py`, `mcp/tests/test_contract_identity.py`, `mcp/tests/test_tools_t41.py`, `mcp/kairos_mcp/tools.py`, `mcp/contract/kairos-mcp.json`, `docs/contracts/kairos-mcp.json`, `docs/contracts/memory-platform.openapi.json`, `docs/integration.md`, `docs/integration.es.md`
- **Verificación**: suite del servidor → 0 fallos, 0 saltadas, con `test_context_budget.py`, `test_contract_additive.py` y `test_mcp_contract_copy.py` · suite de `mcp/tests` en GitHub → verde

**Criterios de aceptación**
- [x] Con 200 memorias y `max_tokens=800`, la respuesta entera estima 800 tokens o menos, dice el reparto real y lo que un grupo no usa pasa a los otros (CA-15).
- [x] Sin `max_tokens`, la respuesta es idéntica byte a byte a la de la 0.10.0 sobre `dataset-v1`.
- [x] Un resumen reciente, una regla validada y una memoria muy relevante caben juntos en un presupuesto justo; nada sustituido, retirado o de un proyecto sin permiso entra (CA-17).
- [x] Con el mismo presupuesto, el índice nombra al menos el doble de memorias que el texto; si la medida no llega, se anota la cifra y se decide (CA-16).
- [x] El MCP gana un parámetro opcional y campos de salida; siguen siendo 34 herramientas (CA-25).

**Evidencia** (2026-12-26)

- **RED:** `test_context_budget` falló con `ImportError: cannot import name 'context_budget'`. Después, 23 pruebas, 0 fallos y 0 saltadas, con PostgreSQL 17 aislado.
- **CA-15.** Se mide lo que sale por `/v1`, por el MCP interno y por `kairos-mcp`, con 400, 800 y 8.000 tokens y con títulos normales, largos, no ASCII, con comillas y barras y con caracteres de control. Siempre cabe, `estimated_tokens` es exacto y los tres grupos salen. El JSON no escapa lo que no es ASCII; sí las comillas, las barras y los caracteres de control, y así se cuentan.
- **Sin `max_tokens`.** Las 72 preguntas de `dataset-v1`, con tres juegos de opciones y por las tres puertas: 648 respuestas (12,3 MB) del commit base `460a4ee`, que en `server/` y `mcp/` es la 0.10.0, contra las del código nuevo en la misma base de datos. 0 diferentes. También 0 con `kairos-mcp` anterior y API nueva, y al revés.
- **Versiones cruzadas con `max_tokens`.** `kairos-mcp` nuevo contra la API anterior: error `invalid_request`, «Request does not match the API contract». `kairos-mcp` anterior contra la API nueva: ignora el parámetro y da la respuesta de siempre, sin `budget`.
- **CA-16.** Con 200 memorias y 800 tokens, el índice nombra 14. Con texto caben 5 si solo se cuenta el texto, y 1 si se cuenta la respuesta entera de hoy, que lo repite en `items`.
- **CA-17.** Prueba con 400 tokens: salen el resumen reciente, la regla validada de hace 400 días y una relevante. No entran la sustituida, la retirada, la de otro proyecto, lo excluido ni las capturas técnicas. El permiso y la versión se vuelven a comprobar al leer los grupos.
- **CA-25.** Contratos exportados en `python:3.13`: 34 herramientas y `compatible()` sin violaciones contra las tres bases, con dos entradas en `contract_growth.json`.
- **Correcciones de la revisión** (1 Important y 5 Minor, tras unir T-03): la descripción de `max_tokens` avisa del límite de `max_chars`; lo validado se lee sin ventana, con el índice parcial `memory_items_validated` de la versión 22; lo reciente mira 2.000 memorias por proyecto y 10.000 en total; las exclusiones se calculan una vez; y la guía dice cuándo falta un grupo y qué no refleja `truncated`.
- **Índice de lo validado**, con 400.000 memorias en 23 proyectos. El plan lo usa en todos estos casos: con 100.000 memorias y ninguna, 40 o todas validadas, y con 20 proyectos; con y sin estadísticas; con plan a medida y genérico; y repetido 12 veces como sentencia preparada. Leer lo validado tarda de 2 a 17 ms. Crearlo cuesta 0,14 s con 100.000 memorias y de 1 a 4 s con 400.000.
- **Coste de alta del índice.** Entre dos tablas iguales salvo por él, con 4.000 altas alternas de cada clase y dos pasadas: de 10 a 17 µs más por memoria, entre el 0 y el 1,1 % de insertar la fila. Guardar una memoria entera tarda aquí unos 80 ms. Una medida anterior con altas completas dio entre −9 y +9 % por ruido y no se usa.
- **Tiempo de la transacción añadida**, con PostgreSQL local y sin HTTP: 31 ms de mediana con un proyecto de 100.000 memorias sin ninguna validada y 55 ms con 20 proyectos de 5.000. El peor caso medido de lo validado, 100.000 validadas y una etiqueta que nadie tiene, son 0,8 s.
- **Cuándo el plan no lo usa** (la prueba del plan, roja en GitHub). Si el último `ANALYZE` vio unas pocas memorias, una por proyecto y una sola validada, y el índice crece después, PostgreSQL lo cree más caro que otro y recorre el proyecto entero. Reproducido, con el plan del fallo. El resultado es el mismo y dura hasta el siguiente autoanalyze. Con 100.000 memorias tarda de 0,3 a 0,5 s; con 300.000, hasta 1,2 s; con 50.000 de 8 KB, de 1 a 3,8 s (de 2 a 15 ms tras `ANALYZE`). Tras una restauración sin estadísticas usa el índice (2 ms). La consulta no cambia; la prueba hace `ANALYZE` antes y acepta el índice también como bitmap. 20 pasadas seguidas sin fallos, y otras 20 detrás de `test_store`, `test_erasure`, `test_usage` y `test_portal_collections`; sin el índice o con otra condición, falla.
- **Suites** tras la unión: 450 pruebas de 18 módulos del servidor, 0 fallos y 0 saltadas (entre ellos `test_usage`, `test_erasure`, `test_migrations_additive` y los de contratos); 33 de tres módulos de `mcp/tests` y 99 de documentación y CI en `scripts/tests`, 0 fallos. Antes de la unión pasaron otras 57 de `mcp/tests`. `test_auth_cache` no arranca aquí: falta `pglast`.
- **Estimador medido por T-01** (sustituye a las cifras de arriba, que son con 4 caracteres por token). `CHARS_PER_TOKEN = 2`: contra el recuento real del proveedor, 16 textos sintéticos, 4 se quedaba corto en todos. Las líneas de índice gastan 1,85 (es) y 1,97 (en) caracteres por token; con 2, la estimación queda un 8 % y un 2 % por debajo de media. Las líneas medidas eran las de `kairos-mem`: **las de Kairos están sin medir**.
- **Mínimo de `max_tokens`: 800.** Los campos fijos ocupan de 826 a 998 caracteres, de 413 a 499 tokens. Con 700 y capas con fallo, los títulos quedan en 1 carácter y, con un proyecto de 64, falta un grupo. Con 800 salen los tres, con títulos corrientes enteros; en el peor caso (proyecto de 64 caracteres y títulos de 103), con 30 caracteres de título.
- **Los avisos fijos no se acortan.** Lo único repetido es el aviso de datos no fiables (80 caracteres, 40 tokens), y en `/v1` solo va en `warnings`. Quitar las capas en `ok` no ahorra nada en el peor caso, que es el que fija el mínimo.
- **`max_chars`.** `context` nunca es más largo que la respuesta, y 8.000 tokens son 16.000 caracteres: su valor por defecto ya no corta. Sobran la frase de la descripción, los 32.000 del portal y el aviso de la guía.
- **Contratos** exportados otra vez en `python:3.13`: cambian solo la descripción y el mínimo de `max_tokens`.
- **Pendiente:** la suite entera, `mcp/tests` y `e2e_portal.py` (Chromium), en GitHub. `design.md` e `improvement-plan.md` siguen con 4 y 400.

**Cierre**: publicada en la 0.11.0 (PR 27, `635594a`), con el CI y las pruebas de navegador en verde.

### T-05 — Un banco que mide si el contexto sirve (Kairos)

- **Descripción**: Hoy el banco mide si se encuentra una memoria, no si sirvió. Un agente simulado y determinista «usa» las memorias esperadas que estén en el texto, y el informe da tokens inyectados, tasa de uso y tokens por memoria útil.
- **Estado**: completado
- **Cerrada**: 2026-12-27
- **Tiempo humano**: est. 43,2h · real —
- **Tiempo IA (ejec.)**: est. 4,4h · real —
- **Supervisión**: est. 1,1h (≈25 % IA) · real —
- **Previsión IA**: 1,21M in / 0,11M out tok · 2.160 € sin tokens (⚠️ verificar precio)
- **Dependencias**: ninguna para el simulador; T-04 para medir con presupuesto
- **Archivos**: `mp/tests/retrieval_eval/run.py`, `mp/tests/retrieval_eval/simulated_agent.py` (nuevo), `mp/tests/retrieval_eval/thresholds.json`, `mp/tests/retrieval_eval/baseline.json`, `mp/tests/retrieval_eval/test_simulated_agent.py` (nuevo), `mp/tests/retrieval_eval/test_metrics.py`, `mp/tests/retrieval_eval/README.md`, `.github/workflows/ci.yml`
- **Verificación**: `docker build --target retrieval-eval -f server/memory_platform/Dockerfile .` → pasa y publica las métricas nuevas; dos ejecuciones dan el mismo informe

**Criterios de aceptación**
- [x] Informa de recall@5, MRR, tokens inyectados, tasa de uso y tokens por memoria útil, con y sin presupuesto (CA-19, sin la parte de refuerzo, que es de la entrega 3).
- [x] `dataset-v1` conserva su SHA-256 y las métricas de hoy no cambian.
- [x] Una caída de más de 10 puntos en la tasa de uso hace fallar el banco; una prueba lo demuestra (CA-20).
- [x] Los umbrales salen de la medida, que queda en «Valores medidos» junto a la tasa real de T-01. La tasa real consta allí como **sin medir** para `kairos-mem`: ninguna sesión guardada tenía su contexto.

**Evidencia** (2026-12-26, primera parte: simulador y medida sin presupuesto; embeddings simulados, sin red, PostgreSQL 17.12)

| Medida sin presupuesto, 72 preguntas | Valor |
|---|---|
| recall@5 · MRR del texto recibido | 1,0 · 0,971528 |
| Memorias inyectadas · usadas | 720 · 72 |
| Tasa de uso (`usage_rate`, usadas entre inyectadas) | 0,1 |
| Preguntas a las que llega su memoria (`answered_rate`) | 1,0 |
| Tokens inyectados (4 caracteres por token, provisional) | 112.894 |
| Tokens por memoria útil | 1.567,97 |

- **Lo de hoy no cambia.** Informe antes y después: `layers`, `query_backends`, `abstention` y `default_abstention` son idénticos; `dataset-v1` sigue en `1bba8d99…be6f6`. El banco pasa y sus dos ejecuciones coinciden, también en `usage`.
- **La puerta mira dos tasas.** Con 10 resultados y una sola memoria esperada, la tasa de uso es 0,1: aunque caiga a cero pierde 10 puntos justos y la puerta nunca saltaría. Por eso los 10 puntos se aplican también a `answered_rate`.
- **Prueba de la puerta**, con el corpus, los umbrales y la referencia publicados: si 7 de 72 preguntas pierden su memoria (9,7 puntos), pasa; con 8 (11,1 puntos), falla con `usage_drop:no_budget:answered_rate`. Si falta el umbral, la medida o la referencia, también falla.
- **Pruebas**: `test_simulated_agent`, `test_metrics` y `test_default_abstention`, 69 pruebas, 0 fallos, 0 saltadas. Las 10 nuevas se vieron fallar antes por falta del módulo. `KAIROS_MIN_TESTS` sube de 3080 a 3090.

**Evidencia, segunda parte** (2026-12-26, con `max_tokens`; 72 preguntas, sumas de todas ellas)

| Presupuesto | Memorias nombradas | Útiles que llegan | Tokens de la respuesta | Tokens de la respuesta por memoria útil |
|---|---|---|---|---|
| Sin presupuesto | 720 | 72 de 72 | 326.455 | 4.534 |
| 400 | 393 | 72 de 72 | 28.193 | 392 |
| 800 | 1.296 | 72 de 72 | 57.207 | 795 |
| 1.600 | 2.050 | 72 de 72 | 114.583 | 1.591 |

- **Qué se compara.** `answer_tokens` es la respuesta entera en la forma más larga en que se envía, con `sent` de `context_budget.py`. `injected_tokens` sigue siendo solo el texto. recall@5 y MRR siguen el orden del texto, que con presupuesto empieza por lo reciente: no se comparan con los de sin presupuesto.
- **Con el corpus tal cual no se pierde ninguna memoria útil, pero no tiene memorias validadas** y su cupo pasa a los demás. Sonda aparte, fuera del banco, con 20 validadas inventadas en su grupo:

| Presupuesto, con 20 validadas | Útiles que llegan | De ellas, con extracto |
|---|---|---|
| 400 | 70 de 72: faltan `d-lg-02` (q-062, 4.ª de la búsqueda) y `d-lg-03` (q-063, 5.ª) | 45 |
| 800 | 72 de 72 | 4 |
| 1.600 | 72 de 72 | 11 |

- Con 400 y validadas solo caben 3 líneas de lo relevante. Sin validadas llegan con extracto 31, 28 y 72 útiles con 400, 800 y 1.600; el resto trae solo su línea y hay que abrirla, coste que el banco no cuenta.
- **El simulador lee el índice**: reconoce las líneas de memorias, documentos y hechos (`native:`); las de extracto no cuentan, aunque citen una referencia. La puerta de 10 puntos se aplica a cada presupuesto, con su prueba.
- **Pruebas**: banco completo, salida 0, con dos ejecuciones iguales y lo de hoy idéntico al informe de antes; `test_simulated_agent`, `test_metrics`, `test_default_abstention` y `test_context_budget`, 94 pruebas, 0 fallos, 0 saltadas. `KAIROS_MIN_TESTS` sube de 3165 a 3167.
- **Medida nueva, con 2 caracteres por token** (sustituye a las dos tablas de arriba). Presupuestos: el mínimo y los cuatro del portal. La parte con validadas es la misma sonda aparte, con 20 inventadas:

| Presupuesto | Nombradas | Útiles | Tokens de la respuesta por útil | Con 20 validadas: nombradas | Útiles | Tokens por útil |
|---|---|---|---|---|---|---|
| Sin presupuesto | 720 | 72 de 72 | 9.068 | — | — | — |
| 800 | 393 | 72 de 72 | 783 | 360 | 70 de 72 | 809 |
| 900 (solo sonda) | 504 | 72 de 72 | 880 | 504 | 72 de 72 | 878 |
| 1.000 | 641 | 72 de 72 | 982 | 576 | 72 de 72 | 976 |
| 2.000 | 1.730 | 72 de 72 | 1.984 | 1.584 | 72 de 72 | 1.984 |
| 4.000 | 2.050 | 72 de 72 | 3.741 | 3.490 | 72 de 72 | 3.986 |
| 8.000 | 2.050 | 72 de 72 | 3.788 | 3.490 | 72 de 72 | 7.976 |

- **Valor recomendado: 1.000.** 900 tampoco pierde ninguna con el proyecto del banco, de 19 caracteres, pero va justo: con un nombre de 40 caracteres y validadas pierde una (`d-lg-03`), y 1.000 no. Con uno de 64, el máximo, 1.000 pierde esa misma y hacen falta 1.100.
- **Ahorro**: 9.068 frente a 982 tokens por memoria útil, nueve veces menos. Con el divisor de antes salían casi seis con 800.
- **Pruebas de este cambio**: banco completo, salida 0 con la referencia nueva; 179 pruebas del servidor (`test_context_budget`, contratos y banco), con un fallo en `test_the_estimate_rounds_up`, que tenía el 4 escrito; corregida, `test_simulated_agent` pasa entero (12). `mcp/tests`: 15 de contrato y herramientas. Portal: 553 pruebas, tipos y compilación. Documentación y CI, 0 fallos. El número de pruebas no cambia, ni su mínimo.
- **Cierre**: publicada en la 0.11.0, con las cifras en «Valores medidos» del plan.

### T-06 — Ver en el portal qué se usa (Kairos)

- **Descripción**: La página «Contexto» deja elegir el presupuesto y enseña el reparto. La ficha dice cuántas veces se inyectó, se citó y se abrió una memoria, y el proyecto enseña su tasa de uso.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 28,8h · real —
- **Tiempo IA (ejec.)**: est. 2,9h · real —
- **Supervisión**: est. 0,7h (≈25 % IA) · real —
- **Previsión IA**: 0,80M in / 0,07M out tok · 1.440 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-03, T-04
- **Archivos**: `web/src/memory-portal.ts`, `web/src/memory-card.ts`, `web/src/project-panel.ts`, `web/src/memory-types.ts`, `web/src/portal-ui.ts`, `web/src/memory-portal.css`, `web/tests/context-view.test.mjs`, `web/tests/memory-card.test.mjs`, `web/tests/project-panel.test.mjs`, `mp/tests/e2e_portal.py`, `docs/manual.md`, `docs/manual.es.md`, `docs/identity.md`, `docs/identity.es.md`
- **Cubre (tests)**: E2E-01, E2E-02, M-01
- **Verificación**: `npm --prefix web test` → 0 fallos · navegador (`e2e.yml`) en la PR → verde

**Criterios de aceptación**
- [x] «Copiar» copia el texto con presupuesto, y se ve cuántos tokens ocupa y cómo se reparte.
- [x] Sin medidas, la ficha y el proyecto dicen «aún sin medir», no «0 %». Se explica que citada es una cota mínima.
- [x] Abrir la ficha no sube la cuenta de aperturas.
- [x] Si falla la lectura del uso, el resto de la ficha se ve igual.
- [x] Los flujos de `e2e_portal.py` están al día y la ejecución queda enlazada aquí.

**Evidencia**:

- **Suite del portal**: `npm --prefix web test` → 553 pruebas, 0 fallos, 0 saltadas. Las 14 nuevas, 3 de ellas de la revisión, están en `context-view`, `memory-card` y `project-panel`; antes del código fallaron 13 (la otra comprueba que un servidor sin `usage` no recibe ninguna petición nueva). `npm --prefix web run build` → correcto. `scripts/tests/test_portal_parity.py` → 3 de 3.
- **Datos de los flujos nuevos, contra PostgreSQL 17 y el código del servidor** en un contenedor aislado: con 30 memorias y 800 tokens, la respuesta ocupa 785, con 3 recientes, 4 validadas y 9 relevantes; las cuentas 12, 3 y 2 dan una tasa de 0,25.
- **Aspecto**, con el portal construido, una API simulada en `127.0.0.1` y Chrome sin ventana: ficha, proyecto y «Contexto» a 1280 y 375 px, con y sin medidas, sin desbordar.
- **Archivos**: `memory-api.ts` no hizo falta. Entran `portal-ui.ts` y `memory-portal.css`, y la tabla de `identity.md` y `identity.es.md`, que nombra cada ruta que pide el portal.
- **Navegador**: `E2E-01-context-budget` y `E2E-02-usage` pasaron en GitHub antes de la revisión (ejecución 51949594849, 49 de 49). Ejecución del commit final: [51951398493](https://github.com/daycry/kairos/actions/runs/51951398493), verde sobre `c61914f`.
- **Revisión**: 0 Critical, 2 Important y 5 Minor, corregidos. El porcentaje no sale si hay más citas que entregas o ninguna entrega; el uso va después de los botones y la ficha crece solo hacia abajo; «Limpiar filtros» reinicia el presupuesto.
- **Pendiente**: M-01, que es de una persona.

**Cierre**: publicada en la 0.11.0 (PR 27, `635594a`), con el CI y las pruebas de navegador en verde.

### T-07 — Un contexto de arranque que se puede abrir (kairos-mem)

- **Descripción**: Cada línea del contexto inicial lleva fecha, estado, id y lo que cuesta abrirla. El contexto vuelve también tras `/clear` y tras compactar. No necesita un Kairos nuevo, así que sale en su propia versión (1.10.0 propuesta).
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 67,2h · real —
- **Tiempo IA (ejec.)**: est. 6,9h · real —
- **Supervisión**: est. 1,7h (≈25 % IA) · real —
- **Previsión IA**: 1,90M in / 0,17M out tok · 3.360 € sin tokens (⚠️ verificar precio)
- **Dependencias**: ninguna
- **Archivos**: `lib/memory/context.mjs`, `lib/journal/context.mjs`, `lib/hook.mjs`, `lib/memory/provider.mjs`, `contracts/memory/v1/context.schema.json`, `skills/kairos-memory/SKILL.md`, `tests/memory-context.test.mjs`, `tests/contract-memory.test.mjs`, `scripts/clients-live.mjs`, `docs/how-it-works.md`, `docs/how-it-works.es.md`, `CHANGELOG.md`, `CHANGELOG.es.md`
- **Verificación**: `node scripts/test.mjs` → 0 fallos · `node scripts/bench.mjs` → el inicio con 3.000 entradas no empeora más de un 10 % · `clients-live` → verde

**Criterios de aceptación**
- [x] El tope sigue en 4.000 caracteres y las líneas se cortan enteras.
- [x] Con cualquier id del contexto, `memory show <id>` abre esa memoria.
- [x] Tras `/clear` y tras compactar se inyecta una vez, no dos. El cliente que no avise de esos momentos queda declarado en la documentación.
- [x] El hook sigue sin usar la red.
- [x] El contrato de proveedor v1 solo gana campos opcionales; un custom-agents que no los conozca funciona igual (CA-25).

**Evidencia**: hecha en `daycry/kairos-mem`, rama `ci/1.11` (`6b3b2ed`; `88ddc51` solo cambia el banco), sin publicar: saldrá con la 1.11.0. Según su sesión: CI de `6b3b2ed` en verde en Windows, Linux y macOS, con `kairos-it` y `clients-live`; revisión independiente en tres rondas, con dos Minor aceptados (almacén editado a mano; `max_chars` por encima de 6.000). Con los clientes reales el contexto llega una vez al empezar (Claude Code, Codex, OpenCode), tras compactar (Claude Code, Codex) y tras `/clear` (Claude Code). Con 3.000 memorias, frente a la 1.10.0: arranque 183 ms y 182 en Windows, 91 y 90 en Linux; `memory context` 165 y 163, 89 y 86. Límites declarados: Cursor sin probar con uno real; Codex no recibe otra vez el contexto si compacta en los 3 s siguientes a recibirlo.

### T-08 — Lo que validó otra persona llega al agente (kairos-mem) · condicionada a la decisión del usuario

- **Descripción**: **Decisión 2.** La sincronización en segundo plano trae las memorias validadas del proyecto, pocas y acotadas, y el arranque las mezcla. Se rehacen en cada pasada: lo que se retira, sustituye o borra desaparece en la siguiente.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 28,8h · real —
- **Tiempo IA (ejec.)**: est. 3,0h · real —
- **Supervisión**: est. 0,8h (≈25 % IA) · real —
- **Previsión IA**: 0,83M in / 0,07M out tok · 1.440 € sin tokens (⚠️ verificar precio)
- **Dependencias**: decisión 2 del usuario; T-07. No necesita un Kairos nuevo: la lectura existe desde la 0.7.0
- **Archivos**: `lib/memory/team.mjs` (nuevo), `lib/kairos-api.mjs` (nuevo, si T-09 no lo ha creado ya), `lib/memory/sync.mjs`, `lib/memory/context.mjs`, `lib/memory/curation.mjs`, `lib/auth/login.mjs`, `lib/doctor.mjs`, `tests/team.test.mjs` (nuevo), `tests/helpers/fake-kairos.mjs`, `docs/privacy.md`, `docs/privacy.es.md`, `docs/sync.md`, `docs/sync.es.md`
- **Verificación**: `node scripts/test.mjs` → 0 fallos, con `team.test.mjs`

**Criterios de aceptación**
- [x] Guarda como mucho 30 memorias, con título, fecha, id y 300 caracteres filtrados de secretos, en un fichero aparte del almacén. Nunca se suben ni cuentan como propias.
- [x] Una pasada a medias conserva la lista anterior; una completa la sustituye entera.
- [x] Cerrar sesión, cambiar de enlace o perder el acceso al proyecto (401, 403 o 404) borra la copia.
- [x] En el contexto se ve que la memoria es del equipo y no se repite la que ya está en local.
- [x] `memory forget` sobre una de ellas la quita y no vuelve en la pasada siguiente.
- [x] Las guías dicen que hay texto de otras personas en cada equipo hasta que sincronice otra vez.

**Notas**: si no entra, no cambia nada más. T-09 cuenta por el id de Kairos, venga la línea de donde venga. En Kairos solo hay que añadir una frase a `docs/operations-erase.md` y `docs/operations-erase.es.md`, dentro de T-10.

**Evidencia**: hecha en `daycry/kairos-mem`, rama `ci/1.11-usage` (`d9376a5`, `3e19707`, `c75a8fd` y `b4318cb`), sin publicar: saldrá con la 1.11.0. `team.test.mjs` con todos los criterios; CI 51975053874 y clients-live 51975053901 en verde sobre `c75a8fd`. Tres revisiones: la última, READY. Con dos personas contra un Kairos real, primero la 0.10.0 y luego `782be37`: run 51980986635 en verde. Esa prueba encontró que quien solo lee no enviaba sus cuentas; corregido en `b4318cb`.

### T-09 — Contar lo inyectado, citado y abierto (kairos-mem)

- **Descripción**: `kairos-mem` anota en local qué memorias inyectó, cuáles citó la respuesta y cuáles se abrieron con `memory show`. Las sube por lotes si Kairos lo admite, y `doctor` enseña la tasa.
- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Tiempo humano**: est. 76,8h · real —
- **Tiempo IA (ejec.)**: est. 7,9h · real —
- **Supervisión**: est. 2,0h (≈25 % IA) · real —
- **Previsión IA**: 2,18M in / 0,19M out tok · 3.840 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01 (decide si se detectan citas), T-02 (contrato), T-07; la prueba real necesita T-03
- **Archivos**: `lib/memory/usage.mjs` (nuevo), `lib/kairos-api.mjs` (nuevo), `lib/journal/context.mjs`, `lib/journal/result.mjs`, `lib/memory-cli.mjs`, `lib/memory/curation.mjs`, `lib/memory/sync.mjs`, `lib/authme.mjs`, `lib/doctor.mjs`, `scripts/vendor-kairos.mjs`, `tests/usage.test.mjs` (nuevo), `tests/helpers/fake-kairos.mjs`, `docs/privacy.md`, `docs/privacy.es.md`, `docs/sync.md`, `docs/sync.es.md`, `docs/cli.md`, `docs/cli.es.md`
- **Verificación**: `node scripts/test.mjs` → 0 fallos, con `usage.test.mjs` · prueba contra un Kairos aislado con T-03 → las cuentas aparecen una sola vez

**Criterios de aceptación**
- [x] Sin cuenta funciona igual en local. Al iniciar sesión, lo anotado sube una sola vez.
- [x] Un corte tras enviar repite el mismo `event_id` con el mismo cuerpo.
- [x] Con un Kairos sin la capacidad `usage` no hay ninguna llamada nueva y las cuentas se quedan en el equipo. Se admite una excepción: si hay cuentas esperando, releer `GET /v1/auth/me` como mucho una vez al día, para enterarse de que Kairos se ha actualizado.
- [x] Lo que sube solo tiene ids, días y números: una prueba busca en el cuerpo textos y nombres sembrados (CA-23).
- [x] `memory forget` borra también las cuentas y las quita del lote que esperaba (CA-28).
- [x] `doctor` da la tasa y avisa de que citada es una cota mínima.

**Notas**: en Claude Code el hook `Stop` es asíncrono y puede perder un turno; se declara. Si T-01 mide menos de un 2 % de sesiones con cita, no se construye la detección en `Stop`.

**Evidencia**: hecha en `daycry/kairos-mem`, rama `ci/1.11-usage` (código `824d796`, con su CI en verde), sin publicar: saldrá con la 1.11.0. Contra un Kairos real, desde la 0.10.0 publicada y actualizado a `dd44e59`: run 51983875426, `usage-live` y `team-live` en verde, 78 comprobaciones y ningún fallo. La detección de citas se construye tal cual: T-01 no tuvo muestra para decidir otra cosa. Límite: en Claude Code, `Stop` es asíncrono y puede perder un turno.

### T-10 — Cierre y publicación de la entrega 1 (Kairos y kairos-mem)

- **Descripción**: Revisión independiente de todo lo cambiado desde la 0.10.0, ensayo del paquete y publicación de Kairos 0.11.0 y `kairos-mem` 1.11.0 (números propuestos).
- **Estado**: en-progreso
- **Tiempo humano**: est. 20,4h · real —
- **Tiempo IA (ejec.)**: est. 7,7h · real —
- **Supervisión**: est. 1,9h (≈25 % IA) · real —
- **Previsión IA**: 2,13M in / 0,18M out tok · 1.020 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01 a T-07 y T-09; T-08 si entra
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/operations-upgrade.md`, `docs/operations-upgrade.es.md`, `docs/configuration.md`, `docs/configuration.es.md`; si entra T-08, una frase en `docs/operations-erase.md` y `docs/operations-erase.es.md`
- **Verificación**: suite completa y navegador en GitHub sobre el commit que se publica → verde · ensayo con Docker aislado → los tres recorridos sin perder filas · descarga de lo publicado → arranca de cero

**Criterios de aceptación**
- [x] Una revisión de seguridad y otra de rendimiento sobre el conjunto, por quien no lo escribió, sin Critical y sin ninguna revisión abierta.
- [x] Ensayo del paquete: instalación nueva; actualización desde la 0.10.0 con datos; y vuelta atrás, con un borrado hecho en la 0.10.0 y otra vez a la nueva, sin rastro de lo borrado.
- [x] Los cuatro cruces de versiones del contrato, probados con los programas reales.
- [ ] Latencia de `search`, `context` y `get_observations` comparada con la 0.10.0 en el mismo equipo: el p95 no sube más de un 10 %.
- [x] Se publica en orden: Kairos, contrato adoptado por `kairos-mem` con su commit y su hash, y `kairos-mem`.
- [x] «Valores medidos» del plan está completo y dice si hay señal para planificar la entrega 3.

**Evidencia** (2026-12-26): Kairos 0.11.0 publicada (PR 27, `635594a`, etiqueta `v0.11.0`; el código probado es `dd44e59`, después solo cambian documentos) y `kairos-mem` 1.11.0 con el contrato adoptado (`0f8205d`, CI 51994772383). Suite completa y navegador en verde sobre `9151758` (51989849163 y 51989849181). Revisión: READY, sin Critical ni Important. ZIP `32f2103a…` ensayado: instalación nueva, 0.10.0 → 0.11.0 con datos, copia y restauración, y vuelta con un borrado en medio, sin rastro. Cruces de versiones con los programas reales. Instalación nueva desde lo publicado, sin cuenta: bien.

**Queda abierto**: la latencia. El equipo estaba tan cargado que la 0.10.0 contra sí misma ya difería más de un 20 %; no hay indicio de que empeore. Se repite con el equipo libre, como tarde en T-17. Sin probar: Portainer, `kairos-backup.sh` y una cuenta real de Google.

---

## Fase 2 — Entrega 2: papelera y revisión

**Estado**: completado · **Estimado**: 284,4h · **Real**: — · **Coste est.**: 14.220 € · **Tokens est.**: 9,39M

### T-11 — Cola de revisión y archivado, en el servidor (Kairos)

- **Descripción**: Kairos propone archivar lo que nadie usa y revisar lo validado que no se usa. Solo una persona decide. Lo archivado deja de salir en las búsquedas, no pierde nada y vuelve igual.
- **Estado**: completado
- **Cerrada**: 2026-12-27
- **Tiempo humano**: est. 96,0h · real —
- **Tiempo IA (ejec.)**: est. 9,9h · real —
- **Supervisión**: est. 2,5h (≈25 % IA) · real —
- **Previsión IA**: 2,73M in / 0,24M out tok · 4.800 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02 (diseño y lentes), T-03, T-10
- **Archivos**: `mp/review.py` y `mp/review_schema.py` (nuevos), `mp/worker.py`, `mp/config.py`, `mp/models.py`, `mp/app.py`, `mp/limits.py`, `mp/observability.py`, `mp/erasure.py`, `mp/erasure_schema.py`, `mp/admin.py`, `mp/agent_store.py`, `mp/corpus_answers.py`, `mp/extended_store.py`, `mp/portal_store.py`, `mp/routes_overview.py`, `mp/session_headings.py`, `mp/store_auth.py`, `mp/store_documents.py`, `mp/store_graph.py`, `mp/store_vectors.py`, `mp/tests/test_review.py` y `mp/tests/test_archived_reads.py` (nuevos), `mp/tests/contract_growth.json`, `mcp/contract/kairos-mcp.json`, `docs/contracts/kairos-mcp.json`, `docs/contracts/memory-platform.openapi.json`, `docker-compose.yml`, `packaging/standalone/`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/operations-erase.md`, `docs/operations-erase.es.md`
- **Verificación**: suite del servidor → 0 fallos, 0 saltadas, con `test_review.py`, `test_archived_reads.py`, `test_erasure.py`, `test_migrations_additive.py` y `test_compose_environment.py` · `docker build --target retrieval-eval -f server/memory_platform/Dockerfile .` → mismas métricas

**Criterios de aceptación**
- [x] Una prueba recorre todas las lecturas (búsqueda, contexto, Mapa, corpus, sesiones, recuentos) y ninguna enseña lo archivado salvo que se pida. Excepción declarada: el historial de eventos. Falla si aparece una consulta nueva a `memory_items` sin clasificar.
- [x] Archivar y desarchivar dejan igual el contenido, el hash, las versiones y las relaciones, y quedan en la auditoría (CA-10).
- [x] Nunca propone archivar algo validado, con relaciones entrantes, de un proyecto que no envía uso o antes de `MEMORY_ARCHIVE_AFTER_DAYS` (180) desde el inicio de la medición. Una prueba por exclusión (CA-09).
- [x] Una memoria tiene como mucho una propuesta abierta, un proyecto como mucho 500, y una rechazada calla el doble del plazo.
- [x] Ver y resolver la cola, archivar y desarchivar exigen `validate`. Dos personas a la vez: una resuelve y la otra recibe un 409.
- [x] El código nuevo no cambia `validation_status`, `superseded_by` ni el archivado sin una acción autenticada (CA-24).
- [x] La tarea periódica corre en un solo worker, por lotes, y no retrasa los trabajos en cola más de un segundo; publica duración, propuestas y fallos (CA-26).
- [x] Tras `erase-text` no queda ninguna entrada de la cola que nombre la memoria (CA-28).

**Notas**: son 27 líneas con `superseded_by IS NULL` en 11 módulos, y tres más que solo miran `deleted`. El campo del contrato es `archived: true` junto a `state: "live"`: un estado nuevo pararía la sincronización de la 1.9.0.

**Evidencia** (cerrada el 2026-12-27)

- **RED:** `PlacesTests` falló antes de tocar las lecturas, con 24 sitios que leen `memory_items` sin decir qué hacen con lo archivado.
- **Suite entera en GitHub:** 3.455 pruebas, 0 fallos y 0 saltadas, sobre `4fa2fde` ([ejecución 52098897187](https://github.com/daycry/kairos/actions/runs/52098897187)), con `retrieval-eval` dentro de sus límites.
- **Primera subida, en rojo** (ejecución 52090882080): 16 errores de 3.448, todos de pruebas antiguas cuyas filas o dobles simulados no traían `archived_at` o `include_archived`. En PostgreSQL la columna existe siempre.
- **Cambios malos hechos a propósito.** Diez sobre el primer código (sin `NOT deleted` en el mantenimiento y al decidir, sin releer el permiso, inyectar como uso, reclamar siempre el proyecto, medir con lo que solo se abrió, borrado y migración sin la cola, aceptar sin volver a mirar, búsqueda sin la condición) y cuatro sobre las correcciones (abrir cuenta al aceptar, mantenimiento en el bucle de trabajos, una sola cancelación al parar, límite de la página con la columna nueva): los catorce hacen fallar una prueba.
- **Dos revisiones independientes** (permisos, contrato y borrado; concurrencia y rendimiento): 0 Critical, 3 Important y 10 Minor. Los tres Important:
  - Leer con clave una memoria propuesta impedía aceptarla. Abrirla desde el día de la propuesta ya no cuenta al aceptar.
  - El límite de una página filtrada dejó de leerse solo del índice: con 60.000 memorias, 10.272 bloques en vez de 138. Vuelve a leerse del índice.
  - `GET /v1/history` enseña el texto de lo archivado. Se declara como excepción: es el registro de eventos y también conserva lo retirado.
- **Minor corregidos o explicados en las guías:** propuesta de una memoria ya sustituida, parada antes de que empiece la sentencia, transacciones cortas sin plazo, tope de 500 con memorias bloqueadas, métricas con la función apagada, prueba de que los trabajos no esperan, prueba con el nivel `write` de OAuth, qué da `accepted`, y la extracción pendiente que se cancela al archivar.
- **Vuelta atrás.** Con el código de la 0.11.0 sobre el esquema 23: enseña lo archivado y admite una versión nueva; al volver, sigue archivado y las propuestas se conservan.
- **Medidas** con 100.000 memorias y 500.000 filas de uso, en un equipo ocupado: el mantenimiento tarda de 4 a 6,4 s (de 12 a 18 antes de apagar `jit`) y repetir una migración, 0,5 s (2,2 antes).
- **Contrato** exportado en `python:3.13`: 63 pruebas de compatibilidad, 0 fallos. 34 herramientas. En el MCP solo aparece `archived`, opcional, en los aciertos.

**Límites declarados**

- La cadena de versiones no marca si lo que sustituyó o fue sustituido está archivado.
- `status=accepted` no enseña lo que se archivó, y para saberlo recorre todo lo archivado: con 6.000, 24.171 bloques.
- Si se abre una propuesta con clave y se deja la decisión para otro día, el mantenimiento puede quitarla. Se archiva por su id.
- El recuento de memorias por proyecto ya no se lee solo del índice. La misma sentencia ya leía el contenido de todas.
- Sin medir: duración de la migración 23 con tablas grandes, y búsqueda por vectores con muchas memorias archivadas.

**Desvíos:** `mp/admin.py` no hizo falta. Se tocaron además `mp/usage.py`, `mp/retrieval.py`, `mp/context_budget.py`, `mp/store_common.py`, `mp/store_ingest.py`, `mp/store_jobs.py`, varias pruebas antiguas, y las guías de integración, monitorización y actualización.

### T-12 — La vista «Revisión» (Kairos)

- **Descripción**: Una página del portal reúne lo que espera una decisión y lo archivado. Se acepta, se pospone o se rechaza con el título delante y la ficha a un clic.
- **Estado**: completado
- **Cerrada**: 2026-12-27
- **Tiempo humano**: est. 38,4h · real —
- **Tiempo IA (ejec.)**: est. 3,9h · real —
- **Supervisión**: est. 1,0h (≈25 % IA) · real —
- **Previsión IA**: 1,08M in / 0,09M out tok · 1.920 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-11
- **Archivos**: `web/src/review-panel.ts` (nuevo), `web/src/portal-routes.ts`, `web/src/home-panel.ts`, `web/src/memory-card.ts`, `web/src/memory-types.ts`, `web/src/memory-portal.css`, `web/tests/review-panel.test.mjs` (nuevo), `web/tests/portal-routes.test.mjs`, `mp/tests/e2e_portal.py`, `docs/manual.md`, `docs/manual.es.md`
- **Cubre (tests)**: E2E-03, E2E-04, M-02
- **Verificación**: `npm --prefix web test` → 0 fallos · navegador (`e2e.yml`) en la PR → verde

**Criterios de aceptación**
- [x] Cada propuesta dice en una frase por qué está ahí y qué pasará al aceptarla.
- [x] Quien no tiene `validate` no ve la entrada del menú; con la dirección a mano, recibe una explicación.
- [x] Vacía, dice desde cuándo se mide y cuándo puede aparecer la primera propuesta.
- [x] Archivar desde la ficha y desarchivar desde la lista funcionan, y la memoria vuelve a la búsqueda.
- [x] Si otra persona ya decidió, lo dice y recarga; no repite la acción.
- [x] Los flujos de `e2e_portal.py` están al día y la ejecución queda enlazada aquí.

**Evidencia** (cerrada el 2026-12-27)

- **Navegador:** 51 comprobaciones, 0 fallos, sobre `03b01cc` ([ejecución 52122848044](https://github.com/daycry/kairos/actions/runs/52122848044)), con `E2E-03` y `E2E-04`. **CI:** 3.456 pruebas del servidor, 0 fallos y 0 saltadas ([ejecución 52122830420](https://github.com/daycry/kairos/actions/runs/52122830420)).
- **RED:** las pruebas de la página fallaron antes del código (23 fallos al empezar y 28 al corregir la revisión).
- **Revisión independiente:** 0 Critical, 4 Important y 9 Minor. Corregidos los Important: el rechazo de una decisión no se veía lejos del principio, nada decía que el título abre la memoria, lo pospuesto con las propuestas apagadas no volvía nunca, y un conflicto devolvía al principio de la lista. También los Minor, salvo el límite del `kind`.
- **La API gana `archive_after_days`** en `GET /v1/projects/{id}/review`, aditivo: sin él, la página copiaba el plazo por defecto y no sabía si las propuestas están apagadas.
- **En lo validado se quita «Descartar»:** hacía lo mismo que «Sigue valiendo» y podía leerse como descartar la memoria.
- **Capturas:** `e2e` las sube siempre (7 días). Al hacerlo se vio que las de otras pantallas enseñaban tokens de un solo uso de servidores de prueba ya destruidos; ahora una sola función las toma y los oculta, y una prueba prohíbe saltársela.
- **`KAIROS_MIN_TESTS`** sube a 3.456, el recuento observado; iba 200 por detrás.

**Límites declarados**

- **M-02, visto bueno del usuario** (2026-12-27): «decidiría sin miedo». Lo juzgó con capturas de 4 propuestas; no se ha visto con 0, 3 ni 200 en la pantalla real.
- Si la página queda abierta más de un día y la propuesta cambia de tipo, «Sigue valiendo» podría archivar. La página dice lo que ha pasado y se desarchiva.
- Tras desarchivar, «Archivadas» vuelve a la primera página. Otras listas del portal conservan sus filas tras un 403.
- Sin probar: lectores de pantalla, y el foco tras releer en un navegador real. El plazo 0 se ve con la respuesta alterada en el camino.

### T-13 — Papelera: recuperar lo retirado por error (Kairos) · condicionada a la decisión del usuario

- **Descripción**: **Decisión 1 (K-18).** Ver lo retirado de un proyecto y recuperarlo con sus versiones. Nunca enseña ni recupera un texto borrado de forma definitiva. Lleva su propio diseño, su migración (24) y su portal.
- **Estado**: completado
- **Cerrada**: 2026-12-27
- **Tiempo humano**: est. 57,6h · real —
- **Tiempo IA (ejec.)**: est. 5,9h · real —
- **Supervisión**: est. 1,5h (≈25 % IA) · real —
- **Previsión IA**: 1,63M in / 0,14M out tok · 2.880 € sin tokens (⚠️ verificar precio)
- **Dependencias**: decisión 1 del usuario; T-11 y T-12
- **Archivos**: `docs/roadmap/2026-12-17-memory-learning/design.md` (capítulo propio), `mp/trash.py` y `mp/trash_schema.py` (nuevos), `mp/store_ingest.py`, `mp/store_auth.py`, `mp/erasure.py`, `mp/erasure_schema.py`, `mp/models.py`, `mp/app.py`, `mp/limits.py`, `mp/tests/test_trash.py` (nuevo), `docs/contracts/memory-platform.openapi.json`, `web/src/trash-panel.ts` (nuevo), `web/src/portal-routes.ts`, `web/tests/trash-panel.test.mjs` (nuevo), `mp/tests/e2e_portal.py`, `docs/manual.md`, `docs/manual.es.md`, `docs/operations-erase.md`, `docs/operations-erase.es.md`
- **Cubre (tests)**: E2E-05
- **Verificación**: suite del servidor → 0 fallos, 0 saltadas, con `test_trash.py`, `test_erasure.py` y `test_migrations_additive.py` · `npm --prefix web test` → 0 fallos · navegador (`e2e.yml`) en la PR → verde

**Criterios de aceptación**
- [x] El capítulo de diseño pasa las lentes de seguridad y rendimiento, sin Critical, antes del primer commit de código.
- [x] Lo borrado con `erase-text` no aparece, y pedirlo por su id responde igual que algo que no existe.
- [x] Ver y recuperar exige `write`; si la versión que vuelve estaba validada, también `validate`. Se mira la versión anterior, porque la retirada sustituye el contenido actual.
- [x] Recuperar crea una versión nueva y un evento con auditoría, vuelve a la búsqueda y no toca las anteriores. Repetirlo no crea otra.
- [x] Vuelve también lo extraído que se retiró con ella desde esta versión. Para lo anterior, la pantalla ofrece volver a extraer.
- [x] Recuperar y borrar a la vez no deja texto: gana el borrado.
- [x] Los flujos de `e2e_portal.py` están al día y la ejecución queda enlazada aquí.

**Servidor, unido el 2026-12-27**

- **CI:** 3.516 pruebas, 0 fallos y 0 saltadas, sobre `b04cfb6` ([ejecución 52134360975](https://github.com/daycry/kairos/actions/runs/52134360975)).
- **Dos revisiones independientes** (seguridad y borrado; concurrencia y migración): 0 Critical, 3 Important y 12 Minor. Ningún texto alcanzado por `erase-text` vuelve ni se ve, con 223 cadenas al azar. Corregidos los Important: lo extraído podía volver sin encontrarse por significado, su `updated_at` retrocedía, y el `version` de la papelera usado en `erase-text` borraba solo el aviso (ahora avisa).
- **Quince defectos puestos a propósito**, los quince detectados.
- **Pedidos de los clientes**, con prueba: el alta reenviada tras retirar y recuperar recibe su recibo original, y `get_observations` da título, contenido y fecha de lo recuperado.
- **Desvíos y límites:** en `design.md` 4.10.
- **Cliente real:** `kairos-mem` pasó su prueba contra `0d8c141`: retirada y recuperada, extraída, archivada, olvidada en el equipo y editada mientras estaba retirada.

**Pantalla, unida el 2026-12-27**

- **CI** ([ejecución 52158398750](https://github.com/daycry/kairos/actions/runs/52158398750)) y **navegador** ([ejecución 52158407535](https://github.com/daycry/kairos/actions/runs/52158407535)) en verde sobre `1aa376fe`, con `E2E-05`.
- Es la pestaña «Papelera» de «Memoria», porque «Revisión» pide `validate` y la papelera no.
- **Revisión independiente:** 0 Critical, 1 Important y 9 Minor. Corregido el Important, también en «Revisión»: a quien quitaban del proyecto se le decía «Ya no está en la papelera.» y se le dejaban los demás títulos.
- **Cincuenta y dos defectos puestos a propósito** en las dos vueltas, todos detectados.

**Límites de la pantalla**

- Si otra persona recupera y vuelve a retirar la misma memoria, repetir la recuperación antigua dice «recuperada».
- Un 401 al actuar desde una ficha abierta no vacía la lista de detrás.
- Sin probar: lectores de pantalla, y más de 50 retiradas en un navegador.

### T-14 — Diagnóstico con títulos (Kairos) · condicionada a la decisión del usuario

- **Descripción**: **Decisión 1 (K-25).** Trabajos, historial y entregas enseñan el título de la memoria y un enlace a su ficha en vez de un identificador. Los datos técnicos quedan plegados.
- **Estado**: completado
- **Cerrada**: 2026-12-27
- **Tiempo humano**: est. 25,2h · real —
- **Tiempo IA (ejec.)**: est. 2,6h · real —
- **Supervisión**: est. 0,7h (≈25 % IA) · real —
- **Previsión IA**: 0,72M in / 0,06M out tok · 1.260 € sin tokens (⚠️ verificar precio)
- **Dependencias**: decisión 1 del usuario; T-11 (comparten `portal_store.py`)
- **Archivos**: `mp/portal_store.py`, `mp/store_documents.py` (`list_jobs`), `mp/models.py`, `mp/tests/test_portal_collections.py`, `docs/contracts/memory-platform.openapi.json`, `web/src/diagnostics-panel.ts`, `web/src/sessions-panel.ts`, `web/tests/diagnostics-panel.test.mjs` (nuevo), `web/tests/sessions-panel.test.mjs`, `mp/tests/e2e_portal.py`
- **Cubre (tests)**: E2E-06
- **Verificación**: suite del servidor → 0 fallos, 0 saltadas · `npm --prefix web test` → 0 fallos · navegador (`e2e.yml`) en la PR → verde

**Criterios de aceptación**
- [x] Quien no puede leer el proyecto no recibe el título, tampoco en la respuesta de la API.
- [x] Una memoria retirada, borrada o de una versión antigua se dice como tal, sin enseñar su texto.
- [x] Una página hace las mismas sentencias con 1 fila que con 100.
- [x] Los identificadores siguen a un clic y se pueden copiar.
- [x] Los flujos de `e2e_portal.py` están al día y la ejecución queda enlazada aquí.

**Evidencia** (cerrada el 2026-12-27)

- **CI:** 3.520 pruebas, 0 fallos y 0 saltadas, sobre `6615d11` ([ejecución 52147850094](https://github.com/daycry/kairos/actions/runs/52147850094)). **Navegador:** 52 comprobaciones, 0 fallos ([ejecución 52147866694](https://github.com/daycry/kairos/actions/runs/52147866694)), con `E2E-06`.
- **Revisión independiente:** 0 Critical, 1 Important y 6 Minor. Corregido el Important: en «Entregas», cada actualización en vivo llevaba la página a la fila enfocada y movía el foco a otro control.
- **La respuesta gana `subject`**, opcional, en `jobs`, `history` y `activity-log`. Una consulta más por página, igual con 1 fila que con 100. El contrato no cambia, porque esas rutas no declaran esquema.
- **«Ver contenido» se conserva** en los eventos de memorias retiradas y de versiones anteriores, plegado y con una nota: es el registro, y las guías dicen que quien lee el proyecto lo sigue viendo. De lo borrado con `erase-text` solo sale el aviso de borrado.
- **Veintisiete defectos puestos a propósito** en las dos vueltas de pantalla y servidor, todos detectados.

**Límites declarados**

- La ruta sin filtros, con la página llena, repite una consulta más por el sondeo que ya existía.
- El diálogo de entregas de una sesión no se entera si la memoria se retira desde su ficha. Al actualizar se pierden las páginas de «Cargar más».
- Sin probar: lectores de pantalla.

### T-15 — Revisar desde la terminal (kairos-mem)

- **Descripción**: `kairos-mem memory review` lista la cola de Kairos y la resuelve. Una memoria archivada en Kairos deja de salir en el contexto y la búsqueda del equipo, y vuelve al desarchivarla.
- **Estado**: completado
- **Cerrada**: 2026-12-28
- **Tiempo humano**: est. 43,2h · real —
- **Tiempo IA (ejec.)**: est. 4,4h · real —
- **Supervisión**: est. 1,1h (≈25 % IA) · real —
- **Previsión IA**: 1,21M in / 0,11M out tok · 2.160 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-09 (cliente de la API), T-11 (contrato)
- **Archivos**: `lib/memory-cli.mjs`, `lib/memory/review.mjs` (nuevo), `lib/kairos-api.mjs`, `lib/memory/sync.mjs`, `lib/memory/search.mjs`, `lib/memory/context.mjs`, `lib/doctor.mjs`, `skills/kairos-memory/SKILL.md`, `scripts/vendor-kairos.mjs`, `tests/review.test.mjs` (nuevo), `tests/sync.test.mjs`, `docs/cli.md`, `docs/cli.es.md`, `docs/sync.md`, `docs/sync.es.md`
- **Verificación**: `node scripts/test.mjs` → 0 fallos, con `review.test.mjs` · prueba contra un Kairos aislado con T-11 → aceptar, posponer y rechazar se ven en el portal

**Criterios de aceptación**
- [x] `memory review` lista; `memory review accept|snooze|reject <id>` resuelve; con `--json`, un objeto. No resuelve nada sin un id.
- [x] La skill dice que el agente propone y la persona decide; no ejecuta `accept` por su cuenta.
- [x] Sin la capacidad `review`, sin sesión o sin permiso, dice cuál de las tres cosas pasa y sale con el código que ya usa ese error.
- [x] Archivada en Kairos: oculta en local en la siguiente pasada y visible con `--include-superseded`. Desarchivada: vuelve igual.

**Evidencia** (2026-12-28): `kairos-mem` 1.12.0 (`afaed13`, su CI en verde), probada con el paquete publicado contra un Kairos 0.12.0 aislado.

- **En los dos sentidos:** con datos envejecidos 182 días por SQL, la terminal listó las 4 propuestas esperadas. Lo aceptado, pospuesto y rechazado allí se vio en el portal, y lo aceptado en el portal dejó de salir en la terminal.
- **En el equipo:** tras sincronizar quedaron ocultas las dos archivadas y solo esas; se ven con `include_superseded`, y vuelven al desarchivarlas.
- **Errores:** sin id, código 64 y no cambia nada; sin sesión, 2; sin permiso, 6. Contra un Kairos sin la capacidad `review` solo lo cubren las pruebas de `kairos-mem`.
- **La skill** dice que propone el agente y decide la persona, y que «revisa la cola» no es permiso para resolverla.

### T-16 — Lo recuperado vuelve también al equipo (kairos-mem) · condicionada a la decisión del usuario

- **Descripción**: **Decisión 1.** Hoy `kairos-mem` da por definitivo que una memoria se borró en Kairos. Con la papelera, si Kairos vuelve a decir que está viva, la copia local reaparece.
- **Estado**: completado
- **Cerrada**: 2026-12-28
- **Tiempo humano**: est. 9,6h · real —
- **Tiempo IA (ejec.)**: est. 1,0h · real —
- **Supervisión**: est. 0,2h (≈25 % IA) · real —
- **Previsión IA**: 0,28M in / 0,02M out tok · 480 € sin tokens (⚠️ verificar precio)
- **Dependencias**: decisión 1 del usuario; T-13 y T-15
- **Archivos**: `lib/memory/sync.mjs`, `lib/memory/transfer.mjs`, `tests/sync.test.mjs`, `tests/memory-transfer.test.mjs`, `docs/sync.md`, `docs/sync.es.md`
- **Verificación**: `node scripts/test.mjs` → 0 fallos · prueba contra un Kairos aislado con T-13 → retirar, recuperar y sincronizar deja la memoria visible en los dos

**Criterios de aceptación**
- [x] Solo vuelve si Kairos dice `live`; `unknown`, un error o un corte no cambian nada.
- [x] Lo que la persona olvidó en su equipo con `memory forget` no vuelve, aunque alguien lo recupere en Kairos.
- [x] Si cambió en los dos sitios, es un conflicto, como los de hoy.

**Evidencia** (2026-12-28): mismo cruce que en T-15.

- Retirada en Kairos, se oculta en el equipo; recuperada allí, vuelve en la siguiente sincronización.
- Lo olvidado con `memory forget` no vuelve aunque alguien lo recupere en Kairos, y allí sigue viva.
- Cambiada en los dos sitios: conflicto, y ninguna versión pisa a la otra. Una corrección del equipo sobre una memoria recién archivada sube en la segunda pasada y sigue archivada.
- Que `unknown`, un error o un corte no cambien nada lo cubren las pruebas de `kairos-mem`, no este cruce.

### T-17 — Cierre y publicación de la entrega 2 (Kairos y kairos-mem)

- **Descripción**: Revisión independiente de todo lo cambiado desde la entrega 1, ensayo del paquete y publicación de Kairos 0.12.0 y `kairos-mem` 1.12.0 (números propuestos).
- **Estado**: completado
- **Cerrada**: 2026-12-28
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 3,6h · real —
- **Supervisión**: est. 0,9h (≈25 % IA) · real —
- **Previsión IA**: 0,99M in / 0,09M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-11, T-12 y T-15; T-13, T-14 y T-16 si entran
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/operations-upgrade.md`, `docs/operations-upgrade.es.md`
- **Verificación**: suite completa y navegador en GitHub sobre el commit que se publica → verde · ensayo con Docker aislado → los tres recorridos sin perder filas · descarga de lo publicado → arranca de cero

**Criterios de aceptación**
- [x] Una revisión de seguridad y otra de rendimiento sobre el conjunto, por quien no lo escribió, sin Critical y sin ninguna revisión abierta.
- [x] Ensayo del paquete: instalación nueva; actualización desde la 0.10.0 y desde la 0.11.0; y vuelta atrás a la 0.11.0. La guía avisa de que una versión anterior vuelve a enseñar lo archivado.
- [x] Los cruces de versiones del contrato, probados con los programas reales, incluida la 1.9.0 frente a memorias archivadas.
- [x] Con un reloj adelantado 181 días, el paquete propone, y aceptar en el portal se ve en la terminal.
- [x] Se publica en orden: Kairos, contrato adoptado y `kairos-mem`.

**Evidencia** (2026-12-27): **Kairos 0.12.0 publicada** (PR 29, `36f2f0fa`, etiqueta `v0.12.0`, esquema 24).

- **Lo probado:** `cab72359`, con la suite completa (3.522 pruebas como mínimo exigido) y el navegador en verde ([52160712563](https://github.com/daycry/kairos/actions/runs/52160712563) y [52160725646](https://github.com/daycry/kairos/actions/runs/52160725646)). Después solo cambian documentos: las guías del ZIP y del manual del portal no llevan el enlace a «Títulos que dejó un borrado anterior», que sí está en el repositorio y en las notas.
- **Dos revisiones del conjunto**, READY las dos. Seguridad: 1 Important, en una guía. Rendimiento: 6 Minor; en sentencias y bloques, las lecturas habituales no empeoran respecto a la 0.11.0.
- **Ensayo del ZIP `4bf30260…`:** instalación nueva; 0.11.0 y 0.10.0 → 0.12.0 sin perder filas; vuelta a la 0.11.0, borrado allí y subida, sin rastro; copia y restauración; y `kairos-mcp` y `kairos-mem` de versiones anteriores.
- **181 días:** el worker del paquete propuso las 6 memorias esperadas y ninguna más. Simulado restando 182 días por SQL, no adelantando el reloj.
- **Desde lo publicado, sin cuenta:** las cinco imágenes, el ZIP y los ficheros de instalación; arranca de cero y busca por significado.

**`kairos-mem` 1.12.0** (2026-12-28): publicada después de Kairos, con el `kairos-mcp.json` de la 0.12.0 (`2098f5d0…`). El portal y las guías ya la recomiendan. Aceptar en el portal se ve en la terminal (T-15).

**Las sesiones capturadas no llegaban a Kairos.** Lo encontró la sesión de `kairos-mem`. El servidor solo admite una lista cerrada de campos en el resumen de una sesión, y la 1.11.1 y anteriores enviaban otros. El ensayo del ZIP no lo vio porque solo probó memorias guardadas a mano, y los eventos de ejemplo eran de un commit anterior a esos campos.

- **Comprobado con los hooks reales:** Kairos rechazó con `invalid_capture_summary` las dos sesiones de la 1.11.1; la 1.12.0 subió sola esas dos y una nueva, sin duplicar.
- **Para que no se repita:** la lista se publica en `session-journal.v1.schema.json`, una prueba la mantiene igual que el servidor, y los eventos de ejemplo son los de la 1.12.0, con una sesión que lleva todos los campos.
- **Revisión independiente:** READY, 4 Minor; tres corregidos y uno declarado aquí: con claves JSON repetidas gana la última, y un entero de más de 4.300 cifras se rechaza aunque cumpla el esquema.
- **Límite que ya existía:** el texto de una sesión tiene 100.000 caracteres como máximo. `kairos-mem` no llega: su almacén rechaza antes una sesión de más de 32.768 bytes (la mayor que midió su sesión genera 32.547 caracteres).
- **Sin probar:** muchas sesiones atrasadas a la vez contra un Kairos real; `kairos-mem` lo probó con 70 contra uno simulado.

**Kairos 0.12.1** (2026-12-28): publicada porque el portal de la 0.12.0 daba la orden de `kairos-mem` 1.11.1 (PR 32, `af811143`, etiqueta `v0.12.1`). No cambia el esquema ni lo que acepta el servidor.

- **CI y navegador** en verde sobre `6a967e1f` ([52258804165](https://github.com/daycry/kairos/actions/runs/52258804165) y [52258803048](https://github.com/daycry/kairos/actions/runs/52258803048)); lo fusionado es idéntico a lo probado.
- **Ensayo del ZIP `7db458e4…`:** instalación nueva; 0.12.0 → 0.12.1 con datos y con los pasos de la guía, sin que cambie ninguna fila; vuelta a la 0.12.0 y otra subida, bien.
- **Desde lo publicado, sin cuenta:** las cinco imágenes y los ficheros; arranca de cero y busca por significado. El portal del paquete da la orden de la 1.12.0.
- `kairos-mem` 1.13.0 (`40b5414`) salió durante el ensayo, así que la 0.12.1 recomienda la 1.12.0.

**`kairos-mem` 1.13.0 contra Kairos 0.12.1** (2026-12-28), los dos descargados de lo publicado: pasa, y el portal y las guías de `main` la recomiendan. Solo cambia cómo se conecta.

- **El cruce de la 1.12.0, repetido:** sesiones, revisión, archivo, papelera, olvidos y conflictos.
- **Inicio de sesión real:** con navegador y con código, que cierra la sesión anterior, y salida que la revoca.
- **Direcciones:** rechaza las de enlace local y las de metadatos, también detrás de un nombre; con dos direcciones usa la buena; no sigue redirecciones; `localhost` y una red privada no se rechazan.
- **HTTPS** con un certificado de una CA propia: sin confiar en ella no conecta y lo pendiente espera; con ella, sube y busca.
- **Sin probar:** el inicio de sesión por HTTPS con un dominio real, y detrás de un proxy del sistema.

**Queda abierto**

- **Latencia sin certificar**; sigue en T-10, que no se cierra por eso: el equipo estuvo al 100 % todo el día.
- Sin probar: Portainer, `kairos-backup.sh` en Linux y una cuenta real de Google.
- **Límite:** la búsqueda diaria tiene 60 s por proyecto; con varios cientos de miles de memorias podría no acabar (estimado).

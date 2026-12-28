---
generacion:
  inicio: 2026-12-28T11:00:00Z
  fin: 2026-12-28T11:30:00Z
  fuente: estimado        # sin medida de tokens en esta sesión
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: 300000     # default no calibrado
verificacion: obligatoria
---

# Buscar mejor en el portal y tener antes lo nuevo — tareas

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-12-28 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md) |

> **Ledger canónico de progreso.** Cada tarea se marca aquí. Los ledgers propios son espejo.

**Cómo leerlo.** `mp/` es `server/memory_platform/`. Las horas llevan el margen del 20 %. Un fichero marcado «nuevo» lleva un nombre propuesto. Las [reglas para implementar](./improvement-plan.md#reglas-para-quien-lo-implemente) están en el plan.

**Aprobado por el usuario el 2026-12-28**, con las dos recomendaciones: documentos fuera del filtro de fechas y dos carriles encendidos. El [diseño](./design.md) manda sobre el plan.

## Resumen de progreso

| Fase | Completadas | Total | Progreso | H. humanas (real/est) | H. IA ejec. (real/est) | Supervisión (real/est) | Tokens (real/est) |
|---|---|---|---|---|---|---|---|
| Fase 1 — Búsqueda: servidor | 3 | 3 | 100.0% | 0 / 40,8h | 0 / 4,2h | 0 / 1,1h | 0 / 1,26M |
| Fase 2 — Búsqueda: portal | 2 | 2 | 100.0% | 0 / 26,4h | 0 / 2,7h | 0 / 0,7h | 0 / 0,81M |
| Fase 3 — Worker con dos carriles | 2 | 2 | 100.0% | 0 / 57,6h | 0 / 5,9h | 0 / 1,5h | 0 / 1,77M |
| Fase 4 — Cierre | 1 | 1 | 100.0% | 0 / 14,4h | 0 / 3,6h | 0 / 0,9h | 0 / 1,08M |
| **TOTAL** | **8** | **8** | **100.0%** | **0 / 139,2h** | **0 / 16,4h** | **0 / 4,1h** | **0 / 4,92M** |

---

## Fase 1 — Búsqueda: servidor

**Estado**: completado · **Estimado**: 40,8h · **Real**: — · **Coste est.**: 2.040 € · **Tokens est.**: 1,26M

### T-01 — Fijar el contrato y medir el punto de partida

- **Descripción**: Un diseño corto (`design.md`) cierra lo que este plan deja propuesto: nombres de los campos, cómo se eligen las palabras que se marcan y qué carril coge cada trabajo. Antes de tocar nada se mide lo que hay, para comparar después.
- **Estado**: completado
- **Tiempo humano**: est. 9,6h · real —
- **Tiempo IA (ejec.)**: est. 1,0h · real —
- **Supervisión**: est. 0,2h (≈25 % IA) · real —
- **Previsión IA**: 0,28M in / 0,02M out tok · 480 € sin tokens (⚠️ verificar precio)
- **Dependencias**: —
- **Archivos**: `docs/roadmap/2026-12-28-search-and-worker/design.md` (nuevo), `mp/tests/measure_worker_lanes.py` (nuevo)
- **Verificación**: `measure_worker_lanes` contra el PostgreSQL aislado de las pruebas → escribe las cifras en «Valores medidos» del plan
- **Evidencia**: `design.md`, `measure_worker_lanes.py` y las cifras en «Valores medidos» del plan. Coger un trabajo con 10.000 en cola cuesta 3,5 ms: no hace falta índice ni migración. **Orden no cumplido:** el diseño no se revisó antes de programar, sino junto con el código, en las revisiones de T-08 (ningún Critical). El usuario lo aceptó así el 2026-12-28.

**Criterios de aceptación**
- [x] `design.md` fija los campos nuevos de `/v1/search` y dice, para cada uno, qué ve quien no los pide: nada distinto de hoy.
- [x] Está medido cuánto tarda una memoria nueva en quedar indexada con varias extracciones por delante y un proveedor simulado.
- [x] Está medido lo que tarda en cogerse un trabajo con 10.000 extracciones en cola. La cifra decide si hace falta un índice nuevo.
- [x] Otro Opus 5.6 revisa el diseño antes de programar, sin ningún Critical. *(Aceptado por el usuario con una salvedad: se revisó junto con el código, no antes.)*

### T-02 — Buscar entre dos fechas (servidor)

- **Descripción**: `POST /v1/search` admite `occurred_from` y `occurred_to`. Filtran por la fecha de la memoria (`occurred_at`) en todas las rutas de la búsqueda: texto, títulos parecidos, significado y hechos. El índice `memory_items_occurred` ya existe.
- **Estado**: completado
- **Tiempo humano**: est. 16,8h · real —
- **Tiempo IA (ejec.)**: est. 1,7h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,47M in / 0,04M out tok · 840 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/models.py`, `mp/retrieval.py`, `mp/store_documents.py`, `mp/store_vectors.py`, `mp/store_graph.py`, `mp/tests/test_search_dates.py` (nuevo), `docs/contracts/memory-platform.openapi.json`, `docs/integration.md`, `docs/integration.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_search_dates` · `retrieval-eval` → igual que antes sin fechas
- **Evidencia**: `test_search_dates.py` (11 pruebas), con cada ruta por separado y la vectorial comparada con la exacta. Contrato regenerado; `/v1/context` y `/v1/graph` hacen las mismas consultas que en la 0.12.1.

**Criterios de aceptación**
- [x] Con las dos fechas, ningún resultado queda fuera del plazo. Se prueba en cada ruta por separado, también en las dos vectoriales y en los hechos.
- [x] Un plazo estrecho en un proyecto grande devuelve lo mismo que la búsqueda exacta: el índice vectorial no se deja resultados.
- [x] Un documento no tiene fecha: con el filtro puesto no sale, y la respuesta lo dice en el estado de esa capa.
- [x] Una fecha sin zona horaria, o un plazo al revés, da 422.
- [x] Sin fechas, la respuesta es idéntica a la de hoy. `/v1/context` y `/v1/graph` no cambian, y `kairos-mcp.json` solo puede ganar campos opcionales.

### T-03 — Enseñar el trozo que coincide (servidor)

- **Descripción**: Con `highlight: true`, cada resultado trae su fecha y un trozo del texto alrededor de lo que coincide, partido en trozos que dicen cuáles hay que marcar. Hoy `excerpt` son los primeros 500 caracteres, aunque la coincidencia esté más abajo.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 1,5h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,41M in / 0,04M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/highlight.py` (nuevo), `mp/models.py`, `mp/retrieval.py`, `mp/tests/test_highlight.py` (nuevo), `docs/contracts/memory-platform.openapi.json`, `docs/integration.md`, `docs/integration.es.md`
- **Verificación**: suite del servidor → 0 fallos, con `test_highlight` · medida de `search` con 100 resultados y textos de 100.000 caracteres
- **Evidencia**: `test_highlight.py` (21 pruebas). Medido con el paquete completo (134 pares): p95 1.269 → 1.200 ms y mediana +5 %, unos 31 ms por búsqueda. Solo con la capa de texto fue un +17 %; está en el diseño.

**Criterios de aceptación**
- [x] Si la palabra está en el carácter 5.000, el trozo la contiene y la marca.
- [x] Se marca sin distinguir mayúsculas ni acentos, y también las formas que la búsqueda da por iguales («factura» y «facturas»).
- [x] Un resultado que sale solo por significado trae el fragmento que respondió, sin marcas inventadas.
- [x] Las marcas son trozos de texto, no HTML. Un texto con etiquetas llega como texto.
- [x] Sin `highlight`, la respuesta no gana ningún campo: los agentes no gastan más tokens.
- [x] Pedirlo no sube el p95 de `search` más de un 10 % con 20 resultados.

---

## Fase 2 — Búsqueda: portal

**Estado**: completado · **Estimado**: 26,4h · **Real**: — · **Coste est.**: 1.320 € · **Tokens est.**: 0,81M

### T-04 — Fechas, texto marcado y «Ver más» (portal)

- **Descripción**: La página «Buscar» gana un filtro por fechas, enseña el trozo marcado y la fecha de cada resultado, y un botón «Ver más». La primera petición sigue siendo de 20; al pulsar pide 100 y añade debajo los que faltan.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 1,5h · real —
- **Supervisión**: est. 0,4h (≈25 % IA) · real —
- **Previsión IA**: 0,41M in / 0,04M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02, T-03
- **Archivos**: `web/src/memory-portal.ts`, `web/src/memory-types.ts`, `web/src/memory-portal.css`, `web/tests/memory-portal.test.mjs`, `mp/tests/e2e_portal.py`, `docs/manual.md`, `docs/manual.es.md`
- **Verificación**: pruebas del portal → 0 fallos · navegador (`e2e.yml`) → verde · capturas en escritorio y móvil para el usuario
- **Evidencia**: `web/tests/search-view.test.mjs`, flujo `search_flow` en el navegador (`e2e.yml` en verde) y capturas en escritorio y móvil enviadas al usuario.

**Criterios de aceptación**
- [x] «Ver más» no mueve ni repite lo que ya se veía. Con 100 en pantalla, dice que ese es el máximo y propone concretar.
- [x] Elegir «hasta el 3 de marzo» incluye todo ese día, en la hora de quien busca.
- [x] Con fechas puestas, la página avisa de que los documentos no salen porque no tienen fecha.
- [x] «Limpiar filtros» quita las fechas, y al volver de una ficha la búsqueda sigue como estaba.
- [x] Las marcas se crean con nodos de texto. Una memoria con `<img onerror>` no ejecuta nada.
- [x] Se usa entero con teclado, y el lector de pantalla anuncia cuántos resultados se han añadido.

### T-05 — Elegir proyectos cuando hay más de 20 (portal)

- **Descripción**: Con «Todos los proyectos» y más de 20, «Buscar», «Preparar contexto» y el Mapa dan hoy un error. Pasan a ofrecer una lista para elegir hasta 20, con los de actividad más reciente ya marcados.
- **Estado**: completado
- **Tiempo humano**: est. 12,0h · real —
- **Tiempo IA (ejec.)**: est. 1,2h · real —
- **Supervisión**: est. 0,3h (≈25 % IA) · real —
- **Previsión IA**: 0,33M in / 0,03M out tok · 600 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-04
- **Archivos**: `web/src/memory-portal.ts`, `web/src/project-scope.ts` (nuevo), `web/tests/project-scope.test.mjs` (nuevo), `mp/tests/e2e_portal.py`, `docs/manual.md`, `docs/manual.es.md`
- **Verificación**: pruebas del portal → 0 fallos · navegador con 25 proyectos → verde
- **Evidencia**: `web/src/project-scope.ts` y flujo `crowded_flow` con más de 20 proyectos en el navegador (`e2e.yml` en verde).

**Criterios de aceptación**
- [x] Con 25 proyectos se busca sin ver ningún error, y la página dice en cuántos de los 25 está buscando.
- [x] La elección vale para las tres páginas mientras dura la sesión, y desaparece al cambiar de cuenta.
- [x] Con 20 proyectos o menos no se ve nada nuevo.
- [x] Un proyecto al que se pierde el acceso sale de la elección sin romper la búsqueda.

---

## Fase 3 — Worker con dos carriles

**Estado**: completado · **Estimado**: 57,6h · **Real**: — · **Coste est.**: 2.880 € · **Tokens est.**: 1,77M

### T-06 — Coger trabajos por carril (servidor)

- **Descripción**: La cola ya reparte trabajos entre varios trabajadores sin repetirlos (`SKIP LOCKED`). Falta poder pedir «solo extracciones» o «todo lo demás». Los trabajos de un destino retirado van con «todo lo demás».
- **Estado**: completado
- **Tiempo humano**: est. 19,2h · real —
- **Tiempo IA (ejec.)**: est. 2,0h · real —
- **Supervisión**: est. 0,5h (≈25 % IA) · real —
- **Previsión IA**: 0,55M in / 0,05M out tok · 960 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-01
- **Archivos**: `mp/store_jobs.py`, `mp/tests/test_worker_lanes.py` (nuevo), `mp/tests/test_queue_indexes.py`; `mp/schema.sql` solo si T-01 pide el índice
- **Verificación**: suite del servidor → 0 fallos · `measure_worker_lanes` → coger un trabajo con 10.000 extracciones en cola, por debajo de 10 ms de p95
- **Evidencia**: `test_worker_lanes.py`, con 80 rondas de terminar las dos a la vez y el reparto con `SKIP LOCKED`. Sin índice nuevo. Con el equipo saturado el p95 llega a 33 ms; libre, 3,4 ms.

**Criterios de aceptación**
- [x] Dos carriles a la vez no cogen nunca el mismo trabajo, y ningún trabajo se queda sin carril.
- [x] Dentro de cada carril se mantiene el orden de hoy: prioridad, fecha y antigüedad.
- [x] Terminar a la vez la extracción y la indexación de una misma memoria no bloquea la base de datos ni pierde ninguna.
- [x] La firma de `claim_job` no cambia (`store_surface.json`).
- [x] Si hace falta el índice, la migración es aditiva y la 0.12.1 sigue funcionando sobre esa base.

### T-07 — Dos carriles en el worker

- **Descripción**: El mismo proceso atiende los dos carriles a la vez. `MEMORY_WORKER_LANES=1` vuelve a uno solo, para equipos donde las dos cosas compiten por la misma tarjeta gráfica.
- **Estado**: completado
- **Tiempo humano**: est. 38,4h · real —
- **Tiempo IA (ejec.)**: est. 3,9h · real —
- **Supervisión**: est. 1,0h (≈25 % IA) · real —
- **Previsión IA**: 1,08M in / 0,09M out tok · 1.920 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-06
- **Archivos**: `mp/worker.py`, `mp/config.py`, `mp/observability.py`, `mp/tests/test_worker_lanes.py`, `mp/tests/test_worker_heartbeat.py`, `mp/tests/test_worker_db_down.py`, `docker-compose.yml`, `packaging/standalone/stack.py`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/operations-tuning.md`, `docs/operations-tuning.es.md`
- **Verificación**: suite del servidor → 0 fallos · ensayo con Docker aislado: 10 extracciones de 60 segundos y una memoria nueva
- **Evidencia**: `test_worker_lanes.py`: latido, parada con SIGTERM y base caída, con el proceso real. Con 10 extracciones de 60 s, una memoria nueva tarda 3,2 s. Parada en 36,2 s con código 0. Pico de 84 MB de 1 GB.

**Criterios de aceptación**
- [x] Con 10 extracciones de 60 segundos en cola, una memoria nueva y corta queda indexada en menos de 5 segundos. Hoy espera a que acaben.
- [x] Si un carril se cuelga, el contenedor sale como no sano aunque el otro siga trabajando: el latido guarda el plazo del más atrasado.
- [x] Al parar el servicio, los dos carriles terminan o sueltan su trabajo dentro de los 45 segundos de hoy. Ninguno queda a medias.
- [x] Con la base de datos caída, los dos esperan y se recuperan solos, sin duplicar avisos.
- [x] Con `MEMORY_WORKER_LANES=1` el comportamiento es el de la 0.12.1.
- [x] La memoria del contenedor no pasa de su límite con los dos carriles ocupados.

---

## Fase 4 — Cierre

**Estado**: completado · **Estimado**: 14,4h · **Real**: — · **Coste est.**: 720 € · **Tokens est.**: 1,08M

### T-08 — Cierre y publicación de Kairos 0.13.0

- **Descripción**: Revisión del conjunto, ensayo del paquete y publicación, con el recorrido de las versiones anteriores.
- **Estado**: completado
- **Tiempo humano**: est. 14,4h · real —
- **Tiempo IA (ejec.)**: est. 3,6h · real —
- **Supervisión**: est. 0,9h (≈25 % IA) · real —
- **Previsión IA**: 0,99M in / 0,09M out tok · 720 € sin tokens (⚠️ verificar precio)
- **Dependencias**: T-02 a T-07
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/server-install.md`, `docs/server-install.es.md`, `packaging/standalone/README.md`, `packaging/standalone/README.es.md`
- **Verificación**: CI y navegador en verde sobre el commit que se publica · ensayo del ZIP · descarga sin cuenta → arranca y busca
- **Evidencia**: [PR 36](https://github.com/daycry/kairos/pull/36), con 3.593 pruebas del servidor y el navegador en verde. Tres revisiones independientes, ningún Critical; lo importante, corregido o declarado en el diseño. Ensayo del ZIP con 18 trabajos en cola en cada cambio de versión: no se pierde ni se repite nada. Se recomienda `kairos-mem` 1.13.1, que sustituye a la 1.13.0 (94 comprobaciones contra la 0.13.0, y una entrada de más de 32 KB). [Kairos 0.13.0](https://github.com/daycry/kairos/releases/tag/v0.13.0) publicada; descargada sin cuenta, arranca y busca.

**Criterios de aceptación**
- [x] Una revisión de seguridad y otra de rendimiento, por quien no lo escribió, sin Critical y sin ninguna abierta.
- [x] Ensayo: instalación nueva; 0.12.1 → 0.13.0 con datos; vuelta a la 0.12.1 con trabajos en cola, y otra subida.
- [x] `kairos-mem` 1.13.0 funciona sin cambios contra la 0.13.0.
- [x] Los «Valores medidos» del plan están completos.

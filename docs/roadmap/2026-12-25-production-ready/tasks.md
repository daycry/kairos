# Kairos para producción

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-12-25 |
| **Análisis** | [Auditoría de la 0.9.0 y plan](analysis.md) |

> **Ledger canónico de progreso.** Cada tarea se marca aquí. Los identificadores `K-xx` son los del análisis.

## Resumen de progreso

| Fase | Completadas | Total | Progreso |
|---|---|---|---|
| Fase 1 — Rendimiento y búsqueda | 5 | 5 | 100.0% |
| Fase 2 — Portal | 5 | 5 | 100.0% |
| Fase 3 — CI y publicación | 4 | 4 | 100.0% |
| Fase 4 — Producción | 3 | 3 | 100.0% |
| Fase 5 — Cierre | 3 | 3 | 100.0% |
| **TOTAL** | **20** | **20** | **100.0%** |

## Fase 1 — Rendimiento y búsqueda

**Estado**: completado

### T-01 — La actividad en vivo empieza desde ahora (K-02)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/app.py`, `activity.py`, `store_documents.py`, `web/src/memory-api.ts`

**Criterios de aceptación**
- [x] Con el parámetro nuevo, una página recién cargada no recibe eventos anteriores; sin él, el comportamiento no cambia.
- [x] Un corte y su reconexión no pierden ni repiten eventos.

**Evidencia**: `GET /v1/activity?start=now` (`450d632`, `e54f8a8`, `54835f7`). `test_activity_start.py`, `activity-start.test.mjs` y `activity-hidden.test.mjs`; suite completa de GitHub en verde sobre `2ccc303`.

### T-02 — La búsqueda carga los permisos de todos los proyectos de una vez (K-05)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/retrieval.py`, `store_documents.py`, `store_vectors.py`

**Criterios de aceptación**
- [x] El número de sentencias no crece con el número de proyectos, comprobado con PostgreSQL.
- [x] Un proyecto sin permiso da el mismo error que antes.

**Evidencia**: `b1c2a32`, `5122573`. `test_scope_statements.py`, con PostgreSQL: las sentencias no crecen con los proyectos y uno sin permiso se rechaza igual que solo; suite completa de GitHub en verde sobre `2ccc303`.

### T-03 — Una consulta sin palabras no devuelve resultados léxicos (K-13)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/store_common.py`, `store_documents.py`

**Criterios de aceptación**
- [x] Signos o emoji con `match_mode=any` no devuelven toda la memoria.
- [x] La lista sin texto sigue funcionando.

**Evidencia**: `5bd9ff4`, `0663cf0`. `test_wordless_search.py`; suite completa de GitHub en verde sobre `2ccc303`.

### T-04 — Lista de proyectos ligera (K-14)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/store_auth.py`, `web/src/memory-portal.ts`

**Criterios de aceptación**
- [x] El arranque del portal no cuenta memorias.
- [x] Si hay más de 100 proyectos, se dice.

**Evidencia**: `GET /v1/projects?view=summary` (`acf4966`, `a8fa779`, `4594446`). `test_project_summary.py` y `project-summary.test.mjs`; suite completa de GitHub en verde sobre `2ccc303`.

### T-05 — Métricas de latencia y códigos HTTP (K-15)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/observability.py`, `app.py`, `docs/operations-monitoring.md`

**Criterios de aceptación**
- [x] Etiquetas acotadas: ruta declarada, método y clase de estado.

**Evidencia**: `a7f59c1`, `2335909`. `test_http_metrics.py`. Un cliente que corta cuenta como `aborted`; suite completa de GitHub en verde sobre `2ccc303`.

## Fase 2 — Portal

**Estado**: completado

### T-06 — «Nueva memoria» sin inventar datos (K-08)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [x] Se guarda una memoria con título y texto, sin tocar campos técnicos.
- [x] La memoria corregida se elige con un buscador.

**Evidencia**: `b7d9287`, `76f8fe2`. `memory-form.test.mjs` y prueba de navegador; suite completa de GitHub en verde sobre `2ccc303`.

### T-07 — Copiar el contexto con un botón (K-09)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [x] El botón copia el texto y lo dice.
- [x] La categoría se elige de la lista conocida.

**Evidencia**: `83746a5`. `context-view.test.mjs`; suite completa de GitHub en verde sobre `2ccc303`.

### T-08 — «Desde tu última visita» de verdad (K-10)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `web/src/home-panel.ts`

**Criterios de aceptación**
- [x] La primera opción usa la visita anterior guardada en el navegador, por cuenta.

**Evidencia**: `652b960`, `8f52018`. `last-visit.test.mjs`; suite completa de GitHub en verde sobre `2ccc303`.

### T-09 — Reintento automático tras un límite (K-11)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [x] Al vencer `Retry-After` se reintenta una vez, con cuenta atrás.

**Evidencia**: `9f82c57`, `47b135e`. `limit-retry.test.mjs`; suite completa de GitHub en verde sobre `2ccc303`.

### T-10 — Las pestañas ocultas sueltan la actividad en vivo (K-12)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `web/src/memory-api.ts`, `memory-portal.ts`

**Criterios de aceptación**
- [x] Con seis pestañas de una sesión, la visible recibe la actividad.
- [x] Al volver, sigue desde el cursor.

**Evidencia**: `05a448a`, `407df0f`. `activity-hidden.test.mjs`: seis pestañas de una sesión con cuatro conexiones, y la vuelta desde el cursor; suite completa de GitHub en verde sobre `2ccc303`.

## Fase 3 — CI y publicación

**Estado**: completado

### T-11 — Las imágenes se prueban antes de publicarse (K-06)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `.github/workflows/publish-images.yml`

**Criterios de aceptación**
- [x] Si `kairos-it` falla, no se sube ninguna etiqueta.

**Evidencia**: `publish` y `release-files` dependen de `kairos-it` (`needs`), que prueba las imágenes del ZIP y no tiene permiso para escribir paquetes; lo vigila `test_ci_workflow.py`. Primera publicación por este camino: ejecución 51913658682, los tres trabajos en verde. No se ha provocado un fallo de `kairos-it` en una publicación real.

### T-12 — Pruebas de navegador cada noche y a demanda (K-07)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `.github/workflows/`, `server/memory_platform/tests/e2e_portal.py`

**Criterios de aceptación**
- [x] Se ejecutan en GitHub con los límites por defecto y sin fallos.

**Evidencia**: `b991a64`. `e2e.yml` en verde en la PR de `feat/pr-ci` (`ab72960`). Con el portal nuevo fallaron 13 pruebas que no se habían puesto al día; corregidas en `8e7742f`, 47/47 en GitHub. **Criterio ajustado:** los dos límites por minuto se multiplican por 30 solo en el arnés, porque todas las pruebas comparten una dirección; los demás son los de serie; suite completa de GitHub en verde sobre `2ccc303`.

### T-13 — Una sola CI por cambio (K-16)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `.github/workflows/ci.yml`

**Criterios de aceptación**
- [x] Un push a una rama con PR abierta ejecuta la suite una vez.

**Evidencia**: `1ddb02e`. Con PR abierta, el push solo ejecuta el trabajo `once` y la suite corre en la de `pull_request`; suite completa de GitHub en verde sobre `2ccc303`.

### T-14 — Informe semanal de dependencias vulnerables (K-17)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `.github/workflows/`, `.github/dependabot.yml`

**Criterios de aceptación**
- [x] No bloquea y deja el informe a la vista.

**Evidencia**: `fda22c5`. `dependency-audit.yml` en verde en la PR de `feat/pr-ci`. Las actualizaciones de seguridad de Dependabot esperan a que el dueño del repositorio active dos ajustes; suite completa de GitHub en verde sobre `2ccc303`.

## Fase 4 — Producción

**Estado**: completado

### T-15 — Borrar de verdad un texto, con ensayo previo y auditoría (K-01)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/admin.py`, `store_*.py`, `docs/operations*.md`

**Criterios de aceptación**
- [x] La orden enseña antes qué borraría y no hace nada sin confirmación.
- [x] El texto desaparece de memorias, versiones, eventos, fragmentos, vectores y derivados; el identificador del evento queda.
- [x] Un cliente que reintenta no vuelve a crear lo borrado.
- [x] La guía dice que las copias anteriores lo conservan.

**Evidencia**: `76599c9` a `baa9e89`. `test_erasure.py` 53/53 y dos revisiones independientes, sin Critical al cerrar. Guía `operations-erase`. La base se abrió después con la 0.9.0 y volvió a la 0.10.0 sin rastro de lo borrado; suite completa de GitHub en verde sobre `2ccc303`.

### T-16 — Avisos de fallo y estado de copias en Diagnóstico (K-03)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/worker.py`, `observability.py`, `web/src/diagnostics-panel.ts`

**Criterios de aceptación**
- [x] Webhook configurado solo en el servidor, apagado por defecto y sin texto de memorias.
- [x] Diagnóstico enseña la última copia y la última sonda.

**Evidencia**: `c0d631e` a `099d81d`. `test_alerts.py`, ensayo con Compose real y dos revisiones independientes, sin Critical al cerrar. Límites en `operations-monitoring`; suite completa de GitHub en verde sobre `2ccc303`.

### T-17 — Copia y restauración del paquete rápido con una orden (K-04)

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `packaging/standalone/`, `docs/operations-backup.md`

**Criterios de aceptación**
- [x] La copia se compara con los volúmenes antes de darla por buena.
- [x] La restauración nunca pisa los volúmenes en uso.

**Evidencia**: `cb3f36a` a `4b5a9cf` y `eabfe32`. `test_standalone_backup.py` 32/32 en Windows y WSL, y ensayo con Docker real: copiar, restaurar, volver y descartar. Sin probar en macOS ni en PowerShell 7; suite completa de GitHub en verde sobre `2ccc303`.

## Fase 5 — Cierre

**Estado**: completado

### T-18 — Mejora del filtro de secretos

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/memory_platform/privacy.py`, `docs/contracts/redaction-cases.json`

**Criterios de aceptación**
- [x] Ningún caso del contrato anterior cambia.
- [x] Revisión independiente sin Critical ni Important.

**Evidencia**: `c2970bd`, `83764a3` y `f62a55f`. Los 1.275 casos anteriores siguen iguales y se añaden 93. Tres rondas de una revisión independiente: sin Critical; los Important quedaron corregidos y comprobados aparte. Comparado con la 0.9.0 en 186.122 textos, no destapa ninguno. El coste y los límites están en `configuration`.

### T-19 — Revisión independiente del diff y ensayo del paquete

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `docs/roadmap/2026-12-25-production-ready/tasks.md`

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; CI en verde.
- [x] Instalación nueva y actualización desde la 0.9.0 sin perder datos.

**Evidencia**: revisión del conjunto sin Critical; sus tres Important eran avisos de las guías y este ledger, corregidos en `eabfe32`. Ensayo del paquete en contenedores aislados: instalación nueva, 0.9.0 con datos copiada con `kairos-backup`, restaurada al lado y actualizada (comparación fila a fila: solo cambian el contador diario de escrituras y las tres columnas nuevas), borrado de una memoria y un documento sin rastro en ninguna tabla, vuelta a la 0.9.0 y otra vez a la 0.10.0. Cero fallos.

### T-20 — Publicar Kairos 0.10.0

- **Estado**: completado
- **Cerrada**: 2026-12-26
- **Archivos**: `server/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`

**Criterios de aceptación**
- [x] ZIP, imágenes, Compose y arranque de cero comprobados con lo publicado.

**Evidencia**: PR 24 en `main` (`768852c`, mismo árbol que `e71da0d`, con `ci` y `e2e` en verde), etiqueta `v0.10.0`. ZIP publicado con sha256 `68a75196…`, el mismo que pasó el ensayo; cinco imágenes en GHCR; Compose, guiones de copia y sumas en la release. Lo publicado se descargó sin credenciales y arrancó desde cero: primera entrada, proyecto, clave, MCP con 34 herramientas, memoria indexada y encontrada, 0 fallos.

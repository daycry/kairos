# Kairos para producción

| | |
|---|---|
| **Estado** | en-progreso |
| **Fecha** | 2026-12-25 |
| **Análisis** | [Auditoría de la 0.9.0 y plan](analysis.md) |

> **Ledger canónico de progreso.** Cada tarea se marca aquí. Los identificadores `K-xx` son los del análisis.

## Resumen de progreso

| Fase | Completadas | Total | Progreso |
|---|---|---|---|
| Fase 1 — Rendimiento y búsqueda | 0 | 5 | 0% |
| Fase 2 — Portal | 0 | 5 | 0% |
| Fase 3 — CI y publicación | 0 | 4 | 0% |
| Fase 4 — Producción | 0 | 3 | 0% |
| Fase 5 — Cierre | 0 | 3 | 0% |
| **TOTAL** | **0** | **20** | **0%** |

## Fase 1 — Rendimiento y búsqueda

**Estado**: borrador

### T-01 — La actividad en vivo empieza desde ahora (K-02)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/app.py`, `activity.py`, `store_documents.py`, `web/src/memory-api.ts`

**Criterios de aceptación**
- [ ] Con el parámetro nuevo, una página recién cargada no recibe eventos anteriores; sin él, el comportamiento no cambia.
- [ ] Un corte y su reconexión no pierden ni repiten eventos.

### T-02 — La búsqueda carga los permisos de todos los proyectos de una vez (K-05)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/retrieval.py`, `store_documents.py`, `store_vectors.py`

**Criterios de aceptación**
- [ ] El número de sentencias no crece con el número de proyectos, comprobado con PostgreSQL.
- [ ] Un proyecto sin permiso da el mismo error que antes.

### T-03 — Una consulta sin palabras no devuelve resultados léxicos (K-13)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/store_common.py`, `store_documents.py`

**Criterios de aceptación**
- [ ] Signos o emoji con `match_mode=any` no devuelven toda la memoria.
- [ ] La lista sin texto sigue funcionando.

### T-04 — Lista de proyectos ligera (K-14)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/store_auth.py`, `web/src/memory-portal.ts`

**Criterios de aceptación**
- [ ] El arranque del portal no cuenta memorias.
- [ ] Si hay más de 100 proyectos, se dice.

### T-05 — Métricas de latencia y códigos HTTP (K-15)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/observability.py`, `app.py`, `docs/operations-monitoring.md`

**Criterios de aceptación**
- [ ] Etiquetas acotadas: ruta declarada, método y clase de estado.

## Fase 2 — Portal

**Estado**: borrador

### T-06 — «Nueva memoria» sin inventar datos (K-08)

- **Estado**: borrador
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [ ] Se guarda una memoria con título y texto, sin tocar campos técnicos.
- [ ] La memoria corregida se elige con un buscador.

### T-07 — Copiar el contexto con un botón (K-09)

- **Estado**: borrador
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [ ] El botón copia el texto y lo dice.
- [ ] La categoría se elige de la lista conocida.

### T-08 — «Desde tu última visita» de verdad (K-10)

- **Estado**: borrador
- **Archivos**: `web/src/home-panel.ts`

**Criterios de aceptación**
- [ ] La primera opción usa la visita anterior guardada en el navegador, por cuenta.

### T-09 — Reintento automático tras un límite (K-11)

- **Estado**: borrador
- **Archivos**: `web/src/memory-portal.ts`

**Criterios de aceptación**
- [ ] Al vencer `Retry-After` se reintenta una vez, con cuenta atrás.

### T-10 — Las pestañas ocultas sueltan la actividad en vivo (K-12)

- **Estado**: borrador
- **Archivos**: `web/src/memory-api.ts`, `memory-portal.ts`

**Criterios de aceptación**
- [ ] Con seis pestañas de una sesión, la visible recibe la actividad.
- [ ] Al volver, sigue desde el cursor.

## Fase 3 — CI y publicación

**Estado**: borrador

### T-11 — Las imágenes se prueban antes de publicarse (K-06)

- **Estado**: borrador
- **Archivos**: `.github/workflows/publish-images.yml`

**Criterios de aceptación**
- [ ] Si `kairos-it` falla, no se sube ninguna etiqueta.

### T-12 — Pruebas de navegador cada noche y a demanda (K-07)

- **Estado**: borrador
- **Archivos**: `.github/workflows/`, `server/memory_platform/tests/e2e_portal.py`

**Criterios de aceptación**
- [ ] Se ejecutan en GitHub con los límites por defecto y sin fallos.

### T-13 — Una sola CI por cambio (K-16)

- **Estado**: borrador
- **Archivos**: `.github/workflows/ci.yml`

**Criterios de aceptación**
- [ ] Un push a una rama con PR abierta ejecuta la suite una vez.

### T-14 — Informe semanal de dependencias vulnerables (K-17)

- **Estado**: borrador
- **Archivos**: `.github/workflows/`, `.github/dependabot.yml`

**Criterios de aceptación**
- [ ] No bloquea y deja el informe a la vista.

## Fase 4 — Producción

**Estado**: borrador

### T-15 — Borrar de verdad un texto, con ensayo previo y auditoría (K-01)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/admin.py`, `store_*.py`, `docs/operations*.md`

**Criterios de aceptación**
- [ ] La orden enseña antes qué borraría y no hace nada sin confirmación.
- [ ] El texto desaparece de memorias, versiones, eventos, fragmentos, vectores y derivados; el identificador del evento queda.
- [ ] Un cliente que reintenta no vuelve a crear lo borrado.
- [ ] La guía dice que las copias anteriores lo conservan.

### T-16 — Avisos de fallo y estado de copias en Diagnóstico (K-03)

- **Estado**: borrador
- **Archivos**: `server/memory_platform/worker.py`, `observability.py`, `web/src/diagnostics-panel.ts`

**Criterios de aceptación**
- [ ] Webhook configurado solo en el servidor, apagado por defecto y sin texto de memorias.
- [ ] Diagnóstico enseña la última copia y la última sonda.

### T-17 — Copia y restauración del paquete rápido con una orden (K-04)

- **Estado**: borrador
- **Archivos**: `packaging/standalone/`, `docs/operations-backup.md`

**Criterios de aceptación**
- [ ] La copia se compara con los volúmenes antes de darla por buena.
- [ ] La restauración nunca pisa los volúmenes en uso.

## Fase 5 — Cierre

**Estado**: borrador

### T-18 — Mejora del filtro de secretos

- **Estado**: borrador
- **Archivos**: `server/memory_platform/privacy.py`, `docs/contracts/redaction-cases.json`

**Criterios de aceptación**
- [ ] Ningún caso del contrato anterior cambia.
- [ ] Revisión independiente sin Critical ni Important.

### T-19 — Revisión independiente del diff y ensayo del paquete

- **Estado**: borrador
- **Archivos**: `docs/roadmap/2026-12-25-production-ready/tasks.md`

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; CI en verde.
- [ ] Instalación nueva y actualización desde la 0.9.0 sin perder datos.

### T-20 — Publicar Kairos 0.10.0

- **Estado**: borrador
- **Archivos**: `server/VERSION`, `CHANGELOG.md`, `CHANGELOG.es.md`

**Criterios de aceptación**
- [ ] ZIP, imágenes, Compose y arranque de cero comprobados con lo publicado.

# Trabajo, operaciones y diagnóstico de la cola

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-12-15 |
| **Análisis** | [Motivación, alcance y mediciones](analysis.md) |

> **Ledger canónico de progreso.** Las comprobaciones de esta mejora se registran aquí. Los criterios del control de acceso se mantienen en su propio registro.

## Resumen de progreso

| Fase | Completadas | Total | Progreso |
|---|---|---|---|
| Fase 1 — Uso diario | 4 | 4 | 100% |
| **TOTAL** | **4** | **4** | **100%** |

## Fase 1 — Uso diario

**Estado**: completado

### T-01 — Encontrar tareas por sus datos visibles

- **Estado**: completado
- **Archivos**: `web/src/work-board.ts`, `web/src/portal-ui.ts`, `web/tests/work-board.test.mjs`
- **Verificación**: `cd web && npm run typecheck && npm test`

**Criterios de aceptación**
- [x] Encontrar una tarea por sus campos y una lista por su descripción sin otra petición.
- [x] Encontrar «reunión» con «reunion» y mantener distintas la n y la ñ.
- [x] Al filtrar durante una confirmación, conservar el estado del botón y reutilizar el identificador de la operación si se pierde la respuesta.

**Notas**: Las pruebas reprodujeron la omisión de la descripción y el desbloqueo del botón antes del cambio. Las 122 pruebas del portal pasaron después del cambio.

### T-02 — Revisar las operaciones por estado

- **Estado**: completado
- **Archivos**: `web/src/memory-portal.ts`, `web/src/memory-portal.css`, `web/tests/memory-portal.test.mjs`
- **Verificación**: `cd web && npm test` y `python -m unittest discover -s scripts/tests -p test_portal_parity.py`

**Criterios de aceptación**
- [x] Combinar el texto con el estado sin peticiones al servidor.
- [x] Mantener ambos filtros al cargar otra página y mostrar los totales de elementos visibles y cargados.

**Notas**: Se comprobó una respuesta de dos páginas con cuatro estados distintos. Pasaron los tres controles de paridad con las 46 operaciones de la guía.

### T-03 — Conservar los fallos antiguos en el diagnóstico local

- **Estado**: completado
- **Archivos**: `client/lib/outbox.mjs`, `client/tests/dispatcher.test.mjs`, `client/README.md`, `client/tests/suite.mjs`, `client/tests/artifact.test.mjs`, `client/tests/container-release.mjs`, `client/tests/run.mjs`, `client/tests/release-check.mjs`
- **Verificación**: `cd client && node --test --test-name-pattern "status keeps failed" tests/dispatcher.test.mjs`

**Criterios de aceptación**
- [x] Conservar los últimos 20 registros modificados y mostrar hasta 20 fallos sin resolver, en una pasada.
- [x] Excluir cuerpos y recibos de ambos resúmenes. Al retirar una entrada, dejar sitio a la siguiente.

**Notas**: La prueba utiliza 21 fallos y 26 eventos completados posteriores. Antes del cambio faltaba el resumen de atención. Tras el cambio, la prueba pasó.

### T-04 — Verificación integrada

- **Estado**: completado
- **Archivos**: `server/memory_platform/tests/e2e_portal.py`, `docs/manual.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/README.md`, `docs/roadmap/2026-12-15-operational-visibility/*.md`
- **Verificación**: `cd client && npm run release:check` y los módulos `memory_platform.tests.e2e_portal` y `memory_platform.tests.check_handbook` en la imagen de Chromium con fixtures aislados.

**Criterios de aceptación**
- [x] El portal y el manual pasan en Chromium.
- [x] El paquete temporal pasa la suite del cliente y el arranque offline sin publicar.

**Notas**: 24 recorridos de Chromium 156 con FastAPI y PostgreSQL desechables, incluidos los cambios de filtros en Mi trabajo y Operaciones. El manual superó 28 comprobaciones en escritorio y móvil. El cliente pasó `release:check` con Node 22, pruebas y arranque de npx offline. El SHA-256 del paquete local probado antes del ajuste del ejecutor en el PR #11 fue `64a50d184deaa8a53fde5840e649eb899c260ad27fa933cb1be1e36eb72c1c15`. No se ha publicado.

### Seguimiento de revisión funcional del PR #11

Astra 6.3 confirmó la resolución de los dos hallazgos tras integrar el PR #10. Operaciones encuentra el identificador de elemento en la segunda página con el filtro de estado activo. Una tarea confirmada conserva su botón bloqueado mientras una recarga lenta o desactualizada muestre la misma revisión. Las dos regresiones fallaron antes de corregirlas. Después pasaron las 43 pruebas de las dos suites afectadas, las 127 del portal completo, TypeScript y las tres comprobaciones de paridad de la API.

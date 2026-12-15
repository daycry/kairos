# Kairos · Revisión de producto y mantenimiento

Fecha de referencia 2026-12-15. Revisión sobre `b7af27e`, con el control de acceso aún pendiente de las revisiones y del ensayo de cierre de [su iniciativa](../2026-11-19-access-control/tasks.md).

## Cómo se eligieron las mejoras

Se priorizaron los problemas que se pueden reproducir con datos sintéticos, afectan al trabajo diario y admiten una prueba de regresión. Una búsqueda que oculta una tarea, un reintento que cambia la identidad de la operación y una cola que oculta fallos antiguos tienen una consecuencia visible. Las tres correcciones se pueden hacer sin migraciones ni cambios en el contrato de las 34 herramientas MCP.

### Medición de partida

**110 ficheros · 24678 líneas de código** · duplicado **3.3 %** (140 bloques) · funciones largas **250** (> 30 líneas) · anidamiento máx. **10** · TODO/FIXME/HACK **0** · hotspots 110 ficheros cambiados en 90 días

El informe de `code-health` usa ventanas de ocho líneas y excluye las pruebas y las dependencias externas, entre ellas 14 ficheros versionados en `client/lib/vendor/`. Se midieron Python, TypeScript y JavaScript, tratando la extensión `.mjs` como JavaScript. Los tamaños de función se estiman con expresiones regulares. Por ejemplo, el cálculo de `worker.py:60` abarca varias funciones de la clase que sigue. La métrica sirve para priorizar la lectura.

| Componente | Evidencia | Decisión |
|---|---|---|
| Portal | `web/src/memory-portal.ts` tenía 618 líneas de código y ocho niveles de anidamiento. En `listView` se serializaba cada registro al filtrar. | Para operaciones, buscar en los campos del trabajo y en su estado traducido. Mantener el filtro al paginar y evitar peticiones al escribir. |
| Tablero de trabajo | `web/src/work-board.ts` buscaba solo en el proyecto, la lista y las claves de las tareas. Cada redibujado creaba botones nuevos. | Buscar en los datos de las tareas. Compartir la normalización del texto. Conservar cada confirmación pendiente por destino, lista, versión y tarea. |
| Cliente | `client/lib/outbox.mjs` recorría la cola varias veces y exponía únicamente las últimas 20 entradas. | Obtener contadores, cambios recientes y los primeros 20 fallos pendientes en una pasada. Limitar los resúmenes a identificadores y estado. |
| API y MCP | `server/memory_platform/app.py` cambió 40 veces en 90 días. Hay 12 líneas similares entre `app.py:163` y `mcp/kairos_mcp/limits.py:10`. | Mantener ambos componentes instalables por separado. Conservar las pruebas de contrato y la paridad del portal para verificar la comunicación. |
| Búsqueda, trabajos y almacenamiento | Las pruebas de migración, la evaluación de búsqueda y la suite de PostgreSQL del PR #10 pasaron en CI. Los filtros añadidos actúan sobre datos ya cargados. | Mantener la ordenación, los cursores y el procesamiento de trabajos del servidor. Comprobar la interfaz con PostgreSQL y Chromium aislados. |
| Operación y despliegue | `scripts/deploy-memory.py` cambió 43 veces en 90 días. El mayor bloque repetido corresponde a 75 líneas de evidencia histórica y `scripts/frozen_evidence.py`. | Conservar las evidencias congeladas. Evitar cambios en el procedimiento de despliegue durante el cierre de acceso. |

## Resultado de la repetición del servidor

En la rama de acceso, [CI del hito B](https://github.com/daycry/kairos/actions/runs/49577546753) y [CI del hito C](https://github.com/daycry/kairos/actions/runs/49582272238) pasaron sus seis controles. La repetición completa en Docker local obtuvo 2211 de 2212. En `test_negative_redaction_families_at_the_request_size_limit` un caso consumió 14,219 segundos de CPU con un límite de 10. El mismo test, repetido por separado con el mismo código en la imagen de fixtures y sin red, dio un máximo de 8,109 segundos. Se conserva el umbral. Esta variación sigue pendiente de caracterización en el equipo local.

## Verificación del paquete del cliente

En el primer commit del [PR #11](https://github.com/daycry/kairos/pull/11), las 923 pruebas lanzadas por `npm test` pasaron. La ejecución posterior del empaquetado falló dos veces en la medición de CPU de captura. El lanzador en proceso compartía la máquina virtual de JavaScript entre archivos y solo importaba siete de las nueve suites. Faltaban las del contrato de redacción y el diagnóstico de la cola.

La verificación del paquete en el repositorio ejecuta cada archivo en su propio proceso, con el paralelismo normal de Node. La primera verificación aislada en serie pasó en GitHub, pero superó los 15 minutos en Windows. Se mantiene el plazo original de 15 minutos para el conjunto. Una prueba coteja los archivos descubiertos con la lista de `npm test`. Se mantienen los umbrales de tiempo y de coste relativo. El contenedor que solo monta el cliente informa de la ausencia del contrato externo. La CI del repositorio incluye ese contrato.

## Límite del cambio

Los filtros se aplican solo a la información cargada. El cliente conserva el orden de las últimas modificaciones y su salida anterior. `attention` complementa `recent` y puede incluir entradas que aparezcan en ambas listas. Las operaciones de reintento y retirada siguen siendo explícitas. No se modifican la instalación, la base desplegada ni los datos del usuario.

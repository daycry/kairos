---
generacion:
  inicio: 2026-11-20T09:02:13Z
  fin: 2026-11-20T09:35:36Z
  fuente: medido
  fuente_id: src-8ffaaac4e3b9a11805b5148dbea387f65be01b42fba05cbf3ca54c4b799a95c8
  ventana_id: win-dda81c1e73804eb983428ca6945fdc42
  revision_medicion: 1
  medicion_persistida: true
  tokens_reales: { entrada: 78, salida: 219170, cache_creacion: 620863, cache_lectura: 10449331, respuestas: 39 }
  eur: null               # precioTokens no fiable: ejecutar rates-verify
  horas_ia: 2.8
  duracion: 2h 48m         # reloj: 33m
  ratio_usado: 300000     # default no calibrado
  # ventana compartida con improvement-plan.md
verificacion: obligatoria   # cada T-XX lleva `- **Verificación**:`; lo exige ledger-lint (exit 1 si falta)
test-plan: test-plan.md
---

# Checklist de Tareas — Control de acceso y privacidad (Iniciativa 4 de Kairos)

| | |
|---|---|
| **Estado** | completado |
| **Fecha** | 2026-11-20 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md) |
| **Diseño** | [`design.md`](./design.md) — opción O2 «Costuras de acceso» |

> **⚠️ Ledger canónico de progreso.** Este fichero es la **fuente única de verdad** del avance del plan. **Cualquier** implementador —el agente `implementer`, el chat principal, o un orquestador SDD externo— **debe** marcar aquí cada tarea (checkbox + estado) al completarla y actualizar el resumen. Los ledgers propios de otras herramientas son **espejo**, no fuente.

> **Cifras.** Por tarea, las horas humanas, IA y de supervisión (≈ 25 % de las horas IA) son **base** (sin margen) y estimadas; el coste de los tokens queda ⚠️ por verificar; las filas de fase y el resumen llevan el **+20 %** ya aplicado. Cada tarea y **cada intento de revisión** abre y cierra `usage-meter` y anota su JSON en `Notas`. El implementer no escribe en `docs/roadmap/**/testing/` (reservado a `qa`): las evidencias van al ledger o junto a los tests.

> **Restricciones duras (valen para todas las tareas).** Nada contra la base desplegada, ni contra contenedores, volúmenes o redes `knowledge-graphs-*`, ni contra el portal desplegado (`127.0.0.1:5173`). Migraciones solo aditivas: la versión 13 se define entera en T-06 y no se reabre. El contrato MCP (`docs/contracts/kairos-mcp.json`) no cambia. Nada se publica (`npm publish`, `docker push`). Docker en primer plano y de uno en uno; ensayos y mediciones en proyectos Compose `kairos-acc-*` desechables. Ningún secreto real en el repositorio ni en una imagen. `web/nginx.conf` y `docker-compose.yml` los usa la instalación desplegada: sus cambios le llegan en su próximo `up` (Iniciativa 5) y ninguna tarea recrea servicios reales. Fin de línea conservado (`.gitattributes` es `* -text`).

> **Protocolo de cierre de fase** (tareas «Cierre de fase»). (1) Ejecutar las suites que cita la tarea, en primer plano y de una en una. (2) Anotar `MEMORY_TEST_RESULT`. (3) Subir el mínimo al recuento observado, nunca bajarlo, en los **cuatro sitios**: `KAIROS_MIN_TESTS` de `.github/workflows/ci.yml` (con su comentario de historia), `MIN_FLOOR` de `scripts/tests/test_ci_workflow.py`, y «(N pruebas)» de `docs/operations.md` y de `README.md`. (4) La CI externa puede no ejecutarse: la ejecución local en Docker cierra el criterio y se anota en `Notas`. (5) Archivar las notas de la fase: `python3 "$SHAREDKIT/ledger-archive.py" docs/roadmap/2026-11-19-access-control --apply`.

> **Protocolo de revisión adversarial** (tareas «Revisión adversarial de la fase»). Dos lentes sobre el diff de la fase: A (contrato, seguridad, regresiones y alcance declarado, frente a los CA, los campos `Archivos` y las restricciones duras) y B (mutantes: cada control nuevo se quita y su prueba debe fallar). Cada hallazgo se corrige para la clase entera. Cada fix que añade comportamiento se revisa como código nuevo, con lentes completas sobre su diff (CA-35), y suma un intento. Cada intento abre y cierra `usage-meter` y deja una fila en `review.md`. La fase cierra sin Critical ni Important abiertos, con los Minor aceptados listados con su motivo y con las suites en verde; si un fix añade pruebas, se repite el protocolo de cierre y el mínimo vuelve a subir.

> **Tamaño del ledger.** Límite práctico de 245.000 bytes. Las notas de tarea son breves; el detalle va a `execution-history.md` al cerrar cada fase.

> **Dependencia externa (no es tarea):** los tres PR (T-34 hito A, T-70 hito B y T-106 hito C) solo se abren con el OK expreso del usuario; no se hacen merges ni se publica nada.

```curation-refs-v1
[
  {
    "candidate": "docs/knowledge/candidates/pending/2026-11-20-access-seams-server-capabilities.md",
    "sha256": "82c84969b6f7aa0f69e0aa780d2220973e11cbe43300506e3999469d7d9d7635"
  }
]
```

---

## Resumen de progreso

| Fase | Completadas | Total | Progreso | H. humanas (real/est) | H. IA ejec. (real/est) | Supervisión (real/est) | Tokens (real/est) |
|------|------------|-------|----------|-----------------------|------------------------|------------------------|-------------------|
| Fase 1 — Medición de scrypt y guarda del resolvedor (CA-09, CA-38 a) | 5 | 5 | 100% | 0 / 19.8h | 4.77 / 6.3h | 0 / 1.6h | 0 / 1570 k |
| Fase 2 — Esquema 13, scrypt y contraseñas (C-01) | 7 | 7 | 100% | 0 / 36.0h | 3.88 / 3.7h | 0 / 0.9h | 0 / 924 k |
| Fase 3 — Usuarios, permisos y sesiones (C-01) | 6 | 6 | 100% | 0 / 36.0h | 6.05 / 3.7h | 0 / 0.9h | 0 / 924 k |
| Fase 4 — Claves: caducidad, último uso, rotación y `kairos doctor` (C-01) | 7 | 7 | 100% | 0 / 48.0h | 3.11 / 4.9h | 0 / 1.2h | 0 / 1232 k |
| Fase 5 — Login que no se bloquea entre clientes (C-02) | 5 | 5 | 100% | 0 / 43.2h | 6.28 / 4.4h | 0 / 1.1h | 0 / 1109 k |
| Fase 6 — Cierre del hito A: acceso que se puede retirar | 4 | 4 | 100% | 0 / 9.6h | 1.23 / 3.5h | 0 / 0.9h | 0 / 873 k |
| Fase 7 — Mediciones del hito B y superficie de secretos (C-06) | 8 | 8 | 100% | 0 / 44.4h | 8.09h / 12.3h | 0 / 3.1h | 0 / 3082 k |
| Fase 8 — Redacción: casos compartidos, patrones y entropía (C-04) | 6 | 6 | 100% | 0 / 42.0h | 4.11 / 4.3h | 0 / 1.1h | 0 / 1078 k |
| Fase 9 — Redacción en todas las rutas y de extremo a extremo (C-04) | 5 | 5 | 100% | 0 / 34.8h | 0.86 / 3.6h | 0 / 0.9h | 0 / 893 k |
| Fase 10 — Límites en el servidor: clases, tasa, cuota y flujos (C-03) | 7 | 7 | 100% | 0 / 60.0h | 1.73 / 6.2h | 0 / 1.5h | 0 / 1540 k |
| Fase 11 — Límites en `kairos-mcp` y en el cliente (C-03) | 6 | 6 | 100% | 0 / 38.4h | 2.99 / 3.9h | 0 / 1.0h | 0 / 986 k |
| Fase 12 — Cierre del hito B: clientes acotados y secretos fuera | 4 | 4 | 100.0% | 0 / 9.6h | 1.6 / 3.5h | 0 / 0.9h | 0 / 873 k |
| Fase 13 — Capacidades del servidor y base del portal (C-05, C-08) | 7 | 7 | 100% | 0 / 35.7h | 5.75 / 3.7h | 0 / 0.9h | 0 / 916 k |
| Fase 14 — Portal: «Mi cuenta» y «Claves para agentes» (C-08) | 6 | 6 | 100.0% | 0 / 42.3h | 0 / 4.3h | 0 / 1.1h | 0 / 1086 k |
| Fase 15 — Portal: «Usuarios», alta delegada y paridad (C-08) | 9 | 9 | 100.0% | 0 / 54.6h | 0 / 5.6h | 0 / 1.4h | 0 / 1401 k |
| Fase 16 — Identidad: guía probada y extensibilidad (C-05) | 5 | 5 | 100.0% | 0 / 23.4h | 0 / 2.4h | 0 / 0.6h | 0 / 601 k |
| Fase 17 — Revisión del hito C y revisión de seguridad (C-07) | 5 | 5 | 100.0% | 0 / 27.0h | 0 / 5.3h | 0 / 1.3h | 0 / 1320 k |
| Fase 18 — Cierre del hito C y de la iniciativa: ensayo, versión 0.4.2 y PR | 4 | 4 | 100.0% | 0 / 11.4h | 0 / 1.2h | 0 / 0.3h | 0 / 293 k |
| **TOTAL** | **106** | **106** | **100.0%** | **0 / 616.2h** | **41.52 / 82.8h** | **0 / 20.7h** | **0 / 20700 k** |

> **Imputación externa opcional.** El adaptador elegido recibe las mediciones disponibles y aplica su contrato de jornada, supervisión e idempotencia. No inventes tiempo real ni recalcules horas fuera de su dueño; sin integración los datos permanecen locales.

---

## Fase 1 — Medición de scrypt y guarda del resolvedor (CA-09, CA-38 a)

**Estado**: completado · **Hito**: A · **Estimado**: 19.8h (16.5h base, de ellas 4h de revisión adversarial) · **Real**: 4.77h IA (medido; revisión del orquestador sin medir) · **Coste est.**: 990 € · **Tokens est.**: 1570 k

### T-01 — Medición previa de scrypt en `memory-api`, `memory-bootstrap` y `memory-admin` (CA-09)

- **Changelog**: Interno: medición previa del coste de scrypt en los contenedores que lo derivan; confirma n=2^17.
- **Estado**: completado
- **Cerrada**: 2026-11-20
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 4.00h · real 0.38h (medido)
- **Supervisión**: est. 1.00h · real —
- **Previsión IA**: 1104 k in / 96 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: devops
- **Archivos**: `scripts/measure-scrypt.py`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md` (tabla «Valores medidos»), `docs/roadmap/2026-11-19-access-control/execution-history.md` (JSON de la medición; fichero nuevo del historial, añadido con nota), `scripts/tests/test_measure_scrypt.py` (fichero nuevo del fix1, gap 9, añadido con nota)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] La medición queda en `Notas` y en «Valores medidos» **antes** de T-07: parámetros definitivos, huecos de `MEMORY_LOGIN_CONCURRENCY` y si hay que subir `MEMORY_BOOTSTRAP_MEM_LIMIT`
- [x] Corre con `docker run --memory=<mem_limit> --network=none` sobre una imagen local, de uno en uno; nada `knowledge-graphs-*`
- [x] Si `n=2^17` no cabe en 256 MB, la decisión (subir el límite de `memory-bootstrap` o usar `n=2^16, p=2`) queda escrita con su motivo

**Subtareas**
- [x] Escribir el script (imagen `operator` local, un contenedor por límite)
- [x] Ejecutar y anotar las tres hipótesis de DC-5
- [x] Proponer valores y escribirlos en el plan

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-02 — Guarda del resolvedor: `is_admin`, excepciones cerradas y módulos autorizados a escribir (CA-38 a)

- **Changelog**: Interno: una prueba comprueba que solo el resolvedor lee permisos y que solo cuatro módulos escriben las tablas de permisos y credenciales.
- **Estado**: completado
- **Cerrada**: 2026-11-20
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 4.11h (medido; 0.13h la tarea y los fixes 1 a 12: 0.47, 0.19, 0.17, 0.54, 0.15, 0.29, 0.30, 0.60, 0.52, 0.27, 0.33 y 0.15h)
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_auth_cache.py`, `server/requirements-test.txt` (fichero nuevo del fix8: `pglast`, solo etapa `test`), `server/memory_platform/Dockerfile` (fix8, una línea `pip install` en la etapa `test`), `docs/roadmap/2026-11-19-access-control/design.md` (nota DC-1)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Una lectura nueva fuera del resolvedor y de la lista deja el test en rojo, y cada excepción lleva su justificación en el propio test
- [x] Un `INSERT`, `UPDATE` o `DELETE` sobre `actors`, `project_grants`, `api_keys` o `web_sessions` fuera de los cuatro módulos deja el test en rojo (mutante comprobado)
- [x] El rojo inicial enumera exactamente los cuatro lectores de DC-1 y queda anotado como `RED:`

**Subtareas**
- [x] Recorrido de lectores con `is_admin` y excepciones
- [x] Lista de módulos escritores y mutante

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-03 — Lectores de permisos al resolvedor: `_describe`, `_visible_projects`, `_admin_somewhere` y `/metrics`

- **Changelog**: Interno: los permisos de una credencial, los proyectos visibles, el derecho a listar claves y el acceso a las métricas se deciden en un único punto del servidor, sin cambiar ninguna respuesta.
- **Estado**: completado
- **Cerrada**: 2026-11-20
- **Tiempo humano**: est. 3.5h · real —
- **Tiempo IA (ejec.)**: est. 0.36h · real 0.23h (medido)
- **Supervisión**: est. 0.09h · real —
- **Previsión IA**: 99 k in / 9 k out tok · ⚠️ verificar €
- **Dependencias**: T-02
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_auth.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_auth.py`, `server/memory_platform/tests/test_metrics.py`, `server/memory_platform/tests/store_surface.json`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] El test de T-02 pasa a verde sin ampliar la lista de excepciones
- [x] `/metrics` en modo `admin` deja de fiarse del `is_admin` del diccionario del actor y responde igual que antes
- [x] Las respuestas de `/v1/auth/me`, `/v1/projects` y `/v1/keys` no cambian; `store_surface.json` solo crece

**Subtareas**
- [x] Extraer las tres funciones
- [x] Cambiar `/metrics`
- [x] Suite

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-04 — Cierre de fase: suites y subida del mínimo

- **Changelog**: Interno: la CI exige ahora al menos 1601 pruebas del servidor.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.05h (medido)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-03
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-05 — Revisión adversarial de la fase (dos lentes)

- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-04
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 2 — Esquema 13, scrypt y contraseñas (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 36.0h (30h base, de ellas 15h de revisión adversarial) · **Real**: 3.88h IA (medido; incluye 0.94h de fix1, 0.52h de fix2 medidas el 2026-11-26 en T-08 y T-11 y 0.76h de fix3 en T-10; las horas de fix2 del 2026-11-23 no constan; revisión T-12 del orquestador sin medir) · **Coste est.**: 1.800 € · **Tokens est.**: 924 k

### T-06 — Esquema 13: columnas e índices de los tres hitos, de una vez (CA-10)

- **Changelog**: El esquema pasa a la versión 13 con columnas e índices nuevos; actualizar desde 0.4.1 conserva usuarios, sesiones y claves.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 0.26h (medido, incluye 0.09h de fix1)
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-05
- **Tipo**: db
- **Archivos**: `server/memory_platform/schema.sql`, `server/memory_platform/tests/test_migrations_additive.py`, `server/memory_platform/tests/schema_history.py`, `server/memory_platform/tests/test_queue_indexes.py` (añadido con nota: ajuste del recuento de índices a los de `jobs`)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Solo `ADD COLUMN` y `CREATE INDEX`, ninguna tabla nueva; `test_migrations_additive.py` pasa
- [x] Tras actualizar desde 0.4.1 con usuarios, sesiones y claves sembrados, todos siguen valiendo y las claves conservan «sin caducidad»
- [x] Lo creado coincide con DC-6 (prueba por catálogo, no por texto SQL)

**Subtareas**
- [x] Escribir la migración
- [x] Caso de actualización desde 0.4.1
- [x] Prueba por catálogo

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-07 — `passwords.py`: scrypt con el coste medido, hash ficticio, techo y rehash (CA-09)

- **Changelog**: Las contraseñas se guardan con un scrypt más costoso; las antiguas se actualizan solas en el primer inicio de sesión correcto.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 2.5h · real —
- **Tiempo IA (ejec.)**: est. 0.26h · real 0.79h (medido, incluye 0.10h de fix1)
- **Supervisión**: est. 0.06h · real —
- **Previsión IA**: 71 k in / 6 k out tok · ⚠️ verificar €
- **Dependencias**: T-01, T-06
- **Tipo**: backend
- **Archivos**: `server/memory_platform/passwords.py`, `server/memory_platform/auth.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/tests/test_passwords.py`, `server/memory_platform/tests/test_auth.py`, `server/memory_platform/tests/__init__.py` (añadido con nota: la suite corre a n=2^14)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Un hash nuevo usa los parámetros definitivos; uno antiguo verifica y queda sustituido tras el primer login correcto
- [x] Usuario inexistente o deshabilitado: una derivación de coste objetivo, igual que una contraseña incorrecta (contador de derivaciones, sin medir tiempos)
- [x] Parámetros guardados por encima del objetivo se rechazan sin derivar

**Subtareas**
- [x] Prueba en rojo
- [x] Mover scrypt y subir `maxmem`
- [x] Rehash en la transacción que abre la sesión

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-08 — Tope de logins simultáneos: semáforo que una sola IP no puede llenar (CA-09)

- **Changelog**: El inicio de sesión acota las verificaciones simultáneas; saturado responde 503 `login_busy` con `Retry-After`.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 2.5h · real —
- **Tiempo IA (ejec.)**: est. 0.26h · real 0.84h (medido, incluye 0.19h de fix1 y 0.06h de fix2)
- **Supervisión**: est. 0.06h · real —
- **Previsión IA**: 71 k in / 6 k out tok · ⚠️ verificar €
- **Dependencias**: T-07
- **Tipo**: backend
- **Archivos**: `server/memory_platform/passwords.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/errors.py`, `server/memory_platform/tests/test_passwords.py`, `docker-compose.yml`, `docs/configuration.md` (añadido con nota: fila de `MEMORY_LOGIN_CONCURRENCY`), `docs/roadmap/2026-11-19-access-control/design.md` (añadido con nota: orden de las tres rutas que derivan y límite de tiempo declarado en DC-5, revisión fase 2, intento 1, commit 6fe2ef5)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Con N logins simultáneos (N = huecos + 5) nunca hay más derivaciones a la vez que huecos (barrera y reloj inyectados, sin `sleep`) y el resto recibe 503 `login_busy`
- [x] Una misma IP no ocupa dos huecos; `login_busy` no suma al contador de fallos de la IP
- [x] El Compose define `MEMORY_LOGIN_CONCURRENCY` y, si T-01 lo pidió, el nuevo `MEMORY_BOOTSTRAP_MEM_LIMIT`

**Subtareas**
- [x] Prueba en rojo
- [x] Semáforo y espera acotada
- [x] 503 con `Retry-After`

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-09 — `store_access.py`: una puerta para los cambios de acceso y cambio de contraseña (CA-01)

- **Changelog**: Nuevo `POST /v1/auth/password`: cambia la contraseña y cierra las demás sesiones del usuario.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real 0.47h (medido, incluye 0.42h de fix1)
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-08
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/store.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/auth.py`, `server/memory_platform/tests/test_access_password.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `docs/contracts/memory-platform.openapi.json`, `docs/roadmap/2026-11-19-access-control/design.md` (añadido con nota: recuento acotado por la clave primaria y su límite en DC-5, revisión fase 2, intento 2, hueco 2, commit 66c948e)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Con la actual correcta: la antigua ya no inicia sesión, la nueva sí, la otra sesión recibe 401 en su petición siguiente y hay evento `password.changed`
- [x] Con la actual incorrecta no cambia nada y cuenta como fallo de login de esa IP; nueva de menos de 12 caracteres → 422 `invalid_password`
- [x] El escritor termina en `_access_changed` y lo ve el recorrido de `test_auth_cache.py:359`; con una clave, la ruta responde 403

**Subtareas**
- [x] Prueba en rojo (oráculo de A-01)
- [x] Mixin y `_access_changed`
- [x] Ruta, modelo y OpenAPI

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-10 — `admin set-password --username --password-file` (CA-02)

- **Changelog**: Nuevo `admin set-password`: el operador recupera una cuenta y cierra todas sus sesiones. `admin bootstrap`, `admin set-password` y los scripts de despliegue, aceptación y ensayo leen el fichero de contraseña igual: solo quitan un salto de línea final (ya no recortan espacios) y un fichero que no es UTF-8 o que empieza por BOM da `password_file_invalid`.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real 0.95h (medido, incluye 0.14h de fix1 y 0.76h de fix3)
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-09
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_auth_cache.py` (añadido con nota: `NOT_REQUEST_PATHS`), `server/memory_platform/tests/store_surface.json` (añadido con nota: método nuevo del store), `server/memory_platform/store_auth.py` (añadido con nota: bloqueo de `create_key`, revisión fase 2 intento 2, hueco 1), `docs/operations.md` (añadido con nota: lectura del fichero de secreto de `bootstrap`, hueco 5), `scripts/deploy-memory.py`, `scripts/accept-native-clients.py`, `scripts/rehearse-reliable-operations.py`, `scripts/tests/test_bootstrap_password_file.py`, `scripts/tests/test_rehearse_reliable_operations.py` (añadidos con nota: lectores de `secrets/bootstrap_password` con la regla de `password_from_file`, revisión fase 2 intento 3, gaps 1 y 2, fix3)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Cambia la contraseña, revoca todas las sesiones y queda auditado
- [x] La salida y los logs no contienen la contraseña ni su hash (prueba sobre stdout, stderr y eventos)
- [x] `admin.py` no ejecuta SQL propio para ello

**Subtareas**
- [x] Prueba en rojo
- [x] Subcomando sobre el escritor del store

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-11 — Cierre de fase: suites y subida del mínimo

- **Changelog**: El esquema pasa a la versión 13; las contraseñas usan un scrypt más costoso con tope de verificaciones simultáneas; nuevos `POST /v1/auth/password` y `admin set-password`.
- **Estado**: completado
- **Cerrada**: 2026-11-23
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.57h (medido, incluye 0.46h de fix2, con la espera de la suite)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-10
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-12 — Revisión adversarial de la fase (dos lentes)

- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 15h · real —
- **Tiempo IA (ejec.)**: est. 1.54h · real —
- **Supervisión**: est. 0.39h · real —
- **Previsión IA**: 425 k in / 37 k out tok · ⚠️ verificar €
- **Dependencias**: T-11
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 3 — Usuarios, permisos y sesiones (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 36.0h (30h base, de ellas 15h de revisión adversarial) · **Real**: 6.05h IA (medido, suma de T-13 a T-17; incluye 0.91h del fix1 en T-13..T-17; revisión T-18 del orquestador sin medir) · **Coste est.**: 1.800 € · **Tokens est.**: 924 k

### T-13 — Deshabilitar y rehabilitar usuario: `PATCH /v1/users/{id}`, `admin disable-user` y `enable-user` (CA-03)

- **Changelog**: Nuevos `PATCH /v1/users/{id}`, `admin disable-user` y `admin enable-user`: al deshabilitar un usuario, sus sesiones y claves dejan de valer al instante.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real 4.01h (medido; incluye montar el arnés de pruebas dirigidas y de mutantes que reutilizan T-14 a T-16; fix1 de la fase 3: 0.44h)
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-12
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/admin.py`, `server/memory_platform/tests/test_access_users.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/store_auth.py` (añadido con nota: fix1 de la fase 3, gap 1, bloqueo del delegante en `create_user`)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Con una sesión y dos claves: tras deshabilitar, las tres reciben 401 en su petición siguiente y el login responde como una contraseña incorrecta; al rehabilitar vuelven las claves no revocadas, no las sesiones
- [x] 409 al deshabilitarse a uno mismo o al último administrador activo, también con dos peticiones concurrentes y desde `admin` (código ≠ 0); eventos `user.disabled` y `user.enabled`
- [x] Los subcomandos tienen el mismo efecto y auditoría que la ruta, sin SQL propio en `admin.py`

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor, ruta y subcomandos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-14 — Sustituir permisos por proyecto: `PUT /v1/users/{id}/grants` (CA-04)

- **Changelog**: Nuevo `PUT /v1/users/{id}/grants`: un administrador sustituye los permisos por proyecto de un usuario, con efecto en la petición siguiente.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 1.05h (medido; fix1 de la fase 3: 0.09h)
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-13
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_access_users.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/store_surface.json` (añadido con nota: método nuevo `replace_grants` en la superficie de `Store`), `docs/operations.md` (añadido con nota: fix1 de la fase 3, formato de `grants.replaced`)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] La petición siguiente de la sesión y de las claves del usuario sobre un proyecto retirado responde como un proyecto sin acceso (404 o 403, según el contrato actual)
- [x] Evento `grants.replaced` con los permisos anteriores y los nuevos
- [x] Proyectos o permisos inexistentes → 422, sin cambio parcial

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor y ruta

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-15 — Sesiones: listar y cerrar las propias, cerrar las de otro usuario (CA-05)

- **Changelog**: Cada usuario ve y cierra sus sesiones; el administrador global lista y cierra las de otro usuario.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.48h (medido; fix1 de la fase 3: 0.17h)
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-14
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_access_sessions.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/store_surface.json` (añadido con nota: tres métodos nuevos en la superficie de `Store`)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Cada sesión cerrada recibe 401 en su petición siguiente; la actual sigue valiendo
- [x] La lista no expone hashes ni tokens de sesión
- [x] Cerrar sesiones ajenas sin ser administrador global → 403; evento `sessions.revoked`

**Subtareas**
- [x] Prueba en rojo
- [x] Guardar `client_ip` al abrir sesión
- [x] Rutas y modelos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-16 — Contrato y tabla de rutas de las acciones de acceso

- **Changelog**: El OpenAPI de `/v1` documenta las rutas nuevas de contraseña, usuarios, permisos y sesiones.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 0.24h (medido; fix1 de la fase 3: 0.07h)
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-15
- **Tipo**: backend
- **Archivos**: `docs/contracts/memory-platform.openapi.json`, `scripts/export-contracts.py`, `server/memory_platform/tests/test_contract_additive.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/app.py` (añadido con nota: `operationId` duplicado de `GET /v1/auth/sessions` corregido y una línea en blanco de más), `server/memory_platform/tests/test_access_users.py` y `server/memory_platform/tests/test_access_sessions.py` (añadidos con nota: solo líneas en blanco de más que dejaron las ediciones de la fase, commit 65a1919)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] `test_contract_additive.py` pasa para ambos contratos; `kairos-mcp.json` sin cambios
- [x] Cada ruta nueva responde 401 con una credencial revocada, caducada o de un usuario deshabilitado (tabla de rutas)
- [x] Toda acción con sesión que cambia estado exige origen permitido y token CSRF

**Subtareas**
- [x] Exportar contratos
- [x] Ampliar la tabla de rutas

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-17 — Cierre de fase: suites y subida del mínimo

- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-11-26
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.27h (medido; la suite completa, 47 min de reloj, corre fuera de la medición de tokens; fix1 de la fase 3: 0.14h)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-16
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `docs/roadmap/2026-11-09-retrieval-quality/spec.md` (añadido con nota: lo cambió el commit 6a0706f del orquestador, «Roadmap index: retrieval-quality marked implemented», hecho en esta rama durante la fase; ninguna tarea de la fase lo toca, se declara para que `scope-check --base main` lo cuente)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-18 — Revisión adversarial de la fase (dos lentes)

- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 15h · real —
- **Tiempo IA (ejec.)**: est. 1.54h · real —
- **Supervisión**: est. 0.39h · real —
- **Previsión IA**: 425 k in / 37 k out tok · ⚠️ verificar €
- **Dependencias**: T-17
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 4 — Claves: caducidad, último uso, rotación y `kairos doctor` (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 48.0h (40h base, de ellas 20h de revisión adversarial) · **Real**: 3.11h IA (medido; incluye fix1 y fix2; 0.18h del fix2 de T-20 estimadas y no sumadas; revisión T-25 del orquestador sin medir) · **Coste est.**: 2.400 € · **Tokens est.**: 1232 k

### T-19 — Claves: caducidad opcional, `expires_at` visible y `last_used_at` (CA-06)

- **Changelog**: Una clave puede crearse con caducidad opcional; la lista de claves muestra su caducidad y su último uso, y `/v1/auth/me`, `expires_at`.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real 1.40h (medido; fix1 de la fase 4: 0.53h, ventana que incluye también el código y las pruebas de T-20 y T-22; fix2: 0.16h, ventana 14:38-15:03Z, incluye el texto de T-23)
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-18
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_auth.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_access_keys.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/store_pool.py`, `server/memory_platform/probe.py`, `server/memory_platform/tests/test_probe_provisioning.py` (añadidos con nota: fix1 de la revisión de la fase 4, gaps 8 y 9: la espera corta de conexión de `last_used_at` y la comprobación de la sonda que no es un uso), `server/memory_platform/observability.py` (añadido con nota: fix2, intento 2, fila 2: `key_id` en el vocabulario cerrado de campos del log)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin caducidad la clave no caduca; con caducidad recibe 401 al vencer (fila fechada hacia atrás, sin `sleep`); una caducidad en el pasado al crear → 422
- [x] Las claves anteriores a la migración conservan «sin caducidad»; los campos nuevos son aditivos en el OpenAPI
- [x] Cien peticiones seguidas producen una sola escritura de `last_used_at` (reloj inyectado); un `FOR SHARE` sobre la fila no hace fallar la petición

**Subtareas**
- [x] Pruebas en rojo
- [x] Modelo, escritor, listados y escritura acotada

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-20 — Rotación con gracia: `POST /v1/keys/{id}/rotate` (CA-07)

- **Changelog**: Nuevo `POST /v1/keys/{id}/rotate`: el dueño de la clave o el administrador general emiten una clave nueva y la antigua sigue valiendo durante un periodo de gracia (24 h por defecto).
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real 1.12h (medido; fix1 de la fase 4: 0.23h; el código y las pruebas del fix1 están en la ventana de T-19; fix2: 0.18h estimado, ventana 14:22-14:32Z sin transcripciones, no sumado)
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-19
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/store_surface.json` (añadido con nota: el método nuevo `rotate_key` en la superficie de `Store`)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] La antigua vale hasta el fin de la gracia y después recibe 401; con gracia 0, en la petición siguiente (filas fechadas hacia atrás)
- [x] 409 sin emitir clave al rotar una revocada, una caducada o una ya rotada en gracia, también con dos rotaciones concurrentes
- [x] La clave nueva solo aparece en la respuesta de la rotación; evento `key.rotated` sin el token

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor con `replaced_by`
- [x] Ruta, modelo y OpenAPI

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-21 — `kairos doctor`: caducidad guardada, aviso a 14 días y «caducada» frente a «inválida» (CA-08)

- **Changelog**: `kairos doctor` avisa cuando una clave con caducidad vence en menos de 14 días y distingue una clave caducada de una inválida.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 0.02h (medido; el trabajo de la tarea está medido en la ventana de T-19, ver Notas)
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-20
- **Tipo**: client
- **Archivos**: `client/lib/mcp.mjs`, `client/lib/lifecycle-config.mjs`, `client/tests/mcp.test.mjs`, `client/README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Con reloj controlado y servidor simulado: avisa a menos de 14 días, no avisa sin caducidad y distingue «caducada» de «inválida» según el dato guardado
- [x] Otro fichero de clave (otro `prefix`) no hereda la caducidad
- [x] Ni los mensajes ni `credential.json` contienen la clave entera

**Subtareas**
- [x] Pruebas en rojo
- [x] Lectura de `/v1/auth/me` y `credential.json`
- [x] Mensajes de `doctor`

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-22 — Matriz de revocación: `/v1`, los dos `/mcp`, un flujo abierto y la sesión del portal (CA-11)

- **Changelog**: Interno: matriz de pruebas de revocación en todas las rutas.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.20h (medido; parte del trabajo está en las ventanas de T-19 y T-20, ver Notas; fix1 de la fase 4: 0.03h, su código y sus pruebas en la ventana de T-19)
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-21
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_revocation_matrix.py`, `server/memory_platform/tests/nginx_portal_probe.py`, `server/memory_platform/tests/chain_harness.py`, `server/memory_platform/tests/test_nginx_portal.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/auth.py`, `server/memory_platform/tests/test_access_users.py` (añadidos con nota: revocar la clave o cerrar la sesión con que se hace un alta en curso no la detiene; revisión de la fase 3, intento 2, gap 1)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Tres causas (revocar, caducar, deshabilitar al dueño) × cuatro rutas → 401 en la petición siguiente; el flujo se cierra en un sondeo más un margen
- [x] Sesión del portal cerrada o de un usuario deshabilitado → 401
- [x] Mutante: quitar el vaciado de caché de un escritor deja la matriz en rojo — cumplido por otra vía (revisión de la fase 4, intento 1, gap 10): la caché vive una transacción y la matriz no puede ver ese mutante; lo deja en rojo el recorrido estático (`WritersEmptyTheCacheTests`), y una caché que sobrevive a su transacción deja en rojo la matriz
- [x] Revocar la clave (`revoke_key`) o cerrar la sesión (logout) con que está en curso un `create_user` o un `create_key` bloquea la fila del dueño: el alta espera y falla con 401 sin crear nada; prueba en los dos órdenes y mutante (revisión de la fase 3, intento 2, gap 1)

**Subtareas**
- [x] Montar la matriz sobre los arneses existentes
- [x] Flujo abierto con sondeo controlado
- [x] Mutante

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-23 — Documentar credenciales: contraseña, usuarios, sesiones, claves y scrypt

- **Changelog**: Los manuales explican el cambio de contraseña, la baja de usuarios, las sesiones, la caducidad y la rotación de claves.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real 0.04h (medido; el borrador está en la ventana de T-20; fix1 de la fase 4: 0.01h; el texto se redactó en la ventana de T-19; fix2: también en la ventana de T-19)
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-22
- **Tipo**: docs
- **Archivos**: `docs/configuration.md`, `docs/operations.md`, `client/README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Nombres y valores coinciden con `config.py`
- [x] `docs/operations.md` explica la recuperación del administrador y qué significa cada 401, 409 y 503 nuevo

**Subtareas**
- [x] Redactar y cotejar con el código

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-24 — Cierre de fase: suites y subida del mínimo

- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.33h (medido; la suite completa, 33 min de reloj, corre fuera de la medición de tokens; fix1 de la fase 4: 0.15h; fix2: 0.10h, ventana 15:06-15:39Z)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-23
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-25 — Revisión adversarial de la fase (dos lentes)

- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Supervisión**: est. 0.51h · real —
- **Previsión IA**: 567 k in / 49 k out tok · ⚠️ verificar €
- **Dependencias**: T-24
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 5 — Login que no se bloquea entre clientes (C-02)

**Estado**: completado · **Hito**: A · **Estimado**: 43.2h (36h base, de ellas 18h de revisión adversarial) · **Real**: 6.28h IA (medido; T-26 a T-29 1.88h y las ejecuciones de Codex de los fix1 a fix3 4.40h, imputadas a T-30; lentes y verificación del orquestador sin medir) · **Coste est.**: 2.160 € · **Tokens est.**: 1109 k

### T-26 — Login: contar solo los fallos y bloquear por IP con `Retry-After` (CA-12, CA-13)

- **Changelog**: El inicio de sesión cuenta solo los fallos y bloquea por IP de cliente (10 fallos en 15 min, 429 con `Retry-After`); ya no bloquea por nombre de usuario. `MEMORY_LOGIN_IPV6_PREFIX` ajusta el cubo IPv6 y los fallos de cambio de contraseña producen 429 por usuario o cubo de IP.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real 1.22h (medido; la ventana incluye los borradores de las pruebas, los manuales, `web/nginx.conf` y `docker-compose.yml` de T-27 y T-28, escritos mientras corrían las pruebas)
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: T-25
- **Tipo**: backend
- **Archivos**: `server/memory_platform/auth.py`, `server/memory_platform/limits.py`, `server/memory_platform/passwords.py`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/observability.py`, `server/memory_platform/tests/test_login_limits.py`, `server/memory_platform/tests/test_auth.py`, `server/memory_platform/tests/test_auth_race.py`, `server/memory_platform/tests/test_observability.py`, `server/memory_platform/tests/test_prune_tables.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_access_password.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_contract_additive.py` (añadidos con nota: 429 de `POST /v1/auth/password` sin `Retry-After` (revisión fase 2, intento 2, gap 6; intento 3, gap 5); 404 y esquema `Error` en el OpenAPI (revisión fase 3, intento 2); `server/memory_platform/models.py` añadido con nota en T-26: el esquema `Error` declara su sobre con el modelo nuevo `ErrorBody`), `docs/configuration.md`, `server/memory_platform/tests/test_client_ip.py` y `docs/operations.md` (añadidos con nota en T-26: cubos, auditoría y 503 de la revisión de fase 5), `server/memory_platform/tests/test_auth_cache.py` (añadido con nota en T-26: excepción de la transacción compensatoria)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Treinta logins correctos seguidos desde la misma IP no producen 429
- [x] Diez fallos desde la IP `a` para U: el login correcto de U desde la IP `b` responde 200 y el undécimo de `a` recibe 429 con `Retry-After` ≥ 1
- [x] Veinte fallos concurrentes de una IP no dejan pasar más de diez verificaciones; una IP bloqueada no deriva scrypt ni ocupa hueco
- [x] `login_user_failures` se publica sin bloquear; ningún registro guarda la contraseña; `prune-tables` sigue purgando `login_attempts`
- [x] Los 429 de `POST /v1/auth/password` (`rate_limited` y `too_many_attempts`, `store_access.py`) salen del constructor único de DC-2 con `Retry-After` ≥ 1 (revisión de la fase 2, intento 2, gap 6)
- [x] El OpenAPI publica el 404 de `GET /v1/users/{id}/sessions` y el esquema `Error` declara el sobre real `{code, message}` (revisión de la fase 3, intento 2, fuera de lente)

**Subtareas**
- [x] Pruebas en rojo (oráculo de A-02) y de carrera
- [x] Contador de fallos, cubo por IP, métrica y variables

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-27 — IP real del cliente: `MEMORY_TRUSTED_PROXIES` y `X-Forwarded-For` en nginx (CA-14)

- **Changelog**: Nueva `MEMORY_TRUSTED_PROXIES`: detrás del proxy web, la API registra la IP real del cliente; el proxy envía `X-Forwarded-For`. Las redes nuevas `portal-api` y `portal-edge` se ajustan con `MEMORY_PORTAL_*`. Revisar cualquier `MEMORY_TRUSTED_PROXIES` explícito en `.env` y recrear `memory-api` y `memory-web`.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real 0.10h (medido; las pruebas, los manuales y los cambios de `web/nginx.conf` y `docker-compose.yml` se redactaron en la ventana de T-26)
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-26
- **Tipo**: backend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/auth.py`, `server/memory_platform/config.py`, `web/nginx.conf`, `docker-compose.yml`, `server/memory_platform/tests/test_client_ip.py`, `server/memory_platform/tests/test_nginx_routes.py`, `server/memory_platform/tests/test_compose_limits.py`, `docs/configuration.md`, `docs/operations.md`, `server/memory_platform/tests/test_nginx_portal.py` (añadido con nota en T-27: fijaba el texto exacto de `location = /health/ready`, que ahora lleva la cabecera), `scripts/deploy-memory.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_isolation.py` y `server/memory_platform/tests/nginx_portal_probe.py` (añadidos con nota en T-27: actualización, ensayo aislado y sonda de nginx), `scripts/diagnose-deployment.py`, `server/memory_platform/Caddyfile.example` y `docs/server-install.md` (añadidos con nota en T-27 por las filas 6 y 7 del fix3), `server/memory_platform/tests/test_deploy_rollback.py` (añadido con nota en T-27 por la comprobación previa de la fila 5)
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Un `X-Forwarded-For` de un par que no es de confianza se ignora: ni esquiva el bloqueo ni bloquea a otra IP
- [x] Con dos proxies de confianza encadenados se toma la dirección no fiable más a la derecha; una cabecera mal formada cae en la IP del par
- [x] `/metrics` en modo `internal` sigue respondiendo 404 a través del proxy; una lista de proxies inválida impide arrancar con un error claro
- [x] Los manuales documentan `MEMORY_TRUSTED_PROXIES`, `MEMORY_LOGIN_MAX_FAILURES` y `MEMORY_LOGIN_WINDOW`, cómo leer el 429 de login y el riesgo de una lista mal configurada

**Subtareas**
- [x] Pruebas en rojo
- [x] IP real en la API, nginx y Compose
- [x] Manuales

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-28 — Pruebas de login con proxy simulado y nginx real (CA-13, CA-14)

- **Changelog**: Interno: pruebas de login a través del proxy.
- **Estado**: completado
- **Cerrada**: 2026-11-27
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real 0.14h (medido; los borradores de las pruebas y de la sonda se escribieron en la ventana de T-26)
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-27
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_login_proxy.py`, `server/memory_platform/tests/nginx_portal_probe.py`, `server/memory_platform/tests/test_nginx_portal.py`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] A través de nginx real, la API registra la IP del cliente y no la del proxy
- [x] CA-13 completo a través del proxy: B recibe 200 y el undécimo intento de A, 429 con `Retry-After`
- [x] Mutante: quitar la cabecera de `web/nginx.conf` o la comprobación del par de confianza deja la prueba en rojo

**Subtareas**
- [x] Proxy simulado y encadenado
- [x] Caso con nginx real
- [x] Mutantes

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-29 — Cierre de fase: suites y subida del mínimo

- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-12-04
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.42h (medido con reloj; implementer Codex gpt-6.2-sol; 25 min 10 s)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-28
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-30 — Revisión adversarial de la fase (dos lentes)

- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-12-07
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real 4.40h (medido con reloj: las cuatro ejecuciones de Codex de los fix: fix1 1.27h, fix2 0.90h, fix3 1.06h cortada y 1.17h al retomarla; las lentes y la verificación del orquestador, sin medir)
- **Supervisión**: est. 0.46h · real —
- **Previsión IA**: 510 k in / 44 k out tok · ⚠️ verificar €
- **Dependencias**: T-29
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 6 — Cierre del hito A: acceso que se puede retirar

**Estado**: completado · **Hito**: A · **Estimado**: 9.6h (8h base) · **Real**: 1.23h IA (T-31 medido; T-33 y T-34 por reloj; T-32 sin medir) · **Coste est.**: 480 € · **Tokens est.**: 873 k

### T-31 — Ensayo aislado del hito A: revocación en todas las rutas y login que no bloquea a otro

- **Changelog**: Interno: ensayo aislado del hito A (revocación en todas las rutas y login entre clientes).
- **Estado**: completado
- **Cerrada**: 2026-12-07
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 0.40h (medido con reloj, 24 min 3 s)
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-30
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] Un solo proyecto `kairos-acc-a`, retirado al acabar; nada `knowledge-graphs-*`
- [x] La salida con las dos marcas queda en `Notas`
- [x] Si recrea un servicio, usa los mismos `-f` de Compose con que se creó (gotcha pendiente `2026-11-19-compose-recreate-loses-overrides.md`)

**Subtareas**
- [x] Script por etapas y su prueba con dobles
- [x] Ejecutar la etapa `a` en primer plano
- [x] Retirar el proyecto

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-32 — Revisión del diff completo del hito A

- **Changelog**: Interno: revisión del diff completo del hito A.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.50h · real — (sin medir: lentes, fix3 y cierre del orquestador; las ejecuciones de Codex de fix1, fix1b y fix2 no abrieron `usage-meter`)
- **Supervisión**: est. 0.62h · real —
- **Previsión IA**: 690 k in / 60 k out tok · ⚠️ verificar €
- **Dependencias**: T-31
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `scripts/tests/test_deploy_access_rollback.py`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_rehearsal_three_components.py` (fix1); fix2 y fix3 añadidos con nota: `server/memory_platform/passwords.py`, `server/memory_platform/tests/test_passwords.py`, `server/memory_platform/tests/test_access_keys.py`, `scripts/deploy-memory.py`, `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`, `docs/operations.md`, `docs/configuration.md`, `README.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] `review.md` tiene la sección «Hito A — diff completo» con el rango revisado y cero Critical/Important abiertos
- [x] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [x] Lentes completas sobre el diff entero
- [x] Corregir la clase entera y revisar cada fix

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-33 — Comprobaciones de cierre y notas de cambio del hito A

- **Changelog**: Interno: comprobaciones de cierre y notas de cambio del hito A.
- **Estado**: completado
- **Cerrada**: 2026-12-07
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real 0.78h (reloj)
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-32
- **Tipo**: test
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] `test_migrations_additive.py` y `test_contract_additive.py` pasan; mismas herramientas MCP
- [x] CA-01 a CA-15 y CA-38 (a) tienen evidencia en `Notas` de su tarea
- [x] Mismas entradas en los dos idiomas; no cambia la versión ni se publica nada
- [x] Ampliación (T-32): el OpenAPI declara con el esquema `Error` las respuestas de error de `PATCH /v1/users/{id}`, `PUT /v1/users/{id}/grants`, `POST /v1/users/{id}/sessions/revoke`, `POST /v1/auth/password` y el 422 `invalid_key_expiry` de `POST /v1/keys`; la CI ejecuta todo `scripts/tests`; los `curl` de `nginx_portal_probe.py` llevan `--max-time`; los diferidos sin tarea quedan resueltos o asignados en `review.md`

**Subtareas**
- [x] Comprobaciones, de una en una
- [x] CHANGELOG y «Coordinación»

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

### T-34 — Pull request del hito A (solo con OK del usuario)

- **Changelog**: Interno: PR del hito A.
- **Estado**: completado
- **Cerrada**: 2026-12-08
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.05h (reloj)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-33
- **Tipo**: devops
- **Verificación**: archivada con el texto completo de la tarea (enlace al final del bloque)

**Criterios de aceptación**
- [x] OK expreso del usuario anotado en `Notas`
- [x] El PR enlaza el ledger y lista los criterios de cierre 2 y 3 del plan director con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [x] Pedir el OK y abrir el PR
- [x] Anotar el número en `Notas`

Texto completo archivado en [execution-history.md](execution-history.md#archivado-2026-12-14--fases-1-a-6-del-hito-a).

---

## Fase 7 — Mediciones del hito B y superficie de secretos (C-06)

**Estado**: completado · **Hito**: B · **Estimado**: 44.4h (37h base, de ellas 9h de revisión adversarial) · **Real**: 8.09h IA (reloj) · **Coste est.**: 2.220 € · **Tokens est.**: 3082 k

### T-35 — Medición previa del perfil real de peticiones del cliente (CA-16)

- **Descripción**: En un proyecto Compose aislado `kairos-acc-m`, medir peticiones por minuto (pico y media), escrituras por día y flujos abiertos de: una sesión con hooks, una reindexación, la sonda `memory-probe` y una publicación como la de custom-agents. Contar aparte las lecturas `/v1/auth/me` de `kairos-mcp`. Fuente: CA-16; P-06; R-03.
- **Changelog**: Los hooks reciben confirmación de admisión por IPC en ≤ 1 s. El dispatcher persiste la captura después de comprobar el consentimiento.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 4.00h · real 1.21h
- **Supervisión**: est. 1.00h · real —
- **Previsión IA**: 1104 k in / 96 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: devops
- **Archivos**: `scripts/measure-request-profile.py`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md` (tabla «Valores medidos»), `scripts/tests/test_measure_request_profile.py`, `scripts/rehearse-access-control.py`, `client/lib/lifecycle.mjs`, `client/tests/lifecycle.test.mjs`, `client/README.md`
- **Cubre (tests)**: —
- **Verificación**: `python scripts/measure-request-profile.py --project-name kairos-acc-m --embed-stub` → JSON con `peak_per_minute`, `writes_per_day` y `open_streams` por escenario

**Criterios de aceptación**
- [x] Queda en `Notas` y en «Valores medidos» **antes** de T-54: tasa, ráfaga, cuota diaria, lote de escritura, cubo de la clase `identity` y topes de flujos, cada uno con su margen declarado sobre el pico
- [x] La sonda y la reindexación no agotan los valores propuestos, o llevan una anulación por clave propuesta
- [x] Proyecto aislado retirado al acabar; nada `knowledge-graphs-*`

**Subtareas**
- [x] Script con los cuatro escenarios
- [x] Ejecutar en primer plano y anotar
- [x] Proponer valores y margen

**Notas**: Estimada en 4 h IA: necesita la pila aislada completa y un cliente real.

**Notas**: `de11d2b`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `967dbb6a2f27`.

**Notas**: `40dd809`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `1df659daab35`.

### T-36 — Medición previa del detector de entropía sobre un corpus sin secretos (CA-24)

- **Descripción**: Prototipo del detector conservador (alta entropía solo junto a un nombre o contexto de secreto) y medición de su tasa de redacción sobre `docs/` y `retrieval_eval/dataset-v1.jsonl`, para varios umbrales y longitudes mínimas. Fuente: CA-24; P-07.
- **Changelog**: Interno: medición previa del detector de entropía.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 2.00h · real 0.06h
- **Supervisión**: est. 0.50h · real —
- **Previsión IA**: 552 k in / 48 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/measure_redaction.py`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md` (tabla «Valores medidos»)
- **Cubre (tests)**: —
- **Verificación**: `PYTHONPATH=server python -m memory_platform.tests.measure_redaction --mode entropy --corpus docs --dataset server/memory_platform/tests/retrieval_eval/dataset-v1.jsonl` → JSON con `redacted` por umbral y los fragmentos afectados

**Criterios de aceptación**
- [x] Umbral y longitud mínima propuestos en «Valores medidos», con la tasa medida (objetivo: 0 redacciones en el corpus sin secretos)
- [x] Hashes sha256, UUID, SHA de commit y rutas del corpus no se redactan con el umbral propuesto

**Subtareas**
- [x] Prototipo y barrido de umbrales
- [x] Anotar y proponer

**Notas**: 4,7 bits/carácter y 24 caracteres: 0/55.366 líneas en 207 ficheros. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `c184277137f9`.

### T-37 — Medición previa del coste de las reglas con entrada adversaria (CA-27)

- **Descripción**: Medir el tiempo de las reglas actuales y de los patrones candidatos con entradas adversarias del tamaño máximo admitido, en `privacy.py` y en `client/lib/privacy.mjs`, y proponer la cota de CA-27. Detectar los patrones con retroceso costoso antes de implementarlos. Fuente: CA-27; R-05.
- **Changelog**: La redacción lineal de JWT elimina una denegación de servicio en servidor y cliente.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 1.50h · real 1.95h
- **Supervisión**: est. 0.38h · real —
- **Previsión IA**: 414 k in / 36 k out tok · ⚠️ verificar €
- **Dependencias**: T-36
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/measure_redaction.py`, `client/tests/measure-redaction.mjs`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md` (tabla «Valores medidos»), `server/memory_platform/privacy.py`, `server/memory_platform/tests/test_privacy_cost.py`, `client/lib/privacy.mjs`, `client/tests/capture.test.mjs`, `docs/roadmap/2026-11-19-access-control/execution-history.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `PYTHONPATH=server python -m memory_platform.tests.measure_redaction --mode cost` → JSON con `seconds` por patrón y tamaño
  - `node client/tests/measure-redaction.mjs` → el mismo JSON para el cliente

**Criterios de aceptación**
- [x] Cota propuesta en «Valores medidos» para servidor y cliente, con el tamaño máximo usado y el peor caso medido
- [x] Ningún patrón candidato crece de forma superlineal; el que lo haga queda reescrito o descartado antes de T-44

**Subtareas**
- [x] Entradas adversarias por patrón
- [x] Medir en los dos módulos y proponer la cota

**Notas**: 262.144 B: peor caso 703,183 ms servidor y 59,005 ms cliente (asignaciones actuales). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `c1660b1a01b4`.

**Reapertura (2026-12-09)** · Retroceso en DSN, PEM, tags y escapes, y cortes de sufijo. `ad7e33f`, `dff8b4f`, `75d5fd9`, `455c8a8`, `7526bc4`. RED asignaciones: 177.216/179.904 caracteres frente a 10.752. DSN Python 1,96→0,87, Node 2,02→1,07 (series distintas). Cotas 2,0 s y 500 ms a 262.144 B. 74 min 56 s de reloj. Cobertura por familias. La suite única dio 8,07× en proveedor; ajuste verde en Windows y Ubuntu. JSON en historial.
Los nombres se escanean desde el separador. El rojo dio 6,097 s / 1.688 ms. Las cotas vigentes por petición son 10 s en servidor y 400 ms en cliente (hasta 262.144 B). Fuzz 0/40.000. Esta pasada tomó 39 min. JSON en historial.

### T-38 — `secrets_dir_unsafe`: el despliegue rechaza un directorio de secretos inseguro (CA-31)

- **Descripción**: `scripts/deploy-memory.py` valida `MEMORY_SECRETS_DIR`/`--secret-dir` antes de cualquier fase y sin efectos: aborta con `secrets_dir_unsafe` si está dentro del repositorio o de una carpeta sincronizada conocida (OneDrive, Dropbox, iCloud, Google Drive), resolviendo enlaces simbólicos. Fuente: CA-31; S-10; R-08.
- **Changelog**: El despliegue aborta con `secrets_dir_unsafe` si el directorio de secretos está dentro del repositorio o de una carpeta sincronizada.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.07h
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: devops
- **Archivos**: `scripts/deploy-memory.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_isolation.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `server/memory_platform/tests/test_deploy_rollback.py` y `server/memory_platform/tests/test_deploy_lock.py` (fixtures)
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_deploy|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Dentro del repo o de OneDrive, Dropbox, iCloud o Google Drive (rutas de Windows, macOS y Linux, con enlaces simbólicos) → `secrets_dir_unsafe` antes de la primera fase y sin escribir nada
- [x] Un directorio externo válido despliega igual que hoy
- [x] Mutante: quitar la validación deja la prueba en rojo

**Subtareas**
- [x] Prueba en rojo (oráculo de A-06)
- [x] Validación sin efectos antes de las fases
- [x] Detección de carpetas sincronizadas

**Notas**: Cada fix en `deploy-memory.py` suma un intento de revisión completo (evaluación; R-08).

**Notas**: RED: la ruta del repo aceptada en plan, apply y rollback. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `14de2aec6fbc`.

### T-39 — Compose sin `./secrets`, `.private/` sin secretos y guarda de la red `inference` (CA-31, CA-33)

- **Descripción**: `docker-compose.yml` deja de caer en `./secrets`: sin `MEMORY_SECRETS_DIR` falla con un mensaje claro (el cambio llega a la instalación en su próximo `up`; hoy ya define la variable, R-07). Un test comprueba que nada de lo que el despliegue escribe en `.private/` contiene un secreto (P-08). Otro, sobre `docker compose config`, que la red `inference` es interna, que solo la usan el proxy de Ollama, `memory-api` y `memory-worker`, que solo el proxy tiene salida y que todo puerto publicado está en `127.0.0.1`. Fuente: CA-31, CA-33; S-10; P-08.
- **Changelog**: El Compose ya no usa `./secrets` por defecto: `MEMORY_SECRETS_DIR` es obligatorio.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.10h
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-38
- **Tipo**: devops
- **Archivos**: `docker-compose.yml`, `scripts/deploy-memory.py`, `server/memory_platform/tests/test_compose_limits.py`, `server/memory_platform/tests/test_deploy.py`, `docs/configuration.md`, `docs/server-install.md`, `docs/operations.md`, `scripts/tests/test_compose_security.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `docs/server-install-hestia.md`, `server/memory_platform/hestia/kairos.tpl`, `server/memory_platform/hestia/kairos.stpl` (ampliación del usuario, 2026-12-10)
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_compose_limits|test_deploy|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] `docker compose config` sin `MEMORY_SECRETS_DIR` falla con un mensaje que nombra la variable
- [x] Lo que el despliegue escribe en `.private/` no contiene secretos (dobles de `subprocess` y valores centinela)
- [x] El test falla si un servicio nuevo entra en `inference` o si un puerto se publica fuera de `127.0.0.1` (mutantes sobre una copia del Compose)
- [x] Los manuales dicen que el directorio es obligatorio y externo, y describen `secrets_dir_unsafe`

**Subtareas**
- [x] Pruebas en rojo, Compose y mensaje
- [x] Guarda de `inference` y manuales

**Notas**: RED: Compose sin variable devolvía 0 y la clave temporal quedaba bajo `.private/`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `fdae13857811`.

**Notas**: Desviación CA-33. `memory-api` sale por `webui` y `memory-web` por `portal-edge`. El cierre corresponde a la Iniciativa 5.

### T-40 — Permisos del fichero de clave: `key_file_too_open` en POSIX y aviso de `doctor` en Windows (CA-32)

- **Descripción**: En POSIX el cliente falla con `key_file_too_open`, sin enviar nada, si grupo u otros tienen permisos sobre el fichero de clave. En Windows, `kairos doctor` avisa, en el mejor esfuerzo, de ACL abiertas (`icacls`) o de una clave en una carpeta sincronizada (P-09). Fuente: CA-32; S-11; P-09.
- **Changelog**: El cliente rechaza en POSIX un fichero de clave legible por otros (`key_file_too_open`); en Windows, `kairos doctor` avisa.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real 0.16h
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-39
- **Tipo**: client
- **Archivos**: `client/lib/files.mjs`, `client/lib/mcp.mjs`, `client/lib/errors.mjs`, `client/tests/mcp.test.mjs`, `client/tests/install.test.mjs`, `client/README.md`, `client/tests/{code-analysis,doctor-outbox,lifecycle}.test.mjs`, `client/tests/legacy-upgrade.mjs` (modos de las claves sintéticas)
- **Cubre (tests)**: M-02
- **Verificación**: `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Modo `0644` o `0640` → `key_file_too_open` y ninguna petición sale (servidor simulado sin llamadas); `0600` funciona
- [x] En Windows el aviso no bloquea y un fallo de `icacls` no rompe `doctor`
- [x] Ningún mensaje contiene la clave; `client/README.md` describe `key_file_too_open` y el aviso de Windows

**Subtareas**
- [x] Pruebas en rojo y comprobación POSIX
- [x] Aviso de Windows

**Notas**: RED: el transporte admitía 0644 y `doctor` omitía `icacls`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `0d5cff34e9d2`.

### T-41 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-12-09
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 1.21h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-40
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: Primera suite: 75 fallos y 4 errores por las fixtures y el mensaje de Compose; corregidos en `1806c40` y `9656ab6`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `734b70a894e5`.

Mínimo 1915 tras la reapertura de T-37.

### T-42 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 0,5 × la implementación. Superficie: evasión de la validación del directorio (enlaces, mayúsculas, rutas UNC, unidades), fugas de la clave en mensajes y regresiones del despliegue.
- **Changelog**: Rechazo local por presupuesto, 422 retirado sin reintento, descartes en `status`/`doctor`, tope de 64 capturas y 8 MiB en admisión. La retirada de consentimiento borra cuerpos de la cola. Las escrituras devuelven 403 antes de 422 y las respuestas de corpus excluyen elementos legados. Nota a Iniciativa 7 en `CHANGELOG*.md`.
- **Estado**: completado
- **Tiempo humano**: est. 9h · real —
- **Tiempo IA (ejec.)**: est. 0.92h · real 3.33h
- **Supervisión**: est. 0.23h · real —
- **Previsión IA**: 255 k in / 22 k out tok · ⚠️ verificar €
- **Dependencias**: T-41
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `client/lib/capture.mjs`, `scripts/memory-admin.py` (fix1, filas 11–12), `client/lib/dispatcher.mjs`, `server/memory_platform/store_ingest.py`, `server/memory_platform/tests/test_privacy.py`, `scripts/rehearse-reliable-operations.py`, `client/lib/lifecycle.mjs`, `client/lib/mcp.mjs`, `client/lib/privacy.mjs`, `client/tests/capture.test.mjs`, `client/tests/dispatcher.test.mjs`, `client/tests/lifecycle.test.mjs`, `client/tests/mcp.test.mjs`, `client/tests/privacy-budget-cases.json`, `client/README.md`, `server/memory_platform/privacy.py`, `server/memory_platform/corpus_answers.py`, `server/memory_platform/store_documents.py`, `server/memory_platform/agent_store.py`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/memory_platform/tests/test_corpus_answers.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `server/memory_platform/tests/test_privacy_cost.py`, `server/memory_platform/tests/privacy-budget-cases.json`, `scripts/deploy-memory.py`, `scripts/measure-request-profile.py`, `scripts/tests/test_compose_security.py`, `scripts/tests/test_measure_request_profile.py`, `scripts/tests/test_privacy_budget_cases.py`, `docs/configuration.md`, `docs/server-install.md`, `docs/operations.md`, `README.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/roadmap/2026-11-19-access-control/tasks.md`, `docs/roadmap/2026-11-19-access-control/execution-history.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: Suma un intento de revisión completo por cada fix en `deploy-memory.py` (evaluación).

**Notas**: fix1 (2026-12-09) · Commits `d50baf8`, `154d474`, `67f716a`, `a8ecd69`, `7e69fc9`, `9db7108`, `8b490dc`, `69a1789`, `2dac402`, `e0cc1a1`, `7f8d732`, `d0e0729`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `5b770872b875`.

**Notas**: fix1b (2026-12-09) · 16/16 mutantes en rojo. [Evidencia](execution-history.md#fix1b-de-la-revisión-de-la-fase-7).

**Notas**: fix2 (2026-12-10) · `ed603c6` `d860374` `16c3dee` `a91067d` `735cfb3` `a097971` `7491ca6` `d549dac` `07846f2` `e194f8b` `6506afd` `0615c37` `e0b1ff0` · RED: presupuesto, corpus, IPC, 403, red, reloj. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `88412a425610`.

**Notas**: fix3 (2026-12-10) · `1816c22` `1ae9080` `a0937f7` `f8a12a0` `b61f92d`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `666d85ee0578`.

**Notas**: Cierre (2026-12-10) · Tres intentos A+B+C+D; fix3 fuera del bucle con comprobación dirigida del orquestador: 10/10 mutantes de la lente B en rojo (`characterCount`, 8 MiB, política en caché, 503, `MAX_ACTIVE_IPC = 8`, anidación 9, limpieza en ignoradas, mensaje MCP, ×5, sin comprobación en tránsito), sonda cliente → servidor 0/1.573, suite 1945/0. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `0a8edee63e4c`.

**Notas**: Ampliación pedida por el usuario (2026-12-10): opción de instalación en un VPS con HestiaCP y Portainer, con plantillas nginx para Hestia (`514aad2`).

---

## Fase 8 — Redacción: casos compartidos, patrones y entropía (C-04)

**Estado**: completado · **Hito**: B · **Estimado**: 42.0h (35h base, de ellas 17.5h de revisión adversarial) · **Real**: 4.11h IA (T-48 49+32+63+64 min) · **Coste est.**: 2.100 € · **Tokens est.**: 1078 k

### T-43 — Fichero de casos de redacción compartido y sus dos ejecutores (CA-22)

- **Descripción**: Crear `docs/contracts/redaction-cases.json` (entrada, qué debe desaparecer y qué debe conservarse) con al menos 40 casos: las siete cadenas de S-01, los patrones actuales y al menos 15 que no deben redactarse (sha256, UUID, SHA de commit, rutas, identificadores). Lo ejecutan la suite del servidor y la del cliente. Nace en rojo en las dos. Fuente: CA-22; S-01.
- **Changelog**: Interno: 72 casos sintéticos versionados con ejecutores en las dos suites.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real 0.04h
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-37
- **Tipo**: test
- **Archivos**: `docs/contracts/redaction-cases.json`, `server/memory_platform/tests/test_redaction_cases.py`, `server/memory_platform/Dockerfile`, `client/tests/redaction-cases.test.mjs`, `client/package.json`, `client/Dockerfile.test`
- **Cubre (tests)**: —
- **Verificación**: RED: test_redaction_cases y redaction-cases.test.mjs fallaron en 21 y 22 casos, respectivamente, con el código base; el caso temporal produjo un fallo adicional en cada suite. 35 casos de conservación exacta. 2026-12-10.

**Criterios de aceptación**
- [x] ≥ 40 casos, de ellos ≥ 15 de «no redactar»; las dos suites validan la forma del fichero
- [x] Un caso nuevo sin implementar deja en rojo las dos suites (comprobado añadiendo y retirando uno)
- [x] Todas las cadenas son sintéticas

**Subtareas**
- [x] Escribir los casos (oráculo de A-04)
- [x] Ejecutor del servidor y `COPY` en la imagen de test
- [x] Ejecutor del cliente

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).

### T-44 — Patrones nuevos en el servidor (`privacy.py`) (CA-23)

- **Descripción**: Añadir a `privacy.py` los patrones de S-01: nombres `*_KEY`, `*_PASS` y afines; prefijos `sk_live_`, `sk_test_`, `rk_live_`, `glpat-`, `hf_`, `npm_` y la clave propia `mp_`; `curl -u`/`--user`; `Authorization: Basic`. Trabajo acotado desde el primer intento, sin retroceso costoso y dentro de la cota de T-37. `redact_log` usa las mismas reglas. Fuente: CA-23; S-01; R-05.
- **Changelog**: El servidor redacta nuevas asignaciones, prefijos, contraseñas de curl y cabeceras Basic. Conserva delimitadores de JSON y comillas escapadas.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 3.5h · real —
- **Tiempo IA (ejec.)**: est. 0.36h · real 0.17h
- **Supervisión**: est. 0.09h · real —
- **Previsión IA**: 99 k in / 9 k out tok · ⚠️ verificar €
- **Dependencias**: T-43
- **Tipo**: backend
- **Archivos**: `server/memory_platform/privacy.py`, `server/memory_platform/observability.py`, `server/memory_platform/tests/test_privacy.py`, `server/memory_platform/tests/test_redaction_cases.py`, `server/memory_platform/tests/test_privacy_cost.py`, `server/memory_platform/tests/measure_redaction.py`
- **Cubre (tests)**: —
- **Verificación**: RED: 21 casos del contrato y test_kairos_key_is_removed_from_capture_and_log, que conservaba la clave (2026-12-10). Host: 24 pruebas OK, incluido escalado y cota. 21 mutantes dejaron casos en rojo.

**Criterios de aceptación**
- [x] Los casos de S-01 pasan en el servidor y ningún caso «no redactar» se redacta
- [x] Una clave `mp_…` no sobrevive a `redact` ni a `redact_log`
- [x] Cada patrón tiene su mutante: quitarlo deja un caso en rojo

**Subtareas**
- [x] Patrones con trabajo acotado
- [x] Mutantes

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).

### T-45 — Patrones nuevos en el cliente (`privacy.mjs`) y fin de la divergencia de `sk-` (CA-23)

- **Descripción**: Los mismos patrones en `client/lib/privacy.mjs`, con `sk-` unificado (hoy exige 32 caracteres en el servidor y 24 en el cliente; el fichero de casos fija el criterio). Las diferencias entre `re` y `RegExp` se cubren con casos límite. Fuente: CA-23; S-01.
- **Changelog**: El cliente comparte los patrones del servidor. sk- exige 32 caracteres y conserva la frontera del token.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real 0.05h
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-44
- **Tipo**: client
- **Archivos**: `client/lib/privacy.mjs`, `client/tests/redaction-cases.test.mjs`, `client/tests/capture.test.mjs`, `docs/contracts/redaction-cases.json`, `client/tests/measure-redaction.mjs`
- **Cubre (tests)**: —
- **Verificación**: RED: 26 casos individuales fallaron antes del cambio (2026-12-10), incluidos sk-31, frontera y escapes. Verde: 80 pruebas del contrato y 22 de captura, con oráculos de escalado y presupuesto. 22 mutantes en rojo.

**Criterios de aceptación**
- [x] El fichero compartido pasa entero en el cliente
- [x] `sk-` se comporta igual en los dos módulos (caso límite de longitud en el fichero)
- [x] Casos límite de `re` frente a `RegExp` (multilínea, Unicode, comillas y escapes) con el mismo resultado

**Subtareas**
- [x] Patrones en JavaScript
- [x] Unificar `sk-`
- [x] Casos límite

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).

### T-46 — Detector de entropía conservador y cota de tiempo, en servidor y cliente (CA-24, CA-27)

- **Descripción**: Implementar el detector con el umbral y la longitud mínima de T-36: redacta una cadena de alta entropía solo junto a un nombre o contexto de secreto; nunca hashes, UUID, SHA de commit ni rutas. Un test pasa a las reglas definitivas una entrada adversaria del tamaño máximo admitido y comprueba la cota de T-37 por petición, 10 s en servidor y 400 ms en cliente. Fuente: CA-24, CA-27; P-07; R-05; R-10.
- **Changelog**: Redacción de valores de alta entropía con contexto explícito y exclusiones para hashes, identificadores y rutas.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.21h
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-45
- **Tipo**: backend
- **Archivos**: `server/memory_platform/privacy.py`, `client/lib/privacy.mjs`, `docs/contracts/redaction-cases.json`, `server/memory_platform/tests/test_privacy.py`, `server/memory_platform/tests/measure_redaction.py`, `client/tests/capture.test.mjs`, `server/memory_platform/tests/test_privacy_cost.py`, `server/memory_platform/tests/test_redaction_cases.py`, `client/tests/measure-redaction.mjs`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`, `docs/roadmap/2026-11-19-access-control/execution-history.md`
- **Cubre (tests)**: —
- **Verificación**: RED: tres casos de entropía y dos comillas de curl fallaron en ambas suites (2026-12-10). 0/58.338 líneas; 20.489/20.992 tokens (sustituido por T-48). Cota: 2,349 s y 93 ms de CPU (sustituido por T-48). Mutante cuadrático: 21,639 s y 813 ms.

**Criterios de aceptación**
- [x] Ningún caso «no redactar» de CA-22 se redacta con el umbral definitivo; la medición repetida da 0 redacciones en el corpus sin secretos
- [x] Entrada adversaria de tamaño máximo dentro de la cota, en servidor y cliente
- [x] Mutante: un patrón con retroceso cuadrático deja el test de cota en rojo

**Subtareas**
- [x] Detector en los dos módulos y casos nuevos en el fichero compartido
- [x] Test de cota y mutante

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `06836e3fbc31`. La referencia es a la fila 15 del intento 1 de la revisión de la fase 7.

### T-47 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente.
- **Changelog**: Interno: 251 pruebas en cada ejecución del cliente y nuevo mínimo de servidor de 1949 pruebas.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.17h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-46
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `docs/roadmap/2026-11-19-access-control/execution-history.md`
- **Cubre (tests)**: —
- **Verificación**: TDD n/a: cierre de suites y actualización documental. Docker en primer plano: 1949, 0 fallos, errores y omitidos. Cliente 251/251 dos veces; scripts 252 OK (1 omisión).

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).

### T-48 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: denegación de servicio por expresiones regulares, divergencias entre `re` y `RegExp`, falsos positivos sobre hashes y rutas, y secretos que escapan por codificación, comillas o saltos de línea.
- **Changelog**: Amplía claves, Basic y curl (fix1). Recupera entropía (fix1b). Cubre escapes y YAML (fix2)
- **Estado**: completado
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.80h · real 3.47h
- **Supervisión**: est. 0.45h · real —
- **Previsión IA**: 496 k in / 43 k out tok · ⚠️ verificar €
- **Dependencias**: T-47
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/{review,execution-history,improvement-plan,tasks}.md`, `server/memory_platform/{privacy,store_ingest,store_jobs}.py`, `server/memory_platform/tests/{measure_redaction,test_redaction_cases,test_privacy_cost,test_corpus_answers}.py`, `client/lib/privacy.mjs`, `client/tests/{measure-redaction,redaction-cases.test,mcp.test}.mjs`, `docs/contracts/redaction-cases.json`, `docs/operations.md`, `README.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: El primer fix de un hallazgo de CPU pide trabajo acotado, vía rápida y prueba de tamaño máximo (retro de la Iniciativa 2).

**fix1 (2026-12-10)**. [RED y mutantes](execution-history.md#fix1-de-la-revisión-de-la-fase-8).

**fix1b (2026-12-10)**. [f = 0,84](execution-history.md#fix1b-de-la-revisión-de-la-fase-8).

**fix2 (2026-12-10)**. 49+32+63 min. [RED y mutantes](execution-history.md#fix2-de-la-revisión-de-la-fase-8). Intento 1, fila 6: ba1a4fc/7e1918e/977a1b0; 7: 7e1918e; 13: ba1a4fc/1d1c4f0.


**fix3 (2026-12-10)**. [RED, mutantes, coste y suites](execution-history.md#fix3-de-la-revisión-de-la-fase-8). Límite declarado por diferencias entre las versiones de Unicode de Python y Node.

**Cierre (2026-12-10)**. Tres intentos A+B+C+D; fix3 fuera del bucle con comprobación dirigida del orquestador: 0 fugas y salida idempotente en 15 sondas, sonda cliente → servidor 0/1.573, cliente 15–63 ms y servidor 1,4–1,6 s (peores familias), supervivientes del intento 3 muertos (63 en Python con PostgreSQL, 42 en JS; quedan equivalentes `n-csi-final` y `n-name-skip3`), suite 1975/0 (`b23a500`). [review.md](review.md#fase-8--redacción-casos-compartidos-patrones-y-entropía-t-43-a-t-48).

---

## Fase 9 — Redacción en todas las rutas y de extremo a extremo (C-04)

**Estado**: completado · **Hito**: B · **Estimado**: 34.8h (29h base, de ellas 14.5h de revisión adversarial) · **Real**: 0.86h IA (reloj) · **Coste est.**: 1.740 € · **Tokens est.**: 893 k

### T-49 — Tabla ruta → comportamiento y un test por ruta que guarda texto (CA-25)

- **Descripción**: Escribir en `docs/operations.md` la tabla de las rutas de `/v1` que guardan texto (eventos, notas, documentos, estado de trabajo, trabajo de equipo y respuestas de corpus) con su comportamiento, redactar o rechazar, y un test por ruta que lo comprueba con un secreto nuevo. Un recorrido falla si una ruta que guarda texto no está en la tabla. Fuente: CA-25; hecho 4 de la spec.
- **Changelog**: La ingesta redacta las capturas. Documentos, trabajos, corpus y metadatos de alta rechazan secretos con los códigos actuales. Las altas de proyecto, clave y usuario con un secreto en el nombre o el título devuelven 422 `invalid_request`.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.19h
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-48
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_ingest.py`, `server/memory_platform/store_documents.py`, `server/memory_platform/agent_store.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/extended_store.py`, `server/memory_platform/corpus_answers.py`, `server/memory_platform/tests/test_redaction_routes.py`, `docs/operations.md`
- **Cubre (tests)**: —
- **Verificación**: RED: faltaban las filas del manual y HTTP aceptaba nombres administrativos sensibles y campos `password` y `key` en ambos trabajos. Verde dirigido: 11 pruebas. Mutantes de la fila, `_secret_member` y `_entropy_member` en rojo (2026-12-10).

**Criterios de aceptación**
- [x] **Ampliación (T-42)**. `fields()` de los trabajos aplica `_secret_member` y `_entropy_member` al par clave-valor.
- [x] Las seis familias de rutas redactan o rechazan según la tabla (fix2: se comprueban 13 operaciones; el login guarda `h1:` para los fallos)
- [x] Una clave `mp_…` no queda guardada por ninguna ruta (consulta directa a la base de pruebas); en el login fallido se guarda su resumen
- [x] Una ruta nueva que guarde texto sin fila en la tabla deja el recorrido en rojo

**Subtareas**
- [x] Tabla y recorrido
- [x] Un test por familia de rutas

**Notas**: [Fase 9 en execution-history.md](execution-history.md#fase-9--ejecución).


### T-50 — Las siete cadenas de S-01 de extremo a extremo: cola del cliente, base y logs (CA-23)

- **Descripción**: Para cada cadena de S-01 dentro de una captura, el secreto no aparece en la salida del cliente ni en el fichero de su cola, ni en la base tras recibirla el servidor, ni en una línea de log. Fuente: CA-23.
- **Changelog**: Iniciativa 7: `work-state` y `team-work` guardan números y booleanos con nombre de secreto como `"[REDACTADO]"`. Claves de `structured` con secretos, incluidos los que no son tokens, dan 422 `sensitive_source_requires_review`. Las claves de texto JSON pasan todas las reglas de texto y se escanean los duplicados. Los logs ocultan tokens en claves. Un bloque privado entre cadenas JSON devuelve 422 `invalid_private_block`.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.13h
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-49
- **Tipo**: test
- **Archivos**: `server/memory_platform/privacy.py`, `server/memory_platform/Dockerfile`, `client/tests/redaction-capture-fixture.mjs`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_observability.py`, `client/tests/capture.test.mjs`, `client/tests/dispatcher.test.mjs`
- **Cubre (tests)**: —
- **Verificación**: RED: `has_sensitive` devolvía False para tres familias de claves y el log JSON conservaba cuatro familias en dos variantes. Verde dirigido: escaneo de claves, nombres JSON/repr y S-01 en los cuatro sitios. Los dos mutantes dieron 3 y 8 fallos respectivamente (2026-12-10).

**Criterios de aceptación**
- [x] Siete cadenas × cuatro sitios (salida del cliente, cola en disco, base y log) sin rastro del secreto
- [x] El recibo indica la redacción, como hoy
- [x] **Ampliación (T-42)**: un secreto como nombre de propiedad JSON no llega sin redactar a los logs (`redact_log`), y `has_sensitive` revisa las claves de `structured`. Evidencia: `keyleak.py` dejó la clave sintética visible y devolvió `False` para `structured`.

**Subtareas**
- [x] Casos del cliente
- [x] Casos del servidor y de log

**Notas**: [Fase 9 en execution-history.md](execution-history.md#fase-9--ejecución).


### T-51 — Rechazos con los códigos actuales, contrato MCP intacto y nota a la Iniciativa 7 (CA-26)

- **Descripción**: Comprobar que los rechazos nuevos de documentos y estado de trabajo usan los códigos actuales (`sensitive_source_requires_review` u homólogo) y que `kairos-mcp.json` no cambia. Declarar el cambio de comportamiento en `CHANGELOG*.md` con nota para la Iniciativa 7 (más rechazos para quien publica) y documentar los patrones en `docs/configuration.md`. Fuente: CA-26; R-12.
- **Changelog**: Aviso para integraciones: con los patrones nuevos, más documentos y estados de trabajo con secretos se rechazan, con los códigos de error actuales.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.03h
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-50
- **Tipo**: backend
- **Archivos**: `server/memory_platform/tests/test_redaction_routes.py`, `mcp/tests/tool_cases.py`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/configuration.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**: TDD n/a: documentación y verificación de códigos ya cubiertos en T-49/T-50. Exportación MCP idéntica byte a byte; diff MCP exit 0; `test_contract_additive`: 21 OK.

**Criterios de aceptación**
- [x] Ningún código de error nuevo en `/v1` ni en el contrato MCP por la redacción
- [x] Ambos CHANGELOG declaran el cambio con la nota para la Iniciativa 7, y la frase «Coordinación» del plan lo recoge
- [x] `docs/configuration.md` lista los patrones y el criterio del detector de entropía

**Subtareas**
- [x] Tests de códigos
- [x] CHANGELOG y nota
- [x] Manual

**Notas**: [Fase 9 en execution-history.md](execution-history.md#fase-9--ejecución).
- Desviación del primer criterio (fix1 de T-68): `capture_tree_too_large` (422, fix de T-53) es nuevo en `/v1`; se mantiene por aditivo y preciso. Ver `integration.md`.


### T-52 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, `kairos-mcp`, contratos.
- **Changelog**: Interno: cierre de fase y subida del mínimo de la suite del servidor.
- **Estado**: completado
- **Cerrada**: 2026-12-10
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.51h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-51
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**: TDD n/a: cierre y actualización del mínimo. Servidor 1989 con 0 fallos, errores ni omisiones. Cliente 635/635 × 2, scripts 252 OK (1 omisión previa), MCP 141 OK. Mínimo 1989 en cuatro sitios.

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: [Fase 9 en execution-history.md](execution-history.md#fase-9--ejecución). Reloj T-50 a T-52: 8 min + 2 min + 30 min 35 s = 40 min 35 s (0,68 h).


### T-53 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: rutas que guardan texto sin pasar por la redacción, secretos en logs y en mensajes de error, y rechazos que rompen a un cliente existente.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 14.5h · real —
- **Tiempo IA (ejec.)**: est. 1.49h · real —
- **Supervisión**: est. 0.37h · real —
- **Previsión IA**: 411 k in / 36 k out tok · ⚠️ verificar €
- **Dependencias**: T-52
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: fix1 (2026-12-10); fix2 (2026-12-10). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `735957d9be5c`.
- Desviación (fix1 de T-68): `3b39f75` creó la versión 14, no prevista, y reescribe `login_attempts.username` como resumen. Motivo: privacidad; `UPDATE` idempotente, sin borrar columnas.

---

## Fase 10 — Límites en el servidor: clases, tasa, cuota y flujos (C-03)

**Estado**: completado · **Hito**: B · **Estimado**: 60.0h (50h base, de ellas 25h de revisión adversarial) · **Real**: — · **Coste est.**: 3.000 € · **Tokens est.**: 1540 k

### T-54 — `limits.py`: clases de ruta y recorrido que exige una clase por operación (DC-3)

- **Descripción**: Tabla cerrada `operation_id → clase` en `limits.py`: `exempt` (`/health/*`, `/metrics`, login y logout), `identity` (`GET /v1/auth/me`), `read`, `write` y `stream`. No se clasifica por método HTTP: `/v1/search` y `/v1/context` son `POST` de lectura. Un test recorre las rutas de la aplicación y las herramientas del MCP interno y falla si alguna no tiene clase. Fuente: CA-17, CA-20; DC-3.
- **Changelog**: Interno: cada operación queda clasificada para los límites.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 0.09h
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-35
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/tests/test_limits.py`
- **Cubre (tests)**: `test_limits.RouteClassTableTests`
- **Verificación**: RED: `test_limits` sin `ROUTE_CLASSES` (5 errores y 1 fallo). Verde: 6 OK en el anfitrión. Mutantes 6/6 muertos (2026-12-11). Suite completa en T-59.

**Criterios de aceptación**
- [x] Toda operación de `/v1` y toda herramienta del MCP interno tiene clase; una ruta nueva sin clase deja el test en rojo
- [x] `GET /v1/auth/me` es `identity`; `/health/*`, `/metrics`, login y logout son `exempt`
- [x] **Ampliación (T-42)**: límite de CPU/bytes por petición y repetir el perfil de T-35 antes de T-55. Decisión del orquestador (`/goal`, 2026-12-11): el límite por petición lo cubren el tope de bytes (413) y la cota de CPU (10 s, CA-27); repetir el perfil de T-35 con los límites activos pasa a T-67.

**Subtareas**
- [x] Tabla y recorrido (patrón `RouteTableTests`)

### T-55 — Cubo de fichas por credencial: 429 `rate_limited` con `Retry-After` (CA-17)

- **Descripción**: Cubo de fichas en memoria por identificador de credencial (`key_id` o `session_id`), con `MEMORY_RATE_LIMIT_*` (valores de T-35; `0` desactiva) y cubo propio para la clase `identity`. Se cobra después de autenticar, desde `identity()` (`app.py:159-170`) y `AuthenticatedMCP` (`mcp.py:187-211`); una petición sin credencial válida recibe 401 antes y no crea estado. Mensaje fijo `Rate limit exceeded [code=rate_limited retry_after=N]`. Reloj inyectado. Fuente: CA-17; S-08; DC-2; DC-3.
- **Changelog**: Límite de tasa por credencial, activo por defecto: al superarlo, 429 `rate_limited` con `Retry-After`; `0` lo desactiva.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.76h
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/config.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_mcp.py`, `docker-compose.yml`, `docs/configuration.md`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_contract_additive.py` (nota)
- **Cubre (tests)**: `test_limits.RateBucketTests`, `RateLimitRouteTests`, `OpenAPILimitTests`
- **Verificación**: RED: 17 errores (sin `RateLimiter` ni ajustes). Verde: 25 OK en el anfitrión. Mutantes 14/14 muertos. `admit` cuesta 3 µs frente a ~10 ms de la petición (2026-12-11).

**Criterios de aceptación**
- [x] K1 supera su tasa y recibe 429 `rate_limited` con `Retry-After` mientras K2 sigue en 200 en el mismo intervalo
- [x] `/health/*` y el login no dependen del límite de ninguna clave; agotar el cubo `identity` no gasta el de trabajo
- [x] Un token inventado recibe 401 y no crea estado; el mapa de cubos está acotado (tamaño comprobado en la prueba)
- [x] El `/mcp` interno responde el 429 con la cabecera `Retry-After`

**Subtareas**
- [x] Prueba en rojo (oráculo de A-03)
- [x] Cubo con reloj inyectado
- [x] Enganche en `/v1` y en el MCP interno

**Notas**: Revisión fase 2, intento 2, gap 7 (diferido aquí y a T-27): la tasa por credencial es el límite por actor que acota a un admin de proyecto que encadena `POST /v1/users` autorizados; se cobra en `identity()`, antes de que la ruta tome el hueco de la compuerta de T-08, así que el 429 llega sin ocupar hueco ni derivar. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `a435c1ed7900`.

**Notas**: Decisiones: (1) `Settings()` construido en código deja los límites a 0; el servicio los lee del entorno con los valores medidos (las pruebas encadenan cientos de peticiones por clave). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `04f3e55ccb52`.

### T-56 — Cuota diaria de escrituras por clave, en `api_keys` y con escritura agrupada (CA-18)

- **Descripción**: Contador en memoria que parte de `write_quota_day` y `write_quota_used` y se guarda en transacción corta propia, con `lock_timeout` corto, en los cuatro casos del diseño (lote lleno, de tamaño fijado en T-35; cuota alcanzada; un minuto; apagado). `MEMORY_WRITE_QUOTA_PER_DAY`; día UTC; 429 `quota_exceeded` con `Retry-After` hasta las 00:00 UTC. Las escrituras del MCP interno cobran en `stored()`. Integra el `last_used_at` de T-19. Fuente: CA-18; D-03; design.md §«Cuota en O1 y O2».
- **Changelog**: Cuota diaria de escrituras por clave: al agotarla, las escrituras reciben 429 `quota_exceeded` y las lecturas siguen.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real 0.37h
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: T-55
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/config.py`, `server/memory_platform/tests/test_limits_quota.py`, `docker-compose.yml`, `docs/configuration.md`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_auth_cache.py` (nota), `server/memory_platform/schema.sql`, `server/memory_platform/tests/test_migrations_additive.py`
- **Cubre (tests)**: `test_limits_quota`
- **Verificación**: RED: 15 errores (sin `QuotaCounter` ni ajustes). Verde: 19 OK con PostgreSQL efímero en WSL (117 con los módulos vecinos). Mutantes: 17 en el anfitrión y 5 de SQL en WSL (2026-12-11).

**Criterios de aceptación**
- [x] Cuota agotada: 429 `quota_exceeded` en escrituras y 200 en lecturas; se restablece al cambiar el día UTC (reloj inyectado)
- [x] Tras reiniciar el proceso sobre el PostgreSQL aislado, la clave agotada sigue en 429 y las demás pierden como mucho un lote, de tamaño declarado
- [x] Un `FOR SHARE` sobre la fila de la clave no hace fallar la petición: la escritura de uso se aplaza

**Subtareas**
- [x] Pruebas en rojo, con reinicio del proceso
- [x] Contador y escritura agrupada
- [x] Cobro en `/v1` y en `stored()`

**Notas**: Lote 32: una caída pierde como mucho 31 escrituras por clave. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ef09b9432150`.

**Notas**: La migración aditiva 15 (`quota_root_id`) desvía `spec.md` (sin versión de esquema nueva en el hito B) y amplía la lista de columnas de DC-6.

### T-57 — `admin set-key-limits` y forma de `api_keys.limits` (CA-18)

- **Descripción**: Definir y validar la forma de `limits` (`jsonb` con tasa, ráfaga, cuota diaria y flujos; `NULL` = valores globales) y el comando `admin set-key-limits`, única vía para fijar la anulación por clave: sin control en el portal ni ruta en `/v1` (excepción declarada). Coste extra de la aclaración 2 del 2026-11-20. Fuente: CA-18; decisión 9.2; design.md §7.
- **Changelog**: Nuevo `admin set-key-limits`: el operador fija límites propios para una clave, por ejemplo la de la sonda.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 0.25h
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-56
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/limits.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_limits_quota.py`, `docs/operations.md`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json` (nota)
- **Cubre (tests)**: `test_admin.SetKeyLimitsCommandTests`, `test_limits_quota.KeyLimitsTests`
- **Verificación**: RED: sin `set_key_limits` ni `check_key_limits`; un `limits` mal formado tumbaba la petición (`ValueError`). Verde: 34 OK con PostgreSQL efímero en WSL (2026-12-11).

**Criterios de aceptación**
- [x] La anulación por clave prevalece sobre el valor global en tasa, cuota y flujos; `--clear` vuelve a `NULL`
- [x] Un `limits` mal formado se rechaza al escribirlo; si ya está en la base, se ignora con un evento de log y no impide autenticar
- [x] El OpenAPI no gana ninguna ruta para ello; el cambio queda auditado

**Subtareas**
- [x] Prueba en rojo
- [x] Validación de la forma
- [x] Subcomando sobre el store

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `a579b418ce19`.

### T-58 — Tope de flujos por credencial y global, y métricas de los rechazos (CA-19, CA-21)

- **Descripción**: Concesiones en memoria por flujo, con `MEMORY_STREAMS_PER_CREDENTIAL` y `MEMORY_STREAMS_MAX` (provisional 4 y 50, a confirmar con T-35), que caducan a los 25 s que dura un flujo más un margen; el hueco se libera en el `finally` del generador y al terminar la respuesta. 429 `too_many_streams` con `Retry-After` hasta que caduque la concesión más antigua de la credencial. `/metrics` publica los rechazos por motivo (`rate_limited`, `quota_exceeded`, `too_many_streams`, `login_busy`), sin etiqueta por clave; el evento de log lleva `key_id`, nunca el token. Fuente: CA-19, CA-21; S-08; design.md §«Flujos en O1 y O2».
- **Changelog**: Tope de flujos de actividad abiertos por credencial y global (429 `too_many_streams`); `/metrics` cuenta los rechazos por límite, por motivo.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real 0.18h
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-57
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/activity.py`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/observability.py`, `server/memory_platform/tests/test_limits_streams.py`, `server/memory_platform/tests/test_observability.py`, `server/memory_platform/tests/test_metrics.py`, `server/memory_platform/mcp.py`, `docker-compose.yml`, `docs/configuration.md`, `CHANGELOG.md`, `CHANGELOG.es.md` (nota)
- **Cubre (tests)**: `test_limits_streams`
- **Verificación**: RED: 14 errores y 1 fallo (sin `StreamLeases`). Verde: 14 OK en el anfitrión y 233 con los módulos vecinos en WSL. Mutantes 15/15 muertos (2026-12-11).

**Criterios de aceptación**
- [x] Por encima del tope por credencial → 429 `too_many_streams`; el tope global también se aplica
- [x] Un flujo cerrado, también por desconexión del cliente, libera su hueco; un hueco perdido se libera solo al caducar (reloj inyectado)
- [x] Contador por motivo sin etiquetas de clave ni de usuario; el evento de log lleva `key_id` y nunca el token

**Subtareas**
- [x] Pruebas en rojo y concesiones con caducidad
- [x] Contadores y evento

**Notas**: Concesión de 30 s. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `4428bfc44ae4`.

### T-59 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.08h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-58
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**: TDD n/a: cierre. `MEMORY_TEST_RESULT` 2108, 0 fallos, errores y omitidos (`kairos-test:i4p10`, PostgreSQL 17.12, 1.618 s). `test_ci_workflow` 48 OK; `test_contract_additive` 21 OK; `scripts/tests` 252 OK (1 omitida). Mínimo 2108 en los cuatro sitios.
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: Sin archivar: el ledger queda por debajo del tope de lectura. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `e913781d7cf7`.

### T-60 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: agotamiento de memoria del limitador, exenciones suplantables, doble cobro entre `/v1` y el MCP interno, cuota perdida en reinicios y fugas de huecos de flujo.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 25h · real —
- **Tiempo IA (ejec.)**: est. 2.57h · real —
- **Supervisión**: est. 0.64h · real —
- **Previsión IA**: 708 k in / 62 k out tok · ⚠️ verificar €
- **Dependencias**: T-59
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: Intento 1: 5 Important → fix1 (Codex; auditado y cerrado por Claude: 054eb8d, 301762d). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `b0f87605e3dc`.

**Notas**: RED: R4, R5, Q1, Q2, Q3, Q11, Q14, F1, F2, S1 y S4 fallaron en sus pruebas dirigidas. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `6bc18e7a1def`.

---

## Fase 11 — Límites en `kairos-mcp` y en el cliente (C-03)

**Estado**: completado · **Hito**: B · **Estimado**: 38.4h (32h base, de ellas 16h de revisión adversarial) · **Real**: 2.99h IA · **Coste est.**: 1.920 € · **Tokens est.**: 986 k

### T-61 — El 429 a través de `kairos-mcp` y en `MCPTransport.call` (CA-20)

- **Descripción**: `kairos-mcp` no cambia de comportamiento: un test fija que el error de herramienta es `Error executing tool remember: Rate limit exceeded [code=rate_limited retry_after=17]`, con la forma `isError` actual, y que su lectura `/v1/auth/me` cae en la clase `identity` (si se agota, no rechaza la petición). En el cliente, `MCPTransport.call` compara el texto del error, entero, con los tres mensajes fijos y lanza un `KairosError` con código y plazo (acotado entre 1 s y 24 h más un margen); reconoce también un 429 HTTP con `Retry-After`. No busca el patrón dentro del texto. Fuente: CA-20; DC-2; DC-3; DC-4; D-01.
- **Changelog**: Un 429 llega a través de `kairos-mcp` como error de herramienta con un mensaje estable (código y plazo), y el cliente lo entiende.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real 0.06h
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-60
- **Tipo**: client
- **Archivos**: `mcp/kairos_mcp/client.py`, `mcp/tests/test_limits.py`, `mcp/tests/stub_api.py`, `client/lib/mcp.mjs`, `client/lib/errors.mjs`, `client/tests/mcp.test.mjs`
- **Cubre (tests)**: `client/tests/mcp.test.mjs`, `test_limits.UpstreamLimitTests`
- **Verificación**: `isError` y una escritura por llamada verificados. Tres códigos, HTTP 429 y cotas verdes. Mueren subcadena y plazo sin acotar. Suites y exportación en T-65.

**Criterios de aceptación**
- [x] Los tres mensajes fijos pasan sin tocar por `kairos-mcp` con la forma `isError`; los dos ficheros del contrato MCP no cambian; una `tools/call` cuenta una vez
- [x] En el cliente, los tres mensajes exactos y el 429 HTTP producen un `KairosError` con código y plazo acotado (también con plazos cero, negativos, enormes o no numéricos)
- [x] Un error que contiene el patrón dentro de otro texto se trata como hoy (`mcp_tool_rejected`)

**Subtareas**
- [x] Tests de `kairos-mcp` que fijan el texto
- [x] Pruebas en rojo y reconocimiento por cadena entera en el cliente


RED: `client/tests/mcp.test.mjs::MCP tool limits` falló con mcp_tool_rejected en vez de rate_limited y retryAfter · 2026-12-11.


RED: `client/tests/mcp.test.mjs::MCP HTTP 429` falló con mcp_http_error en vez de quota_exceeded y retryAfter · 2026-12-11.

**Notas**: CA-20. Transporte. Resultados en [la ejecución de la fase 11](execution-history.md#fase-11--ejecución), T-61.

### T-62 — Cola del cliente: un 429 es una espera y no un intento (CA-20)

- **Descripción**: `Dispatcher.tick` trata el error de límite aparte: devuelve `attempts` a su valor anterior, no suma `failures`, fija `next_attempt_at` con el plazo y detiene todos los envíos hasta entonces, porque el límite es de la clave y no de la captura. Una captura limitada nunca pasa a `failed`. Fuente: CA-20; DC-4; R-04.
- **Changelog**: Ante un 429, el cliente conserva la captura en su cola y reintenta tras el plazo, sin consumir intentos ni perderla.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.23h
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-61
- **Tipo**: client
- **Archivos**: `client/lib/dispatcher.mjs`, `client/lib/outbox.mjs`, `client/tests/dispatcher.test.mjs`, `client/lib/errors.mjs`, `client/lib/lifecycle.mjs`
- **Cubre (tests)**: `dispatcher.test.mjs`, `doctor-outbox.test.mjs`, medida de SessionEnd
- **Verificación**: Reloj controlado: seis 429 conservan intentos y fallos, pausa tras reapertura y entrega única. Error ordinario conserva el comportamiento. Mueren intento consumido y lote sin detener. SessionEnd de Codex en Windows, n=10: mediana 2,201 s y máximo 2,811 s. [Detalle](execution-history.md#fase-11--ejecución).

**Criterios de aceptación**
- [x] Una captura limitada más de cinco veces seguidas no pasa a `failed` con `capture_retry_limit` y se entrega cuando el límite se levanta (reloj controlado)
- [x] Durante el plazo no sale ningún envío; `status()` muestra el código y `capture_queue_stale` sigue avisando de la cola parada
- [x] Un error que no es de límite consume intentos como hoy
- [x] **Ampliación (T-42)**: el `SessionEnd` de Codex responde en < 3 s en frío (camino ligero).

**Subtareas**
- [x] Pruebas en rojo
- [x] Rama de límite en `tick`


RED: `client/tests/dispatcher.test.mjs::six 429s` falló con attempts 5 en vez de 4 · 2026-12-11.


RED: `client/tests/dispatcher.test.mjs::429 holds` falló con las dos capturas pasaron a unknown en el mismo lote · 2026-12-11.


RED: `client/tests/dispatcher.test.mjs::admission 429` falló con admission_pending 0 en vez de 1 · 2026-12-11.

**Notas**: CA-20. Cola y hook. Resultados en [la ejecución de la fase 11](execution-history.md#fase-11--ejecución), T-62.

### T-63 — Pruebas de extremo a extremo del 429: cuota agotada, cadena `kairos-mcp` y contratos (CA-20)

- **Descripción**: Cola del cliente con una cuota diaria agotada (plazo de horas) y con una tasa superada, a través de la cadena servidor → `kairos-mcp` en proceso (`chain_harness.py`); una sola fuente de los tres mensajes para las pruebas del servidor y del cliente; `test_contract_additive.py` para ambos contratos. Fuente: CA-20.
- **Changelog**: El portal muestra el motivo del 429 y espera antes de reintentar. Pruebas de cadena para tasa y cuota.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real 0.29h
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-62
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_chain_limits.py`, `server/memory_platform/tests/chain_harness.py`, `client/tests/dispatcher.test.mjs`, `mcp/tests/limit-messages.json`, `mcp/tests/test_limits.py`, `client/tests/mcp.test.mjs`, `client/tests/chain-limits-fixture.mjs`, `client/Dockerfile.test`, `server/memory_platform/Dockerfile`, `server/memory_platform/tests/limit_messages.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_limits_quota.py`, `server/memory_platform/tests/test_limits_streams.py`, `server/memory_platform/tests/test_login_limits.py`, `server/memory_platform/tests/test_access_password.py`, `web/src/`, `web/tests/memory-api.test.mjs`, `web/tests/memory-portal.test.mjs`, `web/tests/activity-fixture.mjs`
- **Cubre (tests)**: `test_chain_limits`, `test_contract_additive`, `memory-portal.test.mjs`, `memory-api.test.mjs`
- **Verificación**: Tres pruebas de cadena OK en PostgreSQL aislado: 429→202 con tasa y con cuota de 12 h, una fila por captura. Contratos aditivos, 21 OK. Web 68 OK y build. Mueren reintento sin espera y reapertura anticipada del flujo. [Detalle](execution-history.md#fase-11--ejecución).

**Criterios de aceptación**
- [x] El portal (`web/`) trata el 429 (`rate_limited`, `quota_exceeded`, `too_many_streams`) esperando `Retry-After`, sin reintentos en ráfaga, con aviso visible (decisión del intento 2 de T-60, fila 3)
- [x] Con la cuota agotada, la captura sigue en la cola y se entrega al cambiar el día (reloj controlado), sin duplicados
- [x] El mensaje que emite el servidor es, byte a byte, el que compara el cliente
- [x] `test_contract_additive.py` pasa para ambos contratos

**Subtareas**
- [x] Caso de cadena con cuota agotada
- [x] Fuente única de los tres mensajes


RED: `web/tests/memory-portal.test.mjs::rate-limited search y quota-exceeded submission` falló con aviso generico para tasa y cuota · 2026-12-11.


RED: `web/tests/memory-portal.test.mjs::stream 429` falló con el flujo no exponia el codigo HTTP ni Retry-After · 2026-12-11.

**Notas**: CA-20. Cadena, mensajes y portal. Resultados en [la ejecución de la fase 11](execution-history.md#fase-11--ejecución), T-63.

### T-64 — Documentar los límites y avisar a la Iniciativa 7

- **Descripción**: `docs/configuration.md` (`MEMORY_RATE_LIMIT_*`, `MEMORY_WRITE_QUOTA_PER_DAY`, `MEMORY_STREAMS_*`, valores medidos y margen), `docs/operations.md` (cómo leer cada 429 y `admin set-key-limits`), `docs/integration.md` (qué hace un cliente ante cada código) y nota para la Iniciativa 7 en los CHANGELOG. Fuente: CA-16, CA-26; P-06.
- **Changelog**: Aviso para integraciones: los límites por clave están activos por defecto; un cliente debe respetar `Retry-After` ante `rate_limited`, `quota_exceeded` y `too_many_streams`.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 0.04h
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-63
- **Tipo**: docs
- **Archivos**: `docs/configuration.md`, `docs/operations.md`, `docs/integration.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**: TDD n/a: prosa. Ocho variables verificadas contra `config.py` y T-35, tres mensajes literales, nota bilingüe para la Iniciativa 7 y «Coordinación» ampliada.

**Criterios de aceptación**
- [x] Variables, valores por defecto y margen coinciden con `config.py` y con la medición de T-35
- [x] La frase «Coordinación» del plan recoge los códigos, los mensajes fijos y los valores por defecto

**Subtareas**
- [x] Manuales
- [x] CHANGELOG y «Coordinación»

### T-65 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, `kairos-mcp`, contratos.
- **Changelog**: Interno: mínimo del servidor actualizado a 2159 pruebas.
- **Estado**: completado
- **Cerrada**: 2026-12-11
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.47h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-64
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `server/memory_platform/tests/lifecycle_probe.py`, `server/memory_platform/tests/test_chain_limits.py`
- **Cubre (tests)**: servidor aislado, cliente ×2, web, kairos-mcp, scripts y contratos
- **Verificación**: RED de aislamiento de logging y 14 pruebas dirigidas en verde. Servidor 2159, cliente 832 ×2, web 68 y build, MCP 142, scripts 252 en WSL. Cero fallos y omitidas en esas pasadas. Mínimo 2159 en cuatro sitios. [Evidencia](execution-history.md#fase-11--ejecución).

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase


RED: `test_chain_limits.ChainLimitTests::preserve logging` falló con el fixture cambia el nivel de uvicorn.error de 0 a 40 y rompe FormatTests · 2026-12-11.

### T-66 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: texto capturado que imita un mensaje de límite, capturas perdidas o duplicadas, colas que no se reanudan y cambios accidentales del contrato MCP.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-12-12
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real 1.90h
- **Supervisión**: est. 0.41h · real —
- **Previsión IA**: 453 k in / 39 k out tok · ⚠️ verificar €
- **Dependencias**: T-65
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `client/lib/mcp-write-tools.json` (lista de escrituras exportada para D1), `scripts/export-contracts.py` (añadido al archivar el hito A: lo declaraban sus tareas y el fix1 lo amplió para exportar esa lista)
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Intento 1 (lentes A, B y C): 1 Critical y 6 Important → fix1 (Codex). Revisión corta B+C del fix1: 2 Important (pruebas) → fix2 (Codex); los diez mutantes mueren y el cliente da 846 pruebas en verde → fase cerrada. [Resumen de la fase en review.md](review.md#fase-11--límites-en-kairos-mcp-en-el-cliente-y-en-el-portal-t-61-a-t-66).

---

## Fase 12 — Cierre del hito B: clientes acotados y secretos fuera

**Estado**: completado · **Hito**: B · **Estimado**: 9.6h (8h base) · **Real**: — · **Coste est.**: 480 € · **Tokens est.**: 873 k

### T-67 — Ensayo aislado del hito B: límites por clave, captura sin pérdida y secretos fuera

- **Descripción**: Etapa `b` de `scripts/rehearse-access-control.py` en `kairos-acc-b`: K1 recibe 429 mientras K2 sigue en 200; una captura limitada por una cuota agotada se entrega al levantarse el límite; las siete cadenas de S-01 no llegan a la base ni a los logs de los contenedores; el despliegue rechaza un directorio de secretos dentro del repo. Fuente: CA-17, CA-20, CA-23, CA-31.
- **Changelog**: En Windows, el dispatcher del cliente ya no se bloquea segundos al revisar la instalación: los hooks y `kairos status` dejan de fallar con `dispatcher_unavailable`.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 1.60h
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-66
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`, `scripts/rehearse-access-capture.mjs` (añadido con nota: conduce el dispatcher y la cola del árbol), `scripts/measure-request-profile.py` (añadido con nota: el perfil de T-35 se mide sobre el despliegue de la etapa), `client/lib/lifecycle.mjs`, `client/lib/install.mjs`, `client/lib/cli.mjs`, `client/tests/lifecycle.test.mjs` (añadidos con nota: causa raíz del fallo de `hooks` en la ejecución 1, el dispatcher bloqueado al verificar la instalación)
- **Cubre (tests)**: —
- **Verificación**:
  - `python -m unittest discover -s scripts/tests -p test_rehearse_access_control.py` → `OK`
  - `npm test` en `client/` → 0 fallos (incluye la regresión del dispatcher de la ejecución 1)
  - `python scripts/rehearse-access-control.py --project-name kairos-acc-b --embed-stub --stage b` → `limits_isolated`, `capture_kept_under_429`, `secrets_not_stored` y `secrets_dir_rejected`

**Criterios de aceptación**
- [x] Perfil de T-35 repetido con los límites de la fase 10 activos (tasa, cuota, flujos): ninguna cadena medida recibe 429 (ampliación de T-42 diferida desde T-54)
- [x] Medir recargas y flujos de varias pestañas de una sesión del portal y registrar los 429 de los cubos 160/60 y 12/12.
- [x] Las cuatro marcas quedan en `Notas`
- [x] Un solo proyecto `kairos-acc-b`, retirado al acabar; nada `knowledge-graphs-*`
- [x] El cliente del ensayo es el del árbol, con su cola en un directorio temporal

**Subtareas**
- [x] Etapa `b` y su prueba con dobles
- [x] Ejecutar en primer plano
- [x] Retirar el proyecto

**Notas**: código y dobles listos (2026-12-14); el ensayo real espera el OK del usuario. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `48f7e019ea66`.


RED: `client/tests/lifecycle.test.mjs::the dispatcher rereads its settings without verifying the whole installation on every tick` falló con AssertionError: five refreshes made 11135 lstat calls; one verification makes 2210 · 2026-12-14.
Minor de la revisión corta de `abfa455` cerrados (2026-12-14): la caché guarda el manifiesto que verificó `loadInstallation` (RED: «the dispatcher keeps the settings of the manifest it verified…» falló con `actual: 'summary', expected: 'off'`); pruebas nuevas para la siembra del daemon desde `cli.mjs` y un cambio de `project_id` de la misma longitud; mueren M5, M7 y el mutante de la carrera; `npm test` 850/850 dos veces.
**Ejecución 2** (2026-12-14, copia limpia de `923ba7a`, 11:13; no incluye `c3d4ae3`, la caché de bytes del manifiesto, cubierta por sus pruebas unitarias): exit 0, los 15 pasos; marcas `secrets_dir_rejected`, `limits_isolated` (K1 429 con `Retry-After: 60`, K2 200), `capture_kept_under_429` y `secrets_not_stored` (7/7 cadenas); perfil de T-35 sin fallos ni 429 reales y `hook_diagnostics` vacío; portal con 16 pestañas: 160/60 → 64×200 y 16×429, 12/12 → 12×200 y 4×429, flujos 4 abiertos y 2 `too_many_streams`; retirada completa y sin recursos `kairos-acc-b` ni `knowledge-graphs-*` tocados. [Evidencia](execution-history.md#fase-12--t-67-ejecución-2).

### T-68 — Revisión del diff completo del hito B

- **Descripción**: Lentes completas sobre el diff entero del hito (`git diff main...HEAD`; con el hito A ya fusionado, solo lo posterior a su fusión), no fase a fase: interacciones entre fases, alcance declarado, restricciones duras y deuda aceptada. Partida propia de ≥ 2 h IA. Cada fix se revisa como código nuevo. Fuente: retro de la Iniciativa 3; CA-35.
- **Changelog**: Interno: revisión del diff completo del hito B.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.50h · real —
- **Supervisión**: est. 0.62h · real —
- **Previsión IA**: 690 k in / 60 k out tok · ⚠️ verificar €
- **Dependencias**: T-67
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `server/memory_platform/privacy.py`, `client/lib/privacy.mjs`, `docs/contracts/redaction-cases.json`, `server/memory_platform/tests/measure_redaction.py`, `server/memory_platform/tests/test_privacy_cost.py`, `client/tests/measure-redaction.mjs`, `client/tests/capture.test.mjs`, `web/src/memory-api.ts`, `web/tests/memory-api.test.mjs`, `client/tests/dispatcher.test.mjs`, `docs/configuration.md`, `CHANGELOG.md`, `CHANGELOG.es.md` (añadidos con nota: fix1 Y, D5 a D8), `server/memory_platform/tests/test_limits_cost.py` (fix1 X, D1 y D9), `server/memory_platform/tests/test_api_limits.py` (fix2 X, J6: caché de `/health/ready`), `server/memory_platform/store_auth.py`, `server/memory_platform/tests/test_limits_quota.py`, `server/memory_platform/tests/store_surface.json`, `client/lib/install.mjs`, `client/tests/lifecycle.test.mjs`, `client/README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat main...HEAD` → rango y recuento de ficheros iguales a los que cita `review.md`
  - lectura: sección «Hito B — diff completo» de `review.md` sin Critical ni Important abiertos, con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente

**Criterios de aceptación**
- [x] `review.md` tiene la sección «Hito B — diff completo» con el rango revisado y cero Critical/Important abiertos
- [x] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [x] Lentes completas sobre el diff entero
- [x] Corregir la clase entera y revisar cada fix

**Notas**: correcciones del fix1.
- fix1 Y, H5/D5 `f72276f`: entorno (`os.environ[...] =`, `setenv(`, `SetEnvironmentVariable(`, `set`/`setenv NOMBRE v`), XML (`<add key value>`, `<NOMBRE>v</NOMBRE>`), U+00A0, `＝`, `：` y PGP en los dos motores; 17 casos positivos y 12 negativos en el contrato (`assignment-space-u00a0` pasa a redactar). RED: los 17 fallan en servidor y cliente · 2026-12-14. Mutante cuadrático de `_XML_ELEMENT`: ratio 13,3 a 16,7 > 8, muere. Oráculos de CPU verdes (30 servidor, 26 cliente). Fuera, declarado en `configuration.md`: otros espacios Unicode, `set` en minúsculas, valor en variable, XML con hijos o CDATA.
- fix1 Y, H6/D6 `63d17ca`: el portal ya no convierte un 429 desconocido en `rate_limited`; `/v1/auth/password` espera en su ruta y `too_many_attempts` fuera de identidad no espera. RED: «only the limit codes wait…» falló con `rate_limited !== too_many_attempts` · 2026-12-14. `npm test` web 84/84, typecheck y build.
- fix1 Y, H7, H9 y H10/D7: «hasta 2 publicaciones seguidas» en `configuration.md`; nota de T-67 sin `c3d4ae3`; arreglo del dispatcher en Windows en los dos CHANGELOG. TDD n/a: documentación.
- fix1 Y, H11/D8 `209c939`: «during an admission wait tick returns before it reads or changes the queue»; mata C9 (con el mutante, `pending` se llama 1 vez, se esperaba 0). Cliente `npm test` 880/880.
- fix1 X, H1/D1 y H12/D9 `88b17af`: 1 ficha + 1 por 32 KiB; 1 cuerpo ≥ 32 KiB a la vez (429, `Retry-After: 2`); salud fuera del pool; la cuota vuelve en los 422 de la redacción. D1: lecturas p95 40 → 0,77 s, `/health/live` 26 → 0,50 s, bucle 10,8 → 0,40 s. RED: las 12 de `test_limits_cost` sobre a93c0ad (`Ran 12`, failures=5, errors=9; decía «11 de 11», J13) · 2026-12-14; 6 mutantes.
- fix1 X, H4/D4 `90f3d05` (clave emitida por clave hereda `limits` y `quota_root_id`; RED con base) y H2/D2, H3/D3 `88542f0`. OpenAPI sin cambio.
- fix2 X `793e033`, `f60094c`: J1/J6/J7 hueco tras credencial y CSRF solo para escrituras ≥ 32 KiB, en `finally`; `/health/ready` de vuelo único, caché 1 s; sondas C: víctima 202 en todo. J2/J3/J8 watchdog, sin cuelgues (3×25 OK), constantes fijadas. J5/J9 vuelve la cuota de `invalid_capture_text` y del `invalid_agent_input` marcado `redaction`. J13-J15 RED, CHANGELOG, márgenes < 32 KiB (T-35 ≤ 631 B). RED: 27 mutantes muertos · 2026-12-14. D1 con carga ajena: historial.
- fix2 Y, J12 `08c12ff` (mata P11); J4/J10 `9b33038` (11 casos; mueren R1-R18 y SR1-SR12 citados); J11 `6a13203`: formas cercanas en los dos motores, `${X}v` ya no deja `}v`, 32 casos (RED 17/17 en ambos), 26 mutantes muertos, oráculos de CPU verdes. Detalle: historial.

**Evidencia local · 2026-12-15** La consulta de herencia de límites se verificó en la repetición dirigida del servidor (72/72). Después de la revisión de 433805e, d18231e corrige el reemplazo del runtime con la misma versión. El dictamen de GPT-6.3 Astra es favorable en el alcance funcional. Rango, intentos y requisitos pendientes en review.md.

**Cierre · 2026-12-17** Hito B revisado con lentes completas en la ronda R1 de cierre (A, B y C sobre `27a46a2..e9331e5` y `e9331e5..6d8590b`) y R2 (B y C sobre el fix1); 0 Critical/Important abiertos. `review.md` «Hito B — diff completo» y «Ronda R1/R2 de cierre». Suite final 2236/0/0 sobre `b6832f2`.

### T-69 — Comprobaciones de cierre y notas de cambio del hito B

- **Descripción**: Comprobar migraciones solo aditivas (la versión 13 no se reabre), diff aditivo de ambos contratos, `kairos-mcp.json` sin cambios, ningún ensayo ni prueba contra recursos `knowledge-graphs-*` y suites con 0 fallos y 0 omitidos. Escribir las entradas del hito en los dos CHANGELOG, bajo «Sin publicar», y repasar la frase «Coordinación» del plan: los tres 429 con sus mensajes fijos y valores por defecto, rechazos nuevos por redacción, `key_file_too_open`, `secrets_dir_unsafe` y el Compose sin `./secrets`, con la nota a la Iniciativa 7. Fuente: CA-10, CA-37.
- **Changelog**: Interno: comprobaciones de cierre y notas de cambio del hito B.
- **Estado**: completado
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real —
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-68
- **Tipo**: test
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `332bc8482e02`.

**Criterios de aceptación**
- [x] `test_migrations_additive.py` y `test_contract_additive.py` pasan; mismas herramientas MCP
- [x] CA-16 a CA-27 y CA-31 a CA-33 tienen evidencia en `Notas` de su tarea
- [x] Mismas entradas en los dos idiomas; no cambia la versión ni se publica nada

**Subtareas**
- [x] Comprobaciones, de una en una
- [x] CHANGELOG y «Coordinación»

**Evidencia local · 2026-12-15** La [CI de #9](https://github.com/daycry/kairos/actions/runs/49577546753) sobre 433805e pasó los seis controles. MEMORY_TEST_RESULT con 2207 pruebas PostgreSQL, 0 errores, 0 fallos y 0 omitidas. Incluye 22 pruebas de migraciones y 21 de contratos. Se conservan las 34 herramientas MCP. Los dos CHANGELOG recogen los límites, las reglas de privacidad y los errores de configuración. Referencias de CA-16 a CA-27 y CA-31 a CA-33 en review.md y en las notas de las fases 7 a 11. El control de T-68 sigue abierto.

### T-70 — Pull request del hito B (solo con OK del usuario)

- **Descripción**: Abrir el PR del hito B desde `codex/access-control-b`, solo con el OK expreso del usuario; la tarea no se cierra hasta que el PR exista. Sin merges ni publicación. Fuente: evaluación (un PR por hito).
- **Changelog**: Interno: PR del hito B.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-69
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-11-19-access-control/tasks.md`
- **Cubre (tests)**: —
- **Verificación**: `gh pr view --json number,state,headRefName` → PR abierto desde `codex/access-control-b` (`state: OPEN`)

**Criterios de aceptación**
- [x] OK expreso del usuario anotado en `Notas`
- [x] El PR enlaza el ledger y lista los hallazgos S-01, S-08, S-10 y S-11 cerrados con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [x] Pedir el OK y abrir el PR
- [x] Anotar el número en `Notas`

---

**Evidencia local · 2026-12-15** El usuario autorizó ambos PR el 15 de diciembre. El [PR #9](https://github.com/daycry/kairos/pull/9) está abierto para revisión de codex/access-control-b a main con la evidencia de S-01, S-08, S-10 y S-11 y los seis controles de [CI de #9](https://github.com/daycry/kairos/actions/runs/49577546753) en verde. #7 y #8 ya habían integrado la parte anterior. La revisión de T-68 sigue pendiente antes de la fusión.

**Fusión adelantada · R1 de cierre (G3) · 2026-12-16** El usuario fusionó el PR #9 en `main` el 16 de diciembre a las 09:13 (`f64b805`), antes de cerrar la revisión de T-68, que `review.md` ponía como condición. El PR ya no está `OPEN`: la Verificación de esta tarea se lee como «PR creado y fusionado por el usuario». La tercera ronda de T-68 se cierra en `feat/access-control-close` (ronda R1 de cierre).

## Fase 13 — Capacidades del servidor y base del portal (C-05, C-08)

**Estado**: completado · **Hito**: C · **Estimado**: 35.7h (29.75h base, de ellas 11.75h de revisión adversarial) · **Real**: 5.75h IA · **Coste est.**: 1.785 € · **Tokens est.**: 916 k

### T-71 — Arnés de Chromium: ejecutarlo tal cual y anotar su estado (R-06)

- **Descripción**: Primera tarea del portal: construir las etiquetas locales `kairos-web:native-test` y `kairos-test:native` y ejecutar `Dockerfile.e2e` sin cambios (su última evidencia es del 2026-11-06). Anotar los comandos exactos y el estado; reparar lo mínimo para volver a verde. Fuente: R-06; DC-9.
- **Changelog**: Interno: arnés de navegador real recuperado.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 1.3h
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: test
- **Archivos**: `server/memory_platform/Dockerfile.e2e`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/test_e2e_fixture.py`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md` (añadidos con nota: el arreglo suma una prueba al servidor y el mínimo sube en los cuatro sitios)
- **Cubre (tests)**: E2E-01, E2E-02, E2E-03, E2E-04, `test_e2e_fixture`
- **Verificación**: `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` → exit 0 con los casos existentes (Docker local)

**Criterios de aceptación**
- [x] Los comandos de construcción de las dos etiquetas quedan en `Notas`; los reutilizan T-81 y T-90
- [x] Los casos actuales pasan, o cada fallo queda explicado y reparado

**Subtareas**
- [x] Construir las etiquetas
- [x] Ejecutar tal cual y anotar el estado
- [x] Reparar lo mínimo

**Notas**: Comandos: `docker build -f server/memory_platform/Dockerfile --target test -t kairos-test:native .`, `docker build -f web/Dockerfile --target test -t kairos-web:native-test .` y `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` (con red, con el OK del usuario del 2026-12-14). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `06778577ec59`.

RED: `test_e2e_fixture.test_the_portal_api_answers_a_corpus_question_with_the_synthetic_provider` falló con 403 corpus_answer_disabled · 2026-12-14.

### T-72 — `capabilities` en `/v1/auth/me` y su test acción → ruta (O2)

- **Descripción**: El resolvedor calcula `capabilities` y `/v1/auth/me` las publica: acciones de instancia (`users.list`, `users.manage`, `projects.create`, `account.password`, `account.sessions`) y, por proyecto, los permisos que la credencial puede delegar. Una tabla cerrada capacidad → rutas en la prueba comprueba que una capacidad ausente implica 403 y que toda ruta de administración figura bajo alguna capacidad. Sustituye al `is_admin` que presupuestó la evaluación (1,5 h); las otras 5 h son coste extra de O2. Fuente: CA-38 (b); design.md §O2 y §6; D-05, D-06.
- **Changelog**: `/v1/auth/me` publica `capabilities`: las acciones que la credencial puede ejecutar y los permisos que puede delegar por proyecto.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real 0.9h
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/store_surface.json` (añadido con nota: dos métodos nuevos de `Store`), `docs/operations.md`, `CHANGELOG.md`, `CHANGELOG.es.md` (añadidos con nota: comportamiento visible), `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_limits_streams.py`, `server/memory_platform/tests/test_passwords.py` (añadidos con nota: sus dobles de `Store` responden a `capabilities`)
- **Cubre (tests)**: `test_capabilities`, `test_auth_cache`
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_capabilities|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Administrador global con sesión, administrador de proyecto, usuario sin administración y clave reciben cada uno sus capacidades; una clave nunca recibe `users.list` ni `users.manage`
- [x] Capacidad ausente → 403 en cada una de sus rutas, para cada perfil; una ruta de acceso nueva sin capacidad deja el test en rojo
- [x] Mutante: publicar una capacidad de más no abre la ruta; el cálculo vive en el resolvedor y el campo es aditivo en el OpenAPI

**Subtareas**
- [x] Prueba en rojo y cálculo en el resolvedor
- [x] Tabla capacidad → rutas, recorrido por perfil y mutante

**Notas**: `capabilities = {actions, delegate}` en `/v1/auth/me`, junto a `actor` y `key`; `AuthMixin._capabilities` solo pregunta a `_global_admin`, `_visible_projects` y `_delegate` (sin SQL propio). Fix1 de T-77: `delegate` (altas) y `delegate_keys` (claves); una clave con caducidad tiene `delegate` vacío. Desviación de design §5 (D4): el cálculo va en el resolvedor (`store_auth`), según el ADR candidato, no en `store_access.py`, que sigue en Archivos sin tocarse y no hace falta. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `13ec5f112093`.


RED: `test_capabilities (10 casos)` falló con KeyError capabilities y $ref en /v1/auth/me; Store sin _capabilities · 2026-12-14.

### T-73 — Autorización de las rutas nuevas: 403 y CSRF por ruta, y delegación intacta (CA-42)

- **Descripción**: Tests de servidor: deshabilitar y rehabilitar, sustituir permisos, listar o cerrar sesiones ajenas y listar usuarios responden 403 a una sesión que no es de administrador global y a cualquier clave. Toda acción con sesión que cambia estado exige origen permitido y token CSRF. `POST /v1/users` conserva la delegación: `test_api_limits.py:147-149` sigue pasando sin tocarlo. Fuente: CA-42; decisión 6.
- **Changelog**: Interno: pruebas de autorización de las rutas de administración nuevas.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real 0.3h
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-72
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_access_authz.py`
- **Cubre (tests)**: `test_access_authz` (E2E-04 en navegador, pendiente de T-71)
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_authz|test_api_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Matriz ruta × perfil (administrador global, administrador de proyecto, usuario y clave) con 403 donde corresponde
- [x] Cada ruta que cambia estado con sesión falla sin CSRF o con un origen no permitido
- [x] `test_api_limits.py` no se modifica

**Subtareas**
- [x] Matriz de perfiles
- [x] Casos de CSRF y origen

**Notas**: añadido con nota (fix1 de la revisión de la fase 3, gap 10, decisión del usuario 2026-11-26): la ruta `GET /v1/users/{id}/sessions` (listar sesiones ajenas, CA-42) ya existe. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `85b697ec0633`.

### T-74 — DOM de frontera compartido entre los tests del portal (O2)

- **Descripción**: Sacar las clases `Element`, `Input` y `Select` y la API de fixture de `web/tests/memory-portal.test.mjs` a `web/tests/boundary-dom.mjs`, para que los tests de los módulos nuevos las compartan. Sin cambio de casos. Coste extra de O2. Fuente: design.md §O2 «Portal en módulos»; DC-9.
- **Changelog**: Interno: los tests del portal comparten un mismo DOM de pruebas.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real 0.25h
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: frontend
- **Archivos**: `web/tests/boundary-dom.mjs`, `web/tests/memory-portal.test.mjs`, `web/tests/corpus-panel.test.mjs`, `web/tests/boundary-dom.test.mjs` (añadido con nota: prueba lo nuevo del DOM)
- **Cubre (tests)**: `boundary-dom.test.mjs`
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Los 65 casos actuales del portal pasan sin cambiar ninguna aserción
- [x] El DOM compartido cubre lo que necesitan los paneles nuevos: diálogo de confirmación, casillas por permiso y campos de contraseña

**Subtareas**
- [x] Extraer el DOM y la API de fixture
- [x] Suite del portal en verde

**Notas**: TDD n/a en la extracción (refactor; los 40 casos de `memory-portal` y `corpus-panel` pasan sin tocar aserciones; la suite web tenía 74). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `4a2ce647b2bd`.

### T-75 — Portal: métodos de `memory-api.ts` y tipos de las rutas nuevas

- **Descripción**: Métodos de cliente para contraseña, usuarios (deshabilitar, permisos, sesiones), sesiones propias y claves (caducidad, rotación), y tipo `Actor` con `capabilities` y `key`. Solo operaciones presentes en `memory-platform.openapi.json`. Fuente: CA-43; P-02.
- **Changelog**: Interno: el cliente HTTP del portal conoce las rutas nuevas de acceso.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real 0.2h
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-72
- **Tipo**: frontend
- **Archivos**: `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/tests/memory-api.test.mjs`
- **Cubre (tests)**: `memory-api.test.mjs` (3 casos de acceso); E2E-01 a E2E-03 en el navegador, pendientes (T-71)
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Cada método llama a su ruta `/v1` con el cuerpo y el CSRF esperados
- [x] `npm run typecheck` sin errores

**Subtareas**
- [x] Pruebas en rojo
- [x] Métodos y tipos

**Notas**: 13 métodos (contraseña, sesiones propias, usuarios, claves); ids con `encodeURIComponent`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `a04da6c68a6d`.


RED: `memory-api.test.mjs (3 casos de acceso)` falló con TypeError: api.changePassword is not a function · 2026-12-14.

### T-76 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.4h
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-75
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: TDD n/a. `kairos-test:i4p13`: 2175, 0 fallos, errores y omitidos (el 1.er intento, 3 errores de dobles de `Store`, fix `e53bf52`). Mínimo 2159 → 2175 en los cuatro sitios. Web 81/81 y `vite build`; cliente 847; MCP 142 (anfitrión); scripts 268 (1 omitida). Desviación (D4, fix1 de T-77): `docker build -f web/Dockerfile.test .` no se ejecutó, se sustituyó por `npm test`, `typecheck` y `vite build` en el anfitrión; lo ejecuta el orquestador al cerrar. [Detalle](execution-history.md#fase-13--ejecución).

### T-77 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la autorización y 0,5 × en el resto la implementación. Superficie: capacidades que no coinciden con lo que el servidor comprueba, rutas de administración accesibles con una clave o sin CSRF, y regresión de la delegación del alta.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Cerrada**: 2026-12-14
- **Tiempo humano**: est. 11.75h · real —
- **Tiempo IA (ejec.)**: est. 1.21h · real 2.40h
- **Supervisión**: est. 0.30h · real —
- **Previsión IA**: 333 k in / 29 k out tok · ⚠️ verificar €
- **Dependencias**: T-76
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `web/Dockerfile.test` (añadido con nota: la imagen no copiaba el contrato que leen las pruebas de tipos del fix1), `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md` (mínimo 2180)
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

Intento 1 (lentes A, B y C, Opus): 1 Important (delegación anunciada a una clave con caducidad) y 6 Minor → fix1. Revisión corta B+C: 0 Critical/Important, 3 Minor → fix2. Cierre: servidor 2180 pruebas y 0 fallos sobre `36f4639`; `web/Dockerfile.test` no copiaba `docs/contracts/memory-platform.openapi.json` (2 pruebas en rojo, ENOENT), corregido y 83/83 → fase cerrada. [Resumen en review.md](review.md#fase-13--capacidades-del-servidor-y-base-del-portal-t-71-a-t-77).

---

## Fase 14 — Portal: «Mi cuenta» y «Claves para agentes» (C-08)

**Estado**: completado · **Hito**: C · **Estimado**: 42.3h (35.25h base, de ellas 12.25h de revisión adversarial) · **Real**: — · **Coste est.**: 2.115 € · **Tokens est.**: 1086 k

### T-78 — «Mi cuenta»: vista `account`, cambio de contraseña y sesiones (CA-40)

- **Descripción**: Crear `web/src/account-panel.ts`, cargado como `corpus-panel.ts` (`memory-portal.ts:228`), con la vista `account` y su entrada junto a «Salir», visible para cualquier sesión con `account.password`; no vive en `settingsView`. Formulario de cambio de contraseña con los errores junto al campo y los campos vacíos tras enviar. Lista de sesiones propias (creación, caducidad, IP y cuál es la actual) y cierre de las demás con el diálogo de confirmación existente (`memory-portal.ts:693-696`). Fuente: CA-40, CA-05; DC-8; D-06.
- **Changelog**: El portal tiene una sección «Mi cuenta» para cambiar la contraseña y cerrar las demás sesiones.
- **Estado**: completado
- **Tiempo humano**: est. 7h · real —
- **Tiempo IA (ejec.)**: est. 0.72h · real —
- **Supervisión**: est. 0.18h · real —
- **Previsión IA**: 198 k in / 17 k out tok · ⚠️ verificar €
- **Dependencias**: T-77
- **Tipo**: frontend
- **Archivos**: `web/src/account-panel.ts`, `web/src/memory-portal.ts`, `web/tests/account-panel.test.mjs`, `web/src/portal-ui.ts`
- **Cubre (tests)**: E2E-02, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Cualquier sesión ve «Mi cuenta», también sin el permiso `admin` en ningún proyecto; el panel se pinta solo según `capabilities`
- [x] Contraseña actual incorrecta y nueva demasiado corta se muestran junto a su campo; los campos de contraseña quedan vacíos tras enviar, con éxito o con error
- [x] La lista de sesiones se actualiza sin recargar; cerrar pide confirmación y la sesión actual no se cierra desde ahí

**Subtareas**
- [x] Pruebas de DOM en rojo
- [x] Módulo, montaje, formulario y sesiones

**Evidencia local · 2026-12-15** TypeScript y 119 pruebas de web en verde. account-panel.test.mjs cubre sesiones, cambio, mensajes por campo y limpieza.

### T-79 — «Claves para agentes» en `access-panel.ts`: caducidad, último uso y rotación (CA-41)

- **Descripción**: Crear `web/src/access-panel.ts` con la pestaña «Claves para agentes», que sale de `accessSettings` (`memory-portal.ts:641-670`): caducidad opcional al crear, columnas de caducidad («sin caducidad» o la fecha) y de último uso, y rotación con gracia. Revocar y rotar sin gracia piden confirmación. La clave nueva se muestra una sola vez. Fuente: CA-41; DC-8; design.md §O2.
- **Changelog**: La pestaña «Claves para agentes» permite crear claves con caducidad, ver su último uso y rotarlas.
- **Estado**: completado
- **Tiempo humano**: est. 7h · real —
- **Tiempo IA (ejec.)**: est. 0.72h · real —
- **Supervisión**: est. 0.18h · real —
- **Previsión IA**: 198 k in / 17 k out tok · ⚠️ verificar €
- **Dependencias**: T-78
- **Tipo**: frontend
- **Archivos**: `web/src/access-panel.ts`, `web/src/memory-portal.ts`, `web/tests/access-panel.test.mjs`, `web/tests/memory-portal.test.mjs`
- **Cubre (tests)**: E2E-03, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] La lista muestra «sin caducidad» o la fecha, y el último uso
- [x] La clave creada o rotada se muestra una sola vez y desaparece del DOM al cerrar el aviso
- [x] Crear, listar y revocar claves se comportan como antes para quien ya los usaba

**Subtareas**
- [x] Pruebas en rojo
- [x] Mover la pestaña al módulo
- [x] Caducidad, último uso y rotación

**Evidencia local · 2026-12-15** Creación, fecha local, último uso, rotación y revocación en access-panel.test.mjs. Se impide cambiar de pestaña durante la emisión y se descarta la respuesta si termina la sesión. TypeScript y 119 pruebas de web en verde.

### T-80 — Tests de DOM de frontera de «Mi cuenta» y «Claves para agentes» (CA-40, CA-41)

- **Descripción**: Unos doce casos sobre el DOM compartido: controles por perfil, ruta y cuerpo de cada acción, errores junto al campo, campos vacíos tras enviar y lista actualizada. Fuente: CA-40, CA-41; DC-9.
- **Changelog**: Interno: pruebas de DOM de las secciones «Mi cuenta» y «Claves para agentes».
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-79
- **Tipo**: test
- **Archivos**: `web/tests/account-panel.test.mjs`, `web/tests/access-panel.test.mjs`, `web/tests/boundary-dom.mjs`, `web/tests/portal-fixture.mjs`
- **Cubre (tests)**: E2E-02, E2E-03
- **Verificación**:
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] CA-40 y CA-41 cubiertos en el nivel de DOM de frontera, con sus casos de error; equivalente local anotado si la CI no se ejecuta

**Subtareas**
- [x] Casos por perfil
- [x] Casos de error y de lista

**Evidencia local · 2026-12-15** Equivalente local de CI en web, tsc --noEmit y node --experimental-strip-types --experimental-vm-modules --test tests/*.test.mjs. 119 pruebas, sin fallos ni omisiones.

### T-81 — Chromium real: siembra del fixture y flujos de «Mi cuenta» y «Claves» (CA-40, CA-41)

- **Descripción**: `e2e_fixture.py` siembra usuarios, permisos y claves para los cuatro flujos, y `test_e2e_fixture.py` lo comprueba en la CI. Flujos de Chromium contra API y base de fixture: cambio de contraseña con el 401 real de una segunda sesión, cierre de sesiones, creación con y sin caducidad y rotación. Solo Docker local; el resultado se anota en el ledger. Fuente: CA-40, CA-41; DC-9.
- **Changelog**: Interno: flujos de navegador real de «Mi cuenta» y «Claves para agentes».
- **Estado**: completado
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real —
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-80
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/test_e2e_fixture.py`, `server/memory_platform/Dockerfile.e2e`
- **Cubre (tests)**: E2E-02, E2E-03
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` → exit 0 con los flujos nuevos (Docker local; etiquetas según T-71)
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_e2e_fixture|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Los dos flujos pasan en Chromium con sesión y CSRF reales
- [x] `test_e2e_fixture.py` pasa en la suite del servidor
- [x] La salida queda en `Notas`

**Subtareas**
- [x] Sembrar el fixture
- [x] Flujo de CA-40
- [x] Flujo de CA-41

**Evidencia local · 2026-12-15** CA-40 y CA-41. Chromium 156, FastAPI y PostgreSQL aislados, 24 casos correctos y 0 fallos. Pasaron E2E-02-my-account y E2E-03-agent-keys con navegación por teclado. Las tres pruebas de test_e2e_fixture.py dieron ok.

### T-82 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-81
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Evidencia local · 2026-12-15** La [CI de #10](https://github.com/daycry/kairos/actions/runs/49577903660) sobre 8ef7db0 registró MEMORY_TEST_RESULT con 2212 pruebas en PostgreSQL 17.12, 0 fallos, 0 errores y 0 omitidas. Mínimo de 2212 en CI, su guarda, README y operaciones. TypeScript y 119 pruebas de portal en verde en local y en CI. Compilación y nginx verificados en Docker. Se aplicó ledger-archive.py al registro.

**Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

### T-83 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la entrada de «Mi cuenta» y 0,5 × en el resto la implementación. Superficie: secretos que permanecen en el DOM (contraseñas, clave recién emitida), acciones sin confirmación y controles que el portal decide por su cuenta.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Tiempo humano**: est. 12.25h · real —
- **Tiempo IA (ejec.)**: est. 1.26h · real —
- **Supervisión**: est. 0.31h · real —
- **Previsión IA**: 347 k in / 30 k out tok · ⚠️ verificar €
- **Dependencias**: T-82
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `web/src/access-panel.ts`, `web/src/memory-portal.ts`, `web/tests/portal-fixture.mjs`, `web/tests/access-panel.test.mjs`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

---

**Evidencia local · 2026-12-15** Revisión funcional de GPT-6.3 Astra. El panel conserva la respuesta de emisión ante navegación o respuestas tardías. Casos de creación, rotación, cambio de proyecto, historial y desmontaje del formulario en access-panel.test.mjs. Sigue pendiente el protocolo completo de revisión.

## Fase 15 — Portal: «Usuarios», alta delegada y paridad (C-08)

**Estado**: completado · **Hito**: C · **Estimado**: 54.6h (45.5h base, de ellas 17.5h de revisión adversarial) · **Real**: — · **Coste est.**: 2.730 € · **Tokens est.**: 1401 k

**Cierre · 2026-12-17** Fase 14 revisada con lentes A, B y C en la ronda R1 de cierre y sus arreglos en R2; 0 Critical/Important abiertos; mutantes en `review.md` (R2) y en la matriz de T-101. Suite final 2236/0/0.

### T-84 — «Usuarios»: deshabilitar, rehabilitar y cerrar sesiones (CA-39)

- **Descripción**: Pestaña «Usuarios» en `access-panel.ts` para quien tiene `users.manage`: estado de cada usuario, deshabilitar y rehabilitar, y cerrar todas sus sesiones, con confirmación antes de deshabilitar o cerrar. La lista refleja cada acción sin recargar. Fuente: CA-39; DC-8.
- **Changelog**: La pestaña «Usuarios» permite deshabilitar y rehabilitar usuarios y cerrar sus sesiones.
- **Estado**: completado
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real —
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-83
- **Tipo**: frontend
- **Archivos**: `web/src/access-panel.ts`, `web/src/memory-portal.ts`, `web/tests/access-panel.test.mjs`
- **Cubre (tests)**: E2E-01, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Cada acción se refleja en la lista sin recargar y pide confirmación antes de deshabilitar o cerrar sesiones
- [x] No se ofrece deshabilitarse a uno mismo; el 409 del servidor se muestra como un error legible

**Subtareas**
- [x] Pruebas en rojo (oráculo de A-08)
- [x] Lista con estado
- [x] Acciones con confirmación

**Evidencia local · 2026-12-15** La cuenta propia no ofrece deshabilitar. Los tests de DOM comprueban confirmaciones, cambios de estado y 409. 119 pruebas web en verde.

**Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

### T-85 — «Usuarios»: editor de permisos por proyecto (CA-39)

- **Descripción**: Editor que muestra los permisos por proyecto de un usuario y los sustituye con `PUT /v1/users/{id}/grants`. Ofrece solo proyectos y permisos existentes y muestra el resultado sin recargar. Fuente: CA-39, CA-04.
- **Changelog**: Un administrador edita desde el portal los permisos por proyecto de cada usuario.
- **Estado**: completado
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real —
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-84
- **Tipo**: frontend
- **Archivos**: `web/src/access-panel.ts`, `web/tests/access-panel.test.mjs`, `server/memory_platform/store_auth.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_access_users.py`, `docs/contracts/memory-platform.openapi.json`, `web/src/memory-types.ts`, `web/src/memory-api.ts`, `server/memory_platform/limits.py`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`
- **Cubre (tests)**: E2E-01, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] El cuerpo enviado es la sustitución completa, no un parche parcial
- [x] Cancelar no cambia nada; un 422 se muestra junto al editor

**Subtareas**
- [x] Pruebas en rojo
- [x] Editor por proyecto
- [x] Envío y refresco

**Evidencia local · 2026-12-15** La consulta GET /v1/users/directory expone estado y desglose de permisos a administración general. Se mantiene la firma histórica de GET /v1/users. TypeScript, 119 pruebas web y las 3 pruebas de paridad en verde.

**Desviación declarada · R1 de cierre (G4) · 2026-12-16** La ruta `GET /v1/users/directory` no estaba en `design.md` (D-05 solo preveía `GET /v1/users` sin cambios). Es aditiva en el OpenAPI, solo la ve la administración general (403 en otro caso) y E2E-04 vigila ahora esa ruta. Declarada en `review.md`.

### T-86 — Alta delegada según `capabilities` y `memory-portal.ts` como mero montaje (CA-42)

- **Descripción**: El administrador de proyecto ve «Usuarios» solo con el panel «Crear usuario», que ofrece los proyectos y permisos que puede delegar, tomados de `capabilities`. Tras el alta ve una confirmación y la lista de las altas de esa visita, en memoria (DC-8). `memory-portal.ts` solo monta los dos módulos y deja de decidir con `scopes.includes('admin')`. `GET /v1/users` no cambia. Fuente: CA-42; CA-38 (b); DC-8; D-05.
- **Changelog**: Un administrador de proyecto da de alta personas para sus proyectos desde el portal; el resto de la administración solo la ve el administrador general.
- **Estado**: completado
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-85
- **Tipo**: frontend
- **Archivos**: `web/src/access-panel.ts`, `web/src/memory-portal.ts`, `web/tests/access-panel.test.mjs`, `web/tests/memory-portal.test.mjs`
- **Cubre (tests)**: E2E-04
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] El administrador de proyecto ve el alta y ningún control de administración nuevo; un usuario sin `admin` en ningún proyecto no ve ningún control de administración
- [x] `memory-portal.ts` no decide por `scopes` ni por `is_admin` (búsqueda en el test)
- [x] La lista de altas de la visita se pierde al recargar y no llama a `GET /v1/users`

**Subtareas**
- [x] Pruebas en rojo por perfil
- [x] Panel de alta delegada
- [x] Retirar las decisiones por `scopes`

**Evidencia local · 2026-12-15** La vista obtiene las capacidades después de iniciar sesión y al crear un proyecto. La delegación filtra por permisos comunes y conserva las altas solo durante la visita a Configuración. El delegado no consulta el directorio.

**Nota del criterio 2 · R1 de cierre (G5) · 2026-12-16** Solo se retiraron las decisiones de administración (la búsqueda del test pasa). write, publish y validate siguen saliendo de la unión de `actor.scopes`. Queda como deuda declarada: cada ruta del servidor decide con su 403. Se resuelve en la iniciativa identity-oauth (K1, permisos por proyecto al compartir).

**Desviación declarada · R1 de cierre (G4) · 2026-12-16** «Mis claves» se muestra también a quien no administra ningún proyecto, para su inventario propio; DC-8 preveía que el usuario sin `admin` no viera ningún control de administración. No emite ni delega nada: el servidor sigue decidiendo con su 403. Declarada en `review.md`.

### T-87 — Tests de DOM de frontera de «Usuarios»: perfiles × controles (CA-39, CA-42)

- **Descripción**: Unos trece casos: qué controles ve cada perfil (administrador global, administrador de proyecto y usuario sin administración), cada acción llama a su ruta con su cuerpo, confirmaciones y lista actualizada. Fuente: CA-39, CA-42; DC-9.
- **Changelog**: Interno: pruebas de DOM de la pestaña «Usuarios» por perfil.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-86
- **Tipo**: test
- **Archivos**: `web/tests/access-panel.test.mjs`, `web/tests/memory-portal.test.mjs`, `web/tests/boundary-dom.mjs`
- **Cubre (tests)**: E2E-01, E2E-04
- **Verificación**:
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] CA-39 y CA-42 cubiertos en el nivel de DOM de frontera, con los tres perfiles; equivalente local anotado si la CI no se ejecuta

**Subtareas**
- [x] Matriz de perfiles
- [x] Casos de acción y confirmación

**Evidencia local · 2026-12-15** Tres perfiles, confirmaciones, actualización de listas y delegación verificados con DOM. 119 pruebas web en verde.

### T-88 — Tabla de paridad portal ↔ `/v1` ↔ `admin` y su test (CA-43)

- **Descripción**: Crear `docs/identity.md` con la tabla de paridad: cada acción del portal con su operación de `/v1`, su capacidad y, donde exista, su comando `admin`, más la excepción declarada de `admin set-key-limits`. Un test, en el host, comprueba que el portal solo llama a operaciones presentes en `memory-platform.openapi.json` y que ninguna acción de la tabla carece de operación. Fuente: CA-43; P-02.
- **Changelog**: La guía de identidad incluye la tabla de equivalencias entre cada acción del portal, su operación de `/v1` y su comando `admin`.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-87
- **Tipo**: test
- **Archivos**: `docs/identity.md`, `docs/index.md`, `scripts/tests/test_portal_parity.py`, `.github/workflows/ci.yml`, `web/tests/portal-operations.mjs`
- **Cubre (tests)**: —
- **Verificación**: `python -m unittest discover -s scripts/tests -p test_portal_parity.py` → `OK`

**Criterios de aceptación**
- [x] Toda llamada del portal a `/v1` corresponde a una operación del OpenAPI
- [x] Quitar una ruta del OpenAPI o añadir una llamada sin operación deja el test en rojo
- [x] La tabla lleva la columna de capacidad y la excepción de `admin set-key-limits`

**Subtareas**
- [x] Tabla de paridad
- [x] Test en `scripts/tests/` (lee `web/src/` y `docs/contracts/`)
- [x] Paso de CI con su equivalente local

**Notas**: El test vive en `scripts/tests/` porque las imágenes de test del portal y del servidor no contienen a la vez `web/src/` y `docs/contracts/`.

**Evidencia local · 2026-12-15** 3/3 pruebas de test_portal_parity.py. Se enumeran las operaciones desde el AST de TypeScript. El cotejo falla si falta PUT de permisos o aparece un DELETE sin contrato. La CI instala el analizador fijado en web/package-lock.json. Medición parcial de sesión win-a99c28616feb45fe9b350d07d02eced1 compartida con trabajo concurrente, sin imputar a una tarea concreta.

### T-89 — Estilos, accesibilidad y manual de las tres secciones del portal

- **Descripción**: Estilos de «Mi cuenta», «Claves para agentes» y «Usuarios» con los patrones existentes; accesibilidad básica (etiquetas asociadas, foco visible, errores con `aria-describedby` y diálogo de confirmación navegable con teclado) y la sección del portal en `docs/manual.md`. Fuente: CA-39, CA-40, CA-41; CA-37.
- **Changelog**: El manual describe las secciones «Mi cuenta», «Usuarios» y «Claves para agentes» del portal, que se usan también con teclado.
- **Estado**: completado
- **Tiempo humano**: est. 3.5h · real —
- **Tiempo IA (ejec.)**: est. 0.36h · real —
- **Supervisión**: est. 0.09h · real —
- **Previsión IA**: 99 k in / 9 k out tok · ⚠️ verificar €
- **Dependencias**: T-88
- **Tipo**: frontend
- **Archivos**: `web/src/memory-portal.css`, `web/src/access-panel.ts`, `web/src/account-panel.ts`, `docs/manual.md`, `server/memory_platform/tests/e2e_portal.py`
- **Cubre (tests)**: M-01
- **Verificación**:
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - lectura: `docs/manual.md` describe las tres secciones con los nombres de control reales y quién ve cada una

**Criterios de aceptación**
- [x] Cada campo tiene etiqueta y cada error se asocia a su campo; las tres secciones se recorren solo con teclado
- [x] `docs/manual.md` describe las tres secciones y quién ve cada una

**Subtareas**
- [x] Estilos y etiquetas
- [x] Manual

**Evidencia local · 2026-12-15** 119 pruebas de portal y comprobación de tipos correctas. Los cuatro recorridos E2E-01 a E2E-04 se completaron por teclado. El manual pasó 28 comprobaciones en Chromium a 1280 y 375 px sin errores del navegador ni peticiones externas.

### T-90 — Chromium real: flujos de «Usuarios» y de la delegación (CA-39, CA-42)

- **Descripción**: Flujos de Chromium. Como administrador global: alta, cambio de permisos, deshabilitar (con el 401 real de la sesión del usuario afectado), rehabilitar y cerrar sesiones. Como administrador de proyecto: alta delegada sin ver los controles nuevos y 403 al llamar a sus rutas a mano. Solo Docker local. Fuente: CA-39, CA-42; DC-9.
- **Changelog**: Interno: flujos de navegador real de «Usuarios» y de la delegación del alta.
- **Estado**: completado
- **Tiempo humano**: est. 2.5h · real —
- **Tiempo IA (ejec.)**: est. 0.26h · real —
- **Supervisión**: est. 0.06h · real —
- **Previsión IA**: 71 k in / 6 k out tok · ⚠️ verificar €
- **Dependencias**: T-89
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`
- **Cubre (tests)**: E2E-01, E2E-04
- **Verificación**: `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` → exit 0 con los flujos nuevos (Docker local; etiquetas según T-71)

**Criterios de aceptación**
- [x] Los dos flujos pasan en Chromium con sesión y CSRF reales; la salida queda en `Notas`

**Subtareas**
- [x] Flujo de CA-39
- [x] Flujo de CA-42

**Evidencia local · 2026-12-15** CA-39 y CA-42. Chromium 156, FastAPI y PostgreSQL aislados, 24 casos correctos y 0 fallos. Pasaron E2E-01-global-users y E2E-04-delegated-users con los perfiles del fixture.

### T-91 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-90
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Evidencia local · 2026-12-15** La [CI de #10](https://github.com/daycry/kairos/actions/runs/49577903660) sobre 8ef7db0 registró MEMORY_TEST_RESULT con 2212 pruebas en PostgreSQL 17.12, 0 fallos, 0 errores y 0 omitidas. Mínimo de 2212 en CI, su guarda, README y operaciones. 119 pruebas de portal, 21 de contratos y 274 de scripts en CI. Los contratos exportados coinciden. El cotejo de las 46 operaciones pasó también en local. Notas revisadas con ledger-archive.py.

**Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

### T-92 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la delegación y la paridad y 0,5 × en el resto la implementación. Superficie: controles de administración visibles o accionables por quien no debe, decisiones de permiso en el portal, inyección de HTML con nombres de usuario o de clave y llamadas a rutas fuera del OpenAPI.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.80h · real —
- **Supervisión**: est. 0.45h · real —
- **Previsión IA**: 496 k in / 43 k out tok · ⚠️ verificar €
- **Dependencias**: T-91
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `web/src/access-panel.ts`, `web/tests/access-panel.test.mjs`, `docs/manual.md`, `server/memory_platform/tests/e2e_portal.py`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

---

**Evidencia local · 2026-12-15** La revisión funcional confirmó el acceso al inventario propio sin exigir un proyecto administrado. Los grupos inválidos reciben foco programático. Pruebas en access-panel.test.mjs y e2e_portal.py. El protocolo de revisión sigue abierto.

## Fase 16 — Identidad: guía probada y extensibilidad (C-05)

**Estado**: completado · **Hito**: C · **Estimado**: 23.4h (19.5h base, de ellas 6.5h de revisión adversarial) · **Real**: — · **Coste est.**: 1.170 € · **Tokens est.**: 601 k

**Cierre · 2026-12-17** Fase 15 revisada con lentes A, B y C en la ronda R1 de cierre y R2; 0 Critical/Important abiertos. Suite final 2236/0/0; portal 138/138 (sin cambios en `web/`).

### T-93 — Guía de identidad: modelo y ocho procedimientos de alta y baja (CA-28)

- **Descripción**: Completar `docs/identity.md` con el modelo (un usuario por persona, una clave por máquina y otra por integración, permisos mínimos por proyecto) y pasos ejecutables, por el portal y por API o comando, para: alta de persona, de máquina y de integración, rotación, baja de máquina, baja de persona, portátil perdido y recuperación del administrador. Fuente: CA-28; A-05.
- **Changelog**: Nueva guía de identidad: cómo dar de alta y de baja personas, máquinas e integraciones, por el portal, por API o por comando.
- **Estado**: completado
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real —
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-92
- **Tipo**: docs
- **Archivos**: `docs/identity.md`, `docs/index.md`, `docs/RAG-INDEX.md`, `docs/integration.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**: lectura: ocho procedimientos, cada uno con su vía de portal y su vía de API o comando, y comandos que existen con esas opciones

**Criterios de aceptación**
- [x] Los ocho procedimientos tienen pasos copiables por las dos vías
- [x] Cada paso de portal cita un control real y cada comando, una opción real

**Subtareas**
- [x] Redactar el modelo
- [x] Redactar los ocho procedimientos
- [x] Enlazar desde el índice

**Evidencia local · 2026-12-15** Guía enlazada desde el índice. Sus diez fragmentos Python y el comando de recuperación se cotejan con test_identity_guide.py. El cotejo local detectó una modificación del comando.

**Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

### T-94 — Test que sigue la guía de principio a fin y compatibilidad de claves (CA-29, CA-30)

- **Descripción**: Sobre un servidor de pruebas recién inicializado, un test ejecuta los pasos de la guía: usuario, clave de máquina sobre un proyecto y clave de integración con `read`, `publish` y `validate`. Cada clave hace lo suyo, ninguna alcanza otro proyecto (404) ni ejerce un permiso que no tiene (403), y tras las bajas todas reciben 401. La clave de integración supera la comprobación `health` de custom-agents (`projects` y `capture_policy`) y una clave emitida en 0.4.1 sigue valiendo. Fuente: CA-29, CA-30.
- **Changelog**: Interno: una prueba ejecuta la guía de identidad de principio a fin.
- **Estado**: completado
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real —
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-93
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_identity_guide.py`, `server/memory_platform/tests/test_migrations_additive.py`, `docs/identity.md`, `server/memory_platform/Dockerfile`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_identity_guide|test_migrations_additive|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Cada clave hace lo suyo; 404 fuera de su proyecto, 403 sin el permiso y 401 tras las bajas
- [x] Cambiar un comando de la guía sin cambiar el test, o al revés, lo deja en rojo
- [x] La clave de integración obtiene `projects` y `capture_policy`; una clave de 0.4.1 autentica igual tras la migración 13

**Subtareas**
- [x] Prueba en rojo (oráculo de A-05) y cotejo guía ↔ test
- [x] Casos de `health` y de clave anterior

**Evidencia local · 2026-12-15** La prueba ejecutó los pasos de la guía contra PostgreSQL aislado y MCP. También pasó el caso de migración desde 0.4.1. Resultado de la repetición dirigida del servidor tras los ajustes, 72 pruebas, sin fallos, errores ni omisiones.

### T-95 — Nota de extensibilidad en `docs/architecture.md` (CA-38 c)

- **Descripción**: Nota de diseño a partir de DC-1: cómo se añadirían roles o grupos, inicio de sesión único y operaciones en bloque solo con tablas o columnas nuevas, sin cambiar el significado de las actuales, y qué cambia en el resolvedor y en `capabilities`. Describe además las tres costuras de O2 (`store_access.py`, `capabilities` y `limits.py`) y la hipótesis de una sola réplica. Fuente: CA-38 (c); P-01; DC-1.
- **Changelog**: `docs/architecture.md` explica el modelo de acceso y cómo ampliarlo con roles, grupos o inicio de sesión único sin romper lo existente.
- **Estado**: completado
- **Tiempo humano**: est. 2.5h · real —
- **Tiempo IA (ejec.)**: est. 0.26h · real —
- **Supervisión**: est. 0.06h · real —
- **Previsión IA**: 71 k in / 6 k out tok · ⚠️ verificar €
- **Dependencias**: T-94
- **Tipo**: docs
- **Archivos**: `docs/architecture.md`
- **Cubre (tests)**: —
- **Verificación**: lectura: tres ampliaciones, cada una con sus tablas nuevas y lo que cambia en el código; ninguna cambia el significado de una columna actual

**Criterios de aceptación**
- [x] Las tres ampliaciones quedan descritas solo con tablas o columnas nuevas
- [x] La nota cita ficheros y funciones reales del resolvedor

**Subtareas**
- [x] Redactar la nota
- [x] Cotejar con el código

**Evidencia local · 2026-12-15** docs/architecture.md identifica las funciones reales de resolución, los mapas de capacidades y los cambios aditivos de roles, grupos, identidad federada y trabajo en bloque.

### T-96 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-95
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Evidencia local · 2026-12-15** La [CI de #10](https://github.com/daycry/kairos/actions/runs/49577903660) sobre 8ef7db0 registró MEMORY_TEST_RESULT con 2212 pruebas en PostgreSQL 17.12, 0 fallos, 0 errores y 0 omitidas. Mínimo de 2212 en CI, su guarda, README y operaciones. La suite incluye los dos casos de la guía y la actualización desde 0.4.1. Las 51 comprobaciones locales de CI y paridad pasaron. Notas revisadas con ledger-archive.py.

**Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

### T-97 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 0,5 × la implementación. Superficie: pasos de la guía que no funcionan o conceden más permisos que los mínimos, y comandos que imprimen secretos.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: completado
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real —
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: T-96
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `docs/identity.md`, `server/memory_platform/tests/test_identity_guide.py`, `scripts/build-handbook.py`, `server/memory_platform/tests/check_handbook.py`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

---

**Evidencia local · 2026-12-15** GPT-6.3 Astra revisó la correspondencia funcional entre procedimientos, directorio y pruebas. Los cambios del inventario y los ejemplos se han cotejado con el portal y la comprobación de paridad. En el seguimiento de ac61442 se corrigieron la ruta de rotación y los argumentos de las dos operaciones MCP. La prueba local con ficheros sintéticos falló antes y pasó después. Astra 6.3 confirmó ambas correcciones. El manual incluye ahora la guía en la navegación y el ZIP. Chromium pasó las 30 comprobaciones y abrió la guía desde el índice en ambos tamaños. La revisión funcional no acredita las mutaciones exigidas por el protocolo.

## Fase 17 — Revisión del hito C y revisión de seguridad (C-07)

**Estado**: completado · **Hito**: C · **Estimado**: 27.0h (22.5h base) · **Real**: — · **Coste est.**: 1.350 € · **Tokens est.**: 1320 k

**Cierre · 2026-12-17** Fase 16 revisada con lentes A, B y C en la ronda R1 de cierre y R2; 0 Critical/Important abiertos. Suite final 2236/0/0.

### T-98 — Revisión del diff completo del hito C

- **Descripción**: Lentes completas sobre el diff entero del hito (`git diff main...HEAD`; con los hitos A y B ya fusionados, solo lo posterior a la fusión del B), no fase a fase: interacciones entre fases, alcance declarado, restricciones duras y deuda aceptada. Partida propia de ≥ 2 h IA. Cada fix se revisa como código nuevo. Fuente: retro de la Iniciativa 3; CA-35.
- **Changelog**: Interno: revisión del diff completo del hito C.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.50h · real —
- **Supervisión**: est. 0.62h · real —
- **Previsión IA**: 690 k in / 60 k out tok · ⚠️ verificar €
- **Dependencias**: T-97
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat main...HEAD` → rango y recuento de ficheros iguales a los que cita `review.md`
  - lectura: sección «Hito C — diff completo» de `review.md` sin Critical ni Important abiertos, con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente

**Criterios de aceptación**
- [x] `review.md` tiene la sección «Hito C — diff completo» con el rango revisado y cero Critical/Important abiertos
- [x] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [x] Lentes completas sobre el diff entero
- [x] Corregir la clase entera y revisar cada fix

**Evidencia local · 2026-12-15** El revisor funcional volvió a comprobar las tres incidencias del hito C en dos rondas de correcciones y emitió dictamen favorable. Ver review.md para el rango y las pruebas. Pendientes las demás comprobaciones del protocolo.

**fix2 · R2 de cierre · 2026-12-16** Lentes B y C sobre el fix1: 1 Important (B1) y 6 Minor, corregidos en `8e123bc` (C1, C2, B1 y B3) y `2636a19` (B4); C3 en este ledger y los CHANGELOG. El trabajo `seal` sella `/provider` al terminar el alta y `memory-api` no pasa a la aplicación hasta que el volumen es de root. `seal_provider` ya no sigue enlaces. Las pruebas de `bundle.py` ejecutan la orden, y la guía rechaza cualquier modo legible por otros. Rojo: 5 fallos y 13 errores en `test_standalone_first_run.py` antes del código, y los cinco casos de enlace en rojo en Linux (WSL) sobre `first_run.py` de `a81004c`. Mutantes muertos: P12, P15 a P19, P02, P04, P05 y P19 reescritos, D1 a D5, y N01 a N15 propios (N01 solo en Linux, donde corren las pruebas de enlaces simbólicos). Siguen vivos P22 y P23 (workflow). Verde: `test_standalone_first_run.py` 39 OK, con 2 omitidas en Windows (enlaces) que en WSL pasan (6/6). `test_standalone_package.py` 9 OK. `test_versions` y `GuideExamples` OK, con 5 omitidas por PostgreSQL. Suite de `scripts/tests`: 322, con 7 errores de `test_compose_security` por `docker compose config`, que superó los 30 s en este host; no tocan el paquete. Sonda de la lente C sobre el código nuevo: exit 1 y la víctima conserva 999:999 0400. Detalle en [review.md](review.md#ronda-r2-de-cierre--fix2).

**Cierre · 2026-12-17** Hito C revisado con lentes completas en R1 y R2 de cierre; cada fix posterior (T-100 fix2 a fix5) con su revisión B+C; 0 Critical/Important abiertos. `review.md` «Hito C — diff completo» y «Revisión de seguridad independiente (T-99) y sus arreglos (T-100)».

### T-99 — Revisión de seguridad independiente del diff completo y de la superficie de acceso (CA-34)

- **Descripción**: La hace el agente `reviewer` con contexto fresco, distinto del implementador, con las lentes completas y foco de seguridad, sobre el diff de toda la iniciativa (los tres hitos, desde `c858fa5`) y la superficie de acceso: autenticación, sesiones, claves, límites, redacción y secretos. Severidades A/M/B de la auditoría. Valida la nota de CA-38 (c). Se usan las lentes y no `nemesis`: CA-34 pide `review.md` en la iniciativa y revisión sobre el diff, y el DAST de `nemesis` apunta a entornos locales, donde también vive la instalación desplegada. Fuente: CA-34; criterio de cierre 1 del plan director.
- **Changelog**: Interno: revisión de seguridad independiente de toda la iniciativa.
- **Estado**: completado
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Supervisión**: est. 0.21h · real —
- **Previsión IA**: 227 k in / 20 k out tok · ⚠️ verificar €
- **Dependencias**: T-98
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `docs/architecture.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat c858fa5...HEAD` → el rango y el recuento de ficheros coinciden con los que cita `review.md`
  - lectura: sección «Revisión de seguridad» de `review.md` con una fila por hallazgo (A/M/B), cero altos abiertos y decisión en cada medio

**Criterios de aceptación**
- [x] Cero hallazgos de severidad alta abiertos; cada hallazgo medio tiene decisión registrada
- [x] La revisión cubre las seis áreas de la superficie y los siete hallazgos de la auditoría en alcance, con `fichero:línea`
- [x] El revisor no es el implementador y su medición de `usage-meter` consta

**Subtareas**
- [x] Despachar la revisión con contexto fresco
- [x] Registrar hallazgos con severidad y evidencia
- [x] Validar la nota de extensibilidad

**Evidencia parcial · 2026-12-15** Astra 6.3 contrastó la nota de T-95 con las interfaces actuales y confirmó las dos precisiones de arquitectura. El dictamen documental favorable consta en review.md. La validación de CA-38(c) por la revisión de CA-34 sigue pendiente.

**Cierre · 2026-12-17** Dos revisores Opus de contexto fresco (S1 y S2), distintos de los implementadores: 0 altos, 0 medios, 6 bajos con `fichero:línea`; CA-38(c) válida con dos precisiones. `usage-meter` no está en el repositorio: la medición por revisor no consta. `review.md` «Revisión de seguridad independiente (T-99)…».

### T-100 — Fixes de la revisión de seguridad, revisados como código nuevo (CA-35)

- **Descripción**: Corregir cada hallazgo para la clase entera, con su prueba en rojo antes. Cada fix pasa por las mismas lentes que una fase y queda anotado en el ledger con su intento. Las 6 h son un supuesto (R-09). Fuente: CA-35; retro de la Iniciativa 3, aprendizaje 1.
- **Changelog**: Correcciones de la revisión de seguridad.
- **Estado**: completado
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-99
- **Tipo**: backend
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `docs/roadmap/2026-11-19-access-control/tasks.md` (los ficheros de cada fix se añaden aquí al conocerse); X (S1): `server/memory_platform/limits.py`, `server/memory_platform/app.py` (fix2: valores globales para la rotación), `server/memory_platform/auth.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_limits_quota.py`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `docs/operations.md`, `docs/configuration.md`, `docs/architecture.md`; Y (S2): `packaging/standalone/first_run.py`, `packaging/standalone/stack.py`, `packaging/standalone/README.md`, `scripts/tests/test_standalone_first_run.py`, `client/lib/files.mjs`, `client/tests/mcp.test.mjs`, `client/README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: cada fix tiene en `review.md` su fila de revisión con lentes completas
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

- **Notas X (S1, 2026-12-16)**: S1-1a `_issue_users` (resolvedor) une caducidad + límites propios o de familia → 403 en `create_user` y `delegate` vacío en `capabilities`. S1-1b `_delegate(family=)`: una clave solo rota su familia (403); sucesora = `limits.strictest_key_limits`. S1-2 `credential_of` = familia (cubo y flujos). S1-3 `QUOTA_SAVE` sin `last_used_at`. RED sin PG: 3 tests `t100` (12 != 2; sin `strictest_key_limits`; `last_used_at` en SQL). Con PG, a la suite: 3 tests `t100` de `QuotaPersistenceTests` y el test reescrito de `test_access_keys` (la hermana de otra familia da 403).
- **Notas Y (S2, 2026-12-16)**: S2-1 `seal` sella también `/state` (root, 0555/0444, sin enlaces); `sealed()` exige los dos; `main` aplica solo `SETTINGS` (5 claves, aviso por las demás); `prepare` con volúmenes sellados sin `installed.json` → SystemExit. RED: 9 tests de `test_standalone_first_run.py` + sonda WSL (`old`: /provider vuelve a 10001 0700; fix: escrituras en /state y /provider denegadas). S2-2: notas en `architecture.md`. S2-3 `keyFileWarnings` lee SDDL con `icacls /save` (SID: WD/AU/BU/AN); RED: 2 tests Windows doctor; real en Windows ES: 4 SID → aviso. Verde: standalone 53 ok/2 skip; cliente 924/929 (5 fallos de concurrencia/CPU, verdes aislados).
- **Notas fix2 (2026-12-16, lentes B/C)**: `strictest_key_limits` completa cada lado con el global (`global_key_limits`; `create_app` → `store.key_limit_defaults`), 0 = menos estricto; `seal`/`seal_state` validan /state antes de sellar y escriben la marca `sealed` al final; `sealed()` exige marca y ficheros root sin escritura; ACL: DACL nula/ilegible avisa, BG, -546, DU, -513. RED: sonda rotate 1000 vs 60; sonda seal WSL `sealed()=True`→False; 2 tests cliente. Mutantes: 43 muertos (N01-05, N07-08, S08, P15, Q01-13, C05/07/08/09/12/15/16, D01-13; P06 en WSL); N06, S10, S11 los matan las pruebas PG. Verde: limits/access subset 217 ok (95 skip PG), standalone 50 ok/3 skip (WSL 19 ok sin skip), mcp.test.mjs 26/26.
- **Notas fix3 X (2026-12-17)**: C1/B-M1 `strictest_key_limits` ya no fija el global del momento: con el límite en las dos claves, el más estricto; en una sola, ese valor solo si es más estricto que el global (si no, la sucesora sigue el global); residual documentado en `operations.md`: un propio estricto no baja con el global. B-M3 y B-m3 (hermana caducada/rotada) con prueba PostgreSQL pendiente de la suite. RED: 18 fallos en `KeyLimitsTests` con la versión anterior.
- **Notas fix3 Y (2026-12-17)**: `306c9cf` C2 `seal` reescribe cada fichero en un inodo nuevo (un fd previo queda desvinculado); `/provider` solo admite `generation.json`; `seal()` cierra las dos carpetas y recomprueba antes de sustituir nada. B-M2 con prueba. `e5b0311` C3/C4/C5: más SID amplios, `key_file_acl_unknown` si falla `icacls`, propietario amplio sin `OW` avisa. RED: 7+1 (paquete) y 4 (cliente).
- **Notas fix4 X (2026-12-17)**: B2 el caso `rotated` de `test_t100_a_sister_with_limits...` rota con gracia 300 y quita los límites de la sucesora (`set_key_limits(None)`): solo la fila antigua con `replaced_by` cierra la familia; mutante `AND replaced_by IS NULL` en `store_auth.py:~273`, a ejecutar en la suite con PostgreSQL (pendiente). B4 caso propio == global (`rate_burst` 60, cuota 9000) → la sucesora sigue al global: RED con el mutante `<=` de `limits.py:475` (rojo, restaurado) y verde sin él.
- **Notas fix4 Y (2026-12-17)**: `34d1429`/`930b527` `_reseal` con tope de 64 KiB por `fstat` y `read(tope+1)`, `fsync` de la carpeta, prueba de restos `*.sealing`; `72f2266` propietario leído con `Get-Acl` (la salida de `icacls /save` no trae `O:`), `key_file_acl_unknown` si no se puede, `OW` con `IO` no restringe, SID `S-1-2-0`, `S-1-5-14`, `RU`. Mutantes muertos: 6 (paquete) y 5 (cliente). Sin comprobar: propietario amplio real (cambiar el dueño exige privilegios).
- **Suite fix4 (2026-12-17)**: `72f2266` 2236 pruebas con PostgreSQL, 0 fallos, 0 omitidas. Mutante B2 (`AND replaced_by IS NULL` en la consulta de familia de `store_auth.py`) contra PostgreSQL en la imagen de prueba: `test_t100_a_sister_with_limits_or_a_revoked_expired_or_rotated_key…` (sister=rotated) en rojo; sin mutante, verde.
- **Notas fix5 (2026-12-17)**: B Menor: el tope de 64 KiB se rechaza ya en `_state_entries` y `_provider_entries`/`_provider_file` con `lstat` (también tras cerrar las carpetas), antes del primer cambio; `_reseal` conserva su lectura acotada. 2 pruebas nuevas (fichero grande en `/state` y en `/provider`, y crecido tras cerrar), rojas con el código anterior, verdes ahora: ningún fichero cambia de inodo ni de contenido. Cliente: `client/README.md` ahora dice lo que hace el código (DACL vacía o ilegible = `key_file_acl_open`; fallo de `icacls` o del propietario = `key_file_acl_unknown`); sin cambio de código.

**Criterios de aceptación**
- [x] Cada fix tiene una prueba que falla sin él y su revisión con lentes completas anotada
- [x] Ningún alto abierto; los medios, corregidos o con decisión
- [x] El campo `Archivos` de esta tarea lista lo tocado

**Subtareas**
- [x] Prueba en rojo por hallazgo
- [x] Corregir la clase entera
- [x] Revisar cada fix como código nuevo

**Cierre · 2026-12-17** Cinco rondas: arreglos de los 6 bajos y fix2 a fix5, cada una revisada con lentes B y C (la del fix5 por el orquestador). Cada fix con prueba en rojo; 0 altos y 0 medios abiertos; residual de límites tras cambiar el global aceptado y documentado. Suite 2236/0/0; mutante de familia en rojo contra PostgreSQL.

### T-101 — Matriz hallazgo → test que falla si se retira su control (CA-36)

- **Descripción**: Para S-01, S-02, S-03, S-07, S-08, S-10 y S-11: al menos un test por hallazgo que falla al retirar su control, comprobado con un mutante. La matriz queda en `review.md`. Fuente: CA-36.
- **Changelog**: Interno: matriz hallazgo → prueba.
- **Estado**: completado
- **Nota**: matriz en `review.md` (7 mutantes rojos y restaurados); 6 pruebas nuevas sin PostgreSQL en `test_review_regressions.py`; 0 parches pendientes.
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-100
- **Tipo**: test
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `server/memory_platform/tests/test_review_regressions.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_review_regressions|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - lectura: matriz de siete filas en `review.md` con test, `fichero:línea` del control y evidencia del mutante

**Criterios de aceptación**
- [x] Siete hallazgos, cada uno con su test y la evidencia del mutante (control retirado → rojo): ver `review.md`, «Matriz hallazgo → prueba (T-101)»; 0 parches pendientes (sin PostgreSQL)
- [x] La matriz cita el test y el `fichero:línea` del control

**Subtareas**
- [x] Mutante por hallazgo
- [x] Escribir la matriz

### T-102 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, portal, `kairos-mcp`, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-101
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

---

**Evidencia local · 2026-12-15** La [CI de #10](https://github.com/daycry/kairos/actions/runs/49577903660) sobre 8ef7db0 registró MEMORY_TEST_RESULT con 2212 pruebas en PostgreSQL 17.12, 0 fallos, 0 errores y 0 omitidas. Mínimo de 2212 en CI, su guarda, README y operaciones. También pasaron cliente (922), MCP (142), portal (119), contratos y scripts (274). La [CI de ac61442](https://github.com/daycry/kairos/actions/runs/49623287300) confirmó 2212 pruebas de PostgreSQL sin errores, fallos ni omisiones, 924 del cliente, 123 del portal, 142 de MCP, 21 de contratos y 274 de scripts. Pendiente la comprobación posterior a T-99 a T-101.

**Estado del criterio · R1 de cierre (G6) · 2026-12-16** El criterio estaba marcado con la comprobación posterior a T-99 a T-101 pendiente: vuelve a `[ ]` hasta esa ejecución. La Verificación, que el archivo de notas dejó cortada, se repone desde `execution-history.md` (bloque `fb97fcd29e71`). El recuento de la suite base de `main` (`6d8590b`) es 2213 pruebas, 0 fallos y 0 omitidas (ejecución del orquestador, 16 de diciembre); el mínimo definitivo lo fija la suite final de la ronda de cierre. **Puertas de fase · R1 de cierre (G6) · 2026-12-16** Puertas de fase no respetadas (cierre conjunto de las fases 14 a 16): Codex cerró las fases 14 a 16 juntas, con una sola ejecución de CI ([#10](https://github.com/daycry/kairos/actions/runs/49577903660)) para T-82, T-91 y T-96 y con tareas de la fase siguiente cerradas antes que la revisión de la anterior. Las revisiones T-83, T-92 y T-97 se cierran en la ronda R1 de `feat/access-control-close`.

## Fase 18 — Cierre del hito C y de la iniciativa: ensayo, versión 0.4.2 y PR

**Estado**: completado · **Hito**: C · **Estimado**: 11.4h (9.5h base) · **Real**: — · **Coste est.**: 570 € · **Tokens est.**: 293 k

**Cierre · 2026-12-17** Suite del servidor 2236/0/0 (PostgreSQL 17.12, `b6832f2`); `kairos-mcp` 142 OK; portal 138/138; cliente en la suite final. Mínimo 2236 en los cuatro sitios (`ci.yml` `KAIROS_MIN_TESTS` y su comentario, `README.md`, `docs/operations.md`, `MIN_FLOOR` de `test_ci_workflow.py`, 48/48); equivalente local: `docker build -f server/memory_platform/Dockerfile --target test`.

### T-103 — Ensayo aislado de cierre: los tres criterios del plan director

- **Descripción**: Etapa `all` de `scripts/rehearse-access-control.py` en un proyecto Compose desechable `kairos-acc-c`, con el portal incluido: (1) una clave revocada deja de funcionar en `/v1`, en los dos `/mcp` y en el portal; (2) diez fallos de login de un cliente no bloquean a otro; (3) la revisión de seguridad no tiene hallazgos altos abiertos (lectura de `review.md`). Fuente: CA-11, CA-13, CA-34; criterios de cierre 1, 2 y 3 del plan director.
- **Changelog**: Interno: ensayo aislado de cierre de la iniciativa.
- **Estado**: completado
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-102
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`, `scripts/measure-request-profile.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `python -m unittest discover -s scripts/tests -p test_rehearse_access_control.py` → `OK`
  - `python scripts/rehearse-access-control.py --project-name kairos-acc-c --embed-stub --stage all` → `revoked_everywhere`, `login_not_blocked_across_clients` y las cuatro marcas de la etapa `b`
  - lectura: `review.md` sin hallazgos de severidad alta abiertos

**Criterios de aceptación**
- [x] Los tres criterios del plan director tienen su evidencia en `Notas`
- [x] La revocación se comprueba también con la sesión del portal del ensayo
- [x] Proyecto retirado al acabar (`docker ps -a --filter name=kairos-acc` vacío); nada `knowledge-graphs-*`

**Subtareas**
- [x] Etapa `all` con el portal
- [x] Ejecutar en primer plano
- [x] Retirar el proyecto

**Evidencia local · 2026-12-15** Etapa all implementada para kairos-acc-c con proveedor simulado. 44 pruebas del arnés correctas en Windows. La prueba exclusiva de POSIX quedó cubierta por las 274 pruebas de scripts de la CI Linux del PR #10. El ensayo completo y la revisión independiente siguen pendientes.

**Ensayo · 2026-12-17** sobre `9224712` (árbol limpio exportado con `git archive`), `--project-name kairos-acc-c --embed-stub --stage all`, exit 0: (1) `revoked_everywhere: true` — tras revocar, `/v1`, `/mcp` interno, `/mcp` web, la API del portal y **la sesión del portal** pasan de 200 a 401 y el flujo de actividad se cierra en 1,98 s; igual con deshabilitar y caducar (`disabled_everywhere`, `expired_everywhere`); (2) `login_not_blocked_across_clients: true` — 10 fallos de 198.51.100.31 → el 11.º 429 (Retry-After 871 s), el cliente 203.0.113.31 entra con 200; etapa b: `limits_isolated` (K1 429, K2 200), `capture_kept_under_429`, `redaction` 7/7, `secrets_dir_rejected`, `secrets_not_stored`, `stream_closed_on_revoke`; `scenario_failures: {}`; (3) revisión de seguridad: T-99 sin altos; fix3 revisado con lentes B y C, sus hallazgos medios en el fix4. `cleanup: complete`; `docker ps -a --filter name=kairos-acc`, volúmenes y redes vacíos; nada `knowledge-graphs-*`. Arnés: 44 OK, 1 omitida (POSIX).

**Cierre · 2026-12-17** Los tres criterios del plan director con evidencia arriba (ensayo del 17 de diciembre): revocación en todas partes incluida la sesión del portal, login no bloqueado entre clientes y `review.md` sin altos abiertos. Ejecutado en primer plano y proyecto retirado.

### T-104 — Versión 0.4.2 de servidor, MCP y cliente y CHANGELOG

- **Descripción**: Subir a 0.4.2 `server/VERSION`, `mcp/VERSION`, `client/package.json` y `VERSION` de `client/lib/config.mjs` (con `COMPATIBLE_VERSIONS`), y cerrar la sección `[0.4.2]` en `CHANGELOG.md` y `CHANGELOG.es.md` con los tres hitos y las notas para la Iniciativa 7. La 0.5.0 sigue reservada. Nada se publica. Fuente: P-10; CA-37.
- **Changelog**: Versión 0.4.2 de servidor, MCP y cliente.
- **Estado**: completado
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-103
- **Tipo**: docs
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `client/package.json`, `client/lib/config.mjs`, `server/memory_platform/tests/test_versions.py`, `mcp/tests/test_health.py`, `CHANGELOG.md`, `CHANGELOG.es.md`, `README.md`, `client/README.md`, `mcp/README.md`, `docs/install.md`, `docs/release-cli.md`, `client/tests/lifecycle.test.mjs`, `docs/code-analysis.md`, `docs/integration.md`, `client/tests/release-check.mjs`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_versions|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`

**Criterios de aceptación**
- [x] Los cuatro sitios dicen 0.4.2 y `test_versions.py` lo exige
- [x] Ambos CHANGELOG cierran `[0.4.2]` con los tres hitos y la nota a la Iniciativa 7
- [x] Sin `npm publish` ni `docker push`

**Subtareas**
- [x] Prueba de versión en rojo
- [x] Subir versiones
- [x] Cerrar la sección de los CHANGELOG

**Evidencia local · 2026-12-15** Los tres componentes y el runtime declaran 0.4.2. Pruebas en local con Node 22, 922/922 del cliente. El control offline release:check pasó dos veces, incluida la documentación definitiva. SHA-256 del paquete temporal final 8f513e3b226a482009e9b3f138dac342e23d4e4a4f41b7455bfab3f92d7b59d2. MCP 142/142 y comprobaciones de versión en el conjunto dirigido 72/72. Sin publicación.

**Publicación hecha por el usuario · R1 de cierre (G1) · 2026-12-16** El usuario publicó la release «Kairos 0.4.2 · Memoria compartida para tus agentes» (Latest del 16 de diciembre, etiqueta `v0.4.2` en `5ae1442`, con el ZIP sin conexión; la etiqueta llega hasta el PR #12). Después fusionó el PR #13 y, con su workflow `publish-images.yml`, publicó las cinco imágenes `ghcr.io/daycry/kairos:0.4.2-*` (corregido en el fix2, C3 de R2: el workflow es solo del #13 y su código no está en la release). CA-37 y esta tarea prohibían publicar a los agentes; ningún agente publicó, pero el criterio «Sin `npm publish` ni `docker push`» ya no describe el estado y vuelve a `[ ]`, declarado. No se deshace nada. Ambos CHANGELOG fechan `[0.4.2]` el 16 de diciembre, mueven allí lo publicado de «Sin publicar» (PR #11 y #12; el #13 sigue en «Sin publicar») y ya no dicen que el paquete y las imágenes sigan sin publicar; `test_versions.py` exige la fecha y la ausencia de esa frase. La tarea vuelve a `en-progreso`: depende de T-103, abierta. Desviación en `review.md`.

**Cierre · 2026-12-17** Ningún agente publicó: ni `npm publish` ni `docker push`. La release v0.4.2 y las imágenes `0.4.2-*` las publicó el usuario (G1). Los arreglos de cierre van en `[Unreleased]` de los dos CHANGELOG (`b6832f2`).

### T-105 — Comprobaciones finales (CA-37), manuales y estado del ledger

- **Descripción**: Migraciones solo aditivas; diff aditivo de `memory-platform.openapi.json` y `kairos-mcp.json` frente a su base, con las mismas herramientas MCP; ninguna prueba contra recursos `knowledge-graphs-*`; nada publicado; suites de servidor, MCP, cliente y portal con 0 fallos y 0 omitidos; manuales al día. Repasar los 43 CA contra sus evidencias; la spec pasa a `implementada`, el plan y el ledger a `completado` y el índice se actualiza. Fuente: CA-37; todos los CA.
- **Changelog**: Los manuales de configuración, operación y arquitectura reflejan el control de acceso y la privacidad de la 0.4.2.
- **Estado**: completado
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-104
- **Tipo**: docs
- **Archivos**: `docs/configuration.md`, `docs/operations.md`, `docs/architecture.md`, `docs/roadmap/README.md`, `docs/roadmap/2026-11-19-access-control/spec.md`, `docs/roadmap/2026-11-19-access-control/evaluation.md`, `docs/roadmap/2026-11-19-access-control/design.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`, `docs/roadmap/2026-11-19-access-control/tasks.md`, `docs/roadmap/2026-11-19-access-control/test-plan.md`, `docs/roadmap/2026-11-09-retrieval-quality/spec.md`, `.github/workflows/publish-images.yml`, `client/tests/artifact.test.mjs`, `client/tests/container-release.mjs`, `client/tests/run.mjs`, `client/tests/suite.mjs`, `docs/README.md`, `docs/contracts/README.md`, `docs/corpus-generated-answers.md`, `docs/extended-workflows.md`, `docs/roadmap/2026-12-15-operational-visibility/analysis.md`, `docs/roadmap/2026-12-15-operational-visibility/tasks.md`, `packaging/standalone/Dockerfile.inference`, `packaging/standalone/EMBEDDINGS.md`, `packaging/standalone/NOTICE.md`, `packaging/standalone/README.md`, `packaging/standalone/bundle.py`, `packaging/standalone/compare.py`, `packaging/standalone/first_run.py`, `packaging/standalone/inference.py`, `packaging/standalone/setup/index.html`, `packaging/standalone/setup/setup.css`, `packaging/standalone/setup/setup.js`, `packaging/standalone/stack.py`, `packaging/standalone/variables.env`, `scripts/tests/test_standalone_package.py`, `server/memory_platform/providers.py`, `server/memory_platform/tests/test_providers.py`, `web/tests/work-board.test.mjs`, `packaging/standalone/requirements-inference.txt`, `scripts/tests/test_standalone_first_run.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `python3 "$SHAREDKIT/ledger-lint.py" docs/roadmap/2026-11-19-access-control/tasks.md` → exit 0
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `cd client && npm test` → `fail 0`
  - `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Los 43 CA tienen evidencia en `Notas` de su tarea; los verificados solo en local lo dicen
- [x] `docs/configuration.md`, `docs/operations.md`, `docs/architecture.md` y los CHANGELOG reflejan lo implementado
- [x] La spec pasa a `implementada` y el índice del roadmap refleja el cierre

**Subtareas**
- [x] Repasar los 43 CA
- [x] Actualizar manuales, spec e índice
- [x] Ejecutar las comprobaciones finales

**Evidencia local · 2026-12-15** Repaso de los 43 criterios en review.md, con referencias a cada tarea. Los manuales y ambos CHANGELOG reflejan la versión local. Faltan la revisión independiente, la validación del ensayo final y el cierre de la spec. Restaurados los campos Archivos originales de T-01 a T-32 desde execution-history.md para el cotejo de alcance. La actualización de retrieval-quality ya formaba parte de 6a0706f. Comparación de c858fa5 a ac61442 sin pérdidas en las 58 operaciones OpenAPI originales, con 9 nuevas y las mismas 34 herramientas MCP. Los 24 recorridos de Chromium pasaron al repetir E2E-04 con la nueva expectativa de inventario.

**Alcance · R1 de cierre (G2) · 2026-12-16** Trabajo fusionado por el usuario fuera del plan (PR #11–#13); revisado en R1 de cierre. Los 28 ficheros que `scope-check` daba fuera de alcance (bases `e9331e5` y `c858fa5`) se añaden a `Archivos`. Lo del PR #11 (búsqueda de tareas, filtros de operaciones y fallos de la cola: `web/tests/work-board.test.mjs`, `client/tests/{artifact.test,container-release,run,suite}.mjs` y los dos ficheros de su carpeta) tiene su propio ledger, [`2026-12-15-operational-visibility`](../2026-12-15-operational-visibility/tasks.md), al que se remite. Lo de #12 y #13 (paquete sin conexión, Portainer, imágenes de GHCR, quickstart, prefijos E5 en `providers.py` y el alta de `admin` en `first_run.py`) no tiene ledger: queda registrado aquí. Las correcciones de seguridad C1 a C5 y las pruebas B5 de la ronda R1 tocan esos mismos ficheros y añaden `requirements-inference.txt` y `test_standalone_first_run.py`.

**Cierre · 2026-12-17** Comprobaciones finales sobre `b6832f2`/`4562677`: servidor 2236/0/0 con PostgreSQL 17.12 (incluye `test_contract_additive`, `test_versions` y migraciones aditivas); `kairos-mcp` 142 OK; cliente `npm test` 934/934, 0 omitidas; portal 138/138 (paso en caché: `web/` sin cambios desde la última ejecución verde); `export-contracts.py` sin diferencias en `kairos-mcp.json` (las dos copias), `mcp-write-tools.json` y OpenAPI; `scope-check --base origin/main` exit 0, 0 fuera de alcance; `ledger-lint` 0 incoherencias; `roadmap-sync` 0 desfases. Ninguna prueba contra recursos `knowledge-graphs-*`; ningún agente publicó. Los 43 CA con evidencia en `review.md` (índice de evidencias, CA-34 a CA-36 ya cerrados por T-99 a T-101). Spec `implementada` e índice del roadmap actualizado.

### T-106 — Pull request del hito C (solo con OK del usuario)

- **Descripción**: Abrir el PR del hito C desde `codex/access-control-c`, solo con el OK expreso del usuario; la tarea no se cierra hasta que el PR exista. Sin merges ni publicación. Fuente: evaluación (un PR por hito).
- **Changelog**: Interno: PR del hito C.
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-105
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-11-19-access-control/tasks.md`
- **Cubre (tests)**: —
- **Verificación**: `gh pr view --json number,state,headRefName` → PR abierto desde `codex/access-control-c` (`state: OPEN`)

**Criterios de aceptación**
- [x] OK expreso del usuario anotado en `Notas`
- [x] El PR enlaza el ledger y lista el criterio de cierre 1 del plan director y el ensayo de cierre con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [x] Pedir el OK y abrir el PR
- [x] Anotar el número en `Notas`

**Evidencia local · 2026-12-15** El usuario autorizó ambos PR el 15 de diciembre. Abierto el [PR #10](https://github.com/daycry/kairos/pull/10) para revisión de codex/access-control-c sobre codex/access-control-b para separar su diff del #9. Sigue pendiente incorporar la evidencia del ensayo T-103 antes de cerrar esta tarea.

**Fusión adelantada · R1 de cierre (G3) · 2026-12-16** El PR #10 ya no está en revisión: el usuario lo fusionó en `main` el 16 de diciembre a las 09:16 (`eda79b4`), tres minutos después del #9, con T-83, T-92, T-97, T-98 y T-99 a T-103 abiertas. Después fusionó #11 a #13 y publicó la release v0.4.2 (G1, ver T-104 y T-105). Las revisiones pendientes se cierran en `feat/access-control-close`; el criterio del PR sigue abierto hasta que el ensayo de T-103 tenga su evidencia.

**Cierre · 2026-12-17** PR de cierre [daycry/kairos#14](https://github.com/daycry/kairos/pull/14) desde `feat/access-control-close`: enlaza el ledger y `review.md`, lista el criterio de cierre 1 del plan director (revocación en todas partes) y el ensayo `kairos-acc-c` con su evidencia. CI: 12 de 12 checks en verde (un job `client` falló por el oráculo de CPU del runner en `capture.test.mjs`, ajeno al cambio, y pasó al relanzarlo). OK expreso del usuario para fusionar («Sí, fusiónala»). Fusionada en `main` con `a86e61e`.

## Historial archivado

- 2026-12-11 · «Índice del historial archivado de las fases 1 a 8 (31 entradas)» → [execution-history.md](execution-history.md) · SHA-256 `8493ddd31434d8332f2a802f15e2c6b26d09d78fe31a92afa770c8a690d216da`
- 2026-12-10 · «Revisión de dos lentes — intento 1: fase 9 (T-53) — 5 Important: username del login fallido en claro, clave-token en JSON de `content`, detección de claves sin prueba y redacción de claves en logs sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `4a79cc6c876beb09c9ef07ae8088e586e0a242d1f7e418da4530fce4bc2a3a64`
- 2026-12-10 · «Revisión de dos lentes — intento 2: fase 9 (fix1, T-53) — 3 Important: secretos no-token como clave de texto JSON en el servidor, umbral de longitud de claves sin prueba y reutilización del escaneo de claves sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `da1cee04d4d29fc1c790fd584da776036f93521940ed6d1d2741a1a429110d39`
- 2026-12-10 · «Revisión de dos lentes — intento 3: fase 9 (fix2, T-53) — 3 Important: miembro JSON duplicado con marcador que salta las reglas, reescaneo de tokens en claves sin prueba y cambios visibles sin declarar» → [execution-history.md](execution-history.md) · SHA-256 `c89383b6bd6e17cb5fcac623f9ecd94f3fa00dfb4dc3961b2abeee475408ca30`
- 2026-12-11 · «Revisión de dos lentes — intento 4: fase 9 (fix3, ciclo 2, T-53) — 5 Important: JSON válido que Python no decodifica, bloque privado entre cadenas sin declarar, coste de duplicados sin oráculo, recorrido de duplicados y defensas del analizador del cliente sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `a83f9b9631735e8db965b2331070f1b0381d531ee0b694255861eb342e8b8e45`
- 2026-12-11 · «Revisión de dos lentes — intento 5: fase 9 (fix4, ciclo 2, T-53) — 5 Important: coste del texto estable fuera del presupuesto, fuga de listas y objetos tras nombre de secreto (texto y logs), recorrido de duplicados, escape y respaldo del texto estable sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `0daa929834bf4ac66de6f0406bedaea74cf2e84be1b4f048b2fa1b9f90adefc3`
- 2026-12-11 · «Revisión de dos lentes — intento 6: fase 9 (fix5, ciclo 2, T-53) — 7 Important: comillas del escáner de contenedores (apóstrofo de prosa, `\"` en JSON escapado) con fugas y pérdida de texto, profundidad y emparejado de comillas sin prueba, YAML de bloque, linealidad sin oráculo» → [execution-history.md](execution-history.md) · SHA-256 `a7ab8c6ad02ef4bb2c834ffa5a848765d43cf0d6ba65e3ceac80f98bb5d5a96e`
- 2026-12-11 · «Revisión de dos lentes — intento 7: fase 9 (fix6, ciclo 2, T-53) — 1 Critical y 6 Important: secuencias YAML de varias líneas en claro, comillas con prefijo o en llamadas, cuadrático en la detección YAML, mutantes del escáner sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `dcafb19cb2d07b6437b2f01664cfefbb182b0f44d083512b543965f3155d8117`
- 2026-12-11 · «Revisión de dos lentes — intento 8: fase 9 (fix7, ciclo 2, T-53) — 1 Critical y 7 Important: campo de log con elementos entre comillas en claro, viñetas tras un nombre a mitad de línea, cierre de campo n^1,5, mutantes y cachés sin prueba» y revisión corta C+D (fase 9 cerrada; resumen en [review.md](review.md)) → [execution-history.md](execution-history.md) · SHA-256 `7f5f733cfa4f9abc9b15f6abee1db022f0de54b99efcffc68b524cf569b6bc8e`
- 2026-12-11 · «Revisión de dos lentes — intento 1: fase 10 (T-60) — 5 Important: cuerpos MCP malformados sin cobrar, rotación que pierde límites y cuota, topes y purga del limitador y separación de DC-3 sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `a207c146f2c8ed903aa20e208a9b4896b9ddfc595a571901f633033f00027d62`
- 2026-12-11 · «Revisión de dos lentes — intento 2: fase 10 (fix1, T-60) — 1 Important: índice de recarga del limitador sin prueba de su invariante» y revisión corta B+C+D (fase 10 cerrada; resumen en [review.md](review.md)) → [execution-history.md](execution-history.md) · SHA-256 `d9430584497faf2c81f6b09494993f2f5a924a7d06c38a78e6a7c432c4467f35`
- 2026-12-12 · «Revisión de dos lentes — intento 1: fase 11 (T-66) — 2026-12-11» y revisión corta B+C (fase 11 cerrada; resumen en [review.md](review.md)) → [execution-history.md](execution-history.md) · SHA-256 `b8c94883fe94eedf1dd76ca15f6c37aa0eef45ab23666ec6afc98a788926132a`
- 2026-12-14 · «Fases 1 a 6 del hito A» (texto completo de las tareas T-01 a T-32; quedan en el ledger estado, tiempos, criterios y subtareas) → [execution-history.md](execution-history.md) · SHA-256 `58a85bfdc887e44bed3c5835fddac46825c10f1819b06b73aec062ed57a0b36b`
- 2026-12-14 · «Revisión de dos lentes — intento 1: fase 13 (T-77) — 2026-12-14» y revisión corta B+C (fase 13 cerrada; resumen en [review.md](review.md)) → [execution-history.md](execution-history.md) · SHA-256 `421d06c1190678f6ccc1fe159b90258038c8d30c784f72cb03b7a6c730e0bee1`

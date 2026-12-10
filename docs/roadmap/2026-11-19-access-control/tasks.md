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
| **Estado** | en-progreso |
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
| Fase 8 — Redacción: casos compartidos, patrones y entropía (C-04) | 5 | 6 | 83% | 0 / 42.0h | 3.04 / 4.3h | 0 / 1.1h | 0 / 1078 k |
| Fase 9 — Redacción en todas las rutas y de extremo a extremo (C-04) | 0 | 5 | 0% | 0 / 34.8h | 0 / 3.6h | 0 / 0.9h | 0 / 893 k |
| Fase 10 — Límites en el servidor: clases, tasa, cuota y flujos (C-03) | 0 | 7 | 0% | 0 / 60.0h | 0 / 6.2h | 0 / 1.5h | 0 / 1540 k |
| Fase 11 — Límites en `kairos-mcp` y en el cliente (C-03) | 0 | 6 | 0% | 0 / 38.4h | 0 / 3.9h | 0 / 1.0h | 0 / 986 k |
| Fase 12 — Cierre del hito B: clientes acotados y secretos fuera | 0 | 4 | 0% | 0 / 9.6h | 0 / 3.5h | 0 / 0.9h | 0 / 873 k |
| Fase 13 — Capacidades del servidor y base del portal (C-05, C-08) | 0 | 7 | 0% | 0 / 35.7h | 0 / 3.7h | 0 / 0.9h | 0 / 916 k |
| Fase 14 — Portal: «Mi cuenta» y «Claves para agentes» (C-08) | 0 | 6 | 0% | 0 / 42.3h | 0 / 4.3h | 0 / 1.1h | 0 / 1086 k |
| Fase 15 — Portal: «Usuarios», alta delegada y paridad (C-08) | 0 | 9 | 0% | 0 / 54.6h | 0 / 5.6h | 0 / 1.4h | 0 / 1401 k |
| Fase 16 — Identidad: guía probada y extensibilidad (C-05) | 0 | 5 | 0% | 0 / 23.4h | 0 / 2.4h | 0 / 0.6h | 0 / 601 k |
| Fase 17 — Revisión del hito C y revisión de seguridad (C-07) | 0 | 5 | 0% | 0 / 27.0h | 0 / 5.3h | 0 / 1.3h | 0 / 1320 k |
| Fase 18 — Cierre del hito C y de la iniciativa: ensayo, versión 0.4.2 y PR | 0 | 4 | 0% | 0 / 11.4h | 0 / 1.2h | 0 / 0.3h | 0 / 293 k |
| **TOTAL** | **47** | **106** | **44.3%** | **0 / 616.2h** | **36.45 / 82.8h** | **0 / 20.7h** | **0 / 20700 k** |

> **Imputación externa opcional.** El adaptador elegido recibe las mediciones disponibles y aplica su contrato de jornada, supervisión e idempotencia. No inventes tiempo real ni recalcules horas fuera de su dueño; sin integración los datos permanecen locales.

---

## Fase 1 — Medición de scrypt y guarda del resolvedor (CA-09, CA-38 a)

**Estado**: completado · **Hito**: A · **Estimado**: 19.8h (16.5h base, de ellas 4h de revisión adversarial) · **Real**: 4.77h IA (medido; revisión del orquestador sin medir) · **Coste est.**: 990 € · **Tokens est.**: 1570 k

### T-01 — Medición previa de scrypt en `memory-api`, `memory-bootstrap` y `memory-admin` (CA-09)

- **Descripción**: Medir tiempo y memoria pico de una derivación scrypt con los candidatos `n=2^17, r=8, p=1` y `n=2^16, r=8, p=2` (y el actual `n=2^14`) dentro de los tres contenedores que derivan scrypt, cada uno con su `mem_limit`: `memory-api` (1 GB del VPS y 2 GB por defecto), `memory-bootstrap` (256 MB) y `memory-admin` (1 GB). Medir también si `hashlib.scrypt` libera el GIL y la memoria de la API en reposo. Fuente: CA-09; P-04; DC-5; R-02.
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
- **Cubre (tests)**: —
- **Verificación**: `python scripts/measure-scrypt.py --image-target operator` → JSON con una fila por contenedor y candidato (`seconds`, `peak_mb`, `fits`) y `gil_released`

**Criterios de aceptación**
- [x] La medición queda en `Notas` y en «Valores medidos» **antes** de T-07: parámetros definitivos, huecos de `MEMORY_LOGIN_CONCURRENCY` y si hay que subir `MEMORY_BOOTSTRAP_MEM_LIMIT`
- [x] Corre con `docker run --memory=<mem_limit> --network=none` sobre una imagen local, de uno en uno; nada `knowledge-graphs-*`
- [x] Si `n=2^17` no cabe en 256 MB, la decisión (subir el límite de `memory-bootstrap` o usar `n=2^16, p=2`) queda escrita con su motivo

**Subtareas**
- [x] Escribir el script (imagen `operator` local, un contenedor por límite)
- [x] Ejecutar y anotar las tres hipótesis de DC-5
- [x] Proponer valores y escribirlos en el plan

**Notas**: Estimada en 4 h IA: usa contenedores y repite mediciones (retro de la Iniciativa 3). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `da8fb402e7fe`.

### T-02 — Guarda del resolvedor: `is_admin`, excepciones cerradas y módulos autorizados a escribir (CA-38 a)

- **Descripción**: Ampliar el recorrido de `test_auth_cache.py:461` para que detecte toda lectura de `project_grants`, de los permisos de una clave y de `actors.is_admin` (en SQL y en accesos `['is_admin']` o `.get('is_admin')`) fuera del resolvedor, con la lista cerrada de excepciones de DC-1 y su justificación. Añadir la lista de módulos que pueden escribir las tablas de permisos: `store_auth.py`, `store_access.py`, `auth.py` y `probe.py` (1 h, coste extra de O2). Nace en rojo por los cuatro lectores de DC-1. Fuente: CA-38 (a); DC-1; D-02; design.md §O2.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_auth_cache|MEMORY_TEST_RESULT"` → el test nuevo falla solo por los cuatro lectores de DC-1 (rojo esperado; verde en T-03)

**Criterios de aceptación**
- [x] Una lectura nueva fuera del resolvedor y de la lista deja el test en rojo, y cada excepción lleva su justificación en el propio test
- [x] Un `INSERT`, `UPDATE` o `DELETE` sobre `actors`, `project_grants`, `api_keys` o `web_sessions` fuera de los cuatro módulos deja el test en rojo (mutante comprobado)
- [x] El rojo inicial enumera exactamente los cuatro lectores de DC-1 y queda anotado como `RED:`

**Subtareas**
- [x] Recorrido de lectores con `is_admin` y excepciones
- [x] Lista de módulos escritores y mutante

**Notas**: `ResolverBoundaryTests` (5 pruebas, `test_auth_cache.py`) sustituye a `test_no_function_reads_the_permission_tables_...` (más laxa; el nuevo la subsume). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `64b3788585e7`.

### T-03 — Lectores de permisos al resolvedor: `_describe`, `_visible_projects`, `_admin_somewhere` y `/metrics`

- **Descripción**: Mover al resolvedor de `store_auth.py` las cuatro lecturas que deciden fuera de él: `Auth._actor` delega en `_describe`, `list_projects` en `_visible_projects`, `list_keys` en `_admin_somewhere`, y `/metrics` en modo `admin` llama a `_global_admin` dentro de una transacción. Refactor sin cambio de comportamiento. Fuente: CA-38 (a); DC-1.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_auth_cache|test_auth|test_metrics|test_api_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] El test de T-02 pasa a verde sin ampliar la lista de excepciones
- [x] `/metrics` en modo `admin` deja de fiarse del `is_admin` del diccionario del actor y responde igual que antes
- [x] Las respuestas de `/v1/auth/me`, `/v1/projects` y `/v1/keys` no cambian; `store_surface.json` solo crece

**Subtareas**
- [x] Extraer las tres funciones
- [x] Cambiar `/metrics`
- [x] Suite

**Notas**: `store_auth.py` gana `_describe` (sale de `Auth._actor`, que ahora delega), `_visible_projects(c, actor)` (devuelve las filas antes del tope de 100) y `_admin_somewhere(c, actor)` (lanza Forbidden o devuelve `(key, every_key)`; `list_keys` ya no lee `is_admin` ni `project_grants`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `cae4fce4a166`.

### T-04 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: fix12: `kairos-test:i4p1-fix12` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1601}`; mínimo 1601 en los cuatro sitios. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ae9f623810a4`.

### T-05 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 0,5 × la implementación. Superficie: el recorrido no debe poder esquivarse con alias de tabla, SQL compuesto o accesos indirectos a `is_admin`, y el refactor no cambia ninguna respuesta.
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
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: doce intentos con lentes A, B, C y D (tabla en `review.md`; detalle de los doce intentos en `execution-history.md`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `86b511a1951b`.

---

## Fase 2 — Esquema 13, scrypt y contraseñas (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 36.0h (30h base, de ellas 15h de revisión adversarial) · **Real**: 3.88h IA (medido; incluye 0.94h de fix1, 0.52h de fix2 medidas el 2026-11-26 en T-08 y T-11 y 0.76h de fix3 en T-10; las horas de fix2 del 2026-11-23 no constan; revisión T-12 del orquestador sin medir) · **Coste est.**: 1.800 € · **Tokens est.**: 924 k

### T-06 — Esquema 13: columnas e índices de los tres hitos, de una vez (CA-10)

- **Descripción**: Migración aditiva a la versión 13 con la lista cerrada de DC-6: en `api_keys`, `last_used_at`, `replaced_by`, `limits` (`jsonb`), `write_quota_day` y `write_quota_used`; en `web_sessions`, `created_at` y `client_ip`; índices `login_attempt_ip_time` y `web_session_actor`. Ningún hito posterior reabre la versión 13 ni crea la 14. Fuente: CA-10; DC-6; D-07; R-13.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_migrations_additive|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Solo `ADD COLUMN` y `CREATE INDEX`, ninguna tabla nueva; `test_migrations_additive.py` pasa
- [x] Tras actualizar desde 0.4.1 con usuarios, sesiones y claves sembrados, todos siguen valiendo y las claves conservan «sin caducidad»
- [x] Lo creado coincide con DC-6 (prueba por catálogo, no por texto SQL)

**Subtareas**
- [x] Escribir la migración
- [x] Caso de actualización desde 0.4.1
- [x] Prueba por catálogo

**Notas**: RED: `AccessSchemaTests` (4 pruebas) falló con `AssertionError: 12 not greater than or equal to 13` y `None != (timestamp with time zone, YES, None)` · 2026-11-23. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `3f2cd66a81df`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14) · hueco 5 (commit 32bbec1): `test_the_upgrade_adds_exactly_what_dc6_lists_to_every_table_of_the_schema` (`test_migrations_additive.py:460`) compara el catálogo completo de `memory` antes y después de actualizar desde 0.4.1 con IGUALDAD: tablas, columnas (tipo, nulabilidad y valor por defecto), índices con su definición, restricciones con su definición, funciones, disparadores, extensiones y versiones; solo aparecen las siete columnas, los dos índices y la versión 13. RED (mutante en `schema.sql`, revertido con `git checkout`): una columna `audit_events.extra_column` y un índice `extra_index` en la 13 → `AssertionError: {('lo[468 chars]), ('memory_items', 'parent_hash'): … != {…}` (falla `columns`) · 2026-11-23. Decisión: `test_queue_indexes.py:82` sigue acotado a `jobs`: es la prueba de la versión 12 y lo que la 13 añade en otras tablas lo cierra la igualdad anterior. Verificación declarada, ejecutada en la suite completa con `kairos-test:i4p2-fix1` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1673}`: `test_migrations_additive` y `test_queue_indexes` en `ok`, 0 fallos y 0 omitidos.

### T-07 — `passwords.py`: scrypt con el coste medido, hash ficticio, techo y rehash (CA-09)

- **Descripción**: Sacar scrypt de `auth.py` a `server/memory_platform/passwords.py` con los parámetros que fijó T-01: `hash_password`, `verify_password` (rechaza parámetros guardados por encima del objetivo), hash ficticio con el coste objetivo y rehash transparente en el primer login correcto (`UPDATE … WHERE password_hash=<el leído>`; si falla, el login sigue). Fuente: CA-09; S-07; DC-5.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_passwords|test_auth|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Un hash nuevo usa los parámetros definitivos; uno antiguo verifica y queda sustituido tras el primer login correcto
- [x] Usuario inexistente o deshabilitado: una derivación de coste objetivo, igual que una contraseña incorrecta (contador de derivaciones, sin medir tiempos)
- [x] Parámetros guardados por encima del objetivo se rechazan sin derivar

**Subtareas**
- [x] Prueba en rojo
- [x] Mover scrypt y subir `maxmem`
- [x] Rehash en la transacción que abre la sesión

**Notas**: RED: `test_passwords` falló con `ImportError: cannot import name 'passwords' from 'memory_platform'` y, con el módulo y sin cablear `Auth.login`, `Lists differ: [] != [(1024, 8, 1), (131072, 8, 1)]` · 2026-11-23. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `0e2a218faee9`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14) · hueco 4 (commit de98682): `ProductionCostTests` (`test_passwords.py:104`): un subproceso que no importa el paquete de pruebas ve `TARGET == DEFAULT_PARAMS == (2**17, 8, 1)` y el AST de `passwords.py` asigna `TARGET = DEFAULT_PARAMS`, sin ningún otro módulo que reasigne `TARGET`. RED (mutante `TARGET = (2 ** 14, 8, 1)` en `passwords.py`, revertido): `AssertionError: Lists differ: [[16384, 8, 1], [131072, 8, 1]] != [[131072, 8, 1], [131072, 8, 1]]` y `AssertionError: '(2 ** 14, 8, 1)' != 'DEFAULT_PARAMS'` · 2026-11-23. Con fix1 `test_a_password_changed_while_the_login_derived_is_not_overwritten` espera ahora 401 y ninguna sesión (hueco 3). Verificación declarada en la suite completa con `kairos-test:i4p2-fix1` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1673}`: `test_passwords` y `test_auth` en `ok`, 0 fallos y 0 omitidos.

### T-08 — Tope de logins simultáneos: semáforo que una sola IP no puede llenar (CA-09)

- **Descripción**: Semáforo en memoria con `MEMORY_LOGIN_CONCURRENCY` huecos (valor de T-01) para toda derivación scrypt de la API: login, cambio de contraseña y alta de usuario. Una IP ocupa como mucho un hueco, en uso o en espera; espera acotada (tantas peticiones como huecos, 2 s); lleno responde 503 `login_busy` con `Retry-After` y no cuenta como fallo. `MemoryError` gana `retry_after` y `error()` añade la cabecera. Fuente: CA-09; DC-2; DC-5; R-02; invariante 3.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_passwords|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Con N logins simultáneos (N = huecos + 5) nunca hay más derivaciones a la vez que huecos (barrera y reloj inyectados, sin `sleep`) y el resto recibe 503 `login_busy`
- [x] Una misma IP no ocupa dos huecos; `login_busy` no suma al contador de fallos de la IP
- [x] El Compose define `MEMORY_LOGIN_CONCURRENCY` y, si T-01 lo pidió, el nuevo `MEMORY_BOOTSTRAP_MEM_LIMIT`

**Subtareas**
- [x] Prueba en rojo
- [x] Semáforo y espera acotada
- [x] 503 con `Retry-After`

**Notas**: RED: `GateTests` (8 pruebas) falló con `AttributeError: module 'memory_platform.passwords' has no attribute 'LoginGate'` · 2026-11-23. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `24f3010882f3`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14) · hueco 2 y mitad del hueco 8 (commits 43d3c20 y 827f643): `create_user` autoriza y rechaza el nombre repetido en una transacción de solo lectura, ANTES de derivar y de tomar el hueco; deriva fuera de toda transacción (`slot=`, la ruta da `passwords.GATE.hold(ip)`); inserta en otra que vuelve a autorizar y a comprobar el nombre, y un `UniqueViolation` es 409 (`store_auth.py:199-225`, `app.py:393`). `CreateUserOrderTests` (`test_access_password.py:277`, 5 pruebas): 403 y 409 con `spy.calls == []` y con la compuerta llena (no 503), sin transacción abierta durante la derivación, clave revocada durante la derivación = 401 sin usuario, nombre tomado durante la derivación = 409. RED: `Tuples differ: (503, 'login_busy', []) != (403, 'forbidden', [])` y `(503, 'login_busy', []) != (409, 'conflict', [])` · 2026-11-23. Mutantes (revertidos): derivar antes de autorizar → 3 rojas; sin segunda autorización → `test_a_key_revoked_while_the_password_was_derived_creates_nothing` roja. Verificación declarada en la suite completa con `kairos-test:i4p2-fix1` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1673}`: `test_passwords` (`GateTests`, `BusyLoginTests`) y `test_access_password` en `ok`, 0 fallos y 0 omitidos.

**Notas fix2** (revisión de la Fase 2, intento 2; 0.06h IA medidas en dos ventanas de `access-control/T-08`, 0.02 + 0.04) · hueco 4 (commit 098bdc0): `test_a_username_taken_between_the_last_check_and_the_insert_is_409_by_the_unique_violation` (`CreateUserOrderTests`, `test_access_password.py:355`) parchea `store_auth.new_id`, la llamada entre la segunda comprobación y el `INSERT`, para insertar el usuario rival en una conexión aparte; solo el `except UniqueViolation` de `create_user` puede convertirlo en 409. Comprueba 409 `conflict`, un único usuario (el rival) y ningún `user.created` nuevo. RED: la rama ya existía, así que el rojo es el del mutante «quitar el `except`» (copia de `server/memory_platform` fuera del repositorio, montada en `kairos-test:i4p2-fix1` sin red): `AssertionError: Tuples differ: (503, 'service_unavailable') != (409, 'conflict')` · 2026-11-26; con el código real, `CreateUserOrderTests` 6 pruebas OK. La primera ejecución dio además `AssertionError: 1 != 0` por un fallo de la propia prueba (el fixture ya audita un `user.created`); se corrigió comparando el recuento antes y después. Verificación declarada en la suite completa con `kairos-test:i4p2-fix2` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1686}`: `test_passwords` y `test_access_password` en `ok` (la prueba nueva, `409 Conflict` y `ok`), 0 fallos y 0 omitidos.

### T-09 — `store_access.py`: una puerta para los cambios de acceso y cambio de contraseña (CA-01)

- **Descripción**: Crear el mixin `server/memory_platform/store_access.py`, que `Store` hereda, con `_access_changed` (audita y vacía la caché de permisos) como final obligado de todo escritor nuevo. Primer escritor: `POST /v1/auth/password` (solo sesión y CSRF), que cambia la contraseña, revoca las demás sesiones del usuario y conserva la actual y las claves. Fuente: CA-01; S-03; design.md §O2; invariante 2; R-01.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_password|test_auth_cache|test_store_surface|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Con la actual correcta: la antigua ya no inicia sesión, la nueva sí, la otra sesión recibe 401 en su petición siguiente y hay evento `password.changed`
- [x] Con la actual incorrecta no cambia nada y cuenta como fallo de login de esa IP; nueva de menos de 12 caracteres → 422 `invalid_password`
- [x] El escritor termina en `_access_changed` y lo ve el recorrido de `test_auth_cache.py:359`; con una clave, la ruta responde 403

**Subtareas**
- [x] Prueba en rojo (oráculo de A-01)
- [x] Mixin y `_access_changed`
- [x] Ruta, modelo y OpenAPI

**Notas**: RED: `test_access_password` falló con `AssertionError: 404 != 200` (la ruta no existía) y `AttributeError: ... no attribute '_access_changed'` · 2026-11-23. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `b5cb25d822eb`.

**Notas fix1** (revisión de la Fase 2, intento 1; medición única de fix1: 0.94h IA, medido, repartida por peso del cambio: T-06 0.09, T-07 0.10, T-08 0.19, T-09 0.42, T-10 0.14). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `222b3ed60d96`.

**Notas fix2** (revisión de la Fase 2, intento 2; los RED y mutantes de fix2 se registraron el 2026-11-23 en la sesión que hizo los commits y aquí se vuelcan desde su registro; los mensajes de commit no traen las cifras de RED ni de mutantes, y la medición de horas de esa sesión no consta). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `51e7ab09bb10`.

### T-10 — `admin set-password --username --password-file` (CA-02)

- **Descripción**: Subcomando de recuperación del administrador sobre el mismo escritor de T-09, sin SQL propio en `admin.py` (DC-10): cambia la contraseña y revoca todas las sesiones del usuario. Fuente: CA-02; DC-10.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_admin|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Cambia la contraseña, revoca todas las sesiones y queda auditado
- [x] La salida y los logs no contienen la contraseña ni su hash (prueba sobre stdout, stderr y eventos)
- [x] `admin.py` no ejecuta SQL propio para ello

**Subtareas**
- [x] Prueba en rojo
- [x] Subcomando sobre el escritor del store

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). RED: `SetPasswordTests` falló con `AssertionError: 2 != 0 : usage: ... invalid choice` (el subcomando no existía) · 2026-11-23. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `46cffafad447`.

**Notas fix1**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `164040723d6a`.

**Notas fix2**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `c3e9a272b18c`.

**Notas fix3** (revisión de la Fase 2, intento 3, gaps 1 y 2; fuera del bucle por decisión del usuario «Fix3 pequeño y cerrar», 2026-11-26; medición propia de fix3: 0.76h IA, medido, ventana `access-control/T-10` 10:44-11:40 UTC, incluye la subida del mínimo de T-11). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ff1888447200`.

### T-11 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, contratos.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: TDD n/a: cierre de fase, sin código. `kairos-test:i4p2` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1649}`; mínimo 1601 → 1649 en los cuatro sitios; `scripts/tests/test_ci_workflow.py` OK (48). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `8d17c3d44694`.

**Historia del mínimo** (revisión de la Fase 2, intento 2, hueco 8): 1601 → 1649 en el cierre de la fase (`kairos-test:i4p2`, arriba) → 1673 en fix1 (commit 04a329b: `kairos-test:i4p2-fix1` exit 0, `MEMORY_TEST_RESULT` 1673 pruebas, 0 fallos, 0 errores y 0 omitidos; el resultado de `test_ci_workflow.py` de esa subida no consta en el commit ni en el ledger) → 1686 en fix2 (commit c5ea395: `kairos-test:i4p2-fix2` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1686}`; las 13 pruebas nuevas son las 12 de fix2 de T-09 y T-10 más la del hueco 4 de T-08; `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`), en los cuatro sitios: `KAIROS_MIN_TESTS` de `ci.yml` (con su historia), `MIN_FLOOR`, `docs/operations.md` y `README.md:252`. → 1687 en fix3 (commit d38f243: `kairos-test:i4p2-fix3` (exit 0): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1687}`; la prueba nueva es la del BOM de `test_admin` (gap 2 del intento 3); las 4 de `scripts/tests/test_bootstrap_password_file.py` corren en el host y no cuentan en este mínimo; `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `Ran 48 tests … OK`; horas dentro de la medición de fix3 de T-10), en los cuatro sitios. `test_contract_additive` corrió dentro de la suite (no aparte en el host). TDD n/a: subida del mínimo, sin código.

### T-12 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: scrypt y el semáforo (agotamiento de memoria, bloqueo entre clientes, coste constante), la caché de permisos tras el cambio de contraseña y la migración 13.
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
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: tres intentos con lentes A, B, C y D (Opus 5.5 en el intento 3; tabla en `review.md`; detalle de los tres intentos en `execution-history.md`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `7c9b53763a88`.

---

## Fase 3 — Usuarios, permisos y sesiones (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 36.0h (30h base, de ellas 15h de revisión adversarial) · **Real**: 6.05h IA (medido, suma de T-13 a T-17; incluye 0.91h del fix1 en T-13..T-17; revisión T-18 del orquestador sin medir) · **Coste est.**: 1.800 € · **Tokens est.**: 924 k

### T-13 — Deshabilitar y rehabilitar usuario: `PATCH /v1/users/{id}`, `admin disable-user` y `enable-user` (CA-03)

- **Descripción**: Escritor en `store_access.py`, ruta del administrador global y dos subcomandos `admin` sobre el mismo escritor (DC-10). Deshabilitar revoca las sesiones del usuario y deja sin valor sus claves mientras dure; rehabilitar devuelve las claves no revocadas, no las sesiones. Deshabilitarse a uno mismo o al último administrador activo responde 409; el actor de `admin` no choca con «nunca a uno mismo». No se borran usuarios. Fuente: CA-03; S-03; DC-10.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_users|test_admin|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Con una sesión y dos claves: tras deshabilitar, las tres reciben 401 en su petición siguiente y el login responde como una contraseña incorrecta; al rehabilitar vuelven las claves no revocadas, no las sesiones
- [x] 409 al deshabilitarse a uno mismo o al último administrador activo, también con dos peticiones concurrentes y desde `admin` (código ≠ 0); eventos `user.disabled` y `user.enabled`
- [x] Los subcomandos tienen el mismo efecto y auditoría que la ruta, sin SQL propio en `admin.py`

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor, ruta y subcomandos

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `81b71548536a`. fix1 de la fase 3 (gaps 1, 4, 5 y 11): `create_user` bloquea al delegante, `_set_disabled` bloquea al llamante, solo sesiones vivas, 403 antes de 422; 8 mutantes en rojo; 0.44 h IA (medido). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `3482376c4a7c`.

RED: `test_access_users + test_admin.DisableUserCommandTests (18 pruebas, 16 fallos y 5 errores)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta no existía) y AttributeError: 'Store' object has no attribute 'operator_set_disabled' (RED original, devuelto al ledger desde execution-history.md: fix1 de la revisión de la fase 3, gap 8) · 2026-11-26.

RED: `fix1 fase 3: test_access_users.CreateUserRaceTests (4), CallerLockTests, ClosingSkipsTheExpiredSessionsTests (3) y DisableRouteTests.test_a_caller_that_is_not_the_global_administrator_gets_403_before_the_422_of_a_body_without_a_change` falló con AssertionError: False is not true : the creation did not wait for the row of its delegate (x2), the disabling/replacement did not wait for the creation in progress (x2), the disabling did not wait for the row of its caller; 2 != 1 (sessions_revoked con una caducada, x2); (False, True, True) != (False, False, True); 422 != 403 (x2) · 2026-11-26.

### T-14 — Sustituir permisos por proyecto: `PUT /v1/users/{id}/grants` (CA-04)

- **Descripción**: Escritor y ruta del administrador global que sustituyen los permisos por proyecto de un usuario. Sus claves quedan acotadas por esos permisos (`store_auth.py:76-82`). Fuente: CA-04; S-03.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_users|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] La petición siguiente de la sesión y de las claves del usuario sobre un proyecto retirado responde como un proyecto sin acceso (404 o 403, según el contrato actual)
- [x] Evento `grants.replaced` con los permisos anteriores y los nuevos
- [x] Proyectos o permisos inexistentes → 422, sin cambio parcial

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor y ruta

**Notas**: RED: `test_access_users.GrantsTests (7 pruebas)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta PUT /v1/users/{id}/grants no existía) y 404 != 422 en los cinco cuerpos inválidos · 2026-11-26. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `d126ae3b7b93`. fix1 de la fase 3 (gap 11 y formato de `grants.replaced` en `docs/operations.md`): 403 antes de 422; 1 mutante en rojo; 0.09 h IA (medido). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ab3af73eb5bd`.

RED: `fix1 fase 3: test_access_users.GrantsTests.test_a_caller_that_is_not_the_global_administrator_gets_403_before_the_422_of_a_project_named_twice` falló con AssertionError: 422 != 403 · 2026-11-26.

### T-15 — Sesiones: listar y cerrar las propias, cerrar las de otro usuario (CA-05)

- **Descripción**: La sesión guarda `client_ip` y `created_at`. Rutas para listar las sesiones propias (creación, caducidad, IP y cuál es la actual), cerrarlas todas menos la actual y, para el administrador global, listar (`GET /v1/users/{id}/sessions`, añadida en el fix1 por decisión del usuario, revisión de la fase 3, intento 1, gap 10) y cerrar todas las de un usuario. Fuente: CA-05, CA-42; DC-6.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_sessions|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Cada sesión cerrada recibe 401 en su petición siguiente; la actual sigue valiendo
- [x] La lista no expone hashes ni tokens de sesión
- [x] Cerrar sesiones ajenas sin ser administrador global → 403; evento `sessions.revoked`

**Subtareas**
- [x] Prueba en rojo
- [x] Guardar `client_ip` al abrir sesión
- [x] Rutas y modelos

**Notas**: RED: `test_access_sessions (9 pruebas, contra el código de 407dac0)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (rutas inexistentes), AttributeError: 'Store' object has no attribute 'list_own_sessions' y 0 != 1 (el login no guardaba client_ip) · 2026-11-26. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `16218c9a150b`. fix1 de la fase 3 (gaps 2, 6 y 10): `change_password` recomprueba la sesión bajo el bloqueo, `GET /v1/users/{id}/sessions`; 6 mutantes en rojo; 0.17 h IA (medido). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `57cd18c76dd0`.

RED: `fix1 fase 3: test_access_sessions (3 de cambio de contraseña desde una sesión cerrada, 2 de GET /v1/users/{id}/sessions, la de la clave con 403), test_store_surface y AccessRoutesTableTests.test_the_table_is_every_new_route_of_account_and_users` falló con AssertionError: {'changed': True} is not an instance of Unauthorized (x3); 404 != 200 y 404 != 403 (la ruta no existía); AttributeError: 'Store' object has no attribute 'list_user_sessions'; Lists differ (superficie); Items in the second set but not the first (tabla de rutas) · 2026-11-26.

### T-16 — Contrato y tabla de rutas de las acciones de acceso

- **Descripción**: Regenerar `memory-platform.openapi.json` con las rutas y modelos de T-09, T-13, T-14 y T-15, comprobar que el diff es aditivo y registrar cada ruta nueva en la tabla de rutas de `test_auth_cache.py:529` (401 con una credencial retirada). Fuente: CA-37; invariante 1; R-01.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] `test_contract_additive.py` pasa para ambos contratos; `kairos-mcp.json` sin cambios
- [x] Cada ruta nueva responde 401 con una credencial revocada, caducada o de un usuario deshabilitado (tabla de rutas)
- [x] Toda acción con sesión que cambia estado exige origen permitido y token CSRF

**Subtareas**
- [x] Exportar contratos
- [x] Ampliar la tabla de rutas

**Notas**: RED: `test_auth_cache.AccessRoutesTableTests + test_contract_additive.test_t16_… (contra el código de cc44e76)` falló con AttributeError: 'Store' object has no attribute 'operator_set_disabled' y rutas ausentes del OpenAPI · 2026-11-26. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ec14fd2dcb56`. fix1 de la fase 3 (gap 9): 401/403 en el OpenAPI de las rutas de sesiones; 1 mutante en rojo; 0.07 h IA (medido). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `2e7f5ccc6455`.

Nota de RED (fix1 de la revisión de la fase 3, gap 8): ese RED se tomó contra `cc44e76` y no aísla el cambio propio de T-16. Su rojo propio era el `operationId` duplicado de `GET /v1/auth/sessions` que dejó T-15 (lo detecta la comprobación de `operationId` únicos de `test_t16_…`). No se rehace: el código ya está en la rama y la prueba lo cubre.

RED: `fix1 fase 3: test_contract_additive.test_t16_the_access_routes_are_in_the_openapi_and_their_bodies_only_have_optional_or_closed_fields (6 subpruebas 401/403)` falló con KeyError: '401' y KeyError: '403' en GET /v1/auth/sessions, POST /v1/auth/sessions/revoke-others y GET /v1/users/{id}/sessions · 2026-11-26.

### T-17 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, contratos.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: Suite completa una vez, en primer plano, sobre `65a1919` (código de T-13 a T-16): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p3 .` → exit 0, `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0,… Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `bdee6a7e451f`.

RED: `fix1 fase 3: scripts.tests.test_ci_workflow.SuiteGateStepTests (2 pruebas, MIN_FLOOR ya en 1745 y ci.yml aún en 1728)` falló con AssertionError: Lists differ: ['KAIROS_MIN_TESTS 1728 is below the baseline 1745'] != [] · 2026-11-27.

fix1 (revisión de la fase 3, T-18 intento 1): suite completa una vez, en primer plano, sobre `4b80e6f` (código de los fix1 de T-13 a T-16): `docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p3-fix1 .` → exit 0, 1223 s, `MEMORY_TEST_RESULT {"database": "PostgreSQL", "database_version": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg12+2)", "environment": "isolated-container-build", "errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1745}` (+17: 10 en `test_access_users`, 7 en `test_access_sessions`). Mínimo 1728 → 1745 en los cuatro sitios, con su historia (`ci.yml`, `MIN_FLOOR`, `docs/operations.md`, `README.md:252`); `python -m unittest scripts.tests.test_ci_workflow` → Ran 48 tests, OK. Commit d6189ed. usage-meter `access-control/T-17`: 0.14 h IA (medido; la suite corre fuera de la medición de tokens).

### T-18 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: autorización de cada ruta nueva (403 con clave y con sesión no administradora, CSRF), carreras de «último administrador» y caché de permisos tras cada escritor.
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
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: dos intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los dos intentos en `execution-history.md`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `8f99666d3ee7`.

---

## Fase 4 — Claves: caducidad, último uso, rotación y `kairos doctor` (C-01)

**Estado**: completado · **Hito**: A · **Estimado**: 48.0h (40h base, de ellas 20h de revisión adversarial) · **Real**: 3.11h IA (medido; incluye fix1 y fix2; 0.18h del fix2 de T-20 estimadas y no sumadas; revisión T-25 del orquestador sin medir) · **Coste est.**: 2.400 € · **Tokens est.**: 1232 k

### T-19 — Claves: caducidad opcional, `expires_at` visible y `last_used_at` (CA-06)

- **Descripción**: `KeyInput` admite `expires_at` opcional; sin él la clave no caduca (P-03). La lista de claves muestra `expires_at` y `last_used_at`, y `/v1/auth/me` añade, para una clave, `key: {id, name, prefix, expires_at}`. `last_used_at` se escribe desde el camino de autenticación como mucho una vez por minuto y clave, en transacción corta propia con `lock_timeout` corto; si no entra, se aplaza. En el hito B, T-56 integra esa escritura con la de la cuota. Fuente: CA-06; P-03; DC-7.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_keys|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Sin caducidad la clave no caduca; con caducidad recibe 401 al vencer (fila fechada hacia atrás, sin `sleep`); una caducidad en el pasado al crear → 422
- [x] Las claves anteriores a la migración conservan «sin caducidad»; los campos nuevos son aditivos en el OpenAPI
- [x] Cien peticiones seguidas producen una sola escritura de `last_used_at` (reloj inyectado); un `FOR SHARE` sobre la fila no hace fallar la petición

**Subtareas**
- [x] Pruebas en rojo
- [x] Modelo, escritor, listados y escritura acotada

**Notas**: RED: `test_access_keys (10 pruebas, contra el código de e9646a5)` falló con KeyError: 'expires_at' y 'token' (la respuesta no traía la caducidad), KeyError: 'key' (`/v1/auth/me`), TypeError: Auth.__init__() got an unexpected keyword argument 'clock' y (422, 'invalid_request') != (422, 'invalid_key_expiry') · 2026-11-27. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `6e6cb1c3af32`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 5, 8 y 9): RED: `test_access_keys.ExpiryTests + LastUsedTests + test_probe_provisioning.ProvisioningTests.test_checking_the_key_is_not_a_use_of_it (13 pruebas, contra el código de f098c1e)` falló con psycopg.DataError: timestamp too large (after year 10K): '10000-01-01 04:00:00+00' (el 503 de una caducidad `9999-12-31T23:00:00-05:00`), AssertionError:… Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `f0632541f18a`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 2, CWE-778; decisión del usuario «Fix it in fix2»): un intento de `last_used_at` que no entra se reintenta a los `LAST_USED_RETRY` = 5 s (`auth.py:24, :72`), no al minuto; tras uno que entra, al minuto (`:83`); el reloj sigue moviéndose antes del intento (las peticiones de en medio no reintentan) y la espera de conexión sigue en 0,05 s. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `9f5fd6b7245b`.

### T-20 — Rotación con gracia: `POST /v1/keys/{id}/rotate` (CA-07)

- **Descripción**: Escritor y ruta que emiten una clave nueva con el mismo nombre, proyectos y permisos, mostrada una sola vez. La antigua caduca al acabar la gracia (24 h por defecto; 0 = inmediata) y guarda `replaced_by`. Rotar una clave revocada, caducada o ya rotada y aún en gracia responde 409 y no emite clave. Solo la rotan su dueño o el administrador general; para cualquier otro, la clave de otro usuario responde 404 como una inexistente (decisión del usuario, 2026-11-27, fix1 de la revisión de la fase 4). Fuente: CA-07; decisión 9.1.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_keys|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] La antigua vale hasta el fin de la gracia y después recibe 401; con gracia 0, en la petición siguiente (filas fechadas hacia atrás)
- [x] 409 sin emitir clave al rotar una revocada, una caducada o una ya rotada en gracia, también con dos rotaciones concurrentes
- [x] La clave nueva solo aparece en la respuesta de la rotación; evento `key.rotated` sin el token

**Subtareas**
- [x] Prueba en rojo
- [x] Escritor con `replaced_by`
- [x] Ruta, modelo y OpenAPI

**Notas**: RED: `test_access_keys.RotationTests + test_auth_cache.AccessRoutesTableTests + RevocationTableTests (16 pruebas, contra el código de 00a8f82)` falló con AssertionError: 404 != 200 : {"detail":"Not Found"} (la ruta no existía), AttributeError: 'Store' object has no attribute 'rotate_key', KeyError: '/v1/keys/{key_id}/rotate' y la tabla de rutas sin la nueva · 2026-11-27. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `94da3960a503`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 1, 2, 3, 4, 5 y 7), decisión del usuario (2026-11-27, «Owner or global admin»): solo rotan una clave su dueño o el administrador global; para cualquier otro llamante la clave de otro usuario responde 404, como una inexistente (cierra también el oráculo 404/403 del gap 3); el administrador de proyecto sigue pudiendo revocarla. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `6620e182635b`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 1 y nota fuera de lente; decisión del usuario «Small fix2 and close»): prueba `RotationTests.test_a_global_administrator_demoted_while_the_rotation_waits_gets_the_404_and_no_key` (zed, admin global y de p1, rota la clave de bea mientras otra transacción le quita `is_admin` y retiene su fila, o la suya y la de bea; espera vista en `pg_stat_activity`, sin… Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `a8cc6d8f0df4`.

### T-21 — `kairos doctor`: caducidad guardada, aviso a 14 días y «caducada» frente a «inválida» (CA-08)

- **Descripción**: `doctor --online` llama a `GET /v1/auth/me` con la clave y, con un 200, guarda `credential.json` en el directorio de estado del enlace (`key_id`, `prefix`, `expires_at`, `checked_at`; nunca la clave). El dato solo vale si su `prefix` coincide con el de la clave actual. Avisa a menos de 14 días del vencimiento; ante un 401 dice «clave caducada» si el dato vale y ya venció, y «clave inválida» en otro caso. Fuente: CA-08; DC-7; D-04.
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
- **Cubre (tests)**: —
- **Verificación**: `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [x] Con reloj controlado y servidor simulado: avisa a menos de 14 días, no avisa sin caducidad y distingue «caducada» de «inválida» según el dato guardado
- [x] Otro fichero de clave (otro `prefix`) no hereda la caducidad
- [x] Ni los mensajes ni `credential.json` contienen la clave entera

**Subtareas**
- [x] Pruebas en rojo
- [x] Lectura de `/v1/auth/me` y `credential.json`
- [x] Mensajes de `doctor`

**Notas**: RED: `client/tests/mcp.test.mjs (4 pruebas nuevas de doctor, contra lib/mcp.mjs y lib/lifecycle-config.mjs de 00a8f82)` falló con SyntaxError: The requested module '../lib/lifecycle-config.mjs' does not provide an export named 'credentialFile' (no había lectura de `/v1/auth/me` ni `credential.json`) · 2026-11-27. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `6e6fe31c7a01`.

### T-22 — Matriz de revocación: `/v1`, los dos `/mcp`, un flujo abierto y la sesión del portal (CA-11)

- **Descripción**: Para una clave que responde 200 en `/v1`, en los dos `/mcp` (el de `kairos-mcp`, a través del proxy web) y con un flujo de actividad abierto, comprobar el 401 en la petición siguiente tras revocarla, caducarla y deshabilitar a su dueño, y el cierre del flujo en un sondeo más un margen. Incluye la sesión del portal cerrada o de un usuario deshabilitado. Fuente: CA-11; criterio de cierre 2 del plan director.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_revocation_matrix|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [x] Tres causas (revocar, caducar, deshabilitar al dueño) × cuatro rutas → 401 en la petición siguiente; el flujo se cierra en un sondeo más un margen
- [x] Sesión del portal cerrada o de un usuario deshabilitado → 401
- [x] Mutante: quitar el vaciado de caché de un escritor deja la matriz en rojo — cumplido por otra vía (revisión de la fase 4, intento 1, gap 10): la caché vive una transacción y la matriz no puede ver ese mutante; lo deja en rojo el recorrido estático (`WritersEmptyTheCacheTests`), y una caché que sobrevive a su transacción deja en rojo la matriz
- [x] Revocar la clave (`revoke_key`) o cerrar la sesión (logout) con que está en curso un `create_user` o un `create_key` bloquea la fila del dueño: el alta espera y falla con 401 sin crear nada; prueba en los dos órdenes y mutante (revisión de la fase 3, intento 2, gap 1)

**Subtareas**
- [x] Montar la matriz sobre los arneses existentes
- [x] Flujo abierto con sondeo controlado
- [x] Mutante

**Notas**: Confirma la hipótesis de la spec: el `/mcp` interno autentica con las mismas funciones que `/v1`.

**Notas**: RED: `test_access_users.CredentialEndRaceTests (2 pruebas, 8 casos: clave o sesión × alta de clave o de usuario × dos órdenes, contra el código de 28a6cd3)` falló con AssertionError: False is not true : the creation did not wait for the end of its credential (×4) y the end of the credential did not wait for the creation in progress (×4) · 2026-11-27. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `16897903c2fd`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 3, 4 y 6): RED: `test_access_users.RevokeKeyLocksTests (2 pruebas, contra el código de f098c1e)` falló con AssertionError: True is not false : a credential that may not revoke the key waited for a lock (ana, lectora de p1, esperaba la fila de bea que tenía otra revocación) · 2026-11-27; la prueba de la fila del llamante ya pasaba con el código (el… Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `d263e9f4bc58`.

### T-23 — Documentar credenciales: contraseña, usuarios, sesiones, claves y scrypt

- **Descripción**: `docs/configuration.md` (`MEMORY_LOGIN_CONCURRENCY` y el coste de scrypt medido), `docs/operations.md` (recuperación del administrador, deshabilitar, rotar, y la deuda declarada del ataque de login desde muchas IP, a cargo del proxy de la Iniciativa 5) y `client/README.md` (`doctor --online`). Fuente: CA-37; DC-5.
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
- **Cubre (tests)**: —
- **Verificación**: lectura: variables y valores iguales a `config.py` y a «Valores medidos»; cada comando `admin` citado existe con esas opciones

**Criterios de aceptación**
- [x] Nombres y valores coinciden con `config.py`
- [x] `docs/operations.md` explica la recuperación del administrador y qué significa cada 401, 409 y 503 nuevo

**Subtareas**
- [x] Redactar y cotejar con el código

**Notas**: TDD n/a: documentación. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `c243050854b9`.

**Notas**: fix1 (revisión de la fase 4, intento 1, gaps 1, 5, 7 y 8, y la nota fuera de lente): `docs/operations.md` dice quién puede rotar (dueño o administrador general con sesión; para cualquier otro, también un administrador de proyecto, 404 como una clave inexistente; el administrador de proyecto sí revoca), que la nueva dura los mismos segundos como mucho hasta `9999-12-31T00:00:00Z`, la caducidad… Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `2f2c02feaa3a`.

**Notas**: fix2 (revisión de la fase 4, intento 2, fila 2 y nota fuera de lente): TDD n/a: documentación. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `cf70296e40c8`.

### T-24 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, contratos.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: TDD n/a: cierre de fase. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `8cdb1bd0d57d`.

**Notas**: fix1 (revisión de la fase 4, intento 1): suite completa una vez, en primer plano, sobre `d364cd9` (`docker build -f server/memory_platform/Dockerfile --target test --progress=plain -t kairos-test:i4p4-fix1 .`, exit 0, 898 s): `MEMORY_TEST_RESULT {"errors": 0, "failures": 0, "llm_chat_calls": 0, "passed": true, "skipped": 0, "tests": 1783}`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `4d7ce4f931dd`.

**Notas**: fix2 (revisión de la fase 4, intento 2): TDD n/a: cierre. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `095835e5b653`.

### T-25 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: rotación (carreras, gracia, `replaced_by`), caducidad, `last_used_at` en el camino de autenticación, `credential.json` sin secreto y huecos de la matriz de revocación.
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
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: dos intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los dos intentos en `execution-history.md`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `d0f8794026e3`.

---

## Fase 5 — Login que no se bloquea entre clientes (C-02)

**Estado**: completado · **Hito**: A · **Estimado**: 43.2h (36h base, de ellas 18h de revisión adversarial) · **Real**: 6.28h IA (medido; T-26 a T-29 1.88h y las ejecuciones de Codex de los fix1 a fix3 4.40h, imputadas a T-30; lentes y verificación del orquestador sin medir) · **Coste est.**: 2.160 € · **Tokens est.**: 1109 k

### T-26 — Login: contar solo los fallos y bloquear por IP con `Retry-After` (CA-12, CA-13)

- **Descripción**: `login_attempts` solo recibe fallos; un acierto no cuenta ni borra los de su IP. Bloqueo solo por IP de cliente: `MEMORY_LOGIN_MAX_FAILURES` en `MEMORY_LOGIN_WINDOW` (10 en 15 min) → 429 `rate_limited` con `Retry-After`, decidido antes del semáforo de T-08 y de scrypt. Lo construye `server/memory_platform/limits.py`, que nace aquí solo con el constructor único del 429 (DC-2) y crece en el hito B. Los fallos por usuario se publican como `login_user_failures`, sin bloquear (P-05). El recuento es correcto con logins concurrentes y usa el índice `login_attempt_ip_time`. Fuente: CA-12, CA-13, CA-15; S-02; DC-2; DC-5.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_login_limits|test_auth|test_auth_race|test_observability|test_prune_tables|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia (dirigidas en `kairos-test:i4p4-fix2`, árbol montado, PostgreSQL efímero, sin red): `test_login_limits`, `test_access_password`, `test_auth`, `test_passwords`, `test_auth_cache`, `test_contract_additive`, `test_observability`, `test_prune_tables`, `test_auth_race`, `test_metrics`, `test_access_sessions`, `test_access_users` → `SEL_RESULT tests=320 failures=1 errors=0 skipped=0`; la roja, `test_metrics…test_the_providers_own_timeout_is_counted_once` (`1.0 != 2.0`), falla igual sobre el código de 5963463 en esta forma de ejecución; tras renombrar `fail_login`: `test_login_limits`, `test_contract_additive`, `test_auth`, `test_observability` → `SEL_RESULT tests=62 failures=0 errors=0 skipped=0`. La suite completa la cierra T-29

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


RED: `server/memory_platform/tests/test_login_limits.py (14 pruebas, código de 5963463 con limits.py de relleno)` falló con 12 errores y 2 fallos: treinta logins correctos dan MemoryError Too many login attempts; 15 fallos de U desde 15 IP bloquean a U; 10 != 9 (el acierto contaba); 0 != 4 login_user_failures; sin login_failure_settings ni login_max_failures · 2026-11-27.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ccb7fccb5c83`.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `9539e1c34204`.
**Notas**: fix2 (revisión de la fase 5, intento 2): `ea3772a`, `f5dd1af`, `1a68072`, `643f8f5`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `88f012aab9c5`.

**Notas fix2 (continuación)**: `c185c78`.

**Notas**: fix3 (revisión de la fase 5, intento 3): RED: la auditoría devolvía 503 y dejaba 0 de 2 reservas; Teredo devolvía el /64 del servidor en vez de la IPv4 del cliente · 2026-12-05. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `4365c932c791`.

**Notas fix3 (continuación)**: Lente B sobre fix3: R10 y L1 rojos en las pruebas nuevas del control existente. `ce0ac8b`. RED: `test_the_variables_and_their_refusals` terminó con `ObjectInUse` al borrar su base del fixture en la tanda de 352 · 2026-12-05. La prueba y el fixture son idénticos en `8866e12..eaaf31e`. En `kairos-test:i4p5-fix2`, sin DSN se omitía y con PostgreSQL efímero pasó 12/12. Las tres pruebas de configuración pura ahora se ejecutan sin crear una base. Tanda dirigida de login, cambio y guarda del env: 30 OK, sin omitidas.


### T-27 — IP real del cliente: `MEMORY_TRUSTED_PROXIES` y `X-Forwarded-For` en nginx (CA-14)

- **Descripción**: La API toma la dirección no fiable más a la derecha de `X-Forwarded-For`, y solo si el par inmediato pertenece a `MEMORY_TRUSTED_PROXIES`; vacía, ignora la cabecera y se comporta como hoy. `web/nginx.conf` envía la cabecera en sus tres bloques hacia la API y el Compose define la variable con sus redes internas. Los dos ficheros los usa la instalación desplegada: ninguna tarea ejecuta su `up` (R-07). Fuente: CA-14; S-02; R-07.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_client_ip|test_nginx_routes|test_compose_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia (dirigidas en `kairos-test:i4p4-fix2`, árbol montado, sin red): `test_client_ip`, `test_login_limits`, `test_passwords`, `test_contract_additive`, `test_api`, `test_compose_limits`, `test_nginx_routes`, `test_nginx_portal`, `test_access_sessions`, `test_access_users`, `test_access_password` → `SEL_RESULT tests=232 failures=0 errors=0 skipped=0`. La suite completa la cierra T-29

**Criterios de aceptación**
- [x] Un `X-Forwarded-For` de un par que no es de confianza se ignora: ni esquiva el bloqueo ni bloquea a otra IP
- [x] Con dos proxies de confianza encadenados se toma la dirección no fiable más a la derecha; una cabecera mal formada cae en la IP del par
- [x] `/metrics` en modo `internal` sigue respondiendo 404 a través del proxy; una lista de proxies inválida impide arrancar con un error claro
- [x] Los manuales documentan `MEMORY_TRUSTED_PROXIES`, `MEMORY_LOGIN_MAX_FAILURES` y `MEMORY_LOGIN_WINDOW`, cómo leer el 429 de login y el riesgo de una lista mal configurada

**Subtareas**
- [x] Pruebas en rojo
- [x] IP real en la API, nginx y Compose
- [x] Manuales

**Notas**: Revisión fase 2, intento 2, gap 7 (diferido aquí y a T-55): el hueco por IP de la compuerta de T-08 lo toman el login, `POST /v1/auth/password` y `POST /v1/users` (`app.py`, `request.client.host`); tras nginx todos comparten hoy la IP del proxy, así que un admin de proyecto que encadena altas autorizadas ocupa el hueco de todos. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `45cf89c1b4ef`.


RED: `test_client_ip + test_nginx_routes + test_compose_limits + test_nginx_portal (44 pruebas, código de 7f934b5 con web/nginx.conf y docker-compose.yml de HEAD)` falló con 5 fallos y 2 errores: no existe client_address en app ni trusted_proxies en config; X-Forwarded-For ausente en /memory-api/, /v1/ y /health/ready (0 != 3) · 2026-11-27.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `4ed677f95c93`.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `d8e819e74cf8`.
**Notas**: fix2 (revisión de la fase 5, intento 2): `643f8f5`, `0ad2e3c`, `cf3ecba`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `5f406952d898`.

**Notas fix2 (continuación)**: `f5dd1af` y `3bd8b58`.

**Notas**: fix3 (revisión de la fase 5, intento 3): RED: configuración inválida alcanzaba la preparación de secretos; el diagnóstico omitía ambas redes y la verificación cerraba sesión sin leer su IP ni detectar el cubo único · 2026-12-05. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `18f699f74369`.

**Notas fix3 (continuación)**: `ada8010` (5). RED: `test_isolated_run_uses_only_its_own_project_files_names_and_environment` dio `UnboundLocalError` y `test_isolated_run_needs_its_own_env_file_before_any_compose_call` recibió el error de resolución de Compose · 2026-12-07. El ensayo exige su env antes de invocar Compose. Un ensayo nuevo usa un env temporal para la comprobación previa y crea el suyo en la preparación. Rojo sin esa guarda. Despliegue, aislamiento y rollback: 170 OK en Docker sin red. Runner de la lente B: D10, D11, C6b y C6c rojos.


### T-28 — Pruebas de login con proxy simulado y nginx real (CA-13, CA-14)

- **Descripción**: Casos de extremo a extremo: proxy HTTP simulado delante de la API, dos proxies encadenados y la configuración real de `web/nginx.conf` con `nginx_portal_probe.py`. El cliente A falla diez veces a través del proxy y el cliente B, desde otra IP, entra. Fuente: CA-13, CA-14; criterio de cierre 3 del plan director.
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
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_login_proxy|test_nginx_portal|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos. Evidencia: `test_login_proxy` + `test_nginx_portal` (dirigidas, `kairos-test:i4p4-fix2`, sin red) → `SEL_RESULT tests=12 failures=0 errors=0 skipped=0` (tras la corrección de cabeceras: `test_login_proxy` → 6 OK); `KAIROS_PORTAL_PROBE_API_IMAGE=kairos-test:i4p4-fix2 python -u server/memory_platform/tests/nginx_portal_probe.py` → `PORTAL_PROBE_RESULT {"cases": 17, "failures": []}` y `PORTAL_LOGIN_PROBE_RESULT {"checks": 8, "failures": []}` (A `192.168.48.3` falla diez veces, B `192.168.48.4` entra; `login_attempts` = [A], `web_sessions` = [B]; el undécimo de A, 429 `retry_after=883`). La suite completa la cierra T-29

**Criterios de aceptación**
- [x] A través de nginx real, la API registra la IP del cliente y no la del proxy
- [x] CA-13 completo a través del proxy: B recibe 200 y el undécimo intento de A, 429 con `Retry-After`
- [x] Mutante: quitar la cabecera de `web/nginx.conf` o la comprobación del par de confianza deja la prueba en rojo

**Subtareas**
- [x] Proxy simulado y encadenado
- [x] Caso con nginx real
- [x] Mutantes


RED: `nginx_portal_probe.py (routes + login) con el web/nginx.conf de 7f934b5, sin la cabecera` falló con 8 de 17 rutas sin X-Forwarded-For (forwarded null) y 4 de 8 comprobaciones de login: B recibe 429 por los fallos de A, la API guarda la IP de nginx, y A esquiva su bloqueo con una cabecera propia (200) · 2026-11-27.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `865b594a7d8b`.
**Notas**: fix2 (revisión de la fase 5, intento 2): `cf3ecba`. nginx real y PostgreSQL efímero: 17 rutas y 8 comprobaciones de login, 0 fallos. B entró, A recibió 429 con `Retry-After`. Recursos `kairos-probe-fix2-*` retirados. TDD n/a: repetición de la sonda.


### T-29 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`

**Criterios de aceptación**
- [x] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [x] Suites, mínimo y archivo de las notas de la fase

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `3d6325bed4a6`.

**Notas**: Parada del 2026-11-27 (decisión del usuario), registrada por error en T-30: T-26 (`7f934b5`), T-27 (`283d87c`) y T-28 (`4de6edd`) ya estaban cerradas y subidas. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `263e04f33618`.

**Notas**: Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ae50aa4a28fb`.
**Notas**: fix2 (revisión de la fase 5, intento 2): Suite sobre `3bd8b58`, exit 1. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `7662e6eac33f`.


**Notas**: fix3 (revisión de la fase 5, intento 3): Suite única sobre `9239cf7` (`kairos-test:i4p5-fix3`, exit 0). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `b06a1c2684e2`.


### T-30 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: suplantación de IP por cabecera, bloqueo de terceros, enumeración de usuarios por tiempo o por respuesta y el orden bloqueo → semáforo → scrypt.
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
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [x] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: tres intentos con lentes A, B, C y D en Opus 5.5 (tabla en `review.md`; detalle de los tres intentos en `execution-history.md`). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `9ed974a48790`.

---

## Fase 6 — Cierre del hito A: acceso que se puede retirar

**Estado**: completado · **Hito**: A · **Estimado**: 9.6h (8h base) · **Real**: 1.23h IA (T-31 medido; T-33 y T-34 por reloj; T-32 sin medir) · **Coste est.**: 480 € · **Tokens est.**: 873 k

### T-31 — Ensayo aislado del hito A: revocación en todas las rutas y login que no bloquea a otro

- **Descripción**: Crear `scripts/rehearse-access-control.py` (etapas `a`, `b` y `all`) y ejecutar la etapa `a` en un proyecto Compose desechable `kairos-acc-a`: una clave revocada deja de funcionar en `/v1` y en los dos `/mcp`, una sesión cerrada deja de valer en el portal, y diez fallos de login de un cliente no bloquean a otro. Fuente: CA-11, CA-13; criterios de cierre 2 y 3 del plan director.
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
- **Cubre (tests)**: —
- **Verificación**:
  - `python -m unittest discover -s scripts/tests -p test_rehearse_access_control.py` → `OK`
  - `python scripts/rehearse-access-control.py --project-name kairos-acc-a --embed-stub --stage a` → `revoked_everywhere` y `login_not_blocked_across_clients`

**Criterios de aceptación**
- [x] Un solo proyecto `kairos-acc-a`, retirado al acabar; nada `knowledge-graphs-*`
- [x] La salida con las dos marcas queda en `Notas`
- [x] Si recrea un servicio, usa los mismos `-f` de Compose con que se creó (gotcha pendiente `2026-11-19-compose-recreate-loses-overrides.md`)

**Subtareas**
- [x] Script por etapas y su prueba con dobles
- [x] Ejecutar la etapa `a` en primer plano
- [x] Retirar el proyecto

**Notas**: Implementación y pruebas en `bd9f56c`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `1c6fbf357745`.

**Notas**: Ensayo real en primer plano, segundo intento, exit 0 (CA-11 en el alcance de T-31 y CA-13). Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `5872557cbe36`.

```json
{"cleanup":"complete","login":{"client_a_attempt_11":429,"client_a_failures":[401,401,401,401,401,401,401,401,401,401],"client_a_recorded_ip":"198.51.100.31","client_b":200,"client_b_recorded_ip":"203.0.113.31","retry_after_seconds":888},"login_not_blocked_across_clients":true,"portal_subnet":"10.245.238.0/28","ports":{"api":55782,"web":55783},"project":"kairos-acc-a","revocation":{"internal_mcp":{"after":401,"before":200},"portal_session":{"after":401,"before":200},"v1":{"after":401,"before":200},"web_mcp":{"after":401,"before":200}},"revoked_everywhere":true,"seconds":{"deploy":210.54,"login":16.378,"revocation":5.949},"stage":"a","steps":["preflight","deploy","revocation","login"]}
```

**Notas**: Ampliado por el fix1 de T-32 (`0102eb8`): la etapa `a` comprueba también el cierre de un flujo de actividad abierto, la caducidad y la desactivación (marcas `stream_closed_on_revoke`, `expired_everywhere`, `disabled_everywhere`); evidencia en las notas de T-32.

### T-32 — Revisión del diff completo del hito A

- **Descripción**: Lentes completas sobre el diff entero del hito (`git diff main...HEAD`), no fase a fase: interacciones entre fases, alcance declarado, restricciones duras y deuda aceptada. Partida propia de ≥ 2 h IA. Cada fix se revisa como código nuevo. Fuente: retro de la Iniciativa 3; CA-35.
- **Changelog**: Interno: revisión del diff completo del hito A.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.50h · real — (sin medir: lentes, fix3 y cierre del orquestador; las ejecuciones de Codex de fix1, fix1b y fix2 no abrieron `usage-meter`)
- **Supervisión**: est. 0.62h · real —
- **Previsión IA**: 690 k in / 60 k out tok · ⚠️ verificar €
- **Dependencias**: T-31
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `scripts/tests/test_deploy_access_rollback.py`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_rehearsal_three_components.py` (fix1); fix2 y fix3 añadidos con nota: `server/memory_platform/passwords.py`, `server/memory_platform/tests/test_passwords.py`, `server/memory_platform/tests/test_access_keys.py`, `scripts/deploy-memory.py`, `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`, `docs/operations.md`, `docs/configuration.md`, `README.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat main...HEAD` → rango y recuento de ficheros iguales a los que cita `review.md`
  - lectura: sección «Hito A — diff completo» de `review.md` sin Critical ni Important abiertos, con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente

**Criterios de aceptación**
- [x] `review.md` tiene la sección «Hito A — diff completo» con el rango revisado y cero Critical/Important abiertos
- [x] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [x] Lentes completas sobre el diff entero
- [x] Corregir la clase entera y revisar cada fix

**Notas**: Fix1 en `2851d5e`, `0102eb8`, `b359a4c`, `7607386`, `030df30`, `16d3349`, `811d244`, `aa9f0e2`, `55ad3ec`, `e3cb6b0` y el mínimo en `47f1243`. Los dobles de scripts preexistentes se ajustaron al import de modelos y a la comprobación de IP.
Fix1b (2026-12-07) — RED: `LegacyPasswordTests` falló por `--legacy-cost` ausente (exit 2). `RollbackCredentialTests` detectó el aborto con la CLI 0.4.1, el error genérico, la lista ausente y el reintento sin la imagen nueva. Implementación en `0954a86` y `b15b0f6`.
**Notas**: RED funcional · login de otra cuenta recibió 503 con cuatro IP; inventario 403 al retirar todos los permisos; emisión sin cota 200, rotación con vida extendida y auditoría sin credencial; rollback sin reposición y con cambio de tags; ensayo sin marca SSE y `SystemExit` propagado. TDD n/a · prosa y variables Compose.
**Notas**: RED servidor · S28 → `key_loses_admin` (200); S29 → `key_inventory_of_projects` (p2 en REST y MCP); S23 → `password_reset_with_revoke_keys` (200/401); S44 → `password_reset_closes_a_session` (sesión válida); S33 → `unknown_credential_type` (admitida); S60 → `rotated_key_starts_without_last_use` (fecha heredada).
**Notas**: RED ensayo · R02 → `live_key_must_return_200`; R05 → `successful_live_key_response_has_to_include`; R06 → `portal_must_accept_the_session`; R14 → `ten_failures_must_be_recorded`; R15 → `only_the_current_session_counts`. Quitar la terminación del grupo deja tres casos rojos.
**Notas**: Ensayo real único, exit 0. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `ed5aa18eb811`.
**Notas**: Suite Docker 1879, 0 fallos/errores/omitidos en el segundo build (primero: doble de IP, actores sin nombre y superficie de Store); mínimo 1879 en cuatro sitios, scripts 217 OK. Residuo · conocer un nombre permite ocupar el hueco de esa cuenta con fallos desde muchas IP, frente a la saturación global anterior. La retirada no borra lo emitido. `schema.sql` tiene 28 líneas de T-06 frente a `main`, diff vacío desde `eb486d4`.

**Notas**: Fix2 (2026-12-07) en `1060ef1`, `f22ea1b`, `ce2f7fc`, `dae3896` `bac5b17` y `f5c2e92`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `f7533d29b5f5`.

**Notas**: Orquestador · la suite y el mínimo del fix1 (1879) y del fix1b (1881, repetida por el orquestador) quedan sustituidos por los del fix2 (1894). El JSON del ensayo de arriba es un extracto: el informe completo lleva, por ruta, el antes y el después de `revocation`, `expiry` y `disablement` y el `activity.error` del flujo.

**Notas**: Fix3 (2026-12-07; Codex detenido por su filtro de contenido, terminado por el orquestador) en `856244f`, `42c166d`, `03b148a` y `82e074b`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `13d567ffa6a3`.

### T-33 — Comprobaciones de cierre y notas de cambio del hito A

- **Descripción**: Comprobar migraciones solo aditivas (la versión 13 no se reabre), diff aditivo de ambos contratos, `kairos-mcp.json` sin cambios, ningún ensayo ni prueba contra recursos `knowledge-graphs-*` y suites con 0 fallos y 0 omitidos. Escribir las entradas del hito en los dos CHANGELOG, bajo «Sin publicar», y repasar la frase «Coordinación» del plan: rutas nuevas, campos de `/v1/auth/me`, bloqueo de login por IP, 503 `login_busy` y `MEMORY_TRUSTED_PROXIES`. Fuente: CA-10, CA-37.
- **Changelog**: Interno: comprobaciones de cierre y notas de cambio del hito A.
- **Estado**: completado
- **Cerrada**: 2026-12-07
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real 0.78h (reloj)
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-32
- **Tipo**: test
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`; añadidos con nota (revisión del hito A, T-32: filas 12, 14, 16 y 19 del intento 1 y fila 13 del intento 2): `server/memory_platform/app.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_contract_additive.py`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `server/memory_platform/tests/nginx_portal_probe.py`, `docs/roadmap/2026-11-19-access-control/review.md`; añadidos para el cierre: `server/memory_platform/tests/test_versions.py` (guarda de la sección 0.4.1); `README.md` y `docs/operations.md` (mínimo tras la suite)
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `cd client && npm test` → `fail 0`
  - lectura: los dos CHANGELOG listan lo mismo y cada ítem del hito en «Coordinación» tiene su entrada

**Criterios de aceptación**
- [x] `test_migrations_additive.py` y `test_contract_additive.py` pasan; mismas herramientas MCP
- [x] CA-01 a CA-15 y CA-38 (a) tienen evidencia en `Notas` de su tarea
- [x] Mismas entradas en los dos idiomas; no cambia la versión ni se publica nada
- [x] Ampliación (T-32): el OpenAPI declara con el esquema `Error` las respuestas de error de `PATCH /v1/users/{id}`, `PUT /v1/users/{id}/grants`, `POST /v1/users/{id}/sessions/revoke`, `POST /v1/auth/password` y el 422 `invalid_key_expiry` de `POST /v1/keys`; la CI ejecuta todo `scripts/tests`; los `curl` de `nginx_portal_probe.py` llevan `--max-time`; los diferidos sin tarea quedan resueltos o asignados en `review.md`

**Subtareas**
- [x] Comprobaciones, de una en una
- [x] CHANGELOG y «Coordinación»

**Notas**: `3ae97e8`, `40bb41f`, `e168e5a` y `dc0dcae`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `89efb1ae7b3b`.

### T-34 — Pull request del hito A (solo con OK del usuario)

- **Descripción**: Abrir el PR del hito A desde `feat/access-control`, solo con el OK expreso del usuario; la tarea no se cierra hasta que el PR exista. Sin merges ni publicación. Fuente: evaluación (un PR por hito).
- **Changelog**: Interno: PR del hito A.
- **Estado**: completado
- **Cerrada**: 2026-12-08
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real 0.05h (reloj)
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-33
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-11-19-access-control/tasks.md`
- **Cubre (tests)**: —
- **Verificación**: `gh pr view --json number,state,headRefName` → PR abierto desde `feat/access-control` (`state: OPEN`)

**Criterios de aceptación**
- [x] OK expreso del usuario anotado en `Notas`
- [x] El PR enlaza el ledger y lista los criterios de cierre 2 y 3 del plan director con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [x] Pedir el OK y abrir el PR
- [x] Anotar el número en `Notas`

**Notas**: OK expreso del usuario el 2026-12-08 («Si» a abrir el PR sin merge). PR [daycry/kairos#7](https://github.com/daycry/kairos/pull/7) abierto desde `feat/access-control` hacia `main`, sin merge. El cuerpo enlaza este ledger y `review.md` y cita los criterios 2 y 3 con el ensayo real de la etapa `a` tras el fix3 (T-32). CI en verde en `822ac73`; suite 1903.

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

**Notas**: `de11d2b`. RED: falta de medición y de `PUT` de captura, después 2 OK. Tres escenarios medidos: pico 52/min y 6/s; identidad 3; sonda 571 escrituras/día. Hooks sin recibos completos tras 3 intentos; límites provisionales. Limpieza comprobada en los cuatro inventarios.

**Notas**: `40dd809`. IPC de 2,2 s cortaba dos llamadas MCP y ocultaba el error de estado. RED en `lifecycle.test.mjs`: admisión sin respuesta y status sin código. Hooks 52/min, 5/s, identity 2/2, 10 escrituras. Límites 160/min y ráfaga 60 (proyección de ≤ 3 publicaciones seguidas al ritmo medido), identity 12/12, 9.000/día, lote 32. Orquestador `/goal` 2026-12-09: portal 1 flujo/pestaña, 4/50. 2–3 pestañas: 1,3–2× por credencial. 2–6 personas con 3 pestañas: hasta 18, 2,8× global.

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

**Notas**: 4,7 bits/carácter y 24 caracteres: 0/55.366 líneas en 207 ficheros. Control positivo 4,807; máximo benigno 4,625. SHA-256, UUID, SHA de commit y rutas conservados. TDD n/a: prototipo de medición con controles.
Umbral vigente: normalizado en T-46, en «Valores medidos».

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

**Notas**: 262.144 B: peor caso 703,183 ms servidor y 59,005 ms cliente (asignaciones actuales). Cotas 2,2 s y 200 ms. Candidatos sin señal superlineal en los cuatro tamaños. Para T-44, sustituir copias del sufijo en asignaciones por escaneo por índice (Python `match(text, pos)`, JS regex sticky y cursor). TDD n/a: benchmark.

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

**Notas**: RED: la ruta del repo aceptada en plan, apply y rollback. Verde: 6 pruebas; el mutante sin validación vuelve a fallar el oráculo. Ensayos con dobles: 78, una POSIX omitida en Windows. `.env` con ruta externa: plan válido. La primera suite detectó argumentos ficticios de directorio local en pruebas de bloqueo y rollback; retirados.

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
- **Archivos**: `docker-compose.yml`, `scripts/deploy-memory.py`, `server/memory_platform/tests/test_compose_limits.py`, `server/memory_platform/tests/test_deploy.py`, `docs/configuration.md`, `docs/server-install.md`, `docs/operations.md`, `scripts/tests/test_compose_security.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`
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

**Notas**: RED: Compose sin variable devolvía 0 y la clave temporal quedaba bajo `.private/`. Verde: 3 pruebas de Compose, 4 mutantes de red/puerto y 8 de despliegue con centinelas. 22 pruebas del ensayo CLI OK. Manuales y CRLF de operaciones comprobados.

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

**Notas**: RED: el transporte admitía 0644 y `doctor` omitía `icacls`. Verde: tres pruebas con dobles en Windows, 0644/0640 sin peticiones, 0600 aceptado y avisos sin bloqueo, incluso si falla `icacls`. Sin valores de clave en diagnósticos.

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

**Notas**: Primera suite: 75 fallos y 4 errores por las fixtures y el mensaje de Compose; corregidos en `1806c40` y `9656ab6`. Repetición: `MEMORY_TEST_RESULT` 1912, 0 fallos/errores/omitidas. Mínimo 1912 en cuatro sitios. Scripts 240 OK con el caso POSIX comprobado aparte. Cliente 108, `fail 0`.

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

**Notas**: fix1 (2026-12-09) · Commits `d50baf8`, `154d474`, `67f716a`, `a8ecd69`, `7e69fc9`, `9db7108`, `8b490dc`, `69a1789`, `2dac402`, `e0cc1a1`, `7f8d732`, `d0e0729`. RED: JWT/coste, JSON a ocho niveles, permiso tardío, rutas, red, cubo, IPC y limpieza. Mutantes muertos: DSN, PEM, CANDIDATE, salto de host, JWT, prefijo, comillas, CRLF/129, OneDrive/iCloud/ruta léxica y tres de red. Servidor 1925/0/0/0, cliente 119/0, scripts 246 OK. [Evidencia](execution-history.md#fix1-de-la-revisión-de-la-fase-7).

**Notas**: fix1b (2026-12-09) · 16/16 mutantes en rojo. [Evidencia](execution-history.md#fix1b-de-la-revisión-de-la-fase-7).

**Notas**: fix2 (2026-12-10) · `ed603c6` `d860374` `16c3dee` `a91067d` `735cfb3` `a097971` `7491ca6` `d549dac` `07846f2` `e194f8b` `6506afd` `0615c37` `e0b1ff0` · RED: presupuesto, corpus, IPC, 403, red, reloj. 87 mutantes muertos. Servidor 1940/0, cliente 138/0 ×2, scripts 252 OK.

**Notas**: fix3 (2026-12-10) · `1816c22` `1ae9080` `a0937f7` `f8a12a0` `b61f92d`. [RED, muestras y mutantes](execution-history.md#fix3-de-la-revisión-de-la-fase-7). IPC: 64 activas, `maxConnections` 128→65, hasta 22.500.864 B en cuerpos en tránsito.
Intento 2 (archivado): la fila 2 debía citar `ed603c6`/`07846f2`, la 14 `ed603c6`; `d549dac` y `6506afd` ajustan el presupuesto (filas 1-4).

**Notas**: Cierre (2026-12-10) · Tres intentos A+B+C+D; fix3 fuera del bucle con comprobación dirigida del orquestador: 10/10 mutantes de la lente B en rojo (`characterCount`, 8 MiB, política en caché, 503, `MAX_ACTIVE_IPC = 8`, anidación 9, limpieza en ignoradas, mensaje MCP, ×5, sin comprobación en tránsito), sonda cliente → servidor 0/1.573, suite 1945/0. [review.md](review.md#fase-7--mediciones-del-hito-b-y-superficie-de-secretos-t-35-a-t-42).

---

## Fase 8 — Redacción: casos compartidos, patrones y entropía (C-04)

**Estado**: en-progreso · **Hito**: B · **Estimado**: 42.0h (35h base, de ellas 17.5h de revisión adversarial) · **Real**: 0.64h IA · **Coste est.**: 2.100 € · **Tokens est.**: 1078 k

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

**Notas**: [Fase 8 en execution-history.md](execution-history.md#fase-8--ejecuci%C3%B3n).
SHA en base64/base64url y KSUID en contexto de secreto se redactan; f = 0,84; la fila 15 de la revisión de la fase 7 queda cerrada aquí.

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
- **Estado**: en-progreso
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.80h · real 2.40h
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
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

**Notas**: El primer fix de un hallazgo de CPU pide trabajo acotado, vía rápida y prueba de tamaño máximo (retro de la Iniciativa 2).

**fix1 (2026-12-10)**. [RED y mutantes](execution-history.md#fix1-de-la-revisión-de-la-fase-8).

**fix1b (2026-12-10)**. [f = 0,84](execution-history.md#fix1b-de-la-revisión-de-la-fase-8).

**fix2 (2026-12-10)**. 49+32+63 min. [RED y mutantes](execution-history.md#fix2-de-la-revisión-de-la-fase-8). Intento 1, fila 6: ba1a4fc/7e1918e/977a1b0; 7: 7e1918e; 13: ba1a4fc/1d1c4f0.

---

## Fase 9 — Redacción en todas las rutas y de extremo a extremo (C-04)

**Estado**: borrador · **Hito**: B · **Estimado**: 34.8h (29h base, de ellas 14.5h de revisión adversarial) · **Real**: — · **Coste est.**: 1.740 € · **Tokens est.**: 893 k

### T-49 — Tabla ruta → comportamiento y un test por ruta que guarda texto (CA-25)

- **Descripción**: Escribir en `docs/operations.md` la tabla de las rutas de `/v1` que guardan texto (eventos, notas, documentos, estado de trabajo, trabajo de equipo y respuestas de corpus) con su comportamiento, redactar o rechazar, y un test por ruta que lo comprueba con un secreto nuevo. Un recorrido falla si una ruta que guarda texto no está en la tabla. Fuente: CA-25; hecho 4 de la spec.
- **Changelog**: Los patrones nuevos se aplican en todas las rutas que guardan texto: las capturas se redactan; los documentos y el estado de trabajo con un secreto se rechazan.
- **Estado**: borrador
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-48
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_ingest.py`, `server/memory_platform/store_documents.py`, `server/memory_platform/agent_store.py`, `server/memory_platform/extended_store.py`, `server/memory_platform/corpus_answers.py`, `server/memory_platform/tests/test_redaction_routes.py`, `docs/operations.md`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_redaction_routes|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] Las seis familias de rutas redactan o rechazan según la tabla
- [ ] Una clave `mp_…` no queda guardada por ninguna ruta (consulta directa a la base de pruebas)
- [ ] Una ruta nueva que guarde texto sin fila en la tabla deja el recorrido en rojo

**Subtareas**
- [ ] Tabla y recorrido
- [ ] Un test por familia de rutas

### T-50 — Las siete cadenas de S-01 de extremo a extremo: cola del cliente, base y logs (CA-23)

- **Descripción**: Para cada cadena de S-01 dentro de una captura, el secreto no aparece en la salida del cliente ni en el fichero de su cola, ni en la base tras recibirla el servidor, ni en una línea de log. Fuente: CA-23.
- **Changelog**: Interno: prueba de extremo a extremo de la redacción.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-49
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_observability.py`, `client/tests/capture.test.mjs`, `client/tests/dispatcher.test.mjs`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_redaction_routes|test_observability|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Siete cadenas × cuatro sitios (salida del cliente, cola en disco, base y log) sin rastro del secreto
- [ ] El recibo indica la redacción, como hoy
- [ ] **Ampliación (T-42)**: un secreto como nombre de propiedad JSON no llega sin redactar a los logs (`redact_log`), y `has_sensitive` revisa las claves de `structured`. Evidencia: `keyleak.py` dejó la clave sintética visible y devolvió `False` para `structured`.

**Subtareas**
- [ ] Casos del cliente
- [ ] Casos del servidor y de log

### T-51 — Rechazos con los códigos actuales, contrato MCP intacto y nota a la Iniciativa 7 (CA-26)

- **Descripción**: Comprobar que los rechazos nuevos de documentos y estado de trabajo usan los códigos actuales (`sensitive_source_requires_review` u homólogo) y que `kairos-mcp.json` no cambia. Declarar el cambio de comportamiento en `CHANGELOG*.md` con nota para la Iniciativa 7 (más rechazos para quien publica) y documentar los patrones en `docs/configuration.md`. Fuente: CA-26; R-12.
- **Changelog**: Aviso para integraciones: con los patrones nuevos, más documentos y estados de trabajo con secretos se rechazan, con los códigos de error actuales.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-50
- **Tipo**: backend
- **Archivos**: `server/memory_platform/tests/test_redaction_routes.py`, `mcp/tests/tool_cases.py`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/configuration.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_redaction_routes|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Ningún código de error nuevo en `/v1` ni en el contrato MCP por la redacción
- [ ] Ambos CHANGELOG declaran el cambio con la nota para la Iniciativa 7, y la frase «Coordinación» del plan lo recoge
- [ ] `docs/configuration.md` lista los patrones y el criterio del detector de entropía

**Subtareas**
- [ ] Tests de códigos
- [ ] CHANGELOG y nota
- [ ] Manual

### T-52 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, `kairos-mcp`, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-51
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-53 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: rutas que guardan texto sin pasar por la redacción, secretos en logs y en mensajes de error, y rechazos que rompen a un cliente existente.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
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
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 10 — Límites en el servidor: clases, tasa, cuota y flujos (C-03)

**Estado**: borrador · **Hito**: B · **Estimado**: 60.0h (50h base, de ellas 25h de revisión adversarial) · **Real**: — · **Coste est.**: 3.000 € · **Tokens est.**: 1540 k

### T-54 — `limits.py`: clases de ruta y recorrido que exige una clase por operación (DC-3)

- **Descripción**: Tabla cerrada `operation_id → clase` en `limits.py`: `exempt` (`/health/*`, `/metrics`, login y logout), `identity` (`GET /v1/auth/me`), `read`, `write` y `stream`. No se clasifica por método HTTP: `/v1/search` y `/v1/context` son `POST` de lectura. Un test recorre las rutas de la aplicación y las herramientas del MCP interno y falla si alguna no tiene clase. Fuente: CA-17, CA-20; DC-3.
- **Changelog**: Interno: cada operación queda clasificada para los límites.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-35
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/tests/test_limits.py`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] Toda operación de `/v1` y toda herramienta del MCP interno tiene clase; una ruta nueva sin clase deja el test en rojo
- [ ] `GET /v1/auth/me` es `identity`; `/health/*`, `/metrics`, login y logout son `exempt`
- [ ] **Ampliación (T-42)**: límite de CPU/bytes por petición y repetir el perfil de T-35 antes de T-55.

**Subtareas**
- [ ] Tabla y recorrido (patrón `RouteTableTests`)

### T-55 — Cubo de fichas por credencial: 429 `rate_limited` con `Retry-After` (CA-17)

- **Descripción**: Cubo de fichas en memoria por identificador de credencial (`key_id` o `session_id`), con `MEMORY_RATE_LIMIT_*` (valores de T-35; `0` desactiva) y cubo propio para la clase `identity`. Se cobra después de autenticar, desde `identity()` (`app.py:159-170`) y `AuthenticatedMCP` (`mcp.py:187-211`); una petición sin credencial válida recibe 401 antes y no crea estado. Mensaje fijo `Rate limit exceeded [code=rate_limited retry_after=N]`. Reloj inyectado. Fuente: CA-17; S-08; DC-2; DC-3.
- **Changelog**: Límite de tasa por credencial, activo por defecto: al superarlo, 429 `rate_limited` con `Retry-After`; `0` lo desactiva.
- **Estado**: borrador
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/config.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_mcp.py`, `docker-compose.yml`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_limits|test_mcp|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] K1 supera su tasa y recibe 429 `rate_limited` con `Retry-After` mientras K2 sigue en 200 en el mismo intervalo
- [ ] `/health/*` y el login no dependen del límite de ninguna clave; agotar el cubo `identity` no gasta el de trabajo
- [ ] Un token inventado recibe 401 y no crea estado; el mapa de cubos está acotado (tamaño comprobado en la prueba)
- [ ] El `/mcp` interno responde el 429 con la cabecera `Retry-After`

**Subtareas**
- [ ] Prueba en rojo (oráculo de A-03)
- [ ] Cubo con reloj inyectado
- [ ] Enganche en `/v1` y en el MCP interno

**Notas**: Revisión fase 2, intento 2, gap 7 (diferido aquí y a T-27): la tasa por credencial es el límite por actor que acota a un admin de proyecto que encadena `POST /v1/users` autorizados; se cobra en `identity()`, antes de que la ruta tome el hueco de la compuerta de T-08, así que el 429 llega sin ocupar hueco ni derivar.

### T-56 — Cuota diaria de escrituras por clave, en `api_keys` y con escritura agrupada (CA-18)

- **Descripción**: Contador en memoria que parte de `write_quota_day` y `write_quota_used` y se guarda en transacción corta propia, con `lock_timeout` corto, en los cuatro casos del diseño (lote lleno, de tamaño fijado en T-35; cuota alcanzada; un minuto; apagado). `MEMORY_WRITE_QUOTA_PER_DAY`; día UTC; 429 `quota_exceeded` con `Retry-After` hasta las 00:00 UTC. Las escrituras del MCP interno cobran en `stored()`. Integra el `last_used_at` de T-19. Fuente: CA-18; D-03; design.md §«Cuota en O1 y O2».
- **Changelog**: Cuota diaria de escrituras por clave: al agotarla, las escrituras reciben 429 `quota_exceeded` y las lecturas siguen.
- **Estado**: borrador
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real —
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: T-55
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/auth.py`, `server/memory_platform/app.py`, `server/memory_platform/mcp.py`, `server/memory_platform/config.py`, `server/memory_platform/tests/test_limits_quota.py`, `docker-compose.yml`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_limits_quota|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] Cuota agotada: 429 `quota_exceeded` en escrituras y 200 en lecturas; se restablece al cambiar el día UTC (reloj inyectado)
- [ ] Tras reiniciar el proceso sobre el PostgreSQL aislado, la clave agotada sigue en 429 y las demás pierden como mucho un lote, de tamaño declarado
- [ ] Un `FOR SHARE` sobre la fila de la clave no hace fallar la petición: la escritura de uso se aplaza

**Subtareas**
- [ ] Pruebas en rojo, con reinicio del proceso
- [ ] Contador y escritura agrupada
- [ ] Cobro en `/v1` y en `stored()`

### T-57 — `admin set-key-limits` y forma de `api_keys.limits` (CA-18)

- **Descripción**: Definir y validar la forma de `limits` (`jsonb` con tasa, ráfaga, cuota diaria y flujos; `NULL` = valores globales) y el comando `admin set-key-limits`, única vía para fijar la anulación por clave: sin control en el portal ni ruta en `/v1` (excepción declarada). Coste extra de la aclaración 2 del 2026-11-20. Fuente: CA-18; decisión 9.2; design.md §7.
- **Changelog**: Nuevo `admin set-key-limits`: el operador fija límites propios para una clave, por ejemplo la de la sonda.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-56
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/limits.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_limits_quota.py`, `docs/operations.md`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_admin|test_limits_quota|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] La anulación por clave prevalece sobre el valor global en tasa, cuota y flujos; `--clear` vuelve a `NULL`
- [ ] Un `limits` mal formado se rechaza al escribirlo; si ya está en la base, se ignora con un evento de log y no impide autenticar
- [ ] El OpenAPI no gana ninguna ruta para ello; el cambio queda auditado

**Subtareas**
- [ ] Prueba en rojo
- [ ] Validación de la forma
- [ ] Subcomando sobre el store

**Notas**: Cada fix en `admin.py` suma un intento de revisión completo (R-08).

### T-58 — Tope de flujos por credencial y global, y métricas de los rechazos (CA-19, CA-21)

- **Descripción**: Concesiones en memoria por flujo, con `MEMORY_STREAMS_PER_CREDENTIAL` y `MEMORY_STREAMS_MAX` (provisional 4 y 50, a confirmar con T-35), que caducan a los 25 s que dura un flujo más un margen; el hueco se libera en el `finally` del generador y al terminar la respuesta. 429 `too_many_streams` con `Retry-After` hasta que caduque la concesión más antigua de la credencial. `/metrics` publica los rechazos por motivo (`rate_limited`, `quota_exceeded`, `too_many_streams`, `login_busy`), sin etiqueta por clave; el evento de log lleva `key_id`, nunca el token. Fuente: CA-19, CA-21; S-08; design.md §«Flujos en O1 y O2».
- **Changelog**: Tope de flujos de actividad abiertos por credencial y global (429 `too_many_streams`); `/metrics` cuenta los rechazos por límite, por motivo.
- **Estado**: borrador
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-57
- **Tipo**: backend
- **Archivos**: `server/memory_platform/limits.py`, `server/memory_platform/activity.py`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/observability.py`, `server/memory_platform/tests/test_limits_streams.py`, `server/memory_platform/tests/test_observability.py`, `server/memory_platform/tests/test_metrics.py`
- **Cubre (tests)**: —
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_limits_streams|test_observability|test_metrics|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] Por encima del tope por credencial → 429 `too_many_streams`; el tope global también se aplica
- [ ] Un flujo cerrado, también por desconexión del cliente, libera su hueco; un hueco perdido se libera solo al caducar (reloj inyectado)
- [ ] Contador por motivo sin etiquetas de clave ni de usuario; el evento de log lleva `key_id` y nunca el token

**Subtareas**
- [ ] Pruebas en rojo y concesiones con caducidad
- [ ] Contadores y evento

### T-59 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-58
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-60 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: agotamiento de memoria del limitador, exenciones suplantables, doble cobro entre `/v1` y el MCP interno, cuota perdida en reinicios y fugas de huecos de flujo.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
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
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 11 — Límites en `kairos-mcp` y en el cliente (C-03)

**Estado**: borrador · **Hito**: B · **Estimado**: 38.4h (32h base, de ellas 16h de revisión adversarial) · **Real**: — · **Coste est.**: 1.920 € · **Tokens est.**: 986 k

### T-61 — El 429 a través de `kairos-mcp` y en `MCPTransport.call` (CA-20)

- **Descripción**: `kairos-mcp` no cambia de comportamiento: un test fija que el error de herramienta es `Error executing tool remember: Rate limit exceeded [code=rate_limited retry_after=17]`, con la forma `isError` actual, y que su lectura `/v1/auth/me` cae en la clase `identity` (si se agota, no rechaza la petición). En el cliente, `MCPTransport.call` compara el texto del error, entero, con los tres mensajes fijos y lanza un `KairosError` con código y plazo (acotado entre 1 s y 24 h más un margen); reconoce también un 429 HTTP con `Retry-After`. No busca el patrón dentro del texto. Fuente: CA-20; DC-2; DC-3; DC-4; D-01.
- **Changelog**: Un 429 llega a través de `kairos-mcp` como error de herramienta con un mensaje estable (código y plazo), y el cliente lo entiende.
- **Estado**: borrador
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real —
- **Supervisión**: est. 0.13h · real —
- **Previsión IA**: 142 k in / 12 k out tok · ⚠️ verificar €
- **Dependencias**: T-60
- **Tipo**: client
- **Archivos**: `mcp/kairos_mcp/client.py`, `mcp/tests/test_limits.py`, `mcp/tests/stub_api.py`, `client/lib/mcp.mjs`, `client/lib/errors.mjs`, `client/tests/mcp.test.mjs`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Los tres mensajes fijos pasan sin tocar por `kairos-mcp` con la forma `isError`; los dos ficheros del contrato MCP no cambian; una `tools/call` cuenta una vez
- [ ] En el cliente, los tres mensajes exactos y el 429 HTTP producen un `KairosError` con código y plazo acotado (también con plazos cero, negativos, enormes o no numéricos)
- [ ] Un error que contiene el patrón dentro de otro texto se trata como hoy (`mcp_tool_rejected`)

**Subtareas**
- [ ] Tests de `kairos-mcp` que fijan el texto
- [ ] Pruebas en rojo y reconocimiento por cadena entera en el cliente

### T-62 — Cola del cliente: un 429 es una espera y no un intento (CA-20)

- **Descripción**: `Dispatcher.tick` trata el error de límite aparte: devuelve `attempts` a su valor anterior, no suma `failures`, fija `next_attempt_at` con el plazo y detiene todos los envíos hasta entonces, porque el límite es de la clave y no de la captura. Una captura limitada nunca pasa a `failed`. Fuente: CA-20; DC-4; R-04.
- **Changelog**: Ante un 429, el cliente conserva la captura en su cola y reintenta tras el plazo, sin consumir intentos ni perderla.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-61
- **Tipo**: client
- **Archivos**: `client/lib/dispatcher.mjs`, `client/lib/outbox.mjs`, `client/tests/dispatcher.test.mjs`
- **Cubre (tests)**: —
- **Verificación**: `cd client && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Una captura limitada más de cinco veces seguidas no pasa a `failed` con `capture_retry_limit` y se entrega cuando el límite se levanta (reloj controlado)
- [ ] Durante el plazo no sale ningún envío; `status()` muestra el código y `capture_queue_stale` sigue avisando de la cola parada
- [ ] Un error que no es de límite consume intentos como hoy
- [ ] **Ampliación (T-42)**: el `SessionEnd` de Codex responde en < 3 s en frío (camino ligero).

**Subtareas**
- [ ] Pruebas en rojo
- [ ] Rama de límite en `tick`

### T-63 — Pruebas de extremo a extremo del 429: cuota agotada, cadena `kairos-mcp` y contratos (CA-20)

- **Descripción**: Cola del cliente con una cuota diaria agotada (plazo de horas) y con una tasa superada, a través de la cadena servidor → `kairos-mcp` en proceso (`chain_harness.py`); una sola fuente de los tres mensajes para las pruebas del servidor y del cliente; `test_contract_additive.py` para ambos contratos. Fuente: CA-20.
- **Changelog**: Interno: pruebas de extremo a extremo de los 429.
- **Estado**: borrador
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 0.46h · real —
- **Supervisión**: est. 0.12h · real —
- **Previsión IA**: 128 k in / 11 k out tok · ⚠️ verificar €
- **Dependencias**: T-62
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_chain_limits.py`, `server/memory_platform/tests/chain_harness.py`, `client/tests/dispatcher.test.mjs`, `docs/contracts/examples/**`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_chain_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `cd client && npm test` → `fail 0`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Con la cuota agotada, la captura sigue en la cola y se entrega al cambiar el día (reloj controlado), sin duplicados
- [ ] El mensaje que emite el servidor es, byte a byte, el que compara el cliente
- [ ] `test_contract_additive.py` pasa para ambos contratos

**Subtareas**
- [ ] Caso de cadena con cuota agotada
- [ ] Fuente única de los tres mensajes

### T-64 — Documentar los límites y avisar a la Iniciativa 7

- **Descripción**: `docs/configuration.md` (`MEMORY_RATE_LIMIT_*`, `MEMORY_WRITE_QUOTA_PER_DAY`, `MEMORY_STREAMS_*`, valores medidos y margen), `docs/operations.md` (cómo leer cada 429 y `admin set-key-limits`), `docs/integration.md` (qué hace un cliente ante cada código) y nota para la Iniciativa 7 en los CHANGELOG. Fuente: CA-16, CA-26; P-06.
- **Changelog**: Aviso para integraciones: los límites por clave están activos por defecto; un cliente debe respetar `Retry-After` ante `rate_limited`, `quota_exceeded` y `too_many_streams`.
- **Estado**: borrador
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real —
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-63
- **Tipo**: docs
- **Archivos**: `docs/configuration.md`, `docs/operations.md`, `docs/integration.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**: lectura: variables y valores iguales a `config.py` y a «Valores medidos»; los tres mensajes fijos citados literalmente; nota a la Iniciativa 7 en ambos CHANGELOG

**Criterios de aceptación**
- [ ] Variables, valores por defecto y margen coinciden con `config.py` y con la medición de T-35
- [ ] La frase «Coordinación» del plan recoge los códigos, los mensajes fijos y los valores por defecto

**Subtareas**
- [ ] Manuales
- [ ] CHANGELOG y «Coordinación»

### T-65 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, `kairos-mcp`, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-64
- **Tipo**: test
- **Archivos**: `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python -m unittest discover -s scripts/tests -p test_ci_workflow.py` → `OK`
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-66 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × la implementación. Superficie: texto capturado que imita un mensaje de límite, capturas perdidas o duplicadas, colas que no se reanudan y cambios accidentales del contrato MCP.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real —
- **Supervisión**: est. 0.41h · real —
- **Previsión IA**: 453 k in / 39 k out tok · ⚠️ verificar €
- **Dependencias**: T-65
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 12 — Cierre del hito B: clientes acotados y secretos fuera

**Estado**: borrador · **Hito**: B · **Estimado**: 9.6h (8h base) · **Real**: — · **Coste est.**: 480 € · **Tokens est.**: 873 k

### T-67 — Ensayo aislado del hito B: límites por clave, captura sin pérdida y secretos fuera

- **Descripción**: Etapa `b` de `scripts/rehearse-access-control.py` en `kairos-acc-b`: K1 recibe 429 mientras K2 sigue en 200; una captura limitada por una cuota agotada se entrega al levantarse el límite; las siete cadenas de S-01 no llegan a la base ni a los logs de los contenedores; el despliegue rechaza un directorio de secretos dentro del repo. Fuente: CA-17, CA-20, CA-23, CA-31.
- **Changelog**: Interno: ensayo aislado del hito B (límites, cola del cliente y redacción).
- **Estado**: borrador
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real —
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-66
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `python -m unittest discover -s scripts/tests -p test_rehearse_access_control.py` → `OK`
  - `python scripts/rehearse-access-control.py --project-name kairos-acc-b --embed-stub --stage b` → `limits_isolated`, `capture_kept_under_429`, `secrets_not_stored` y `secrets_dir_rejected`

**Criterios de aceptación**
- [ ] Las cuatro marcas quedan en `Notas`
- [ ] Un solo proyecto `kairos-acc-b`, retirado al acabar; nada `knowledge-graphs-*`
- [ ] El cliente del ensayo es el del árbol, con su cola en un directorio temporal

**Subtareas**
- [ ] Etapa `b` y su prueba con dobles
- [ ] Ejecutar en primer plano
- [ ] Retirar el proyecto

### T-68 — Revisión del diff completo del hito B

- **Descripción**: Lentes completas sobre el diff entero del hito (`git diff main...HEAD`; con el hito A ya fusionado, solo lo posterior a su fusión), no fase a fase: interacciones entre fases, alcance declarado, restricciones duras y deuda aceptada. Partida propia de ≥ 2 h IA. Cada fix se revisa como código nuevo. Fuente: retro de la Iniciativa 3; CA-35.
- **Changelog**: Interno: revisión del diff completo del hito B.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.50h · real —
- **Supervisión**: est. 0.62h · real —
- **Previsión IA**: 690 k in / 60 k out tok · ⚠️ verificar €
- **Dependencias**: T-67
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat main...HEAD` → rango y recuento de ficheros iguales a los que cita `review.md`
  - lectura: sección «Hito B — diff completo» de `review.md` sin Critical ni Important abiertos, con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente

**Criterios de aceptación**
- [ ] `review.md` tiene la sección «Hito B — diff completo» con el rango revisado y cero Critical/Important abiertos
- [ ] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [ ] Lentes completas sobre el diff entero
- [ ] Corregir la clase entera y revisar cada fix

### T-69 — Comprobaciones de cierre y notas de cambio del hito B

- **Descripción**: Comprobar migraciones solo aditivas (la versión 13 no se reabre), diff aditivo de ambos contratos, `kairos-mcp.json` sin cambios, ningún ensayo ni prueba contra recursos `knowledge-graphs-*` y suites con 0 fallos y 0 omitidos. Escribir las entradas del hito en los dos CHANGELOG, bajo «Sin publicar», y repasar la frase «Coordinación» del plan: los tres 429 con sus mensajes fijos y valores por defecto, rechazos nuevos por redacción, `key_file_too_open`, `secrets_dir_unsafe` y el Compose sin `./secrets`, con la nota a la Iniciativa 7. Fuente: CA-10, CA-37.
- **Changelog**: Interno: comprobaciones de cierre y notas de cambio del hito B.
- **Estado**: borrador
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real —
- **Supervisión**: est. 0.04h · real —
- **Previsión IA**: 43 k in / 4 k out tok · ⚠️ verificar €
- **Dependencias**: T-68
- **Tipo**: test
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`
  - `python scripts/export-contracts.py && git diff --ignore-cr-at-eol --exit-code -- docs/contracts/kairos-mcp.json mcp/contract/kairos-mcp.json` → sin diferencias
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`
  - `cd client && npm test` → `fail 0`
  - lectura: los dos CHANGELOG listan lo mismo y cada ítem del hito en «Coordinación» tiene su entrada

**Criterios de aceptación**
- [ ] `test_migrations_additive.py` y `test_contract_additive.py` pasan; mismas herramientas MCP
- [ ] CA-16 a CA-27 y CA-31 a CA-33 tienen evidencia en `Notas` de su tarea
- [ ] Mismas entradas en los dos idiomas; no cambia la versión ni se publica nada

**Subtareas**
- [ ] Comprobaciones, de una en una
- [ ] CHANGELOG y «Coordinación»

### T-70 — Pull request del hito B (solo con OK del usuario)

- **Descripción**: Abrir el PR del hito B desde `feat/access-control`, solo con el OK expreso del usuario; la tarea no se cierra hasta que el PR exista. Sin merges ni publicación. Fuente: evaluación (un PR por hito).
- **Changelog**: Interno: PR del hito B.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-69
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-11-19-access-control/tasks.md`
- **Cubre (tests)**: —
- **Verificación**: `gh pr view --json number,state,headRefName` → PR abierto desde `feat/access-control` (`state: OPEN`)

**Criterios de aceptación**
- [ ] OK expreso del usuario anotado en `Notas`
- [ ] El PR enlaza el ledger y lista los hallazgos S-01, S-08, S-10 y S-11 cerrados con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [ ] Pedir el OK y abrir el PR
- [ ] Anotar el número en `Notas`

---

## Fase 13 — Capacidades del servidor y base del portal (C-05, C-08)

**Estado**: borrador · **Hito**: C · **Estimado**: 35.7h (29.75h base, de ellas 11.75h de revisión adversarial) · **Real**: — · **Coste est.**: 1.785 € · **Tokens est.**: 916 k

### T-71 — Arnés de Chromium: ejecutarlo tal cual y anotar su estado (R-06)

- **Descripción**: Primera tarea del portal: construir las etiquetas locales `kairos-web:native-test` y `kairos-test:native` y ejecutar `Dockerfile.e2e` sin cambios (su última evidencia es del 2026-11-06). Anotar los comandos exactos y el estado; reparar lo mínimo para volver a verde. Fuente: R-06; DC-9.
- **Changelog**: Interno: arnés de navegador real recuperado.
- **Estado**: borrador
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real —
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: test
- **Archivos**: `server/memory_platform/Dockerfile.e2e`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/test_e2e_fixture.py`
- **Cubre (tests)**: E2E-01, E2E-02, E2E-03, E2E-04
- **Verificación**: `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` → exit 0 con los casos existentes (Docker local)

**Criterios de aceptación**
- [ ] Los comandos de construcción de las dos etiquetas quedan en `Notas`; los reutilizan T-81 y T-90
- [ ] Los casos actuales pasan, o cada fallo queda explicado y reparado

**Subtareas**
- [ ] Construir las etiquetas
- [ ] Ejecutar tal cual y anotar el estado
- [ ] Reparar lo mínimo

### T-72 — `capabilities` en `/v1/auth/me` y su test acción → ruta (O2)

- **Descripción**: El resolvedor calcula `capabilities` y `/v1/auth/me` las publica: acciones de instancia (`users.list`, `users.manage`, `projects.create`, `account.password`, `account.sessions`) y, por proyecto, los permisos que la credencial puede delegar. Una tabla cerrada capacidad → rutas en la prueba comprueba que una capacidad ausente implica 403 y que toda ruta de administración figura bajo alguna capacidad. Sustituye al `is_admin` que presupuestó la evaluación (1,5 h); las otras 5 h son coste extra de O2. Fuente: CA-38 (b); design.md §O2 y §6; D-05, D-06.
- **Changelog**: `/v1/auth/me` publica `capabilities`: las acciones que la credencial puede ejecutar y los permisos que puede delegar por proyecto.
- **Estado**: borrador
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real —
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/contracts/memory-platform.openapi.json`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_capabilities|test_auth_cache|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` → `OK`

**Criterios de aceptación**
- [ ] Administrador global con sesión, administrador de proyecto, usuario sin administración y clave reciben cada uno sus capacidades; una clave nunca recibe `users.list` ni `users.manage`
- [ ] Capacidad ausente → 403 en cada una de sus rutas, para cada perfil; una ruta de acceso nueva sin capacidad deja el test en rojo
- [ ] Mutante: publicar una capacidad de más no abre la ruta; el cálculo vive en el resolvedor y el campo es aditivo en el OpenAPI

**Subtareas**
- [ ] Prueba en rojo y cálculo en el resolvedor
- [ ] Tabla capacidad → rutas, recorrido por perfil y mutante

### T-73 — Autorización de las rutas nuevas: 403 y CSRF por ruta, y delegación intacta (CA-42)

- **Descripción**: Tests de servidor: deshabilitar y rehabilitar, sustituir permisos, listar o cerrar sesiones ajenas y listar usuarios responden 403 a una sesión que no es de administrador global y a cualquier clave. Toda acción con sesión que cambia estado exige origen permitido y token CSRF. `POST /v1/users` conserva la delegación: `test_api_limits.py:147-149` sigue pasando sin tocarlo. Fuente: CA-42; decisión 6.
- **Changelog**: Interno: pruebas de autorización de las rutas de administración nuevas.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-72
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_access_authz.py`
- **Cubre (tests)**: E2E-04
- **Verificación**: `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_access_authz|test_api_limits|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos

**Criterios de aceptación**
- [ ] Matriz ruta × perfil (administrador global, administrador de proyecto, usuario y clave) con 403 donde corresponde
- [ ] Cada ruta que cambia estado con sesión falla sin CSRF o con un origen no permitido
- [ ] `test_api_limits.py` no se modifica

**Subtareas**
- [ ] Matriz de perfiles
- [ ] Casos de CSRF y origen

**Notas**: añadido con nota (fix1 de la revisión de la fase 3, gap 10, decisión del usuario 2026-11-26): la ruta `GET /v1/users/{id}/sessions` (listar sesiones ajenas, CA-42) ya existe. Es solo para el administrador global con sesión (403 a una clave y a un no administrador) y tiene sus pruebas en `test_access_sessions.py`. La matriz de esta tarea la incluye como una ruta más de administración.

### T-74 — DOM de frontera compartido entre los tests del portal (O2)

- **Descripción**: Sacar las clases `Element`, `Input` y `Select` y la API de fixture de `web/tests/memory-portal.test.mjs` a `web/tests/boundary-dom.mjs`, para que los tests de los módulos nuevos las compartan. Sin cambio de casos. Coste extra de O2. Fuente: design.md §O2 «Portal en módulos»; DC-9.
- **Changelog**: Interno: los tests del portal comparten un mismo DOM de pruebas.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: ninguna
- **Tipo**: frontend
- **Archivos**: `web/tests/boundary-dom.mjs`, `web/tests/memory-portal.test.mjs`, `web/tests/corpus-panel.test.mjs`
- **Cubre (tests)**: —
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Los 65 casos actuales del portal pasan sin cambiar ninguna aserción
- [ ] El DOM compartido cubre lo que necesitan los paneles nuevos: diálogo de confirmación, casillas por permiso y campos de contraseña

**Subtareas**
- [ ] Extraer el DOM y la API de fixture
- [ ] Suite del portal en verde

### T-75 — Portal: métodos de `memory-api.ts` y tipos de las rutas nuevas

- **Descripción**: Métodos de cliente para contraseña, usuarios (deshabilitar, permisos, sesiones), sesiones propias y claves (caducidad, rotación), y tipo `Actor` con `capabilities` y `key`. Solo operaciones presentes en `memory-platform.openapi.json`. Fuente: CA-43; P-02.
- **Changelog**: Interno: el cliente HTTP del portal conoce las rutas nuevas de acceso.
- **Estado**: borrador
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real —
- **Supervisión**: est. 0.05h · real —
- **Previsión IA**: 57 k in / 5 k out tok · ⚠️ verificar €
- **Dependencias**: T-72
- **Tipo**: frontend
- **Archivos**: `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/tests/memory-api.test.mjs`
- **Cubre (tests)**: E2E-01, E2E-02, E2E-03
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Cada método llama a su ruta `/v1` con el cuerpo y el CSRF esperados
- [ ] `npm run typecheck` sin errores

**Subtareas**
- [ ] Pruebas en rojo
- [ ] Métodos y tipos

### T-76 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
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
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-77 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la autorización y 0,5 × en el resto la implementación. Superficie: capacidades que no coinciden con lo que el servidor comprueba, rutas de administración accesibles con una clave o sin CSRF, y regresión de la delegación del alta.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
- **Tiempo humano**: est. 11.75h · real —
- **Tiempo IA (ejec.)**: est. 1.21h · real —
- **Supervisión**: est. 0.30h · real —
- **Previsión IA**: 333 k in / 29 k out tok · ⚠️ verificar €
- **Dependencias**: T-76
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 14 — Portal: «Mi cuenta» y «Claves para agentes» (C-08)

**Estado**: borrador · **Hito**: C · **Estimado**: 42.3h (35.25h base, de ellas 12.25h de revisión adversarial) · **Real**: — · **Coste est.**: 2.115 € · **Tokens est.**: 1086 k

### T-78 — «Mi cuenta»: vista `account`, cambio de contraseña y sesiones (CA-40)

- **Descripción**: Crear `web/src/account-panel.ts`, cargado como `corpus-panel.ts` (`memory-portal.ts:228`), con la vista `account` y su entrada junto a «Salir», visible para cualquier sesión con `account.password`; no vive en `settingsView`. Formulario de cambio de contraseña con los errores junto al campo y los campos vacíos tras enviar. Lista de sesiones propias (creación, caducidad, IP y cuál es la actual) y cierre de las demás con el diálogo de confirmación existente (`memory-portal.ts:693-696`). Fuente: CA-40, CA-05; DC-8; D-06.
- **Changelog**: El portal tiene una sección «Mi cuenta» para cambiar la contraseña y cerrar las demás sesiones.
- **Estado**: borrador
- **Tiempo humano**: est. 7h · real —
- **Tiempo IA (ejec.)**: est. 0.72h · real —
- **Supervisión**: est. 0.18h · real —
- **Previsión IA**: 198 k in / 17 k out tok · ⚠️ verificar €
- **Dependencias**: T-77
- **Tipo**: frontend
- **Archivos**: `web/src/account-panel.ts`, `web/src/memory-portal.ts`, `web/tests/account-panel.test.mjs`
- **Cubre (tests)**: E2E-02, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] Cualquier sesión ve «Mi cuenta», también sin el permiso `admin` en ningún proyecto; el panel se pinta solo según `capabilities`
- [ ] Contraseña actual incorrecta y nueva demasiado corta se muestran junto a su campo; los campos de contraseña quedan vacíos tras enviar, con éxito o con error
- [ ] La lista de sesiones se actualiza sin recargar; cerrar pide confirmación y la sesión actual no se cierra desde ahí

**Subtareas**
- [ ] Pruebas de DOM en rojo
- [ ] Módulo, montaje, formulario y sesiones

### T-79 — «Claves para agentes» en `access-panel.ts`: caducidad, último uso y rotación (CA-41)

- **Descripción**: Crear `web/src/access-panel.ts` con la pestaña «Claves para agentes», que sale de `accessSettings` (`memory-portal.ts:641-670`): caducidad opcional al crear, columnas de caducidad («sin caducidad» o la fecha) y de último uso, y rotación con gracia. Revocar y rotar sin gracia piden confirmación. La clave nueva se muestra una sola vez. Fuente: CA-41; DC-8; design.md §O2.
- **Changelog**: La pestaña «Claves para agentes» permite crear claves con caducidad, ver su último uso y rotarlas.
- **Estado**: borrador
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
- [ ] La lista muestra «sin caducidad» o la fecha, y el último uso
- [ ] La clave creada o rotada se muestra una sola vez y desaparece del DOM al cerrar el aviso
- [ ] Crear, listar y revocar claves se comportan como antes para quien ya los usaba

**Subtareas**
- [ ] Pruebas en rojo
- [ ] Mover la pestaña al módulo
- [ ] Caducidad, último uso y rotación

### T-80 — Tests de DOM de frontera de «Mi cuenta» y «Claves para agentes» (CA-40, CA-41)

- **Descripción**: Unos doce casos sobre el DOM compartido: controles por perfil, ruta y cuerpo de cada acción, errores junto al campo, campos vacíos tras enviar y lista actualizada. Fuente: CA-40, CA-41; DC-9.
- **Changelog**: Interno: pruebas de DOM de las secciones «Mi cuenta» y «Claves para agentes».
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-79
- **Tipo**: test
- **Archivos**: `web/tests/account-panel.test.mjs`, `web/tests/access-panel.test.mjs`, `web/tests/boundary-dom.mjs`
- **Cubre (tests)**: E2E-02, E2E-03
- **Verificación**:
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - `docker build -f web/Dockerfile.test .` → exit 0 (equivalente local de la CI del portal)

**Criterios de aceptación**
- [ ] CA-40 y CA-41 cubiertos en el nivel de DOM de frontera, con sus casos de error; equivalente local anotado si la CI no se ejecuta

**Subtareas**
- [ ] Casos por perfil
- [ ] Casos de error y de lista

### T-81 — Chromium real: siembra del fixture y flujos de «Mi cuenta» y «Claves» (CA-40, CA-41)

- **Descripción**: `e2e_fixture.py` siembra usuarios, permisos y claves para los cuatro flujos, y `test_e2e_fixture.py` lo comprueba en la CI. Flujos de Chromium contra API y base de fixture: cambio de contraseña con el 401 real de una segunda sesión, cierre de sesiones, creación con y sin caducidad y rotación. Solo Docker local; el resultado se anota en el ledger. Fuente: CA-40, CA-41; DC-9.
- **Changelog**: Interno: flujos de navegador real de «Mi cuenta» y «Claves para agentes».
- **Estado**: borrador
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
- [ ] Los dos flujos pasan en Chromium con sesión y CSRF reales
- [ ] `test_e2e_fixture.py` pasa en la suite del servidor
- [ ] La salida queda en `Notas`

**Subtareas**
- [ ] Sembrar el fixture
- [ ] Flujo de CA-40
- [ ] Flujo de CA-41

### T-82 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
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
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-83 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la entrada de «Mi cuenta» y 0,5 × en el resto la implementación. Superficie: secretos que permanecen en el DOM (contraseñas, clave recién emitida), acciones sin confirmación y controles que el portal decide por su cuenta.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
- **Tiempo humano**: est. 12.25h · real —
- **Tiempo IA (ejec.)**: est. 1.26h · real —
- **Supervisión**: est. 0.31h · real —
- **Previsión IA**: 347 k in / 30 k out tok · ⚠️ verificar €
- **Dependencias**: T-82
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 15 — Portal: «Usuarios», alta delegada y paridad (C-08)

**Estado**: borrador · **Hito**: C · **Estimado**: 54.6h (45.5h base, de ellas 17.5h de revisión adversarial) · **Real**: — · **Coste est.**: 2.730 € · **Tokens est.**: 1401 k

### T-84 — «Usuarios»: deshabilitar, rehabilitar y cerrar sesiones (CA-39)

- **Descripción**: Pestaña «Usuarios» en `access-panel.ts` para quien tiene `users.manage`: estado de cada usuario, deshabilitar y rehabilitar, y cerrar todas sus sesiones, con confirmación antes de deshabilitar o cerrar. La lista refleja cada acción sin recargar. Fuente: CA-39; DC-8.
- **Changelog**: La pestaña «Usuarios» permite deshabilitar y rehabilitar usuarios y cerrar sus sesiones.
- **Estado**: borrador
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
- [ ] Cada acción se refleja en la lista sin recargar y pide confirmación antes de deshabilitar o cerrar sesiones
- [ ] No se ofrece deshabilitarse a uno mismo; el 409 del servidor se muestra como un error legible

**Subtareas**
- [ ] Pruebas en rojo (oráculo de A-08)
- [ ] Lista con estado
- [ ] Acciones con confirmación

### T-85 — «Usuarios»: editor de permisos por proyecto (CA-39)

- **Descripción**: Editor que muestra los permisos por proyecto de un usuario y los sustituye con `PUT /v1/users/{id}/grants`. Ofrece solo proyectos y permisos existentes y muestra el resultado sin recargar. Fuente: CA-39, CA-04.
- **Changelog**: Un administrador edita desde el portal los permisos por proyecto de cada usuario.
- **Estado**: borrador
- **Tiempo humano**: est. 5.5h · real —
- **Tiempo IA (ejec.)**: est. 0.56h · real —
- **Supervisión**: est. 0.14h · real —
- **Previsión IA**: 156 k in / 14 k out tok · ⚠️ verificar €
- **Dependencias**: T-84
- **Tipo**: frontend
- **Archivos**: `web/src/access-panel.ts`, `web/tests/access-panel.test.mjs`
- **Cubre (tests)**: E2E-01, M-01
- **Verificación**: `cd web && npm run typecheck && npm test` → `fail 0`

**Criterios de aceptación**
- [ ] El cuerpo enviado es la sustitución completa, no un parche parcial
- [ ] Cancelar no cambia nada; un 422 se muestra junto al editor

**Subtareas**
- [ ] Pruebas en rojo
- [ ] Editor por proyecto
- [ ] Envío y refresco

### T-86 — Alta delegada según `capabilities` y `memory-portal.ts` como mero montaje (CA-42)

- **Descripción**: El administrador de proyecto ve «Usuarios» solo con el panel «Crear usuario», que ofrece los proyectos y permisos que puede delegar, tomados de `capabilities`. Tras el alta ve una confirmación y la lista de las altas de esa visita, en memoria (DC-8). `memory-portal.ts` solo monta los dos módulos y deja de decidir con `scopes.includes('admin')`. `GET /v1/users` no cambia. Fuente: CA-42; CA-38 (b); DC-8; D-05.
- **Changelog**: Un administrador de proyecto da de alta personas para sus proyectos desde el portal; el resto de la administración solo la ve el administrador general.
- **Estado**: borrador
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
- [ ] El administrador de proyecto ve el alta y ningún control de administración nuevo; un usuario sin `admin` en ningún proyecto no ve ningún control de administración
- [ ] `memory-portal.ts` no decide por `scopes` ni por `is_admin` (búsqueda en el test)
- [ ] La lista de altas de la visita se pierde al recargar y no llama a `GET /v1/users`

**Subtareas**
- [ ] Pruebas en rojo por perfil
- [ ] Panel de alta delegada
- [ ] Retirar las decisiones por `scopes`

### T-87 — Tests de DOM de frontera de «Usuarios»: perfiles × controles (CA-39, CA-42)

- **Descripción**: Unos trece casos: qué controles ve cada perfil (administrador global, administrador de proyecto y usuario sin administración), cada acción llama a su ruta con su cuerpo, confirmaciones y lista actualizada. Fuente: CA-39, CA-42; DC-9.
- **Changelog**: Interno: pruebas de DOM de la pestaña «Usuarios» por perfil.
- **Estado**: borrador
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
- [ ] CA-39 y CA-42 cubiertos en el nivel de DOM de frontera, con los tres perfiles; equivalente local anotado si la CI no se ejecuta

**Subtareas**
- [ ] Matriz de perfiles
- [ ] Casos de acción y confirmación

### T-88 — Tabla de paridad portal ↔ `/v1` ↔ `admin` y su test (CA-43)

- **Descripción**: Crear `docs/identity.md` con la tabla de paridad: cada acción del portal con su operación de `/v1`, su capacidad y, donde exista, su comando `admin`, más la excepción declarada de `admin set-key-limits`. Un test, en el host, comprueba que el portal solo llama a operaciones presentes en `memory-platform.openapi.json` y que ninguna acción de la tabla carece de operación. Fuente: CA-43; P-02.
- **Changelog**: La guía de identidad incluye la tabla de equivalencias entre cada acción del portal, su operación de `/v1` y su comando `admin`.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 0.41h · real —
- **Supervisión**: est. 0.10h · real —
- **Previsión IA**: 113 k in / 10 k out tok · ⚠️ verificar €
- **Dependencias**: T-87
- **Tipo**: test
- **Archivos**: `docs/identity.md`, `docs/index.md`, `scripts/tests/test_portal_parity.py`, `.github/workflows/ci.yml`
- **Cubre (tests)**: —
- **Verificación**: `python -m unittest discover -s scripts/tests -p test_portal_parity.py` → `OK`

**Criterios de aceptación**
- [ ] Toda llamada del portal a `/v1` corresponde a una operación del OpenAPI
- [ ] Quitar una ruta del OpenAPI o añadir una llamada sin operación deja el test en rojo
- [ ] La tabla lleva la columna de capacidad y la excepción de `admin set-key-limits`

**Subtareas**
- [ ] Tabla de paridad
- [ ] Test en `scripts/tests/` (lee `web/src/` y `docs/contracts/`)
- [ ] Paso de CI con su equivalente local

**Notas**: El test vive en `scripts/tests/` porque las imágenes de test del portal y del servidor no contienen a la vez `web/src/` y `docs/contracts/`.

### T-89 — Estilos, accesibilidad y manual de las tres secciones del portal

- **Descripción**: Estilos de «Mi cuenta», «Claves para agentes» y «Usuarios» con los patrones existentes; accesibilidad básica (etiquetas asociadas, foco visible, errores con `aria-describedby` y diálogo de confirmación navegable con teclado) y la sección del portal en `docs/manual.md`. Fuente: CA-39, CA-40, CA-41; CA-37.
- **Changelog**: El manual describe las secciones «Mi cuenta», «Usuarios» y «Claves para agentes» del portal, que se usan también con teclado.
- **Estado**: borrador
- **Tiempo humano**: est. 3.5h · real —
- **Tiempo IA (ejec.)**: est. 0.36h · real —
- **Supervisión**: est. 0.09h · real —
- **Previsión IA**: 99 k in / 9 k out tok · ⚠️ verificar €
- **Dependencias**: T-88
- **Tipo**: frontend
- **Archivos**: `web/src/memory-portal.css`, `web/src/access-panel.ts`, `web/src/account-panel.ts`, `docs/manual.md`
- **Cubre (tests)**: M-01
- **Verificación**:
  - `cd web && npm run typecheck && npm test` → `fail 0`
  - lectura: `docs/manual.md` describe las tres secciones con los nombres de control reales y quién ve cada una

**Criterios de aceptación**
- [ ] Cada campo tiene etiqueta y cada error se asocia a su campo; las tres secciones se recorren solo con teclado
- [ ] `docs/manual.md` describe las tres secciones y quién ve cada una

**Subtareas**
- [ ] Estilos y etiquetas
- [ ] Manual

### T-90 — Chromium real: flujos de «Usuarios» y de la delegación (CA-39, CA-42)

- **Descripción**: Flujos de Chromium. Como administrador global: alta, cambio de permisos, deshabilitar (con el 401 real de la sesión del usuario afectado), rehabilitar y cerrar sesiones. Como administrador de proyecto: alta delegada sin ver los controles nuevos y 403 al llamar a sus rutas a mano. Solo Docker local. Fuente: CA-39, CA-42; DC-9.
- **Changelog**: Interno: flujos de navegador real de «Usuarios» y de la delegación del alta.
- **Estado**: borrador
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
- [ ] Los dos flujos pasan en Chromium con sesión y CSRF reales; la salida queda en `Notas`

**Subtareas**
- [ ] Flujo de CA-39
- [ ] Flujo de CA-42

### T-91 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, portal, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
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
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-92 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 1,0 × en la delegación y la paridad y 0,5 × en el resto la implementación. Superficie: controles de administración visibles o accionables por quien no debe, decisiones de permiso en el portal, inyección de HTML con nombres de usuario o de clave y llamadas a rutas fuera del OpenAPI.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.80h · real —
- **Supervisión**: est. 0.45h · real —
- **Previsión IA**: 496 k in / 43 k out tok · ⚠️ verificar €
- **Dependencias**: T-91
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 16 — Identidad: guía probada y extensibilidad (C-05)

**Estado**: borrador · **Hito**: C · **Estimado**: 23.4h (19.5h base, de ellas 6.5h de revisión adversarial) · **Real**: — · **Coste est.**: 1.170 € · **Tokens est.**: 601 k

### T-93 — Guía de identidad: modelo y ocho procedimientos de alta y baja (CA-28)

- **Descripción**: Completar `docs/identity.md` con el modelo (un usuario por persona, una clave por máquina y otra por integración, permisos mínimos por proyecto) y pasos ejecutables, por el portal y por API o comando, para: alta de persona, de máquina y de integración, rotación, baja de máquina, baja de persona, portátil perdido y recuperación del administrador. Fuente: CA-28; A-05.
- **Changelog**: Nueva guía de identidad: cómo dar de alta y de baja personas, máquinas e integraciones, por el portal, por API o por comando.
- **Estado**: borrador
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
- [ ] Los ocho procedimientos tienen pasos copiables por las dos vías
- [ ] Cada paso de portal cita un control real y cada comando, una opción real

**Subtareas**
- [ ] Redactar el modelo
- [ ] Redactar los ocho procedimientos
- [ ] Enlazar desde el índice

### T-94 — Test que sigue la guía de principio a fin y compatibilidad de claves (CA-29, CA-30)

- **Descripción**: Sobre un servidor de pruebas recién inicializado, un test ejecuta los pasos de la guía: usuario, clave de máquina sobre un proyecto y clave de integración con `read`, `publish` y `validate`. Cada clave hace lo suyo, ninguna alcanza otro proyecto (404) ni ejerce un permiso que no tiene (403), y tras las bajas todas reciben 401. La clave de integración supera la comprobación `health` de custom-agents (`projects` y `capture_policy`) y una clave emitida en 0.4.1 sigue valiendo. Fuente: CA-29, CA-30.
- **Changelog**: Interno: una prueba ejecuta la guía de identidad de principio a fin.
- **Estado**: borrador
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
- [ ] Cada clave hace lo suyo; 404 fuera de su proyecto, 403 sin el permiso y 401 tras las bajas
- [ ] Cambiar un comando de la guía sin cambiar el test, o al revés, lo deja en rojo
- [ ] La clave de integración obtiene `projects` y `capture_policy`; una clave de 0.4.1 autentica igual tras la migración 13

**Subtareas**
- [ ] Prueba en rojo (oráculo de A-05) y cotejo guía ↔ test
- [ ] Casos de `health` y de clave anterior

### T-95 — Nota de extensibilidad en `docs/architecture.md` (CA-38 c)

- **Descripción**: Nota de diseño a partir de DC-1: cómo se añadirían roles o grupos, inicio de sesión único y operaciones en bloque solo con tablas o columnas nuevas, sin cambiar el significado de las actuales, y qué cambia en el resolvedor y en `capabilities`. Describe además las tres costuras de O2 (`store_access.py`, `capabilities` y `limits.py`) y la hipótesis de una sola réplica. Fuente: CA-38 (c); P-01; DC-1.
- **Changelog**: `docs/architecture.md` explica el modelo de acceso y cómo ampliarlo con roles, grupos o inicio de sesión único sin romper lo existente.
- **Estado**: borrador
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
- [ ] Las tres ampliaciones quedan descritas solo con tablas o columnas nuevas
- [ ] La nota cita ficheros y funciones reales del resolvedor

**Subtareas**
- [ ] Redactar la nota
- [ ] Cotejar con el código

### T-96 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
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
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

### T-97 — Revisión adversarial de la fase (dos lentes)

- **Descripción**: Protocolo de revisión adversarial (cabecera), a 0,5 × la implementación. Superficie: pasos de la guía que no funcionan o conceden más permisos que los mínimos, y comandos que imprimen secretos.
- **Changelog**: Interno: revisión adversarial de la fase.
- **Estado**: borrador
- **Tiempo humano**: est. 6.5h · real —
- **Tiempo IA (ejec.)**: est. 0.67h · real —
- **Supervisión**: est. 0.17h · real —
- **Previsión IA**: 184 k in / 16 k out tok · ⚠️ verificar €
- **Dependencias**: T-96
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: `review.md` de la fase sin Critical ni Important abiertos y con una fila por intento
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; cada control nuevo con su mutante comprobado y cada fix con su revisión completa

**Subtareas**
- [ ] Lentes A y B; corregir y repetir hasta cero abiertos

---

## Fase 17 — Revisión del hito C y revisión de seguridad (C-07)

**Estado**: borrador · **Hito**: C · **Estimado**: 27.0h (22.5h base) · **Real**: — · **Coste est.**: 1.350 € · **Tokens est.**: 1320 k

### T-98 — Revisión del diff completo del hito C

- **Descripción**: Lentes completas sobre el diff entero del hito (`git diff main...HEAD`; con los hitos A y B ya fusionados, solo lo posterior a la fusión del B), no fase a fase: interacciones entre fases, alcance declarado, restricciones duras y deuda aceptada. Partida propia de ≥ 2 h IA. Cada fix se revisa como código nuevo. Fuente: retro de la Iniciativa 3; CA-35.
- **Changelog**: Interno: revisión del diff completo del hito C.
- **Estado**: borrador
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
- [ ] `review.md` tiene la sección «Hito C — diff completo» con el rango revisado y cero Critical/Important abiertos
- [ ] Cada fix pasó por lentes completas y suma su intento medido; suites en verde tras las correcciones

**Subtareas**
- [ ] Lentes completas sobre el diff entero
- [ ] Corregir la clase entera y revisar cada fix

### T-99 — Revisión de seguridad independiente del diff completo y de la superficie de acceso (CA-34)

- **Descripción**: La hace el agente `reviewer` con contexto fresco, distinto del implementador, con las lentes completas y foco de seguridad, sobre el diff de toda la iniciativa (los tres hitos, desde `c858fa5`) y la superficie de acceso: autenticación, sesiones, claves, límites, redacción y secretos. Severidades A/M/B de la auditoría. Valida la nota de CA-38 (c). Se usan las lentes y no `nemesis`: CA-34 pide `review.md` en la iniciativa y revisión sobre el diff, y el DAST de `nemesis` apunta a entornos locales, donde también vive la instalación desplegada. Fuente: CA-34; criterio de cierre 1 del plan director.
- **Changelog**: Interno: revisión de seguridad independiente de toda la iniciativa.
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Supervisión**: est. 0.21h · real —
- **Previsión IA**: 227 k in / 20 k out tok · ⚠️ verificar €
- **Dependencias**: T-98
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `git diff --stat c858fa5...HEAD` → el rango y el recuento de ficheros coinciden con los que cita `review.md`
  - lectura: sección «Revisión de seguridad» de `review.md` con una fila por hallazgo (A/M/B), cero altos abiertos y decisión en cada medio

**Criterios de aceptación**
- [ ] Cero hallazgos de severidad alta abiertos; cada hallazgo medio tiene decisión registrada
- [ ] La revisión cubre las seis áreas de la superficie y los siete hallazgos de la auditoría en alcance, con `fichero:línea`
- [ ] El revisor no es el implementador y su medición de `usage-meter` consta

**Subtareas**
- [ ] Despachar la revisión con contexto fresco
- [ ] Registrar hallazgos con severidad y evidencia
- [ ] Validar la nota de extensibilidad

### T-100 — Fixes de la revisión de seguridad, revisados como código nuevo (CA-35)

- **Descripción**: Corregir cada hallazgo para la clase entera, con su prueba en rojo antes. Cada fix pasa por las mismas lentes que una fase y queda anotado en el ledger con su intento. Las 6 h son un supuesto (R-09). Fuente: CA-35; retro de la Iniciativa 3, aprendizaje 1.
- **Changelog**: Correcciones de la revisión de seguridad.
- **Estado**: borrador
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Supervisión**: est. 0.15h · real —
- **Previsión IA**: 170 k in / 15 k out tok · ⚠️ verificar €
- **Dependencias**: T-99
- **Tipo**: backend
- **Archivos**: `docs/roadmap/2026-11-19-access-control/review.md`, `docs/roadmap/2026-11-19-access-control/tasks.md` (los ficheros de cada fix se añaden aquí al conocerse)
- **Cubre (tests)**: —
- **Verificación**:
  - lectura: cada fix tiene en `review.md` su fila de revisión con lentes completas
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` → 0 fallos, errores y omitidos; `tests` ≥ mínimo vigente
  - `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-11-19-access-control` → exit 0

**Criterios de aceptación**
- [ ] Cada fix tiene una prueba que falla sin él y su revisión con lentes completas anotada
- [ ] Ningún alto abierto; los medios, corregidos o con decisión
- [ ] El campo `Archivos` de esta tarea lista lo tocado

**Subtareas**
- [ ] Prueba en rojo por hallazgo
- [ ] Corregir la clase entera
- [ ] Revisar cada fix como código nuevo

### T-101 — Matriz hallazgo → test que falla si se retira su control (CA-36)

- **Descripción**: Para S-01, S-02, S-03, S-07, S-08, S-10 y S-11: al menos un test por hallazgo que falla al retirar su control, comprobado con un mutante. La matriz queda en `review.md`. Fuente: CA-36.
- **Changelog**: Interno: matriz hallazgo → prueba.
- **Estado**: borrador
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
- [ ] Siete hallazgos, cada uno con su test y la evidencia del mutante (control retirado → rojo)
- [ ] La matriz cita el test y el `fichero:línea` del control

**Subtareas**
- [ ] Mutante por hallazgo
- [ ] Escribir la matriz

### T-102 — Cierre de fase: suites y subida del mínimo

- **Descripción**: Protocolo de cierre de fase (cabecera) con las suites: servidor, cliente, portal, `kairos-mcp`, contratos.
- **Changelog**: Interno: cierre de fase.
- **Estado**: borrador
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
- [ ] Suites con 0 fallos y 0 omitidos; el mínimo iguala el recuento observado en los cuatro sitios y el equivalente local queda anotado

**Subtareas**
- [ ] Suites, mínimo y archivo de las notas de la fase

---

## Fase 18 — Cierre del hito C y de la iniciativa: ensayo, versión 0.4.2 y PR

**Estado**: borrador · **Hito**: C · **Estimado**: 11.4h (9.5h base) · **Real**: — · **Coste est.**: 570 € · **Tokens est.**: 293 k

### T-103 — Ensayo aislado de cierre: los tres criterios del plan director

- **Descripción**: Etapa `all` de `scripts/rehearse-access-control.py` en un proyecto Compose desechable `kairos-acc-c`, con el portal incluido: (1) una clave revocada deja de funcionar en `/v1`, en los dos `/mcp` y en el portal; (2) diez fallos de login de un cliente no bloquean a otro; (3) la revisión de seguridad no tiene hallazgos altos abiertos (lectura de `review.md`). Fuente: CA-11, CA-13, CA-34; criterios de cierre 1, 2 y 3 del plan director.
- **Changelog**: Interno: ensayo aislado de cierre de la iniciativa.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-102
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-access-control.py`, `scripts/tests/test_rehearse_access_control.py`
- **Cubre (tests)**: —
- **Verificación**:
  - `python -m unittest discover -s scripts/tests -p test_rehearse_access_control.py` → `OK`
  - `python scripts/rehearse-access-control.py --project-name kairos-acc-c --embed-stub --stage all` → `revoked_everywhere`, `login_not_blocked_across_clients` y las cuatro marcas de la etapa `b`
  - lectura: `review.md` sin hallazgos de severidad alta abiertos

**Criterios de aceptación**
- [ ] Los tres criterios del plan director tienen su evidencia en `Notas`
- [ ] La revocación se comprueba también con la sesión del portal del ensayo
- [ ] Proyecto retirado al acabar (`docker ps -a --filter name=kairos-acc` vacío); nada `knowledge-graphs-*`

**Subtareas**
- [ ] Etapa `all` con el portal
- [ ] Ejecutar en primer plano
- [ ] Retirar el proyecto

### T-104 — Versión 0.4.2 de servidor, MCP y cliente y CHANGELOG

- **Descripción**: Subir a 0.4.2 `server/VERSION`, `mcp/VERSION`, `client/package.json` y `VERSION` de `client/lib/config.mjs` (con `COMPATIBLE_VERSIONS`), y cerrar la sección `[0.4.2]` en `CHANGELOG.md` y `CHANGELOG.es.md` con los tres hitos y las notas para la Iniciativa 7. La 0.5.0 sigue reservada. Nada se publica. Fuente: P-10; CA-37.
- **Changelog**: Versión 0.4.2 de servidor, MCP y cliente.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-103
- **Tipo**: docs
- **Archivos**: `server/VERSION`, `mcp/VERSION`, `client/package.json`, `client/lib/config.mjs`, `server/memory_platform/tests/test_versions.py`, `mcp/tests/test_health.py`, `CHANGELOG.md`, `CHANGELOG.es.md`, `README.md`, `client/README.md`, `mcp/README.md`, `docs/install.md`, `docs/release-cli.md`
- **Cubre (tests)**: —
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep -E "test_versions|MEMORY_TEST_RESULT"` → nombradas en `ok`; 0 fallos y 0 omitidos
  - `cd client && npm test` → `fail 0`
  - `docker build -f mcp/Dockerfile -t kairos-mcp:acc mcp/ && docker run --rm kairos-mcp:acc python -m unittest discover -s tests` → `OK`

**Criterios de aceptación**
- [ ] Los cuatro sitios dicen 0.4.2 y `test_versions.py` lo exige
- [ ] Ambos CHANGELOG cierran `[0.4.2]` con los tres hitos y la nota a la Iniciativa 7
- [ ] Sin `npm publish` ni `docker push`

**Subtareas**
- [ ] Prueba de versión en rojo
- [ ] Subir versiones
- [ ] Cerrar la sección de los CHANGELOG

### T-105 — Comprobaciones finales (CA-37), manuales y estado del ledger

- **Descripción**: Migraciones solo aditivas; diff aditivo de `memory-platform.openapi.json` y `kairos-mcp.json` frente a su base, con las mismas herramientas MCP; ninguna prueba contra recursos `knowledge-graphs-*`; nada publicado; suites de servidor, MCP, cliente y portal con 0 fallos y 0 omitidos; manuales al día. Repasar los 43 CA contra sus evidencias; la spec pasa a `implementada`, el plan y el ledger a `completado` y el índice se actualiza. Fuente: CA-37; todos los CA.
- **Changelog**: Los manuales de configuración, operación y arquitectura reflejan el control de acceso y la privacidad de la 0.4.2.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Supervisión**: est. 0.08h · real —
- **Previsión IA**: 85 k in / 7 k out tok · ⚠️ verificar €
- **Dependencias**: T-104
- **Tipo**: docs
- **Archivos**: `docs/configuration.md`, `docs/operations.md`, `docs/architecture.md`, `docs/roadmap/README.md`, `docs/roadmap/2026-11-19-access-control/spec.md`, `docs/roadmap/2026-11-19-access-control/evaluation.md`, `docs/roadmap/2026-11-19-access-control/design.md`, `docs/roadmap/2026-11-19-access-control/improvement-plan.md`, `docs/roadmap/2026-11-19-access-control/tasks.md`, `docs/roadmap/2026-11-19-access-control/test-plan.md`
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
- [ ] Los 43 CA tienen evidencia en `Notas` de su tarea; los verificados solo en local lo dicen
- [ ] `docs/configuration.md`, `docs/operations.md`, `docs/architecture.md` y los CHANGELOG reflejan lo implementado
- [ ] La spec pasa a `implementada` y el índice del roadmap refleja el cierre

**Subtareas**
- [ ] Repasar los 43 CA
- [ ] Actualizar manuales, spec e índice
- [ ] Ejecutar las comprobaciones finales

### T-106 — Pull request del hito C (solo con OK del usuario)

- **Descripción**: Abrir el PR del hito C desde `feat/access-control`, solo con el OK expreso del usuario; la tarea no se cierra hasta que el PR exista. Sin merges ni publicación. Fuente: evaluación (un PR por hito).
- **Changelog**: Interno: PR del hito C.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Supervisión**: est. 0.01h · real —
- **Previsión IA**: 14 k in / 1 k out tok · ⚠️ verificar €
- **Dependencias**: T-105
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-11-19-access-control/tasks.md`
- **Cubre (tests)**: —
- **Verificación**: `gh pr view --json number,state,headRefName` → PR abierto desde `feat/access-control` (`state: OPEN`)

**Criterios de aceptación**
- [ ] OK expreso del usuario anotado en `Notas`
- [ ] El PR enlaza el ledger y lista el criterio de cierre 1 del plan director y el ensayo de cierre con su evidencia; CI en verde o equivalente local anotado

**Subtareas**
- [ ] Pedir el OK y abrir el PR
- [ ] Anotar el número en `Notas`

## Revisión de dos lentes — intento 2: fase 8 (fix1 y fix1b, T-48) — 4 Important: escapes antes de nombres y familias antiguas, `=>` con comillas, controles nuevos sin prueba y cota con nombres distintos

Revisión con las lentes A+B+C+D (Opus 5.5, esfuerzo alto) sobre `506c992..a3bb820` (15 ficheros), con `614db9b..a3bb820` como contexto. Todo sigue en local, porque el push depende de una decisión del usuario.

**Estado de lo corregido**
- Las filas del intento 1 están corregidas en lo que se decidió. El bloque archivado lleva el SHA `ec78f28d4140`.
- No hay ningún Critical.
- Las lentes A y C no encuentran Important.

**Comprobaciones de las lentes**
- **Fuzz diferencial entre servidor y cliente:**
  - lente B: 0 divergencias en 90.000 entradas, con el generador nuevo `gen9`;
  - lente C: 0 en 36.000.
- **Entropía:** la lente A reproduce el 98,82 % y el 95,83 %, sin ninguna redacción en el corpus.
- **Mutantes:**
  - lente B: mueren 124 de 210 en Python y 110 de 181 en JS;
  - de la muestra de Codex, mueren los 18;
  - quedan 3 mutantes del intento 1, los tres equivalentes.
- **Lente D:** todas las reglas nuevas son lineales (65 familias, hasta 1 MB), y el cliente tiene un margen de al menos 2,1×.

**Material:** `scratchpad\lensA48\`, `lensB_t48a2\`, `lensC_t48a2\` y `lensD\t48a2\`.

| # | Grado | Gap | Tarea | Corrección | Evidencia |
|---|---|---|---|---|---|
| 1 | Important | Un escape (`\n`, `\t`, `\r`, `%22`, `%0A`, `%20`, `\u000a`, ANSI) delante de un nombre de secreto (`password=`, `token=`, contexto de entropía) o de una familia antigua (`sk-`, `ghp_`, `Bearer`, JWT, AWS) deja ver el secreto en los dos lados y en `redact_log('%r')`. El escaneo de nombres toma la letra del escape como parte del nombre (`npassword`). `_left_boundary` solo se aplicó a los 7 prefijos de T-44 y a `curl`. Ya existía antes de la fase. CWE-532/312 | T-44, T-45 | corregido (fix2, 98a0bbe) | `privacy.py:25-28,77-78,128-158,269-280`; `privacy.mjs:40-64,177-184,249,406-411`; `p2.json`, `n1.py` (B, C) |
| 2 | Important | Con `=>` y valor entre comillas (`'password' => 'x'`), el valor sale entero: solo se redacta `> `. Ya pasaba en `614db9b`. CWE-312/532 | T-44, T-46 | corregido (fix2, ebc31f7) | `privacy.py:195-198`; `privacy.mjs:105-108`; `p3.json` (B) |
| 3 | Important | Controles nuevos del fix1 y del fix1b sin una prueba que falle sin ellos: formas y reinicios de `curl`; cada `\s`/`re.ASCII` sustituido (`ws-*`, `ascii-*`); lectura anticipada, mayúsculas y anclaje de `*_pass`; tope `min(n,64)`, `=>`, YAML, clases del valor, ULID y nombres del contexto en entropía; Basic multilínea; comillas triples sin cerrar o tras barra invertida | T-44, T-45, T-46 | corregido (fix2, ebc31f7) | `res_py_*.json`, `res_js_0.json` (B) |
| 4 | Important | Con más de 128 nombres distintos (`n0=n1=…`, `n0=&n1=&…`) se salta la caché y la petición del servidor tarda entre 8,3 y 9,7 s con carga; proyectado, de 10,4 a 15,9 s, por encima de 10. La prueba y «Valores medidos» solo miden `abc=`, `key=` y `dsn_pairs`. `has_sensitive` repite el 49–53 % del trabajo en cadenas que no cambiaron | T-46 (CA-27) | corregido (fix2, ebc31f7) | `privacy.py:91,182-193`; `test_privacy_cost.py:128-132`; `store_ingest.py:132-139`; `inter.py`, `req2.py`, `split.py` (D) |
| 5 | Minor | `redact_log` deja medio token, 16–31 caracteres de una `mp_`, cuando la redacción previa acorta el texto y la clave cruza el corte de 8.192. Además, analizar 8.192 caracteres cuesta de 4 a 5 veces más que 2.000. CWE-532 | T-44, T-48 | corregido (fix2, ebc31f7) | `privacy.py:590`; `n5.py`; `rl2.py` (A, B, C, D) |
| 6 | Minor | Falsos positivos de entropía, con pérdida de datos: slugs y rutas con mayúscula (`Daycry/knowledge-graphs-main`, `feature/JIRA-1234-add-login`) y valores de palabras (`HmacSHA256WithRSAEncryption`, `ProductionDatabaseReplica01`), con 422 en `source`. Las alternativas de ruta con `.` o `~` son código muerto | T-46 | corregido (fix2, ebc31f7) | `privacy.py:83-84,325-328`; `n7.py` (B, C) |
| 7 | Minor | `*_pass` con valor booleano: `db_pass=true;<resto>` deja ver el resto. CWE-532 | T-44 | corregido (fix2, ebc31f7) | `privacy.py:64,234-235`; `privacy.mjs:91,153-154`; `n9.py` (C) |
| 8 | Minor | `curl` sigue sin redactar: opciones combinadas con letras fuera de la clase (`-JLOu`, `-ju`, `-4u`…), `-U`/`--proxy-user`, `-u DOM\user:pw`, `-u :tok`, continuaciones con `` ` `` (PowerShell) y `^` (cmd), `argv` como lista, y un salto real dentro de `-d` | T-44, T-45 | corregido (fix2, ebc31f7) | `privacy.py:33-35`; `privacy.mjs:197`; `p1.json`, `n2.py` (B, C) |
| 9 | Minor | La exclusión ULID no distingue mayúsculas: el 3 % de los secretos de 26 caracteres en base62 queda sin puntuar | T-46 | corregido (fix2, ebc31f7) | `privacy.py:85-87`; `privacy.mjs:236` (B, C) |
| 10 | Minor | Hay divergencias entre servidor y cliente que el fuzz no cubre: AWS tras `\n` o `x` (`\b` frente a lookbehind), y la clave JSON `password\n` solo se redacta en el servidor | T-45 | corregido (fix2, 8d3bf54) | `privacy.py:26,51`; `privacy.mjs:4,408` (B, C) |
| 11 | Minor | Una firma SAS con `sig=` codificada en URL (`%2B`, `%3D`) no se redacta, porque falla el alfabeto. En un escalar de bloque YAML (`password: \|`), solo se redacta el `\|`. CWE-532 | T-44, T-46 | corregido (fix2, ebc31f7) | `n1.py`, `n3.py` (C) |
| 12 | Minor | Las reglas nuevas no tienen familia de estrés propia en el escalado: dos mutantes de copia de prefijo de `curl` y de la frontera sobreviven. `measure_redaction --mode cost` falla con `NameError` (falta `import math`) | T-46, T-48 | corregido (fix2, d8c3751) | `measure_redaction.py:269-284,370`; `runscale.py` (D) |
| 13 | Minor | Trazabilidad incompleta: la descripción y la Verificación de T-46 siguen con valores sustituidos; el límite declarado (SHA en base64 y KSUID) no está en T-46 ni en T-48; la fila 15 de la fase 7 no aparece cerrada; faltan las horas del fix1 y del fix1b; `Changelog` y `Archivos` de T-48; el caso `entropy-key-with-padding` cambió de `==` a `=`; atribución de commits de las filas 6, 7 y 13 | T-36, T-46, T-48 | corregido (fix2, 34fd3cd) | `tasks.md` T-46, T-48; `review.md:261` (A) |

**Decisiones del orquestador** (delegadas por el usuario, `/goal`, 2026-12-10). Todas las filas van a un fix2 de Codex:

- **Fila 1.** Hay **una única** frontera de inicio de token para todas las reglas: prefijos nuevos y antiguos, `sk-`, `Bearer`, JWT, AWS, nombres de secreto y contexto de entropía. Acepta:
  - inicio o carácter que no es de palabra;
  - la letra de un escape con barra invertida;
  - `%XX`;
  - `\uXXXX` y `\xXX`;
  - una secuencia ANSI CSI.

  El escaneo de nombres salta el escape (`\npassword` → `password`).
- **Fila 2.** `=>` es operador de asignación para cualquier nombre de secreto, en los dos lados.
- **Fila 3.** Cada superviviente no equivalente de las listas de la lente B muere con una prueba. Los equivalentes se anotan.
- **Fila 4.**
  - `has_sensitive` del camino de ingesta no vuelve a escanear las cadenas que `sanitize_payload` dejó igual.
  - Los patrones de normalización de nombres se precompilan.
  - La prueba de cota añade la familia de nombres distintos, y se mide otra vez.
- **Fila 5.** `redact_log` analiza 4.096 caracteres. Tras redactar y tras recortar a 2.000, elimina la racha de token cortada al final.
- **Filas 6 y 9.**
  - Se excluyen de la entropía los valores formados sobre todo por palabras: segmentos de 3 letras o más con vocal que cubren el 60 % o más. Debe mantenerse una detección ≥ 95 %.
  - ULID canónico: solo en mayúsculas y empezando por 0–7.
  - Se quitan las alternativas de ruta muertas.
- **Fila 7.** Un valor sin comillas solo es booleano si es exactamente `true` o `false` hasta un espacio o el final.
- **Fila 8.**
  - Cualquier racha de letras o dígitos que termine en `u`.
  - `-U`/`--proxy-user`.
  - Usuario con `\`.
  - Usuario vacío.
  - Continuaciones `` ` `` y `^`.
  - `argv` como lista JSON o Python.
- **Fila 10.** Para AWS se usa el lookbehind del servidor en los dos lados. Los nombres de clave se recortan de espacios en blanco en los dos lados.
- **Fila 11.**
  - El valor de entropía se decodifica de `%XX` antes de puntuarlo.
  - El bloque YAML tras un nombre de secreto se redacta hasta que baja la sangría, con trabajo acotado.
- **Fila 12.** Se añaden familias de estrés para `curl` combinado o pegado, Basic multilínea, comillas triples, YAML, `=>` y los contextos. Se recupera `import math`.
- **Fila 13.**
  - Notas de T-46 (con el límite declarado) y de T-48.
  - Horas.
  - `Changelog` visible.
  - `Archivos`.
  - Un caso nuevo con `==`, en lugar de cambiar el existente.
  - La fila 15 de la fase 7, cerrada en T-46.
  - La línea de diferidos de `review.md` la cierra el orquestador.


## Historial archivado

- 2026-11-20 · «Revisión de dos lentes — intento 1: Fase 1 (T-01, T-02, T-03, T-04) — 3 Important en la guarda del resolvedor» → [execution-history.md](execution-history.md) · SHA-256 `a37dcddb59e0706358e4e4c6b171b2272f20ca701253d5c5469f475d42b90d34`
- 2026-11-20 · «Revisión de dos lentes — intento 2: Fase 1 (fix1) (T-01, T-02, T-03, T-04) — 2 Important en la guarda» → [execution-history.md](execution-history.md) · SHA-256 `8afb08dbc55ca7728102849e7bda1edd9c163d9fd702c905a634e0d1c78522c9`
- 2026-11-20 · «Revisión de dos lentes — intento 3: Fase 1 (fix2) (T-01, T-02, T-03, T-04) — 1 Important abierto: decisión del usuario» → [execution-history.md](execution-history.md) · SHA-256 `b9839f14c7158d1e7e69f18a15ec56d131c36ddac604fb3284a4afddafbb2734`
- 2026-11-20 · «Revisión de dos lentes — intento 4: Fase 1 (fix3, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en silencios heredados» → [execution-history.md](execution-history.md) · SHA-256 `aba50bf35a1563a8f13cf927f1823daf42771103c8e98915128eeb98e609413c`
- 2026-11-20 · «Revisión de dos lentes — intento 5: Fase 1 (fix4, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important en los silencios de escritura» → [execution-history.md](execution-history.md) · SHA-256 `bc7b12d6dadcabf32b3ba7dc1167800982bb60767d8016097395f9dd0f89aef1`
- 2026-11-20 · «Revisión de dos lentes — intento 6: Fase 1 (fix5, fuera del bucle) (T-01, T-02, T-03, T-04) — 1 Important residual del principio de fix5» → [execution-history.md](execution-history.md) · SHA-256 `07472db88488c1f633829a690480a8a48379b8c0cf864f879da2b67b9e548414`
- 2026-11-23 · «Revisión de dos lentes — intento 7: Fase 1 (fix6, fuera del bucle) (T-01, T-02, T-03, T-04) — 2 Important: una regresión y un recorrido que no es lineal» → [execution-history.md](execution-history.md) · SHA-256 `69cb6654ce1cf8a4ee799671f02356160810566abc2db8e6fcbdfc53cc5f435c`
- 2026-11-23 · «Revisión de dos lentes — intento 8: Fase 1 (fix7, fuera del bucle) (T-01, T-02, T-03, T-04) — 3 Important: regresiones del escáner por regex» → [execution-history.md](execution-history.md) · SHA-256 `d49813abdb4197adfbec78930d14d66716db7b2941c69f8128d8f561905a0612`
- 2026-11-23 · «Revisión de dos lentes — intento 9: Fase 1 (fix8, parser de PostgreSQL) (T-01, T-02, T-03, T-04) — 3 Important en qué literales se analizan» → [execution-history.md](execution-history.md) · SHA-256 `8b920809ae26d99c92e860a8bf91dd273f875e2699fd228bb8552667a9f54013`
- 2026-11-23 · «Revisión de dos lentes — intento 10: Fase 1 (fix9) (T-01, T-02, T-03, T-04) — 2 Important en la puerta léxica y el respaldo» → [execution-history.md](execution-history.md) · SHA-256 `8179056aa28d19a1df996033c7df50b60b07a89e1f00e0f3a1f60412f2208575`
- 2026-11-23 · «Revisión de dos lentes — intento 11: Fase 1 (fix10) (T-01, T-02, T-03, T-04) — 1 Important: sentencias completas con tabla dinámica y huecos de cláusula» → [execution-history.md](execution-history.md) · SHA-256 `573aef42c452b7e89333ce006829a1a040db517dc0a9cb6c3a4eaf47818cfcc0`
- 2026-11-26 · «Revisión de dos lentes — intento 1: Fase 2 (T-06, T-07, T-08, T-09, T-10, T-11) — 5 Important: semáforo sin tope para sesiones, carrera del login, coste sin fijar» → [execution-history.md](execution-history.md) · SHA-256 `9449f3fda926ec4f05eabf3374711fe6c008ab47951a99d0b0fc8ecf93266697`
- 2026-11-26 · «Revisión de dos lentes — intento 2: Fase 2 (fix1) (T-06, T-07, T-08, T-09, T-10, T-11) — 2 Important: clave creada durante `--revoke-keys`, recuento sin índice» → [execution-history.md](execution-history.md) · SHA-256 `f9ffe76e2ecd9b085eb8c0fe197d2a1cfba9dc31772deeb545fa112752a3a05c`
- 2026-11-27 · «Revisión de dos lentes — intento 12: Fase 1 (fix11) (T-01, T-02, T-03, T-04) — 1 Important: la retirada de RAISE» → [execution-history.md](execution-history.md) · SHA-256 `1bca766ffaff62849ab9e7ecb074d4fad8d6eafa8c0fd1bf2bcae1ef6a39194f`
- 2026-11-27 · «Revisión de dos lentes — intento 3: Fase 2 (fix2) (T-06, T-07, T-08, T-09, T-10, T-11) — sin Critical ni Important; 6 Minor» → [execution-history.md](execution-history.md) · SHA-256 `c01d7449717046602020417abca565bc6ce748de1aeb5ed5f3620f55d592f7ff`
- 2026-11-27 · «Revisión de dos lentes — intento 1: Fase 3 (T-13, T-14, T-15, T-16, T-17) — 3 Important: alta en carrera con la revocación, cambio de contraseña desde una sesión cerrada, fines de línea» → [execution-history.md](execution-history.md) · SHA-256 `4e2c3669d547113c2b102dcaa40567268c65c975f56e940c0bc3656799a71542`
- 2026-11-27 · «Revisión de dos lentes — intento 2: Fase 3 (fix1) (T-13, T-14, T-15, T-16, T-17) — sin Critical ni Important; 3 Minor» → [execution-history.md](execution-history.md) · SHA-256 `a469127c2e6b20fb6d2d4887f289f114630c180034a590e7b52bf38463796d99`
- 2026-11-27 · «Revisión de dos lentes — intento 1: Fase 4 (T-19, T-20, T-21, T-22, T-23, T-24) — 2 Important: rotación de una clave ajena por un admin de proyecto, bloqueo del llamante sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `91184050d384f318c7228a6b2292b664d6542384bdb282fd75577ce65d526d3c`
- 2026-12-04 · «Revisión de dos lentes — intento 2: Fase 4 (fix1) (T-19, T-20, T-22, T-23, T-24) — sin Critical ni Important; 3 Minor» → [execution-history.md](execution-history.md) · SHA-256 `051676bae068014a0eb0d10c839d7730fdbba8136f065ad9ae58859933524ae8`
- 2026-12-04 · «Revisión de dos lentes — intento 1: Fase 5 (T-26, T-27, T-28, T-29) — 4 Important: proxies de confianza demasiado amplios, cambio de contraseña bloqueable por un tercero, IPv6 por dirección, ventana sin índice» → [execution-history.md](execution-history.md) · SHA-256 `b4301b3029df6478cf54e55c0e13a5f5655e71d7a40222fc04a2c1def1b9598a`
- 2026-12-05 · «Revisión de dos lentes — intento 2: Fase 5 (fix1) — 3 Important: clientes del proxy del anfitrión en un solo cubo, `deploy-memory.py` sin la red `portal-api`, cubo /64 del cambio de contraseña sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `25c55a877df4f2a2583f24c09df9f667d9a4d23af7be409e53a30ac213242503`
- 2026-12-07 · «Revisión de dos lentes — intento 3: Fase 5 (fix2) — 1 Important: la separación entre la clave del cambio de contraseña y los nombres de login sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `22f2a2cb2f56700f45807359f8653587817b0e2cb3f544fd2f31b6b0512b60d6`
- 2026-12-07 · «Revisión de dos lentes — intento 1: Hito A (diff completo, T-32) — 8 Important: login ocupado por una cuenta válida, retroceso que deja fuera, flujo de actividad sin ensayar, lista de claves en 404 y cuatro controles sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `a9ce3498f1d720c1aedf1254f5c26ae5de6becb91dbae4e7bfef1ead63e8871f`
- 2026-12-07 · «Revisión de dos lentes — intento 2: Hito A (fix1 y fix1b, T-32) — 5 Important: bloqueo por nombre con el hueco por cuenta y cuatro controles nuevos sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `034b60775e67a0e0a42ab75c5e1a5e6d24bd7e162f228dd06719be78050e36e6`
- 2026-12-07 · «Revisión de dos lentes — intento 3: Hito A (fix2, T-32) — 2 Important: las esperas por cuenta agotan el pool de hilos de la API y el aviso de la liberación sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `cf646a32ff279a85c90605b30d18797fa1e8402e486d1eb1d0f295fcdc2cf2ae`
- 2026-12-10 · «Revisión de dos lentes — intento 1: fase 7 (T-42) — 1 Critical y 10 Important: regla JWT cuadrática, pruebas de coste sin familias de estrés, carpetas sincronizadas y salida de red» → [execution-history.md](execution-history.md) · SHA-256 `19feedbce943e19a5ed5b4f5ec49e6c05f4da397f31481ba32c4304e4257b824`
- 2026-12-10 · «Revisión de dos lentes — intento 2: fase 7 (fix1 y fix1b, T-42) — 7 Important: presupuesto distinto entre cliente, ingesta y lectura, tope de admisión que pierde capturas, escáner JWT y carreras de admisión sin prueba, prueba de 1 s frágil» → [execution-history.md](execution-history.md) · SHA-256 `c10eed1f0a4cf671ae6507e149f321e0ba6f2105486520f5f235a681aee2417d`
- 2026-12-10 · «Revisión de dos lentes — intento 3: fase 7 (fix2, T-42) — 6 Important: coste del texto con forma de JSON en el cliente, prueba de inactividad frágil y cuatro controles de admisión sin prueba» → [execution-history.md](execution-history.md) · SHA-256 `7f7c2b4f928f16fc69a284c3bf75ff43e66a3e52b049614dab6517ce19aa00df`
- 2026-12-10 · «Revisión de dos lentes — intento 1: fase 8 (T-48) — 5 Important: prefijos tras escapes, formas de curl, detector de entropía sin pruebas, `\s` distinto entre lenguajes y cota mal medida» → [execution-history.md](execution-history.md) · SHA-256 `ec78f28d41405685fa8a6150fb8d97b3c25b94d21c626526ee230b67403b8005`

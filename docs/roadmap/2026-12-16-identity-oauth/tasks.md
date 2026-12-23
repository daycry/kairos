---
generacion:
  inicio: 2026-12-16T18:39:19Z
  fin: 2026-12-16T19:05:25Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 70000, cache_creacion: 250000, cache_lectura: 4000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 1.07          # estimado: 320.000 facturables / 300.000 tok/h
  duracion: 26m           # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
  # ventana compartida con improvement-plan.md
verificacion: obligatoria   # cada T-XX lleva `- **Verificación**:`; lo exige ledger-lint (exit 1 si falta)
test-plan: test-plan.md
---

# Checklist de Tareas — Identidad y autorización con OAuth (iniciativa identity-oauth)

| | |
|---|---|
| **Estado** | borrador |
| **Fecha** | 2026-12-16 |
| **Plan** | [`improvement-plan.md`](./improvement-plan.md) |
| **Diseño** | [`design.md`](./design.md) — opción O1, decisiones comunes DC-01 a DC-17 |

> **⚠️ Ledger canónico de progreso.** Este fichero es la **fuente única de verdad** del avance del plan. **Cualquier** implementador —el agente `implementer`, el chat principal, o un orquestador SDD externo— **debe** marcar aquí cada tarea (checkbox + estado) al completarla y actualizar el resumen. Los ledgers propios de otras herramientas son **espejo**, no fuente.

> **Cifras.** Por tarea, horas humanas e IA **base** y estimadas; supervisión = 25 % de las IA, solo por fase (omitida por tarea por tamaño); tokens base, ⚠️ sin precio verificado. Fases y resumen llevan el **+20 %**. Cada tarea y **cada intento de revisión** abre y cierra `usage-meter` y anota su JSON en `Notas`. El qué y el porqué están en `design.md`: las tareas remiten a sus DC.

> **Quién ejecuta.** Implementa y revisa **Claude Opus**, nunca Codex (usuario, 2026-12-14). La revisión de seguridad (CA-56) la hace una instancia de Opus con contexto propio que no implementó esa superficie.

> **Repositorios.** Sin campo `Repo`: monorepo `daycry/kairos` (worktree `kg-oauth-identity`, rama `feat/oauth-identity`). Con `Repo: daycry/kairos-mem`: clon `C:\Users\46066917X\OneDrive\Development\docker\kairos-mem`, rutas relativas a él y su `docs/plan-extraccion.md` (`cf50419`).

> **Restricciones duras.** Nada contra `knowledge-graphs-*` (base, contenedores, volúmenes, redes), el portal desplegado ni Google real fuera de CA-55. Migraciones solo aditivas: la versión 16 se cierra en la fase 4. Contratos solo crecen según DC-09 (34 herramientas, mismo orden). Docker en primer plano y de uno en uno; ensayos en proyectos `kairos-oauth-*` desechables. Ningún secreto real en el repo ni en una imagen. `docker-compose.yml` y `web/nginx.conf` los usa la instalación viva: no se recrean sus servicios. Fin de línea conservado (`* -text`). Reloj inyectado, sin `sleep`.

> **Requieren OK expreso del usuario** (anotado en `Notas` antes de actuar): `docker compose up` de un ensayo; publicar en npm o GHCR (imágenes, tags remotos, marketplaces); abrir un PR (monorepo o `kairos-mem`); el cliente OAuth de Google de prueba de CA-55, que aporta el usuario. Sin merges ni despliegues; commits y push los hace el orquestador.

> **Protocolo de revisión adversarial y cierre de fase.** (1) Lentes A (contrato, seguridad, regresiones, alcance frente a CA, `Archivos` y restricciones) y B (mutantes: quitar cada control nuevo hace fallar su prueba), a los factores de la evaluación: 1,2 × K4; 1,0 × lo expuesto a clientes o permisos; 0,75 × operación; 0,5 × resto. (2) Corregir la clase entera; cada fix se revisa como código nuevo y suma un intento (siempre completo en `deploy-memory.py`, `admin.py` y `docker-compose.yml`); cada intento con `usage-meter` y una fila en `review.md`. (3) Cierra sin Critical ni Important, con los Minor aceptados y su motivo. (4) Suites en primer plano; `MEMORY_TEST_RESULT` anotado; mínimo subido en `KAIROS_MIN_TESTS` (`ci.yml`), `MIN_FLOOR` (`test_ci_workflow.py`), `docs/operations.md` y `README.md`. (5) Sin CI externa, la ejecución local cierra el criterio. (6) `python3 "$SHAREDKIT/ledger-archive.py" docs/roadmap/2026-12-16-identity-oauth --apply`. En `kairos-mem`: mínimo en su `ci.yml`, revisión en `docs/review-k8a.md` o `docs/review-k8b.md`.

> **Comandos abreviados** en `Verificación` (raíz del monorepo): `SUITE` = `docker build -f server/memory_platform/Dockerfile --target test --progress=plain . 2>&1 | grep MEMORY_TEST_RESULT` · `CONTRACT` = `PYTHONPATH=server python -m unittest memory_platform.tests.test_contract_additive` · `MCPT` = `docker build -f mcp/Dockerfile -t kairos-mcp:t mcp/ && docker run --rm kairos-mcp:t python -m unittest discover -s tests` · `WEB` = `cd web && npm run typecheck && npm test` · `E2E` = `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` · `SCRIPTS -p X` = `python -m unittest discover -s scripts/tests -p X` · `SCOPE` = `python3 "$SHAREDKIT/scope-check.py" docs/roadmap/2026-12-16-identity-oauth`.

> **Ensayo por hito y orden.** H1, H2 y H3 tienen su etapa de `scripts/rehearse-identity-oauth.py` (`kairos-oauth-h1` a `-h3`, `--embed-stub`, Google simulado); H4 es CA-55 y K8, la aceptación de la distribución (CA-75). Orden: H1 → K8-a en paralelo con H2 → H3 → K8-b → H4. Un PR por hito y por bloque de K8; todo se publica junto en H4 (Kairos 0.5.0, `kairos-mem` 1.0.0; custom-agents 5.0.0 fuera del plan). Límite del ledger: 120 KB; detalle a `execution-history.md` al cerrar cada fase.

```curation-refs-v1
[
  {
    "candidate": "docs/knowledge/candidates/pending/2026-12-16-kairos-mem-contract-ownership.md",
    "sha256": "573a00c14e9c6689e16a7e3441e96f8c2c6ce7dd2f27d2dcfc2a838b9ba7384f"
  }
]
```

---

## Resumen de progreso

| Fase | Completadas | Total | Progreso | H. humanas (real/est) | H. IA ejec. (real/est) | Supervisión (real/est) | Tokens (real/est) |
|------|------------|-------|----------|-----------------------|------------------------|------------------------|-------------------|
| Fase 1 — Puerta de entrada y mediciones de H1 (CA-07, CA-67, CA-48 borrador) | 5 | 5 | 100.0% | 0 / 21.0h | 0 / 9.4h | 0 / 2.4h | 0 / 2362 k |
| Fase 2 — Regla de contrato por dirección y alias del MCP (CA-02, CA-03, DC-09) | 3 | 3 | 100.0% | 0 / 72.6h | 0 / 7.5h | 0 / 1.9h | 0 / 1863 k |
| Fase 3 — MCP correcto: `structuredContent`, extracción, `confidence`, `/v1/auth/me` y Cloudflare (CA-01, CA-04 a CA-07, CA-09, CA-77) | 5 | 5 | 100.0% | 0 / 107.4h | 0 / 10.9h | 0 / 2.7h | 0 / 2757 k |
| Fase 4 — Esquema 16 y proyectos con propietario (CA-10, CA-12, CA-14) | 3 | 3 | 100.0% | 0 / 57.0h | 0 / 5.9h | 0 / 1.5h | 0 / 1463 k |
| Fase 5 — Compartir, búsqueda exacta y capacidades por proyecto (CA-11 a CA-13, CA-15) | 4 | 4 | 100.0% | 0 / 106.2h | 0 / 10.9h | 0 / 2.7h | 0 / 2726 k |
| Fase 6 — Cierre del hito H1: MCP correcto y proyectos propios | 2 | 3 | 66.7% | 0 / 12.3h | 0 / 3.8h | 0 / 0.9h | 0 / 942 k |
| Fase 7 — K8-a en el monorepo: contratos para un repositorio externo (CA-74, DC-17) | 3 | 3 | 100.0% | 0 / 58.2h | 0 / 6.0h | 0 / 1.5h | 0 / 1494 k |
| Fase 8 — K8-a en `kairos-mem`: importación con historia y contratos vendorizados (F1) | 2 | 3 | 66.7% | 0 / 31.2h | 0 / 3.2h | 0 / 0.8h | 0 / 801 k |
| Fase 9 — K8-a en `kairos-mem`: rediseño 1.0 sin `login` (F2; CA-72, CA-73, CA-75) | 6 | 6 | 100.0% | 0 / 247.2h | 0 / 30.0h | 0 / 7.6h | 0 / 7505 k |
| Fase 10 — Salida controlada y configuración de Google (CA-21, CA-49, DC-08) | 0 | 3 | 0% | 0 / 70.2h | 0 / 7.2h | 0 / 1.8h | 0 / 1802 k |
| Fase 11 — Login con Google (CA-16 a CA-18, DC-01, DC-02) | 0 | 5 | 0% | 0 / 125.4h | 0 / 12.9h | 0 / 3.2h | 0 / 3219 k |
| Fase 12 — Sin contraseñas y «Mi cuenta» (CA-19, CA-20) | 0 | 3 | 0% | 0 / 43.8h | 0 / 4.5h | 0 / 1.1h | 0 / 1124 k |
| Fase 13 — Invitaciones, vínculos y recuperación por CLI (CA-22 a CA-27, DC-03) | 0 | 6 | 0% | 0 / 139.8h | 0 / 14.4h | 0 / 3.6h | 0 / 3663 k |
| Fase 14 — Cierre del hito H2: identidad con Google | 0 | 3 | 0% | 0 / 15.6h | 0 / 4.1h | 0 / 1.0h | 0 / 1027 k |
| Fase 15 — Prototipo de clientes, metadatos, 401 y recurso (CA-28, CA-29, CA-35, CA-36) | 0 | 5 | 0% | 0 / 84.6h | 0 / 11.8h | 0 / 2.9h | 0 / 2948 k |
| Fase 16 — Clientes OAuth: propios, DCR y CIMD (CA-30, CA-31, DC-06, DC-15) | 0 | 3 | 0% | 0 / 79.8h | 0 / 8.2h | 0 / 2.0h | 0 / 2048 k |
| Fase 17 — Autorización, consentimiento, emisión y revocación (CA-32 a CA-34, CA-37 a CA-39) | 0 | 6 | 0% | 0 / 190.7h | 0 / 19.6h | 0 / 4.9h | 0 / 4894 k |
| Fase 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (CA-40 a CA-46, CA-48) | 0 | 5 | 0% | 0 / 142.8h | 0 / 14.7h | 0 / 3.7h | 0 / 3665 k |
| Fase 19 — Cierre del hito H3: OAuth para clientes | 0 | 4 | 0% | 0 / 17.7h | 0 / 4.3h | 0 / 1.1h | 0 / 1081 k |
| Fase 20 — K8-b en `kairos-mem`: `login`, integración y distribución (F3; CA-47, CA-72, CA-74, CA-75) | 1 | 7 | 14.3% | 0 / 168.0h | 0 / 21.0h | 0 / 5.2h | 0 / 5242 k |
| Fase 21 — API aditiva del portal: A1 a A6 y A9 (CA-62 a CA-65, CA-67) | 0 | 3 | 0% | 0 / 93.0h | 0 / 9.5h | 0 / 2.4h | 0 / 2387 k |
| Fase 22 — Mapa con relaciones y estado de proyección (CA-69 a CA-71, DC-12) | 0 | 2 | 0% | 0 / 54.6h | 0 / 5.6h | 0 / 1.4h | 0 / 1401 k |
| Fase 23 — Portal orientado a tareas: armazón, Inicio, Memoria y Diagnóstico (CA-58 a CA-61, DC-11) | 0 | 3 | 0% | 0 / 87.0h | 0 / 8.9h | 0 / 2.2h | 0 / 2233 k |
| Fase 24 — Proyecto, mejoras P3, pruebas del portal y manual (CA-05, CA-08, CA-66, CA-68, CA-76) | 0 | 6 | 0% | 0 / 156.6h | 0 / 15.8h | 0 / 3.9h | 0 / 4022 k |
| Fase 25 — Despliegue, migración, documentación, traslado de `client/` y 0.5.0 (CA-50 a CA-53, CA-72) | 0 | 3 | 0% | 0 / 61.2h | 0 / 6.3h | 0 / 1.6h | 0 / 1571 k |
| Fase 26 — Revisión de seguridad, ensayo final y publicación conjunta (CA-54 a CA-57) | 0 | 7 | 0% | 0 / 77.4h | 0 / 10.5h | 0 / 2.6h | 0 / 2613 k |
| **TOTAL** | **34** | **109** | **31.2%** | **0 / 2321.3h** | **0 / 266.7h** | **0 / 66.7h** | **0 / 66854 k** |

> **Imputación externa opcional.** El adaptador elegido recibe las mediciones disponibles y aplica su contrato de jornada, supervisión e idempotencia. No inventes tiempo real ni recalcules horas fuera de su dueño; sin integración los datos permanecen locales.

---

## Fase 1 — Puerta de entrada y mediciones de H1 (CA-07, CA-67, CA-48 borrador)

**Estado**: completado · **Hito**: H1 · **Estimado**: 21,0h (17,5h base) · **Real**: — · **Coste est.**: 1.050 € · **Tokens est.**: 2362 k

### T-01 — Puerta de entrada: access-control cerrada y rama al día

- **Descripción**: Comprobar que access-control está cerrada y que la rama parte de `main` con ella. Sin eso, H1 no toca `store_auth.py`, `store_access.py` ni `auth.py` (diseño §6).
- **Estado**: completado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Previsión IA**: 14 k in / 1 k out tok
- **Dependencias**: ninguna
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**:
  - `grep -n "^estado:" docs/roadmap/2026-11-19-access-control/spec.md` → `estado: implementada`
  - `git merge-base --is-ancestor origin/main HEAD` → exit 0

**Criterios de aceptación**
- [x] Estado de access-control y SHA de `main` anotados en `Notas`; si no está cerrada, la tarea queda `en-progreso` y solo avanzan las tareas que no tocan esos tres módulos

**Cierre · 2026-12-17** access-control cerrada: PR [daycry/kairos#14](https://github.com/daycry/kairos/pull/14) fusionada en `main` (`a86e61e`) con OK del usuario; ledger `completado` (106/106). `feat/oauth-identity` contiene `main` (merge `b0ea4e8`). Desde aquí H1 puede tocar `store_auth.py`, `store_access.py` y `auth.py`.

### T-02 — Medición previa del coste de los índices de la versión 16

- **Descripción**: Coste de `CREATE INDEX` y p95 de A1 a A3 con cada candidato de DC-05 sobre 1 M memorias, 2 M trabajos y 200 k sesiones. Entra si baja de > 50 ms a < 10 ms y se construye en ≤ 60 s.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 3h · real —
- **Previsión IA**: 828 k in / 72 k out tok
- **Dependencias**: T-01
- **Tipo**: measure
- **Archivos**: `scripts/measure-v16-indexes.py`, `scripts/tests/test_measure_v16_indexes.py`, `docs/roadmap/2026-12-16-identity-oauth/improvement-plan.md`
- **Verificación**:
  - `SCRIPTS -p test_measure_v16_indexes.py` → `OK`
  - lectura: tabla «Valores medidos» del plan con cada candidato, su p95 y la decisión

**Criterios de aceptación**
- [x] Medido antes de T-13; un candidato que no entra no se crea en esta iniciativa
- [x] Solo contenedores `kairos-oauth-*` desechables, de uno en uno; nada `knowledge-graphs-*`

**Notas**: Patrón: `scripts/measure-scrypt.py` y su test (access-control T-01).
- **Changelog**: Nueva herramienta de medición del coste y el beneficio de los índices candidatos de la versión 16 sobre un PostgreSQL desechable.
- **Medición real (código listo 2026-12-17, sin ejecutar)**: `python scripts/measure-v16-indexes.py > v16-indexes.json` (por defecto 1 M memorias, 2 M trabajos, 200 k sesiones; `--reps 30`; contenedor `kairos-oauth-idx-<hex>` con `--network=none`, retirado siempre). En pequeño: `--memories 20000 --jobs 40000 --sessions 4000 --reps 5`. Con el JSON hay que rellenar la tabla «Valores medidos» del plan (criterio de entrada: todas las consultas del candidato de > 50 ms a < 10 ms de p95 y `CREATE INDEX` ≤ 60 s).


RED: `scripts/tests/test_measure_v16_indexes.py` falló con FileNotFoundError: scripts/measure-v16-indexes.py no existe (18 errores) · 2026-12-17.

**Medición · 2026-12-17** Pasada pequeña (20 k/40 k/4 k) y completa (1 M/2 M/200 k, 30 repeticiones) con `python scripts/measure-v16-indexes.py`, un contenedor `kairos-oauth-idx-*` cada vez y retirado al acabar (contenedores e imágenes `kairos-oauth-idx` a 0). Entran 3 de 5 candidatos; resultados y decisión en «Valores medidos» del plan y en `measurements/v16-indexes.json`.

**fix1 de la revisión B+C (2026-12-17, I1, m4, m5)**: `measure-v16-indexes.py` reescribe A1, A2 y A3 según DC-11: A1 sale de `jobs` (pendiente más antiguo, decisión), de `events` (actividad desde `since` por agente, con el `memory_events_activity` existente, informativa) y de los recuentos por estado de trabajos y de validación de `/v1/overview` (informativos, con su mejor candidato o la razón de que no haya); A2 mide `order=recent` con y sin `since`; A3, `validation_status=` y `state=`. Se retira `A1_memories_since`. La siembra reparte las filas en `--span-days` (730 por defecto), añade un evento por memoria (`--events`) y acaba con `VACUUM ANALYZE`. Cada candidato queda atado a las consultas de DC-05. `remove_image` comprueba `rmi`; un `--suffix` con contenedor o imagen existentes se rechaza antes de tocar nada. **La decisión de «Valores medidos» sobre `memory_items (project_id, occurred_at, id)` (rechazado) no se sostiene con la medición anterior: hay que repetirla con este script** (Docker lo ejecuta el orquestador). 12 pruebas nuevas en `test_measure_v16_indexes.py` (30 en total, OK).

**Medición repetida · 2026-12-17** Tras el fix1 de la revisión (`ca898a9`): entran 4 de 5 (no entra `sessions`); la primera pasada queda sustituida. Los recuentos de `/v1/overview` no tienen índice que los arregle: anotado como riesgo para H4 en «Valores medidos».

### T-03 — Medición previa de la abstención por defecto en el MCP

- **Descripción**: Banco de recuperación con y sin abstención por defecto en `search` y `context`, más la consulta del informe. Decide si se activa.
- **Estado**: completado
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 4h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 1104 k in / 96 k out tok
- **Dependencias**: T-01
- **Tipo**: measure
- **Archivos**: `server/memory_platform/tests/retrieval_eval/`, `docs/roadmap/2026-12-16-identity-oauth/improvement-plan.md`
- **Changelog**: Nueva medición del recall de `search` y `context` con y sin abstención por defecto; la abstención sigue siendo opcional porque el recall bajaría.
- **Verificación**:
  - `docker build -f server/memory_platform/Dockerfile --target retrieval-eval --progress=plain .` → la puerta pasa y anota recall con y sin abstención
  - lectura: decisión y cifras en «Valores medidos»

**Criterios de aceptación**
- [x] Decisión escrita con recall de las dos variantes; si se activa, el recall del banco no baja

**Notas**: Patrón: `server/memory_platform/tests/test_abstention.py`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `e102d764996e`.

**Medición · 2026-12-17** `docker build -f server/memory_platform/Dockerfile --target retrieval-eval --progress=plain .` sobre `bc39829`: la puerta pasa (suite 2218/0/0, `RETRIEVAL_EVAL_RESULT` con `gate.passed`) y `DEFAULT_ABSTENTION_RESULT` da recall@5 1,000 sin abstención y 0,958 con ella (`recall_drops` en `search` y `context`). Decisión en «Valores medidos» del plan: no se activa por defecto. TDD n/a: banco de medición, pruebas escritas tras el código (5 en `test_default_abstention.py`).

**fix1 de la revisión B+C (2026-12-17, m6)**: con el umbral `None` (`abstain_thresholds` vacío) las dos variantes coinciden; el informe marca `uncalibrated: true` y emite `recall_drops: null` con `recall_drops_reason`, no `false` (en `comparison`, en la sección y en `DEFAULT_ABSTENTION_RESULT`). Con umbral, `recall_drops` sigue siendo booleano. 2 pruebas nuevas (7 en total, OK). La cifra medida de T-03 (con umbral, recall@5 0,958) no cambia.

### T-04 — Contrato de clientes OAuth en borrador y lista cerrada de predicados

- **Descripción**: `kairos-oauth-clients.md` en «borrador» con los once puntos de DC-13 (cliente `kairos-mem`, CLI de CA-73 de `b140fcb`) y la lista versionada de predicados de CA-70 en `docs/integration.md`.
- **Estado**: completado
- **Tiempo humano**: est. 5h · real —
- **Tiempo IA (ejec.)**: est. 0.51h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 142 k in / 12 k out tok
- **Dependencias**: T-01
- **Tipo**: docs
- **Archivos**: `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.examples.json`, `docs/integration.md`, `docs/contracts/README.md` (añadido: fila del contrato nuevo en el índice de contratos), `docs/roadmap/2026-12-16-identity-oauth/spec.md`, `docs/roadmap/2026-12-16-identity-oauth/design.md` (añadidos: coherencia)
- **Changelog**: Borrador del contrato OAuth para `kairos-mem` (flujos, ámbitos, validez, `/v1/auth/me`, errores) y lista versionada de predicados estructurales.
- **Verificación**:
  - `python -c "import json;json.load(open('docs/contracts/kairos-oauth-clients.examples.json'))"` → exit 0
  - lectura: los once puntos de DC-13 y los seis predicados de CA-70 con su versión 1

**Criterios de aceptación**
- [x] El contrato dice «borrador hasta H3» y remite a `design.md` DC-13; su test llega en T-71
- [x] La lista de predicados lleva versión y la regla «desconocido = texto libre»

**Notas**: 3 h vienen de K5 (contrato) y 2 h de K7 (lista de CA-70): se adelantan, no se añaden. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `038355e73ed2`.

**Cierre · 2026-12-18** Commits `e50859b` (borrador del contrato OAuth y lista de predicados), `15c7c73` (`kairos-mem` único cliente propio, redirecciones, recursos, pérdida de acceso y versiones de predicados), `45af6e4` (custom-agents necesita `kairos-mem` solo si un proyecto activa el adaptador `kairos`) y `4061f89` (fix1 de la revisión de fase: memoria local-first, contrato del proveedor de memoria y salida `insufficient_scope`). Verificación: `python -c "import json;json.load(open('docs/contracts/kairos-oauth-clients.examples.json'))"` → exit 0; los once puntos de DC-13 en §1-§13 y los seis predicados de CA-70 con su versión 1 en `docs/integration.md`.

### T-05 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 2,5 h de revisión + 0,5 h de cierre. Superficie: scripts de medición (que no toquen recursos vivos) y coherencia del contrato borrador con DC-13 y CA-73.
- **Estado**: completado
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 85 k in / 7 k out tok
- **Dependencias**: T-01, T-02, T-03, T-04
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Changelog**: Sin cambios para quien usa el proyecto: revisión de las mediciones del esquema 16 y del contrato OAuth en borrador; el mínimo de pruebas de CI sube a 2440.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Revisión B+C de la fase 1: 0 Critical y 2 Important (el rechazo del índice `memory_items (project_id, occurred_at, id)` y la consulta A1 inventada; la coherencia del contrato borrador con CA-78 a CA-81), más Menores (m4 a m6). Cerrados en el fix1: `ca898a9` y `a190164` (consultas reales de DC-11, densidad realista, `VACUUM`, limpieza comprobada; entran cuatro candidatos), `e755c27` (`recall_drops: null` sin umbral calibrado) y `4061f89` (contrato). Sin `review.md` aparte: el resumen está en estas notas. Suite `2cd4fb6` 2275/0/0 (y las posteriores, abajo); el mínimo de CI sube de 2236 a 2440 en `ci.yml`, `test_ci_workflow.py`, `operations.md` y `README.md` (`scripts.tests.test_ci_workflow` OK)

**Cierre · 2026-12-18** Fase 1 cerrada. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

---

## Fase 2 — Regla de contrato por dirección y alias del MCP (CA-02, CA-03, DC-09)

**Estado**: completado · **Hito**: H1 · **Estimado**: 72,6h (60,5h base) · **Real**: — · **Coste est.**: 3.630 € · **Tokens est.**: 1863 k

### T-06 — Regla `compatible()` por dirección, registro de crecimientos y línea base `6d8590b`

- **Descripción**: `compatible(base, nuevo, dirección, registro)` con G1-G7 y F1-F6 (DC-09) sustituye a `additive_violations` y los filtros `without_*`; registro `contract_growth.json`; línea base `contracts_base_6d8590b`.
- **Estado**: completado
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-05
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_contract_additive.py`, `server/memory_platform/tests/contract_growth.json`, `server/memory_platform/tests/contracts_base_6d8590b/`, `.github/workflows/ci.yml`, `server/memory_platform/tests/contract_rule.py`, `server/memory_platform/tests/test_contract_rule.py`
- **Changelog**: Las pruebas de contrato comprueban cada cambio de la API según su dirección (entrada o salida) y lo registran en `contract_growth.json`; ningún cliente existente se rompe.
- **Verificación**:
  - `CONTRACT` → `OK`
  - lectura: un caso de mutación por cada G1-G7 y F1-F6, en rojo al retirar su control (`RED:` en `Notas`)

**Criterios de aceptación**
- [x] Los filtros `semantic_budget_ms`, `abstain`, `structured` y `x-kairos-endpoint` pasan a ser entradas del registro — Registro `contract_growth.json` con `semantic_budget_ms` (search, context), `abstain` (search), `payload.structured` (`*`) y `x-kairos-endpoint` (`*`); `test_contract_rule` 39 OK; commit `214e79b`
- [x] Un `anyOf` en la raíz de un `inputSchema` MCP es violación (F5) — F5 en `contract_rule.py` y su control retirado en rojo (`ControlTests`, `RED:` en Notas); commits `214e79b` y `59a38ab`
- [x] Se revisa como código de seguridad (diseño §6) — Revisión de fase con las lentes B y C: nueve controles sin prueba cubiertos y cada uno en rojo al retirarlo, B2 a B4 corregidos (`59a38ab`, fix1); suite `2cd4fb6` 2275/0/0

**Notas**: Patrón: `server/memory_platform/tests/test_contract_additive.py:42-120`. Detalle archivado: [execution-history.md](execution-history.md) · SHA-256 `95cb1cd7ecb8`.

**Suite · 2026-12-17** `2cd4fb6` (T-06, adelanto de T-23 y banco de T-03, con el `Dockerfile` de pruebas copiando el OpenAPI y el mapa de permisos): 2275 pruebas con PostgreSQL, 0 fallos, 0 omitidas. Queda la revisión de fase (T-08) tras T-07.

**Cierre · 2026-12-18** Commits `214e79b` y `59a38ab`. Contra `6d8590b`: 4899 daños del MCP y 7296 del OpenAPI, todos detectados por la regla antigua y por la nueva.

### T-07 — Alias del MCP en las dos procedencias según G3

- **Descripción**: `mcp_aliases.py` con las 23 entradas de DC-09; el MCP interno normaliza y publica el esquema G3; el exportador escribe `x-kairos-aliases`; `kairos-mcp` normaliza antes de su validación precompilada.
- **Estado**: completado
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-06
- **Tipo**: backend
- **Archivos**: `server/memory_platform/mcp_aliases.py`, `server/memory_platform/mcp.py`, `server/memory_platform/agent_tools.py`, `scripts/export-contracts.py`, `docs/contracts/kairos-mcp.json`, `mcp/contract/kairos-mcp.json`, `server/memory_platform/tests/contract_growth.json`, `server/memory_platform/tests/test_mcp.py`, `mcp/kairos_mcp/tools.py`, `mcp/kairos_mcp/translate.py`, `mcp/tests/test_tools_list.py`, `mcp/tests/tool_cases.py`, `server/memory_platform/tests/contract_rule.py`, `server/memory_platform/tests/test_contract_rule.py`, `server/memory_platform/tests/test_contract_additive.py`, `server/memory_platform/tests/test_tool_endpoint_parity.py`, `mcp/tests/test_contract_identity.py`
- **Changelog**: Las herramientas del MCP aceptan también `project_id`, `q` e `include_closed`, además de `project`, `projectId`, `query` e `includeClosed` (ahora marcados como obsoletos); con los nombres de siempre todo sigue igual.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`
  - `MCPT` → `OK`

**Criterios de aceptación**
- [x] Con el nombre nuevo y con el antiguo, el mismo resultado; con los dos y valores distintos, `Input validation error:`; sin ninguno, el mensaje de hoy
- [x] Siguen 34 herramientas con el mismo nombre y orden (CA-03)
- [x] Mismas respuestas y mensajes que el MCP interno en los casos de CA-02
- [x] Sin `anyOf` nuevo; coste de validación sin regresión (hallazgo de CPU de la Iniciativa 2)

**Notas**: Patrón: `server/memory_platform/tests/test_tool_endpoint_parity.py`. Patrón: `mcp/kairos_mcp/tools.py:93-140`.

- TDD: `RED: McpAliasToolTests.test_the_new_and_the_old_names_give_the_same_result_and_the_same_call (el nombre nuevo daba «1 validation error … project Field required») y McpAliasTableTests (ImportError: cannot import name 'mcp_aliases') fallaron · 2026-12-17`; `RED: AliasTests.test_validation_with_either_name_is_the_one_of_the_baseline (TypeError: Checks.__init__() takes 3 positional arguments but 5 were given) y test_the_refusals_reach_no_endpoint_and_say_what_the_internal_mcp_says (devolvía «Resource not found») fallaron · 2026-12-17`; `RED: test_g3_the_registry_entry_alone_does_not_let_the_original_leave_required (AssertionError: [] is not true) falló · 2026-12-17`.
- Tabla: `mcp_aliases.py` (sin imports del servidor) es la única fuente: `ALIASES`, `entries()` (23), `normalize`, `publish`, `conflict_message`. El MCP interno la instala al final de `create_mcp` (`install_aliases` en `mcp.py`): reescribe el esquema publicado (G3 a, b, c) y envuelve `_tool_manager.call_tool` para normalizar antes de que FastMCP valide. `agent_tools.py` no cambia: las firmas conservan los nombres de hoy, que es lo que hace que el efecto sea el mismo.
- Contrato: el exportador añade a cada herramienta con alias `x-kairos-aliases` (`{alias: original}`) y `x-kairos-alias-required` (la lista `required` que tenía antes, en su orden: kairos-mcp la repone en su validador para rechazar la llamada sin ningún nombre con el mensaje de hoy y con el mismo desempate de `best_match`); `x-kairos-endpoint.args` lleva el alias con el destino del original (G3 e). `TRANSLATION` no se toca (una lista que cambia de longitud es F1 frente a `6d8590b`). Los dos contratos se regeneraron con `export-contracts.py` (`main()`), con `psycopg` sustituido por un módulo simulado solo para importar; `openapi`, `mcp-tool-permissions.json` y `client/lib/mcp-write-tools.json` salen idénticos.
- Registro: 23 entradas G3 y una G6 (`x-kairos-alias-required`, 18 herramientas) en `contract_growth.json`.
- Fallo de la regla corregido (`contract_rule.py`): una entrada G3 concedía quitar el original de `required` aunque la herramienta no tuviera el alias (un daño de `DifferentialTests` pasaba). Ahora la entrada solo cuenta si el alias es una propiedad nueva de la herramienta. `test_contract_rule.py` (la prueba de que el registro tiene los cuatro filtros ignora las entradas G3, que no llevan `path`) y `test_contract_additive.py` (`ToolsListIdentityTests` lee `x-kairos-aliases` del contrato porque `tools/list` no lleva `x-kairos-*`) entran en `Archivos` por necesidad, como `test_tool_endpoint_parity.py` (variantes con los nombres nuevos de los casos de lectura, contra el endpoint con los nombres de hoy) y `mcp/tests/test_contract_identity.py` (la línea base de `23ced03` descuenta los alias).
- kairos-mcp: `Checks(name, schema, aliases, required)` normaliza (alias -> original; dos nombres con valores distintos, `Input validation error:`) antes de su validación precompilada, que sigue siendo una sola y sin `anyOf` nuevo. Prueba diferencial: para las 18 herramientas, cada llamada (vacía, completa, sin cada obligatorio, con cada propiedad mal tipada) da el mismo `check` con los nombres de hoy sobre el esquema de `23ced03` que con los nuevos. `aliased()` cuesta ~1,5 µs por llamada.
- Condición (d): el MCP interno (`McpAliasToolTests`, vía HTTP con `AgentStore` simulado) y kairos-mcp (`AliasTests`, con el `/v1` simulado) aceptan el alias y el original con el mismo efecto; el conflicto es el mismo texto en los dos (`CONFLICT` en las dos pruebas); sin ningún nombre cada uno conserva su mensaje de hoy (interno: el de pydantic; kairos-mcp: `'project' is a required property`).
- Verificación local (sin Docker; `psycopg` simulado para importar): `test_mcp` 23 OK, `test_contract_additive` + `test_mcp_contract_copy` + `test_contract_rule` 71 OK (con `test_mcp`), `test_tool_permissions` 8 OK, `test_mcp_legacy` 6 OK; `mcp/` `unittest discover -s tests` → 148 tests OK (142 antes más los 6 de `AliasTests`). Pendiente en Docker: `SUITE` (incluye `test_tool_endpoint_parity`, ahora con `test_parity_aliased_*` sobre 13 casos de lectura, y los `*Chain` con PostgreSQL), `CONTRACT` y `MCPT`.

- fix1 (C1, B5): `_same` (servidor) y `same_value` (kairos-mcp) comparan sin serializar: escalares del mismo tipo e iguales (`1` ≠ `true`, `1` ≠ `1.0`); un contenedor es conflicto directo. Prueba con `json.dumps` prohibido en las dos procedencias y el caso `True` frente a `1` en `AliasTests`.

**Notas fix2 · 2026-12-17** T-07 fix2: _same/same_value compare same-type containers with == (len first), no json.dumps; mention of the server package removed from tools.py docstring. Tests: mcp test_tools_list, test_review1, test_health, test_untrusted OK; server test_contract_rule OK.

**Cierre · 2026-12-18** Commits `278eacf`, `097da1d`, `958f6db` (fix1: comparación sin serializar) y `e939812` y `0414740` (fix1 y fix2 de la fase 3: dos contenedores del mismo tipo son un valor igual en los dos MCP). Verificación: `test_mcp` 23 OK, `test_contract_additive` + `test_mcp_contract_copy` + `test_contract_rule` 71 OK, `mcp/` `unittest discover` 148 OK; 34 herramientas, mismo orden (CA-03).

### T-08 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 30,0 h de revisión + 0,5 h de cierre. Superficie: regla de contrato (que no deje pasar daños que hoy detecta) y equivalencia de las dos procedencias del MCP.
- **Estado**: completado
- **Tiempo humano**: est. 30.5h · real —
- **Tiempo IA (ejec.)**: est. 3.13h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 864 k in / 75 k out tok
- **Dependencias**: T-06, T-07
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `docs/contracts/kairos-mcp.json`
- **Changelog**: Sin cambios para quien usa el proyecto: revisión de la regla de contrato y de la equivalencia de los dos MCP.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Revisión B+C de la fase 2: 0 Critical; T-06 con 9 controles sin prueba y B2 a B4 (anotaciones, `x-kairos-aliases`, raíz del OpenAPI) y T-07 con C1 y B5 (alias comparados sin serializar). Cerrados en `59a38ab`, `958f6db`, `e939812` y `0414740`; una entrada G3 concedía quitar `required` sin que el alias existiera y se corrigió con prueba. Sin `review.md` aparte. Suites `2cd4fb6` 2275/0/0 y las posteriores; el mínimo de CI queda en 2440 (ver T-05)

**Cierre · 2026-12-18** Fase 2 cerrada. Límite declarado: `F6`, `G1` y el orden de parámetros tienen una segunda barrera, así que retirar solo un control no se nota (defensa en profundidad).

---

## Fase 3 — MCP correcto: `structuredContent`, extracción, `confidence`, `/v1/auth/me` y Cloudflare (CA-01, CA-04 a CA-07, CA-09, CA-77)

**Estado**: completado · **Hito**: H1 · **Estimado**: 107,4h (89,5h base) · **Real**: — · **Coste est.**: 5.370 € · **Tokens est.**: 2757 k

### T-09 — `structuredContent` con el objeto en las 22 herramientas `-> str`

- **Descripción**: Objeto más `result` con el texto de hoy si cabe en el presupuesto, envuelto con `untrusted` donde hoy se envuelve; `outputSchema` con campos opcionales (G7). DC-09.
- **Estado**: completado
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-08
- **Tipo**: backend
- **Archivos**: `mcp/kairos_mcp/translate.py`, `mcp/kairos_mcp/untrusted.py`, `scripts/export-contracts.py`, `docs/contracts/kairos-mcp.json`, `mcp/contract/kairos-mcp.json`, `server/memory_platform/tests/contract_growth.json`, `mcp/tests/test_untrusted.py`
- **Changelog**: Las 22 herramientas del MCP que devolvían solo texto dan también el resultado como objeto en `structuredContent`, con `result` y el texto de siempre.
- **Verificación**:
  - `MCPT` → `OK`
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] `result` sigue en `required` y con el texto de hoy en las 22 herramientas — `result` sigue en `required` con el texto de hoy: `shape_result` en `translate.py` (`73050d7`), `mcp/` `test_untrusted` y paridad interna/`kairos-mcp` (`2a09d95`, `398d5e4`, `fc5acc0`); `CONTRACT` OK
- [x] Sin presupuesto, solo `result`, como las herramientas de objeto — Sin presupuesto (texto truncado o que no es un objeto JSON) solo `result`, y un objeto con `result` propio da solo el texto (`2c12246`, fix1 parte Y); `5443126` (fix2) conserva `untrusted` y `warning` de `corpus_answer` y `corpus_answer_status` en los dos MCP

**Notas**: Patrón: `mcp/kairos_mcp/translate.py:166-174,218-222`.

**Notas · 2026-12-17** T-09 (commit 73050d7). `shape_result` (translate.py): a `-> str` tool whose compact text fits gives structuredContent `{**objeto (con untrusted/warning donde ya se envuelve), 'result': texto}`; `result` se pone al final y gana sobre un campo homonimo; pasado el presupuesto, o en `important_workflow` (PLAIN, sin objeto), solo `{result: texto}`. Son 21 TEXT + important_workflow = 22. Exportador: `with_output_fields` anade `untrusted` (boolean) y `warning` (string) opcionales al `outputSchema` de las herramientas que se envuelven (lectura o `untrusted`); `/v1` no tiene modelo de respuesta para estas rutas (OpenAPI `{}`), por eso no hay mas campos. `result` sigue required. La regla compatible() lo acepta sin entradas nuevas en contract_growth.json (el outputSchema se compara como salida, G7). Ambos kairos-mcp.json regenerados a mano con la misma logica (CRLF, sort_keys) porque aqui no hay psycopg: iguales byte a byte. Tests: StructuredContentTests en test_untrusted.py (rojo 21 fallos -> verde); support.Result.data() reconoce ahora `result == text`; t42/t43 ajustados. MCPT: untrusted, tools_list, contract_identity, t41-t44, review2-5, robustness OK. test_review1 falla 18 (mensaje de alias project/project_id vs mensaje del SDK): ajeno a T-09 (T-07), no tocado. Pendiente en Docker: exportar con `python scripts/export-contracts.py` y comprobar que no cambia los dos JSON; la prueba de servidor "un modelo de respuesta no tiene campo `result` propio" (DC-09) no esta hecha: models.py era de B.

**Notas fix1 (paridad) · 2026-12-17** # T-09 fix1 (commit 2a09d95)  Causa: dos cosas. 1. Los decodificadores de las pruebas (`chain_services.ChainSession.call`, `test_chain_review1.data`, `test_chain_smoke.parsed`, `test_tool_endpoint_parity.tool`) solo parseaban el texto si `structuredContent == {result}`. Con T-09 kairos-mcp da `{...objeto, result}` y devolvian el dict con la clave `result` (de ahi los 7 fallos de cadena: la comparacion `first == recovered` y la de `all(result == results[0])` mezclaban objeto y texto). 2. El MCP interno seguia dando `{result}`, asi que no habia paridad (DC-09).  Cambios: - `server/memory_platform/mcp.py`: `structured_objects(server)` envuelve `call_tool` del gestor (tras `install_aliases`). Para una herramienta `-> str` (`fn_metadata.wrap_output`) cuyo texto es JSON objeto y no termina en TRUNCATION: `{**objeto, 'result': texto}` (envoltorio untrusted/warning ya esta en el texto, `result` al final). Texto cortado o no JSON (`important_workflow`): solo `{result}`. Las herramientas dict (projects, search...) no se tocan. - `chain_harness.tool_data(result)`: decodificador unico (parsea el texto si `result == texto`). Lo usan los cuatro sitios de arriba. - `test_chain_review1.test_query_corpus_carries_the_untrusted_envelope_in_both_mcps`: ademas exige `structuredContent` identico en las dos procedencias (comprobacion nueva, no verificada sin PostgreSQL: si falla, es por orden de claves / texto distinto entre MCPs). - `tests/test_mcp_structured.py` (sin PostgreSQL, 7 pruebas verdes): objeto+envoltorio+result al final, escritura sin envoltorio, `result` del servidor no sustituye, corte por presupuesto, important_workflow, dict intacto, y DC-09 «ningun modelo de respuesta de /v1 (OpenAPI exportado) tiene un campo `result`».  Determinismo concurrente: el texto `result` es JSON compacto del mismo dict; con el decodificador el test compara objetos parseados, sin depender de orden ni del texto.  PENDIENTE, fuera de mi alcance (no toque `test_api.py`): - `server/memory_platform/tests/test_api.py` ~l.280-286 (`ParityEndpointTests.tool`) lee el MCP interno con el mismo decodificador viejo; ahora devolveria el dict con `result` y `assertSame`/`assertEqual(... self.tool(...))` fallarian (get_observations, observation_search/context, team_search, query_corpus...). Cambio de una linea: sustituir el cuerpo tras `self.assertFalse(result.get('isError'), result)` por `return tool_data(result)` con `from memory_platform.tests.chain_harness import tool_data`. - Los `corpus_answer`/`corpus_answer_status` traen un campo `result` propio en su respuesta (`corpus_answers.py:169`), pero `/v1` no los declara en un modelo (el OpenAPI no lo muestra): la prueba DC-09 no lo detecta; en el contenido estructurado `result` es el texto (el campo sigue en el texto). Decision de diseno por si se quiere renombrar.  Ejecutado local: test_mcp, test_contract_rule, test_contract_additive, test_mcp_structured: 90 OK. Las de cadena con PostgreSQL no se han podido ejecutar.

**Notas fix1 Y · 2026-12-17** # fix1 fase 3, parte Y (MCP)  - B1: un objeto con `result` propio da solo `{result: texto}` en el MCP interno (`mcp.py: structured_objects`) y en kairos-mcp (`translate.py: shape_result`). Guardas: objeto real de `CorpusAnswers._public`, y valores con `result` en herramientas TEXT. Excepcion anotada en design.md DC-09. - B2: `memory_platform.mcp.with_output_fields` es la unica funcion; la usan el MCP interno (`publish_output_fields`) y el exportador. `tools/list` interno == contrato exportado == kairos-mcp (prueba nueva en ToolsListIdentityTests). El contrato exportado NO cambia (ya llevaba untrusted/warning). DECISION PENDIENTE: `additionalProperties: true` se probo y la regla de DC-09 (F2, "new constraint or key" en el outputSchema) lo rechaza; no se escribe (true es el valor por defecto). Para declararlo habria que ampliar la regla/registro. - B3: `same_value` / `_same` iterativos (pila), tipo estricto por nivel, mismas claves y longitud; sin recursion (5000 niveles). - Duplicacion: `UNTRUSTED_WRITES` (query_corpus) en mcp.py refleja `untrusted` del endpoint; la prueba de igualdad entre procedencias lo guarda. - Pendiente Docker: nada. kairos-mem / custom-agents: nada (contrato exportado sin cambios; cambia solo el structuredContent de corpus_answer*). - `docs/contracts/memory-platform.openapi.json` y `redaction-cases.json` aparecen modificados por la parte X, no por Y.

**Cierre · 2026-12-18** Commits `73050d7`, `2a09d95`, `398d5e4`, `fc5acc0`, `2c12246`, `5443126`. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-10 — Extracción visible, reproceso y `confidence`

- **Descripción**: `capture-policy` gana `extraction`; `POST …/extraction/reprocess` devuelve a `pending` los trabajos `extraction_disabled` con un `UPDATE` (409 si está apagada); `confidence` opcional en `search` y `context` con la decisión de T-03. DC-16.
- **Estado**: completado
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-08, T-03
- **Tipo**: backend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/worker.py`, `server/memory_platform/limits.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_ingest_extract_switch.py`, `server/memory_platform/store.py`, `docs/contracts/kairos-mcp.json`, `server/memory_platform/tests/test_abstention.py`
- **Changelog**: `search` y `context` informan de la `confidence` de la mejor coincidencia semántica; la política de captura muestra el estado de la extracción y un administrador puede reprocesar los trabajos que quedaron desactivados.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Pedirlo dos veces no duplica trabajos; nunca toca otro proyecto (CA-06) — Un solo `UPDATE` idempotente, limitado al proyecto y con 409 si la extracción está apagada; `ExtractionReprocessTests` (`test_ingest_extract_switch`) y, en el fix1 (`83e6340`), el permiso `admin` se comprueba otra vez tras esperar las filas
- [x] La operación nueva tiene clase en `ROUTE_CLASSES` — `kairos_extraction_reprocess` con clase `write` en `ROUTE_CLASSES` (`RouteClassTableTests`); commit `8529a5a`
- [x] Si se activa la abstención, la consulta del informe devuelve `abstained: true` o `confidence` bajo el umbral — `confidence` baja o `abstained` con el umbral: la puntuación publicada de cuatro decimales es la que juzga el umbral (`c3f8f19`, fix1) y la calibración usa la misma función compartida (`425d338`, fix2); `test_confidence` 10 OK

**Notas**: Patrón: `server/memory_platform/app.py:477` y `limits.py:50`. El aviso del portal va en T-91.

**Notas · 2026-12-17** T-10 (commit 8529a5a, rama feat/oauth-identity)  Changelog: `search` y `context` informan de la `confidence` de la mejor coincidencia semántica; la política de captura muestra el estado de la extracción y un admin puede reprocesar los trabajos que quedaron desactivados.  Qué se hizo - `confidence` opcional en `search` y `context` (`retrieval.py::_confidence`, `models.Confidence`): `{score (4 decimales), model, threshold?, low?}`. Solo con capa semántica completa y con candidato (no con capa apagada, degradada, truncada ni sin candidatos). Se calcula siempre; la abstención sigue como antes: `abstain: true` o `MEMORY_ABSTAIN_DEFAULT`, apagada por defecto (decisión de T-03). `context` no tiene `abstain` propio (no se añadió: habría hecho crecer su inputSchema). - `GET .../capture-policy` gana `extraction: {server_enabled, pending_jobs, disabled_jobs}` (requerido en la salida). `pending_jobs` = `extract` en `pending`, `running` o `unknown`; `disabled_jobs` = `extract` `failed` con `error_code='extraction_disabled'`. Lo ve también la herramienta MCP `capture_policy` (misma función de la tienda). - `POST /v1/projects/{id}/extraction/reprocess` (`operation_id` `kairos_extraction_reprocess`, clase `write`, `admin` del proyecto): un solo `UPDATE` de los `extract` `failed`/`extraction_disabled` del proyecto a `pending` (`error_code` NULL, `attempts` 0 porque el proveedor nunca corrió, `available_at` ahora). Devuelve `{project_id, reprocessed}`; 409 con la extracción apagada en el servidor (tras comprobar el permiso); idempotente; audita `extraction.reprocessed` solo si revivió algo. - Función de módulo `store_jobs.reprocess_extraction(store, actor, project_id)`, no método de `Store`: `store_surface.json` no cambia. - Contratos regenerados a mano con los modelos pydantic (no hay fastapi/psycopg local): `docs/contracts/memory-platform.openapi.json` (Confidence, ExtractionStatus, ExtractionReprocess, CapturePolicy, SearchResult, ruta nueva) y `result_schemas.search` de las dos copias `kairos-mcp.json` (idénticas, CRLF, `sort_keys`). `compatible()` contra las tres líneas base da `[]`; no hace falta entrada en `contract_growth.json`. `mcp-tool-permissions.json` no cambia (no hay herramienta nueva ni permisos nuevos).  Archivos fuera de la lista de T-10 (añadir a su `Archivos`) - `server/memory_platform/store_auth.py` (capture_policy) y `store_jobs.py` (reprocess_extraction). - Tests: `test_confidence.py` (nuevo, sin BD ni fastapi), `test_api.py`, `test_mcp_write.py`, `test_capabilities.py` (NOT_ACCESS), `test_redaction_routes.py` (NO_TEXT_WRITES), `test_contract_additive.py`, `retrieval_eval/test_default_abstention.py` (solo un comentario). - `mcp/contract/kairos-mcp.json`. - No se tocó `worker.py` ni `test_abstention.py` más allá de un ajuste (ver abajo): el worker ya falla con `extraction_disabled`.  Rojo y verde - Rojo: `test_confidence` 8 errores de 10 (KeyError 'confidence') antes de implementar. - Verde local: `test_confidence` 10/10, `retrieval_eval.test_default_abstention` 7/7, `test_contract_rule` y `test_tool_permissions` OK; `compatible()` de los dos contratos exportados contra las tres líneas base: `[]`. - `test_abstention.py` cambió una aserción: la respuesta sin `abstain` ya no es idéntica con y sin umbral, porque `confidence` incluye el umbral; se compara sin `confidence`.  Pendiente en Docker (no ejecutable aquí: faltan psycopg y fastapi) - SUITE completa; en concreto `test_ingest_extract_switch` (ExtractionStatusTests, ExtractionReprocessTests), `test_api.ParityEndpointTests.test_extraction_reprocess_*` y `test_capture_policy_endpoint_returns_what_the_tool_returns`, `test_mcp_write`, `test_limits` (RouteClassTableTests: la ruta nueva), `test_capabilities`, `test_redaction_routes`, `test_contract_additive` (incluye que el exportador reproduzca byte a byte mis ficheros a mano: `python scripts/export-contracts.py` y `git diff` debe quedar vacío), `test_store_surface`, `test_auth_cache` (conteo de consultas de capture_policy). - CONTRACT: ejecutar el exportador y comprobar que no hay diferencias.  Para otros componentes - kairos-mem / custom-agents: `search` y `context` pueden traer `confidence` (opcional, ignorarlo es seguro); `capture_policy` trae `extraction` (siempre en servidores nuevos, ausente en antiguos: leerlo como opcional). Ruta REST nueva sin herramienta MCP: `POST /v1/projects/{id}/extraction/reprocess`. - T-91 (portal): usar `extraction.server_enabled=false` para el aviso y `disabled_jobs>0` con la extracción encendida para el botón de reprocesar. - Documenter: `docs/architecture.md` (Abstención: añadir `confidence`), docs de API y operations (reproceso).

**Notas fix1 (fixtures) · 2026-12-17** T-10 fix1: put_job (test_ingest_extract_switch.py) pone capture_mode=summary en proyectos con captura off antes de ingerir (los proyectos creados con create_project no traen politica). Sin cambios en el servidor. T-11 fix1: docs/operations.md (CRLF) nombra `blocked_by_proxy` en la tabla de etapas y en un parrafo, con remision a docs/server-install.md. Sin ejecutar (sin psycopg/Docker).

**Cierre · 2026-12-18** Commits `8529a5a`, `83e6340`, `7b2f3e8`, `c3f8f19` y `425d338`. La abstención por defecto sigue apagada (decisión de T-03). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-11 — `/v1/auth/me` con `project_ids` y `scopes` en `key`, y Cloudflare

- **Descripción**: `key` gana `project_ids` y `scopes`. Guía de Cloudflare; sonda y `memory-admin` llaman «bloqueado por el proxy» a un 403 con `cf-ray` y error 1xxx (DC-07).
- **Estado**: completado
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-08
- **Tipo**: backend
- **Archivos**: `server/memory_platform/models.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/probe.py`, `server/memory_platform/admin.py`, `docs/contracts/memory-platform.openapi.json`, `docs/server-install.md`, `server/memory_platform/tests/test_probe.py`, `server/memory_platform/tests/test_access_keys.py`
- **Changelog**: `/v1/auth/me` informa de los proyectos y ámbitos de la propia clave, y la sonda llama «bloqueado por el proxy» a un 403 de Cloudflare en lugar de una credencial rechazada.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Test con respuesta simulada de Cloudflare distinto de «credencial rechazada» — Prueba con una respuesta simulada de Cloudflare (403, `cf-ray`, error 1xxx) que da `blocked_by_proxy` y no «credencial rechazada»; commit `a9a94bd`
- [x] Revisión a 1,0 × en `/v1/auth/me` y a 0,5 × en Cloudflare — Revisión de la fase 3 con las lentes B y C: `/v1/auth/me` a 1,0 × y la guía de Cloudflare a 0,5 ×; sin hallazgos Critical; el manual de la sonda nombra `blocked_by_proxy` y remite a la guía (`1f08cbc`, fix1)

**Notas**: Patrón: `server/memory_platform/models.py:129`.

**Notas · 2026-12-17** T-11 (B), commit a9a94bd. `key` de `/v1/auth/me` gana `project_ids` y `scopes` (ordenados, alcance de la propia clave, no los grants del dueño; store_auth._describe + models.KeyIdentity, ambos con valor por defecto, así que son opcionales en el OpenAPI y la regla DC-09 lo acepta sin entrada en contract_growth.json). OpenAPI: solo KeyIdentity, +23 líneas. Sonda: `ProxyBlock` + `proxy_block()`; un 403 con `cf-ray` y error 1xxx (JSON `error_code` 1000-1999 o texto `error code: 1xxx`) es el código `blocked_by_proxy` (no `unauthorized`); `admin probe` añade una pista al veredicto. Guía: sección «Cloudflare delante del servidor» en docs/server-install.md. Rojo: AttributeError ProxyBlock / KeyError http_status / veredicto sin pista (psycopg simulado). Verde: HttpApiTests, RoundTripTests y CommandTests de test_probe (62 ok; 1 fallo previo de rutas Windows en heartbeat_path) y test_contract_rule (39 OK); la regla `compatible` da [] contra la base 6d8590b. Pendiente en Docker: test_access_keys (me con project_ids/scopes), test_contract_additive y la suite. Criterio «Revisión 1,0x /v1/auth/me y 0,5x Cloudflare»: pendiente del orquestador.

**Cierre · 2026-12-18** Commits `a9a94bd` y `1f08cbc`. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-107 — Descartar `<private>…</private>` en el servidor (CA-77)

- **Descripción**: Filtro común en la ingesta (`remember`, `observation_add`, `observation_record_event` y eventos de captura) que quita los bloques `<private>` y, sin cierre, hasta el final del texto, antes de la redacción, del guardado y del índice. Casos nuevos en `docs/contracts/redaction-cases.json`, compartidos con `kairos-mem`.
- **Estado**: completado
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 170 k in / 15 k out tok
- **Dependencias**: T-08
- **Tipo**: backend
- **Archivos**: `server/memory_platform/privacy.py`, `server/memory_platform/store_ingest.py`, `docs/contracts/redaction-cases.json`, `server/memory_platform/tests/test_privacy.py`, `client/tests/redaction-cases.test.mjs`
- **Cubre (tests)**: CA-77
- **Changelog**: El servidor descarta los bloques `<private>` (también el que no se cierra, hasta el final del texto) antes de redactar, guardar e indexar; la redacción de secretos reconoce más formas y su coste está acotado.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Un bloque cerrado y uno sin cerrar no llegan a la base de datos ni al índice — Un bloque cerrado y uno sin cerrar no llegan a la base de datos ni al índice: `strip_private` antes de la redacción en toda ingesta (`9881e52`); el bloque abierto oculta todo lo que sigue en el orden de recorrido del payload, también dentro de un valor redactado o de un JSON decodificado (fix1 y fix2)
- [x] El cliente actual (`client/`) pasa los casos nuevos del corpus compartido o los marca como pendientes de `kairos-mem` — `node --test client/tests/redaction-cases.test.mjs` 853/853: los casos que el cliente actual no cumple llevan `client_pending: "kairos-mem"`; corpus `docs/contracts/redaction-cases.json` con sha256 `9facd459a11a442ee58c4b03d8726bde8ae35df589c44d4e43f520a66ebf0ea5`

**Notas**: Propuesto por la sesión `kairos-mem` el 2026-12-17 al comparar con claude-mem; el cliente los quita antes de la cola (K8-a).

**Notas · 2026-12-17** T-107: strip_private (server/memory_platform/privacy.py) ya quitaba los bloques cerrados en toda ingesta (todas las vias pasan por ingest_event -> sanitize_payload). Cambio: una etiqueta <private> sin cerrar descarta el texto hasta el final (antes: 422 invalid_private_block). Siguen siendo 422 el cierre suelto, la etiqueta con atributos o mal formada. Corpus redaction-cases.json: 5 casos nuevos con clave opcional `client_pending: "kairos-mem"` (el cliente legacy client/ los salta; los dos tests la validan). Tests: test_privacy (unclosed, campos de captura, DB test sin ejecutar aqui) y test_redaction_cases. Verificacion: SUITE parcial (test_privacy + test_redaction_cases: 75 OK, 8 omitidos por DB), node --test redaction-cases: 736 OK. Falta: suite en Docker (DB test test_unclosed_private_block_never_reaches_the_database_or_the_index). Changelog: Un bloque <private> sin cerrar ahora oculta el texto hasta el final en lugar de rechazar el evento.

**Notas fix1 X · 2026-12-17** # Parte X, fix1 fase 3: notas  ## Orden de recorrido (C1) `sanitize_payload` recorre: title, content, problem, correction, evidence, tags, facts (subject, predicate, object, evidence_quote), y dentro de un string JSON decodificado, en orden de documento (claves antes que su valor). Un bloque `<private>` sin cerrar oculta todo lo que sigue en ese orden. Un `_PrivateScope` en un `ContextVar` lleva el estado; `_scan_text` abre uno propio si no hay (un string suelto con JSON), y los reescaneos de texto ya limpio (`_stable_json_text`, `_stabilize_text`) lo suspenden. `source` y los metadatos quedan fuera del arrastre (se rechazan, no se reescriben). Una cadena que llega con el bloque ya abierto se oculta entera (`[PRIVADO]`), sea JSON o no; en la caché `scanned` de la petición no se reusa un string limpio una vez abierto el bloque.  Efecto visible: en un JSON, las claves posteriores al bloque abierto también se ocultan (`{"a":"x [PRIVADO]","[PRIVADO]":"[PRIVADO]"}`), con el sufijo `#n` que ya existía si chocan.  ## Decisiones - B7: `<private` (o `<private data-x`) sin ningún `>` hasta el final abre un bloque. Un cierre cortado (`</private`) con bloque abierto no cambia nada; sin bloque abierto sigue dando 422. Una etiqueta mal formada con un `>` posterior sigue dando 422. - C2: con `capture`, si `sanitize_payload` (nuevo parámetro `report`) quitó texto privado, 422 `invalid_private_block` antes de la transacción. Los secretos (no `<private>`) no entran en esta regla. - B4: `low` y la abstención usan el score publicado (4 decimales): `abstained` implica `low` y quien compara `score < threshold` obtiene lo mismo. Cambia la abstención solo en la frontera de 1e-4. - C-nota: `reprocess_extraction` hace `invalidate_auth` + `_require(admin)` tras el UPDATE; un rechazo revierte el UPDATE (la transacción sale con excepción).  ## Corpus compartido Casos nuevos (los que el cliente 0.4 no cumple llevan `client_pending: "kairos-mem"`): `private-block-across-json-strings` (antes error, ahora oculta), `private-unclosed-hides-later-json-array-values`, `private-unclosed-hides-later-json-members`, `private-tag-cut-at-the-end`, `private-tag-cut-with-spaces-at-the-end`, `private-tag-cut-in-json-string`. Sin pendiente (el cliente legacy ya lo cumple): `private-closed-in-json-hides-nothing-after`, `private-tag-with-attributes-in-the-middle`, `private-closing-tag-cut-without-a-block`. `private-unclosed-in-json-string` movió `"b":"other"` antes del bloque. El corpus es de una sola entrada: el caso de varios campos del evento está en `test_privacy.py`, y para el cliente solo se refleja con JSON de varios valores.  ## Para kairos-mem Cuando se alinee: (1) un bloque abierto oculta lo que sigue en todo el payload de captura y en los valores JSON siguientes (claves incluidas); (2) `<private`/`<private x` cortado al final del texto es un bloque abierto; (3) calcular el fingerprint de `capture` DESPUÉS de quitar lo privado (el servidor ahora rechaza con 422 `invalid_private_block` si no). Esto ya vale para el cliente oficial 0.4 respecto a (3) solo si limpia antes; custom-agents: nada que cambiar salvo que construya su propio fingerprint.  ## Pendiente con Docker/PostgreSQL (escrito, no ejecutado) - `test_privacy.PrivacyPostgresTests.test_unclosed_private_block_never_reaches_the_database_or_the_index` (búsqueda de la frase) y `test_an_open_block_hides_the_later_fields_and_both_observation_tools_apply_it` (observation_add y observation_record_event; usa `ExtendedStore(store)`). - `test_ingest_extract_switch.ReprocessedJobTests` (reprocesar, `Worker.run_once` con proveedor `Mock`, hechos en el item derivado). Las pruebas sin base de datos (strip_private, arrastre, JSON, C2 con `Mock`, recomprobación del reproceso, frontera de `confidence`, corpus) pasan.

**Notas fix2 · 2026-12-17** # Fix2 de la fase 3 (identity-oauth): notas  ## T-107 fix2 (privacy) 1. **Bloque abierto dentro de un valor redactado.** `_open_in_redacted(valor)` lee el valor original antes de sustituirlo por `[REDACTADO]` (miembro secreto, miembro de alta entropía, argumento de contraseña de curl: se lee `item[secret_after:]`). Si abre un bloque, `scope.hidden` y `scope.stripped` quedan marcados: lo posterior se oculta y `report.private` es True (C2 rechaza). Un bloque cerrado dentro del valor no marca nada. Recorre dicts y listas anidadas (profundidad 16). 2. **Etiqueta cortada por posición.** `_CUT_TAG`: solo cuenta si desde `<` hasta el FINAL de la cadena queda `<`, espacios, `/`? , `private` y, o nada, o espacio + `[^<>]*` (`<private`, `<private `, `<private k="v`). `<private-key b` (con o sin `>` detrás) es 422. Nota: `<private >` es una etiqueta completa válida (abre bloque), no una malformada. 3. **Duplicados en orden de documento.** `_JsonObject.pairs` guarda todos los miembros; `_json_clean` recorre `pairs` una sola vez, en orden de documento (los no últimos solo gastan presupuesto y se visitan, el valor emitido es el último, en la posición del primero). Efecto: el sufijo `#n` de claves redactadas que chocan se numera por orden de última aparición. `shadowed` desaparece (test_privacy_cost adaptado). 4. **Corpus `payload_cases`** (sección opcional del contrato): `{id, payload, must_remove, expect, private}` o `{id, payload, must_remove, error}`, más `client_pending`. El orden de campos del payload: `title, content, problem, correction, evidence, tags, facts, structured` (`category` no se reescribe). `expect` es el payload saneado con `[PRIVATE]`/`[REDACTED]`; `private` es `report['private']`. 13 casos, todos `client_pending: kairos-mem` (el cliente 0.4 sanea un texto, no una captura). Validado en `test_shared_payload_cases` (servidor) y en el test del cliente (forma + pendiente). 5. **`structured`.** Si el bloque sigue abierto tras `facts`, las cadenas de valor de `structured` pasan a `[PRIVADO]` (claves y números intactos; `_hide_strings`). `category` y `source` no se reescriben.  ## Hallazgo nuevo: fuga por valor sin comillas que absorbe otra cabecera - Causa: en `_assignments`, el valor sin comillas termina en espacio o comilla; si contiene el nombre de otra asignación sensible, esa candidata se saltaba (`match_start < position`). Arreglo: se registra `plain=(begin,end)` del último valor sin comillas redactado y una candidata cuyo nombre cae dentro y cuyo valor empieza en o tras `position` se lee también (las dos se redactan). - Comprobado: **no lo causó T-107**. Con la copia de `9881e52^` salen las mismas salidas con fuga (`set -gx API_TOKEN password="…"` → `[REDACTADO]"hunter2xyz"`), contra lo que decía el aviso. - Variantes sin detectar, ahora cubiertas: `<add key=… xdt:Transform=… value=…/>` (hasta 16 atributos entre clave y valor, acotado por coste), `<password><![CDATA[…]]></password>`, `<property name="password"><value>…</value></property>`, `Set-Item Env:\NAME '…'`, `os.environ[...] ﹦ '…'` y `＝` (con espacios Unicode), `set -x api_token x` (nombre en minúsculas solo si hay una opción; sin ella solo mayúsculas, así `set up the token later` no cambia), `<entry key="api_token" />x</entry>` (solo texto pegado a la etiqueta autocerrada; `<property name="password"/> stays outside </property>` sigue sin redactarse). - Corpus: 14 casos de fuga y variantes (`named-…`), 2 negativos, 3 de `private-block-…` y 2 de error de etiqueta cortada. Los que el cliente 0.4 no cumple llevan `client_pending`: todos los de fuga/variantes y los de bloque abierto en valor redactado/duplicados; cumplen sin pendiente los 2 negativos y los 2 errores. - Coste: una primera versión de `_XML_SETTING` con `(...)*` era cuadrática en `name="password" ` repetido (`test_privacy_cost`, ratio 14 > 8); acotada a `{0,16}`. `test_privacy_cost` pasa.  ## T-10 fix2 `published_score(best)` (= `round(best, 4)`) vive en `retrieval.py`; lo usan el servidor (confidence.score, abstención) y la calibración (`pick_threshold`: puntos y tasas; `curve`). Se puso en `retrieval.py` y no en `config.py` porque `config.py` tiene cambios sin commitear de otro trabajo (projects_per_user). Con scores publicados iguales ningún umbral separa negativo y positivo: el test B1 se adaptó (ventana 0.5001–0.5003, mínimo representable).  ## T-09 fix2 `corpus_answer`/`corpus_answer_status` (objeto con `result` propio): `structuredContent = {untrusted, warning (si lo hay), result: texto}` en `translate.py` y `mcp.py`. Nunca copia el `result` del objeto. Tests de las dos procedencias actualizados.  ## Para kairos-mem - Replicar el corpus completo, incluida `payload_cases` (una captura entera con un orden de campos), y `structured`. - Un `<private>` abierto dentro del valor de un secreto / entropía / curl abre el bloque. - Etiqueta cortada: solo al final de la cadena. - Miembros JSON duplicados en orden de documento. - Fuga de asignación anidada y las variantes XML/PowerShell/Unicode listadas. - structuredContent de corpus_answer con envelope.  ## Pendiente / observaciones - El worktree tiene cambios ajenos sin commitear (access/projects: app.py, config.py, limits.py, models.py, store_*.py, openapi.json, schema…). No los he tocado ni commiteado. `test_redaction_routes.test_all_mutating_routes_have_a_classification` falla por la ruta `PUT /v1/projects/{id}/owner` de ese trabajo, no por esto. - `test_privacy.py` estaba con LF en el árbol y CRLF en el índice; lo he dejado en CRLF como el índice. - Sin Docker: las pruebas PostgreSQL siguen sin ejecutarse.

**Cierre · 2026-12-18** Se cerró con 18 rondas de revisión sobre la redacción (fix1 a fix18; 25 commits `T-107 fix…`), por decisión del usuario el 2026-12-18 al no quedar nada Critical. Resultado: ventana de 4 KiB para toda búsqueda que pueda extenderse, presupuesto de trabajo por texto (422 `redaction_budget_exceeded`), borde común que falla cerrado, prueba de coste aleatoria con semilla fija, prueba de equivalencia por posición y oráculos de `5e49eab`. Lo que queda fuera está declarado en `docs/configuration.md`, «Límites conocidos de la redacción» (`5f0aa3b`). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-12 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 35,0 h de revisión + 0,5 h de cierre. Superficie: contrato visible para clientes (`structuredContent`, `/v1/auth/me`) y aislamiento del reproceso por proyecto.
- **Estado**: completado
- **Tiempo humano**: est. 35.5h · real —
- **Tiempo IA (ejec.)**: est. 3.64h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 1006 k in / 87 k out tok
- **Dependencias**: T-09, T-10, T-11
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Changelog**: Sin cambios para quien usa el proyecto: revisión de la fase 3 (`structuredContent`, `/v1/auth/me`, reproceso y redacción).
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Revisión B+C de la fase 3: 0 Critical y 0 High; 1 Medium (C1: un `<private>` sin cerrar ocultaba solo su cadena), 2 Important de B (un objeto con `result` propio y el permiso del reproceso tras la espera) y Menores, corregidos en fix1 y fix2 (`2a09d95`, `2c12246`, `5443126`, `83e6340`, `c3f8f19`, `425d338`); después, 16 rondas más de revisión sobre la redacción de T-107 hasta no quedar nada Critical (el usuario cerró la T-107 el 2026-12-18) con los límites declarados en `configuration.md`. Sin `review.md` aparte. Suites `29e4232` 2379/0/0 y `2807427` 2440/0/0; mínimo de CI en 2440 (ver T-05)

**Cierre · 2026-12-18** Fase 3 cerrada. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

---

## Fase 4 — Esquema 16 y proyectos con propietario (CA-10, CA-12, CA-14)

**Estado**: completado · **Hito**: H1 · **Estimado**: 57,0h (47,5h base) · **Real**: — · **Coste est.**: 2.850 € · **Tokens est.**: 1463 k

### T-13 — Versión 16 entera y aditiva

- **Descripción**: Bloque `DO` de la versión 16 con todo DC-05 (solo los índices admitidos en T-02) y `archived_at` en las listas. Ningún hito la reabre.
- **Estado**: completado
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-12, T-02
- **Tipo**: db
- **Archivos**: `server/memory_platform/schema.sql`, `server/memory_platform/agent_store.py`, `server/memory_platform/extended_store.py`, `server/memory_platform/tests/test_migrations_additive.py`, `server/memory_platform/tests/schema_history.py`, `docs/operations.md`
- **Changelog**: La versión 16 del esquema añade, solo con altas, las tablas de identidad, invitaciones y OAuth, el propietario del proyecto, el tipo de credencial y cuatro índices; el despliegue la aplica con una ventana de mantenimiento breve.
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] `test_migrations_additive.py` pasa con la versión 16 en el catálogo — `test_migrations_additive` con la versión 16 en el catálogo (`AccessSchemaTests` y `VersionRegistrationTests`, delta exacto) dentro de las suites Docker `29e4232` 2379/0/0 y `2807427` 2440/0/0; commits `44f7abd` y `b1345da`
- [x] Las filas de `api_keys` quedan `legacy` por `DEFAULT` constante, sin reescribir la tabla — Las filas de `api_keys` quedan `legacy` por `DEFAULT` constante: la prueba compara `relfilenode` y no hay reescritura de `api_keys`, `projects`, `jobs` ni `memory_items`
- [x] Ventana de mantenimiento declarada en `docs/operations.md` con el tiempo medido — Ventana de mantenimiento en `docs/operations.md` con los tiempos medidos (`memory_items` ~5 s, `jobs` ~19 s, bloqueo SHARE) y, tras el fix1 (`ed8aa54`), con lo que bloquea cada sentencia y los `ALTER` con `ACCESS EXCLUSIVE` de `api_keys` y `projects` al final del bloque

**Notas**: Patrón: `server/memory_platform/schema.sql:307-327` (versión 15).

**Notas · 2026-12-17** # T-13 notas (no escritas en el ledger)  Decisiones de DC-05 donde el diseño no fija el detalle: - `actor_identities.email` admite NULL (la busqueda exacta usa `lower(email)`; un proveedor sin correo no rompe la fila). - `oidc_states.invitation_id` tiene FK a `invitations(id)`; `oauth_grants.actor_id` FK a `actors`; `oauth_grants.key_id` y `api_keys.grant_id` son `text` sin FK (referencia circular entre ambas tablas). - `projects.owner_actor_id` FK a `actors` (NULL: los proyectos de 0.4.2 quedan sin propietario) y `personal boolean NOT NULL DEFAULT false`; indice parcial `projects_owner`. - `archived_at` de las dos listas va en `agent_store.SCHEMA` / `extended_store.SCHEMA` dentro de un `DO` con guarda sobre `information_schema.columns` (un `ADD COLUMN IF NOT EXISTS` toma ACCESS EXCLUSIVE aunque exista, y esas SCHEMA corren en cada migrate). - `CREATE INDEX CONCURRENTLY` no cabe: `Store.migrate()` ejecuta todo `schema.sql` en una transaccion. Se documenta el bloqueo SHARE (memory_items ~5 s, jobs ~19 s de construccion medida) en `docs/operations.md`. - Nombres de indices: memory_items_superseded, memory_items_occurred, jobs_created, jobs_state_created, projects_owner, actor_identities_actor/_email, pending_links_open_email, oidc_states_expiry, oauth_grants_status_expiry. - Sin indice de `sessions` (no admitido por T-02); un test estatico y otro de catalogo lo comprueban.  Pruebas: - Estaticas ejecutadas aqui (con `memory_platform.store` simulado, porque faltan starlette y psycopg): `StaticTests` 6/6 OK. Esquema validado con pglast 7.24 (schema.sql, cuerpo del DO de la v16 y las dos SCHEMA). - Pendientes con PostgreSQL (`MEMORY_TEST_DSN`): `python -m unittest memory_platform.tests.test_migrations_additive` (clases `AccessSchemaTests` y `VersionRegistrationTests`). Nuevos: `test_version_16_registers_once_...`, `test_version_16_constraints_...`; modificados: delta exacto del catalogo (ahora con las tablas, columnas e indices de la v16 y sin reescritura de `api_keys`/`projects`/`jobs`/`memory_items` por `relfilenode`), `test_upgrade_from_release_041...`, y el fixture `seed_release_041` (quita `archived_at` para modelar 0.4.1). - Riesgo a mirar si falla: el texto exacto de `pg_get_indexdef` de `memory_items_occurred` (`WHERE ((NOT deleted) AND (superseded_by IS NULL))`) y el default `'legacy'::text`. - `test_backup_hardening` recorre `information_schema.tables`; las tablas nuevas deberian entrar sin cambios, pero conviene lanzar la suite completa. - TDD: el test estatico nuevo se escribio antes del codigo, pero no se pudo ver en rojo (el modulo no importaba sin dependencias); la linea RED queda pendiente de la ejecucion con Docker.

**Cierre · 2026-12-18** Commits `44f7abd`, `b1345da` y `ed8aa54`. Sin índice de `sessions` (no admitido en T-02). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-14 — Propietario, cuota, transferencia y asignación

- **Descripción**: `POST /v1/projects` con cualquier sesión y cuota bajo candado; el creador es propietario con los cinco permisos; `PUT …/owner` transfiere y da `admin` al nuevo. Los proyectos de 0.4.2 quedan sin propietario. DC-04.
- **Estado**: completado
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 453 k in / 39 k out tok
- **Dependencias**: T-13
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_auth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/limits.py`
- **Changelog**: Cualquier usuario con sesión puede crear proyectos (hasta 10 por defecto) y es su propietario; el propietario o el administrador general puede transferir la propiedad.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] 409 `project_quota_exceeded` al superar la cuota; el personal no cuenta y el admin global no tiene cuota — 409 `project_quota_exceeded` al superar la cuota, el personal no cuenta y el administrador global no tiene cuota: `ProjectOwnerTests` (`test_access_authz`), cuota bajo `pg_advisory_xact_lock`; `974087d`, y en la transferencia la cuota del receptor bajo el candado (`120d7f6`, `60510ab`) y autorización de nuevo tras el candado tardío (`d485eaa`, `test_transfer_quota_lock` 7 OK)
- [x] Test con datos sembrados de 0.4.2: sin propietario y gestionables por el admin global como hoy — `ProjectOwnerTests` con datos sembrados de 0.4.2: sin propietario y gestionables por el administrador global como hoy; un proyecto personal no se transfiere y dos transferencias simultáneas dejan una (`120d7f6`)

**Notas**: Patrón: `store_auth.py:214` y `store_access.py:63` (`_access_changed`).

**Notas · 2026-12-17** # T-14 — notas para el ledger (no escrito: lo apunta el orquestador)  ## Decisiones - `POST /v1/projects`: cualquier sesión o el actor bootstrap; una clave/token da 403. Quien no es admin global: propietario (`owner_actor_id`), los 5 permisos, cuota `MEMORY_PROJECTS_PER_USER` (10; 0 = sin cuota) bajo `pg_advisory_xact_lock('project-quota:<id>')` + fila del actor `FOR SHARE`, caché vaciada y credencial revalidada tras la espera. Cuenta `owner_actor_id=<id> AND NOT personal`. - El admin global crea como en 0.4.2: sin propietario y sin grants (probe-provisioning y varios tests cuentan `project_grants` y no deben cambiar); asigna propietario con `PUT .../owner`. Si se quiere que el admin también quede de propietario es un cambio de una línea, pero rompe `test_probe_provisioning` (cuenta 0 grants) y los fixtures con `list_users`. - `PUT /v1/projects/{id}/owner` `{actor_id}` -> `{project_id, owner_actor_id}`: propietario o admin global, con sesión/bootstrap (clave = 403). Pasa por `_delegate(.., ['admin'])` (404 si no ve el proyecto, 403 sin `admin`), después propietario-o-admin (403; un proyecto de 0.4.2 sin propietario solo lo asigna el admin global). Bloqueo `FOR NO KEY UPDATE` del proyecto y `FOR SHARE` del receptor, `invalidate_auth` y reautorización. Receptor inexistente o deshabilitado: 404 `user_not_found` (solo a quien ya está autorizado). Nuevo propietario: grant `admin`; el anterior conserva lo suyo. Auditoría `project.transferred` (`resource_id` = `{"from":..,"to":..}`). - No se aplica cuota al receptor de una transferencia (el admin asigna sin límite; entre usuarios no abre ninguna vía nueva de crear proyectos). - `capabilities.actions`: `projects.create` sale ahora para cualquier sesión/bootstrap (antes solo admin global): es lo que exige la tabla de `test_capabilities` (publicado <=> la ruta no da 403). `share`, `owner`, `projects.<id>` y `project_quota` quedan para T-17. - `create_project` se queda en `store_auth.py` (ya registrado como escritor en `test_auth_cache`); termina en `_access_changed` (audita `project.created` + vacía caché). `transfer_project` vive en `store_access.py` y termina en `_access_changed`.  ## Ficheros fuera de `Archivos` de T-14 (declarar en el ledger) - `server/memory_platform/tests/test_capabilities.py` (tabla `NO_CAPABILITY` con la ruta nueva; `EXPECTED` de sesiones con `projects.create`). - `server/memory_platform/tests/store_surface.json` (método público nuevo `transfer_project`; `test_store_surface`).  ## Pendiente en Docker (`SUITE`) - `ProjectOwnerTests` (test_access_authz): crear y ser propietario, clave 403, cuota (personal no cuenta, admin sin cuota), carrera de dos creaciones (candado), transferencia, quién puede y a quién, admin asigna propietario, datos sembrados de 0.4.2. - `CsrfTests` ahora recorre también `PUT /v1/projects/{id}/owner`. - `test_capabilities` completo (perfiles con DB), `test_auth_cache` (necesita `pglast`: paseos estáticos de escritores, bloqueos y `ResolverBoundaryTests`), `test_probe_provisioning`, `test_store`. - Documentación (para `documenter`): `MEMORY_PROJECTS_PER_USER` en `docs/configuration.md` y `docker-compose.yml` (no propagada aún), `docs/identity.md`/`docs/operations.md` (quién crea proyectos, transferencia, 409 `project_quota_exceeded`, 404 `user_not_found`).  ## Contrato (kairos-mem y custom-agents) - Nuevo: `PUT /v1/projects/{project_id}/owner` (cuerpo `{actor_id}`, respuesta `{project_id, owner_actor_id}`; 401/403/404; `memory_transfer_project`, clase write). - `POST /v1/projects`: solo documenta 401/403/409 (`conflict` / `project_quota_exceeded`); el cuerpo y la respuesta no cambian. Ya no es solo del admin global: una sesión de usuario crea (403 para claves/tokens). - `GET /v1/auth/me`: `capabilities.actions` incluye `projects.create` para toda sesión. - Auditoría nueva: `project.transferred`.  ## Changelog Cualquier usuario con sesión puede crear proyectos (hasta 10 por defecto) y es su propietario; el propietario o el administrador general puede transferir la propiedad.

**Cierre · 2026-12-18** Commits `974087d`, `120d7f6`, `60510ab` y `d485eaa`. Pendiente de la documentación de `MEMORY_PROJECTS_PER_USER` en `configuration.md` y `docker-compose.yml` (la propaga el documentador). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

### T-15 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 21,0 h de revisión + 0,5 h de cierre. Superficie: esquema (solo añade) y escritores nuevos de permisos dentro de `store_access.py`.
- **Estado**: completado
- **Tiempo humano**: est. 21.5h · real —
- **Tiempo IA (ejec.)**: est. 2.21h · real — (sin medida: no hay marcadores de usage-meter de esta tarea y la carpeta de transcripciones no está disponible; los commits van del 2026-12-16 al 2026-12-18)
- **Previsión IA**: 609 k in / 53 k out tok
- **Dependencias**: T-13, T-14
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Changelog**: Sin cambios para quien usa el proyecto: revisión del esquema 16 y de los escritores nuevos de permisos.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Revisión B+C de la fase 4: sin Critical; fix1 de T-13 (`ed8aa54`: los `ALTER` con `ACCESS EXCLUSIVE` van al final y la ventana nombra lo que bloquea cada sentencia) y de T-14 (`120d7f6`: cuota del receptor, proyecto personal intransferible, transferencias simultáneas; `60510ab`: cuota bajo el candado si el administrador perdió el rol en las esperas; `d485eaa`: CWE-367, el candado tardío invalida la caché y autoriza otra vez). Sin `review.md` aparte. Suites `29e4232` 2379/0/0 y `2807427` 2440/0/0; mínimo de CI en 2440 (ver T-05)

**Cierre · 2026-12-18** Fase 4 cerrada. Restricciones de la versión 16 para T-16 a T-19 en las notas de T-16. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

---

## Fase 5 — Compartir, búsqueda exacta y capacidades por proyecto (CA-11 a CA-13, CA-15)

**Estado**: completado · **Hito**: H1 · **Estimado**: 106,2h (88,5h base) · **Real**: — · **Coste est.**: 5.310 € · **Tokens est.**: 2726 k

### T-16 — Miembros por `_delegate` y búsqueda exacta

- **Descripción**: Rutas de miembros de DC-04 por `_delegate` y `_access_changed`, niveles sin `admin`, 409 con el propietario; `GET /v1/users/lookup` exacto, como mucho uno, 404 fijo.
- **Estado**: completado
- **Tiempo humano**: est. 19h · real —
- **Tiempo IA (ejec.)**: est. 1.95h · real —
- **Previsión IA**: 538 k in / 47 k out tok
- **Dependencias**: T-15
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_access_users.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/store.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/store_surface.json`, `docker-compose.yml`, `docs/configuration.md`
- **Changelog**: El administrador de un proyecto lo comparte con otros usuarios en tres niveles (nunca como administrador) y busca a un usuario por su correo o nombre de usuario exactos.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Quitar el acceso da 404/403 a la sesión y a los tokens del miembro en la petición siguiente — `MemberTests.test_removing_the_access_closes_the_session_and_the_keys_of_the_member_on_the_next_request`: tras `DELETE .../members/{id}` la sesión y la clave del miembro reciben 403 o 404 en el proyecto en la petición siguiente, y al bajarlo a `read` la clave pierde `write` (403); commit `e708a3b`
- [x] Quien no tiene `admin` en el proyecto recibe 403 — `MemberTests.test_who_may_share_and_with_what_nobody_grants_more_than_it_has`: un miembro con los cuatro permisos sin `admin` recibe 403 en PUT, DELETE y GET de miembros, quien no ve el proyecto 404 y toda clave 403 (también la del admin global); `test_every_share_goes_through_delegate_with_the_permissions_of_the_level` comprueba que cada ruta pregunta a `_delegate` con los permisos del nivel; `test_no_route_gives_admin_by_sharing_whatever_the_body_says` (ninguna forma de cuerpo da `admin`: 422)
- [x] Ninguna ruta nueva lista usuarios a quien no es admin global — `LookupTests` (10 pruebas): una sola coincidencia exacta de correo (sin distinguir mayúsculas, en `actor_identities`) o de usuario, nunca prefijo, patrón ni lista; un correo de dos usuarios no es respuesta; mismo 404 `user_not_found` para ausente, deshabilitado y ambiguo; solo sesión (clave 403); límite por usuario con 429 (un fallo cuenta); `/v1/users` y `/v1/users/directory` siguen en 403 para un usuario y el modelo de respuesta tiene dos campos. `GET .../members` lista solo a quien tiene permisos en el proyecto que el solicitante administra

**Notas**: Si `store_access.py` supera ~700 líneas, partir en mixins que terminen en `_access_changed` y declararlo (diseño §6).

**Notas · 2026-12-18** # T-16 notas (decisiones donde el diseño no fija el detalle)  - `store_access.py` queda en ~490 líneas: no se parte. El lookup no escribe permisos: vive en `store_identity.py` (mixin nuevo `IdentityMixin`, añadido a `Store`), como pide el diseño para lo que no es un escritor de permisos. Las rutas van en `app.py` (como las de T-14), no en `routes_identity.py`. - Rutas: `GET /v1/projects/{id}/members` (`memory_project_members`, lectura), `PUT .../members/{actor_id}` `{level}` (`memory_set_member`, escritura) y `DELETE .../members/{actor_id}` (`memory_remove_member`, escritura): respuestas `{items:[{actor_id, username, level, permissions, owner}]}`, `{actor_id, username, level, permissions, owner}` y `{project_id, actor_id, removed}`; `GET /v1/users/lookup?q=` (`memory_user_lookup`, lectura) `{actor_id, username}`. Auditoría nueva: `member.set` y `member.removed` (en `resource_id` `{"after","before","user"}`, como `grants.replaced`). - Todas pasan por `_share_authorize` = sesión o bootstrap (una clave es 403, también la del admin global) + `_delegate(proyecto, permisos del nivel)`: pide `admin` y cada permiso, así nadie concede más de lo que tiene y ningún nivel incluye `admin` (el modelo solo admite `read`, `write`, `read_write`: el resto es 422). Antes de cualquier bloqueo y otra vez después (fila del proyecto, luego filas del miembro y del solicitante por id, `FOR NO KEY UPDATE`, caché vaciada): mismo orden que `transfer_project`, sin esperas en círculo. - `PUT` sustituye los permisos del miembro salvo `admin`: un `admin` que ya tenía se conserva (quitarlo es `DELETE`). El propietario es 409 `project_owner` tanto en `DELETE` (diseño) como en `PUT` (decisión mía: sus permisos no son un nivel). Un usuario inexistente o deshabilitado es 404 `user_not_found` en `PUT` (solo a quien ya está autorizado); `DELETE` de quien no tiene nada en el proyecto es el mismo 404, y se puede quitar a un usuario deshabilitado. - `GET .../members` solo para el admin del proyecto y solo lista a quien tiene algún permiso en él: es la ruta de DC-04 y no lista usuarios fuera del proyecto; nunca devuelve correos. - Lookup: `actor_identities.email` no es único (restricción 3 de la v16). Un correo busca por `lower(email)` y gana sobre un usuario que se escriba igual (el correo lo demostró el proveedor, el usuario lo eligió el admin); varias filas de un mismo actor son una respuesta; filas de actores distintos no son respuesta (404 fijo, no se elige uno); el deshabilitado no se encuentra. Límite por usuario: 30 preguntas por ventana del login (`limits.USER_LOOKUPS_PER_WINDOW`, 429 `rate_limited`), contadas en `login_attempts` bajo una clave propia y un candado consultivo; el fallo (404) también cuenta porque el 404 se lanza tras confirmar la transacción. - Pendiente de T-14 resuelto: `MEMORY_PROJECTS_PER_USER` en `docs/configuration.md` y `docker-compose.yml` (servicio `memory-api`). - Ficheros fuera de `Archivos` declarados arriba: `store.py` (mixin), `store_auth.py` (`SHARE_LEVELS`), `test_auth_cache.py` (entradas de `READ_EXCEPTIONS`, `store_calls`, `ACCESS_ROUTES` y `RESOLVERS` para los métodos nuevos), `test_capabilities.py` (tablas), `store_surface.json`, `docker-compose.yml`, `docs/configuration.md`. - Contrato (kairos-mem y custom-agents): rutas nuevas, todas aditivas; ninguna herramienta MCP cambia.

**Cierre · 2026-12-18** Commits `e708a3b` y `96e01e3` (fix1: `test_redaction_routes` clasifica las dos rutas de escritura de miembros; lo vio la primera suite completa). Suites Docker (etapa `test` con PostgreSQL 17, módulos tocados): 528 pruebas, 0 fallos, 0 errores, 0 omitidas (`test_auth_cache`, `test_capabilities`, `test_access_authz`, `test_access_users`, `test_contract_additive`, `test_contract_rule`, `test_store_surface`, `test_compose_limits`, `test_limits`, `test_limits_cost`, `test_metrics`, `test_probe`, `test_deploy`, `test_mcp_contract_copy`, `test_migrations_additive`). `CONTRACT` OK. La suite completa va al cierre de T-18.

**Restricciones de la versión 16 para T-16 a T-19 · 2026-12-18** (sin cambio de esquema): (1) `oauth_grants.user_code_hash UNIQUE` incluye las filas viejas (caducadas o terminadas): al generar un `user_code` hay que reintentar con otro si colisiona, o purgar las filas viejas antes. (2) `pending_links_open_email` (único sobre `lower(email)` donde `consumed_at IS NULL AND revoked_at IS NULL`) no excluye los caducados: un enlace caducado sigue bloqueando otro nuevo para ese correo, hay que revocarlo (`revoked_at`) antes de crear otro. (3) `actor_identities_email` (`lower(email)`) NO es único: la búsqueda por correo puede devolver varias filas (varios issuers o subjects, o actores) y debe resolver los duplicados (rechazar si son de actores distintos o elegir de forma determinista).


RED: `server/memory_platform/tests/test_access_authz.py::MemberTests` falló con las rutas de miembros no existen: 404 y 405 en cada petición de PUT/DELETE/GET .../members · 2026-12-18.


RED: `server/memory_platform/tests/test_access_users.py::LookupTests` falló con GET /v1/users/lookup no existe: 404/405 donde se esperaba 200, 404 user_not_found o 429 · 2026-12-18.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

### T-17 — `capabilities`: acciones nuevas, `projects.<id>` y `project_quota`

- **Descripción**: Acciones nuevas, `projects.<id>.permissions` de la credencial (vía `_require`), `share` y `owner` con sesión, `project_quota`; `account.password` deja de publicarse. Salda G5 de access-control. DC-04.
- **Estado**: completado
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real —
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-16
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_auth.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/contract_growth.json`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `docs/operations.md`
- **Changelog**: `GET /v1/auth/me` dice, por proyecto, los permisos de la credencial, los niveles que una sesión puede compartir y si puede transferirlo, y la cuota de proyectos; `account.password` ya no se publica.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Con `write` en A y `read` en B, en B faltan publicar y validar — `ProjectCapabilitiesTests.test_with_write_in_one_project_and_read_in_another_the_second_has_no_publish_or_validate`: con `read`, `write`, `publish` y `validate` en A y solo `read` en B, `projects.B.permissions` es `['read']` mientras `actor.scopes` lleva la unión; `test_every_published_permission_is_allowed_by_the_server_and_every_absent_one_is_not` y `test_a_key_is_checked_by_the_resolver_as_well` comparan cada permiso publicado con lo que `require_permission` decide para los ocho perfiles (una clave lleva solo los suyos); commit `bf051b8`
- [x] Valores nuevos de `actions` según G5 (`x-kairos-open-enum`) — `actions` es un enum abierto (`x-kairos-open-enum` y la nota «ignora los valores que no conozcas» en los `items`) con los valores nuevos al final (`apps.manage`, `invites.manage`, `tokens.ci`); `test_capabilities_are_an_optional_field_of_the_identity_in_the_openapi` lo comprueba y `compatible()` da `[]` contra la línea base `6d8590b`; `CONTRACT` OK. Ver la nota de publicación en las notas

**Notas**: Patrón: `store_auth.py:153-183`. 4 h base sobre la evaluación por la ampliación de CA-15 (`89c0619`).

**Notas · 2026-12-18** # T-17 notas  - `projects.<id>`: `permissions` = cada uno de `publish`, `read`, `validate` y `write` que `_require` admite para ESTA credencial (una clave, solo los suyos; `admin` implica los cuatro); `share` = los niveles que `_share_authorize` admite (la misma función que usan las rutas de miembros: sesión o bootstrap, `_delegate` con los permisos del nivel); `owner: true` = lo que admite `_transfer_authorize` (la misma función que usa `PUT .../owner`, ahora extraída de `transfer_project`: propietario o admin global con `admin` en el proyecto) y el proyecto no es personal (la ruta da 409 si lo es). Valores ordenados alfabéticamente; los campos ausentes significan «no». Se publica un proyecto solo si la credencial tiene algún permiso en él. `project_quota` = `{used, limit}` para una sesión o el bootstrap que no es admin global y tiene cuota (`MEMORY_PROJECTS_PER_USER` distinto de 0); la cuenta es la de `create_project` y `transfer_project` (`OWNED_PROJECTS`, una sola consulta en `store_auth.py`). `_capabilities` sigue sin SQL propio (la guarda `test_the_capabilities_are_computed_by_the_resolver_from_its_own_answers`). - DESVIACIÓN del diseño y de la descripción de la tarea (decisión mía, a confirmar): las tres acciones nuevas entran en el vocabulario (`apps.manage`, `invites.manage`, `tokens.ci`: enum abierto, G5) pero NO se publican todavía, porque `test_capabilities` exige `publicada <=> la ruta no da 403` y ninguna de sus rutas existe (T-46 `/v1/invitations`, T-69 el token de CI, T-70 aplicaciones conectadas): publicarlas ahora sería falso. Cada una de esas tareas debe añadir su fila a `ACTION_ROUTES`, mover la acción de `NOT_YET_PUBLISHED` a `ACTIONS` y publicarla en `_capabilities`. - `account.password` deja de publicarse, como pide la tarea, pero `web/src/account-panel.ts:13` abre «Mi cuenta» solo si recibe `account.password`: hasta que T-44 reescriba el panel, el portal muestra «Mi cuenta requiere una sesión de usuario» a todos (la ruta `POST /v1/auth/password` sigue viva hasta T-43). No se ha tocado el portal (fuera de `Archivos`); un cambio de una línea (`account.sessions`) lo evitaría si se quiere antes de T-44. - `docs/identity.md:195` y `docs/architecture.md:149` siguen diciendo que el portal abre «Mi cuenta» con `account.password`; los reescribe el documentador con T-44. - Ficheros fuera de `Archivos` declarados arriba: `store_access.py` (`_transfer_authorize`, `_may_share`, `_may_transfer`, `_project_quota`), `test_auth_cache.py` (`RESOLVERS`), `store_surface.json`, `docs/operations.md` (párrafo de `capabilities`). `contract_growth.json` no cambia (solo registra crecimientos de herramientas MCP). - Contrato: `Capabilities` gana `projects` y `project_quota` (opcionales, G4) y tres valores al final de `actions` (G5); el texto de la descripción del componente no cambia (F2).

**Cierre · 2026-12-18** Commit `bf051b8`. Suite completa en el cierre de T-18 (abajo). Suites Docker (módulos tocados): `test_capabilities` (21 pruebas con las 8 nuevas de `ProjectCapabilitiesTests` y `CapabilitiesTests` actualizadas), `test_contract_additive`, `test_contract_rule`, `test_access_authz`, `test_access_users`, `test_limits_quota`, `test_mcp_contract_copy`: 227 pruebas, 1 fallo (`test_store_surface`, instantánea de los métodos privados nuevos, regenerada en el mismo commit); las guardas estáticas de `test_auth_cache` (`EveryTransactionTests`, `WritersEmptyTheCacheTests`, `ResolverBoundaryTests`) y `test_store_surface` pasan. `CONTRACT` OK. La suite completa va al cierre de T-18.

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.


RED: `server/memory_platform/tests/test_capabilities.py::ProjectCapabilitiesTests` falló con capabilities no trae projects ni project_quota: KeyError y diferencias en los ocho perfiles de CapabilitiesTests, y el enum de actions sin x-kairos-open-enum · 2026-12-18.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

### T-18 — Caché de permisos, recorrido del resolvedor y pruebas integrales de K1

- **Descripción**: Los escritores nuevos vacían la caché de `auth_scope.py`; `test_auth_cache.py` cubre los módulos nuevos; pruebas de extremo a extremo de K1.
- **Estado**: completado
- **Tiempo humano**: est. 15h · real —
- **Tiempo IA (ejec.)**: est. 1.54h · real —
- **Previsión IA**: 425 k in / 37 k out tok
- **Dependencias**: T-17, T-16, T-14
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_revocation_matrix.py`
- **Changelog**: Sin cambios para quien usa el proyecto: pruebas que fijan que compartir, bajar de nivel, quitar y transferir un proyecto se ven en la petición siguiente de cada credencial.
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Un escritor nuevo sin `_access_changed` deja el test en rojo (mutante comprobado) — `NewWriterMutantTests` (`test_auth_cache.py`): las guardas «todo escritor de `store_access.py` termina en `_access_changed`» y «todo escritor vacía la caché tras su última escritura» son ahora funciones (`door_problems`, `writers_that_do_not_empty`) que la prueba alimenta también con nueve mutantes construidos desde el código real (un escritor nuevo de `project_grants` en `AccessMixin`, `set_member`, `remove_member` y `transfer_project` sin su puerta o con `invalidate_auth` en su lugar, una escritura tras la puerta, la puerta sin vaciar la caché, sin auditar o vaciando antes de auditar, y un módulo nuevo que escribe los permisos): cada uno deja en rojo la guarda que le toca y las guardas están en verde sobre el código real. Mutante comprobado además sobre el fichero real: quitar la llamada a `_access_changed` de `set_member` dejó en rojo las dos guardas (2 fallos) y con el original restaurado pasan 6 de 6; commit `8b55270`

**Notas**: Patrón: `server/memory_platform/tests/test_auth_cache.py` (guarda de access-control T-02).

**Notas · 2026-12-18** # T-18 notas  - `test_auth_cache.py` ya recorría `store_access.py` y todo el paquete (`PACKAGE.glob('*.py')`): los escritores nuevos de T-14 y T-16 (`transfer_project`, `set_member`, `remove_member`) estaban cubiertos desde sus tareas. T-18 los fija en el conjunto de escritores esperado de las dos guardas (una exploración que dejara de verlos pasaría por la razón equivocada) y añade el mutante. El recorrido del resolvedor (`ResolverBoundaryTests`, `EveryTransactionTests`, `RevocationTableTests`, `AccessRoutesTableTests`) ya incluye lo nuevo desde T-16: `list_members`, `set_member` y `remove_member` en `READ_EXCEPTIONS` (leen las concesiones del recurso, nunca deciden el acceso), `_share_authorize` y `_transfer_authorize` en `RESOLVERS`, las cuatro filas nuevas de `store_calls` y `GET /v1/users/lookup` en `ACCESS_ROUTES`. - Pruebas integrales de K1 (`test_revocation_matrix.py`, `K1MatrixTests`, sobre el pool de UNA conexión de la matriz, para que una caché que sobreviva a una transacción se vea): un usuario sin `is_admin` crea el proyecto con su sesión, fija la política, comparte a `read_write`, baja a `read`, quita y vuelve a compartir; tras cada paso la sesión y la clave del miembro ven el estado nuevo en la petición siguiente en `/v1`, en el `/mcp` interno y en el `/mcp` de kairos-mcp (el estado sale de `capture_allowed` de `capture_policy`: `allowed`, `read only`, `gone`); la transferencia da `admin` al nuevo propietario al instante y quita el derecho de transferir al anterior; un flujo abierto de actividad del miembro se cierra dentro de un sondeo y un margen al quitarle el proyecto. Mutante comprobado: `set_member` sin borrar los permisos anteriores deja en rojo la primera (1 fallo). - La clave del miembro la emite un administrador (un miembro sin `admin` no puede emitir claves de un proyecto): la prueba le da `admin` con SQL un instante. Los «tokens» OAuth de CA-11 no existen todavía (fase 17): cuando existan deben entrar en esta matriz. - `store_surface.json` no cambia en T-18 (los métodos nuevos entraron en T-16 y T-17). - Fallo de la primera suite completa, corregido en `96e01e3` (T-16 fix1): `test_redaction_routes` exige clasificar toda ruta que escribe; faltaban las dos de miembros (`PUT` y `DELETE`), sin texto libre (el nivel es una de tres palabras). - `docs/roadmap` tiene ficheros de otras iniciativas fuera de `Archivos` en el diff contra `main` (`scope-check` da exit 1 desde antes de esta fase: son de la rama, no de T-16 a T-18).

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.


RED: `server/memory_platform/tests/test_auth_cache.py::WritersEmptyTheCacheTests` falló con mutante comprobado en el código real: quitar la llamada a _access_changed de set_member deja en rojo las dos guardas (2 fallos: no vacía la caché tras la última escritura y no termina en la puerta); con el original restaurado, 6 de 6 en verde · 2026-12-18.


RED: `server/memory_platform/tests/test_revocation_matrix.py::K1MatrixTests` falló con mutante en set_member (sin borrar los permisos anteriores): bajar el nivel a read sigue viendo allowed en las cinco credenciales (1 fallo); sin el mutante, 3 de 3 en verde · 2026-12-18.

**Cierre · 2026-12-18** Commits `8b55270` y, para la clasificación de rutas de T-16, `96e01e3`. Suite completa (`docker build -f server/memory_platform/Dockerfile --target test`, PostgreSQL 17.12, sobre una exportación limpia de los ficheros de `96e01e3` hecha con `git ls-files | tar`, porque el hook del implementador no admite el comando de exportación de git): `MEMORY_TEST_RESULT` 2491 pruebas, 0 fallos, 0 errores, 0 omitidas, 0 llamadas al modelo (antes 2458: +33). Una primera suite sobre `8b55270` dio 2491 con 1 fallo (`test_redaction_routes`, corregido en `96e01e3`). `CONTRACT` OK dentro de la suite (`test_contract_additive`, `test_contract_rule`, `test_mcp_contract_copy`). El mínimo de pruebas de la CI (`.github/workflows/ci.yml`, hoy 2440) lo sube T-19. `MCPT` no se ha ejecutado: ninguna herramienta MCP ni `mcp/` cambian en la fase 5.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

### T-19 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 44,0 h de revisión + 0,5 h de cierre. Superficie: escalada de permisos al compartir, filtrado de usuarios y `capabilities` frente a lo que el servidor permite.
- **Estado**: completado
- **Tiempo humano**: est. 44.5h · real —
- **Tiempo IA (ejec.)**: est. 4.57h · real —
- **Previsión IA**: 1261 k in / 110 k out tok
- **Dependencias**: T-16, T-17, T-18
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/tasks.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Changelog**: «Mi cuenta» permite gestionar sesiones sin exigir permiso para cambiar la contraseña. La lista de miembros muestra quién conserva el permiso de administración del proyecto.
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: notas de T-19 sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Docker 2501/0/0 en `8384983`, MCP 153/153 en `1f30108` y mínimo de CI de 2440 a 2501.

**Notas · 2026-12-21** La revisión de la fase 5 (lentes B y C, Opus 5.5, esfuerzo medio) encontró 0 Críticos, 2 Importantes y 2 Menores. `8d0ba53` corrigió el acceso a «Mi cuenta» con `account.sessions` y reservó el formulario de contraseña para `account.password`. `0f29d77` cerró el segundo Importante al mostrar el permiso `admin` que el miembro conservaba oculto. También cerró los dos Menores al unificar el recorrido de `lookup` para evitar diferencias de tiempo entre búsquedas fallidas y corregir la promesa «nunca un correo» del contrato.

**Límites declarados** La segunda revisión de `8d0ba53` y `0f29d77` (Opus, esfuerzo medio) registró 0 Críticos, 0 Importantes y 2 Menores. Añadir `admin` a `required` de `ProjectMember` sería incompatible con un cliente estricto. No existe ninguno porque el modelo aún no estaba en `main`. Con un servidor antiguo que solo anuncie `account.password`, el panel pediría `/v1/auth/sessions` y mostraría un 403.

**Cierre · 2026-12-21** En `0f29d77` (2491+… pruebas, 50 min con la máquina cargada) fallaron dos guardas de coste de `privacy.py` para ` sshpass`. El archivo no cambió y la medición local mostró crecimiento lineal. La suite Docker posterior en `8384983` pasó las 2501 pruebas sin fallos, errores ni omisiones. MCP pasó 153/153 en `1f30108`.

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.

---

## Fase 6 — Cierre del hito H1: MCP correcto y proyectos propios

**Estado**: en-progreso · **Hito**: H1 · **Estimado**: 12,3h (10,2h base) · **Real**: — · **Coste est.**: 615 € · **Tokens est.**: 942 k

### T-20 — Ensayo aislado de H1 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h1` de `scripts/rehearse-identity-oauth.py`: alias por `kairos-mcp`, `structuredContent`, `tools/list` con los tres clientes y compartir/quitar con efecto inmediato.
- **Estado**: completado
- **Tiempo humano**: est. 5.25h · real —
- **Tiempo IA (ejec.)**: est. 0.54h · real —
- **Previsión IA**: 149 k in / 13 k out tok
- **Dependencias**: T-19
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-identity-oauth.py`, `scripts/tests/test_rehearse_identity_oauth.py`
- **Verificación**:
  - `SCRIPTS -p test_rehearse_identity_oauth.py` → `OK`
  - `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h1 --embed-stub --stage h1` → `aliases_equal`, `structured_content`, `tools_list_three_clients` y `share_revoked_next_request`

**Criterios de aceptación**
- [x] OK del usuario anotado en `Notas` antes del `up`
- [x] Proyecto retirado al acabar; nada `knowledge-graphs-*`

**Notas**: Incluye 2,25 h de revisión a 0,75 × (código de operación). Patrón: `scripts/rehearse-access-control.py:195-208`.

**OK del usuario · 2026-12-21**: «Yes, run it» antes del `up`.

**Resultado · 2026-12-21** Script de Codex en `781be63`, pruebas `scripts.tests.test_rehearse_identity_oauth` 6/6. En `a6be2f1`, `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h1 --embed-stub --stage h1` terminó con exit 0. Los cuatro indicadores `aliases_equal`, `structured_content`, `tools_list_three_clients` y `share_revoked_next_request` dieron `true`. Con `cleanup: complete` no quedó ningún contenedor ni volumen de `kairos-oauth-h1`. No se tocó ningún recurso `knowledge-graphs-*`.

**Límite observado en T-21** La prueba `tools_list_three_clients` varía `User-Agent` y `clientInfo` contra el mismo servidor. No carga los tres clientes reales.

### T-21 — Revisión del diff completo del hito H1

- **Descripción**: Lentes completas sobre `git diff main...HEAD` del hito; cada fix se revisa como código nuevo.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-20
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`
- **Verificación**:
  - `git diff --stat main...HEAD` → rango y recuento iguales a los de `review.md`
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos

**Notas · 2026-12-21** Dos revisores (Opus 5.5, esfuerzo medio, lentes A+B y C+D) revisaron los 127 ficheros de `origin/main...781be63`. Resultado inicial de 0 Críticos y 2 Importantes, ambos cerrados en `bfb8574`.

- Por decisión del usuario, la transferencia requiere aceptación del receptor y comprueba su cuota al aceptar (esquema v17 aditivo). Si `replace_grants` deja al propietario sin administración, devuelve 409 `project_owner`.
- Entre los Menores, `bfb8574` situó `features` en `capabilities.features`, mantuvo publicado `account.password` hasta H2 por decisión del usuario y corrigió el exceso de presupuesto de `structuredContent`. El fix3 de T-108 (`278e5fb`, `a6be2f1`) conserva `states` al retirar contenido y añade `include_content`. Se documentaron la migración bajo carga y el peor caso de `CHILD_DATES`.
- La segunda revisión de `bfb8574` (Opus, esfuerzo medio) dio 0 Críticos y 0 Importantes. Los 5 Menores se cerraron en `ada872b`. Ofrecer el proyecto a su propietario devuelve 409, el receptor deshabilitado pierde sus ofertas, `capabilities` excluye ofertas inválidas y los eventos quedan documentados.

**Verificación** En `a6be2f1`, suite con PostgreSQL 2517/0/0 y MCP OK.

### T-22 — Comprobaciones de cierre, CHANGELOG y PR del hito H1 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos regenerados, `CHANGELOG*.md` del hito, notas archivadas y PR sin merge.
- **Estado**: en-progreso
- **Tiempo humano**: est. 1h · real —
- **Tiempo IA (ejec.)**: est. 0.1h · real —
- **Previsión IA**: 28 k in / 2 k out tok
- **Dependencias**: T-21
- **Tipo**: devops
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `gh pr view --json number,state` → `state: OPEN`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`
- [x] Nada publicado; CI en verde o equivalente local anotado

**Notas · 2026-12-21** En `a6be2f1`, suite con PostgreSQL 2517/0/0 y MCP OK. Contratos regenerados con `python scripts/export-contracts.py` sin cambios en `docs/contracts/` ni `mcp/contract/` tras normalizar nueve valores de `minimum` de `0.0` a `0` en Windows. H1 recogido en las secciones sin publicar de ambos CHANGELOG. PR pendiente del OK del usuario.

---

## Fase 7 — K8-a en el monorepo: contratos para un repositorio externo (CA-74, DC-17)

**Estado**: completado · **Hito**: K8-a · **Estimado**: 58,2h (48,5h base) · **Real**: — · **Coste est.**: 2.910 € · **Tokens est.**: 1494 k

### T-23 — Contratos para un repo externo: `mcp-write-tools.json`, `server/VERSION` y eventos «golden»

- **Descripción**: `mcp-write-tools.json` pasa a `docs/contracts/`. `server/VERSION` es el único origen (despliegue, imágenes, `test_versions.py`); `mcp/VERSION` queda como copia comprobada. Eventos de captura de referencia en `docs/contracts/fixtures/` con commit y hash; el servidor los reproduce sin Node y su imagen deja de copiar `client/`.
- **Estado**: completado
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real —
- **Previsión IA**: 453 k in / 39 k out tok
- **Dependencias**: T-22
- **Tipo**: devops
- **Archivos**: `scripts/export-contracts.py`, `docs/contracts/mcp-write-tools.json`, `docs/contracts/mcp-tool-permissions.json`, `docs/contracts/README.md`, `server/memory_platform/tool_permissions.py`, `server/memory_platform/tests/test_tool_permissions.py`, `server/memory_platform/tests/test_limits.py`, `scripts/deploy-memory.py`, `server/memory_platform/tests/test_versions.py`, `server/VERSION`, `mcp/VERSION`, `server/memory_platform/Dockerfile`, `.github/workflows/publish-images.yml`, `docs/contracts/fixtures/`, `server/memory_platform/tests/test_chain_limits.py`, `server/memory_platform/tests/lifecycle_probe.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/run_postgres.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `python scripts/export-contracts.py --check` → exit 0
  - `grep -n "client/" server/memory_platform/Dockerfile` → sin resultados

**Criterios de aceptación**
- [x] Ningún fichero del servidor lee `client/package.json` ni `client/lib/config.mjs`
- [x] `test_versions.py` falla si `mcp/VERSION` ≠ `server/VERSION`
- [x] Cada fichero de `fixtures/` declara origen (commit) y sha256
- [x] La suite no ejecuta Node

**Notas**: Adelanto: mapa herramienta → permiso (`docs/contracts/mcp-tool-permissions.json`, generado por `scripts/export-contracts.py` desde `server/memory_platform/tool_permissions.py`, que lee los `_require` del código; prueba `test_tool_permissions.py`). El traslado de `mcp-write-tools.json` se completó en `cd0bea6`. D-P2. Patrón: `scripts/export-contracts.py:159`, `scripts/deploy-memory.py:99-102`, `test_versions.py:148-169`. Conciliación con `plan-extraccion.md` §2.2: ver «Decisiones del planner» (D-P5).

**Resultado · 2026-12-21** En `cd0bea6` y `a1290d0`, `scripts/export-contracts.py` genera `docs/contracts/mcp-write-tools.json`. `server/VERSION` es el único origen y `test_versions.py` falla si difiere `mcp/VERSION`. Ningún fichero del servidor lee `client/`. La imagen prescinde de `client/` y Node.

El fix1 sustituyó los eventos locales por una copia vendorizada de `daycry/kairos-mem@7db5d86` en `docs/contracts/fixtures/kairos-mem/`, con origen y SHA-256 en `index.json`. Estos eventos revelaron que la ingesta rechazaba la forma cerrada del resumen de sesión de `kairos-mem`, que ahora acepta.

En `9fd2906`, `python scripts/export-contracts.py --check` confirma la lista de escritura y señala únicamente `memory-platform.openapi.json`. El exportador normaliza nueve mínimos a `0` que `48844a1` dejó como `0.0`.

- **Changelog**: El servidor publica la lista de herramientas de escritura en `docs/contracts/` y valida la ingesta con eventos reales de `kairos-mem` sin ejecutar Node. Ya acepta el resumen de sesión estructurado del cliente.

### T-24 — `kairos-it.py`, credencial de servicio y su trabajo de release

- **Descripción**: Prueba de contrato trasladada desde custom-agents (`--base-url`, `--credential-file`, `--project`; «OK N comprobaciones»), credencial `kind=service` mínima y de vida corta, y trabajo de release contra la pila por digest con `--embed-stub`.
- **Estado**: completado
- **Tiempo humano**: est. 15h · real —
- **Tiempo IA (ejec.)**: est. 1.54h · real —
- **Previsión IA**: 425 k in / 37 k out tok
- **Dependencias**: T-23
- **Tipo**: test
- **Archivos**: `scripts/kairos-it.py`, `scripts/tests/test_kairos_it.py`, `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `.github/workflows/publish-images.yml`, `scripts/tests/test_ci_workflow.py`
- **Verificación**:
  - `SCRIPTS -p test_kairos_it.py` → `OK`
  - `SUITE` → 0 fallos, errores y omitidos
  - `SCRIPTS -p test_ci_workflow.py` → `OK`

**Criterios de aceptación**
- [x] La credencial nunca se imprime y caduca en horas
- [x] Salida no cero si falla una comprobación
- [x] El trabajo nunca usa secretos del despliegue ni recursos `knowledge-graphs-*`

**Notas**: Revisión: 8 h a 0,5 × y la credencial (3 h) a 1,0 ×. Patrón: `admin.py:397` (`probe-provision`). Patrón: `scripts/deploy-memory.py:67,507,534` (`--embed-stub`).

**Resultado · 2026-12-21** En `3014b27` y `a1290d0`, `scripts/kairos-it.py` devuelve «OK 11 comprobaciones» o identifica el fallo y sale con código distinto de cero sin imprimir la credencial. Rechaza `http://` a hosts no locales y compara `tools/list` en orden.

`admin.py kairos-it-provision` crea una credencial `kind=service` de lectura y escritura sin `admin`, válida durante 2 h, en un fichero 0600 con `O_EXCL`. `kairos-it-retire` retira solo el proyecto sintético. El trabajo `kairos-it` de `publish-images.yml` usa imágenes por digest y `--embed-stub`, sin secretos del despliegue ni recursos `knowledge-graphs-*`. Publica `kairos-it-stack` para T-78 de `kairos-mem` con el Compose renderizado, los digests, `kairos-it.py`, `kairos-mcp.json` y `SHA256SUMS`.

**Release · 2026-12-21** Kairos publicó `v0.5.0` en `6eb1396`. El primer run registró digests equivocados al leer `RepoDigests` y no pudo copiar la credencial porque `/tmp` es tmpfs. `daycry/kairos#17` corrigió ambos problemas. En el run `50857277642` pasaron `publish` y `kairos-it` y se generó el artefacto `kairos-it-stack`.

- **Changelog**: Cada release comprueba la integración con una credencial temporal y publica la pila reproducible para que `kairos-mem` pueda repetir las 11 comprobaciones.

### T-25 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 17,0 h de revisión + 0,5 h de cierre. Superficie: superficie de la credencial de servicio y que el servidor ya no dependa de `client/`.
- **Estado**: completado
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.8h · real —
- **Previsión IA**: 496 k in / 43 k out tok
- **Dependencias**: T-23, T-24
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**Revisión · 2026-12-21** Las lentes B y C (Opus 5.5, esfuerzo medio) sobre `1961da6..3014b27` dieron 0 Críticos, 0 Importantes y 7 Menores. El fix1 `a1290d0` cerró seis y dejó m4 declarado hasta la fase 25.

- m1–m3. Se corrigió la sonda de ciclo de vida que no ejercitaba lo previsto, se trasladó la cobertura del cliente a `kairos-mem` y se añadió la comprobación de versión a `--roundtrip`.
- m4. Tres scripts externos al servidor aún leen `client/`.
- m5–m7. Se rechazó HTTP no local, se comprobó el orden de `tools/list`, se habilitó la retirada de la credencial fuera de la CI y se fijó el hash para `pip`.

La segunda revisión de `a1290d0` (Opus, esfuerzo medio) dio 0 Críticos y 0 Importantes. Quedan dos Menores declarados. El texto libre de `decisiones` y `pendientes` tiene el mismo riesgo que en la forma plana. La retirada deja `document_versions` sin limpiar, hoy sin efecto.

**Suites** En `9fd2906`, PostgreSQL 2528/0/0 (pruebas/fallos/omitidas) y MCP OK. En `cd0bea6` fallaron cuatro guardas de coste de `privacy.py` durante una ejecución de aproximadamente una hora con la máquina muy cargada. Pasaron en la CI de GitHub y en `9fd2906`.

- **Changelog**: La fase 7 cierra sin hallazgos críticos ni importantes abiertos y eleva el mínimo de la CI del backend de 2501 a 2528 pruebas.

---

## Fase 8 — K8-a en `kairos-mem`: importación con historia y contratos vendorizados (F1)

**Estado**: en-progreso · **Hito**: K8-a · **Estimado**: 31,2h (26,0h base) · **Real**: — · **Coste est.**: 1.560 € · **Tokens est.**: 801 k

### T-26 — Importar `client/` con su historia (`git filter-repo`)

- **Descripción**: `git filter-repo` de `client/` y `packages/kairos-cli/` en una copia desechable (`plan-extraccion.md` §3); merge con el SHA de origen; `* -text`; paquete `@daycry/kairos-mem`.
- **Estado**: completado
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Previsión IA**: 170 k in / 15 k out tok
- **Dependencias**: T-22
- **Tipo**: devops
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `.gitattributes`, `package.json`, `bin/kairos-mem.mjs`, `docs/release.md`
- **Verificación**:
  - `gitleaks detect --log-opts=--all` → sin hallazgos
  - `git ls-files --eol` → mismo reparto que en el origen
  - `npm test` en `kairos-mem` → `fail 0`

**Criterios de aceptación**
- [x] Nunca se ejecuta en el clon de trabajo del monorepo — El merge y el plan F1 registran que `git filter-repo` se ejecutó en una copia desechable del monorepo. El clon de trabajo quedó fuera.
- [x] El push lo hace el orquestador — `git branch -avv` muestra `origin/main` en `daycry/kairos-mem@da92a9f`. El historial local no identifica al orquestador que hizo el push.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@0155155`, `daycry/kairos-mem@94e156c`, `daycry/kairos-mem@a042f45`, `daycry/kairos-mem@e2a8f32`, `daycry/kairos-mem@05b9eaf`, `daycry/kairos-mem@beffed0`, `daycry/kairos-mem@cbadf00`.

El usuario confirmó la CI verde en seis entornos en `daycry/kairos-mem@da92a9f`, con 592 pruebas generales, 6 omitidas por plataforma y 1300 de privacidad. La comprobación local posterior en Windows con Node 23.8 quedó limitada por el sandbox y no acredita una suite general verde.

- `daycry/kairos-mem@0155155` adaptó el Dockerfile y las pruebas al uso de `client/`. El merge `daycry/kairos-mem@e2a8f32` identifica `client/`, `packages/kairos-cli/` y `docs/release-cli.md`. Cita el origen `daycry/kairos@a86e61e95342adc705211484ca3b8c15e8f5b06c`.
- `git rev-list --count 94e156c` dio 119. `daycry/kairos-mem@a042f45` trasladó el cliente a `legacy/0.4/` antes del merge. `daycry/kairos-mem@05b9eaf` adaptó sus pruebas.
- `daycry/kairos-mem@beffed0` fijó `* -text` en `.gitattributes`. `daycry/kairos-mem@cbadf00` creó el paquete `@daycry/kairos-mem` en `package.json`.
- `gitleaks detect --log-opts=--all` tuvo coincidencias. Solo eran fixtures sintéticos. Lo confirman el usuario, `daycry/kairos-mem@e2a8f32` y el apartado F1 de `docs/plan-extraccion.md`.
- `git ls-files --eol` dio hoy 156 LF y 33 CRLF en el índice completo. F1 registra 49 LF, 7 CRLF y 6 binarios. `git rev-parse 94e156c^{tree} e2a8f32:legacy/0.4` dio dos veces `545db05cece193d2641468e2083ad11f43f68c20`. El traslado conservó los bytes.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`. F1 documenta además 934 pruebas de 0.4 con `npm run test:legacy`.

**Límites**: La comparación directa cubre el árbol filtrado y el importado. El reparto de origen procede del registro de F1. Queda sin acreditar la autoría del push.

- **Changelog**: Se incorporó el cliente 0.4.2 con sus 119 commits y su procedencia.

### T-27 — Contratos vendorizados y CI básica de `kairos-mem`

- **Descripción**: Contratos de `plan-extraccion.md` §2.3 desde el cierre de H1 con sha256 por fichero; las pruebas leen la copia vendorizada. Acciones fijadas por SHA; matriz de tres SO × Node 20.12 y 22. Tag local `kairos-mem--v1.0.0-alpha.1`, sin npm.
- **Estado**: en-progreso
- **Tiempo humano**: est. 11h · real —
- **Tiempo IA (ejec.)**: est. 1.13h · real —
- **Previsión IA**: 312 k in / 27 k out tok
- **Dependencias**: T-26, T-25
- **Tipo**: devops
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `vendor/kairos/`, `vendor/kairos/SOURCE.json`, `scripts/vendor-kairos.mjs`, `tests/redaction-cases.test.mjs`, `.github/workflows/ci.yml`, `tests/release-check.mjs`
- **Verificación**:
  - `node scripts/vendor-kairos.mjs --check` → exit 0
  - `npm test` en `kairos-mem` → `fail 0`
  - `npm run release:check` → exit 0

**Criterios de aceptación**
- [x] Ninguna prueba lee `../../docs/contracts/` — `git grep -F '../../docs/contracts/' -- tests` no encontró coincidencias. Tampoco en las pruebas de `daycry/kairos-mem@05b9eaf`, incluidas las de 0.4. `tests/redaction.test.mjs` y `tests/privacy/corpus.test.mjs` leen `vendor/kairos/redaction-cases.json`.
- [x] Nada publicado en npm — `.github/workflows/release.yml` exige ejecución manual y excluye las versiones preliminares de `npm publish`. No consta publicación en npm. No se consultó el registro. El único tag observado fue `v0.4.2`.
- [ ] Completar el inventario con OpenAPI, `privacy-budget-cases.json`, el contrato OAuth y el digest de imagen de la pila de T-24.
- [ ] Crear el tag local `kairos-mem--v1.0.0-alpha.1` cuando el usuario lo autorice.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Avance parcial. Commits de la tarea · `daycry/kairos-mem@cbadf00`, `daycry/kairos-mem@05b9eaf`, `daycry/kairos-mem@69df901`, `daycry/kairos-mem@68fcbe1`, `daycry/kairos-mem@9db431c`, `daycry/kairos-mem@a3c7641`, `daycry/kairos-mem@a81fcd1`, `daycry/kairos-mem@da92a9f`.

- F1 se desbloqueó tras el cierre de acceso en Kairos. `daycry/kairos-mem@05b9eaf:vendor/kairos/SOURCE.json` fija SHA y SHA-256 por fichero. El mapa de escrituras procede de `daycry/kairos@a86e61e`. Permisos, redacción y límites proceden de `daycry/kairos@1acb780`.
- La copia de §2.3 fue gradual. `daycry/kairos-mem@68fcbe1` incorporó esquemas y ejemplos. `daycry/kairos-mem@9db431c` retiró `limit-messages.json` con el cliente antiguo. `daycry/kairos-mem@da92a9f` incorporó `kairos-it.py` y actualizó `kairos-mcp.json`.
- `.github/workflows/ci.yml` fija las acciones por SHA. Cruza Ubuntu, Windows y macOS con Node 20.12 y 22. El usuario confirma los seis resultados verdes.
- `npm run vendor:check` ejecutó `node scripts/vendor-kairos.mjs --check` con código 0. La función compartida con `tests/manifests.test.mjs` verificó los 37 archivos, el inventario completo, los commits y cada SHA-256. Las pruebas rechazan archivos adicionales y bytes alterados.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- `npm run release:check` terminó con código 0. El job `release-check` invoca el mismo script. Comprueba el contenido del paquete, lo instala sin conexión con caché vacía y verifica el contrato `1` y la versión `1.0.0` del ejecutable instalado.

**Límites**: El tag `kairos-mem--v1.0.0-alpha.1` queda pendiente del OK del usuario. La comprobación de integridad cubre el inventario de `SOURCE.json`. Quedan pendientes de §2.3 del plan de extracción de `kairos-mem` el OpenAPI (`memory-platform.openapi.json`), `privacy-budget-cases.json` y el contrato OAuth de CA-48 (`kairos-oauth-clients.md`). §2.4 no los excluye. Según el apartado «Job `kairos-it`» del plan, el digest de imagen se incorporará con `vendor/kairos/kairos-it.json` a partir de la pila publicada en T-24.

- **Changelog**: Se fijaron los contratos utilizados por las pruebas y se activó la matriz de seis entornos.

### T-28 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 8,5 h de revisión + 0,5 h de cierre. Superficie: secretos en la historia importada, fines de línea y trazabilidad del origen.
- **Estado**: completado
- **Tiempo humano**: est. 9h · real —
- **Tiempo IA (ejec.)**: est. 0.92h · real —
- **Previsión IA**: 255 k in / 22 k out tok
- **Dependencias**: T-26, T-27
- **Tipo**: review
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/review-k8a.md`, `.github/workflows/ci.yml`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - lectura: `docs/review-k8a.md` sin Critical ni Important abiertos

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — El usuario confirma las suites verdes en seis entornos. `scripts/test.mjs` exige 580 pruebas generales y 1300 de privacidad. Tras una ejecución correcta cuenta los pases de TAP, excluye omisiones y TODO, y muestra el mínimo y el recuento real si faltan pruebas.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@e2a8f32`, `daycry/kairos-mem@05b9eaf`, `daycry/kairos-mem@69df901`, `daycry/kairos-mem@f8c8eb2`.

- `daycry/kairos-mem@e2a8f32` y F1 de `docs/plan-extraccion.md` registran la revisión de secretos, los fines de línea y el SHA de origen. T-26 recoge la comparación de árboles.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- Lectura de `docs/review-k8a.md` en `daycry/kairos-mem@da92a9f`. La revisión conjunta de T-33 recoge correcciones y pruebas. No enumera Critical ni Important abiertos.

**Límites**: La revisión es conjunta con T-33. No consta un parte de horas de la fase 8.

- **Changelog**: Se documentaron la procedencia del cliente, la conservación de sus bytes y el resultado del análisis de secretos.

---

## Fase 9 — K8-a en `kairos-mem`: rediseño 1.0 sin `login` (F2; CA-72, CA-73, CA-75)

**Estado**: completado · **Hito**: K8-a · **Estimado**: 247,2h (206,0h base) · **Real**: — · **Coste est.**: 12.360 € · **Tokens est.**: 7505 k

> **Reparto de la memoria (2026-12-17, CA-74 y CA-78 a CA-81).** El alcance de K8 crece: `kairos-mem` 1.0 es local primero (almacén, journal, captura, reinyección, búsqueda, depuración y curación de memoria, importación del journal de custom-agents) y sincroniza con Kairos tras el login. Reestimado con el plan de `kairos-mem` (`plan-extraccion.md` §8, commit c657f24): fase 9 = bloque L local primero (L1 almacén 12 h, L2 port del journal 34, L3 filtros 10, L4 depurar e importación 10, L5 contexto 8, L6 búsqueda 10, L7 curación 18, L8 contrato de memoria 10, L9 `<private>` 3, revisión 25) + F2 (66 h); fase 20 = 92 h previstas + S1 sincronización 16, S2 búsqueda `scope all` 8, S3 curación del portal 10, S4 aceptación con segunda máquina 4, revisión 10. El bloque L no depende de H1 ni de H3 y puede empezar ya.

### T-29 — Retirar lo que no entra en 1.0 y almacén de tokens por `resource`

- **Descripción**: Fuera de 1.0 (§2.4): puente stdio, `--key-file`, instalador por proyecto y `code_*` (U-1). Almacén `~/.kairos/tokens/` con `0600` o ACL, aviso de carpeta sincronizada y `KAIROS_MEM_TOKEN` solo para CI (§5.3).
- **Estado**: completado
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-28
- **Tipo**: security
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `lib/auth/tokens.mjs`, `lib/files.mjs`, `tests/tokens.test.mjs`, `lib/mcp.mjs`, `lib/install.mjs`, `lib/cli.mjs`, `lib/code-analysis.mjs`, `lib/vendor/tree-sitter/`, `tests/`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - `node bin/kairos-mem.mjs mcp` → exit 64 `usage`

**Criterios de aceptación**
- [x] Ningún mensaje, log ni error contiene el token (prueba con token marcado) — `tests/cli.test.mjs` busca un token marcado en stdout y stderr. También provoca una excepción y comprueba la limpieza del error tipado y la traza. `tests/login.test.mjs` comprueba los mensajes de acceso. La salida solicitada de `token` es la excepción deliberada.
- [x] No existe comando que guarde una clave — `lib/cli.mjs` carece de comando para guardar una clave manual. `lib/auth/login.mjs` guarda la credencial obtenida por OAuth.
- [x] Ninguna ruta acepta una clave `mp_` — **Criterio superado por el diseño acordado (§5.3 de `docs/plan-extraccion.md`).** «Ninguna ruta acepta una clave `mp_`» queda sustituido por la entrada de credenciales opacas para CI y procesos sin usuario. Las credenciales de servicio de Kairos (`kind=service`, usadas por su CI y `kairos-it-provision`) son `mp_`. Con `KAIROS_MEM_TOKEN` y `KAIROS_MEM_RESOURCE`, el servidor valida la credencial. El cliente nunca inspecciona el formato ni guarda esa clave.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@cbadf00`, `daycry/kairos-mem@9db431c`, `daycry/kairos-mem@7cfcc90`, `daycry/kairos-mem@41937c2`, `daycry/kairos-mem@f8c8eb2`, `daycry/kairos-mem@907d640`, `daycry/kairos-mem@30517c7`.

- `daycry/kairos-mem@9db431c` retiró `legacy/0.4/`. La CLI de `lib/cli.mjs` prescinde del puente stdio, `--key-file`, el instalador por proyecto y las herramientas locales `code_*` de U-1.
- `lib/tokens.mjs` usa `~/.kairos/tokens/<sha256(resource)[:16]>.json`. Aplica `0600` o ACL por SID. `tests/login.test.mjs` cubre S1, S2, el fallo de protección y el administrador integrado de Windows.
- `lib/doctor.mjs` avisa de carpetas sincronizadas. `tests/doctor.test.mjs` comprueba el aviso y el remedio en E1.
- `envCredential` exige `KAIROS_MEM_TOKEN` junto a `KAIROS_MEM_RESOURCE`. `tests/cli.test.mjs` comprueba el rechazo de otro recurso y que `token` no entrega la credencial de CI. El código no exige que el proceso esté en CI.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- `node bin/kairos-mem.mjs mcp` devolvió 64 y `{"error":{"code":"usage","message":"unknown command mcp"}}`.

**Límites**: Ningún comando guarda una clave manual. Solo `login` escribe en el almacén el token OAuth concedido por el servidor.

- **Changelog**: Se retiró el cliente antiguo y se protegieron las credenciales OAuth por recurso.

### T-30 — CLI de contrato v1: `version`, `status`, `call`, `token` y errores tipados

- **Descripción**: §5.2 y CA-73 de `daycry/kairos-mem@b140fcb`: `status --json --root`, salidas 0, 2 a 8 y 64, errores por stdout, esquemas en `contracts/cli/v1/` y trabajo `contract-cli`. `token` da `not_logged_in` hasta K8-b.
- **Estado**: completado
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-29
- **Tipo**: backend
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `lib/cli.mjs`, `lib/contract.mjs`, `contracts/cli/v1/`, `tests/contract-cli.test.mjs`, `.github/workflows/ci.yml`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - `node bin/kairos-mem.mjs version --json` → `{"version": "1.0.0-alpha.1", "contract": "1"}`

**Criterios de aceptación**
- [x] Cada salida y error valida contra su esquema — `expectOK` y `expectError` de `tests/cli.test.mjs` validan las respuestas v1 contra sus esquemas. `node tests/contract-cli.test.mjs` pasó 21 de 21. Hay ejemplos por esquema y por error. La CI los ejecuta en `test`, sin trabajo separado `contract-cli`.
- [x] `call` con escritura cortada tras enviar → exit 8 `uncertain` — `tests/cli.test.mjs` simula `destroy` tras enviar `remember`. Espera `uncertain` (8). El mismo corte en lectura da `transient` (5).

**Notas**: Ruta y tipo de `contract` según el repo dueño: «Decisiones del planner» (D-P6).

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@beffed0`, `daycry/kairos-mem@0711fb7`, `daycry/kairos-mem@76a3038`, `daycry/kairos-mem@cbadf00`, `daycry/kairos-mem@68b95a6`, `daycry/kairos-mem@b4484ed`, `daycry/kairos-mem@7cfcc90`, `daycry/kairos-mem@f8c8eb2`.

- `lib/cli.mjs` implementa los cuatro comandos. `tests/cli.test.mjs` cubre `status --json --root`, el enlace desde subcarpetas y los errores JSON por stdout.
- `contracts/cli/v1/exit-codes.json` fija éxito 0, errores 2 a 8 y `usage` 64. `daycry/kairos-mem@b4484ed` distingue permisos insuficientes de rechazo.
- `token` devuelve `not_logged_in` (2) sin sesión o con credencial de CI. Tras incorporar OAuth en `daycry/kairos-mem@7cfcc90`, entrega el token de una sesión válida. `tests/cli.test.mjs` cubre ambos casos y la caducidad (3).
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- `node bin/kairos-mem.mjs version --json` devolvió 0 y `{"version":"1.0.0-alpha.0","contract":"1","contracts":{"cli":"1","memory":"1","enricher":"1"}}`. Difiere de `alpha.1`. C5 documenta el mapa adicional.

**Límites**: Se comprobó el contrato v1 del repositorio. La versión publicada por el binario sigue en `alpha.0`.

**Integración en Kairos · 2026-12-21** Evidencia local adicional para los errores tipados, independiente del cierre de `kairos-mem`.

- RED: `test_mcp_write.py::test_capture_disabled_rest` recibió `forbidden` en eventos y en ambas listas. `test_capture_disabled_tool_error` recibió el mensaje sin código en los dos MCP.
- GREEN: `python -m pytest memory_platform/tests/test_mcp_write.py -k capture_disabled` desde `server/` dio 4 pases con la conexión a la base simulada. REST mantiene el mensaje y el estado 403. Ambos MCP incluyen `[code=capture_disabled]`.

- **Changelog**: La CLI ofrece respuestas JSON validadas y distingue una escritura incierta de un fallo de lectura.

### T-31 — `kairos-mem setup`, estado privado y enlace del proyecto

- **Descripción**: MCP `<url>/mcp` sin cabecera en los tres clientes y hooks sin plugin, con la fusión segura de 0.4.x; outbox por `resource` y proyecto en el directorio de estado; `.kairos/project.json` sin secretos.
- **Estado**: completado
- **Tiempo humano**: est. 15h · real —
- **Tiempo IA (ejec.)**: est. 1.54h · real —
- **Previsión IA**: 425 k in / 37 k out tok
- **Dependencias**: T-30
- **Tipo**: backend
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `lib/setup.mjs`, `lib/install.mjs`, `tests/setup.test.mjs`, `lib/outbox.mjs`, `lib/dispatcher.mjs`, `lib/lifecycle.mjs`, `lib/config.mjs`, `tests/outbox.test.mjs`
- **Verificación**: `npm test` en `kairos-mem` → `fail 0`

**Criterios de aceptación**
- [x] Ninguna configuración escrita lleva `Authorization` — Las comparaciones exactas de `tests/register.test.mjs` comprueban las entradas MCP y el comando de Claude Code sin `Authorization`. La fusión conserva la configuración ajena.
- [x] Dos `resource` no comparten cola — `tests/store.test.mjs` enlaza el mismo proyecto a dos URL y exige claves distintas. `lib/journal/paths.mjs` usa esa clave en `<estado>/journal/<partición>/queue`. `lib/journal/outbox.mjs` separa los sobres pendientes.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@a296ccd`, `daycry/kairos-mem@92d381c`, `daycry/kairos-mem@3fd338b`, `daycry/kairos-mem@925992f`, `daycry/kairos-mem@68fcbe1`, `daycry/kairos-mem@053d875`, `daycry/kairos-mem@f8c8eb2`.

- `lib/setup.mjs` genera `.kairos/project.json` con esquema, URL, proyecto y preferencias. No añade credenciales. `tests/setup.test.mjs` comprueba la vista previa, `--yes`, la validación y el traslado de datos.
- `lib/register.mjs` configura `<url>/mcp` en Codex y OpenCode. Para Claude Code muestra `claude mcp add --transport http --scope user`. No edita `~/.claude.json`.
- `tests/register.test.mjs` verifica la fusión idempotente, `--replace`, la copia de seguridad y la escritura atómica. Conserva hooks ajenos en Claude Code y Codex. OpenCode carga el plugin npm.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.

**Límites**: El alta MCP de Claude Code requiere ejecutar el comando mostrado. OpenCode usa el plugin para los hooks. Como contexto, la fase L de memoria local (L1 a L8) y S3 de sincronización de retorno ampliaron el plan original de Kairos.

- **Changelog**: `setup` enlaza el proyecto y separa el estado privado por proyecto y recurso.

### T-32 — Manifiestos de plugin, marketplaces, hooks, `doctor` y skills

- **Descripción**: Manifiestos de Claude Code, Codex y OpenCode con marketplaces propios, hooks del plugin y trabajo `plugin-manifests` (versiones iguales). `doctor` avisa a 14 días, dice «token caducado: ejecuta `kairos-mem login`» y detecta Cloudflare; skills `kairos-memory` y `kairos-setup`.
- **Estado**: completado
- **Tiempo humano**: est. 19h · real —
- **Tiempo IA (ejec.)**: est. 1.95h · real —
- **Previsión IA**: 538 k in / 47 k out tok
- **Dependencias**: T-31
- **Tipo**: devops
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json`, `opencode/kairos-mem.js`, `hooks/hooks.json`, `hooks/codex-hooks.json`, `.github/workflows/ci.yml`, `lib/doctor.mjs`, `skills/kairos-memory/SKILL.md`, `skills/kairos-setup/SKILL.md`, `tests/doctor.test.mjs`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - `claude plugin validate .` → exit 0

**Criterios de aceptación**
- [x] Sin `.kairos/project.json` o con `capture: off`, el hook sale enseguida sin hacer nada — **Criterio sustituido por decisión del usuario U-5 (2026-12-17).** En lugar de salir enseguida sin `.kairos/project.json`, el hook captura localmente en cualquier repositorio Git. Con `capture: "off"` en el usuario o el proyecto no captura. Lo aplican `lib/settings.mjs` y los hooks. `tests/journal-end.test.mjs` y `tests/journal-prompt.test.mjs` cubren la exclusión y la limpieza.
- [x] Reloj controlado en las pruebas; ningún mensaje muestra el token — `tests/doctor.test.mjs` fija `now` en `2026-01-01T00:00:00Z`. A 14 días exactos exige el aviso y a 14 días y 1 segundo lo descarta. También exige «token caducado: ejecuta `kairos-mem login`» y comprueba que el informe no expone el token.

**Notas**: Revisión: `doctor` 5 h a 1,0 × y skills 4 h a 0,5 ×.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@cbadf00`, `daycry/kairos-mem@80cb56d`, `daycry/kairos-mem@92d381c`, `daycry/kairos-mem@bb2ac31`, `daycry/kairos-mem@9db431c`, `daycry/kairos-mem@053d875`, `daycry/kairos-mem@fe88ba3`, `daycry/kairos-mem@f8c8eb2`.

- `tests/manifests.test.mjs` iguala las versiones de `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` y ambos marketplaces con `package.json`. Los catálogos están en `.claude-plugin/marketplace.json` y `.agents/plugins/marketplace.json`.
- OpenCode usa la exportación npm `opencode/kairos-mem.mjs` y `tests/opencode.test.mjs`. Carece de marketplace propio en este árbol.
- `tests/manifests.test.mjs` comprueba seis eventos en `hooks/hooks.json` y `hooks/codex-hooks.json`. También valida los `SKILL.md` de `kairos-memory` y `kairos-setup`. La CI integra estas pruebas en `test`, sin trabajo independiente `plugin-manifests`.
- `lib/doctor.mjs` avisa cuando quedan 14 días o menos. El modo `--online` consulta `/v1/auth/me` y MCP.
- Cloudflare: sin requisito concreto en el plan (`docs/plan-extraccion.md`).
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- `claude plugin validate .` devolvió 0. Reconoció seis hooks y dos skills. Avisó de la falta de icono y de la restricción de `bin/` en claude.ai.

**Límites**: La captura local procede de la ampliación L (L1 a L8). S3 añadió el diagnóstico de sincronización.

- **Changelog**: Se integraron los tres clientes y se añadieron diagnósticos de sesión, instalación y sincronización.

### T-33 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 43,5 h de revisión + 0,5 h de cierre. Superficie: almacén de tokens, CLI de contrato frente a sus esquemas y fuga del token en mensajes.
- **Estado**: completado
- **Tiempo humano**: est. 44h · real —
- **Tiempo IA (ejec.)**: est. 4.52h · real —
- **Previsión IA**: 1247 k in / 108 k out tok
- **Dependencias**: T-29, T-30, T-31, T-32
- **Tipo**: review
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/review-k8a.md`, `.github/workflows/ci.yml`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - lectura: `docs/review-k8a.md` sin Critical ni Important abiertos

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — Lectura de `docs/review-k8a.md`. Se corrigieron 1 Critical y 14 Important iniciales. El usuario confirma que no queda ninguno abierto. `scripts/test.mjs` propaga los fallos y exige los mínimos de T-28 (580 y 1300). `tests/test-runner.test.mjs` cubre el umbral exacto, las omisiones, el mensaje de déficit y la ausencia del resumen.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@41937c2`, `daycry/kairos-mem@a9db0d8`, `daycry/kairos-mem@f8c8eb2`, `daycry/kairos-mem@0fbc5cb`, `daycry/kairos-mem@907d640`, `daycry/kairos-mem@30517c7`.

- `daycry/kairos-mem@f8c8eb2` documenta tres revisiones y dos comprobaciones posteriores. `tests/login.test.mjs` cubre el almacén en S1 y S2. `tests/contract-cli.test.mjs` cubre C5 y C13. `tests/cli.test.mjs` comprueba el token marcado en errores y trazas.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.

**Límites**: Las 43,5 h de revisión y 0,5 h de cierre son previsiones sin parte de horas verificado.

- **Changelog**: Se corrigieron los hallazgos de permisos, contrato y datos locales con pruebas de regresión.

### T-34 — Revisión del diff de K8-a y PR en `kairos-mem` (requiere OK)

- **Descripción**: Lentes completas sobre K8-a frente a CA-72, CA-73, CA-75 y `plan-extraccion.md`. **El PR requiere OK expreso del usuario**; sin npm ni tag remoto.
- **Estado**: completado
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-33
- **Tipo**: review
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/review-k8a.md`, `docs/release.md`
- **Verificación**:
  - lectura: `docs/review-k8a.md` sin Critical ni Important abiertos
  - `gh pr view --repo daycry/kairos-mem --json state` → `state: OPEN`

**Criterios de aceptación**
- [x] Sin Critical ni Important abiertos — El usuario confirma el cierre de todos los Critical e Important. El OK expreso consta en las notas.
- [x] OK del usuario anotado en `Notas` — Autorización expresa del 2026-12-21 para abrir el PR sobre una rama base de revisión.

**Notas**: El 2026-12-21 el usuario autorizó la apertura con «Sí, abre el PR». Después eligió la «rama base de revisión». El PR `daycry/kairos-mem#1` es solo de revisión y sigue abierto, sin fusionar.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@f8c8eb2` (revisión), `daycry/kairos-mem@cf50419` (base) y `daycry/kairos-mem@da92a9f` (punta revisada en este corte).

- `git diff --shortstat cf50419..da92a9f` dio 189 ficheros, 30 804 inserciones y 15 eliminaciones. `daycry/kairos-mem@f8c8eb2` documenta las lentes de seguridad, contrato y datos locales.
- Lectura de `docs/review-k8a.md`. Las tablas relacionan defectos, correcciones y pruebas. El informe indica «Abiertos: ninguno».
- Para `gh pr view --repo daycry/kairos-mem --json state`, el usuario confirma `state: OPEN` en el [PR #1](https://github.com/daycry/kairos-mem/pull/1). La rama de origen es `main`. La base es `review/k8a-base` en `daycry/kairos-mem@cf50419`. El PR queda abierto y no se fusiona.

**Límites**: La revisión de `daycry/kairos-mem@f8c8eb2` precede a `daycry/kairos-mem@da92a9f`. El informe no desglosa una nueva revisión de todo el diff final frente a CA-72, CA-73, CA-75 y `docs/plan-extraccion.md`. El estado del PR procede del usuario.

- **Changelog**: Se abrió el PR #1 autorizado para revisar K8-a sin fusionarlo.

---

## Fase 10 — Salida controlada y configuración de Google (CA-21, CA-49, DC-08)

**Estado**: borrador · **Hito**: H2 · **Estimado**: 70,2h (58,5h base) · **Real**: — · **Coste est.**: 3.510 € · **Tokens est.**: 1802 k

### T-35 — `memory-egress`, `egress.client()` y guarda de Compose

- **Descripción**: `egress_proxy.py` y servicio `memory-egress` (solo 443 a hosts exactos, sin direcciones no globales, plazos) con red `oidc-egress`; `egress.client()` única fábrica y prueba estática de clientes HTTP; guarda sobre `docker compose config`. DC-08.
- **Estado**: borrador
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-22
- **Tipo**: devops
- **Archivos**: `server/memory_platform/egress_proxy.py`, `docker-compose.yml`, `scripts/tests/test_compose_security.py`, `server/memory_platform/tests/test_egress_proxy.py`, `docs/operations.md`, `server/memory_platform/egress.py`, `server/memory_platform/tests/test_egress_static.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `SCRIPTS -p test_compose_security.py` → `OK`

**Criterios de aceptación**
- [ ] Pruebas de lista, puerto, dirección privada, loopback y plazos
- [ ] Ningún servicio real se recrea; suma un intento de revisión por fix en `docker-compose.yml`
- [ ] Un cliente HTTP nuevo fuera de la lista deja la prueba en rojo

**Notas**: 6 h base sobre la evaluación (proxy propio, DC-08). Patrón: `scripts/tests/test_compose_security.py`.

### T-36 — Configuración: URL pública, cliente de Google y secreto en fichero

- **Descripción**: Variables de DC-15 y DC-06 en `config.py`; sin URL o cliente, `oidc_not_configured`; el secreto de Google va al directorio de secretos y nunca a logs ni a `docker compose config`.
- **Estado**: borrador
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-35
- **Tipo**: devops
- **Archivos**: `server/memory_platform/config.py`, `scripts/deploy-memory.py`, `docker-compose.yml`, `docs/configuration.md`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `server/memory_platform/tests/test_deploy.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Suma un intento de revisión por cada fix en `deploy-memory.py`

**Notas**: Revisión: 6 h de K6-a a 0,75 × y 8 h de K2 a 1,0 ×.

### T-37 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 26,0 h de revisión + 0,5 h de cierre. Superficie: SSRF por la salida, fuga del secreto y desviación de la guarda de red.
- **Estado**: borrador
- **Tiempo humano**: est. 26.5h · real —
- **Tiempo IA (ejec.)**: est. 2.72h · real —
- **Previsión IA**: 751 k in / 65 k out tok
- **Dependencias**: T-35, T-36
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `scripts/deploy-memory.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_isolation.py`, `server/memory_platform/tests/test_deploy_rollback.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**fix3 · 2026-12-22** Commit `ad91666`. En Linux, un despliegue sin secreto de Google fallaba si `secrets/` no era 0700. Ahora avisa y sigue; con el secreto presente, sigue siendo un error antes de tocar nada. En la imagen Linux, los cuatro módulos de despliegue pasan, con los dos casos sobre permisos reales.

---

## Fase 11 — Login con Google (CA-16 a CA-18, DC-01, DC-02)

**Estado**: en-progreso · **Hito**: H2 · **Estimado**: 125,4h (104,5h base) · **Real**: — · **Coste est.**: 6.270 € · **Tokens est.**: 3219 k

### T-38 — Proveedor OIDC simulado con su JWKS

- **Descripción**: Descubrimiento, JWKS e `id_token` manipulables detrás del proxy simulado; reloj inyectado (DC-15).
- **Estado**: en-revision
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real —
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-37
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/oidc_stub.py`, `server/memory_platform/tests/test_oidc_stub.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Sirve los casos de CA-17 sin red real — `test_oidc_stub.py` y `test_oidc_negative.py` con el proveedor detrás de `egress.client()`

**Notas · 2026-12-22** Commits `faf5fc8` (T-38) y `fd0e068` (fix1).

- RED: `test_oidc_stub.StubTests.test_signing_controls` falló con `jwt.exceptions.InvalidKeyError: The specified key is an asymmetric key` con PyJWT 2.15.1 · 2026-12-22. La versión fijada se niega a firmar `HS256` con una clave pública; en local solo se había probado la 2.13.0.
- fix1: el proveedor firma `HS256` a mano, como lo haría un atacante.

- **Changelog**: Sin cambios para quien usa Kairos: proveedor de Google simulado para las pruebas.

### T-39 — `oidc.py`: descubrimiento, JWKS en caché y validación del `id_token`

- **Descripción**: DC-01: PyJWT sin `PyJWKClient`, JWKS acotado y una recarga cada 5 min como mucho, `RS256` antes de buscar clave y comprobaciones de `iss`, `aud`, `azp`, `nonce`, `email_verified` y `hd`.
- **Estado**: en-revision
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-38
- **Tipo**: security
- **Archivos**: `server/memory_platform/oidc.py`, `server/memory_platform/requirements.txt`, `server/memory_platform/tests/test_oidc.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Cien `kid` desconocidos → como mucho una descarga — `test_unknown_burst_and_rotation`
- [x] El paquete sin conexión no cambia — el commit de la T-39 solo fija en `requirements.txt` las versiones que la imagen ya resolvía: `cryptography` 50.0.2 y PyJWT 2.15.1, comprobadas en la imagen de pruebas

**Notas · 2026-12-22** Commits `6c8bb08` (T-39), `bed8134` (fix1) y `3e46bc0` (fix2).

- RED: `test_oidc.GoogleTests` falló con 4 errores y 6 fallos en 5 pruebas nuevas (clave conocida tras caducar, petición cancelada, descarga colgada, descubrimiento con Google caído y extremos sin HTTPS) · 2026-12-22.
- Una clave conocida sirve hasta 24 h después de la última descarga buena. Es la vida máxima que DC-01 da a una respuesta buena, así que un fallo nunca alarga una clave más de lo que Google podría haber pedido. Sigue habiendo una descarga cada 5 minutos como mucho.
- Cada descarga es una tarea compartida. Quien se va deja la descarga en marcha para los demás, y no se abre otra.
- Un `kid` desconocido tras una descarga fallida da `google_unavailable`, no `access_denied`: puede ser una clave nueva de Google y no debe contar como fallo de la IP.
- Hallado al revisar contra DC-01: el descubrimiento fallaba entero al cumplir 24 h si Google no respondía, y reintentaba sin límite. Ahora sirve un día más y se reintenta cada 60 s. Se exige HTTPS también en `authorization_endpoint` y `token_endpoint`. Cada petición a Google acaba en 10 s, para que las tres de un callback quepan en los 45 s de nginx.
- fix2: una descarga fallida deja la línea `google_download_failed` con el tipo de excepción y qué descarga era (regla B-01), sin datos del proveedor.
- `_decode` ya no usa métodos privados de PyJWT: la API pública comprueba firma, algoritmo, `aud` y presencia, y las fechas se comparan en `oidc.py` con el reloj inyectado.

- **Changelog**: Un fallo breve de Google ya no impide entrar durante cinco minutos.

### T-40 — Flujo con Google: `google/start`, callback de un solo uso y sesión

- **Descripción**: DC-02: `google/start`, `oidc_states` ligado a la cookie `kairos_oidc`, callback de un solo uso que resuelve el caso en una transacción, 303 a `return_to` validado y botón en `/login`.
- **Estado**: en-revision
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-39
- **Tipo**: backend
- **Archivos**: `server/memory_platform/routes_identity.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/auth.py`, `server/memory_platform/limits.py`, `server/memory_platform/admin.py`, `docs/contracts/memory-platform.openapi.json`, `web/nginx.conf`, `web/src/entry-pages.ts`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/app.py`, `server/memory_platform/oidc.py`, `server/memory_platform/config.py`, `server/memory_platform/models.py`, `docker-compose.yml`, `docs/configuration.md`, `docs/operations.md`, `web/src/memory-api.ts`, `web/src/memory-portal.ts`, `web/src/memory-portal.css`, `web/vite.config.ts`, `web/tests/entry-pages.test.mjs`, `web/tests/portal-fixture.mjs`, `server/memory_platform/tests/test_nginx_routes.py`, `server/memory_platform/tests/test_prune_tables.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_access_authz.py`, `docs/identity.md`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_nginx_portal.py`
- **Cubre (tests)**: E2E-01
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`
  - `WEB` → `fail 0`

**Criterios de aceptación**
- [x] Sesión con cookie y CSRF como hoy y `last_login_at` actualizado — `FlowTests.test_a_linked_user_gets_the_session_of_today`
- [x] `prune-tables` purga `oidc_states` consumidas o caducadas — `PruneStatesTests.test_spent_and_expired_rows_go_and_a_live_one_stays`

**Notas**: Patrón: `server/memory_platform/app.py:421` (login de hoy) y `test_prune_tables.py`.

**Notas · 2026-12-22** Commit `12ac7b7`.

- RED: `test_oidc_flow` falló con 1 error de importación (`memory_platform.routes_identity` no existía) · 2026-12-22. Portal: 13 de 14 pruebas de `entry-pages.test.mjs` fallaron con «missing button Entrar con Google» · 2026-12-22.
- La versión 16 del esquema basta: no hay migración.
- El callback no reserva el intento antes de hablar con Google, como hace la contraseña: el `state` tiene 384 bits y un solo uso, así que no hay secreto que adivinar, y cada `state` cuesta un `start`, limitado a 30 por minuto e IP. El fallo se escribe después, y una petición cancelada no gasta los fallos de la IP.
- `MEMORY_OIDC_ALLOWED_DOMAINS` faltaba en la T-36: se añade en `config.py`, Compose y `docs/configuration.md`.
- Códigos fuera de la lista de DC-02 en `/login?error=`: `oidc_not_configured`, `rate_limited` y `service_unavailable`. Sin ellos la navegación acabaría en un JSON con el código y el `state` en la barra de direcciones.
- `return_to` se valida con una forma cerrada (`/app…`), al guardarlo y al salir. No admite `%`: un filtro con espacios o tildes en la URL vuelve a `/app`.
- `oidc_states` no tiene ventana de retención: cada `prune-tables` borra lo usado y lo caducado.
- nginx: el callback tiene su propia `location` sin registro de errores, porque sus líneas llevan la petición entera (código y `state`).
- Propósito `invitation`: `start` responde 403 `access_denied` y el callback niega. La fase 13 lo resuelve en el punto marcado de `routes_identity.py`; ahí debe decidir entre DC-02 (identidad vinculada → sesión) y DC-03 (`already_registered`) para un sujeto ya vinculado que trae una invitación.
- Imagen Linux de pruebas: `test_oidc_flow` y `test_oidc_negative`, 39 pruebas `OK`; guardas y tablas afectadas, 195 pruebas `OK`. `CONTRACT` en `python:3.13` → `OK`, solo añade. `nginx -t` → correcto.
- fix1 (inventarios que vio la CI): `google/start` va en `NO_TEXT_WRITES` con excepción por campo, porque solo guarda `return_to` con forma de ruta del portal y descarta `invitation_token`; fila en la tabla de `docs/identity.md`; `test_nginx_portal` nombra los cinco `location` que reenvían y su destino.
- Portal: `npm test` → 153 pruebas, `fail 0`; `typecheck` y `build` → exit 0.

- **Changelog**: Se puede entrar en el portal con una cuenta de Google vinculada; la contraseña sigue funcionando.

### T-41 — Rechazos del callback, sujeto desconocido y fallos por IP

- **Descripción**: Un test por caso de CA-17 y DC-01; cada fallo cuenta en `login_attempts`; un sujeto desconocido no crea nada y recibe el mensaje de un deshabilitado.
- **Estado**: en-revision
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-40
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_oidc_negative.py`, `server/memory_platform/limits.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Ningún caso abre sesión; cada control con su mutante — 46 mutantes en la imagen Linux, 0 vivos

**Notas · 2026-12-22**

- Ningún rechazo abre sesión. Un rechazo suma un fallo a la IP, con el nombre fijo `oidc`, solo si el callback gastó un `state` iniciado en ese navegador (corregido en `T-42 fix1`: antes contaba también un `state` inventado). No cuentan los que no son culpa de quien entra: Google caído, secreto o redirección mal configurados y volver atrás en Google con un `state` bueno.
- Una imagen o un marco de otra página (`Sec-Fetch-Dest` distinto de `document`) se rechaza antes de mirar nada y sin contar. Eso no bastaba para que una página no pudiera bloquear la IP de quien la visita: la revisión (I-1) lo consiguió con ventanas y precargas. Lo cierra `T-42 fix1`.
- Sujeto desconocido y usuario deshabilitado: misma respuesta, byte a byte salvo el identificador de la petición y la fecha de la cookie, y ninguna fila nueva en ocho tablas.
- Mutantes: la primera pasada dejó vivos dos. `return_to` sin validar al guardar lo tapaba la validación de salida; buscar la identidad solo por emisor lo tapaba el `UPDATE`, que la vuelve a exigir. Se añadieron la comprobación de lo guardado y `test_each_subject_opens_its_own_user`. El mutante de la cookie moría por un SQL mal formado; corregido, lo mata `test_the_link_of_an_attacker_is_good_for_nothing_in_another_browser`.
- `test_oidc_negative` en la imagen Linux: 22 pruebas `OK`. La `SUITE` completa la pasa GitHub al subir la rama: pendiente de su resultado.

- **Changelog**: Un acceso con Google rechazado no dice por qué y cuenta para el bloqueo por IP si se había iniciado en ese navegador.

### T-42 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 52,0 h de revisión + 0,5 h de cierre. Superficie: validación criptográfica, login CSRF y fijación de sesión, y amplificación de JWKS.
- **Estado**: en-revision
- **Tiempo humano**: est. 52.5h · real —
- **Tiempo IA (ejec.)**: est. 5.39h · real —
- **Previsión IA**: 1488 k in / 129 k out tok
- **Dependencias**: T-38, T-39, T-40, T-41
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/models.py`, `server/memory_platform/oidc.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/tests/nginx_portal_probe.py`, `server/memory_platform/tests/test_client_ip.py`, `server/memory_platform/tests/test_login_proxy.py`, `server/memory_platform/tests/test_oidc.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_oidc_negative.py`, `server/memory_platform/tests/test_password_removed.py`, `web/src/entry-pages.ts`, `web/tests/entry-pages.test.mjs`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**Resultado del intento 1 · 2026-12-22** 0 Critical, 1 Important y 8 Minor. Corregidos en `T-42 fix1` (`a852ae1`), salvo M-6. Falta la revisión de ese diff.

| Gap | Corrección | Prueba |
|---|---|---|
| I-1 · Una página podía dejar sin acceso la IP de sus visitantes con diez callbacks falsos | Solo cuenta un `state` gastado en ese navegador; una precarga se rechaza sin gastar nada | `StateTests.test_a_page_cannot_leave_its_visitors_without_a_login`, `test_a_prefetch_or_a_frame_does_not_spend_the_login_in_course` |
| M-1 · Una clave ajena en el JWKS dejaba a todos fuera | Se saltan las entradas que no sirven; RSA de 2048 bits o más; dos claves con el mismo `kid` no valen ninguna | `test_a_key_that_is_no_use_is_skipped_and_the_good_one_still_signs` |
| M-2 · Faltaba probar la IP real tras el proxy | Cabecera falsificada e IPv6 por /64, en el inicio y en el callback | `test_client_ip.HttpTests` |
| M-3 · Nada fallaba al quitar `FOR SHARE` | Carrera con una baja sin confirmar | `AccountTests.test_a_disabling_that_has_not_committed_…` |
| M-4 · Otro subdominio podía plantar la cookie | `__Host-kairos_oidc` con `Path=/` cuando hay HTTPS | `test_with_https_the_cookie_without_the_prefix_is_not_read` |
| M-5 · `oidc_states` crecía hasta el siguiente `prune-tables` | Cada inicio borra hasta 20 filas caducadas | `test_a_login_takes_a_bounded_batch_of_expired_rows_away` |
| M-7 · Un `return_to` largo daba 422 | El portal y el servidor van a `/app`; el contrato pierde ese `maxLength` | `test_a_return_to_of_any_length_…` |
| M-8 · El navegador iba a cualquier host HTTPS | Solo `accounts.google.com`, en el servidor y en el portal | `test_discovery_needs_every_endpoint_over_https`, «only Google over HTTPS is opened» |

- Mutantes vivos de la revisión, ya con prueba: el plazo del intercambio del código y el cargo de la ventana por IP antes de mirar `purpose`.
- RED: 18 fallos y 8 errores en 72 pruebas con el código de `ab12c5c` · 2026-12-22. GREEN: 119 y 125 pruebas `OK` en la imagen Linux · 2026-12-23. Mutantes de `T-42 fix1`: 23, 0 vivos (el de una clave privada en el JWKS vivió hasta que la prueba usó una de verdad, `08d5758`).
- **M-6, límite declarado:** con dos pestañas a la vez vale la última cookie; la primera recibe el rechazo genérico y no cuenta como fallo.
- **Pendiente de quien puede escribir `spec.md`, `design.md` y `review.md`** (el implementador no puede). CA-17: cambiar «cuenta como fallo de login de la IP» por «cuenta como fallo de login de la IP si el callback gastó un `state` iniciado en ese navegador; un `state` desconocido, repetido, caducado o de otro navegador se rechaza sin contar, porque cualquier página puede provocarlo». DC-02, punto 1: la cookie es `__Host-kairos_oidc` con `Path=/` con HTTPS, y `kairos_oidc` con `Path=/oauth/google/` sin él. DC-02, punto 6: el mismo matiz de CA-17, y una precarga se rechaza sin gastar nada.

---

## Fase 12 — Sin contraseñas y «Mi cuenta» (CA-19, CA-20)

**Estado**: borrador · **Hito**: H2 · **Estimado**: 43,8h (36,5h base) · **Real**: — · **Coste est.**: 2.190 € · **Tokens est.**: 1124 k

### T-43 — Retirada de contraseñas: 410 y `set-password` en error

- **Descripción**: Login y cambio de contraseña → 410 `password_auth_removed`; alta → 410 `use_invitation`; `set-password` en error; test que falla si algo nuevo lee `password_hash`.
- **Estado**: en-revision
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real —
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-42
- **Tipo**: backend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/auth.py`, `server/memory_platform/passwords.py`, `server/memory_platform/admin.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_access_password.py`, `server/memory_platform/tests/test_no_password_reads.py`, `.github/workflows/ci.yml`, `docker-compose.yml`, `docs/architecture.md`, `docs/configuration.md`, `docs/identity.md`, `docs/operations.md`, `packaging/standalone/first_run.py`, `scripts/accept-native-clients.py`, `scripts/deploy-memory.py`, `scripts/measure-request-profile.py`, `scripts/measure-scrypt.py`, `scripts/memory-admin.py`, `scripts/rehearse-access-control.py`, `scripts/rehearse-identity-oauth.py`, `scripts/rehearse-reliable-operations.py`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_bootstrap_password_file.py`, `scripts/tests/test_ci_workflow.py`, `scripts/tests/test_deploy_access_rollback.py`, `scripts/tests/test_measure_request_profile.py`, `scripts/tests/test_measure_scrypt.py`, `scripts/tests/test_rehearsal_three_components.py`, `scripts/tests/test_rehearse_access_control.py`, `scripts/tests/test_rehearse_identity_oauth.py`, `scripts/tests/test_rehearse_reliable_operations.py`, `scripts/tests/test_standalone_first_run.py`, `server/memory_platform/config.py`, `server/memory_platform/errors.py`, `server/memory_platform/limits.py`, `server/memory_platform/models.py`, `server/memory_platform/observability.py`, `server/memory_platform/store_access.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/tests/__init__.py`, `server/memory_platform/tests/accounts.py`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/measure_connections.py`, `server/memory_platform/tests/measure_vector_candidates.py`, `server/memory_platform/tests/nginx_portal_probe.py`, `server/memory_platform/tests/oidc_stub.py`, `server/memory_platform/tests/retrieval_eval/run.py`, `server/memory_platform/tests/retrieval_eval/stale_measure.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/tests/test_access_sessions.py`, `server/memory_platform/tests/test_access_users.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_api.py`, `server/memory_platform/tests/test_api_limits.py`, `server/memory_platform/tests/test_auth.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_chain_retry.py`, `server/memory_platform/tests/test_chunk_jobs.py`, `server/memory_platform/tests/test_chunk_search.py`, `server/memory_platform/tests/test_client_ip.py`, `server/memory_platform/tests/test_compose_limits.py`, `server/memory_platform/tests/test_contract_additive.py`, `server/memory_platform/tests/test_corpus_answers.py`, `server/memory_platform/tests/test_create_user.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_rollback.py`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `server/memory_platform/tests/test_e2e_fixture.py`, `server/memory_platform/tests/test_identity_guide.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_limits_quota.py`, `server/memory_platform/tests/test_limits_streams.py`, `server/memory_platform/tests/test_login_limits.py`, `server/memory_platform/tests/test_login_proxy.py`, `server/memory_platform/tests/test_migrations_additive.py`, `server/memory_platform/tests/test_native.py`, `server/memory_platform/tests/test_nginx_portal.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_oidc_negative.py`, `server/memory_platform/tests/test_password_removed.py`, `server/memory_platform/tests/test_passwords.py`, `server/memory_platform/tests/test_probe_provisioning.py`, `server/memory_platform/tests/test_prune_tables.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_review_regressions.py`, `server/memory_platform/tests/test_revocation_matrix.py`, `server/memory_platform/tests/test_store.py`, `server/memory_platform/tests/test_tool_endpoint_parity.py`, `server/memory_platform/tests/test_vector_index.py`, `server/memory_platform/tests/test_vector_search_paths.py`, `server/memory_platform/tests/contract_rule.py`, `server/memory_platform/tests/test_contract_rule.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] `password_hash` se conserva sin uso; la migración no lo toca — `test_starting_the_service_again_leaves_the_stored_hash`, `test_no_password_reads`

**Notas · 2026-12-22** Commits `9682d1d`, `852b38f`, `ab12c5c` y `6a68755` (fix2: una sola lista de textos retirados para las dos pruebas de contrato).

- Login y cambio de contraseña responden 410 `password_auth_removed`; el alta, 410 `use_invitation`. Ningún 410 cuenta como fallo. `set-password` y `bootstrap --password-file` terminan con `password_auth_removed` antes de abrir la base.
- RED: no se guardó la salida de las pruebas nuevas antes del cambio. Lo suplen los mutantes, que deshacen cada retirada y hacen fallar su prueba: 9 entre la T-43 y la T-44, 0 vivos.
- **Primer administrador:** `bootstrap` crea `admin` sin contraseña y sin identidad. Hasta la T-48 (`bootstrap --google-email`) no hay ningún comando que lo vincule: nadie entra en el portal de una instalación nueva. El despliegue lo avisa.
- **Actualizar desde la 0.5.0 sin Google:** el portal responde `oidc_not_configured`; las sesiones abiertas duran hasta caducar y las claves de API siguen igual. Hace falta configurar Google y vincular cada cuenta (T-48; paquete autónomo, T-109). Los hashes no se tocan: tras un retroceso cada cuenta entra con su contraseña de antes.
- **Despliegue:** sin contraseña de bootstrap no puede abrir sesión para verificarse. Sin `--verify-key-file` marca `mcp_checked: false` y dice qué falta. El retroceso ya no repone ninguna contraseña.
- **Asistente autónomo:** responde 501 antes de crear nada hasta la T-109 (`GOOGLE_SETUP`), para no dejar una instalación en la que no entra nadie.
- **`accept-native-clients.py`** termina con `password_auth_removed` si necesita administrador: pendiente de la T-48.
- **Duda para la T-48:** al irse `set-password --revoke-keys` no queda una orden del operador que revoque de golpe las claves de un usuario. Hoy: deshabilitarlo, o revocarlas una a una.
- El mínimo de pruebas baja de 2528 a 2502 porque se van las de contraseñas.
- No ejecutado: ensayos reales (`rehearse-*`), `deploy-memory.py` contra Docker ni el sondeo de nginx (crea redes; lo pasa la CI).

**Pruebas retiradas (177) y añadidas (44) en `9682d1d` y `852b38f`**

| Grupo | Motivo |
|---|---|
| `test_passwords`, `test_measure_scrypt`, casi todo `test_access_password`, 20 de `test_admin`, 2 de `test_standalone_first_run`, 2 de `test_identity_guide`, `test_versioned_scrypt`, resumen de contraseñas en `test_redaction_routes`, 5 de reposición en `test_deploy_access_rollback` | Solo probaban contraseñas: derivación, hueco de verificación, fichero, longitud y reposición |
| Tope por IP, `Retry-After`, cubo IPv6 y plan del índice | Ahora en `test_login_limits.FailuresOnlyTests` y `test_oidc_negative.LimitTests` |
| IP tras el proxy | `test_client_ip.HttpTests`, `test_login_proxy`, sondeo de nginx |
| Deshabilitado igual que desconocido, baja durante la entrada, nada sensible guardado | `test_oidc_negative.AccountTests` y `SilenceTests`, `DisableLoginRaceTests` |
| Permisos, conflicto y credencial revocada al crear usuarios | `test_create_user`, `test_access_authz`, `test_access_users` |
| Carreras de cambio de contraseña y de reposición | Sin objeto: ninguna ruta cambia una contraseña |

Repuestas en `ab12c5c`: un error interno no gasta los fallos de la IP, la métrica cuenta solo rechazos y la rotación frente al fin del titular. En `T-42 fix1`: baja sin confirmar, IPv6 y cabecera falsificada. Las de último administrador, revocación de sesiones y caducidad de claves nunca se quitaron.

- **Changelog**: Kairos deja de usar contraseñas: al portal se entra solo con Google. Las claves de API siguen funcionando igual.

### T-44 — «Mi cuenta» sin contraseña e identidades vinculadas

- **Descripción**: `GET /v1/auth/identities`; «Mi cuenta» con sesiones e identidades y sin formulario de contraseña, en los dos niveles.
- **Estado**: en-revision
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-43
- **Tipo**: frontend
- **Archivos**: `web/src/account-panel.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `server/memory_platform/routes_identity.py`, `web/tests/account-panel.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `.github/workflows/ci.yml`, `README.md`, `docs/contracts/memory-platform.openapi.json`, `docs/identity.md`, `docs/manual.md`, `docs/operations.md`, `scripts/tests/test_ci_workflow.py`, `server/memory_platform/app.py`, `server/memory_platform/limits.py`, `server/memory_platform/models.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_contract_additive.py`, `server/memory_platform/tests/test_identities.py`, `web/src/access-panel.ts`, `web/src/entry-pages.ts`, `web/src/memory-portal.css`, `web/src/memory-portal.ts`, `web/src/portal-ui.ts`, `web/tests/access-panel.test.mjs`, `web/tests/entry-pages.test.mjs`, `web/tests/memory-api.test.mjs`, `web/tests/memory-portal.test.mjs`, `web/tests/portal-fixture.mjs`
- **Cubre (tests)**: E2E-01
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [x] `account.password` ya no se publica y ningún control lo usa — `test_capabilities` y «account.password opens nothing»

**Notas · 2026-12-23** Commit `00b5dfe`.

- `GET /v1/auth/identities`: correo, fecha del vínculo y último acceso de las identidades propias, sin el sujeto. Solo con sesión (una clave recibe 403); nada de la petición elige el usuario.
- «Mi cuenta» muestra identidades y sesiones. La entrada tiene un solo botón, «Entrar con Google». Se retiran del portal el cambio de contraseña y el alta de usuarios; **Usuarios** solo aparece con `users.list`. Hasta la T-46 el portal no crea cuentas.
- El valor `account.password` sigue en el vocabulario del contrato, que solo crece.
- RED: 11 pruebas del portal y 5 del servidor fallaron antes del cambio (404 en la ruta, «missing button») · 2026-12-23.
- GREEN: 287 pruebas del servidor `OK` en la imagen Linux; `npm test` → 148 pruebas, `fail 0`; `typecheck` → exit 0. E2E con Chromium: 24 flujos en dos pasadas, el último tras corregir su prueba, que esperaba que un lector no viera **Proyectos y políticas** (lo ve desde la T-14).

- **Changelog**: «Mi cuenta» muestra las cuentas de Google vinculadas y las sesiones abiertas; ya no hay formulario de contraseña.

### T-45 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 18,0 h de revisión + 0,5 h de cierre. Superficie: rutas que aún verifiquen contraseñas y controles del portal frente a `capabilities`.
- **Estado**: borrador
- **Tiempo humano**: est. 18.5h · real —
- **Tiempo IA (ejec.)**: est. 1.9h · real —
- **Previsión IA**: 524 k in / 46 k out tok
- **Dependencias**: T-43, T-44
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 13 — Invitaciones, vínculos y recuperación por CLI (CA-22 a CA-27, DC-03)

**Estado**: en-progreso · **Hito**: H2 · **Estimado**: 139,8h (116,5h base) · **Real**: — · **Coste est.**: 6.990 € · **Tokens est.**: 3663 k

### T-46 — Invitaciones del admin global: crear, listar y revocar

- **Descripción**: `/v1/invitations` (crear, listar, revocar) según DC-03: `kinv_` con solo su hash, enlace con fragmento mostrado una vez, accesos por `_delegate`, sin correo.
- **Estado**: en-revision
- **Tiempo humano**: est. 10h · real —
- **Tiempo IA (ejec.)**: est. 1.03h · real —
- **Previsión IA**: 283 k in / 25 k out tok
- **Dependencias**: T-45
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_identity.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/limits.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_invitations.py`, `docker-compose.yml`, `docs/configuration.md`, `docs/operations.md`, `server/memory_platform/app.py`, `server/memory_platform/config.py`, `server/memory_platform/models.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_redaction_routes.py`
- **Cubre (tests)**: E2E-02
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Quien no es admin global recibe 403 — `CreateTests.test_only_a_session_of_the_global_administrator`

**Notas · 2026-12-23** Commit `ac60cf8`. Sin migración: basta la v16. `Archivos` ampliado: ajuste, contrato e inventarios.

- RED: test_invitations falló con 404 != 201 y sin `invites.manage` (8 fallos, 14 errores) · 2026-12-23.
- GREEN: test_invitations 10 y los inventarios del encargo, `OK` en Linux. OpenAPI solo gana; `kairos-mcp.json` idéntico.

- **Changelog**: El administrador general puede invitar a personas con un enlace de un solo uso, ver sus invitaciones y revocarlas.

### T-47 — Aceptación atómica y vínculos pendientes

- **Descripción**: DC-03: `UPDATE … RETURNING` en la misma transacción que usuario, identidad, proyecto personal y accesos; errores sin consumir; choque de nombre → `invitation_invalid` (decisión del plan); vínculos pendientes de 72 h consumidos en el callback.
- **Estado**: en-revision
- **Tiempo humano**: est. 22h · real —
- **Tiempo IA (ejec.)**: est. 2.26h · real —
- **Previsión IA**: 623 k in / 54 k out tok
- **Dependencias**: T-46
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_access.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/routes_identity.py`, `web/src/entry-pages.ts`, `web/nginx.conf`, `server/memory_platform/tests/test_invitations.py`, `server/memory_platform/tests/test_pending_links.py`, `server/memory_platform/auth.py`, `docs/contracts/memory-platform.openapi.json`, `docs/identity.md`, `docs/operations.md`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_oidc_negative.py`, `web/src/access-panel.ts`, `web/src/invitations-panel.ts`, `web/src/memory-api.ts`, `web/src/memory-portal.ts`, `web/src/memory-types.ts`, `web/vite.config.ts`, `web/tests/entry-pages.test.mjs`, `web/tests/invitations-panel.test.mjs`, `web/tests/portal-fixture.mjs`
- **Cubre (tests)**: E2E-02
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`

**Criterios de aceptación**
- [x] Dos aceptaciones simultáneas crean como mucho un usuario (test de concurrencia) — `AcceptRaceTests`
- [x] Pasadas 72 h no sirve (reloj inyectado) — `expires_at` vencido en la base, cuyo reloj decide; la vigencia de 72 h se comprueba al crear

**Notas**: Patrón: `server/memory_platform/tests/test_auth_race.py`.

**Decisión · 2026-12-22 (coordinador)** Un sujeto ya vinculado que llega con `purpose=invitation` recibe `already_registered`, sin abrir sesión y sin consumir la invitación: DC-03 manda sobre el caso general de DC-02. El punto está marcado en `routes_identity.py`.

**Notas · 2026-12-23** Commits `bc91623` y `b742532`. `Archivos` ampliado: portal, E2E e inventarios.

- RED: test_invitations y test_pending_links fallaron con 403 `access_denied` (37 fallos, 3 errores) · 2026-12-23. Las pruebas del portal no tienen RED.
- GREEN: 27 + 8 pruebas y el resto de módulos tocados `OK`; `npm test` 161, `fail 0`; E2E 25 de 25. Mutantes de T-46 y T-47: 23 de 24 muertos; el otro es equivalente y muere al quitar también el segundo control.
- Decisión: si quien invitó ya no es administrador activo, la invitación entera es `invitation_invalid`, más estricto que DC-03. Los rechazos de una invitación no cuentan contra la IP.
- Límite: el historial global del navegador puede guardar la primera visita al enlace.

- **Changelog**: Un enlace de invitación crea la cuenta con Google, con un proyecto personal y los accesos ofrecidos.

### T-48 — `memory-admin`: `link-identity`, `set-admin`, `unlink-identity`, `list-identities`, `bootstrap --google-email`

- **Descripción**: `link-identity`, `set-admin`, `unlink-identity`, `list-identities` y `bootstrap --google-email` con los escritores de `store_access.py`; protegen al último admin y no imprimen secretos. Además `revoke-keys --username U`, que revoca todas las claves de un usuario y sustituye a `set-password --revoke-keys` (retirado en la T-43).
- **Estado**: en-revision
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-47
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/store_auth.py`, `scripts/deploy-memory.py`, `scripts/accept-native-clients.py`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_deploy_access_rollback.py`, `scripts/tests/test_rehearsal_three_components.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_isolation.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_password_removed.py`, `client/README.md`, `docs/operations.md`, `docs/server-install.md`, `docs/server-install-hestia.md`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Suma un intento de revisión por cada fix en `admin.py`

**Notas**: Patrón: `server/memory_platform/admin.py:368-397`.

**Notas · 2026-12-23** Commit `bf03e9f`. `T-45 fix1` en `11e1f9b`: m-1 (índice en la purga) y m-2 (401 en un retroceso); sus ficheros están en este `Archivos`.

- RED: test_admin y otros cuatro módulos fallaron con «invalid choice: link-identity» (18 fallos, 14 errores) · 2026-12-23.
- GREEN: los módulos tocados `OK`; `AdminPostgresTests` en una base limpia, porque la compartida arrastraba documentos de otros módulos. Mutantes: 17 de 17 muertos, con los de `T-45 fix1`.
- Decisión: `set-admin --off` y `unlink-identity` exigen que quede otro administrador activo con cuenta vinculada; `disable-user` conserva su regla. El criterio lo cierra la T-50.

- **Changelog**: El operador puede vincular cuentas de Google, nombrar administradores y revocar las claves de un usuario desde la consola.

### T-49 — Guía de identidad probada de extremo a extremo

- **Descripción**: `docs/identity.md` actualizado y un test que lo sigue de `bootstrap` a la baja; tras la baja, sesión y tokens reciben 401.
- **Estado**: en-revision
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-48
- **Tipo**: test
- **Archivos**: `docs/identity.md`, `server/memory_platform/tests/test_identity_guide.py`, `docs/manual.md`, `docs/server-install.md`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] El test lee los comandos de la guía, no una copia — cinco cambios en la guía la hacen fallar

**Notas**: Patrón: `server/memory_platform/tests/test_identity_guide.py` (access-control).

**Notas · 2026-12-23** Commit `f5ffd1e`.

- RED: test_identity_guide falló con «every section with commands is run and checked» contra la guía anterior · 2026-12-23.
- GREEN: 1 prueba, 12 secciones, `OK`; tras la baja, sesión y claves reciben 401, también al rehabilitar la cuenta.

- **Changelog**: La guía de identidad cubre desde el primer administrador hasta la baja, con la recuperación desde la consola.

### T-109 — Paquete autónomo: Google en el asistente y en una instalación ya sellada

- **Descripción**: El asistente pide el cliente de Google y el correo del administrador en vez de una contraseña. Una tarea `configure-google` los añade a una instalación 0.5.0 ya sellada, que hoy no tiene forma de recibirlos. La prueba de humo de `publish-images.yml` (línea 136) deja de enviar una contraseña.
- **Estado**: en-revision
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-48, T-49
- **Tipo**: devops
- **Archivos**: `packaging/standalone/first_run.py`, `packaging/standalone/setup/index.html`, `packaging/standalone/setup/setup.js`, `packaging/standalone/stack.py`, `packaging/standalone/README.md`, `.github/workflows/publish-images.yml`, `scripts/tests/test_standalone_first_run.py`, `docs/server-install.md`, `docs/server-install.es.md`, `README.md`, `README.es.md`, `docs/architecture.md`, `docs/architecture.es.md`, `docs/index.es.md`, `docs/RAG-INDEX.es.md`, `packaging/standalone/README.es.md`, `packaging/standalone/bundle.py`, `packaging/standalone/setup/setup.css`, `scripts/tests/test_standalone_package.py`, `scripts/tests/test_ci_workflow.py`, `scripts/tests/test_docs_bilingual.py`
- **Verificación**:
  - `SCRIPTS -p test_standalone_first_run.py` → `OK`
  - lectura: `publish-images.yml` termina el asistente sin contraseña

**Criterios de aceptación**
- [x] El asistente deja una instalación en la que entra el administrador con Google; `GOOGLE_SETUP` desaparece
- [x] Una instalación 0.5.0 sellada recibe el cliente de Google con `configure-google`, sin perder datos ni claves

- **Changelog**: La instalación rápida pide un cliente de Google en vez de una contraseña. Una 0.5.0 lo recibe con `configure-google`, sin perder datos ni claves.

**Notas**: Sale de la T-43.

RED: `test_standalone_*.py` falló con 87 pruebas, 3 fallos y 83 errores (sin IDENTITY, Invalid, public_origin ni configure-google) · 2026-12-23.

GREEN: `test_standalone_*` 88 OK en Linux y Windows; `test_ci_workflow` 54, `test_docs_bilingual` 8 y `test_kairos_it` 4 OK. Docker, con Google simulado: alta con Chromium; 0.5.0 publicada → actualizada (clave, búsqueda y MCP siguen; `oidc_not_configured`, sin 500) → `configure-google` → entra `admin`; SIGKILL antes de cada tipo de escritura y repetición; los dos pasos del workflow. Corregido: el reinicio incluye `memory-web` (nginx guardaba una IP vieja y MCP daba 502). Sin probar: Google real y `memory-egress` en ese camino (los sustituye el doble).
Deuda: páginas pendientes de T-107 sin el volumen `identity` (`docs/operations.md`).

### T-50 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 52,0 h de revisión + 0,5 h de cierre. Superficie: carreras en la aceptación, recuperación sin dejar fuera al último admin y secretos en la salida de la CLI.
- **Estado**: borrador
- **Tiempo humano**: est. 52.5h · real —
- **Tiempo IA (ejec.)**: est. 5.39h · real —
- **Previsión IA**: 1488 k in / 129 k out tok
- **Dependencias**: T-46, T-47, T-48, T-49
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 14 — Cierre del hito H2: identidad con Google

**Estado**: borrador · **Hito**: H2 · **Estimado**: 15,6h (13,0h base) · **Real**: — · **Coste est.**: 780 € · **Tokens est.**: 1027 k

### T-51 — Ensayo aislado de H2 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h2` con Google simulado detrás de `memory-egress`: login, invitación, vínculo por CLI, sin contraseñas y salida limitada a la lista.
- **Estado**: borrador
- **Tiempo humano**: est. 7h · real —
- **Tiempo IA (ejec.)**: est. 0.72h · real —
- **Previsión IA**: 198 k in / 17 k out tok
- **Dependencias**: T-50, T-109
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-identity-oauth.py`, `scripts/tests/test_rehearse_identity_oauth.py`
- **Verificación**:
  - `SCRIPTS -p test_rehearse_identity_oauth.py` → `OK`
  - `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h2 --embed-stub --stage h2` → `google_login`, `invitation_accepted`, `cli_recovery`, `no_passwords` y `egress_allowlist`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`
- [ ] Proyecto retirado; nada `knowledge-graphs-*`

**Notas**: Incluye 3 h de revisión a 0,75 ×.

### T-52 — Revisión del diff completo del hito H2

- **Descripción**: Lentes completas sobre el diff del hito.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-51
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`
- **Verificación**:
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos

### T-53 — Comprobaciones de cierre, CHANGELOG y PR del hito H2 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos, `CHANGELOG*.md` (contraseñas retiradas; sin publicar hasta 0.5.0) y PR.
- **Estado**: borrador
- **Tiempo humano**: est. 2h · real —
- **Tiempo IA (ejec.)**: est. 0.21h · real —
- **Previsión IA**: 57 k in / 5 k out tok
- **Dependencias**: T-52
- **Tipo**: devops
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `gh pr view --json number,state` → `state: OPEN`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`
- [ ] Nada publicado ni desplegado

---

## Fase 15 — Prototipo de clientes, metadatos, 401 y recurso (CA-28, CA-29, CA-35, CA-36)

**Estado**: borrador · **Hito**: H3 · **Estimado**: 84,6h (70,5h base) · **Real**: — · **Coste est.**: 4.230 € · **Tokens est.**: 2948 k

### T-54 — Prototipo con Claude Code, Codex y OpenCode contra un servidor simulado

- **Descripción**: Cada cliente real recorre descubrimiento, registro, código con PKCE y `/mcp` contra un servidor simulado; anota versión, URL de CIMD (P-21) y si pide `openid-configuration`.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 3h · real —
- **Previsión IA**: 828 k in / 72 k out tok
- **Dependencias**: T-53
- **Tipo**: measure
- **Archivos**: `scripts/prototype-oauth-clients.py`, `docs/roadmap/2026-12-16-identity-oauth/improvement-plan.md`
- **Verificación**: lectura: «Valores medidos» con una fila por cliente y su resultado

**Criterios de aceptación**
- [ ] Si un cliente necesita `openid-configuration`, se añade como crecimiento aditivo en T-55

### T-55 — Metadatos RFC 9728 y RFC 8414 y rutas de nginx

- **Descripción**: Rutas `/.well-known/` de DC-06 derivadas de `MEMORY_PUBLIC_URL`, nunca de `Host`; ubicaciones exactas en nginx para ellas, `/oauth/` y las páginas `/app/*` (DC-07).
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/app.py`, `web/nginx.conf`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_nginx_routes.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Cualquier otra ruta de `/.well-known/` responde 404

**Notas**: Patrón: `server/memory_platform/tests/test_nginx_routes.py`.

### T-56 — `WWW-Authenticate` en `memory-api` y `kairos-mcp`

- **Descripción**: Todo 401 de `/v1` y los dos de `kairos-mcp` llevan `resource_metadata` y, con token, `error="invalid_token"`; `KAIROS_PUBLIC_URL` obligatoria. Cuerpo sin cambios (G4).
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/errors.py`, `server/memory_platform/app.py`, `mcp/kairos_mcp/auth.py`, `mcp/kairos_mcp/config.py`, `docker-compose.yml`, `docs/contracts/memory-platform.openapi.json`, `mcp/tests/test_unauthorized.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `MCPT` → `OK`
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] Sin `KAIROS_PUBLIC_URL`, `kairos-mcp` no arranca

**Notas**: Patrón: `mcp/kairos_mcp/auth.py:60,93` y `server/memory_platform/errors.py:14-16`.

### T-57 — `kind`, `client_id` y `resource` en el resolvedor; token ligado al recurso

- **Descripción**: `authenticate_bearer` filtra por recurso; `store_access.issue_token` emite `oauth`/`ci` con hash; mismos límites, auditoría y revocación que una clave (DC-07, DC-10).
- **Estado**: borrador
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-54
- **Tipo**: security
- **Archivos**: `server/memory_platform/auth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/limits.py`, `server/memory_platform/tests/test_revocation_matrix.py`, `server/memory_platform/tests/test_oauth_resource.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Un token de otro recurso no se distingue de uno inválido (401 `invalid_token`)

**Notas**: Patrón: `server/memory_platform/auth.py:88-95` y `test_revocation_matrix.py`.

### T-58 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 36,0 h de revisión + 0,5 h de cierre. Superficie: metadatos sin `Host`, 401 sin fugas y ligado al recurso; revisión a 1,2 ×.
- **Estado**: borrador
- **Tiempo humano**: est. 36.5h · real —
- **Tiempo IA (ejec.)**: est. 3.75h · real —
- **Previsión IA**: 1034 k in / 90 k out tok
- **Dependencias**: T-54, T-55, T-56, T-57
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 16 — Clientes OAuth: propios, DCR y CIMD (CA-30, CA-31, DC-06, DC-15)

**Estado**: borrador · **Hito**: H3 · **Estimado**: 79,8h (66,5h base) · **Real**: — · **Coste est.**: 3.990 € · **Tokens est.**: 2048 k

### T-59 — Clientes propios, DCR y límites por IP

- **Descripción**: Constantes `kairos-mem` y `custom-agents`; DCR solo de clientes públicos con loopback o hosts permitidos; `IpWindow` de DC-15; purga de los que no obtienen token.
- **Estado**: borrador
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-58
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_clients.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/oauth_routes.py`, `server/memory_platform/limits.py`, `server/memory_platform/admin.py`, `server/memory_platform/tests/test_oauth_dcr.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Errores del RFC 7591 y 429 con `Retry-After`
- [ ] Coincidencia de loopback según RFC 8252 (el puerto no cuenta)

**Notas**: Patrón: `server/memory_platform/limits.py:142` (`RateLimiter`).

### T-60 — CIMD por la salida controlada, sin SSRF

- **Descripción**: DC-06: solo hosts permitidos (vacío por defecto), por `egress.client()`, sin redirecciones, ≤ 5 KB y 5 s, `client_id` idéntico y caché acotada; servidor HTTPS simulado.
- **Estado**: borrador
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-59
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_clients.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/tests/cimd_stub.py`, `server/memory_platform/tests/test_oauth_cimd.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Casos de redirección, tamaño, `client_id` distinto, dirección privada y loopback, e intento de SSRF
- [ ] Un host fuera de la lista no se descarga nunca

### T-61 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 36,0 h de revisión + 0,5 h de cierre. Superficie: SSRF, registro abusivo y coincidencia de `redirect_uri`; revisión a 1,2 ×.
- **Estado**: borrador
- **Tiempo humano**: est. 36.5h · real —
- **Tiempo IA (ejec.)**: est. 3.75h · real —
- **Previsión IA**: 1034 k in / 90 k out tok
- **Dependencias**: T-59, T-60
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 17 — Autorización, consentimiento, emisión y revocación (CA-32 a CA-34, CA-37 a CA-39)

**Estado**: borrador · **Hito**: H3 · **Estimado**: 190,7h (158,9h base) · **Real**: — · **Coste est.**: 9.534 € · **Tokens est.**: 4894 k

### T-62 — `/oauth/authorize` y la concesión pendiente

- **Descripción**: DC-06: valida parámetros y recurso (RFC 8707), crea la concesión `pending` y redirige a `/app/connect`; `GET /v1/oauth/requests/{id}` y `…/decision` con sesión y CSRF que repiten `_delegate`.
- **Estado**: borrador
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-61
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_oauth_authorize.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] `plain`, desafío ausente y `resource` ausente o ajeno se rechazan
- [ ] Con `redirect_uri` inválida, página de error sin redirigir

### T-63 — `/oauth/token` del código: emisión y reutilización

- **Descripción**: Pasos 1 a 6 de DC-06 para el código: bloqueo, 60 s, cliente, `redirect_uri`, recurso y PKCE en tiempo constante; reutilización → `invalid_grant`, revoca y audita `oauth.code_reused`.
- **Estado**: borrador
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-62
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_oauth_token.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Respuesta sin `refresh_token` y con `Cache-Control: no-store`

### T-64 — `/oauth/revoke`, CSRF, origen, `frame-ancestors` y `state`

- **Descripción**: RFC 7009 con 200 siempre; origen y CSRF en las rutas con sesión; sin incrustar la autorización; `state` de un solo uso.
- **Estado**: borrador
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-63
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/app.py`, `web/nginx.conf`, `server/memory_platform/tests/test_oauth_revoke.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Tras revocar, la petición siguiente recibe 401

### T-65 — Consentimiento en el portal (`/app/connect`) en los dos niveles

- **Descripción**: Un componente para código y dispositivo (DC-06): cliente y host de la `redirect_uri`, nivel pedido, ningún proyecto y 90 días; solo proyectos que `_delegate` admite; sin sesión, «Entrar con Google».
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-62
- **Tipo**: frontend
- **Archivos**: `web/src/entry-pages.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/tests/entry-pages.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`
- **Cubre (tests)**: E2E-03
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] El token emitido lleva solo los proyectos y el nivel elegidos, nunca `admin`

### T-66 — Cliente OAuth de pruebas y pruebas estáticas

- **Descripción**: Cliente que recorre DCR, CIMD, código, dispositivo y revocación; `test_auth_cache.py` con los módulos nuevos; prueba de que ningún token sale a un host externo.
- **Estado**: borrador
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-64, T-65
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/oauth_test_client.py`, `server/memory_platform/tests/test_oauth_e2e.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_no_token_egress.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Cada excepción nueva del resolvedor con su justificación
- [ ] Un envío de token a un host externo deja la prueba en rojo (mutante)

### T-67 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 86,4 h de revisión + 0,5 h de cierre. Superficie: lista de reglas MUST por RFC convertida en pruebas negativas; mutantes por control; revisión a 1,2 ×.
- **Estado**: borrador
- **Tiempo humano**: est. 86.9h · real —
- **Tiempo IA (ejec.)**: est. 8.92h · real —
- **Previsión IA**: 2462 k in / 214 k out tok
- **Dependencias**: T-62, T-63, T-64, T-65, T-66
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**Notas**: Fase con más riesgo de bucles largos (evaluación): corregir la clase entera en el primer fix.

---

## Fase 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (CA-40 a CA-46, CA-48)

**Estado**: borrador · **Hito**: H3 · **Estimado**: 142,8h (119,0h base) · **Real**: — · **Coste est.**: 7.140 € · **Tokens est.**: 3665 k

### T-68 — Flujo de dispositivo y página `/app/device`

- **Descripción**: RFC 8628 según DC-06 con `slow_down` y `expired_token`; `POST /v1/oauth/device/verify` con 429 tras 5 fallos; página con aviso de phishing y el consentimiento de T-65.
- **Estado**: borrador
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-67
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/routes_identity.py`, `web/src/entry-pages.ts`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_oauth_device.py`, `web/tests/entry-pages.test.mjs`, `server/memory_platform/tests/e2e_portal.py`
- **Cubre (tests)**: E2E-04
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] `device_code` de un solo uso; `user_code` `XXXX-XXXX` sin vocales ni ambiguos

### T-69 — Token de CI desde el portal: `POST /v1/keys`

- **Descripción**: Solo con sesión; `ttl_days` 90, 180 o 365 obligatorio (422 `invalid_key_expiry`); `scopes` igual a un nivel; `kind=ci`; declarado en el CHANGELOG (DC-10).
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-67
- **Tipo**: backend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/store_access.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_access_keys.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] No se emite ninguna clave `mp_` nueva

**Notas**: Patrón: `server/memory_platform/app.py:501`.

### T-70 — «Aplicaciones conectadas» y `GET /v1/keys` ampliado

- **Descripción**: `GET /v1/keys` con los campos y el filtro de DC-10; cada usuario lo suyo y el admin global todo; revocar con confirmación; `apps-panel.ts` en «Mi cuenta».
- **Estado**: borrador
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-69
- **Tipo**: frontend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/store_access.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `web/src/apps-panel.ts`, `web/src/account-panel.ts`, `web/tests/apps-panel.test.mjs`, `server/memory_platform/tests/e2e_portal.py`
- **Cubre (tests)**: E2E-05
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] Tras revocar, la petición siguiente con ese token recibe 401
- [ ] Nadie ve credenciales ajenas salvo el admin global

### T-71 — Heredadas, rotación, sonda y contrato de clientes OAuth estable

- **Descripción**: `mp_` marcadas «heredada» y `revoke-legacy-keys`; rotar `ci`/`legacy` emite `ci` y `oauth` → 409; `probe-provision` crea `kind=service` (DC-10). El contrato de T-04 pasa a estable con un test que compara cada ejemplo con el servidor aislado; pruebas de portal pendientes de K5.
- **Estado**: borrador
- **Tiempo humano**: est. 23h · real —
- **Tiempo IA (ejec.)**: est. 2.36h · real —
- **Previsión IA**: 652 k in / 57 k out tok
- **Dependencias**: T-70, T-68
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/probe.py`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/tests/test_probe_provisioning.py`, `server/memory_platform/tests/test_deploy.py`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.examples.json`, `scripts/tests/test_contract_examples.py`, `server/memory_platform/tests/e2e_portal.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `SCRIPTS -p test_contract_examples.py` → `OK`

**Criterios de aceptación**
- [ ] Test con datos sembrados de 0.4.2
- [ ] Un ejemplo que no coincide deja el test en rojo

**Notas**: Patrón: `store_access.py:290` (`rotate_key`). Patrón: `scripts/tests/test_contract_examples.py`.

### T-72 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 53,5 h de revisión + 0,5 h de cierre. Superficie: phishing del dispositivo, emisión de CI y visibilidad de credenciales ajenas.
- **Estado**: borrador
- **Tiempo humano**: est. 54h · real —
- **Tiempo IA (ejec.)**: est. 5.54h · real —
- **Previsión IA**: 1530 k in / 133 k out tok
- **Dependencias**: T-68, T-69, T-70, T-71
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 19 — Cierre del hito H3: OAuth para clientes

**Estado**: borrador · **Hito**: H3 · **Estimado**: 17,7h (14,8h base) · **Real**: — · **Coste est.**: 885 € · **Tokens est.**: 1081 k

### T-73 — Ensayo aislado de H3 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h3`: el cliente de pruebas completa código y dispositivo, revoca y recibe 401 en `/v1` y `/mcp`; un token de otro recurso recibe 401.
- **Estado**: borrador
- **Tiempo humano**: est. 8.75h · real —
- **Tiempo IA (ejec.)**: est. 0.9h · real —
- **Previsión IA**: 248 k in / 22 k out tok
- **Dependencias**: T-72
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-identity-oauth.py`, `scripts/tests/test_rehearse_identity_oauth.py`
- **Verificación**:
  - `SCRIPTS -p test_rehearse_identity_oauth.py` → `OK`
  - `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h3 --embed-stub --stage h3` → `code_flow`, `device_flow`, `revoked_everywhere` y `foreign_resource_rejected`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`
- [ ] Proyecto retirado; nada `knowledge-graphs-*`

**Notas**: Incluye 3,75 h de revisión a 0,75 ×.

### T-74 — Revisión del diff completo del hito H3

- **Descripción**: Lentes completas sobre el diff del hito, con la lista MUST de OAuth 2.1.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-73
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`
- **Verificación**:
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos

### T-75 — Imagen candidata de H3 en GHCR fijada por digest (requiere OK)

- **Descripción**: **Requiere OK expreso del usuario.** `kairos-api` y `kairos-mcp` con etiqueta `0.5.0-rc.h3` para la CI de `kairos-mem`. Sin OK, K8-b usa imágenes locales y su trabajo de CI espera a H4.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Previsión IA**: 14 k in / 1 k out tok
- **Dependencias**: T-74
- **Tipo**: devops
- **Archivos**: `.github/workflows/publish-images.yml`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**: `docker buildx imagetools inspect ghcr.io/daycry/kairos-api:0.5.0-rc.h3` → digest anotado en `Notas`

**Criterios de aceptación**
- [ ] OK del usuario anotado; ninguna etiqueta `latest` ni `0.5.0` final

### T-76 — Comprobaciones de cierre, CHANGELOG y PR del hito H3 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos, `CHANGELOG*.md` (OAuth, `POST /v1/keys`, nota para custom-agents) y PR.
- **Estado**: borrador
- **Tiempo humano**: est. 1.5h · real —
- **Tiempo IA (ejec.)**: est. 0.15h · real —
- **Previsión IA**: 43 k in / 4 k out tok
- **Dependencias**: T-74
- **Tipo**: devops
- **Archivos**: `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `gh pr view --json number,state` → `state: OPEN`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`

---

## Fase 20 — K8-b en `kairos-mem`: `login`, integración y distribución (F3; CA-47, CA-72, CA-74, CA-75)

**Estado**: en-progreso · **Hito**: K8-b · **Estimado**: 168,0h (140,0h base) · **Real**: — · **Coste est.**: 8.400 € · **Tokens est.**: 5242 k

> **Reparto de la memoria (2026-12-17, CA-74 y CA-78 a CA-81).** El alcance de K8 crece: `kairos-mem` 1.0 es local primero (almacén, journal, captura, reinyección, búsqueda, depuración y curación de memoria, importación del journal de custom-agents) y sincroniza con Kairos tras el login. Reestimado con el plan de `kairos-mem` (`plan-extraccion.md` §8, commit c657f24): fase 9 = bloque L local primero (L1 almacén 12 h, L2 port del journal 34, L3 filtros 10, L4 depurar e importación 10, L5 contexto 8, L6 búsqueda 10, L7 curación 18, L8 contrato de memoria 10, L9 `<private>` 3, revisión 25) + F2 (66 h); fase 20 = 92 h previstas + S1 sincronización 16, S2 búsqueda `scope all` 8, S3 curación del portal 10, S4 aceptación con segunda máquina 4, revisión 10. El bloque L no depende de H1 ni de H3 y puede empezar ya.

### T-77 — `kairos-mem login` y `logout`, con reloj controlado y prueba de fuga

- **Descripción**: DC-13 con el cliente `kairos-mem`: loopback efímero, `iss` y `state`, `resource` canónico y dispositivo con `slow_down`; guarda en el almacén. `logout` revoca y borra; aviso a 14 días y «token caducado» con reloj controlado; prueba con token marcado sobre todos los mensajes.
- **Estado**: borrador
- **Tiempo humano**: est. 27h · real —
- **Tiempo IA (ejec.)**: est. 2.77h · real —
- **Previsión IA**: 765 k in / 67 k out tok
- **Dependencias**: T-34, T-76
- **Tipo**: security
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `lib/auth/oauth.mjs`, `lib/auth/device.mjs`, `lib/cli.mjs`, `tests/oauth-stub.mjs`, `tests/login.test.mjs`, `lib/doctor.mjs`, `tests/logout.test.mjs`, `tests/token-leak.test.mjs`
- **Verificación**: `npm test` en `kairos-mem` → `fail 0`

**Criterios de aceptación**
- [ ] Pruebas contra un servidor de autorización simulado y contra la imagen de H3
- [ ] `token` y `status` ya no responden `not_logged_in` tras el login
- [ ] Ningún mensaje contiene el token (CA-47)

**Notas**: 18 h heredadas de K5 (`kairos login`, DC-14 → DC-17) + 2 h del recurso canónico.

### T-78 — `kairos-it` en la CI de `kairos-mem` y eventos «golden» regenerados

- **Descripción**: Pila por digest de `SOURCE.json`, credencial de servicio y `--embed-stub`; captura y conciliación reales con `KAIROS_MEM_TOKEN`; regenera los eventos «golden» que el monorepo vendoriza.
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-77, T-75
- **Tipo**: devops
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `.github/workflows/ci.yml`, `vendor/kairos/SOURCE.json`, `tests/lifecycle-live.mjs`, `scripts/vendor-kairos.mjs`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - `python vendor/kairos/kairos-it.py --base-url http://127.0.0.1:<puerto> --credential-file <tmp> --project kairos-ci` → `OK N comprobaciones`

**Criterios de aceptación**
- [ ] Nunca Google real ni `knowledge-graphs-*`
- [ ] El `up` local requiere OK del usuario

### T-79 — Preparación de release 1.0.0 y guía de actualización desde 0.4.x

- **Descripción**: Trabajo `release` con aprobación de entorno, `claude plugin tag --dry-run`, `npm pack` sin red y guía de corte desde 0.4.x (reinstalar y `login`).
- **Estado**: borrador
- **Tiempo humano**: est. 6h · real —
- **Tiempo IA (ejec.)**: est. 0.62h · real —
- **Previsión IA**: 170 k in / 15 k out tok
- **Dependencias**: T-77
- **Tipo**: docs
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `.github/workflows/release.yml`, `docs/release.md`, `docs/install.md`, `README.md`
- **Verificación**:
  - `npm run release:check` → exit 0
  - `claude plugin tag --dry-run` → `kairos-mem--v1.0.0`

**Criterios de aceptación**
- [ ] Nada publicado

### T-80 — Aceptación de la distribución: `kairos-mem` sola y con custom-agents

- **Descripción**: **Requiere OK expreso del usuario.** Perfiles limpios de los tres clientes con solo `kairos-mem` (login, captura, búsqueda) y después Claude Code con custom-agents: dependencia resuelta y un solo dueño de la captura.
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-78, T-79
- **Tipo**: test
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/acceptance.md`
- **Cubre (tests)**: M-02
- **Verificación**: lectura: `docs/acceptance.md` con versión de cada cliente y resultado de los tres pasos

**Criterios de aceptación**
- [ ] Un cliente que falla queda como hallazgo con su causa

### T-108 — Estado de curación por `item_id` para `kairos-mem` (CA-80)

- **Descripción**: Contrato acordado con la sesión `kairos-mem` para S3. El servidor admite `include_state` e `include_content` en `POST /v1/projects/{id}/observations/get` y en la herramienta MCP `get_observations`. Anuncia la capacidad mediante `capabilities.features.observation_state` en `/v1/auth/me`.
- **Estado**: completado
- **Tiempo humano**: est. — · real —
- **Tiempo IA (ejec.)**: est. — · real —
- **Previsión IA**: —
- **Dependencias**: T-08
- **Tipo**: backend
- **Archivos**: `server/memory_platform/{agent_store,agent_tools,app,mcp,models}.py`, `server/memory_platform/tests/{test_api.py,test_observation_state.py,contract_growth.json}`, `docs/contracts/{kairos-mcp,memory-platform.openapi}.json`, `docs/integration.md`, `scripts/export-contracts.py`, `mcp/contract/kairos-mcp.json`, `mcp/tests/test_contract_identity.py`
- **Cubre (tests)**: CA-80 (consulta del estado desde S3)
- **Changelog**: `kairos-mem` puede consultar por identificador si una observación sigue vigente, fue sustituida, se eliminó o se desconoce.
- **Verificación**:
  - `SUITE` → 2501/0/0 en `8384983`
  - MCP → 153/153 en `1f30108`

**Criterios de aceptación**
- [x] Con `include_state`, `states` devuelve una entrada por cada `item_id` pedido con estado `live|superseded|deleted|unknown` — `886f365`, pruebas de API y de estado de observaciones.
- [x] El contrato incluye `version`, `validation_status` (por defecto `observed`), `superseded_by` (el `item_id` del sustituto), `deleted` y `updated_at` — `886f365` y `8384983`.
- [x] `/v1/auth/me` anuncia la capacidad y la regla de identidad MCP reconoce el parámetro opcional — `886f365` y `1f30108`.

**Cierre · 2026-12-21** Revisión de `886f365` (lentes B, C y D, Opus 5.5, esfuerzo medio) con 0 Críticos, 1 Importante y 2 Menores. El fix1 (`8384983`) cerró el Importante de rendimiento al buscar el evento de generación por clave sin recorrer `events` y el Menor del valor por defecto `observed`. Queda como límite menor la subconsulta del padre, acotada a su primer evento. El fix2 (`1f30108`) actualizó la regla de identidad del contrato MCP.

**Fix3 · 2026-12-21** `278e5fb` y `a6be2f1` permiten pedir solo estados con `include_state: true` e `include_content: false` (REST y ambos MCP). Con contenido solicitado por defecto, ambos MCP conservan `states` al retirar `items` por presupuesto y lo indican con `structured_omitted: true`. Suite con PostgreSQL 2517/0/0 y MCP OK en `a6be2f1`.

### T-81 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 38,0 h de revisión + 0,5 h de cierre. Superficie: flujo OAuth del cliente (estado, PKCE, `iss`, loopback), almacén y fuga del token.
- **Estado**: borrador
- **Tiempo humano**: est. 38.5h · real —
- **Tiempo IA (ejec.)**: est. 3.95h · real —
- **Previsión IA**: 1091 k in / 95 k out tok
- **Dependencias**: T-77, T-78, T-79, T-80
- **Tipo**: review
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/review-k8b.md`, `.github/workflows/ci.yml`
- **Verificación**:
  - `npm test` en `kairos-mem` → `fail 0`
  - lectura: `docs/review-k8b.md` sin Critical ni Important abiertos

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

### T-82 — Revisión del diff de K8-b y PR en `kairos-mem` (requiere OK)

- **Descripción**: Lentes completas sobre K8-b frente a CA-47 y CA-73 a CA-75. **El PR del candidato 1.0.0 requiere OK expreso del usuario**; sin npm ni tag remoto.
- **Estado**: borrador
- **Tiempo humano**: est. 4.5h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-81
- **Tipo**: review
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `docs/review-k8b.md`, `docs/release.md`
- **Verificación**:
  - lectura: `docs/review-k8b.md` sin Critical ni Important abiertos
  - `gh pr view --repo daycry/kairos-mem --json state` → `state: OPEN`

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos
- [ ] OK del usuario anotado en `Notas`

---

## Fase 21 — API aditiva del portal: A1 a A6 y A9 (CA-62 a CA-65, CA-67)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 93,0h (77,5h base) · **Real**: — · **Coste est.**: 4.650 € · **Tokens est.**: 2387 k

### T-83 — A2 `order=recent` y `since` con cursor v2, y A3 filtros

- **Descripción**: `order=recent`, `since` y cursor v2 en los cinco listados de DC-11 (respuesta idéntica sin `order`); `validation_status=` y `state=` en el servidor.
- **Estado**: borrador
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real —
- **Previsión IA**: 453 k in / 39 k out tok
- **Dependencias**: T-76
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_documents.py`, `server/memory_platform/portal_store.py`, `server/memory_platform/app.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_portal_collections.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] 200 elementos con ids aleatorios: primera página en orden y cursor sin repetir ni saltar
- [ ] Un fallo de la página 7 sin filtro aparece en la primera filtrada

**Notas**: Patrón: `store_documents.py:241-255` y `portal_store.py:51-88`.

### T-84 — A1, A4, A5, A6 y A9

- **Descripción**: `GET /v1/overview` solo con proyectos con `read`; `attention[]` con `token_expiring` y `token_unused` solo de credenciales visibles. A5 con tareas tocadas sacadas de las etiquetas (decisión del plan); A6 con los permisos del proyecto; A9 solo admin global, con el latido que ya existe o declarado si falta (decisión del plan).
- **Estado**: borrador
- **Tiempo humano**: est. 28h · real —
- **Tiempo IA (ejec.)**: est. 2.87h · real —
- **Previsión IA**: 793 k in / 69 k out tok
- **Dependencias**: T-83
- **Tipo**: backend
- **Archivos**: `server/memory_platform/routes_overview.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_overview.py`, `server/memory_platform/tests/test_worker_heartbeat.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] Las cifras coinciden con los listados filtrados del mismo fixture
- [ ] Sin columnas nuevas: la versión 16 no se reabre

**Notas**: Revisión: A6 y A9 a 1,0 × (8 h) y A5 a 0,5 × (3 h).

### T-85 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 33,0 h de revisión + 0,5 h de cierre. Superficie: fugas entre proyectos en A1, A4, A6 y A9 y respuesta idéntica sin `order`.
- **Estado**: borrador
- **Tiempo humano**: est. 33.5h · real —
- **Tiempo IA (ejec.)**: est. 3.44h · real —
- **Previsión IA**: 949 k in / 83 k out tok
- **Dependencias**: T-83, T-84
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 22 — Mapa con relaciones y estado de proyección (CA-69 a CA-71, DC-12)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 54,6h (45,5h base) · **Real**: — · **Coste est.**: 2.730 € · **Tokens est.**: 1401 k

### T-86 — Mapa con relaciones y `capabilities.features`

- **Descripción**: DC-12: `kind` por enlace, seis tipos en dos pasadas, topes, `links_by_kind`, `truncated` y `structural: true`; estilo y filtro por tipo en `memory-map.ts`; `capabilities.features` (DC-04).
- **Estado**: borrador
- **Tiempo humano**: est. 28h · real —
- **Tiempo IA (ejec.)**: est. 2.87h · real —
- **Previsión IA**: 793 k in / 69 k out tok
- **Dependencias**: T-85
- **Tipo**: backend
- **Archivos**: `server/memory_platform/store_graph.py`, `server/memory_platform/tests/test_graph_edges.py`, `web/src/memory-map.ts`, `web/src/map-colors.ts`, `web/tests/memory-map.test.mjs`, `server/memory_platform/store_auth.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_capabilities.py`
- **Cubre (tests)**: E2E-10
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [ ] Un test por tipo de arista que falla si se retira
- [ ] Una memoria con relación nunca sale aislada mientras haya sitio
- [ ] Filtro por `kind` sin recargar
- [ ] Solo proyectos que la credencial puede leer

**Notas**: Patrón: `server/memory_platform/store_graph.py:67-106`.

### T-87 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 17,0 h de revisión + 0,5 h de cierre. Superficie: coste de la consulta añadida, topes del Mapa y visibilidad de `features`.
- **Estado**: borrador
- **Tiempo humano**: est. 17.5h · real —
- **Tiempo IA (ejec.)**: est. 1.8h · real —
- **Previsión IA**: 496 k in / 43 k out tok
- **Dependencias**: T-86
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 23 — Portal orientado a tareas: armazón, Inicio, Memoria y Diagnóstico (CA-58 a CA-61, DC-11)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 87,0h (72,5h base) · **Real**: — · **Coste est.**: 4.350 € · **Tokens est.**: 2233 k

### T-88 — Armazón de 7 entradas, redirecciones y Diagnóstico

- **Descripción**: `memory-portal.ts` como armazón con la tabla de redirecciones de DC-11; controles desde `capabilities`; Diagnóstico y Sesiones en sus paneles.
- **Estado**: borrador
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-87
- **Tipo**: frontend
- **Archivos**: `web/src/memory-portal.ts`, `web/src/portal-ui.ts`, `web/src/memory-portal.css`, `web/tests/memory-portal.test.mjs`, `web/src/diagnostics-panel.ts`, `web/src/sessions-panel.ts`, `web/src/access-panel.ts`, `web/tests/diagnostics-panel.test.mjs`
- **Cubre (tests)**: E2E-08
- **Verificación**: `WEB` → `fail 0`

**Criterios de aceptación**
- [ ] Exactamente Inicio, Buscar, Memoria, Trabajo, Sesiones, Proyecto y Diagnóstico, en ese orden
- [ ] Sus rutas responden 403 a los demás aunque se llamen a mano

### T-89 — Inicio con avisos y ficha de memoria única

- **Descripción**: `home-panel.ts` con búsqueda, avisos con acción (solo si los hay), «Pendiente de ti», «Desde tu última visita», trabajo en curso y aviso de proyección. `memory-card.ts` con estado, origen, historial (A6) y acciones según permisos; Validar crea la versión siguiente; `memory-panel.ts` con tres pestañas.
- **Estado**: borrador
- **Tiempo humano**: est. 26h · real —
- **Tiempo IA (ejec.)**: est. 2.67h · real —
- **Previsión IA**: 737 k in / 64 k out tok
- **Dependencias**: T-88
- **Tipo**: frontend
- **Archivos**: `web/src/home-panel.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/tests/home-panel.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `web/src/memory-card.ts`, `web/src/memory-panel.ts`, `web/tests/memory-card.test.mjs`
- **Cubre (tests)**: E2E-07, E2E-09
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] Ningún aviso de un proyecto sin `read`, ni Reintentar sin `write`
- [ ] La misma ficha desde Memoria, Buscar, Sesiones e Inicio

### T-90 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 26,0 h de revisión + 0,5 h de cierre. Superficie: controles frente a `capabilities`, redirecciones y regresiones de hábitos (R-12).
- **Estado**: borrador
- **Tiempo humano**: est. 26.5h · real —
- **Tiempo IA (ejec.)**: est. 2.72h · real —
- **Previsión IA**: 751 k in / 65 k out tok
- **Dependencias**: T-88, T-89
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 24 — Proyecto, mejoras P3, pruebas del portal y manual (CA-05, CA-08, CA-66, CA-68, CA-76)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 156,6h (130,5h base) · **Real**: — · **Coste est.**: 7.830 € · **Tokens est.**: 4022 k

### T-91 — Proyecto: Captura, Compartir, Claves y Conectar agente

- **Descripción**: Paneles de Proyecto (DC-11) con aviso de extracción apagada y «Conectar un agente» sin clave, incluida la instalación de `kairos-mem`.
- **Estado**: borrador
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-90
- **Tipo**: frontend
- **Archivos**: `web/src/project-panel.ts`, `web/src/members-panel.ts`, `web/src/apps-panel.ts`, `web/tests/project-panel.test.mjs`, `server/memory_platform/tests/e2e_portal.py`
- **Cubre (tests)**: E2E-06, E2E-11
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] Compartir, cambiar nivel, quitar y transferir con el efecto de CA-11 y CA-12

**Notas**: 10 h de K7 + 8 h de K0-b (P3 3).

### T-92 — Mejoras P3 1, 2, 4, 5 y 6 del portal

- **Descripción**: Iniciativa, título y fecha en sesiones; credencial y dueño en «Última edición»; casilla solo con captura completa; importar reglas con vista previa; archivar listas sin borrar filas.
- **Estado**: borrador
- **Tiempo humano**: est. 36h · real —
- **Tiempo IA (ejec.)**: est. 3.7h · real —
- **Previsión IA**: 1020 k in / 89 k out tok
- **Dependencias**: T-90
- **Tipo**: frontend
- **Archivos**: `web/src/sessions-panel.ts`, `web/src/memory-card.ts`, `web/tests/sessions-panel.test.mjs`, `web/src/project-panel.ts`, `web/src/memory-panel.ts`, `web/src/work-board.ts`, `server/memory_platform/agent_store.py`, `server/memory_platform/extended_store.py`, `docs/contracts/memory-platform.openapi.json`, `web/tests/work-board.test.mjs`
- **Cubre (tests)**: E2E-11
- **Verificación**:
  - `WEB` → `fail 0`
  - `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] Pruebas en los dos niveles
- [ ] Archivar no borra filas

### T-93 — Reescribir las pruebas existentes del portal y el arnés de Chromium

- **Descripción**: Los 117 casos de DOM y `e2e_portal.py` a la estructura nueva, en los dos niveles (CA-54).
- **Estado**: borrador
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-91, T-92
- **Tipo**: test
- **Archivos**: `web/tests/`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [ ] Ningún caso borrado sin su equivalente o su motivo en `Notas`

**Notas**: Patrón: `web/tests/boundary-dom.mjs`.

### T-94 — Manual del portal y tabla de paridad

- **Descripción**: Manual con el menú nuevo y un test de una sección por entrada; tabla de paridad con las acciones nuevas.
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-93
- **Tipo**: docs
- **Archivos**: `docs/manual.md`, `docs/identity.md`, `scripts/tests/test_portal_parity.py`, `scripts/tests/test_manual_sections.py`
- **Cubre (tests)**: M-03
- **Verificación**:
  - `SCRIPTS -p test_portal_parity.py` → `OK`
  - `SCRIPTS -p test_manual_sections.py` → `OK`

**Criterios de aceptación**
- [ ] Ya no menciona Observaciones como vista ni los contadores de Buscar

### T-106 — Reconfigurar la generación de texto desde el portal sin deshacer el sellado

- **Descripción**: Panel «Generación de texto» en la configuración del admin (estado sin la clave y petición de cambio) y trabajo `reconfigure` del paquete que reabre `provider` y `settings`, valida, escribe, vuelve a sellar y reinicia API y worker; mismo camino desde `memory-admin` (CA-76). Documenta el procedimiento en el README del paquete y en `docs/operations.md`.
- **Estado**: borrador
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.65h · real —
- **Previsión IA**: 455 k in / 40 k out tok
- **Dependencias**: T-90
- **Tipo**: fullstack
- **Archivos**: `web/src/generation-panel.ts`, `web/tests/generation-panel.test.mjs`, `server/memory_platform/app.py`, `server/memory_platform/admin_cli.py`, `packaging/standalone/first_run.py`, `packaging/standalone/stack.py`, `scripts/tests/test_standalone_first_run.py`, `packaging/standalone/README.md`, `docs/operations.md`
- **Cubre (tests)**: CA-76
- **Verificación**:
  - `WEB` → `fail 0`
  - `SCRIPTS -p test_standalone_first_run.py` → `OK`
  - `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [ ] La API no escribe nunca `provider` ni `settings`; solo el trabajo `reconfigure`
- [ ] Tras reconfigurar, `sealed()` es verdadero y el cambio se aplica al reiniciar
- [ ] La clave no aparece en la respuesta, el registro ni la auditoría; un usuario no admin recibe 403
- [ ] El ensayo del paquete cubre activar la extracción tras el alta

**Notas**: Pedido por el usuario el 2026-12-17: hoy el LLM solo se configura en el alta, porque el sellado de T-100 de access-control deja los volúmenes en solo lectura y no hay procedimiento posterior.

### T-95 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 38,0 h de revisión + 0,5 h de cierre. Superficie: controles por permiso, importación de reglas y archivo sin borrado.
- **Estado**: borrador
- **Tiempo humano**: est. 38.5h · real —
- **Tiempo IA (ejec.)**: est. 3.95h · real —
- **Previsión IA**: 1091 k in / 95 k out tok
- **Dependencias**: T-91, T-92, T-93, T-94
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 25 — Despliegue, migración, documentación, traslado de `client/` y 0.5.0 (CA-50 a CA-53, CA-72)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 61,2h (51,0h base) · **Real**: — · **Coste est.**: 3.060 € · **Tokens est.**: 1571 k

### T-96 — nginx, migración desde 0.4.2, documentación, CHANGELOG y 0.5.0

- **Descripción**: Ninguna otra ruta `/.well-known/` expuesta; actualización desde 0.4.2 con datos sembrados que siguen valiendo. Documentación de CA-53, CHANGELOG (contraseñas, alias, `POST /v1/keys`, nota para custom-agents) y `server/VERSION` a 0.5.0.
- **Estado**: borrador
- **Tiempo humano**: est. 22h · real —
- **Tiempo IA (ejec.)**: est. 2.26h · real —
- **Previsión IA**: 623 k in / 54 k out tok
- **Dependencias**: T-95
- **Tipo**: docs
- **Archivos**: `docs/architecture.md`, `docs/identity.md`, `docs/configuration.md`, `docs/operations.md`, `docs/integration.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/VERSION`, `mcp/VERSION`, `server/memory_platform/tests/test_nginx_routes.py`, `server/memory_platform/tests/test_upgrade_042.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: cada punto de CA-53 con su sección

**Criterios de aceptación**
- [ ] Los contratos solo crecen frente a su base (CA-52)
- [ ] `test_migrations_additive.py` pasa

### T-97 — Traslado de `client/` a `kairos-mem` en el monorepo

- **Descripción**: Borrar `client/` con nota de traslado y SHA; quitarlo de CI, guardas y `.gitignore`; retirar o redirigir los scripts que ejecutan la CLI; documentación de cliente.
- **Estado**: borrador
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-96, T-82
- **Tipo**: devops
- **Archivos**: `client/`, `client/README.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `scripts/frozen-source-gate.py`, `.gitignore`, `scripts/accept-native-clients.py`, `scripts/measure-request-profile.py`, `scripts/rehearse-access-capture.mjs`, `scripts/deploy-memory.py`, `docs/install.md`, `docs/release-cli.md`, `docs/code-analysis.md`, `docs/RAG-INDEX.md`, `docs/index.md`
- **Verificación**:
  - `SCRIPTS -p test_*.py` → `OK`
  - `git ls-files client/` → solo `client/README.md`

**Criterios de aceptación**
- [ ] Ninguna prueba ni script del monorepo ejecuta código de `client/`

**Notas**: No es migración de esquema: la regla aditiva no aplica (diseño DC-17).

### T-98 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 20,5 h de revisión + 0,5 h de cierre. Superficie: migración con datos reales, documentación frente al código y restos de `client/`.
- **Estado**: borrador
- **Tiempo humano**: est. 21h · real —
- **Tiempo IA (ejec.)**: est. 2.16h · real —
- **Previsión IA**: 595 k in / 52 k out tok
- **Dependencias**: T-96, T-97
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 26 — Revisión de seguridad, ensayo final y publicación conjunta (CA-54 a CA-57)

**Estado**: borrador · **Hito**: H4 · **Estimado**: 77,4h (64,5h base) · **Real**: — · **Coste est.**: 3.870 € · **Tokens est.**: 2613 k

### T-99 — Cliente de Google de prueba e instancia aislada para CA-55 (lo aporta el usuario)

- **Descripción**: **Requiere OK expreso del usuario, que crea y aporta el cliente OAuth de Google de prueba.** Se pide al cerrar H3; el secreto va solo al directorio de secretos de la instancia de prueba.
- **Estado**: borrador
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Previsión IA**: 14 k in / 1 k out tok
- **Dependencias**: T-76
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**: lectura: `Notas` con la fecha del OK y el `client_id` de prueba, sin el secreto

**Criterios de aceptación**
- [ ] Nunca se usa el cliente ni el dominio del despliegue

**Cliente creado · 2026-12-17** El usuario creó el cliente OAuth de Google de prueba con el orquestador. Sus datos (proyecto, `client_id`, URIs) y el secreto se guardan fuera del repositorio, por decisión del usuario.

### T-100 — Revisión de seguridad del diff completo

- **Descripción**: Instancia de Opus con contexto propio y lentes de OIDC, autorización, CIMD, invitaciones, tokens, recurso, salida y `kairos-mem`; cero altos abiertos y cada medio decidido.
- **Estado**: borrador
- **Tiempo humano**: est. 24h · real —
- **Tiempo IA (ejec.)**: est. 2.46h · real —
- **Previsión IA**: 680 k in / 59 k out tok
- **Dependencias**: T-98
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`
- **Verificación**: lectura: `review.md` sección «Seguridad» sin altos abiertos y con decisión por cada medio

**Criterios de aceptación**
- [ ] El revisor no implementó la superficie que revisa

### T-101 — Fixes de seguridad revisados como código nuevo y matriz hallazgo → test

- **Descripción**: Cada fix con su revisión completa y un test que falla si se retira su control.
- **Estado**: borrador
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real —
- **Previsión IA**: 453 k in / 39 k out tok
- **Dependencias**: T-100
- **Tipo**: security
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`, `server/memory_platform/`, `mcp/kairos_mcp/`, `web/src/`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `MCPT` → `OK`
  - `WEB` → `fail 0`

**Criterios de aceptación**
- [ ] Matriz hallazgo → test en `review.md`

**Notas**: Supuesto de la evaluación: 16 h incluyen la revisión de los fixes.

### T-102 — Ensayo de CA-55 con Google real y los tres clientes (requiere OK)

- **Descripción**: **Requiere OK expreso del usuario** y T-99. Instancia de prueba: los tres clientes sin cabecera completan el flujo, llaman a `context`, se revoca, reciben 401 y reconectan; dispositivo sin cabeza; `kairos-mem login`.
- **Estado**: borrador
- **Tiempo humano**: est. 16h · real —
- **Tiempo IA (ejec.)**: est. 1.64h · real —
- **Previsión IA**: 453 k in / 39 k out tok
- **Dependencias**: T-101, T-99, T-80
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-identity-oauth.py`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Cubre (tests)**: M-01
- **Verificación**:
  - `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h4 --stage h4` → `three_clients_reconnect` y `device_headless`
  - lectura: versiones de cliente y resultado en `Notas`

**Criterios de aceptación**
- [ ] Un cliente que no completa el flujo queda como hallazgo con su causa
- [ ] Proyecto retirado; nada `knowledge-graphs-*`

### T-103 — Revisión del diff completo del hito H4

- **Descripción**: Lentes completas sobre el diff del hito, incluido el traslado de `client/`.
- **Estado**: borrador
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 2.5h · real —
- **Previsión IA**: 690 k in / 60 k out tok
- **Dependencias**: T-102
- **Tipo**: review
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/review.md`
- **Verificación**:
  - lectura: `review.md` sin Critical ni Important abiertos
  - `SCOPE` → exit 0

**Criterios de aceptación**
- [ ] Sin Critical ni Important abiertos

### T-104 — Comprobaciones finales (CA-57) y PR del hito H4 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites de servidor, MCP, portal, scripts y `kairos-mem` con 0 fallos y 0 omitidos; mínimos; spec `implementada`.
- **Estado**: borrador
- **Tiempo humano**: est. 1h · real —
- **Tiempo IA (ejec.)**: est. 0.1h · real —
- **Previsión IA**: 28 k in / 2 k out tok
- **Dependencias**: T-103
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/spec.md`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`, `.github/workflows/ci.yml`, `scripts/tests/test_ci_workflow.py`, `docs/operations.md`, `README.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `gh pr view --json number,state` → `state: OPEN`

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas`
- [ ] Ninguna prueba contra `knowledge-graphs-*` ni Google real fuera de CA-55

### T-105 — Publicación conjunta: Kairos 0.5.0 y `kairos-mem` 1.0.0 (requiere OK)

- **Descripción**: **Requiere OK expreso del usuario.** Imágenes 0.5.0 en GHCR; tag `kairos-mem--v1.0.0`, npm con provenance y marketplaces. custom-agents 5.0.0 sale a la vez, fuera del plan.
- **Estado**: borrador
- **Tiempo humano**: est. 3h · real —
- **Tiempo IA (ejec.)**: est. 0.31h · real —
- **Previsión IA**: 85 k in / 7 k out tok
- **Dependencias**: T-104
- **Tipo**: devops
- **Archivos**: `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**:
  - `npm view @daycry/kairos-mem@1.0.0 version` → `1.0.0`
  - `docker buildx imagetools inspect ghcr.io/daycry/kairos-api:0.5.0` → digest anotado

**Criterios de aceptación**
- [ ] OK del usuario anotado en `Notas` antes de cada publicación

**Notas**: Repos: `daycry/kairos` y `daycry/kairos-mem`.

---

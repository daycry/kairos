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
| Fase 6 — Cierre del hito H1: MCP correcto y proyectos propios | 3 | 3 | 100.0% | 0 / 12.3h | 0 / 3.8h | 0 / 0.9h | 0 / 942 k |
| Fase 7 — K8-a en el monorepo: contratos para un repositorio externo (CA-74, DC-17) | 3 | 3 | 100.0% | 0 / 58.2h | 0 / 6.0h | 0 / 1.5h | 0 / 1494 k |
| Fase 8 — K8-a en `kairos-mem`: importación con historia y contratos vendorizados (F1) | 3 | 3 | 100.0% | 0 / 31.2h | 0 / 3.2h | 0 / 0.8h | 0 / 801 k |
| Fase 9 — K8-a en `kairos-mem`: rediseño 1.0 sin `login` (F2; CA-72, CA-73, CA-75) | 6 | 6 | 100.0% | 0 / 247.2h | 0 / 30.0h | 0 / 7.6h | 0 / 7505 k |
| Fase 10 — Salida controlada y configuración de Google (CA-21, CA-49, DC-08) | 3 | 3 | 100.0% | 0 / 70.2h | 0 / 7.2h | 0 / 1.8h | 0 / 1802 k |
| Fase 11 — Login con Google (CA-16 a CA-18, DC-01, DC-02) | 5 | 5 | 100.0% | 0 / 125.4h | 0 / 12.9h | 0 / 3.2h | 0 / 3219 k |
| Fase 12 — Sin contraseñas y «Mi cuenta» (CA-19, CA-20) | 3 | 3 | 100.0% | 0 / 43.8h | 0 / 4.5h | 0 / 1.1h | 0 / 1124 k |
| Fase 13 — Invitaciones, vínculos y recuperación por CLI (CA-22 a CA-27, DC-03) | 6 | 6 | 100.0% | 0 / 139.8h | 0 / 14.4h | 0 / 3.6h | 0 / 3663 k |
| Fase 14 — Cierre del hito H2: identidad con Google | 3 | 3 | 100.0% | 0 / 15.6h | 0 / 4.1h | 0 / 1.0h | 0 / 1027 k |
| Fase 15 — Prototipo de clientes, metadatos, 401 y recurso (CA-28, CA-29, CA-35, CA-36) | 5 | 5 | 100.0% | 0 / 84.6h | 0 / 11.8h | 0 / 2.9h | 0 / 2948 k |
| Fase 16 — Clientes OAuth: propios, DCR y CIMD (CA-30, CA-31, DC-06, DC-15) | 3 | 3 | 100.0% | 0 / 79.8h | 0 / 8.2h | 0 / 2.0h | 0 / 2048 k |
| Fase 17 — Autorización, consentimiento, emisión y revocación (CA-32 a CA-34, CA-37 a CA-39) | 6 | 6 | 100.0% | 0 / 190.7h | 0 / 19.6h | 0 / 4.9h | 0 / 4894 k |
| Fase 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (CA-40 a CA-46, CA-48) | 5 | 5 | 100.0% | 0 / 142.8h | 0 / 14.7h | 0 / 3.7h | 0 / 3665 k |
| Fase 19 — Cierre del hito H3: OAuth para clientes | 3 | 4 | 75.0% | 0 / 17.7h | 0 / 4.3h | 0 / 1.1h | 0 / 1081 k |
| Fase 20 — K8-b en `kairos-mem`: `login`, integración y distribución (F3; CA-47, CA-72, CA-74, CA-75) | 3 | 7 | 42.9% | 0 / 168.0h | 0 / 21.0h | 0 / 5.2h | 0 / 5242 k |
| Fase 21 — API aditiva del portal: A1 a A6 y A9 (CA-62 a CA-65, CA-67) | 3 | 3 | 100.0% | 0 / 93.0h | 0 / 9.5h | 0 / 2.4h | 0 / 2387 k |
| Fase 22 — Mapa con relaciones y estado de proyección (CA-69 a CA-71, DC-12) | 2 | 2 | 100.0% | 0 / 54.6h | 0 / 5.6h | 0 / 1.4h | 0 / 1401 k |
| Fase 23 — Portal orientado a tareas: armazón, Inicio, Memoria y Diagnóstico (CA-58 a CA-61, DC-11) | 0 | 3 | 0% | 0 / 87.0h | 0 / 8.9h | 0 / 2.2h | 0 / 2233 k |
| Fase 24 — Proyecto, mejoras P3, pruebas del portal y manual (CA-05, CA-08, CA-66, CA-68, CA-76) | 0 | 6 | 0% | 0 / 156.6h | 0 / 15.8h | 0 / 3.9h | 0 / 4022 k |
| Fase 25 — Despliegue, migración, documentación, traslado de `client/` y 0.5.0 (CA-50 a CA-53, CA-72) | 0 | 3 | 0% | 0 / 61.2h | 0 / 6.3h | 0 / 1.6h | 0 / 1571 k |
| Fase 26 — Revisión de seguridad, ensayo final y publicación conjunta (CA-54 a CA-57) | 0 | 7 | 0% | 0 / 77.4h | 0 / 10.5h | 0 / 2.6h | 0 / 2613 k |
| **TOTAL** | **85** | **109** | **78.0%** | **0 / 2321.3h** | **0 / 266.7h** | **0 / 66.7h** | **0 / 66854 k** |

> **Imputación externa opcional.** El adaptador elegido recibe las mediciones disponibles y aplica su contrato de jornada, supervisión e idempotencia. No inventes tiempo real ni recalcules horas fuera de su dueño; sin integración los datos permanecen locales.

---

## Fase 1 — Puerta de entrada y mediciones de H1 (CA-07, CA-67, CA-48 borrador)

**Estado**: completado · **Hito**: H1 · **Estimado**: 21,0h (17,5h base) · **Real**: — · **Coste est.**: 1.050 € · **Tokens est.**: 2362 k

### T-01 — Puerta de entrada: access-control cerrada y rama al día

- **Descripción**: Comprobar que access-control está cerrada y que la rama parte de `main` con ella. Sin eso, H1 no toca `store_auth.py`, `store_access.py` ni `auth.py` (diseño §6).
- **Estado**: completado
- **Cerrada**: 2026-12-17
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
- **Cerrada**: 2026-12-17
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-02, 2026-12-23).

### T-03 — Medición previa de la abstención por defecto en el MCP

- **Descripción**: Banco de recuperación con y sin abstención por defecto en `search` y `context`, más la consulta del informe. Decide si se activa.
- **Estado**: completado
- **Cerrada**: 2026-12-17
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
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-07, 2026-12-23).

### T-08 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 30,0 h de revisión + 0,5 h de cierre. Superficie: regla de contrato (que no deje pasar daños que hoy detecta) y equivalencia de las dos procedencias del MCP.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-09, 2026-12-23).

### T-10 — Extracción visible, reproceso y `confidence`

- **Descripción**: `capture-policy` gana `extraction`; `POST …/extraction/reprocess` devuelve a `pending` los trabajos `extraction_disabled` con un `UPDATE` (409 si está apagada); `confidence` opcional en `search` y `context` con la decisión de T-03. DC-16.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-10, 2026-12-23).

### T-11 — `/v1/auth/me` con `project_ids` y `scopes` en `key`, y Cloudflare

- **Descripción**: `key` gana `project_ids` y `scopes`. Guía de Cloudflare; sonda y `memory-admin` llaman «bloqueado por el proxy» a un 403 con `cf-ray` y error 1xxx (DC-07).
- **Estado**: completado
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-11, 2026-12-23).

### T-107 — Descartar `<private>…</private>` en el servidor (CA-77)

- **Descripción**: Filtro común en la ingesta (`remember`, `observation_add`, `observation_record_event` y eventos de captura) que quita los bloques `<private>` y, sin cierre, hasta el final del texto, antes de la redacción, del guardado y del índice. Casos nuevos en `docs/contracts/redaction-cases.json`, compartidos con `kairos-mem`.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-107, 2026-12-23).

### T-12 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 35,0 h de revisión + 0,5 h de cierre. Superficie: contrato visible para clientes (`structuredContent`, `/v1/auth/me`) y aislamiento del reproceso por proyecto.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-13, 2026-12-23).

### T-14 — Propietario, cuota, transferencia y asignación

- **Descripción**: `POST /v1/projects` con cualquier sesión y cuota bajo candado; el creador es propietario con los cinco permisos; `PUT …/owner` transfiere y da `admin` al nuevo. Los proyectos de 0.4.2 quedan sin propietario. DC-04.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-14, 2026-12-23).

### T-15 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 21,0 h de revisión + 0,5 h de cierre. Superficie: esquema (solo añade) y escritores nuevos de permisos dentro de `store_access.py`.
- **Estado**: completado
- **Cerrada**: 2026-12-18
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
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-16, 2026-12-23).

### T-17 — `capabilities`: acciones nuevas, `projects.<id>` y `project_quota`

- **Descripción**: Acciones nuevas, `projects.<id>.permissions` de la credencial (vía `_require`), `share` y `owner` con sesión, `project_quota`; `account.password` deja de publicarse. Salda G5 de access-control. DC-04.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-17, 2026-12-23).

### T-18 — Caché de permisos, recorrido del resolvedor y pruebas integrales de K1

- **Descripción**: Los escritores nuevos vacían la caché de `auth_scope.py`; `test_auth_cache.py` cubre los módulos nuevos; pruebas de extremo a extremo de K1.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-18, 2026-12-23).

### T-19 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 44,0 h de revisión + 0,5 h de cierre. Superficie: escalada de permisos al compartir, filtrado de usuarios y `capabilities` frente a lo que el servidor permite.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-19, 2026-12-23).

## Fase 6 — Cierre del hito H1: MCP correcto y proyectos propios

**Estado**: completado · **Hito**: H1 · **Estimado**: 12,3h (10,2h base) · **Real**: — · **Coste est.**: 615 € · **Tokens est.**: 942 k

### T-20 — Ensayo aislado de H1 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h1` de `scripts/rehearse-identity-oauth.py`: alias por `kairos-mcp`, `structuredContent`, `tools/list` con los tres clientes y compartir/quitar con efecto inmediato.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-20, 2026-12-23).

### T-21 — Revisión del diff completo del hito H1

- **Descripción**: Lentes completas sobre `git diff main...HEAD` del hito; cada fix se revisa como código nuevo.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-21, 2026-12-23).

### T-22 — Comprobaciones de cierre, CHANGELOG y PR del hito H1 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos regenerados, `CHANGELOG*.md` del hito, notas archivadas y PR sin merge.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] OK del usuario anotado en `Notas` — el usuario aprobó abrir la PR y después publicarla («Publicar ya»); PR 15 fusionada el 2026-12-21 en `a74eb54`
- [x] Nada publicado; CI en verde o equivalente local anotado

**Notas · 2026-12-21** En `a6be2f1`, suite con PostgreSQL 2517/0/0 y MCP OK. Contratos regenerados con `python scripts/export-contracts.py` sin cambios en `docs/contracts/` ni `mcp/contract/` tras normalizar nueve valores de `minimum` de `0.0` a `0` en Windows. H1 recogido en las secciones sin publicar de ambos CHANGELOG. PR pendiente del OK del usuario.

---

## Fase 7 — K8-a en el monorepo: contratos para un repositorio externo (CA-74, DC-17)

**Estado**: completado · **Hito**: K8-a · **Estimado**: 58,2h (48,5h base) · **Real**: — · **Coste est.**: 2.910 € · **Tokens est.**: 1494 k

### T-23 — Contratos para un repo externo: `mcp-write-tools.json`, `server/VERSION` y eventos «golden»

- **Descripción**: `mcp-write-tools.json` pasa a `docs/contracts/`. `server/VERSION` es el único origen (despliegue, imágenes, `test_versions.py`); `mcp/VERSION` queda como copia comprobada. Eventos de captura de referencia en `docs/contracts/fixtures/` con commit y hash; el servidor los reproduce sin Node y su imagen deja de copiar `client/`.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-23, 2026-12-23).

### T-24 — `kairos-it.py`, credencial de servicio y su trabajo de release

- **Descripción**: Prueba de contrato trasladada desde custom-agents (`--base-url`, `--credential-file`, `--project`; «OK N comprobaciones»), credencial `kind=service` mínima y de vida corta, y trabajo de release contra la pila por digest con `--embed-stub`.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-24, 2026-12-23).

### T-25 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 17,0 h de revisión + 0,5 h de cierre. Superficie: superficie de la credencial de servicio y que el servidor ya no dependa de `client/`.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Estado**: completado · **Hito**: K8-a · **Estimado**: 31,2h (26,0h base) · **Real**: — · **Coste est.**: 1.560 € · **Tokens est.**: 801 k

### T-26 — Importar `client/` con su historia (`git filter-repo`)

- **Descripción**: `git filter-repo` de `client/` y `packages/kairos-cli/` en una copia desechable (`plan-extraccion.md` §3); merge con el SHA de origen; `* -text`; paquete `@daycry/kairos-mem`.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-26, 2026-12-23).

### T-27 — Contratos vendorizados y CI básica de `kairos-mem`

- **Descripción**: Contratos de `plan-extraccion.md` §2.3 desde el cierre de H1 con sha256 por fichero; las pruebas leen la copia vendorizada. Acciones fijadas por SHA; matriz de tres SO × Node 20.12 y 22. Tag local `kairos-mem--v1.0.0-alpha.1`, sin npm.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] Completar el inventario con OpenAPI, `privacy-budget-cases.json`, el contrato OAuth y el digest de imagen de la pila de T-24. — el digest está en `vendor/kairos/kairos-it.json` (`daycry/kairos-mem@821e490`). Los otros tres quedan fuera del alcance, por decisión de coordinación del 2026-12-24: ninguna prueba de `kairos-mem` los lee.
- [x] Crear el tag local `kairos-mem--v1.0.0-alpha.1` cuando el usuario lo autorice. — sustituido: nunca se creó y la primera etiqueta es `kairos-mem--v1.0.0`, publicada con el OK del usuario.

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
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-28, 2026-12-23).

## Fase 9 — K8-a en `kairos-mem`: rediseño 1.0 sin `login` (F2; CA-72, CA-73, CA-75)

**Estado**: completado · **Hito**: K8-a · **Estimado**: 247,2h (206,0h base) · **Real**: — · **Coste est.**: 12.360 € · **Tokens est.**: 7505 k

> **Reparto de la memoria (2026-12-17, CA-74 y CA-78 a CA-81).** El alcance de K8 crece: `kairos-mem` 1.0 es local primero (almacén, journal, captura, reinyección, búsqueda, depuración y curación de memoria, importación del journal de custom-agents) y sincroniza con Kairos tras el login. Reestimado con el plan de `kairos-mem` (`plan-extraccion.md` §8, commit c657f24): fase 9 = bloque L local primero (L1 almacén 12 h, L2 port del journal 34, L3 filtros 10, L4 depurar e importación 10, L5 contexto 8, L6 búsqueda 10, L7 curación 18, L8 contrato de memoria 10, L9 `<private>` 3, revisión 25) + F2 (66 h); fase 20 = 92 h previstas + S1 sincronización 16, S2 búsqueda `scope all` 8, S3 curación del portal 10, S4 aceptación con segunda máquina 4, revisión 10. El bloque L no depende de H1 ni de H3 y puede empezar ya.

### T-29 — Retirar lo que no entra en 1.0 y almacén de tokens por `resource`

- **Descripción**: Fuera de 1.0 (§2.4): puente stdio, `--key-file`, instalador por proyecto y `code_*` (U-1). Almacén `~/.kairos/tokens/` con `0600` o ACL, aviso de carpeta sincronizada y `KAIROS_MEM_TOKEN` solo para CI (§5.3).
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-29, 2026-12-23).

### T-30 — CLI de contrato v1: `version`, `status`, `call`, `token` y errores tipados

- **Descripción**: §5.2 y CA-73 de `daycry/kairos-mem@b140fcb`: `status --json --root`, salidas 0, 2 a 8 y 64, errores por stdout, esquemas en `contracts/cli/v1/` y trabajo `contract-cli`. `token` da `not_logged_in` hasta K8-b.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-30, 2026-12-23).

### T-31 — `kairos-mem setup`, estado privado y enlace del proyecto

- **Descripción**: MCP `<url>/mcp` sin cabecera en los tres clientes y hooks sin plugin, con la fusión segura de 0.4.x; outbox por `resource` y proyecto en el directorio de estado; `.kairos/project.json` sin secretos.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-31, 2026-12-23).

### T-32 — Manifiestos de plugin, marketplaces, hooks, `doctor` y skills

- **Descripción**: Manifiestos de Claude Code, Codex y OpenCode con marketplaces propios, hooks del plugin y trabajo `plugin-manifests` (versiones iguales). `doctor` avisa a 14 días, dice «token caducado: ejecuta `kairos-mem login`» y detecta Cloudflare; skills `kairos-memory` y `kairos-setup`.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-32, 2026-12-23).

### T-33 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 43,5 h de revisión + 0,5 h de cierre. Superficie: almacén de tokens, CLI de contrato frente a sus esquemas y fuga del token en mensajes.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-33, 2026-12-23).

### T-34 — Revisión del diff de K8-a y PR en `kairos-mem` (requiere OK)

- **Descripción**: Lentes completas sobre K8-a frente a CA-72, CA-73, CA-75 y `plan-extraccion.md`. **El PR requiere OK expreso del usuario**; sin npm ni tag remoto.
- **Estado**: completado
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-34, 2026-12-23).

## Fase 10 — Salida controlada y configuración de Google (CA-21, CA-49, DC-08)

**Estado**: completado · **Hito**: H2 · **Estimado**: 70,2h (58,5h base) · **Real**: — · **Coste est.**: 3.510 € · **Tokens est.**: 1802 k

### T-35 — `memory-egress`, `egress.client()` y guarda de Compose

- **Descripción**: `egress_proxy.py` y servicio `memory-egress` (solo 443 a hosts exactos, sin direcciones no globales, plazos) con red `oidc-egress`; `egress.client()` única fábrica y prueba estática de clientes HTTP; guarda sobre `docker compose config`. DC-08.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Pruebas de lista, puerto, dirección privada, loopback y plazos — `test_egress_proxy.py`: `test_exact_authority_only_and_safe_log`, `test_any_non_global_answer_denies_the_entire_set`, `test_slow_connect` y `test_idle_and_absolute_deadlines_close_tunnel`
- [x] Ningún servicio real se recrea; suma un intento de revisión por fix en `docker-compose.yml` — probado solo con fixtures aislados; las correcciones `7209ad0`, `600e746` y `ad91666` se revisaron en la T-37
- [x] Un cliente HTTP nuevo fuera de la lista deja la prueba en rojo — `test_egress_static.py`: `test_new_client_is_red` y `test_indirect_egress_is_red`

**Notas**: 6 h base sobre la evaluación (proxy propio, DC-08). Patrón: `scripts/tests/test_compose_security.py`.

### T-36 — Configuración: URL pública, cliente de Google y secreto en fichero

- **Descripción**: Variables de DC-15 y DC-06 en `config.py`; sin URL o cliente, `oidc_not_configured`; el secreto de Google va al directorio de secretos y nunca a logs ni a `docker compose config`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-35
- **Tipo**: devops
- **Archivos**: `server/memory_platform/config.py`, `scripts/deploy-memory.py`, `docker-compose.yml`, `docs/configuration.md`, `server/memory_platform/tests/test_deploy_secret_dir.py`, `server/memory_platform/tests/test_deploy.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Suma un intento de revisión por cada fix en `deploy-memory.py` — `7209ad0`, `ad91666` y `11e1f9b`, revisados en las fases 10 y 12

**Notas**: Revisión: 6 h de K6-a a 0,75 × y 8 h de K2 a 1,0 ×.

### T-37 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 26,0 h de revisión + 0,5 h de cierre. Superficie: SSRF por la salida, fuga del secreto y desviación de la guarda de red.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

**fix3 · 2026-12-22** Commit `ad91666`. En Linux, un despliegue sin secreto de Google fallaba si `secrets/` no era 0700. Ahora avisa y sigue; con el secreto presente, sigue siendo un error antes de tocar nada. En la imagen Linux, los cuatro módulos de despliegue pasan, con los dos casos sobre permisos reales.

---

## Fase 11 — Login con Google (CA-16 a CA-18, DC-01, DC-02)

**Estado**: completado · **Hito**: H2 · **Estimado**: 125,4h (104,5h base) · **Real**: — · **Coste est.**: 6.270 € · **Tokens est.**: 3219 k

### T-38 — Proveedor OIDC simulado con su JWKS

- **Descripción**: Descubrimiento, JWKS e `id_token` manipulables detrás del proxy simulado; reloj inyectado (DC-15).
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-39, 2026-12-23).

### T-40 — Flujo con Google: `google/start`, callback de un solo uso y sesión

- **Descripción**: DC-02: `google/start`, `oidc_states` ligado a la cookie `kairos_oidc`, callback de un solo uso que resuelve el caso en una transacción, 303 a `return_to` validado y botón en `/login`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-40, 2026-12-23).

### T-41 — Rechazos del callback, sujeto desconocido y fallos por IP

- **Descripción**: Un test por caso de CA-17 y DC-01; cada fallo cuenta en `login_attempts`; un sujeto desconocido no crea nada y recibe el mensaje de un deshabilitado.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-40
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/test_oidc_negative.py`, `server/memory_platform/limits.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Ningún caso abre sesión; cada control con su mutante — 46 mutantes en la imagen Linux, 0 vivos

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-41, 2026-12-23).

### T-42 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 52,0 h de revisión + 0,5 h de cierre. Superficie: validación criptográfica, login CSRF y fijación de sesión, y amplificación de JWKS.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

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

**Estado**: completado · **Hito**: H2 · **Estimado**: 43,8h (36,5h base) · **Real**: — · **Coste est.**: 2.190 € · **Tokens est.**: 1124 k

### T-43 — Retirada de contraseñas: 410 y `set-password` en error

- **Descripción**: Login y cambio de contraseña → 410 `password_auth_removed`; alta → 410 `use_invitation`; `set-password` en error; test que falla si algo nuevo lee `password_hash`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-43, 2026-12-23).

### T-44 — «Mi cuenta» sin contraseña e identidades vinculadas

- **Descripción**: `GET /v1/auth/identities`; «Mi cuenta» con sesiones e identidades y sin formulario de contraseña, en los dos niveles.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-44, 2026-12-23).

### T-45 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 18,0 h de revisión + 0,5 h de cierre. Superficie: rutas que aún verifiquen contraseñas y controles del portal frente a `capabilities`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

---

## Fase 13 — Invitaciones, vínculos y recuperación por CLI (CA-22 a CA-27, DC-03)

**Estado**: completado · **Hito**: H2 · **Estimado**: 139,8h (116,5h base) · **Real**: — · **Coste est.**: 6.990 € · **Tokens est.**: 3663 k

### T-46 — Invitaciones del admin global: crear, listar y revocar

- **Descripción**: `/v1/invitations` (crear, listar, revocar) según DC-03: `kinv_` con solo su hash, enlace con fragmento mostrado una vez, accesos por `_delegate`, sin correo.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-47, 2026-12-23).

### T-48 — `memory-admin`: `link-identity`, `set-admin`, `unlink-identity`, `list-identities`, `bootstrap --google-email`

- **Descripción**: `link-identity`, `set-admin`, `unlink-identity`, `list-identities` y `bootstrap --google-email` con los escritores de `store_access.py`; protegen al último admin y no imprimen secretos. Además `revoke-keys --username U`, que revoca todas las claves de un usuario y sustituye a `set-password --revoke-keys` (retirado en la T-43).
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-47
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/store_auth.py`, `scripts/deploy-memory.py`, `scripts/accept-native-clients.py`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_deploy_access_rollback.py`, `scripts/tests/test_rehearsal_three_components.py`, `server/memory_platform/store_identity.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_deploy.py`, `server/memory_platform/tests/test_deploy_isolation.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_password_removed.py`, `client/README.md`, `docs/operations.md`, `docs/server-install.md`, `docs/server-install-hestia.md`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Suma un intento de revisión por cada fix en `admin.py` — el fix `2a765a7` (`T-50 fix1`) se revisó al unirlo

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-48, 2026-12-23).

### T-49 — Guía de identidad probada de extremo a extremo

- **Descripción**: `docs/identity.md` actualizado y un test que lo sigue de `bootstrap` a la baja; tras la baja, sesión y tokens reciben 401.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- **Estado**: completado
- **Cerrada**: 2026-12-23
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-109, 2026-12-23).

### T-50 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 52,0 h de revisión + 0,5 h de cierre. Superficie: carreras en la aceptación, recuperación sin dejar fuera al último admin y secretos en la salida de la CLI.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

---

## Fase 14 — Cierre del hito H2: identidad con Google

**Estado**: completado · **Hito**: H2 · **Estimado**: 15,6h (13,0h base) · **Real**: — · **Coste est.**: 780 € · **Tokens est.**: 1027 k

### T-51 — Ensayo aislado de H2 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h2` con Google simulado detrás de `memory-egress`: login, invitación, vínculo por CLI, sin contraseñas y salida limitada a la lista.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 7h · real —
- **Tiempo IA (ejec.)**: est. 0.72h · real —
- **Previsión IA**: 198 k in / 17 k out tok
- **Dependencias**: T-50, T-109
- **Tipo**: devops
- **Archivos**: `scripts/rehearse-identity-oauth.py`, `scripts/tests/test_rehearse_identity_oauth.py`, `server/memory_platform/tests/google_server.py`, `server/memory_platform/tests/test_oidc_stub.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/tests/test_oidc_flow.py`, `docs/operations-backup.md`, `docs/operations-backup.es.md`
- **Verificación**:
  - `SCRIPTS -p test_rehearse_identity_oauth.py` → `OK`
  - `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h2 --embed-stub --stage h2` → `google_login`, `invitation_accepted`, `cli_recovery`, `no_passwords` y `egress_allowlist`

**Criterios de aceptación**
- [x] OK del usuario anotado en `Notas`
- [x] Proyecto retirado; nada `knowledge-graphs-*`

- RED: `test_the_other_name_of_this_machine_is_told_the_public_address` falló con 403 donde se espera 409 · 2026-12-23
- **Changelog**: Si abres Kairos con `localhost` y su dirección pública usa `127.0.0.1` (o al revés), el botón de Google te lleva a la dirección pública en vez de dar un error.

**Notas**: Incluye 3 h de revisión a 0,75 ×.

- OK del usuario (2026-12-22): implementar, probar en Docker local y publicar de forma autónoma.
- Ensayo real (2026-12-23): `google_login: true`, `invitation_accepted: true`, `cli_recovery: true`, `no_passwords: true`, `egress_allowlist: true`; `cleanup: complete`. Google simulado detrás del `memory-egress` real, sin cambiar producción: red interna del ensayo con una subred que Python considera global, los tres nombres de Google como alias y una CA de un solo uso.
- Defecto encontrado y arreglado (`269c7f1`): en el paquete rápido, `localhost` con la URL pública en `127.0.0.1` respondía 403.
- Salida: `test_rehearse_identity_oauth` 12 pruebas `OK`; `test_oidc_flow` 27 `OK`; `test_oidc_stub` 3 `OK`; `test_docs_bilingual` 8 `OK`.
- Comprobaciones manuales, todas probadas: alta nueva en navegador, 0.5.0 real a 0.6.0 y vuelta, copia y recuperación del paquete rápido (sh y PowerShell), Mapa, lista corta de herramientas, intercambio de IP y `localhost`.
- Alcance ampliado por el coordinador: `docs/operations-backup*` gana «Poner en servicio la base restaurada» y «Recuperar el paquete rápido», escritas a partir de lo ejecutado. No ejecutados al pie de la letra: los pasos 6 a 8 de «Restaurar desde la copia externa», que crean una red con `docker network`, fuera de lo permitido en este ensayo; el mismo `restore-check` sí se ejecutó dentro de Compose.
- Tiempo real sin medir (`usage-meter` no se arrancó en este worktree).

### T-52 — Revisión del diff completo del hito H2

- **Descripción**: Lentes completas sobre el diff del hito.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos — 0 y 0; los 9 Minor, corregidos; veredicto en `review.md`; CI verde en los seis trabajos en `ee3d29d` (2.677 pruebas del servidor)

### T-53 — Comprobaciones de cierre, CHANGELOG y PR del hito H2 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos, `CHANGELOG*.md` (contraseñas retiradas; sin publicar hasta 0.5.0) y PR.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] OK del usuario anotado en `Notas`
- [x] Nada desplegado; la publicación la pidió el usuario (ver `Notas`)

**Notas**:

- OK del usuario (2026-12-23): «ya he entrado, publica la 0.6.0», después de entrar con el Google real en un Kairos local. Sustituye el criterio «nada publicado».
- [PR 18](https://github.com/daycry/kairos/pull/18) fusionada en `main` (`f55b4f3`) y Kairos 0.6.0 publicada: ZIP, Compose e imágenes en GHCR, con descarga pública comprobada.
- `SUITE` en la CI de `9bd4857`: seis trabajos en verde, 2.677 pruebas del servidor.
- Después de publicar: actualización 0.5.0 → 0.6.0 con el Compose y las imágenes públicas, correcta (servicios sanos, clave anterior aceptada, contraseñas en 410).
- Límite: el cliente de Google solo se ha probado en `localhost`, no detrás de un dominio HTTPS.

---

## Fase 15 — Prototipo de clientes, metadatos, 401 y recurso (CA-28, CA-29, CA-35, CA-36)

**Estado**: completado · **Hito**: H3 · **Estimado**: 84,6h (70,5h base) · **Real**: — · **Coste est.**: 4.230 € · **Tokens est.**: 2948 k

### T-54 — Prototipo con Claude Code, Codex y OpenCode contra un servidor simulado

- **Descripción**: Cada cliente real recorre descubrimiento, registro, código con PKCE y `/mcp` contra un servidor simulado; anota versión, URL de CIMD (P-21) y si pide `openid-configuration`.
- **Estado**: completado
- **Tiempo humano**: est. 4h · real —
- **Tiempo IA (ejec.)**: est. 3h · real —
- **Previsión IA**: 828 k in / 72 k out tok
- **Dependencias**: T-53
- **Tipo**: measure
- **Archivos**: `scripts/prototype-oauth-clients.py`, `docs/roadmap/2026-12-16-identity-oauth/improvement-plan.md`
- **Verificación**: lectura: «Valores medidos» con una fila por cliente y su resultado

**Criterios de aceptación**
- [x] Si un cliente necesita `openid-configuration`, se añade como crecimiento aditivo en T-55 — ninguno la necesita: los tres completan el flujo con 404 en esa ruta, y T-55 no la añade

**Notas**: medido el 2026-12-23 con Claude Code 2.1.357, Codex CLI 0.180.0 y OpenCode 1.19.6 en un contenedor desechable; una fila por cliente y las consecuencias C1 a C8 en «Valores medidos» de `improvement-plan.md`. P-21: `https://claude.ai/oauth/claude-code-client-metadata` y `https://chatgpt.com/oauth/codex/client.json`; OpenCode solo usa DCR. **Contradicción con DC-06 por decidir antes de T-59 (C1)**: los tres registran `grant_types` con `refresh_token`, y rechazarlo los deja fuera. Sin comprobar: el 401 con una sesión ya abierta (se midió al conectar) y `codex mcp logout`, que falla sin llavero en el contenedor.

### T-55 — Metadatos RFC 9728 y RFC 8414 y rutas de nginx

- **Descripción**: Rutas `/.well-known/` de DC-06 derivadas de `MEMORY_PUBLIC_URL`, nunca de `Host`; ubicaciones exactas en nginx para ellas, `/oauth/` y las páginas `/app/*` (DC-07).
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/app.py`, `web/nginx.conf`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_nginx_routes.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Cualquier otra ruta de `/.well-known/` responde 404 — `test_any_other_path_is_a_404` (11 rutas en la API) y `test_t55_…` en `test_nginx_routes`; además, nginx real sin red con `web/nginx.conf` y con el del paquete rápido: las tres rutas llegan a la API y otras siete dan 404
- RED: `test_oauth_metadata`, `test_nginx_routes` y `test_nginx_portal` fallaron con 404 donde se espera 200 y sin las ubicaciones de nginx (10 fallos y 10 errores en 26 pruebas), y `test_standalone_package` con 4 errores · 2026-12-23
- RED: `test_any_other_path_is_a_404` falló con 307 donde se espera 404: con una barra final, Starlette redirige a una dirección hecha con `Host` · 2026-12-23
- **Changelog**: El servidor publica los metadatos con los que un cliente OAuth averigua dónde entrar, también para `/mcp`. Salen de `MEMORY_PUBLIC_URL`; sin ella responden 404.

**Notas**: Patrón: `server/memory_platform/tests/test_nginx_routes.py`. El documento del servidor de autorización ya anuncia los cinco endpoints del diseño, que aún no existen: `AnnouncedRoutesTests` los lista en `PENDING` con su tarea, exige que cada una quite el suyo y falla si `server/VERSION` deja de ser `0.6.0` con alguno pendiente. `client_id_metadata_document_supported` es `false` hasta T-60. Las rutas no están en el OpenAPI, como las de Google.

### T-56 — `WWW-Authenticate` en `memory-api` y `kairos-mcp`

- **Descripción**: Todo 401 de `/v1` y los dos de `kairos-mcp` llevan `resource_metadata` y, con token, `error="invalid_token"`; `KAIROS_PUBLIC_URL` obligatoria. Cuerpo sin cambios (G4).
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-54
- **Tipo**: backend
- **Archivos**: `server/memory_platform/errors.py`, `server/memory_platform/app.py`, `mcp/kairos_mcp/auth.py`, `mcp/kairos_mcp/config.py`, `docker-compose.yml`, `docs/contracts/memory-platform.openapi.json`, `mcp/tests/test_unauthorized.py`, `mcp/README.md`, `mcp/README.es.md`, `mcp/kairos_mcp/app.py`, `mcp/kairos_mcp/tools.py`, `mcp/kairos_mcp/translate.py`, `mcp/kairos_mcp/client.py`, `mcp/kairos_mcp/contract.py`, `mcp/contract/mcp-tool-permissions.json`, `mcp/tests/test_refusals.py`, `mcp/tests/test_review1.py`, `mcp/tests/test_tools_list.py`, `mcp/tests/test_tools_t42.py`, `server/memory_platform/tests/test_mcp_contract_copy.py`, `server/memory_platform/tests/test_chain_retry.py`, `server/memory_platform/tests/test_chain_smoke.py`, `server/memory_platform/tests/test_oauth_e2e.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `MCPT` → `OK`
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Sin `KAIROS_PUBLIC_URL`, `kairos-mcp` no arranca — `test_without_the_variable_it_does_not_start`: `main()` termina con un error que nombra la variable y no llega a servir; vacía sí arranca, para una instalación sin `MEMORY_PUBLIC_URL`
- RED: `test_every_401_of_v1_carries_the_header` falló en cada ruta con `None` donde se espera la cabecera (88 fallos y 3 errores en 70 pruebas), `test_unauthorized` con 12 fallos y 6 errores en 10 pruebas, y `test_standalone_package` con `KeyError: 'KAIROS_PUBLIC_URL'` · 2026-12-23
- **Changelog**: Cada 401 de `/v1` y de `/mcp/` dice dónde están los metadatos de OAuth y, si llegó un token, que no es válido. `kairos-mcp` necesita `KAIROS_PUBLIC_URL`, que los Compose de Kairos ponen a partir de `MEMORY_PUBLIC_URL`.

**Notas**: Patrón: `mcp/kairos_mcp/auth.py:60,93` y `server/memory_platform/errors.py:14-16`. Son tres los 401 de `RequireBearer`, no dos (sin credencial, comprobación previa y rechazo durante la llamada), y los tres llevan la cabecera. Si llegó un token se mira en la petición, dentro de `error()`, y no en `Unauthorized`: así vale para todo 401 de `/v1`. **Actualizar desde la 0.6.0**: el Compose usa `${MEMORY_PUBLIC_URL:-}` y el paquete rápido lee el ajuste guardado, o vacío si no existe, de modo que ninguna instalación se queda sin MCP; quien tenga un Compose propio debe añadir la variable (`docs/operations-upgrade.es.md`). OpenAPI regenerado en `python:3.13`: 25 respuestas 401 ganan la cabecera (G4). **fix1** (revisión de la fase 15): `/mcp` sin barra final respondía 307 a `http://<Host>/mcp/`, y detrás de HTTPS el cliente perdía `Authorization`. `kairos-mcp` atiende ahora `/mcp` y `/mcp/` con el mismo endpoint; el MCP interno, igual. nginx no redirige: `location /mcp` pasa la ruta tal cual, también en el paquete rápido, que usa ese mismo fichero. La API y `kairos-mcp` ya no redirigen por una barra final (`redirect_slashes` apagado), así que sobra la ruta comodín de `/.well-known` de T-55. Corregida la nota C4 del plan.
- RED (fix1): `WithoutTheSlashTests` falló con 307 y `Location: http://localhost:8791/mcp/` donde se espera 401 (6 fallos y 1 error en 13 pruebas), y `NoRedirectTests` con 307 y `Location: http://evil.example/…` donde se espera 404 (6 fallos en 2 pruebas) · 2026-12-23

T-56 fix2 (2026-12-24, M2 y M6 del laboratorio): tras un 403, `kairos-mcp` consulta `/v1/auth/me` y añade al mensaje del servidor qué permiso falta y qué hacer; no nombra proyectos, y un proyecto ajeno y uno inexistente dan el mismo texto. Una llamada rechazada en `kairos-mcp` (argumentos, UUID o herramienta desconocida, o sin forma de llamada) comprueba antes la credencial y da 401 si ya no vale; la que funciona no hace ninguna petición de más. Sin tocar la biblioteca MCP ni `kairos-mcp.json`. RED: `test_refusals`, 37 fallos y 5 errores en 13 pruebas; después, 2 fallos por la redacción de un permiso condicional. `test_chain_retry` y `test_chain_smoke` exigían el texto idéntico al del MCP interno: ahora exigen ese texto más lo que falta; tres pruebas de `mcp/tests` que contaban peticiones admiten la consulta de la credencial. 14 mutantes, detectados. Límite: el MCP interno, obsoleto, conserva su mensaje. Verificación local: suite de `mcp/` completa, 185 OK.

T-56 fix3 (2026-12-24, M2 y M3 de la revisión independiente de T-68): `is_tool_call` valida con `JSONRPCRequest` y `CallToolRequest`, los dos modelos de la biblioteca MCP, de modo que `_meta`, `task` o un sobre no válidos también comprueban la credencial. La consulta que solo sirve para decir más (llamada errónea, o tras un 403) tiene 3 s; sin respuesta, sale la contestación de antes. `initialize` y `tools/list` conservan el plazo completo. RED: 12 fallos en 8 pruebas (200, 202 o 400 en vez de 401, y 20 s con un socket que no contesta). Cinco mutantes, detectados. Límite: con la API más lenta de 3 s, una llamada errónea con la credencial terminada recibe su error y no el 401. Verificación local: `mcp/tests` completa, 189 OK; `test_oauth_e2e`, `test_chain_retry` y `test_chain_smoke`, 26 OK.

### T-57 — `kind`, `client_id` y `resource` en el resolvedor; token ligado al recurso

- **Descripción**: `authenticate_bearer` filtra por recurso; `store_access.issue_token` emite `oauth`/`ci` con hash; mismos límites, auditoría y revocación que una clave (DC-07, DC-10).
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-54
- **Tipo**: security
- **Archivos**: `server/memory_platform/auth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/limits.py`, `server/memory_platform/tests/test_revocation_matrix.py`, `server/memory_platform/tests/test_oauth_resource.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Un token de otro recurso no se distingue de uno inválido (401 `invalid_token`) — `test_a_token_of_another_resource_is_the_same_as_one_nobody_issued`: ocho recursos ajenos y uno vacío dan el mismo estado, cuerpo y cabecera que un token inventado en `/v1`, en el MCP interno y en `kairos-mcp`
- RED: con `issue_token` ya escrito y sin el filtro, `test_oauth_resource` falló con 200 donde se espera 401 en las tres puertas (15 fallos y 1 error en 17 pruebas) · 2026-12-23
- RED: `test_it_is_not_rotated` falló porque el resumen del portal ofrecía rotar un token `oauth`, que `rotate_key` rechaza · 2026-12-23
- **Changelog**: El servidor solo acepta tokens OAuth (`mpo_`) emitidos para su propia dirección, con los mismos límites, auditoría y revocación que una clave. Las claves `mp_` no cambian. `GET /v1/auth/me` dice el `kind` de la clave y su `client_name`.

**Notas**: Patrón: `server/memory_platform/auth.py:88-95` y `test_revocation_matrix.py`. Sin migración: el esquema 16 ya tenía las columnas. La matriz de revocación se repite entera con un token `oauth` (caducado, revocado, usuario deshabilitado, proyecto retirado y flujo abierto). Un `Auth` sin recursos rechaza todo token `oauth`. `issue_token` aún no tiene ruta: la usarán T-63 y T-69. Se adelanta de T-71 el 409 `reconnect_required` al rotar un `oauth`, porque la rotación daría una clave `mp_` sin recurso. **fix2** (revisión de la fase 15, CA-34): para `oauth` bastan los permisos del nivel en cada proyecto, sin `admin`; `ci` sigue con `_delegate`. **fix1** (CI de `896baa0`): los tipos del portal ganan `kind` y `client_name`, y `test_path_text` aparta el 404 de `/.well-known`. Una ruta nueva de la fase 16 tiene que entrar en las listas de `test_limits`, `test_capabilities`, `test_path_text` (si lleva parámetros) y `test_redaction_routes` (si escribe), y salir de `PENDING` en `test_oauth_metadata`.
- RED (fix2): `test_a_member_connects_an_agent_without_being_an_administrator` falló con `Forbidden`, con sesión y sin ella · 2026-12-23

### T-58 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 36,0 h de revisión + 0,5 h de cierre. Superficie: metadatos sin `Host`, 401 sin fugas y ligado al recurso; revisión a 1,2 ×.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — `review.md`, fase 15; CI de `6e6e22d`, 2.721 pruebas

---

## Fase 16 — Clientes OAuth: propios, DCR y CIMD (CA-30, CA-31, DC-06, DC-15)

**Estado**: completado · **Hito**: H3 · **Estimado**: 79,8h (66,5h base) · **Real**: — · **Coste est.**: 3.990 € · **Tokens est.**: 2048 k

### T-59 — Clientes propios, DCR y límites por IP

- **Descripción**: Constante `kairos-mem`; DCR solo de clientes públicos con loopback o hosts permitidos; `IpWindow` de DC-15; purga de los que no obtienen token.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-58
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_clients.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/oauth_routes.py`, `server/memory_platform/limits.py`, `server/memory_platform/admin.py`, `server/memory_platform/config.py`, `server/memory_platform/store.py`, `server/memory_platform/app.py`, `docker-compose.yml`, `server/memory_platform/tests/test_oauth_dcr.py`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_prune_tables.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/configuration.md`, `docs/identity.md`, `docs/operations-tuning.md`, `docs/operations-troubleshooting.md`, `docs/contracts/kairos-oauth-clients.md`, `docs/configuration.es.md`, `docs/identity.es.md`, `docs/operations-tuning.es.md`, `docs/operations-troubleshooting.es.md`, `docs/contracts/kairos-oauth-clients.es.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/memory_platform/tests/store_surface.json`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Errores del RFC 7591 y 429 con `Retry-After` — `test_a_redirect_uri_that_is_not_allowed` (51 direcciones y 7 listas), `test_a_client_that_is_not_public_or_asks_for_nothing_we_give` y `test_thirty_an_hour_for_each_ip`
- [x] Coincidencia de loopback según RFC 8252 (el puerto no cuenta) — `test_only_the_port_of_the_loopback_is_free`: puerto libre, y host, ruta y consulta idénticos
- RED: con `oauth_clients.py` escrito y sin ruta, límite ni purga, `test_oauth_dcr` falló con 404 donde se espera 201 o 400, y con `KeyError: 'register'` (11 fallos y 104 errores en 17 pruebas) · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: primera pasada de 16 módulos, 352 pruebas y 9 fallos, todos en `test_prune_tables` y `test_auth_cache` (expectativas de tablas, lista de transacciones y la consulta a `api_keys`); corregido, `test_oauth_dcr`, `test_prune_tables`, `EveryTransactionTests` y `ResolverBoundaryTests`: 76 OK. `scripts/tests`: paquete rápido, documentación bilingüe, seguridad de Compose y ejemplos del contrato, OK. `SUITE` completa: pendiente de la CI.
- **Changelog**: Una aplicación OAuth puede registrarse sola en `POST /oauth/register`, con límite por IP. Solo puede devolver el navegador al equipo del usuario o a los hosts que permitas. Registrarse no da ningún acceso.

**Notas**: T-59 fix1 (2026-12-23, Menores A-1, A-2, A-4 y A-5 de la revisión, y el recorrido de CSRF que falló en la CI de `b8e0a11`). RED: 31 fallos y 30 errores en 32 pruebas (`KeyError: 'retry-after'` y 201 donde se espera el rechazo; `/oauth/register` daba el sobre `/v1` en 413, 429 y 503). GREEN: `test_oauth_dcr`, `test_oauth_cimd`, `CsrfTests`, `test_redaction_routes` y `EveryTransactionTests`, 73 OK; nueve mutantes, todos detectados. Límite aceptado: quien ponga 10.000 registros desde muchas IP cierra el DCR a los clientes nuevos hasta que caduquen o un operador ejecute `prune-tables`; los que ya tienen `client_id`, CIMD y `kairos-mem` siguen. Patrón: `server/memory_platform/limits.py:142` (`RateLimiter`). La descripción nombraba también `custom-agents`; el diseño vigente (DC-06) y CA-48 lo excluyen, así que es un cliente desconocido. Decisiones: (1) sin `token_endpoint_auth_method` se rechaza, porque el RFC lo entiende como `client_secret_basic`; los tres clientes medidos envían `none`. (2) El cuerpo tiene que ser `application/json` y de 16 KB como máximo. (3) El host de loopback cuenta: `localhost` no vale por `127.0.0.1`. (4) Un host de `MEMORY_OAUTH_REDIRECT_HOSTS` solo vale en el puerto 443 y se vuelve a comprobar en cada uso. (5) Sin `MEMORY_PUBLIC_URL` o con `MEMORY_OAUTH_DCR=0`, la ruta responde 404. (6) Para `prune-tables`, «sin token» es `last_token_at` vacío, como en el diseño; además respeta un cliente con una concesión viva. No mira `api_keys`: la guarda del resolvedor de permisos no deja leerla desde `admin.py`. (7) El límite cuenta peticiones, también las rechazadas. El contrato de clientes decía 10 registros por hora; ahora dice 30, como la spec. **Para T-65**: un cliente registrado puede llamarse «Kairos Mem»; el consentimiento tiene que mostrar `Client.kind`. **Para T-63**: al emitir, poner `last_token_at` **en la misma transacción**: es lo único que salva a un cliente en uso de la limpieza de los 30 días.

T-59 fix2 (2026-12-23, I-3 de la revisión de T-67): como mucho 100 registros sin token por IP (agrupada con `ip_bucket`) y 10.000 en total. Al llegar a un tope, el alta borra el más antiguo de más de 24 h sin concesión viva, de esa IP o de todas; si no hay ninguno, 429 para la IP o 503 para el total, con `Retry-After: 3600`. `prune-tables` no hace sitio antes de los 30 días: corregido en el comentario y la documentación. Sin índice nuevo: 21 ms (p50) con la tabla llena, 9 ms vacía. RED: 503 en vez de 201 con el tope lleno; el registro 101 de una IP, admitido. Diez mutantes, detectados. Límite: unas 100 IP o redes /64 que registren sin parar pueden mantener lleno el cupo. En una IP compartida basta una persona: 100 registros en unas 3,3 h dejan sin registros nuevos a los demás de esa IP hasta 24 h. Verificación local de los módulos afectados; `SUITE` completa, en la CI.

### T-60 — CIMD por la salida controlada, sin SSRF

- **Descripción**: DC-06: solo hosts permitidos (vacío por defecto), por `egress.client()`, sin redirecciones, ≤ 5 KB y 5 s, `client_id` idéntico y caché acotada; servidor HTTPS simulado.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-59
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_clients.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/oauth_routes.py`, `server/memory_platform/egress.py`, `server/memory_platform/config.py`, `docker-compose.yml`, `server/memory_platform/tests/cimd_stub.py`, `server/memory_platform/tests/test_oauth_cimd.py`, `server/memory_platform/tests/test_auth_cache.py`, `docs/configuration.md`, `docs/operations-access.md`, `docs/configuration.es.md`, `docs/operations-access.es.md`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Casos de redirección, tamaño, `client_id` distinto, dirección privada y loopback, e intento de SSRF — `test_oauth_cimd`, con el proxy `egress_proxy.Proxy` real y un servidor TLS simulado: `test_only_a_200_and_no_redirect`, `test_five_kilobytes`, `test_five_seconds_for_everything`, `test_a_document_that_is_not_the_one_of_its_address` y `test_a_host_of_the_list_with_an_address_of_the_inside_is_not_connected_to` (12 direcciones, solas y junto a una pública)
- [x] Un host fuera de la lista no se descarga nunca — `test_a_host_that_is_not_on_the_list_is_never_asked_for` y `test_an_address_in_another_form_is_never_asked_for`: `egress.client` no llega a llamarse
- RED: `test_oauth_cimd` falló con `ImportError: cannot import name 'Clients' from 'memory_platform.oauth_clients'`; con el código, un fallo de 23 (`test_a_stored_client_of_one_kind_is_never_the_other`: el documento valía aunque no se hubiera guardado), corregido · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: 12 módulos o clases, 214 pruebas OK; `scripts/tests`: paquete rápido, documentación bilingüe, seguridad de Compose y ensayo de identidad, OK. Nueve mutantes (lista de hosts, `client_id`, tamaño, tiempo, descargas a la vez, estado 200, redirecciones, caducidad y dirección privada en el proxy) hacen fallar alguna prueba. `SUITE` completa: pendiente de la CI.
- **Changelog**: Con los hosts de `MEMORY_OAUTH_CIMD_HOSTS`, una aplicación OAuth puede identificarse con un documento propio (CIMD) en vez de registrarse. Apagado por defecto.

**Notas**: T-60 fix1 (2026-12-23, Menor A-3): `test_five_kilobytes` publica el documento válido comprimido de verdad con gzip y con deflate, menor de 5 KB; quitar la defensa de `egress.py` la hace fallar. Decisiones: (1) la dirección del documento tiene una forma cerrada: `https`, host en minúsculas, ruta, y sin puerto, consulta, fragmento, usuario, escapes ni segmentos `.` o `..`. (2) La API comprueba la lista antes de leer la copia: quitar un host de la lista deja fuera a sus clientes en cuanto se reinicia. (3) Una descarga fallida no recurre a la copia caducada. Tampoco se recuerda el fallo: cada intento vuelve a descargar, con 4 descargas a la vez como máximo, porque el proxy comparte sus túneles con Google. (4) `no-store` y `no-cache` se tratan como 5 minutos, el mínimo del diseño. (5) Una `redirect_uri` del documento que este servidor no admite no invalida el documento, pero nunca se acepta. (6) El registro de eventos guarda solo el tipo del error, no la dirección ni el host. (7) Cada copia nueva borra hasta 20 caducadas. **Para T-62**: ninguna ruta usa todavía `app.state.oauth_clients.resolve()`; `/oauth/authorize` tiene que pasar por su límite por IP antes de llamarlo, y comprobar la vuelta con `Client.accepts(uri, settings.oauth_redirect_hosts)`. No comprobado: una descarga real de `claude.ai` o `chatgpt.com` (CA-55).

T-60 fix2 (2026-12-23, I-2): 5 descargas por minuto e IP, cobradas antes que las 30 globales y solo si se descarga. Matiza la decisión (3): mientras el documento no se puede descargar, vale la copia de menos de 24 h desde su descarga, si su host sigue en la lista. Un documento descargado y no válido se rechaza y borra su copia. RED: la sexta descarga de una IP daba 400 en vez de 429. Nueve mutantes, detectados. Límites: seis IP aún agotan las 30 globales, solo para clientes sin copia; retirar una `redirect_uri` puede tardar hasta 24 h en notarse mientras no se pueda descargar. Verificación local de los módulos afectados; `SUITE` completa, en la CI.

T-60 fix3 (2026-12-24, M-1): la copia se borra solo con 404, 410 o un 200 con un documento no válido. Cualquier otra respuesta (3xx, 401, 403, 201…) usa la copia de menos de 24 h o da 503; ninguna redirección se sigue. RED: `test_what_says_nothing_of_the_document_leaves_its_copy` y `test_a_document_that_cannot_be_downloaded_now…`, 49 fallos en `test_oauth_cimd`. `test_only_a_200_and_no_redirect` fijaba 400 para esos estados y ahora pide 503. Cuatro mutantes, detectados. Límite: un host que retira su documento con un 403 en vez de un 404 tarda hasta 24 h en notarse.

### T-61 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 36,0 h de revisión + 0,5 h de cierre. Superficie: SSRF, registro abusivo y coincidencia de `redirect_uri`; revisión a 1,2 ×.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido

---

## Fase 17 — Autorización, consentimiento, emisión y revocación (CA-32 a CA-34, CA-37 a CA-39)

**Estado**: completado · **Hito**: H3 · **Estimado**: 190,7h (158,9h base) · **Real**: — · **Coste est.**: 9.534 € · **Tokens est.**: 4894 k

### T-62 — `/oauth/authorize` y la concesión pendiente

- **Descripción**: DC-06: valida parámetros y recurso (RFC 8707), crea la concesión `pending` y redirige a `/app/connect`; `GET /v1/oauth/requests/{id}` y `…/decision` con sesión y CSRF que comprueban los permisos del nivel (CA-34). Reglas R1, R3 a R7 y R10 a R12 de `design.md`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 18h · real —
- **Tiempo IA (ejec.)**: est. 1.85h · real —
- **Previsión IA**: 510 k in / 44 k out tok
- **Dependencias**: T-61
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/routes_identity.py`, `server/memory_platform/models.py`, `server/memory_platform/limits.py`, `server/memory_platform/oauth_clients.py`, `server/memory_platform/admin.py`, `server/memory_platform/app.py`, `docs/contracts/memory-platform.openapi.json`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.es.md`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/operations-tuning.md`, `docs/operations-tuning.es.md`, `server/memory_platform/tests/test_oauth_authorize.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_path_text.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_prune_tables.py`, `server/memory_platform/tests/store_surface.json`, `docs/operations-monitoring.md`, `docs/operations-monitoring.es.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] Admite `resource=<url>/mcp/` con barra final y lo guarda normalizado; límite por IP antes de `resolve()`, porque un fallo de descarga de CIMD no se recuerda — `test_the_resource_is_kept_in_one_of_its_two_forms`, `test_thirty_a_minute_for_each_ip_before_anything_is_looked_up` y `test_thirty_downloads_a_minute_for_everybody`
- [x] `plain`, desafío ausente y `resource` ausente o ajeno se rechazan — `test_the_errors_go_back_to_the_client_with_its_state_and_who_answers`
- [x] Con `redirect_uri` inválida, página de error sin redirigir — `test_an_unknown_client_or_address_is_a_page_and_never_a_redirect`
- RED: `test_oauth_authorize`, 33 errores de 33 (`AttributeError: 'Clients' object has no attribute 'window'`), y 16 fallos en las tablas de rutas (`test_limits`, `test_capabilities`, `test_path_text`, `test_redaction_routes`, `test_oauth_metadata`, `test_store_surface`, `test_prune_tables`, `test_auth_cache`) hasta anotar las tres rutas · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: `test_oauth_authorize` 33 OK; las pruebas que recorren rutas, 306 de 308 y las dos restantes (`test_prune_tables`, `EveryTransactionTests`) OK tras corregirlas. 27 mutantes de R1 a R14, todos detectados. OpenAPI regenerado en `python:3.13`: solo añade 477 líneas; `kairos-mcp.json`, igual. `web/tests/memory-api.test.mjs`: 22 OK sin tocar `web/`. `SUITE` completa: pendiente de la CI.
- **Changelog**: Una aplicación OAuth puede pedir acceso: el usuario decide con su sesión qué proyectos, qué nivel y durante cuánto tiempo. Una clave nunca puede aprobar.

**Notas**: Sin migración: bastan las columnas del esquema 16. Decisiones: (1) el bloqueo de la decisión es `SELECT … WHERE status='pending' AND expires_at>… FOR UPDATE` y después el `UPDATE`, porque hay que leer `client_state` antes de borrarlo; el efecto es el de R4. (2) Un proyecto que no existe al decidir es 403, no 404: así 404 significa siempre «la petición ya no está». (3) Si el cliente ya no vale al decidir es 404, nunca su 401, que cerraría la sesión del portal. (4) Un parámetro vacío cuenta como ausente; un `scope` desconocido se ignora y solo es error si no queda ninguno. (5) Agotado el tope de descargas CIMD, 503 y no «cliente desconocido». (6) `redirect_to` viene siempre, y es `null` en el flujo de dispositivo. Límite aceptado: un cliente DCR sin token de más de 30 días puede borrarse entre la autorización y el canje; recibe `invalid_grant` y vuelve a registrarse. T-62 fix1 (2026-12-23): la CI de `6b73afe` (2.830 pruebas) falló solo en `test_no_except_exception_in_the_package_hides_a_failure_without_a_trace` (RED: `oauth_routes.py:190`): `authorize` guardaba la excepción y la registraba fuera del `except`. Ahora un solo `except Exception` registra y responde dentro; mismo evento, mismo 503 y mismo `Retry-After`. No hay más casos en los ficheros de OAuth. `test_observability`, `test_oauth_authorize` y `test_oauth_metadata`: 74 OK.

T-62 fix2 (2026-12-23, I-1): `admin` en un proyecto equivale a todos los permisos también para una clave, antes de limitarla por los suyos. RED: quien aceptaba un proyecto aprobaba un token que recibía 403 en todo. T-62 fix3 (M-1): 503 y petición pendiente si el documento no se puede descargar ahora, también en `/oauth/authorize`; 404 solo si el cliente ya no es válido. Rechazar no descarga nada y siempre cierra la petición, con `redirect_to: null` si la aplicación ya no se conoce o no se permite. T-62 fix4: prueba con espera real de la segunda comprobación de `decide_oauth_request`. Quince mutantes, detectados. Verificación local de los módulos afectados; `SUITE` completa, en la CI.

T-62 fix5 (2026-12-24, I2 y M3 del laboratorio): una dirección de documento de un host no permitido recibe la página «Kairos no admite esta aplicación en este servidor», y el arranque avisa con `oauth_cimd_host_missing` si está uno de `claude.ai` y `chatgpt.com` y falta el otro. Con la lista vacía y el registro abierto se conserva la página anterior, porque ahí volver a conectar sí sirve. La vuelta al cliente escribe los espacios como `%20`. RED: `test_oauth_authorize`, 10 fallos de 42 pruebas (incluye los de T-60 fix3). Siete mutantes, detectados.

### T-63 — `/oauth/token` del código: emisión y reutilización

- **Descripción**: Pasos 1 a 6 de DC-06 para el código: bloqueo, 60 s, cliente, `redirect_uri`, recurso y PKCE en tiempo constante; reutilización → `invalid_grant`, revoca y audita `oauth.code_reused`. Reglas R2, R6, R8, R9, R12 y R13 de `design.md`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-62
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/oauth_clients.py`, `server/memory_platform/limits.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/store_access.py`, `server/memory_platform/privacy.py`, `client/lib/privacy.mjs`, `docs/contracts/redaction-cases.json`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.es.md`, `docs/contracts/kairos-oauth-clients.examples.json`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/identity.md`, `docs/identity.es.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/memory_platform/tests/test_oauth_token.py`, `server/memory_platform/tests/test_redaction_cases.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Admite `resource=<url>/mcp/` con barra final; `last_token_at` del cliente en la misma transacción (es lo que lo salva de la purga) — `test_the_two_names_of_the_resource_are_the_same` y `test_the_registered_client_is_marked_with_its_token`
- [x] Respuesta sin `refresh_token` y con `Cache-Control: no-store` — `test_the_answer_and_the_token`
- [x] La redacción reconoce `mpo_` en `privacy.py` y en `redaction-cases.json`, antes de publicar la primera versión que emite tokens; hash nuevo comunicado a `kairos-mem` y `custom-agents` — corpus con SHA-256 `5fcc733e08acd7b03b23f685e8225dabc9e5ca23de06b4a28f1846b275f9b008`; hecho todo menos comunicarlo, que le toca al coordinador Comunicado a las dos sesiones el 2026-12-23, con el aviso de esperar a la etiqueta.
- RED: `test_oauth_token` y `test_redaction_cases`, 88 fallos y 14 errores en 71 pruebas (404 donde se espera el canje; `MemoryError not raised` con el bloque PEM pegado a ocho prefijos; `mpo_` sin tapar). En el cliente (`redaction-cases.test.mjs`) fallan los mismos casos · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: `test_oauth_token` 22 pruebas y `test_redaction_cases`, junto con las que recorren rutas, OK (la última pasada, 101 pruebas). Carrera real en PostgreSQL: el segundo canje espera el bloqueo del primero; uno solo recibe token, y queda revocado si el segundo era correcto (R13). `client/`: `redaction-cases` y `capture`, OK. 19 mutantes: dos sobrevivieron a la primera pasada (estado de la concesión y longitud del verificador), se reforzaron sus pruebas y ahora caen los 19. `SUITE` completa: pendiente de la CI.
- **Changelog**: Una aplicación aprobada cambia su código por un token de 90, 180 o 365 días. El código sirve una vez, durante 60 segundos; si alguien lo repite, el token deja de valer.

**Notas**: Decisiones: (1) un `resource` ajeno en el canje es `invalid_grant` (CA-33); el ejemplo del contrato decía `invalid_target` y se ha corregido. (2) `invalid_client` 401 solo si el `client_id` no tiene la forma de un cliente; si la tiene pero no es el de la concesión, `invalid_grant`, sin consultar ni descargar nada (R11). (3) El canje de una concesión guarda en `expires_at` las 24 h de conservación, así que el barrido y `prune-tables` miran una sola columna. (4) El actor del canje es el usuario que aprobó, como `bootstrap`: sus permisos se comprueban con los de ese momento. (5) `urn:…:device_code` responde `unsupported_grant_type` hasta la fase 18. (6) Redacción: un bloque PEM sin final se rechaza antes de buscar tokens, en el servidor y en `client/`; así vale para todos los prefijos cuyo alfabeto tiene guion. Fuera a propósito: `code=` en una consulta y `Bearer` con una palabra larga.

T-63 fix1 (2026-12-23, M-2): el 503 de una excepción no prevista lleva `Cache-Control: no-store` en todas las rutas. RED: cabecera ausente en cuatro rutas. Un mutante, detectado. Verificación local de los módulos afectados; `SUITE` completa, en la CI.

### T-64 — `/oauth/revoke`, CSRF, origen, `frame-ancestors` y `state`

- **Descripción**: RFC 7009 con 200 siempre; origen y CSRF en las rutas con sesión; sin incrustar la autorización; `state` de un solo uso. Reglas R2 y R14 de `design.md`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 12h · real —
- **Tiempo IA (ejec.)**: est. 1.23h · real —
- **Previsión IA**: 340 k in / 30 k out tok
- **Dependencias**: T-63
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/limits.py`, `server/memory_platform/app.py`, `web/nginx.conf`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.es.md`, `docs/configuration.md`, `docs/configuration.es.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/memory_platform/tests/test_oauth_revoke.py`, `server/memory_platform/tests/test_nginx_routes.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/store_surface.json`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Tras revocar, la petición siguiente recibe 401 — `test_the_next_request_with_the_token_is_401`
- RED: `test_oauth_revoke`, 16 fallos y 2 errores en 6 pruebas (404 donde se espera 200; `Store` sin `revoke_oauth_token`) · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: los 19 módulos de OAuth, permisos, nginx y recorrido de rutas, 441 pruebas: 435 OK y seis fallos con una sola causa (el escritor `_revoke_token` de T-63 no estaba en la lista revisada de lecturas de `test_auth_cache`); anotado con su motivo, `test_auth_cache`, `test_oauth_revoke` y `test_redaction_routes`, 91 OK. Siete mutantes, todos detectados. Con un `nginx:1.28-alpine` real y el `web/nginx.conf` del repositorio (solo cambian las direcciones de los servicios), la página de error llega con las dos CSP, la suya y la del portal, ambas con `frame-ancestors 'none'`, y no repite el `client_id` recibido. `SUITE` completa: pendiente de la CI.
- **Changelog**: Una aplicación puede terminar su propio token en `/oauth/revoke`: la petición siguiente con él recibe 401.

**Notas**: `web/nginx.conf` y `app.py` no cambian: `location /oauth/` hereda las cabeceras del servidor y no quita las de la API; una prueba lo fija. El origen y el CSRF de la decisión los comprueba `credential`, como en el resto de `/v1`; `/oauth/register`, `/oauth/token` y `/oauth/revoke` no usan sesión, y otra prueba comprueba que la cookie no cambia su respuesta. `state` sirve una vez: se entrega a la petición que decide y se borra en la misma transacción. Las dos CSP dejan pasar el estilo de la página de error, así que se ve igual detrás de nginx.

### T-65 — Consentimiento en el portal (`/app/connect`) en los dos niveles

- **Descripción**: Un componente para código y dispositivo (DC-06): cliente y host de la `redirect_uri`, nivel pedido, ningún proyecto y 90 días; solo proyectos donde el usuario tiene los permisos del nivel; sin sesión, «Entrar con Google». Reglas R4, R7 y R8 de `design.md`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-62
- **Tipo**: frontend
- **Archivos**: `web/src/entry-pages.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/tests/entry-pages.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/e2e_fixture.py`, `web/src/connect-page.ts`, `web/tests/connect-page.test.mjs`, `web/src/memory-portal.ts`, `web/src/memory-portal.css`, `web/vite.config.ts`, `web/tests/memory-api.test.mjs`, `CHANGELOG.md`, `CHANGELOG.es.md`, `docs/identity.md`, `docs/identity.es.md`, `web/src/portal-ui.ts`, `web/tests/portal-fixture.mjs`
- **Cubre (tests)**: E2E-03
- **Verificación**:
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [x] Muestra si el cliente es propio, registrado o de CIMD: uno registrado puede llamarse «Kairos Mem» — `who asks is told in words…` y E2E-03
- [x] El token emitido lleva solo los proyectos y el nivel elegidos, nunca `admin` — E2E-03 (canje real tras aprobar en Chromium) y `test_the_token_has_what_was_chosen_also_when_an_administrator_approves` (T-66)
- RED: `connect-page.test.mjs` y `memory-api.test.mjs`, 27 fallos en 46 pruebas (`missing check box project=alpha`, `api.oauthRequest is not a function`, `interface OAuthApplication in memory-types.ts`) · 2026-12-23
- Verificación local (2026-12-23): `tsc --noEmit` sin errores; suite web, 192 pruebas, `fail 0`; `e2e_portal` completo en Chromium real, 26 casos y 0 fallos, con E2E-03 (`E2E-03-connect-application`): sin sesión, vuelta tras Google, nivel que retira un proyecto, 375 px, aprobar, canje, petición gastada, CSRF renovado por otra pestaña y rechazo. 13 mutantes de la página, todos detectados. `Dockerfile.e2e` no se ha construido: mismas pruebas en un contenedor sin red con el `dist` de este árbol. `SUITE` completa: pendiente de la CI.
- **Changelog**: El portal tiene la página para aprobar o rechazar una aplicación: dice quién lo pide y a dónde vuelve, y el usuario elige nivel, proyectos y duración.

**Notas**: La página va en un módulo propio, `connect-page.ts`, y no en `entry-pages.ts`, porque el flujo de dispositivo (T-68) la reutiliza con `redirect_uri` nulo; por eso se amplía `Archivos`. Decisiones: (1) el título nunca lleva el nombre de una aplicación que no es la propia; un tipo desconocido se trata como sin verificar. (2) La vuelta solo se abre si es la dirección mostrada más la respuesta, y si es loopback, HTTPS o el esquema de una aplicación. (3) Un 403 al decidir relee la sesión y la petición y conserva lo elegido: cada `GET /v1/auth/me` renueva el token CSRF, así que otra pestaña abierta invalida el de esta. (4) No hay `<form>`: Intro en un campo no aprueba. Límites: un acceso con Google que falla vuelve a `/login` y hay que reabrir la petición desde el programa; si la sesión caduca con la página abierta, se vuelve a la misma petición pero lo elegido se pierde.

**fix3 (revisión, 2026-12-23)**: con otra cuenta en otra pestaña, la página se repintaba con la cuenta nueva y los proyectos ya marcados. Ahora solo vale la última carga, y la petición se pinta solo si es de la misma cuenta que la sesión; si no, se vuelven a leer las dos, hasta tres veces. Al cambiar la cuenta se vacían proyectos, nivel y duración, y el aviso la nombra. El aviso que acompaña a un repintado va tras el título y con el foco; el de un fallo sin repintar, junto al botón y a la vista; el de los proyectos, en su grupo, con `aria-invalid` y `aria-describedby`. `MemoryApi.authenticate` descarta el CSRF de una lectura superada. Además: título e id de cada proyecto en `<bdi>` separados, recorte de los textos ajenos que se salen de su caja, título que parte un host largo, y el botón de Google vuelve a servir al volver atrás.
- RED: suite web, 15 fallos en 205 pruebas con el código anterior; E2E con el `dist` anterior, «Elige al menos un proyecto» fuera de la ventana de 900 px (`bottom` 902). Sin la regla del título, 2374 px de ancho a 375; sin la de `<bdi>`, 1721 a 1280 · 2026-12-23
- Resultado: `tsc` sin errores; suite web, 207 pruebas, `fail 0`; `e2e_portal` completo en Chromium, 27 casos y 0 fallos, con el caso nuevo `E2E-03-connect-accounts` (dos pestañas y cambio de cuenta real; posición medida a 1280×900, 375×812, 640×450 y 320×400, que son el 200 % de 1280×900 y de 640×800). 25 mutantes de la página, los tipos y la API, todos detectados, incluidos los dos de `OAuthDecision` y `redirect_to`.
- Límites: el 200 % sobre 375 px (188 px de ancho) desborda por la portada común de entrada y queda por debajo de los 320 px de WCAG 1.4.10. La vuelta atrás desde Google se prueba con un evento `pageshow` simulado, no con la caché real del navegador.

### T-66 — Cliente OAuth de pruebas y pruebas estáticas

- **Descripción**: Cliente que recorre DCR, CIMD, código, dispositivo y revocación; `test_auth_cache.py` con los módulos nuevos; prueba de que ningún token sale a un host externo.
- **Estado**: completado
- **Cerrada**: 2026-12-23
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-64, T-65
- **Tipo**: test
- **Archivos**: `server/memory_platform/tests/oauth_test_client.py`, `server/memory_platform/tests/test_oauth_e2e.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_no_token_egress.py`, `server/memory_platform/tests/test_egress_static.py`
- **Verificación**: `SUITE` → 0 fallos, errores y omitidos

**Criterios de aceptación**
- [x] Cada excepción nueva del resolvedor con su justificación — `test_the_exceptions_of_the_authorization_server_are_these_and_each_says_why`: lista cerrada de los módulos de OAuth
- [x] Un envío de token a un host externo deja la prueba en rojo (mutante) — `test_a_leak_is_seen` (13 fugas), `test_a_token_that_kairos_mcp_gives_to_somebody_else_is_seen` y `test_another_request_is_red`
- RED: las pruebas comprueban lo ya hecho en T-55 a T-64, así que el rojo son mutantes del servidor. En `test_oauth_e2e`: dar todos los proyectos visibles del usuario, no admitir la barra final de `resource` y no revocar. En `test_no_token_egress`: escribir el verificador en un log y añadir una cabecera a la descarga de CIMD. Los cinco, detectados · 2026-12-23
- Verificación local (2026-12-23), solo módulos afectados: `test_oauth_e2e` 8 OK, `test_no_token_egress` 5 OK y `test_auth_cache` OK; en total, 22 módulos (OAuth, permisos, nginx, recorrido de rutas, `test_observability` y la guía de identidad), 407 pruebas, 0 fallos, errores y omitidas. `SUITE` completa: pendiente de la CI.
- **Changelog**: n/a: pruebas.

**Notas**: `test_oauth_e2e` usa sockets reales de loopback: la API y kairos-mcp en una dirección, como tras nginx, y el documento CIMD por el proxy `memory-egress` real. nginx no está en ese recorrido (lo cubren `test_nginx_routes` y `test_nginx_portal`). `ask_token` admite cualquier concesión: T-68 añade ahí el dispositivo, sin pruebas omitidas ahora. `test_no_token_egress` mira lo que envían los dos servidores, las direcciones pedidas y redirigidas y los registros antes de la redacción. Quedan fuera del recorrido vivo las rutas que no ejecuta, que cubre la lista estática de salidas.

**fix1 (revisión, 2026-12-23)**: un token enviado por kairos-mcp a otro host podía no poner nada en rojo. La vigilancia viva mira también `httpx.Client` (sin contar lo que pide el hilo de la prueba, que es el de sus propios clientes). `test_egress_static` recorre `mcp/kairos_mcp/`: solo `client.py` tiene `httpx`, con un cliente, y la lista de paquetes que importa es cerrada. `test_no_token_egress` tiene la lista cerrada de lo que se hace con ese cliente. Las dos van en la imagen de pruebas del servidor, que lleva `mcp/`, así que la CI las ejecuta en `server`. La fábrica `egress` solo se admite como `from . import egress`. `test_auth_cache`: `forget_client_document` entra en la lista cerrada de excepciones; llegó con T-60 fix2 en la otra rama, solo borra la copia del documento público (`oauth_clients`, `kind='cimd'`) y no lee permisos.
- RED: dos mutantes de `ApiClient.send` (`httpx.Client` en todas las rutas y `AsyncClient` solo en `/v1/search`) pasaban las 10 pruebas anteriores. Ahora el primero cae en `test_kairos_mcp` y `test_nothing_leaves`, y el segundo en `test_kairos_mcp`. La CI de `dfc5dd1` falló solo en la lista de `test_auth_cache` · 2026-12-23
- Resultado: `test_auth_cache`, `test_oauth_e2e`, `test_egress_static` y `test_no_token_egress`, 85 pruebas, 0 fallos, errores y omitidas; suite de `mcp/`, 172 pruebas, OK. `SUITE` completa: pendiente de la CI.
- Límite: el recorrido vivo solo llama a la herramienta `projects`; una fuga en otra ruta de kairos-mcp la detecta la lista estática, no la viva.

### T-67 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 86,4 h de revisión + 0,5 h de cierre. Superficie: lista de reglas MUST por RFC convertida en pruebas negativas; mutantes por control; revisión a 1,2 ×.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**Notas**: Fase con más riesgo de bucles largos (evaluación): corregir la clase entera en el primer fix. Hecha el 2026-12-23 en tres revisiones de contexto propio (servidor, portal y confirmación de arreglos) y un laboratorio con los cuatro programas reales; ver `review.md`. Queda para la fase 18: M-1 de la confirmación (un 401, 403 o 3xx del host borra la copia buena de un documento CIMD) e I2, M2, M3 y M6 del laboratorio.

---

## Fase 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (CA-40 a CA-46, CA-48)

**Estado**: completado · **Hito**: H3 · **Estimado**: 142,8h (119,0h base) · **Real**: — · **Coste est.**: 7.140 € · **Tokens est.**: 3665 k

### T-68 — Flujo de dispositivo y página `/app/device`

- **Descripción**: RFC 8628 según DC-06 con `slow_down` y `expired_token`; `POST /v1/oauth/device/verify` con 429 tras 5 fallos; página con aviso de phishing y el consentimiento de T-65. Reglas R15 a R24.
- **Estado**: completado
- **Cerrada**: 2026-12-24
- **Tiempo humano**: est. 20h · real —
- **Tiempo IA (ejec.)**: est. 2.05h · real —
- **Previsión IA**: 567 k in / 49 k out tok
- **Dependencias**: T-67
- **Tipo**: security
- **Archivos**: `server/memory_platform/oauth_routes.py`, `server/memory_platform/store_oauth.py`, `server/memory_platform/routes_identity.py`, `web/src/entry-pages.ts`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_oauth_device.py`, `web/tests/entry-pages.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/oauth_clients.py`, `server/memory_platform/limits.py`, `server/memory_platform/models.py`, `server/memory_platform/admin.py`, `server/memory_platform/tests/oauth_test_client.py`, `server/memory_platform/tests/test_oauth_dcr.py`, `web/src/connect-page.ts`, `web/src/memory-api.ts`, `web/src/memory-types.ts`, `web/src/memory-portal.ts`, `web/src/memory-portal.css`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.es.md`, `docs/contracts/kairos-oauth-clients.examples.json`, `docs/configuration.md`, `docs/configuration.es.md`, `docs/identity.md`, `docs/identity.es.md`, `CHANGELOG.md`, `CHANGELOG.es.md`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_limits.py`, `server/memory_platform/tests/test_oauth_authorize.py`, `server/memory_platform/tests/test_oauth_e2e.py`, `server/memory_platform/tests/test_oauth_metadata.py`, `server/memory_platform/tests/test_oauth_token.py`, `server/memory_platform/tests/test_oidc_flow.py`, `server/memory_platform/tests/test_redaction_routes.py`, `web/src/device-page.ts`, `web/vite.config.ts`, `web/tests/boundary-dom.mjs`, `web/tests/connect-page.test.mjs`, `web/tests/device-page.test.mjs`, `web/tests/memory-api.test.mjs`, `docs/operations-troubleshooting.md`, `docs/operations-troubleshooting.es.md`, `docs/operations-tuning.md`, `docs/operations-tuning.es.md`
- **Cubre (tests)**: E2E-04
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [x] `device_code` de un solo uso; `user_code` `XXXX-XXXX` sin vocales ni ambiguos — `test_a_second_question_after_the_token…`, `test_of_two_questions_at_once…` (PostgreSQL real) y `test_the_codes_are_random…`
- RED: `test_oauth_device` contra el código anterior falló en todas sus clases (por ejemplo `VerifyTests`: 12 fallos y 1 error en 9 pruebas), y `web/tests` con 22 fallos de 44 · 2026-12-23
- Verificación local (2026-12-24), sin la `SUITE` completa, que pasa la CI: 28 módulos, 567 pruebas, OK; web, `tsc` limpio y `npm test` 226 de 226; `e2e_portal` completo en Chromium 156, 28 recorridos de 28, con `E2E-04-device-code` a 375×812 y al 200 %; `scripts/tests` (paridad, bilingüe y ejemplos del contrato), 15 OK. 43 mutantes de R15 a R24, todos detectados. OpenAPI regenerado en `python:3.13`: solo añade; `kairos-mcp.json`, igual.
- **Changelog**: Kairos admite programas sin navegador: muestran un código y tú lo escribes en `/app/device` desde otro dispositivo. Ninguna versión publicada de `kairos-mem` lo usa todavía.

**Notas**: Reglas y pruebas: R15 `StartTests` y `RegistrationTests`; R16 y R17 `StartTests`; R18 y R19 `VerifyTests`; R20 `OwnerTests`; R21 `device-page.test.mjs`, `ReturnToTests` y E2E-04; R22 y R23 `PollTests`; R24 `LifeTests` y `test_an_approval_lasts_sixty_seconds`. Decisiones: (1) un código correcto no cuenta como intento, y uno mal formado se rechaza en la página sin preguntar al servidor. (2) `POST /oauth/device_authorization` y el sondeo tienen límites por IP propios, para que un equipo que espera no gaste los de los demás. (3) Quien pierde la respuesta con el token empieza de nuevo: repetir la pregunta revoca el token (R22). (4) `Archivos` crece con la página, sus pruebas, las tablas de rutas y la guía de operación.

T-68 fix1 (2026-12-24, M1, M4 y M5 de la revisión independiente): si la sesión pasa a otra cuenta, el consentimiento vuelve a la página del código, con el campo relleno y el aviso; no pide la petición ajena ni verifica nada hasta que el usuario pulsa. Cubre también el cambio entre las dos lecturas. RED: `device-page.test.mjs`, 1 fallo de 55 («Este código ya no sirve» donde se espera la página del código). La guía de identidad y los CHANGELOG dicen que ninguna versión publicada de `kairos-mem` tiene `login --device` (T-77). **Pendiente de architect**: el rol implementer no puede escribir en `design.md`. Línea 302: «por sesión» → «por usuario (R18)». Línea 318: «(tope agotado, nadie responde, o 408, 429 o 5xx)» → «(tope agotado, nadie responde, o cualquier estado que no sea 200, 404 ni 410)». Verificación local: web 228 de 228 y `tsc` limpio; E2E-04-device-code en Chromium, OK; `scripts/tests` (bilingüe, paridad y ejemplos), 15 OK.

### T-69 — Token de CI desde el portal: `POST /v1/keys`

- **Descripción**: Solo con sesión; `ttl_days` 90, 180 o 365 obligatorio (422 `invalid_key_expiry`); `scopes` igual a un nivel; `kind=ci`; declarado en el CHANGELOG (DC-10). Reglas R25 a R27 y R34.
- **Estado**: completado
- **Cerrada**: 2026-12-24
- **Tiempo humano**: est. 8h · real —
- **Tiempo IA (ejec.)**: est. 0.82h · real —
- **Previsión IA**: 227 k in / 20 k out tok
- **Dependencias**: T-67
- **Tipo**: backend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/store_access.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/store_auth.py`, `web/src/access-panel.ts`, `web/src/memory-types.ts`, `web/tests/access-panel.test.mjs`, `docs/identity.md`, `docs/identity.es.md`, `docs/operations-access.md`, `docs/operations-access.es.md`, `scripts/deploy-memory.py`, `scripts/accept-native-clients.py`, `scripts/measure-request-profile.py`, `scripts/rehearse-access-control.py`, `scripts/rehearse-identity-oauth.py`, `scripts/rehearse-reliable-operations.py`, `CHANGELOG.es.md`, `CHANGELOG.md`, `README.es.md`, `README.md`, `client/README.es.md`, `client/README.md`, `docs/configuration.es.md`, `docs/configuration.md`, `docs/install.es.md`, `docs/install.md`, `docs/manual.es.md`, `docs/manual.md`, `docs/operations-troubleshooting.es.md`, `docs/operations-troubleshooting.md`, `scripts/tests/test_accept_native_clients.py`, `scripts/tests/test_rehearse_access_control.py`, `server/memory_platform/auth.py`, `server/memory_platform/limits.py`, `server/memory_platform/probe.py`, `server/memory_platform/tests/chain_services.py`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/lifecycle_probe.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_access_authz.py`, `server/memory_platform/tests/test_access_sessions.py`, `server/memory_platform/tests/test_access_users.py`, `server/memory_platform/tests/test_admin.py`, `server/memory_platform/tests/test_api.py`, `server/memory_platform/tests/test_api_limits.py`, `server/memory_platform/tests/test_auth.py`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_capture_fixtures.py`, `server/memory_platform/tests/test_chain_limits.py`, `server/memory_platform/tests/test_chain_retry.py`, `server/memory_platform/tests/test_chain_review1.py`, `server/memory_platform/tests/test_chain_smoke.py`, `server/memory_platform/tests/test_corpus_gateway.py`, `server/memory_platform/tests/test_create_user.py`, `server/memory_platform/tests/test_embeddings.py`, `server/memory_platform/tests/test_extended_gateway.py`, `server/memory_platform/tests/test_graph_edges.py`, `server/memory_platform/tests/test_identities.py`, `server/memory_platform/tests/test_identity_guide.py`, `server/memory_platform/tests/test_ingest_extract_switch.py`, `server/memory_platform/tests/test_invitations.py`, `server/memory_platform/tests/test_limits_quota.py`, `server/memory_platform/tests/test_mcp_write.py`, `server/memory_platform/tests/test_native.py`, `server/memory_platform/tests/test_no_llm.py`, `server/memory_platform/tests/test_oauth_authorize.py`, `server/memory_platform/tests/test_oauth_resource.py`, `server/memory_platform/tests/test_oauth_revoke.py`, `server/memory_platform/tests/test_oauth_token.py`, `server/memory_platform/tests/test_overview.py`, `server/memory_platform/tests/test_password_removed.py`, `server/memory_platform/tests/test_path_text.py`, `server/memory_platform/tests/test_portal_collections.py`, `server/memory_platform/tests/test_privacy.py`, `server/memory_platform/tests/test_probe_provisioning.py`, `server/memory_platform/tests/test_redaction_routes.py`, `server/memory_platform/tests/test_review_regressions.py`, `server/memory_platform/tests/test_revocation_matrix.py`, `server/memory_platform/tests/test_store.py`, `server/memory_platform/tests/test_store_surface.py`, `server/memory_platform/tests/test_tool_endpoint_parity.py`, `server/memory_platform/tests/test_transfer_quota_lock.py`, `server/memory_platform/tests/test_versions.py`, `server/memory_platform/tests/test_work_gateway.py`, `web/src/memory-api.ts`, `web/src/portal-ui.ts`, `web/tests/memory-api.test.mjs`, `web/tests/memory-portal.test.mjs`, `scripts/tests/test_key_requests.py`, `server/memory_platform/tests/issued_keys.py`, `server/memory_platform/tests/test_ci_tokens.py`, `web/src/credentials.ts`, `docs/integration.md`, `docs/integration.es.md`, `scripts/tests/test_rehearsal_three_components.py`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `CONTRACT` → `OK`

**Criterios de aceptación**
- [x] No se emite ninguna clave `mp_` nueva — `test_ci_tokens`: lista cerrada de los `INSERT` en `api_keys` (R26) y prefijo `mpo_` en alta y rotación. La única excepción es la de los servicios del propio servidor (sonda y `kairos-it`), `kind=service`
- [x] En `deploy-memory.py`, `roundtrip` envía `ttl_days` y un nivel exacto; `verify_runtime` no cambia, porque solo crea su clave en servidores con contraseña (0.5.0 o anterior) — `scripts/tests/test_key_requests.py`
- RED: `test_ci_tokens` con el servidor sin cambiar, 18 pruebas: 41 fallos y 2 errores (201 a un Bearer con `admin`, `mp_` en alta y rotación, 201 sin `ttl_days`). Portal: `access-panel.test.mjs`, 26 fallos de 43. Guiones: `test_key_requests`, 1 fallo y 8 errores · 2026-12-23
- Mutantes: 19 y uno sin mutar como control. Detectados 18: R25 (3), R27 (5), R28 (6: dueño, tipo, familia de cuota, límites, `admin`, caducidad) y R29 (4: rota `oauth`, rota `service`, 409 a cualquiera, pide `admin` antes). El otro, la sonda que emite `legacy` (R26), pasaba las pruebas de T-69. `test_probe_provisioning` comprueba ahora el tipo de la clave; se repite con los mutantes de T-71.
- Verificación local (2026-12-24), solo módulos afectados: los obligatorios de la fase y los que usan `create_key`, 0 fallos, errores y omitidas al cerrar (detalle en la nota de cierre de T-71). Web: `npm test` 212 OK, `typecheck` limpio. `CONTRACT`: `test_contract_additive` y `test_contract_rule`, OK; el OpenAPI solo añade líneas. Guiones: `test_key_requests`, `test_accept_native_clients`, `test_measure_request_profile`, `test_rehearse_*`, `test_portal_parity`, `test_docs_bilingual` y `test_contract_examples`, OK. `SUITE` completa: pendiente de la CI.
- **Changelog**: Crea en el portal un token para tus automatizaciones, con 90, 180 o 365 días de validez. `POST /v1/keys` y la rotación solo funcionan con sesión y exigen `ttl_days` al crear.

**Notas**: Patrón: `server/memory_platform/app.py:501`.
- La rotación entera (R28, R29) y el escritor de claves de servicio se hacen aquí y no en T-71: sin ellos, rotar seguiría emitiendo `mp_` y el primer criterio no se cumpliría.
- `create_key` ya no está en el servidor. `tests/issued_keys.py` se lo da a `Store` en las pruebas; cada módulo que lo usa solo gana un `import`.
- `store_auth._delegate` rechaza cualquier clave, así que una clave tampoco puede crear usuarios desde el almacén; por HTTP ya no podía. `test_store` esperaba 404 fuera de su ámbito y ahora 403.
- Corrección (2026-12-24): el commit de T-69 dejó en rojo `test_rehearse_access_control`, que no contaba el margen de reloj nuevo (`CLOCK_MARGIN_SECONDS`), aunque la línea de verificación lo daba por bueno. Corregido en el commit de T-71.
- `expires_at: null` cuenta como ausente. Un JSON mal formado sigue siendo 422 antes de mirar quién llama; no dice nada de ninguna clave.
- Los textos publicados del OpenAPI no cambian (regla F2): lo nuevo se describe en los campos nuevos.
- `Archivos` ampliado: pruebas que usan `create_key`, módulo `web/src/credentials.ts` (niveles y validez, con un solo dueño) y documentos que explicaban el alta con `expires_at`.
- **Revisión independiente (2026-12-24), M2, M3 y M6.** Los CHANGELOG ya no dicen que una clave recibe 403 al crear usuarios: `POST /v1/users` da 410 a cualquiera desde la 0.6.0. La guía de integración recomienda «Lectura y escritura», que es un nivel, y no `read`, `publish` y `validate`. `roundtrip` pregunta al servidor antes de pedir su clave: `ttl_days` solo si publica `apps.manage`, que llegó en la misma versión; así `--rollback --roundtrip` vale hacia la 0.6.0.
- RED de M6: `test_rehearsal_three_components`, 2 fallos (envía `ttl_days` a un servidor que no lo conoce) · 2026-12-24

### T-70 — «Aplicaciones conectadas» y `GET /v1/keys` ampliado

- **Descripción**: `GET /v1/keys` con los campos y el filtro de DC-10; cada usuario lo suyo y el admin global todo; revocar con confirmación; `apps-panel.ts` en «Mi cuenta». Reglas R32 y R33.
- **Estado**: completado
- **Cerrada**: 2026-12-24
- **Tiempo humano**: est. 14h · real —
- **Tiempo IA (ejec.)**: est. 1.44h · real —
- **Previsión IA**: 397 k in / 34 k out tok
- **Dependencias**: T-69
- **Tipo**: frontend
- **Archivos**: `server/memory_platform/app.py`, `server/memory_platform/store_access.py`, `server/memory_platform/models.py`, `docs/contracts/memory-platform.openapi.json`, `web/src/apps-panel.ts`, `web/src/account-panel.ts`, `web/tests/apps-panel.test.mjs`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/store_auth.py`, `server/memory_platform/admin.py`, `CHANGELOG.es.md`, `CHANGELOG.md`, `docs/identity.es.md`, `docs/identity.md`, `docs/manual.es.md`, `docs/manual.md`, `docs/operations-access.es.md`, `docs/operations-access.md`, `docs/operations-tuning.es.md`, `docs/operations-tuning.md`, `server/memory_platform/tests/e2e_fixture.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_capabilities.py`, `server/memory_platform/tests/test_prune_tables.py`, `web/src/access-panel.ts`, `web/src/credentials.ts`, `web/src/memory-portal.ts`, `web/src/memory-types.ts`, `web/tests/access-panel.test.mjs`, `server/memory_platform/tests/test_connected_apps.py`
- **Cubre (tests)**: E2E-05
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `WEB` → `fail 0`
  - `E2E` → exit 0

**Criterios de aceptación**
- [x] Tras revocar, la petición siguiente con ese token recibe 401 — `test_connected_apps` (`RevokeTests`) y `E2E-05-applications`: 200 antes, 401 después
- [x] Nadie ve credenciales ajenas salvo el admin global — `test_connected_apps` (R32): quien administra el proyecto no ve las de sus miembros, y `project_id` ajeno o inexistente da una lista vacía
- RED: servidor sin cambiar, `test_connected_apps`, `test_capabilities` y `test_prune_tables`: 9 fallos y 4 errores de 63 (la primera pasada, con 10 errores del `setUp` de la prueba, no cuenta). Portal sin el panel: 8 de 8 fallos en `apps-panel.test.mjs`, y 1 en `access-panel.test.mjs` sin el tipo ni el dueño en la fila · 2026-12-24
- Mutantes: 9 del servidor (R32: todos ven todo, el admin global solo lo suyo, sin filtro de proyecto, una clave ve más que ella, dueño equivocado, `apps.manage` ausente; R33: cualquier tipo, sin espera, también las vivas) y 9 del portal (ajenas, revocadas, tres sin `<bdi>`, sin confirmación, sin foco, sin mirar la acción, dominio de `http`). Detectados los 18.
- Verificación local (2026-12-24), solo módulos afectados: once módulos, 288 pruebas, 0 fallos, errores y omitidas. `WEB`: 221 OK, `typecheck` limpio. `E2E`: recorrido completo en Chromium, 27 casos bien y `E2E-05-applications` en rojo por un paso de la propia prueba (cambiar el tamaño no desplaza hasta el foco); corregido, los 12 casos de acceso pasan, exit 0. El recorrido completo se repite al cerrar T-71. `SUITE` completa: pendiente de la CI.
- **Changelog**: En «Mi cuenta» ves los programas, tokens y claves que entran en Kairos con tu cuenta, y puedes revocar cada uno con una confirmación.

**Notas**:
- `GET /v1/keys` gana `kind`, `client_id`, `client_name` y `owner` por fila, y `project_id` como parámetro. Una clave sigue viendo solo lo que ya veía.
- `apps.manage` se publica para cualquier sesión y nunca para una clave. Sus rutas deciden clave a clave, así que no tiene rutas propias en `ACTION_ROUTES`.
- El panel no enseña las revocadas: ya no entran. Siguen en «Tokens y claves». Las caducadas sí se ven, como «Caducada».
- R33: los 90 días son fijos (`FIXED_WINDOWS`). `prune-tables` nunca borra una `legacy`, `ci` o `service`.
- El OpenAPI generado escribe `1` donde antes `1.0` en dos `minimum` de `Retry-After`. Es la salida del guion, repetida dos veces con el mismo resultado; no se ha editado.
- `test_auth_cache`: el borrado de `api_keys` entra en la lista cerrada, con el predicado exacto.
- **Revisión independiente (2026-12-24), M1, M4 y M5.** `prune-tables` conserva un token de aplicación terminado mientras otra clave cuente en él su cuota diaria (`quota_root_id`) y entre o haya terminado hace menos de 90 días. Pasa tras volver a la 0.6.0 y rotar allí ese token. Una familia terminada entera se limpia; ninguna versión deja la raíz apuntándose a sí misma, y si lo hiciera también se borraría. El panel enseña cómo empieza cada token, también al confirmar, y el texto de `kairos-mem` vale para otro equipo (R21).
- RED: M1, `test_prune_tables`, 1 fallo (borra 7 filas y debían ser 4); M4 y M5, `apps-panel.test.mjs`, 4 fallos de 9 · 2026-12-24
- Mutantes de M1: 6, detectados 5. El otro (quitar `k.id <> t.id`) era equivalente, porque una raíz muerta no cuenta como clave en uso; la condición sobraba y se ha quitado.
- Medida de M1 en PostgreSQL 17 con 130.000 claves: un solo recorrido por lote (`Hash Anti Join` o `Merge Anti Join`), 0,2 a 0,5 s cada uno; 70.000 borradas en 70 lotes, 13,8 s. `--dry-run` cuenta las mismas.

### T-71 — Heredadas, rotación, sonda y contrato de clientes OAuth estable

- **Descripción**: `mp_` marcadas «heredada» y `revoke-legacy-keys`; rotar `ci`/`legacy` emite `ci` y `oauth` → 409; `probe-provision` crea `kind=service` (DC-10; reglas R28 a R31). El contrato de T-04 pasa a estable con un test que compara cada ejemplo con el servidor aislado; pruebas de portal pendientes de K5.
- **Estado**: completado
- **Cerrada**: 2026-12-24
- **Tiempo humano**: est. 23h · real —
- **Tiempo IA (ejec.)**: est. 2.36h · real —
- **Previsión IA**: 652 k in / 57 k out tok
- **Dependencias**: T-70, T-68
- **Tipo**: backend
- **Archivos**: `server/memory_platform/admin.py`, `server/memory_platform/store_access.py`, `server/memory_platform/probe.py`, `server/memory_platform/tests/test_access_keys.py`, `server/memory_platform/tests/test_probe_provisioning.py`, `server/memory_platform/tests/test_deploy.py`, `docs/contracts/kairos-oauth-clients.md`, `docs/contracts/kairos-oauth-clients.examples.json`, `scripts/tests/test_contract_examples.py`, `server/memory_platform/tests/e2e_portal.py`, `server/memory_platform/tests/test_oauth_contract_examples.py`, `server/memory_platform/Dockerfile`, `CHANGELOG.es.md`, `CHANGELOG.md`, `docs/RAG-INDEX.es.md`, `docs/RAG-INDEX.md`, `docs/contracts/README.es.md`, `docs/contracts/README.md`, `docs/contracts/kairos-oauth-clients.es.md`, `docs/identity.es.md`, `docs/identity.md`, `docs/index.es.md`, `docs/index.md`, `docs/integration.es.md`, `docs/integration.md`, `docs/operations-access.es.md`, `docs/operations-access.md`, `scripts/tests/test_rehearse_access_control.py`, `server/memory_platform/tests/store_surface.json`, `server/memory_platform/tests/test_auth_cache.py`, `server/memory_platform/tests/test_migrations_additive.py`, `server/memory_platform/tests/test_legacy_keys.py`, `server/memory_platform/tests/test_oauth_dcr.py`, `server/memory_platform/tests/test_oauth_device.py`, `docs/configuration.md`, `docs/configuration.es.md`, `README.md`, `README.es.md`, `docs/operations-upgrade.md`, `docs/operations-upgrade.es.md`
- **Verificación**:
  - `SUITE` → 0 fallos, errores y omitidos
  - `SCRIPTS -p test_contract_examples.py` → `OK`

**Criterios de aceptación**
- [x] Test con datos sembrados de 0.4.2 — `test_migrations_additive`, dos pruebas `test_ca44_…`. Base de la 0.4.2 (esquema 15, comparado con el de la etiqueta `v0.4.2`): claves sin caducidad, con ella, rotada en gracia y sucesora; tras migrar conservan sus datos, se listan como `legacy`, entran, y `revoke-legacy-keys` las termina. Base de la 0.4.1: la clave se cambia además por un token de CI
- [x] Un ejemplo que no coincide deja el test en rojo — `test_oauth_contract_examples`: cada ejemplo se altera en cada dato, uno a uno, y la comparación lo detecta
- RED: `test_legacy_keys` y `test_oauth_contract_examples` con el servidor de T-70, 11 pruebas: 4 fallos y 5 errores (no existe la orden, y `probe-provision` deja la clave reutilizada en `legacy`). La comparación encontró un ejemplo que no era lo que responde el servidor: al rechazar, la dirección lleva también `error_description`. Se corrige el contrato, porque el servidor cumple el RFC 6749 · 2026-12-24
- Mutantes: 13, todos detectados: R31 (7: cualquier tipo, sin las que están en gracia, ya revocadas, caducadas, sin auditoría, ensayo que escribe, `--dry-run` que no llega), R30 (3: revoca las de servicio sin marcar, no marca la reutilizada, marca cualquier tipo), R26 (la sonda emite `legacy`, que en T-69 pasaba) y CA-48 (2: otro código de error al canjear y al rotar).
- Verificación local (2026-12-24), árbol final de las tres tareas, solo módulos afectados: 63 módulos (los obligatorios de la fase, todos los `test_oauth_*` y los que usan `create_key`), 1300 pruebas, 0 fallos, errores y omitidas. Web: 221 OK, `typecheck` limpio. `E2E`: recorrido completo en Chromium, 28 casos, 0 fallos, exit 0. `mcp/`: 172 OK. Guiones: diez módulos, 233 OK, 1 omitida en Windows. `SUITE` completa: pendiente de la CI.
- **Changelog**: `memory-admin revoke-legacy-keys` retira de una vez las claves `mp_` de todas las personas; con `--dry-run` te dice antes cuáles son y de quién.

**Notas**: Patrón: `store_access.py:290` (`rotate_key`). Patrón: `scripts/tests/test_contract_examples.py`.
- La rotación (R28, R29) y la clave nueva de la sonda como `service` ya están en T-69; el tipo «heredada» del portal, en T-70. Las pruebas de portal pendientes son `E2E-05-applications` y `E2E-03-agent-keys`.
- «Clave de una cuenta de servicio» se reconoce por la contraseña reservada de esas cuentas (`SERVICE_PASSWORD_HASH`), con la que nadie puede entrar. Por eso la orden respeta la clave de la sonda aunque `probe-provision` aún no la haya marcado.
- Solo se cuentan y revocan las claves que todavía entran. Marcar la clave reutilizada deja el evento `key.kind_set`, y se hace una vez.
- **Unión con T-68 (2026-12-24).** Los diez ejemplos del dispositivo se ejecutan contra el servidor, como los demás; se quitan `NOT_YET` y su guarda. Los diez coinciden. El único que no coincidía era `callback-declined`: el servidor escribe los espacios de la vuelta como `%20` (T-62 fix5) y el ejemplo llevaba `+`. Se corrige el ejemplo. El contrato es estable con todos sus ejemplos comprobados.
- **Cursor.** Según su documentación registra a la vez una dirección de loopback y `https://www.cursor.com/agents/mcp/oauth/callback`. Sin ese host en `MEMORY_OAUTH_REDIRECT_HOSTS`, `/oauth/register` rechaza las dos con 400 `invalid_redirect_uri`; con él, 201 (`test_oauth_dcr`). El comportamiento no cambia; queda en la guía de configuración. Sin probar con un Cursor real.
- Verificación de la unión: 64 módulos del servidor (los obligatorios, todos los `test_oauth_*` y los que usan `create_key`), 1356 pruebas, 0 fallos, errores y omitidas; web, 242 de 242 y `tsc` limpio; `e2e_portal` completo en Chromium, 29 de 29; `mcp/`, 189 OK; `scripts/tests`, 435 OK con 10 omitidas en Windows. OpenAPI regenerado en `python:3.13` sin cambios; respecto a `origin/main` no pierde ni cambia nada, y `kairos-mcp.json` es igual. `SUITE` completa: pendiente de la CI.
- **Revisión independiente (2026-12-24), M7.** «Retirar las claves anteriores» avisa de que también se retiran la clave de `--verify-key-file` y las de los guiones del administrador, y dice cómo sustituirlas antes. «Desde la 0.6.0» enlaza el cambio de `POST /v1/keys`.
- Verificación de M1 a M7: 28 módulos del servidor (los afectados y todos los de listas cerradas, con `test_no_password_reads`), 648 pruebas, 0 fallos, errores y omitidas; web, 243 de 243 y `tsc` limpio; `e2e_portal` completo en Chromium, 29 de 29; `scripts/tests`, 436 OK con 10 omitidas en Windows.

### T-72 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 53,5 h de revisión + 0,5 h de cierre. Superficie: phishing del dispositivo, emisión de CI y visibilidad de credenciales ajenas.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido

**Notas**: Hecha el 2026-12-24 en dos revisiones de contexto propio y un laboratorio con tres programas reales; ver `review.md`. Queda abierto M-5 de T-68: dos líneas de `design.md` por corregir.

---

## Fase 19 — Cierre del hito H3: OAuth para clientes

**Estado**: completado · **Hito**: H3 · **Estimado**: 17,7h (14,8h base) · **Real**: — · **Coste est.**: 885 € · **Tokens est.**: 1081 k

### T-73 — Ensayo aislado de H3 (requiere OK para `docker compose up`)

- **Descripción**: **Requiere OK expreso del usuario.** Etapa `h3`: el cliente de pruebas completa código y dispositivo, revoca y recibe 401 en `/v1` y `/mcp`; un token de otro recurso recibe 401.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] OK del usuario anotado en `Notas`
- [x] Proyecto retirado; nada `knowledge-graphs-*`

- RED: `H3Tests` falló con `KeyError: 'OAuthRehearsal'` antes de escribir la etapa · 2026-12-24

**Notas**: Incluye 3,75 h de revisión a 0,75 ×.

- OK del usuario (2026-12-22): implementar, probar en Docker local y publicar de forma autónoma.
- Ensayo real (2026-12-24): `code_flow: true`, `device_flow: true`, `ci_tokens: true`, `revoked_everywhere: true`, `foreign_resource_rejected: true`; `cleanup: complete`. No queda nada de `kairos-oauth-h3`.
- El token de otro recurso lo emite el propio servidor: después se cambia su `MEMORY_PUBLIC_URL` y ese token recibe 401 en `/v1` y en `/mcp`, mientras uno de CI y uno nuevo entran.
- **El comando literal no pasó en este equipo**: Docker no tenía subredes libres (`all predefined address pools have been fully subnetted`), por redes de otros proyectos. El ensayo en verde usó el mismo guion con un lanzador fuera del repo que da a las redes del proyecto subredes fijas de `10.245.238.0/24`.
- Salida: `test_rehearse_identity_oauth` 16 pruebas `OK`; `scripts/tests` completo, 440 `OK` (10 omitidas).

### T-74 — Revisión del diff completo del hito H3

- **Descripción**: Lentes completas sobre el diff del hito, con la lista MUST de OAuth 2.1.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] Sin Critical ni Important abiertos

**Notas**: 2026-12-24, arreglados los seis menores de la revisión (rama `feat/oauth-h3-t74`): `revoke-keys` anula también las aprobaciones pendientes de canje; el paquete rápido toma de `.env` las tres `MEMORY_OAUTH_*`; `MEMORY_PUBLIC_URL` pierde el `:80` de `http://`; y las guías cuentan cómo actualizar el paquete desde la 0.6.0 y cómo volver a ella. `unlink-identity`, `disable-user` y `revoke-legacy-keys` no anulan aprobaciones: por diseño, tampoco quitan los tokens ya emitidos.

### T-75 — Imagen candidata de H3 en GHCR fijada por digest (requiere OK)

- **Descripción**: **Requiere OK expreso del usuario.** `kairos-api` y `kairos-mcp` con etiqueta `0.5.0-rc.h3` para la CI de `kairos-mem`. Sin OK, K8-b usa imágenes locales y su trabajo de CI espera a H4.
- **Estado**: cancelado
- **Tiempo humano**: est. 0.5h · real —
- **Tiempo IA (ejec.)**: est. 0.05h · real —
- **Previsión IA**: 14 k in / 1 k out tok
- **Dependencias**: T-74
- **Tipo**: devops
- **Archivos**: `.github/workflows/publish-images.yml`, `docs/roadmap/2026-12-16-identity-oauth/tasks.md`
- **Verificación**: `docker buildx imagetools inspect ghcr.io/daycry/kairos-api:0.5.0-rc.h3` → digest anotado en `Notas`

**Criterios de aceptación**
- [ ] OK del usuario anotado; ninguna etiqueta `latest` ni `0.5.0` final

**Notas**: Cancelada el 2026-12-24. La sustituye la publicación de la 0.7.0: la CI de `kairos-mem` puede fijar por digest sus imágenes definitivas.

### T-76 — Comprobaciones de cierre, CHANGELOG y PR del hito H3 (requiere OK)

- **Descripción**: **El PR requiere OK expreso del usuario.** Suites, contratos, `CHANGELOG*.md` (OAuth, `POST /v1/keys`, nota para custom-agents) y PR.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] OK del usuario anotado en `Notas`

**Notas**: OK del usuario (2026-12-22): implementar, etiquetar y publicar cada versión sin preguntar. La versión es la 0.7.0. Las guías explican cómo conectar un agente iniciando sesión, sin clave.

- PR: https://github.com/daycry/kairos/pull/19, fusionada el 2026-12-24 (`6227b5a`). CI de `9ff7158`: 6 trabajos en verde, 2.950 pruebas, 0 fallos y 0 omitidas.
- Publicada: https://github.com/daycry/kairos/releases/tag/v0.7.0. ZIP con SHA-256 `1d007a79…bc9e58dc`, cinco imágenes en GHCR y `kairos-compose.yaml`. Descarga sin cuenta y arranque de cero comprobados.
- Actualización del paquete rápido de la 0.6.0 a la 0.7.0, vuelta y actualización otra vez, con datos: la sesión, las notas y la clave `mp_` se conservan. El portal vuelve en 100 a 188 s; las guías decían un minuto y se corrigen.

---

## Fase 20 — K8-b en `kairos-mem`: `login`, integración y distribución (F3; CA-47, CA-72, CA-74, CA-75)

**Estado**: en-progreso · **Hito**: K8-b · **Estimado**: 168,0h (140,0h base) · **Real**: — · **Coste est.**: 8.400 € · **Tokens est.**: 5242 k

> **Reparto de la memoria (2026-12-17, CA-74 y CA-78 a CA-81).** El alcance de K8 crece: `kairos-mem` 1.0 es local primero (almacén, journal, captura, reinyección, búsqueda, depuración y curación de memoria, importación del journal de custom-agents) y sincroniza con Kairos tras el login. Reestimado con el plan de `kairos-mem` (`plan-extraccion.md` §8, commit c657f24): fase 9 = bloque L local primero (L1 almacén 12 h, L2 port del journal 34, L3 filtros 10, L4 depurar e importación 10, L5 contexto 8, L6 búsqueda 10, L7 curación 18, L8 contrato de memoria 10, L9 `<private>` 3, revisión 25) + F2 (66 h); fase 20 = 92 h previstas + S1 sincronización 16, S2 búsqueda `scope all` 8, S3 curación del portal 10, S4 aceptación con segunda máquina 4, revisión 10. El bloque L no depende de H1 ni de H3 y puede empezar ya.

### T-77 — `kairos-mem login` y `logout`, con reloj controlado y prueba de fuga

- **Descripción**: DC-13 con el cliente `kairos-mem`: loopback efímero, `iss` y `state`, `resource` canónico y dispositivo con `slow_down`; guarda en el almacén. `logout` revoca y borra; aviso a 14 días y «token caducado» con reloj controlado; prueba con token marcado sobre todos los mensajes.
- **Estado**: completado
- **Cerrada**: 2026-12-24
- **Tiempo humano**: est. 27h · real —
- **Tiempo IA (ejec.)**: est. 2.77h · real —
- **Previsión IA**: 765 k in / 67 k out tok
- **Dependencias**: T-34, T-76
- **Tipo**: security
- **Repo**: `daycry/kairos-mem`
- **Archivos**: `lib/auth/oauth.mjs`, `lib/auth/device.mjs`, `lib/cli.mjs`, `tests/oauth-stub.mjs`, `tests/login.test.mjs`, `lib/doctor.mjs`, `tests/logout.test.mjs`, `tests/token-leak.test.mjs`
- **Verificación**: `npm test` en `kairos-mem` → `fail 0`

**Criterios de aceptación**
- [x] Pruebas contra un servidor de autorización simulado y contra la imagen de H3 — `tests/login.test.mjs` (navegador con PKCE, `iss` y `state`; dispositivo; RFC 7009) y `tests/login-live.mjs` en el job `kairos-it` contra las imágenes 0.7.0.
- [x] `token` y `status` ya no responden `not_logged_in` tras el login — `login-live.mjs` usa `token` tras el login (200); `login.test.mjs` «as commands…» comprueba `status`.
- [x] Ningún mensaje contiene el token (CA-47) — `cli.test.mjs` busca un token marcado en la salida de cada orden que lanza, salvo la de `token`, que lo entrega a propósito.

**Notas**: 18 h heredadas de K5 (`kairos login`, DC-14 → DC-17) + 2 h del recurso canónico.

**Cierre · 2026-12-24** Evidencia: `daycry/kairos-mem@10525c1` (1.5.0 publicada), CI run 51532321308 en verde. Los módulos son `lib/auth/login.mjs` y `tests/helpers/fake-kairos.mjs`, no los nombres previstos. `slow_down` tiene prueba desde `daycry/kairos-mem@a6be7f0` (rama `ci/1.6`, sin publicar).

**Límites**: aprueba un usuario sintético por la API del portal. Falta un login con una cuenta de Google real (T-80 y T-102).

### T-78 — `kairos-it` en la CI de `kairos-mem` y eventos «golden» regenerados

- **Descripción**: Pila por digest de `SOURCE.json`, credencial de servicio y `--embed-stub`; captura y conciliación reales con `KAIROS_MEM_TOKEN`; regenera los eventos «golden» que el monorepo vendoriza.
- **Estado**: completado
- **Cerrada**: 2026-12-24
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
- [x] Nunca Google real ni `knowledge-graphs-*` — `scripts/kairos-it-stack.mjs` usa un cliente de Google ficticio; la pila sale de `vendor/kairos/kairos-it.json`, por digest.
- [x] El `up` local requiere OK del usuario — la pila solo corre en la CI; la sesión de `kairos-mem` declara no haberla levantado en local (no hay prueba automática de ello).

**Cierre · 2026-12-24** Evidencia: `daycry/kairos-mem@10525c1` (1.5.0 publicada), CI run 51532321308 en verde. `kairos-it.py`: 12 comprobaciones contra la 0.7.0. `tests/lifecycle-live.mjs`: 10 pasos. Eventos «golden» en `daycry/kairos-mem@7db5d86`, con los mismos SHA-256 que `docs/contracts/fixtures/kairos-mem/index.json`.

### T-79 — Preparación de release 1.0.0 y guía de actualización desde 0.4.x

- **Descripción**: Trabajo `release` con aprobación de entorno, `claude plugin tag --dry-run`, `npm pack` sin red y guía de corte desde 0.4.x (reinstalar y `login`).
- **Estado**: cancelado
- **Cerrada**: 2026-12-24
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

**Sustituida · 2026-12-24** El criterio «Nada publicado» dejó de aplicarse: el usuario autorizó publicar y hay nueve releases en GitHub, de la 1.0.0 a la 1.5.0. En npm, ninguna. La guía de actualización es `docs/upgrade-from-0.4.md`. El entorno `release` de GitHub no pide aprobación: lo tiene que configurar el usuario.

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
- **Cerrada**: 2026-12-21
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

**Notas**: archivadas en [`execution-history.md`](execution-history.md) (T-108, 2026-12-23).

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

**Estado**: completado · **Hito**: H4 · **Estimado**: 93,0h (77,5h base) · **Real**: — · **Coste est.**: 4.650 € · **Tokens est.**: 2387 k

### T-83 — A2 `order=recent` y `since` con cursor v2, y A3 filtros

- **Descripción**: `order=recent`, `since` y cursor v2 en los cinco listados de DC-11 (respuesta idéntica sin `order`); `validation_status=` y `state=` en el servidor.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] 200 elementos con ids aleatorios: primera página en orden y cursor sin repetir ni saltar — `test_two_hundred_random_ids_come_newest_first_and_the_cursor_neither_repeats_nor_skips`, en los cinco listados
- [x] Un fallo de la página 7 sin filtro aparece en la primera filtrada — `test_a_failure_of_page_seven_is_in_the_first_page_filtered_by_state`

**Notas**: Patrón: `store_documents.py:241-255` y `portal_store.py:51-88`.

### T-84 — A1, A4, A5, A6 y A9

- **Descripción**: `GET /v1/overview` solo con proyectos con `read`; `attention[]` con `token_expiring` y `token_unused` solo de credenciales visibles. A5 con tareas tocadas sacadas de las etiquetas (decisión del plan); A6 con los permisos del proyecto; A9 solo admin global, con el latido que ya existe o declarado si falta (decisión del plan).
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Las cifras coinciden con los listados filtrados del mismo fixture — `test_every_figure_is_the_length_of_its_filtered_listing`
- [x] Sin columnas nuevas: la versión 16 no se reabre — la versión 16 no cambia; `T-85 fix1` añadió solo un índice en la 18

**Notas**: Revisión: A6 y A9 a 1,0 × (8 h) y A5 a 0,5 × (3 h).

### T-85 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 33,0 h de revisión + 0,5 h de cierre. Superficie: fugas entre proyectos en A1, A4, A6 y A9 y respuesta idéntica sin `order`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

---

## Fase 22 — Mapa con relaciones y estado de proyección (CA-69 a CA-71, DC-12)

**Estado**: completado · **Hito**: H4 · **Estimado**: 54,6h (45,5h base) · **Real**: — · **Coste est.**: 2.730 € · **Tokens est.**: 1401 k

### T-86 — Mapa con relaciones y `capabilities.features`

- **Descripción**: DC-12: `kind` por enlace, seis tipos en dos pasadas, topes, `links_by_kind`, `truncated` y `structural: true`; estilo y filtro por tipo en `memory-map.ts`; `capabilities.features` (DC-04).
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Un test por tipo de arista que falla si se retira — `EdgeKindTests` en `test_graph_edges.py`
- [x] Una memoria con relación nunca sale aislada mientras haya sitio — `test_no_memory_with_a_relation_is_isolated_with_a_hundred_of_them_and_as_many_sessions`
- [x] Filtro por `kind` sin recargar — `web/tests/memory-map.test.mjs`; falta verlo en un navegador real (T-51)
- [x] Solo proyectos que la credencial puede leer — `test_nothing_of_a_project_the_credential_does_not_read_is_in_the_map`

**Notas**: Patrón: `server/memory_platform/store_graph.py:67-106`.

### T-87 — Revisión y cierre de fase

- **Descripción**: Protocolo de cabecera: 17,0 h de revisión + 0,5 h de cierre. Superficie: coste de la consulta añadida, topes del Mapa y visibilidad de `features`.
- **Estado**: completado
- **Cerrada**: 2026-12-23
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
- [x] Sin Critical ni Important abiertos; suites en verde y mínimo subido — veredicto en `review.md`; CI verde en los seis trabajos en `4a36ab5` y mínimo subido a 2668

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
- [x] Exactamente Inicio, Buscar, Memoria, Trabajo, Sesiones, Proyecto y Diagnóstico, en ese orden — `portal-routes.test.mjs` y `portal-shell.test.mjs`
- [x] Sus rutas responden 403 a los demás aunque se llamen a mano — ya era así en el servidor. `DiagnosticsRoutesTests` (`test_access_authz.py`) lo pide ruta por ruta: usuarios, directorio, invitaciones y cola. En verde en la CI de `f08dbc6` (run 51537185308: 2.952 pruebas, 0 fallos, 0 omitidas). `/v1/jobs`, `/v1/activity-log` y `/v1/history` siguen con `read` del proyecto («El de hoy», DC-11): un lector recibe 200 en su proyecto y 404 en uno ajeno

**Notas**:

- **Rojos observados**: `portal-routes.test.mjs`, sin módulo; `portal-shell.test.mjs`, 22 de 23; `list-panel.test.mjs`, 3 de 3. Las pruebas adaptadas y las de los paneles nuevos, contra el código anterior: 62 de 94. Las de Salud y del resumen de sesión se escribieron después de su panel; su rojo es solo ese.
- **Verde**: `npm test` 291 de 291; typecheck y build sin errores; `test_portal_parity` 3 y `test_docs_bilingual` 8.
- **En Chromium, con una API falsa**: las siete entradas, «Mi cuenta» y todas las pestañas caben en 375 px; foco, títulos, atrás y adelante correctos.
- **Sin ejecutar**: `E2E-08` (`E2E-08-seven-entries-redirects`). Ningún workflow llama a `e2e_portal.py`: queda para el ensayo en Chromium de T-93. Las pruebas del servidor sí pasaron en la CI (run 51537185308).
- **Módulos**: el menú y las redirecciones, en `portal-routes.ts`; las listas, en `list-panel.ts`.
- **Pestañas que faltan**: Documentos (T-89) y Compartir (T-91). No se enseñan vacías; se añaden con una fila en `portal-routes.ts`.
- **Hasta T-89**, quien no es administrador global no tenía en el portal el historial de versiones ni el reintento de operaciones. T-89 los devuelve: en la ficha y en los avisos de Inicio.
- **T-106**: «Generación de texto» se monta en Diagnóstico › Salud, en `data-slot="text-generation"` de `diagnostics-panel.ts`.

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
- [x] Ningún aviso de un proyecto sin `read`, ni Reintentar sin `write` — `home-panel.test.mjs`, «a notice nobody can act on…»: también si el servidor lo ofreciera. `E2E-07`, sin ejecutar
- [x] La misma ficha desde Memoria, Buscar, Sesiones e Inicio — `memory-card.test.mjs` compara el texto desde Memoria, Reglas, Buscar, Sesiones y el mapa; `home-panel.test.mjs` la abre y valida desde Inicio. `E2E-09`, sin ejecutar

**Notas**:

- **Rojos observados**: `memory-card.test.mjs`, 14 de 14, y el caso de Buscar que se añadió después; `memory-panel.test.mjs`, 8 de 10 (los otros dos ya se cumplían); `home-panel.test.mjs`, 19 de 19, y luego el del paso repetido. Los campos nuevos del manifiesto se escribieron junto a su prueba, sin rojo: necesita PostgreSQL.
- **Verde**: `npm test` 335 de 335; typecheck y build sin errores; `test_portal_parity` 3 y `test_docs_bilingual` 8.
- **En el navegador, con el build y una API falsa**: Inicio lleno, tranquilo y recién estrenado, la ficha y Documentos. A 375 px no hay desplazamiento lateral en Inicio, Memorias ni la ficha. Reintentar funciona solo con teclado y el foco va al resultado.
- **Sin ejecutar**: `E2E-07-home-notices` y `E2E-09-one-memory-card`; solo se ha comprobado su sintaxis. También cambia `E2E-03-correction-authority-tombstone`, porque Retirar está ahora en la ficha. Quedan para el ensayo en Chromium de T-93. La prueba del manifiesto espera a la CI.
- **Servidor**: `GET /v1/projects/{id}/manifest` y `document_manifest` ganan `title` y `category` (nulos si el documento está retirado). Sin ellos, Documentos solo podía enseñar identificadores.
- **«Desde tu última visita»** son 24 h o 7 d desde ahora: el servidor no publica la fecha de la última visita y el portal no guarda nada en el navegador.
- **Trabajos fallidos**: con `write`, Reintentar en el propio aviso, hasta 50 cada vez; Revisar, solo para el administrador global; a quien no puede ninguna de las dos cosas no se le enseña.
- **Pruebas adaptadas**: tres esperaban que Inicio no pidiera nada; ahora admiten solo `/v1/overview`. La de texto capturado en Buscar usa un documento, porque una memoria abre la ficha. La de permisos mira los botones en la ficha, no en la lista. La de publicar un documento, en su pestaña.
- **Para T-91**: Captura ya dice si el servidor extrae hechos (CA-71). El filtro `filter=<credencial>` de Claves es el destino de Rotar.
- **Límite**: validar o corregir una memoria crea una versión nueva, y el servidor retira las memorias que había extraído de la anterior. Ya era así. Corregido en T-90: si el texto no cambia, lo extraído sigue vivo.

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

**Notas**:

**Hallazgos de la revisión independiente de `b96627b` (1 crítico, 4 importantes, 13 menores)**. Los reproducidos por la revisión se repitieron antes de tocar y se sostienen; los que solo se habían leído (1, 2, 13 a 16) tienen ahora su prueba.

- **1, crítico (validar borraba lo extraído)**: si la versión nueva dice lo mismo y no pide `generate`, las extraídas vivas se enlazan con ella en la misma transacción; si cambia el texto o se retira, se retiran como antes. Los vectores, el relleno de `admin.py` y la búsqueda comparan ese enlace y siguen valiendo; el corpus y el grafo no lo leen. Un trabajo `extract` de la versión anterior sirve mientras el texto no cambie. `GET /v1/notes/{id}/versions` gana `derived` (`total`, `validated`), y Corregir y Retirar lo avisan antes de guardar. Rojo: `test_extracted_link` (`ImportError` y `SET deleted=true` donde se esperaba el enlace) y «what was extracted from a memory is said before it goes».
- **2 (fallidos que no lo son)**: `superseded`, `destination_retired` y `extraction_disabled` no cuentan en el aviso ni se reintentan. `GET /v1/jobs?retryable=true`, con el índice parcial `jobs_failed_retryable` (esquema 19). Reintentar sigue donde acabó la tanda anterior, así que uno antiguo no queda tapado. Diagnóstico los sigue enseñando con «Fallido». Rojo: `test_migrations_additive` (`ImportError`) y «with more failures than fit in one go».
- **3, 4, 8, 9 y 13 (cifras y listas)**: la categoría no sigue a una cifra de Inicio; «En curso» incluye la lista que además espera respuesta; `GET /v1/sessions?agent_id=`; más de 20 proyectos se dice sin enviar la búsqueda; `work.own` separa las tareas propias y hay un botón para cada pestaña. Rojo: 6 pruebas de `home-panel` y `memory-panel`.
- **5, 10 y 12 (ficha y Corregir)**: ante un 409, Validar lleva a la versión nueva y conserva la evidencia escrita; Corregir la relee, conserva lo escrito y guarda encima. Un rechazo desbloquea los campos. Se conservan `source.label`, `source.sha256` (si no cambia la fuente) y `structured` (si no cambia el texto; si cambia, se avisa). Un fallo tras cerrar la ficha se dice en la página. Rojo: 7 pruebas de `memory-card`.
- **6, 7, 11, 14, 15 y 16 (avisos)**: un trabajo rechazado no para la tanda (sí 401, 403, 429 o red); un perfil sin `read` lo lee en la portada; dos clics son uno; «Ver la causa» y «Conciliar resultado» en Inicio; el foco va al estado, al título o al botón nuevo; un solo aviso para los proyectos sin captura, con elección. Rojo: 7 pruebas de `home-panel`.
- **17**: las seis guías dicen «Diagnóstico → Salud». **18**: pasa a T-94.
- **Revisión en cadena**: «Abrir la última» es ahora «Revisar una a una». Tras Validar, Corregir, Retirar o Siguiente se abre la siguiente, con «Quedan N después de esta», y al final se dice cuántas se han pasado. Rojo: 4 pruebas.
- **Verde en local**: `npm test` 362 de 362, typecheck y build; `test_portal_parity` 3 y `test_docs_bilingual` 8; listas cerradas, contrato, resumen y colecciones del servidor: 453 pruebas, 251 ejecutadas y 202 omitidas por falta de PostgreSQL; `export-contracts.py --check` sin diferencias.
- **En el navegador, con el build y una API falsa**, a 1280 y 375 px: avisos, causa, revisión completa, conflicto en Corregir y perfil sin lectura, sin desplazamiento lateral. Ahí salieron, y se corrigieron, el foco perdido tras un rechazo en Corregir, los botones de Retirar fuera de la vista y las casillas pegadas.
- **Pendiente para la CI**: todo lo que necesita PostgreSQL, que aquí no hay: el enlace de las extraídas y sus dos escrituras a la vez, el índice 19 y su plan, `retryable`, `agent_id` y `work.own`. `KAIROS_MIN_TESTS` no se ha subido: hace falta el recuento de esa ejecución.
- **Pendiente para T-93**: `E2E-07` y `E2E-09`, adaptadas a los textos nuevos y sin ejecutar (solo sintaxis).

**Hallazgos de la segunda revisión, sobre `dc024a9` (2 importantes, 4 menores)**. Los seis se sostienen.

- **I-1 (lo extraído sobrevivía a lo que se quitaba)**: sustituye la regla del hallazgo 1. Lo extraído se conserva solo si no cambian título, contenido, problema, corrección, `source`, `facts`, `structured`, `supersedes` ni ningún campo que no esté en la lista, y si `evidence` y `tags` solo crecen. Pueden cambiar el estado de validación, quien valida y la categoría. Una sola definición en el servidor, `store_ingest.keeps_extracted`, también para la extracción en espera o en curso: cada versión se compara con la anterior, porque el modelo pudo leer cualquiera de ellas. El portal la repite en `memory-card.ts`, y los dos responden a los mismos 26 casos, `docs/contracts/fixtures/extracted-memory.json`. Rojo: 13 de los 26 casos y 5 campos en la ingesta (`IngestDecisionTests`) con la regla anterior; en el portal, 3 pruebas de `memory-card`.
- **Límites de I-1**: las marcas `capture:summary` y `capture:full` no cuentan como etiqueta quitada, porque una persona no puede firmarlas y Validar las quita siempre. Con más de 50 versiones por medio, una extracción en espera se da por sustituida. Si la memoria a la que sustituía ya no existe, Validar no puede nombrarla: cambia `supersedes`, lo extraído se retira y la ficha lo dice antes.
- **I-2 (guardar encima deshacía lo ajeno)**: tras un 409, lo que la persona no tocó toma el valor de la versión nueva, y se dice qué se ha puesto al día. Lo que cambiaron los dos se queda como lo escribió, con el nombre del campo y su valor nuevo a la vista. Si la versión nueva no se puede leer, no se guarda encima. Corregir ya no rellena la categoría vacía con la del menú. Rojo: 3 pruebas de `memory-card`.
- **M-1 (foco perdido)**: el diálogo solo devuelve el foco al cerrarse si nadie lo ha puesto ya en su sitio. `boundary-dom.mjs` lanza ahora `close` después, devuelve el foco en `close()` y no lo deja en lo que ya no está. Rojo: «after Corregir the focus is in the card», con la simulación nueva y una red lenta.
- **M-2 («Ver sesiones» vacía)**: `agent_id` admite también las sesiones en las que trabajó ese agente según los 2.000 eventos más nuevos del proyecto, al menos los que cuenta Inicio. Usa `memory_events_activity`. **M-3**: `derived` deja fuera las ya sustituidas. Sus pruebas necesitan PostgreSQL: sin rojo observado.
- **M-4**: el aviso compara con la versión recién leída. Rojo: «after a conflict, the notice compares…».
- **En el navegador, con el build y una API falsa**: guardar en Corregir deja el foco en el título de la ficha; el conflicto enseña los campos y guarda la versión 5 con la validación ajena. A 375 px, sin desplazamiento lateral.
- **Verde en local**: `npm test` 391 de 392 (la que falla, «Captura says whether the server extracts facts», es de T-91 y la corrige `01bfe4d` en su rama), typecheck y build; `test_extracted_link` 7 ejecutadas y 10 omitidas; `export-contracts.py --check` sin diferencias; `test_docs_bilingual` 8.
- **Pendiente para la CI**: `ExtractedLinkTests` (2 pruebas nuevas), la de sesiones por agente en `test_overview` y en `test_portal_collections`, y `derived`.

**CI de los arreglos · 2026-12-24**: `46bced7`, run 51586959329, 6 de 6 en verde; servidor, 3.005 pruebas, 0 fallos y 0 omitidas. La anterior (`9d6d5e8`) dio 2 fallos de las pruebas: una seguía la regla antigua y otra atendía una cola compartida con tope de 50 trabajos. Dos revisiones independientes: la primera, 1 crítico y 4 importantes; la segunda, 2 importantes y 4 menores. Todos corregidos. El criterio se marca al subir el mínimo de pruebas con el recuento del portal completo.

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
- [x] Compartir, cambiar nivel, quitar y transferir con el efecto de CA-11 y CA-12 — el portal: `members-panel.test.mjs`, 14 pruebas con una API simulada. El efecto en el servidor ya estaba y no cambia: `MemberTests` y `ProjectOwnerTests` (`test_access_authz.py`) y `test_revocation_matrix.py`. Los dos juntos solo los recorre `E2E-06`, sin ejecutar

**Notas**: 10 h de K7 + 8 h de K0-b (P3 3).

- **Rojos observados**: 25 de 25 antes de escribir los paneles: `members-panel` 14, Captura 5, Claves 1, Conectar agente 4 y la pestaña en `portal-routes` 1. Después, el del resultado de «Copiar», que salió al mirar la página.
- **Pruebas adaptadas**: con un proyecto elegido en el menú, Captura ya no enseña el formulario de otro (antes lo hacía sin decirlo); el aviso dice «Este servidor no extrae hechos»; Claves pide `?project_id=`. El commit de Captura (`9783ece`) dejó en rojo la prueba de ese aviso en `home-panel`; la corrige `01bfe4d`.
- **Sin cambios en el servidor ni en el contrato.** El cliente del portal acepta ahora un 204, da su propia espera a `/v1/users/lookup` (su límite de 15 minutos habría parado todo el portal) y dice los errores de miembros y transferencia.
- **Decisiones que DC-11 no fija**: Compartir solo aparece a quien administra algún proyecto o tiene una oferta; se confirma solo lo que quita permisos; el proyecto se ofrece a alguien que ya tiene acceso, y un administrador global puede ofrecérselo a sí mismo; quitar el acceso a quien tiene la oferta la retira antes, porque el servidor la conserva y podría aceptarla; añadir a quien ya está no cambia su nivel, lleva a su fila.
- **Lo que la API no permite**: quien no administra no puede ver con quién comparte ni salir (403); Captura le dice su acceso y a quién pedírselo. Quien recibe una oferta ve el identificador del proyecto, no quién lo ofrece: la API solo da un identificador de usuario. A quien administra no se le baja el nivel: hay que quitarle el acceso y volver a dárselo.
- **Órdenes de Conectar agente**: contrastadas con `docs/install.md`, `docs/identity.md` y el README, `getting-started.md` y `sync.md` de `kairos-mem` 1.5.0. No se ha ejecutado ninguna aquí. Cursor sigue sin probar y la página lo dice. La versión está escrita en `agent-panel.ts`: se cambia con cada publicación de `kairos-mem`.
- **En el navegador, con el build y una API falsa**, a 1280 y 375 px: dar acceso y su error, bajar un nivel, ofrecer, ver la oferta en Inicio, aceptar, salir, extraer lo parado, Claves, y Cursor sin navegador; sin desplazamiento lateral y con el foco en el resultado. Ahí salieron, y se corrigieron, «Quitar acceso» antes que el nivel, las insignias y los botones pegados, las órdenes cortadas en el móvil y el resultado de «Copiar» fuera de la vista.
- **Verde en local**: `npm test` 387 de 387 (eran 362), typecheck y build; `test_portal_parity` 3 y `test_docs_bilingual` 8.
- **Pendiente para T-93**: `E2E-06` y la parte de `E2E-11`, escritas y sin ejecutar (solo sintaxis), y `keys_flow`, adaptado a lo plegado. **Para T-92**: enseñar la casilla de consentimiento solo con contenido completo.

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
- [ ] Pruebas en los dos niveles — escritas en los dos. DOM en verde: `sessions-panel` 3, `work-board` 15, `project-panel` 7 y `rules-import` 6. Chromium sin ejecutar: `portal_details_flow` y `member_exit_flow` de `e2e_portal.py`. Se marca cuando pasen
- [x] Archivar no borra filas — `ArchiveStatementsTests` (`test_work_archive.py`): la orden solo pone o quita la fecha, y ningún módulo del servicio borra de las tablas de listas. El recuento de filas antes y después, en `WorkArchiveTests`, necesita PostgreSQL y lo ejecuta la CI

**Notas**: añadidos a la tarea: retirar la oferta en el servidor, salir de un proyecto, código de los rechazos MCP, refuerzo de los scripts del operador y versión recomendada de `kairos-mem` en un solo sitio.

- **Rojos observados**: sesiones, servidor sin módulo y portal 3 de 3; «Última edición», servidor sin función y portal 1 de 15 (enseñaba el identificador); casilla 1 de 7; importar, sin módulo; archivar, servidor 3 de 4 y portal 3 de 14; oferta y salida, servidor 5 de 8 y portal 3 de 21; códigos MCP, sin módulo y luego 6 pruebas; scripts 4 de 4; versión 2 de 5.
- **Sesiones** (`session_headings.py`): el título es el de la última memoria viva y, si no hay otra, el resumen automático; las iniciativas salen de las etiquetas `iniciativa:` (tres como mucho) o del resumen. Mira las 100 memorias más recientes de cada sesión y solo en la lista paginada: `GET /v1/sessions` sin parámetros no cambia. El identificador queda como dato secundario.
- **«Última edición»**: esquema **versión 20**, columna nueva y opcional `team_work_lists.updated_credential`. Guarda el tipo y el nombre de la credencial, no una referencia, porque los tokens caducados se purgan. Lo editado antes no dice con qué. Solo en las listas de equipo: las propias son de una persona.
- **Archivar**: `POST …/work-state/archive` y `…/team-work/archive`, con lectura y escritura, también con la captura apagada. Escribir en una lista archivada la recupera. Lo archivado no sale en lecturas, búsqueda ni brief, pero pedirlo por su nombre lo devuelve con `archived_at`; sigue contando en las cuotas. No hay herramienta MCP nueva.
- **Importar reglas** (`rules-import.ts`): cada punto de una lista es una regla y un apartado sin lista es una; se guardan sin validar; lo ya guardado (se miran las 500 primeras) sale sin marcar; 256 KiB y 100 reglas como mucho. Sin cambios en el servidor.
- **Casilla**: solo existe con contenido completo, y sin marcarla no se guarda. Lo segundo falló un momento con la casilla quitada; lo detectó una prueba de `memory-portal` y lo corrige `e1d0254`.
- **Oferta y salida**: quitar el acceso, o sustituir los permisos de una persona dejando fuera el proyecto, retira su oferta en la misma transacción y con su evento. Desactivar la cuenta ya lo hacía. Bajar el nivel no la retira: la persona sigue dentro y quien ofrece la mantiene. Salir es solo para el acceso propio, con sesión; el propietario recibe 409 y una clave, 403.
- **Códigos MCP**: `_meta["kairos/code"]` en los resultados con `isError`, en las dos puertas. Los textos y `docs/contracts/kairos-mcp.json` no cambian.
- **En el navegador, con una API falsa**, a 1280 y 375 px: tarjetas de sesión, archivar y recuperar, importar con una regla rechazada, casilla, salir de un proyecto y oferta con nombre; sin desplazamiento lateral. Ahí salió, y se corrigió, el botón «Archivar» desalineado.
- **Verde en local**: `npm test` 403 de 403 (eran 387), typecheck y build; `mcp/tests` 194; `test_portal_parity` 3, `test_docs_bilingual` 8 y `test_operator_programs` 4; contrato comprobado con `export-contracts.py --check`.
- **Pendiente**: en la CI, las pruebas con PostgreSQL (versión 20, archivar, títulos de sesión) y las que necesitan `pglast`; para T-93, los dos flujos de Chromium.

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
- **Archivos**: `docs/manual.md`, `docs/identity.md`, `scripts/tests/test_portal_parity.py`, `scripts/tests/test_manual_sections.py`, y las guías con nombres del menú antiguo (abajo)
- **Cubre (tests)**: M-03
- **Verificación**:
  - `SCRIPTS -p test_portal_parity.py` → `OK`
  - `SCRIPTS -p test_manual_sections.py` → `OK`

**Criterios de aceptación**
- [ ] Ya no menciona Observaciones como vista ni los contadores de Buscar
- [ ] Ninguna guía envía a un nombre del menú antiguo («Configuración → …», «Tokens y claves», «Observaciones», «Operaciones», «Actividad» o «Historia» como entradas)

**Alcance añadido en T-90 (hallazgo 18 de la revisión)**, cada fichero en inglés y en español: `docs/manual`, `docs/install`, `docs/server-install`, `docs/configuration`, `docs/identity`, `docs/operations`, `docs/operations-access`, `docs/operations-troubleshooting`, `docs/operations-upgrade`, `README` y `packaging/standalone/README`. En las secciones que hablan de una versión anterior del portal, el nombre de entonces es correcto. En `operations-troubleshooting`, «Trabajos fallidos» debe decir también que quien no es administrador global ve la causa en Inicio.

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
- [x] La API no escribe nunca `provider` ni `settings`; solo el trabajo `reconfigure` — una vez sellados (en el alta los escribe el asistente, como antes). Evidencia: `test_a_change_waits_for_the_job_and_the_api_writes_neither_volume`, `test_only_the_setup_writes_the_provider_volume_and_inference_reads_it`
- [x] Tras reconfigurar, `sealed()` es verdadero y el cambio se aplica al reiniciar — ensayo en Docker del 2026-12-24 sobre `b96627b`: tras `reconfigure`, `sealed()` verdadero, ficheros de root en solo lectura y la API sin permiso de escritura; API y worker se reinician solos y el panel enseña lo nuevo.
- [x] La clave no aparece en la respuesta, el registro ni la auditoría; un usuario no admin recibe 403 — evidencia: `test_the_panel_sees_what_is_in_use_and_whether_there_is_a_key_never_the_key`, `test_only_the_global_administrator_with_a_session_reads_asks_or_cancels`, `test_a_wrong_change_is_refused_and_a_key_is_never_accepted_nor_kept` (con PostgreSQL) y las de `ReconfigureTests`, que buscan la clave en toda la salida del trabajo
- [x] El ensayo del paquete cubre activar la extracción tras el alta — mismo ensayo: con la extracción activada después del alta, `extract` termina en 3-7 s y la memoria aparece al buscar.

**Notas**: Pedido por el usuario el 2026-12-17: hoy el LLM solo se configura en el alta, porque el sellado de T-100 de access-control deja los volúmenes en solo lectura y no hay procedimiento posterior.

**Implementación (2026-12-24, rama `feat/portal-h4-llm`)**:
- Rojo observado: `test_generation` → `ImportError: cannot import name 'generation'`; `test_standalone_*.py` → 113 pruebas, 8 fallos y 13 errores; `generation-panel.test.mjs` → 8 de 8 con `ENOENT`; `test_portal_parity` → 2 fallos hasta completar la tabla de `docs/identity*.md`; `test_ci_workflow.py` → 1 error, regresión de este cambio (cargaba `first_run.py` sin `memory_platform`), corregida.
- La petición del portal es un evento de auditoría sin clave (`generation.requested|cancelled|applied`): sin migración. El operador la aplica con `docker compose run --rm reconfigure`, que la valida otra vez, la confirma y pide la clave por la terminal.
- El único paso que cambia la instalación es el renombrado de `installed.json`. API y worker lo vigilan y terminan solos; los arranca `restart: unless-stopped`. Ningún contenedor tiene el socket de Docker.
- Verde en local (Windows): `test_standalone_*.py` 113 (9 omitidas), `web` 251, typecheck, `test_portal_parity` 3, `test_docs_bilingual` 8, `test_ci_workflow` 54. Servidor con PostgreSQL: 17 ejecutadas y 1 fallo de la propia prueba (`…Z` frente a `+00:00`), corregido y **no repetido** con PostgreSQL.
- Pendiente, por falta de disco para usar Docker: el criterio 2 (`sealed()` real con root y reinicio real; en las pruebas están simulados), el criterio 4 (el ensayo no se ha ampliado ni ejecutado), la `SUITE` con PostgreSQL y la comparación del contrato en `python:3.13` (se exportó con el Python 3.13 local).
- Límites: no se detecta un nombre público que resuelva a una dirección interna; la poda de auditoría (365 días) borra una petición tan antigua.
- Falta montar el panel en Diagnóstico (`diagnostics-panel.ts` es de otra rama).

**fix1 (2026-12-24), tras la CI de `e371e4e` (2.967 pruebas, 3 fallos) y una revisión independiente (0 críticos, 1 importante, 10 menores)**:
- Los hallazgos se reprodujeron antes de tocar. Rojo: `test_standalone_first_run` 17 errores de 105; `test_generation` y `test_redaction_routes`, fallos en los filtros de dirección y de clave, en el cierre de peticiones y en la tabla de redacción; `generation-panel` 1 de 8.
- CI: el identificador se valida tras el rol y antes de mirar el despliegue (422 `invalid_id`); el POST está en `TEXT_WRITES`, con una prueba que pega claves en el modelo y la dirección; las rutas y la consola tienen funciones distintas, y pedir o retirar comprueba el rol otra vez con la fila del administrador bloqueada.
- Importante: `reconfigure` distingue un cambio cortado que se terminó de uno que se descartó, lo dice y sigue con las preguntas.
- Menores: una petición hecha mientras se aplica otra sigue pendiente (`seen`); un cambio cortado ya en uso se anota una sola vez en la auditoría; filtro de direcciones con la lista cerrada de servicios (una prueba la compara con `stack.py`), nombres de Docker e IPv4 dentro de IPv6; claves pegadas rechazadas; `-` quita la clave de un servidor propio; PowerShell y tiempo real del reinicio en las guías; error de carga anunciado; DC-18 en `design.md`.
- Verde en local: `test_standalone_*.py` 118 (9 omitidas), `web` 251, typecheck, `test_portal_parity` 3, `test_docs_bilingual` 8, `test_ci_workflow` 54 y 13 ficheros del servidor (listas cerradas, contrato, redacción) 273, 102 omitidas sin PostgreSQL. Las pruebas con PostgreSQL de este fix, entre ellas la carrera de quien pierde el rol, **no se han ejecutado**: quedan para la CI.
- Límites nuevos: una clave sin prefijo conocido y de menos de 32 caracteres seguidos no se distingue de un modelo, y una de 32 o más en la dirección no se distingue del identificador de una cuenta. Un cambio cortado que termina `seal` no se anota hasta el siguiente `reconfigure`.

**Ensayo en Docker · 2026-12-24 (`b96627b`)**: 11 cambios de modelo sin un solo 502 en `/mcp`, también con API, worker y MCP intercambiando su dirección. Cortes con `docker kill` antes de cada uno de los 15 pasos: siempre queda una configuración entera y sellada. La clave, con 0 apariciones en registros, `docker inspect`, `pg_dumpall`, ficheros de PostgreSQL y 1.639 respuestas de la API. 25 direcciones no admitidas dan 422. Actualización desde la 0.7.0 y vuelta, con modelo, clave y datos conservados. La API deja de responder entre 30 y 65 s en cada cambio, medidos con el equipo cargado.

**Límites**: si `reconfigure` se corta entre los pasos 7 y 13 y se vuelve a la 0.7.0 sin repetirlo, la extracción falla hasta repetirlo (se documenta en T-94). Sin probar: OpenAI, Anthropic y OpenCode reales, Linux nativo, Portainer y el panel en un navegador. El Compose de la 0.7.0 se generó desde su etiqueta.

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

# Historial de ejecución — identity-oauth

## Archivado 2026-12-18 — T-03 · Notas (bytes sin cambios)

SHA-256 del bloque: `e102d764996ee9abc94006303bceff8f3364890257925f4e88a5e3b39c45bf07`.

**Notas**: Patrón: `server/memory_platform/tests/test_abstention.py`.
Preparado (sin medir): `default_abstention.py` y su test en el banco; el informe gana `default_abstention` y la ejecución imprime `DEFAULT_ABSTENTION_RESULT {json}` (recall@5/10 y MRR de `search` y `context` con la abstención por defecto apagada y encendida, abstención correcta y falsa, `recall_drops` y la consulta «Pinterest permisos»). Comando de medición (el usuario lo ejecuta; Docker no lo ejecuta el implementador): `docker build -f server/memory_platform/Dockerfile --target retrieval-eval --progress=plain .` y copiar de la salida la línea `DEFAULT_ABSTENTION_RESULT`. Falta anotar cifras y decisión en «Valores medidos» de `improvement-plan.md`.

## Archivado 2026-12-18 — T-04 · Notas (bytes sin cambios)

SHA-256 del bloque: `038355e73ed29ae45f6714256128ad932893e076769e769534fa5ed05fe952c8`.

**Notas**: 3 h vienen de K5 (contrato) y 2 h de K7 (lista de CA-70): se adelantan, no se añaden.
- TDD n/a: solo documento; la prueba contra el servidor aislado es T-71 (CA-48).
- usage-meter: `{"inicio": "2026-12-16T19:12:52Z", "fin": "2026-12-16T19:18:59Z", "fuente": "estimado", "tokens_reales": null}` (sin transcripciones; tokens no medidos).
- Puerta T-01 (2026-12-16): `grep -n "^estado:" docs/roadmap/2026-11-19-access-control/spec.md` → `4:estado: aprobada` (no `implementada`); `git merge-base --is-ancestor origin/main HEAD` → exit 0, `origin/main` = `6d8590b`. Access-control no está cerrada: el documento está hecho, pero T-04 sigue `en-progreso` hasta que T-01 cierre. No toca `store_auth.py`, `store_access.py` ni `auth.py`.
- Verificación (2026-12-16): `python -c "import json;json.load(open('docs/contracts/kairos-oauth-clients.examples.json'))"` → exit 0. Lectura: §1-§13 cubren los once puntos de DC-13; 38 ejemplos (tras la corrección) con `id` único y sección existente; `docs/integration.md` «Predicados estructurales, versión 1» con los seis de CA-70.
- Decisiones del borrador (para la revisión de fase): (1) custom-agents usa `status` y `call`, no `token` (CA-73, `b140fcb`); (2) `resource` sigue DC-06 (autorización: falta → `invalid_request`, ajeno → `invalid_target`; `/oauth/token`: distinto de la concesión → `invalid_grant`, ajeno → `invalid_target`); (3) el «uso previsto» de cada predicado y la regla «una versión nueva solo añade predicados» son propuesta mía, a confirmar con custom-agents; (4) el formato de los ejemplos (`variable`, `match`, `absent`, `body_subset`) es propuesta para el test de T-71.
- Corrección 2026-12-16 (custom-agents, kairos-mem): solo `kairos-mem` es cliente propio (`custom-agents` → `invalid_client`); un login, `resource=<url>`; `status` con `permissions`, `features`, `kind`; 404/403 → exit 7; predicados sin negociación; §12 Kairos → kairos-mem → custom-agents. Decisión: loopback con ruta idéntica (`/callback`) y puerto libre, no «cualquier ruta» (RFC 9700).
- fix1 Parte Y (2026-12-17, revisión B+C): contrato alineado con CA-78 (login opcional, `logged_in:false` normal, 401/caducado sigue en local, la cola conserva lo pendiente, sincronizar pide `read write`), CA-74, CA-80 (`validate` y permiso de borrado, hoy `write`), CA-81 (proveedor de memoria de `daycry/kairos-mem` `contracts/memory/v1/`, commit `0e3496a`; claude-mem alternativo; `redaction-cases.json` lo vendoriza custom-agents directo de Kairos) e I2 (403 por `key.scopes` = salida 6 `insufficient_scope`, no 7). m3: se adopta lo fijado por `kairos-mem` (`contracts/cli/v1/`, `"contract": "1"` cadena) y se alinea `design.md`. Ejemplos nuevos: `auth-me-no-temporal-projection`, `project-access-lost-not-found`, `project-access-lost-forbidden` (41 en total, JSON válido).

## Archivado 2026-12-18 — T-06 · Notas (bytes sin cambios)

SHA-256 del bloque: `95cb1cd7ecb81dd21c7d531f6d1e1390c2751a5b85821840ba032c5fb0e6c599`.

**Notas**: Patrón: `server/memory_platform/tests/test_contract_additive.py:42-120`. Incluye 8 h base sobre la evaluación (diseño DC-09).
- TDD: `RED: test_contract_rule (ImportError: cannot import name 'contract_rule' from 'memory_platform.tests') falló · 2026-12-17`; verde con `PYTHONPATH=server python3 -m unittest memory_platform.tests.test_contract_rule` → 25 tests OK.
- Alcance: la lógica pura vive en `contract_rule.py` (sin `psycopg`, `fastapi` ni app) y se prueba en `test_contract_rule.py`; `test_contract_additive.py` la importa. Los dos ficheros nuevos se añaden a `Archivos` por necesidad (la tarea pedía poder probar sin base de datos).
- Mutantes: la regla antigua queda como oráculo en `test_contract_rule.py`. Sobre `6d8590b`: MCP 4899 daños (clave quitada, elemento de lista quitado, escalar cambiado), todos detectados por la antigua y por la nueva (0 fallos); OpenAPI 7296, igual (0 fallos).
- Controles retirados uno a uno en `contract_rule.py` (F1, F2, F3, F4, F5, G2, G3, G5 apertura y prefijo, G6 espacios, G7, registro, dirección `both`): cada retirada pone en rojo al menos una prueba. F6, G1 y el orden de parámetros tienen una segunda barrera (nombres/longitud y comparación del nodo), así que retirar solo uno no se nota: es defensa en profundidad.
- Registro `contract_growth.json`: `semantic_budget_ms` (search, context), `abstain` (search), `payload.structured` (`*`) y `x-kairos-endpoint` (`*`). Los G3 (alias) se declaran con `alias`/`original` en T-07.
- Decisiones: (1) una salida sin describir (`{}`) puede pasar a describirse (`/v1/auth/me` 200 gana un `$ref`); (2) `headers` y `content` nuevos en una respuesta son G4; (3) una sección nueva en la raíz de un contrato no cuenta (`result_schemas`, `x-kairos-translation` frente a `6008da0`); (4) la línea base `6d8590b` es idéntica a `docs/contracts` salvo los documentos OAuth, así que solo prueba la regla contra sí misma; las otras dos bases prueban el crecimiento real.
- Verificación: `test_contract_additive.py` no carga aquí (falta `fastapi`/`psycopg`); sus pruebas del contrato se ejecutaron con los módulos pesados simulados y el exportador sustituido por `docs/contracts` (13 de 15 OK; los 2 fallos son de `models`/`retrieval` simulados). La suite completa y `CONTRACT` los ejecuta el usuario en Docker. `scripts.tests.test_ci_workflow.ContractsJobTests` → 4 OK.
- fix1 (revisión de fase, lentes B y C): 9 controles sin prueba cubiertos (B1: `requestBody` obligatorio, clave nueva en operación, claves nuevas de ruta, sección nueva de `components`, enum de herramienta sin registro, `headers`/`content` en entrada, `1` frente a `True`, `x-otro`, registro mal formado), cada uno rojo al retirarlo; B2 en una herramienta hasta `description`/`deprecated`/`examples` exigen entrada del registro (el original de un alias lo recibe de su G3); B3 `x-kairos-aliases` = entradas G3 y `x-kairos-alias-required` = `required` de la base; B4 claves nuevas en la raíz del OpenAPI y de ruta se comparan (`security`, `servers`: F3); B6 el parche del 422 comprueba el valor que quita. 39 pruebas OK; 17 mutantes, 17 en rojo. Una clave `summary` nueva de ruta sigue siendo F3 (como antes).

## Archivado 2026-12-23 — T-02 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `f4cb2ab80ba93b79adf7778148801f5f10df590afe95db72b66eaa1513746833`.

**Notas**: Patrón: `scripts/measure-scrypt.py` y su test (access-control T-01).
- **Changelog**: Nueva herramienta de medición del coste y el beneficio de los índices candidatos de la versión 16 sobre un PostgreSQL desechable.
- **Medición real (código listo 2026-12-17, sin ejecutar)**: `python scripts/measure-v16-indexes.py > v16-indexes.json` (por defecto 1 M memorias, 2 M trabajos, 200 k sesiones; `--reps 30`; contenedor `kairos-oauth-idx-<hex>` con `--network=none`, retirado siempre). En pequeño: `--memories 20000 --jobs 40000 --sessions 4000 --reps 5`. Con el JSON hay que rellenar la tabla «Valores medidos» del plan (criterio de entrada: todas las consultas del candidato de > 50 ms a < 10 ms de p95 y `CREATE INDEX` ≤ 60 s).


RED: `scripts/tests/test_measure_v16_indexes.py` falló con FileNotFoundError: scripts/measure-v16-indexes.py no existe (18 errores) · 2026-12-17.

**Medición · 2026-12-17** Pasada pequeña (20 k/40 k/4 k) y completa (1 M/2 M/200 k, 30 repeticiones) con `python scripts/measure-v16-indexes.py`, un contenedor `kairos-oauth-idx-*` cada vez y retirado al acabar (contenedores e imágenes `kairos-oauth-idx` a 0). Entran 3 de 5 candidatos; resultados y decisión en «Valores medidos» del plan y en `measurements/v16-indexes.json`.

**fix1 de la revisión B+C (2026-12-17, I1, m4, m5)**: `measure-v16-indexes.py` reescribe A1, A2 y A3 según DC-11: A1 sale de `jobs` (pendiente más antiguo, decisión), de `events` (actividad desde `since` por agente, con el `memory_events_activity` existente, informativa) y de los recuentos por estado de trabajos y de validación de `/v1/overview` (informativos, con su mejor candidato o la razón de que no haya); A2 mide `order=recent` con y sin `since`; A3, `validation_status=` y `state=`. Se retira `A1_memories_since`. La siembra reparte las filas en `--span-days` (730 por defecto), añade un evento por memoria (`--events`) y acaba con `VACUUM ANALYZE`. Cada candidato queda atado a las consultas de DC-05. `remove_image` comprueba `rmi`; un `--suffix` con contenedor o imagen existentes se rechaza antes de tocar nada. **La decisión de «Valores medidos» sobre `memory_items (project_id, occurred_at, id)` (rechazado) no se sostiene con la medición anterior: hay que repetirla con este script** (Docker lo ejecuta el orquestador). 12 pruebas nuevas en `test_measure_v16_indexes.py` (30 en total, OK).

**Medición repetida · 2026-12-17** Tras el fix1 de la revisión (`ca898a9`): entran 4 de 5 (no entra `sessions`); la primera pasada queda sustituida. Los recuentos de `/v1/overview` no tienen índice que los arregle: anotado como riesgo para H4 en «Valores medidos».

## Archivado 2026-12-23 — T-07 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `69e7e35b3b2598f0d1a4f706f971aba864aa06d1141028cacfa4a41826b01f0a`.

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

## Archivado 2026-12-23 — T-09 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `77f4a88d5b23fb64bf13ab22e0c2fb6f9b3bd8bd5d83a926c78cd1a563c65527`.

**Notas**: Patrón: `mcp/kairos_mcp/translate.py:166-174,218-222`.

**Notas · 2026-12-17** T-09 (commit 73050d7). `shape_result` (translate.py): a `-> str` tool whose compact text fits gives structuredContent `{**objeto (con untrusted/warning donde ya se envuelve), 'result': texto}`; `result` se pone al final y gana sobre un campo homonimo; pasado el presupuesto, o en `important_workflow` (PLAIN, sin objeto), solo `{result: texto}`. Son 21 TEXT + important_workflow = 22. Exportador: `with_output_fields` anade `untrusted` (boolean) y `warning` (string) opcionales al `outputSchema` de las herramientas que se envuelven (lectura o `untrusted`); `/v1` no tiene modelo de respuesta para estas rutas (OpenAPI `{}`), por eso no hay mas campos. `result` sigue required. La regla compatible() lo acepta sin entradas nuevas en contract_growth.json (el outputSchema se compara como salida, G7). Ambos kairos-mcp.json regenerados a mano con la misma logica (CRLF, sort_keys) porque aqui no hay psycopg: iguales byte a byte. Tests: StructuredContentTests en test_untrusted.py (rojo 21 fallos -> verde); support.Result.data() reconoce ahora `result == text`; t42/t43 ajustados. MCPT: untrusted, tools_list, contract_identity, t41-t44, review2-5, robustness OK. test_review1 falla 18 (mensaje de alias project/project_id vs mensaje del SDK): ajeno a T-09 (T-07), no tocado. Pendiente en Docker: exportar con `python scripts/export-contracts.py` y comprobar que no cambia los dos JSON; la prueba de servidor "un modelo de respuesta no tiene campo `result` propio" (DC-09) no esta hecha: models.py era de B.

**Notas fix1 (paridad) · 2026-12-17** # T-09 fix1 (commit 2a09d95)  Causa: dos cosas. 1. Los decodificadores de las pruebas (`chain_services.ChainSession.call`, `test_chain_review1.data`, `test_chain_smoke.parsed`, `test_tool_endpoint_parity.tool`) solo parseaban el texto si `structuredContent == {result}`. Con T-09 kairos-mcp da `{...objeto, result}` y devolvian el dict con la clave `result` (de ahi los 7 fallos de cadena: la comparacion `first == recovered` y la de `all(result == results[0])` mezclaban objeto y texto). 2. El MCP interno seguia dando `{result}`, asi que no habia paridad (DC-09).  Cambios: - `server/memory_platform/mcp.py`: `structured_objects(server)` envuelve `call_tool` del gestor (tras `install_aliases`). Para una herramienta `-> str` (`fn_metadata.wrap_output`) cuyo texto es JSON objeto y no termina en TRUNCATION: `{**objeto, 'result': texto}` (envoltorio untrusted/warning ya esta en el texto, `result` al final). Texto cortado o no JSON (`important_workflow`): solo `{result}`. Las herramientas dict (projects, search...) no se tocan. - `chain_harness.tool_data(result)`: decodificador unico (parsea el texto si `result == texto`). Lo usan los cuatro sitios de arriba. - `test_chain_review1.test_query_corpus_carries_the_untrusted_envelope_in_both_mcps`: ademas exige `structuredContent` identico en las dos procedencias (comprobacion nueva, no verificada sin PostgreSQL: si falla, es por orden de claves / texto distinto entre MCPs). - `tests/test_mcp_structured.py` (sin PostgreSQL, 7 pruebas verdes): objeto+envoltorio+result al final, escritura sin envoltorio, `result` del servidor no sustituye, corte por presupuesto, important_workflow, dict intacto, y DC-09 «ningun modelo de respuesta de /v1 (OpenAPI exportado) tiene un campo `result`».  Determinismo concurrente: el texto `result` es JSON compacto del mismo dict; con el decodificador el test compara objetos parseados, sin depender de orden ni del texto.  PENDIENTE, fuera de mi alcance (no toque `test_api.py`): - `server/memory_platform/tests/test_api.py` ~l.280-286 (`ParityEndpointTests.tool`) lee el MCP interno con el mismo decodificador viejo; ahora devolveria el dict con `result` y `assertSame`/`assertEqual(... self.tool(...))` fallarian (get_observations, observation_search/context, team_search, query_corpus...). Cambio de una linea: sustituir el cuerpo tras `self.assertFalse(result.get('isError'), result)` por `return tool_data(result)` con `from memory_platform.tests.chain_harness import tool_data`. - Los `corpus_answer`/`corpus_answer_status` traen un campo `result` propio en su respuesta (`corpus_answers.py:169`), pero `/v1` no los declara en un modelo (el OpenAPI no lo muestra): la prueba DC-09 no lo detecta; en el contenido estructurado `result` es el texto (el campo sigue en el texto). Decision de diseno por si se quiere renombrar.  Ejecutado local: test_mcp, test_contract_rule, test_contract_additive, test_mcp_structured: 90 OK. Las de cadena con PostgreSQL no se han podido ejecutar.

**Notas fix1 Y · 2026-12-17** # fix1 fase 3, parte Y (MCP)  - B1: un objeto con `result` propio da solo `{result: texto}` en el MCP interno (`mcp.py: structured_objects`) y en kairos-mcp (`translate.py: shape_result`). Guardas: objeto real de `CorpusAnswers._public`, y valores con `result` en herramientas TEXT. Excepcion anotada en design.md DC-09. - B2: `memory_platform.mcp.with_output_fields` es la unica funcion; la usan el MCP interno (`publish_output_fields`) y el exportador. `tools/list` interno == contrato exportado == kairos-mcp (prueba nueva en ToolsListIdentityTests). El contrato exportado NO cambia (ya llevaba untrusted/warning). DECISION PENDIENTE: `additionalProperties: true` se probo y la regla de DC-09 (F2, "new constraint or key" en el outputSchema) lo rechaza; no se escribe (true es el valor por defecto). Para declararlo habria que ampliar la regla/registro. - B3: `same_value` / `_same` iterativos (pila), tipo estricto por nivel, mismas claves y longitud; sin recursion (5000 niveles). - Duplicacion: `UNTRUSTED_WRITES` (query_corpus) en mcp.py refleja `untrusted` del endpoint; la prueba de igualdad entre procedencias lo guarda. - Pendiente Docker: nada. kairos-mem / custom-agents: nada (contrato exportado sin cambios; cambia solo el structuredContent de corpus_answer*). - `docs/contracts/memory-platform.openapi.json` y `redaction-cases.json` aparecen modificados por la parte X, no por Y.

**Cierre · 2026-12-18** Commits `73050d7`, `2a09d95`, `398d5e4`, `fc5acc0`, `2c12246`, `5443126`. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-10 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `9beef01584be003a804c5987c34e7037514e921b11489aa8577b681edf6c7ecd`.

**Notas**: Patrón: `server/memory_platform/app.py:477` y `limits.py:50`. El aviso del portal va en T-91.

**Notas · 2026-12-17** T-10 (commit 8529a5a, rama feat/oauth-identity)  Changelog: `search` y `context` informan de la `confidence` de la mejor coincidencia semántica; la política de captura muestra el estado de la extracción y un admin puede reprocesar los trabajos que quedaron desactivados.  Qué se hizo - `confidence` opcional en `search` y `context` (`retrieval.py::_confidence`, `models.Confidence`): `{score (4 decimales), model, threshold?, low?}`. Solo con capa semántica completa y con candidato (no con capa apagada, degradada, truncada ni sin candidatos). Se calcula siempre; la abstención sigue como antes: `abstain: true` o `MEMORY_ABSTAIN_DEFAULT`, apagada por defecto (decisión de T-03). `context` no tiene `abstain` propio (no se añadió: habría hecho crecer su inputSchema). - `GET .../capture-policy` gana `extraction: {server_enabled, pending_jobs, disabled_jobs}` (requerido en la salida). `pending_jobs` = `extract` en `pending`, `running` o `unknown`; `disabled_jobs` = `extract` `failed` con `error_code='extraction_disabled'`. Lo ve también la herramienta MCP `capture_policy` (misma función de la tienda). - `POST /v1/projects/{id}/extraction/reprocess` (`operation_id` `kairos_extraction_reprocess`, clase `write`, `admin` del proyecto): un solo `UPDATE` de los `extract` `failed`/`extraction_disabled` del proyecto a `pending` (`error_code` NULL, `attempts` 0 porque el proveedor nunca corrió, `available_at` ahora). Devuelve `{project_id, reprocessed}`; 409 con la extracción apagada en el servidor (tras comprobar el permiso); idempotente; audita `extraction.reprocessed` solo si revivió algo. - Función de módulo `store_jobs.reprocess_extraction(store, actor, project_id)`, no método de `Store`: `store_surface.json` no cambia. - Contratos regenerados a mano con los modelos pydantic (no hay fastapi/psycopg local): `docs/contracts/memory-platform.openapi.json` (Confidence, ExtractionStatus, ExtractionReprocess, CapturePolicy, SearchResult, ruta nueva) y `result_schemas.search` de las dos copias `kairos-mcp.json` (idénticas, CRLF, `sort_keys`). `compatible()` contra las tres líneas base da `[]`; no hace falta entrada en `contract_growth.json`. `mcp-tool-permissions.json` no cambia (no hay herramienta nueva ni permisos nuevos).  Archivos fuera de la lista de T-10 (añadir a su `Archivos`) - `server/memory_platform/store_auth.py` (capture_policy) y `store_jobs.py` (reprocess_extraction). - Tests: `test_confidence.py` (nuevo, sin BD ni fastapi), `test_api.py`, `test_mcp_write.py`, `test_capabilities.py` (NOT_ACCESS), `test_redaction_routes.py` (NO_TEXT_WRITES), `test_contract_additive.py`, `retrieval_eval/test_default_abstention.py` (solo un comentario). - `mcp/contract/kairos-mcp.json`. - No se tocó `worker.py` ni `test_abstention.py` más allá de un ajuste (ver abajo): el worker ya falla con `extraction_disabled`.  Rojo y verde - Rojo: `test_confidence` 8 errores de 10 (KeyError 'confidence') antes de implementar. - Verde local: `test_confidence` 10/10, `retrieval_eval.test_default_abstention` 7/7, `test_contract_rule` y `test_tool_permissions` OK; `compatible()` de los dos contratos exportados contra las tres líneas base: `[]`. - `test_abstention.py` cambió una aserción: la respuesta sin `abstain` ya no es idéntica con y sin umbral, porque `confidence` incluye el umbral; se compara sin `confidence`.  Pendiente en Docker (no ejecutable aquí: faltan psycopg y fastapi) - SUITE completa; en concreto `test_ingest_extract_switch` (ExtractionStatusTests, ExtractionReprocessTests), `test_api.ParityEndpointTests.test_extraction_reprocess_*` y `test_capture_policy_endpoint_returns_what_the_tool_returns`, `test_mcp_write`, `test_limits` (RouteClassTableTests: la ruta nueva), `test_capabilities`, `test_redaction_routes`, `test_contract_additive` (incluye que el exportador reproduzca byte a byte mis ficheros a mano: `python scripts/export-contracts.py` y `git diff` debe quedar vacío), `test_store_surface`, `test_auth_cache` (conteo de consultas de capture_policy). - CONTRACT: ejecutar el exportador y comprobar que no hay diferencias.  Para otros componentes - kairos-mem / custom-agents: `search` y `context` pueden traer `confidence` (opcional, ignorarlo es seguro); `capture_policy` trae `extraction` (siempre en servidores nuevos, ausente en antiguos: leerlo como opcional). Ruta REST nueva sin herramienta MCP: `POST /v1/projects/{id}/extraction/reprocess`. - T-91 (portal): usar `extraction.server_enabled=false` para el aviso y `disabled_jobs>0` con la extracción encendida para el botón de reprocesar. - Documenter: `docs/architecture.md` (Abstención: añadir `confidence`), docs de API y operations (reproceso).

**Notas fix1 (fixtures) · 2026-12-17** T-10 fix1: put_job (test_ingest_extract_switch.py) pone capture_mode=summary en proyectos con captura off antes de ingerir (los proyectos creados con create_project no traen politica). Sin cambios en el servidor. T-11 fix1: docs/operations.md (CRLF) nombra `blocked_by_proxy` en la tabla de etapas y en un parrafo, con remision a docs/server-install.md. Sin ejecutar (sin psycopg/Docker).

**Cierre · 2026-12-18** Commits `8529a5a`, `83e6340`, `7b2f3e8`, `c3f8f19` y `425d338`. La abstención por defecto sigue apagada (decisión de T-03). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-11 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `1323dc064b845f7571da19d40908f984c2ca73a6f14772d04212b5a85f8e1be6`.

**Notas**: Patrón: `server/memory_platform/models.py:129`.

**Notas · 2026-12-17** T-11 (B), commit a9a94bd. `key` de `/v1/auth/me` gana `project_ids` y `scopes` (ordenados, alcance de la propia clave, no los grants del dueño; store_auth._describe + models.KeyIdentity, ambos con valor por defecto, así que son opcionales en el OpenAPI y la regla DC-09 lo acepta sin entrada en contract_growth.json). OpenAPI: solo KeyIdentity, +23 líneas. Sonda: `ProxyBlock` + `proxy_block()`; un 403 con `cf-ray` y error 1xxx (JSON `error_code` 1000-1999 o texto `error code: 1xxx`) es el código `blocked_by_proxy` (no `unauthorized`); `admin probe` añade una pista al veredicto. Guía: sección «Cloudflare delante del servidor» en docs/server-install.md. Rojo: AttributeError ProxyBlock / KeyError http_status / veredicto sin pista (psycopg simulado). Verde: HttpApiTests, RoundTripTests y CommandTests de test_probe (62 ok; 1 fallo previo de rutas Windows en heartbeat_path) y test_contract_rule (39 OK); la regla `compatible` da [] contra la base 6d8590b. Pendiente en Docker: test_access_keys (me con project_ids/scopes), test_contract_additive y la suite. Criterio «Revisión 1,0x /v1/auth/me y 0,5x Cloudflare»: pendiente del orquestador.

**Cierre · 2026-12-18** Commits `a9a94bd` y `1f08cbc`. Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-107 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `7d400b079a36e23dbad774b4ffbd97b4e7db1b2d2489fa0406aba1f08e01736e`.

**Notas**: Propuesto por la sesión `kairos-mem` el 2026-12-17 al comparar con claude-mem; el cliente los quita antes de la cola (K8-a).

**Notas · 2026-12-17** T-107: strip_private (server/memory_platform/privacy.py) ya quitaba los bloques cerrados en toda ingesta (todas las vias pasan por ingest_event -> sanitize_payload). Cambio: una etiqueta <private> sin cerrar descarta el texto hasta el final (antes: 422 invalid_private_block). Siguen siendo 422 el cierre suelto, la etiqueta con atributos o mal formada. Corpus redaction-cases.json: 5 casos nuevos con clave opcional `client_pending: "kairos-mem"` (el cliente legacy client/ los salta; los dos tests la validan). Tests: test_privacy (unclosed, campos de captura, DB test sin ejecutar aqui) y test_redaction_cases. Verificacion: SUITE parcial (test_privacy + test_redaction_cases: 75 OK, 8 omitidos por DB), node --test redaction-cases: 736 OK. Falta: suite en Docker (DB test test_unclosed_private_block_never_reaches_the_database_or_the_index). Changelog: Un bloque <private> sin cerrar ahora oculta el texto hasta el final en lugar de rechazar el evento.

**Notas fix1 X · 2026-12-17** # Parte X, fix1 fase 3: notas  ## Orden de recorrido (C1) `sanitize_payload` recorre: title, content, problem, correction, evidence, tags, facts (subject, predicate, object, evidence_quote), y dentro de un string JSON decodificado, en orden de documento (claves antes que su valor). Un bloque `<private>` sin cerrar oculta todo lo que sigue en ese orden. Un `_PrivateScope` en un `ContextVar` lleva el estado; `_scan_text` abre uno propio si no hay (un string suelto con JSON), y los reescaneos de texto ya limpio (`_stable_json_text`, `_stabilize_text`) lo suspenden. `source` y los metadatos quedan fuera del arrastre (se rechazan, no se reescriben). Una cadena que llega con el bloque ya abierto se oculta entera (`[PRIVADO]`), sea JSON o no; en la caché `scanned` de la petición no se reusa un string limpio una vez abierto el bloque.  Efecto visible: en un JSON, las claves posteriores al bloque abierto también se ocultan (`{"a":"x [PRIVADO]","[PRIVADO]":"[PRIVADO]"}`), con el sufijo `#n` que ya existía si chocan.  ## Decisiones - B7: `<private` (o `<private data-x`) sin ningún `>` hasta el final abre un bloque. Un cierre cortado (`</private`) con bloque abierto no cambia nada; sin bloque abierto sigue dando 422. Una etiqueta mal formada con un `>` posterior sigue dando 422. - C2: con `capture`, si `sanitize_payload` (nuevo parámetro `report`) quitó texto privado, 422 `invalid_private_block` antes de la transacción. Los secretos (no `<private>`) no entran en esta regla. - B4: `low` y la abstención usan el score publicado (4 decimales): `abstained` implica `low` y quien compara `score < threshold` obtiene lo mismo. Cambia la abstención solo en la frontera de 1e-4. - C-nota: `reprocess_extraction` hace `invalidate_auth` + `_require(admin)` tras el UPDATE; un rechazo revierte el UPDATE (la transacción sale con excepción).  ## Corpus compartido Casos nuevos (los que el cliente 0.4 no cumple llevan `client_pending: "kairos-mem"`): `private-block-across-json-strings` (antes error, ahora oculta), `private-unclosed-hides-later-json-array-values`, `private-unclosed-hides-later-json-members`, `private-tag-cut-at-the-end`, `private-tag-cut-with-spaces-at-the-end`, `private-tag-cut-in-json-string`. Sin pendiente (el cliente legacy ya lo cumple): `private-closed-in-json-hides-nothing-after`, `private-tag-with-attributes-in-the-middle`, `private-closing-tag-cut-without-a-block`. `private-unclosed-in-json-string` movió `"b":"other"` antes del bloque. El corpus es de una sola entrada: el caso de varios campos del evento está en `test_privacy.py`, y para el cliente solo se refleja con JSON de varios valores.  ## Para kairos-mem Cuando se alinee: (1) un bloque abierto oculta lo que sigue en todo el payload de captura y en los valores JSON siguientes (claves incluidas); (2) `<private`/`<private x` cortado al final del texto es un bloque abierto; (3) calcular el fingerprint de `capture` DESPUÉS de quitar lo privado (el servidor ahora rechaza con 422 `invalid_private_block` si no). Esto ya vale para el cliente oficial 0.4 respecto a (3) solo si limpia antes; custom-agents: nada que cambiar salvo que construya su propio fingerprint.  ## Pendiente con Docker/PostgreSQL (escrito, no ejecutado) - `test_privacy.PrivacyPostgresTests.test_unclosed_private_block_never_reaches_the_database_or_the_index` (búsqueda de la frase) y `test_an_open_block_hides_the_later_fields_and_both_observation_tools_apply_it` (observation_add y observation_record_event; usa `ExtendedStore(store)`). - `test_ingest_extract_switch.ReprocessedJobTests` (reprocesar, `Worker.run_once` con proveedor `Mock`, hechos en el item derivado). Las pruebas sin base de datos (strip_private, arrastre, JSON, C2 con `Mock`, recomprobación del reproceso, frontera de `confidence`, corpus) pasan.

**Notas fix2 · 2026-12-17** # Fix2 de la fase 3 (identity-oauth): notas  ## T-107 fix2 (privacy) 1. **Bloque abierto dentro de un valor redactado.** `_open_in_redacted(valor)` lee el valor original antes de sustituirlo por `[REDACTADO]` (miembro secreto, miembro de alta entropía, argumento de contraseña de curl: se lee `item[secret_after:]`). Si abre un bloque, `scope.hidden` y `scope.stripped` quedan marcados: lo posterior se oculta y `report.private` es True (C2 rechaza). Un bloque cerrado dentro del valor no marca nada. Recorre dicts y listas anidadas (profundidad 16). 2. **Etiqueta cortada por posición.** `_CUT_TAG`: solo cuenta si desde `<` hasta el FINAL de la cadena queda `<`, espacios, `/`? , `private` y, o nada, o espacio + `[^<>]*` (`<private`, `<private `, `<private k="v`). `<private-key b` (con o sin `>` detrás) es 422. Nota: `<private >` es una etiqueta completa válida (abre bloque), no una malformada. 3. **Duplicados en orden de documento.** `_JsonObject.pairs` guarda todos los miembros; `_json_clean` recorre `pairs` una sola vez, en orden de documento (los no últimos solo gastan presupuesto y se visitan, el valor emitido es el último, en la posición del primero). Efecto: el sufijo `#n` de claves redactadas que chocan se numera por orden de última aparición. `shadowed` desaparece (test_privacy_cost adaptado). 4. **Corpus `payload_cases`** (sección opcional del contrato): `{id, payload, must_remove, expect, private}` o `{id, payload, must_remove, error}`, más `client_pending`. El orden de campos del payload: `title, content, problem, correction, evidence, tags, facts, structured` (`category` no se reescribe). `expect` es el payload saneado con `[PRIVATE]`/`[REDACTED]`; `private` es `report['private']`. 13 casos, todos `client_pending: kairos-mem` (el cliente 0.4 sanea un texto, no una captura). Validado en `test_shared_payload_cases` (servidor) y en el test del cliente (forma + pendiente). 5. **`structured`.** Si el bloque sigue abierto tras `facts`, las cadenas de valor de `structured` pasan a `[PRIVADO]` (claves y números intactos; `_hide_strings`). `category` y `source` no se reescriben.  ## Hallazgo nuevo: fuga por valor sin comillas que absorbe otra cabecera - Causa: en `_assignments`, el valor sin comillas termina en espacio o comilla; si contiene el nombre de otra asignación sensible, esa candidata se saltaba (`match_start < position`). Arreglo: se registra `plain=(begin,end)` del último valor sin comillas redactado y una candidata cuyo nombre cae dentro y cuyo valor empieza en o tras `position` se lee también (las dos se redactan). - Comprobado: **no lo causó T-107**. Con la copia de `9881e52^` salen las mismas salidas con fuga (`set -gx API_TOKEN password="…"` → `[REDACTADO]"hunter2xyz"`), contra lo que decía el aviso. - Variantes sin detectar, ahora cubiertas: `<add key=… xdt:Transform=… value=…/>` (hasta 16 atributos entre clave y valor, acotado por coste), `<password><![CDATA[…]]></password>`, `<property name="password"><value>…</value></property>`, `Set-Item Env:\NAME '…'`, `os.environ[...] ﹦ '…'` y `＝` (con espacios Unicode), `set -x api_token x` (nombre en minúsculas solo si hay una opción; sin ella solo mayúsculas, así `set up the token later` no cambia), `<entry key="api_token" />x</entry>` (solo texto pegado a la etiqueta autocerrada; `<property name="password"/> stays outside </property>` sigue sin redactarse). - Corpus: 14 casos de fuga y variantes (`named-…`), 2 negativos, 3 de `private-block-…` y 2 de error de etiqueta cortada. Los que el cliente 0.4 no cumple llevan `client_pending`: todos los de fuga/variantes y los de bloque abierto en valor redactado/duplicados; cumplen sin pendiente los 2 negativos y los 2 errores. - Coste: una primera versión de `_XML_SETTING` con `(...)*` era cuadrática en `name="password" ` repetido (`test_privacy_cost`, ratio 14 > 8); acotada a `{0,16}`. `test_privacy_cost` pasa.  ## T-10 fix2 `published_score(best)` (= `round(best, 4)`) vive en `retrieval.py`; lo usan el servidor (confidence.score, abstención) y la calibración (`pick_threshold`: puntos y tasas; `curve`). Se puso en `retrieval.py` y no en `config.py` porque `config.py` tiene cambios sin commitear de otro trabajo (projects_per_user). Con scores publicados iguales ningún umbral separa negativo y positivo: el test B1 se adaptó (ventana 0.5001–0.5003, mínimo representable).  ## T-09 fix2 `corpus_answer`/`corpus_answer_status` (objeto con `result` propio): `structuredContent = {untrusted, warning (si lo hay), result: texto}` en `translate.py` y `mcp.py`. Nunca copia el `result` del objeto. Tests de las dos procedencias actualizados.  ## Para kairos-mem - Replicar el corpus completo, incluida `payload_cases` (una captura entera con un orden de campos), y `structured`. - Un `<private>` abierto dentro del valor de un secreto / entropía / curl abre el bloque. - Etiqueta cortada: solo al final de la cadena. - Miembros JSON duplicados en orden de documento. - Fuga de asignación anidada y las variantes XML/PowerShell/Unicode listadas. - structuredContent de corpus_answer con envelope.  ## Pendiente / observaciones - El worktree tiene cambios ajenos sin commitear (access/projects: app.py, config.py, limits.py, models.py, store_*.py, openapi.json, schema…). No los he tocado ni commiteado. `test_redaction_routes.test_all_mutating_routes_have_a_classification` falla por la ruta `PUT /v1/projects/{id}/owner` de ese trabajo, no por esto. - `test_privacy.py` estaba con LF en el árbol y CRLF en el índice; lo he dejado en CRLF como el índice. - Sin Docker: las pruebas PostgreSQL siguen sin ejecutarse.

**Cierre · 2026-12-18** Se cerró con 18 rondas de revisión sobre la redacción (fix1 a fix18; 25 commits `T-107 fix…`), por decisión del usuario el 2026-12-18 al no quedar nada Critical. Resultado: ventana de 4 KiB para toda búsqueda que pueda extenderse, presupuesto de trabajo por texto (422 `redaction_budget_exceeded`), borde común que falla cerrado, prueba de coste aleatoria con semilla fija, prueba de equivalencia por posición y oráculos de `5e49eab`. Lo que queda fuera está declarado en `docs/configuration.md`, «Límites conocidos de la redacción» (`5f0aa3b`). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-13 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `2a49ccbe9a66e1fedcae87ab3c26aa7376d486de39cdb53d5b2e396cc9ca6e6b`.

**Notas**: Patrón: `server/memory_platform/schema.sql:307-327` (versión 15).

**Notas · 2026-12-17** # T-13 notas (no escritas en el ledger)  Decisiones de DC-05 donde el diseño no fija el detalle: - `actor_identities.email` admite NULL (la busqueda exacta usa `lower(email)`; un proveedor sin correo no rompe la fila). - `oidc_states.invitation_id` tiene FK a `invitations(id)`; `oauth_grants.actor_id` FK a `actors`; `oauth_grants.key_id` y `api_keys.grant_id` son `text` sin FK (referencia circular entre ambas tablas). - `projects.owner_actor_id` FK a `actors` (NULL: los proyectos de 0.4.2 quedan sin propietario) y `personal boolean NOT NULL DEFAULT false`; indice parcial `projects_owner`. - `archived_at` de las dos listas va en `agent_store.SCHEMA` / `extended_store.SCHEMA` dentro de un `DO` con guarda sobre `information_schema.columns` (un `ADD COLUMN IF NOT EXISTS` toma ACCESS EXCLUSIVE aunque exista, y esas SCHEMA corren en cada migrate). - `CREATE INDEX CONCURRENTLY` no cabe: `Store.migrate()` ejecuta todo `schema.sql` en una transaccion. Se documenta el bloqueo SHARE (memory_items ~5 s, jobs ~19 s de construccion medida) en `docs/operations.md`. - Nombres de indices: memory_items_superseded, memory_items_occurred, jobs_created, jobs_state_created, projects_owner, actor_identities_actor/_email, pending_links_open_email, oidc_states_expiry, oauth_grants_status_expiry. - Sin indice de `sessions` (no admitido por T-02); un test estatico y otro de catalogo lo comprueban.  Pruebas: - Estaticas ejecutadas aqui (con `memory_platform.store` simulado, porque faltan starlette y psycopg): `StaticTests` 6/6 OK. Esquema validado con pglast 7.24 (schema.sql, cuerpo del DO de la v16 y las dos SCHEMA). - Pendientes con PostgreSQL (`MEMORY_TEST_DSN`): `python -m unittest memory_platform.tests.test_migrations_additive` (clases `AccessSchemaTests` y `VersionRegistrationTests`). Nuevos: `test_version_16_registers_once_...`, `test_version_16_constraints_...`; modificados: delta exacto del catalogo (ahora con las tablas, columnas e indices de la v16 y sin reescritura de `api_keys`/`projects`/`jobs`/`memory_items` por `relfilenode`), `test_upgrade_from_release_041...`, y el fixture `seed_release_041` (quita `archived_at` para modelar 0.4.1). - Riesgo a mirar si falla: el texto exacto de `pg_get_indexdef` de `memory_items_occurred` (`WHERE ((NOT deleted) AND (superseded_by IS NULL))`) y el default `'legacy'::text`. - `test_backup_hardening` recorre `information_schema.tables`; las tablas nuevas deberian entrar sin cambios, pero conviene lanzar la suite completa. - TDD: el test estatico nuevo se escribio antes del codigo, pero no se pudo ver en rojo (el modulo no importaba sin dependencias); la linea RED queda pendiente de la ejecucion con Docker.

**Cierre · 2026-12-18** Commits `44f7abd`, `b1345da` y `ed8aa54`. Sin índice de `sessions` (no admitido en T-02). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-14 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `fe82d74525fa285f61c667c6426f429af9643ebef3eb40ce7d5e240d317260a1`.

**Notas**: Patrón: `store_auth.py:214` y `store_access.py:63` (`_access_changed`).

**Notas · 2026-12-17** # T-14 — notas para el ledger (no escrito: lo apunta el orquestador)  ## Decisiones - `POST /v1/projects`: cualquier sesión o el actor bootstrap; una clave/token da 403. Quien no es admin global: propietario (`owner_actor_id`), los 5 permisos, cuota `MEMORY_PROJECTS_PER_USER` (10; 0 = sin cuota) bajo `pg_advisory_xact_lock('project-quota:<id>')` + fila del actor `FOR SHARE`, caché vaciada y credencial revalidada tras la espera. Cuenta `owner_actor_id=<id> AND NOT personal`. - El admin global crea como en 0.4.2: sin propietario y sin grants (probe-provisioning y varios tests cuentan `project_grants` y no deben cambiar); asigna propietario con `PUT .../owner`. Si se quiere que el admin también quede de propietario es un cambio de una línea, pero rompe `test_probe_provisioning` (cuenta 0 grants) y los fixtures con `list_users`. - `PUT /v1/projects/{id}/owner` `{actor_id}` -> `{project_id, owner_actor_id}`: propietario o admin global, con sesión/bootstrap (clave = 403). Pasa por `_delegate(.., ['admin'])` (404 si no ve el proyecto, 403 sin `admin`), después propietario-o-admin (403; un proyecto de 0.4.2 sin propietario solo lo asigna el admin global). Bloqueo `FOR NO KEY UPDATE` del proyecto y `FOR SHARE` del receptor, `invalidate_auth` y reautorización. Receptor inexistente o deshabilitado: 404 `user_not_found` (solo a quien ya está autorizado). Nuevo propietario: grant `admin`; el anterior conserva lo suyo. Auditoría `project.transferred` (`resource_id` = `{"from":..,"to":..}`). - No se aplica cuota al receptor de una transferencia (el admin asigna sin límite; entre usuarios no abre ninguna vía nueva de crear proyectos). - `capabilities.actions`: `projects.create` sale ahora para cualquier sesión/bootstrap (antes solo admin global): es lo que exige la tabla de `test_capabilities` (publicado <=> la ruta no da 403). `share`, `owner`, `projects.<id>` y `project_quota` quedan para T-17. - `create_project` se queda en `store_auth.py` (ya registrado como escritor en `test_auth_cache`); termina en `_access_changed` (audita `project.created` + vacía caché). `transfer_project` vive en `store_access.py` y termina en `_access_changed`.  ## Ficheros fuera de `Archivos` de T-14 (declarar en el ledger) - `server/memory_platform/tests/test_capabilities.py` (tabla `NO_CAPABILITY` con la ruta nueva; `EXPECTED` de sesiones con `projects.create`). - `server/memory_platform/tests/store_surface.json` (método público nuevo `transfer_project`; `test_store_surface`).  ## Pendiente en Docker (`SUITE`) - `ProjectOwnerTests` (test_access_authz): crear y ser propietario, clave 403, cuota (personal no cuenta, admin sin cuota), carrera de dos creaciones (candado), transferencia, quién puede y a quién, admin asigna propietario, datos sembrados de 0.4.2. - `CsrfTests` ahora recorre también `PUT /v1/projects/{id}/owner`. - `test_capabilities` completo (perfiles con DB), `test_auth_cache` (necesita `pglast`: paseos estáticos de escritores, bloqueos y `ResolverBoundaryTests`), `test_probe_provisioning`, `test_store`. - Documentación (para `documenter`): `MEMORY_PROJECTS_PER_USER` en `docs/configuration.md` y `docker-compose.yml` (no propagada aún), `docs/identity.md`/`docs/operations.md` (quién crea proyectos, transferencia, 409 `project_quota_exceeded`, 404 `user_not_found`).  ## Contrato (kairos-mem y custom-agents) - Nuevo: `PUT /v1/projects/{project_id}/owner` (cuerpo `{actor_id}`, respuesta `{project_id, owner_actor_id}`; 401/403/404; `memory_transfer_project`, clase write). - `POST /v1/projects`: solo documenta 401/403/409 (`conflict` / `project_quota_exceeded`); el cuerpo y la respuesta no cambian. Ya no es solo del admin global: una sesión de usuario crea (403 para claves/tokens). - `GET /v1/auth/me`: `capabilities.actions` incluye `projects.create` para toda sesión. - Auditoría nueva: `project.transferred`.  ## Changelog Cualquier usuario con sesión puede crear proyectos (hasta 10 por defecto) y es su propietario; el propietario o el administrador general puede transferir la propiedad.

**Cierre · 2026-12-18** Commits `974087d`, `120d7f6`, `60510ab` y `d485eaa`. Pendiente de la documentación de `MEMORY_PROJECTS_PER_USER` en `configuration.md` y `docker-compose.yml` (la propaga el documentador). Suites Docker (PostgreSQL 17, etapa `test`): `2cd4fb6` 2275/0/0; `29e4232` 2379/0/0; `2807427` 2440/0/0; `fdda6b9` 2449 con 1 fallo de la regla estática B-01 (cerrado en el fix17 de T-107, comprobado en la imagen); `4e00680` sin resultado (suite interrumpida); `deb9f62` (cierre) 2458/0/0, y MCP 153/153 (una prueba de tiempo de `test_review5` falló una vez con la máquina cargada y pasó al repetir).

## Archivado 2026-12-23 — T-16 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `1a32491b8877c60b00496e4857303c52c1aa62fe28ea512ac5c48e0e34936762`.

**Notas**: Si `store_access.py` supera ~700 líneas, partir en mixins que terminen en `_access_changed` y declararlo (diseño §6).

**Notas · 2026-12-18** # T-16 notas (decisiones donde el diseño no fija el detalle)  - `store_access.py` queda en ~490 líneas: no se parte. El lookup no escribe permisos: vive en `store_identity.py` (mixin nuevo `IdentityMixin`, añadido a `Store`), como pide el diseño para lo que no es un escritor de permisos. Las rutas van en `app.py` (como las de T-14), no en `routes_identity.py`. - Rutas: `GET /v1/projects/{id}/members` (`memory_project_members`, lectura), `PUT .../members/{actor_id}` `{level}` (`memory_set_member`, escritura) y `DELETE .../members/{actor_id}` (`memory_remove_member`, escritura): respuestas `{items:[{actor_id, username, level, permissions, owner}]}`, `{actor_id, username, level, permissions, owner}` y `{project_id, actor_id, removed}`; `GET /v1/users/lookup?q=` (`memory_user_lookup`, lectura) `{actor_id, username}`. Auditoría nueva: `member.set` y `member.removed` (en `resource_id` `{"after","before","user"}`, como `grants.replaced`). - Todas pasan por `_share_authorize` = sesión o bootstrap (una clave es 403, también la del admin global) + `_delegate(proyecto, permisos del nivel)`: pide `admin` y cada permiso, así nadie concede más de lo que tiene y ningún nivel incluye `admin` (el modelo solo admite `read`, `write`, `read_write`: el resto es 422). Antes de cualquier bloqueo y otra vez después (fila del proyecto, luego filas del miembro y del solicitante por id, `FOR NO KEY UPDATE`, caché vaciada): mismo orden que `transfer_project`, sin esperas en círculo. - `PUT` sustituye los permisos del miembro salvo `admin`: un `admin` que ya tenía se conserva (quitarlo es `DELETE`). El propietario es 409 `project_owner` tanto en `DELETE` (diseño) como en `PUT` (decisión mía: sus permisos no son un nivel). Un usuario inexistente o deshabilitado es 404 `user_not_found` en `PUT` (solo a quien ya está autorizado); `DELETE` de quien no tiene nada en el proyecto es el mismo 404, y se puede quitar a un usuario deshabilitado. - `GET .../members` solo para el admin del proyecto y solo lista a quien tiene algún permiso en él: es la ruta de DC-04 y no lista usuarios fuera del proyecto; nunca devuelve correos. - Lookup: `actor_identities.email` no es único (restricción 3 de la v16). Un correo busca por `lower(email)` y gana sobre un usuario que se escriba igual (el correo lo demostró el proveedor, el usuario lo eligió el admin); varias filas de un mismo actor son una respuesta; filas de actores distintos no son respuesta (404 fijo, no se elige uno); el deshabilitado no se encuentra. Límite por usuario: 30 preguntas por ventana del login (`limits.USER_LOOKUPS_PER_WINDOW`, 429 `rate_limited`), contadas en `login_attempts` bajo una clave propia y un candado consultivo; el fallo (404) también cuenta porque el 404 se lanza tras confirmar la transacción. - Pendiente de T-14 resuelto: `MEMORY_PROJECTS_PER_USER` en `docs/configuration.md` y `docker-compose.yml` (servicio `memory-api`). - Ficheros fuera de `Archivos` declarados arriba: `store.py` (mixin), `store_auth.py` (`SHARE_LEVELS`), `test_auth_cache.py` (entradas de `READ_EXCEPTIONS`, `store_calls`, `ACCESS_ROUTES` y `RESOLVERS` para los métodos nuevos), `test_capabilities.py` (tablas), `store_surface.json`, `docker-compose.yml`, `docs/configuration.md`. - Contrato (kairos-mem y custom-agents): rutas nuevas, todas aditivas; ninguna herramienta MCP cambia.

**Cierre · 2026-12-18** Commits `e708a3b` y `96e01e3` (fix1: `test_redaction_routes` clasifica las dos rutas de escritura de miembros; lo vio la primera suite completa). Suites Docker (etapa `test` con PostgreSQL 17, módulos tocados): 528 pruebas, 0 fallos, 0 errores, 0 omitidas (`test_auth_cache`, `test_capabilities`, `test_access_authz`, `test_access_users`, `test_contract_additive`, `test_contract_rule`, `test_store_surface`, `test_compose_limits`, `test_limits`, `test_limits_cost`, `test_metrics`, `test_probe`, `test_deploy`, `test_mcp_contract_copy`, `test_migrations_additive`). `CONTRACT` OK. La suite completa va al cierre de T-18.

**Restricciones de la versión 16 para T-16 a T-19 · 2026-12-18** (sin cambio de esquema): (1) `oauth_grants.user_code_hash UNIQUE` incluye las filas viejas (caducadas o terminadas): al generar un `user_code` hay que reintentar con otro si colisiona, o purgar las filas viejas antes. (2) `pending_links_open_email` (único sobre `lower(email)` donde `consumed_at IS NULL AND revoked_at IS NULL`) no excluye los caducados: un enlace caducado sigue bloqueando otro nuevo para ese correo, hay que revocarlo (`revoked_at`) antes de crear otro. (3) `actor_identities_email` (`lower(email)`) NO es único: la búsqueda por correo puede devolver varias filas (varios issuers o subjects, o actores) y debe resolver los duplicados (rechazar si son de actores distintos o elegir de forma determinista).


RED: `server/memory_platform/tests/test_access_authz.py::MemberTests` falló con las rutas de miembros no existen: 404 y 405 en cada petición de PUT/DELETE/GET .../members · 2026-12-18.


RED: `server/memory_platform/tests/test_access_users.py::LookupTests` falló con GET /v1/users/lookup no existe: 404/405 donde se esperaba 200, 404 user_not_found o 429 · 2026-12-18.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

## Archivado 2026-12-23 — T-17 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `d65db7d90ae711fffd7314ca284a11f1c2908f543edaf3a050804f2b47974f5d`.

**Notas**: Patrón: `store_auth.py:153-183`. 4 h base sobre la evaluación por la ampliación de CA-15 (`89c0619`).

**Notas · 2026-12-18** # T-17 notas  - `projects.<id>`: `permissions` = cada uno de `publish`, `read`, `validate` y `write` que `_require` admite para ESTA credencial (una clave, solo los suyos; `admin` implica los cuatro); `share` = los niveles que `_share_authorize` admite (la misma función que usan las rutas de miembros: sesión o bootstrap, `_delegate` con los permisos del nivel); `owner: true` = lo que admite `_transfer_authorize` (la misma función que usa `PUT .../owner`, ahora extraída de `transfer_project`: propietario o admin global con `admin` en el proyecto) y el proyecto no es personal (la ruta da 409 si lo es). Valores ordenados alfabéticamente; los campos ausentes significan «no». Se publica un proyecto solo si la credencial tiene algún permiso en él. `project_quota` = `{used, limit}` para una sesión o el bootstrap que no es admin global y tiene cuota (`MEMORY_PROJECTS_PER_USER` distinto de 0); la cuenta es la de `create_project` y `transfer_project` (`OWNED_PROJECTS`, una sola consulta en `store_auth.py`). `_capabilities` sigue sin SQL propio (la guarda `test_the_capabilities_are_computed_by_the_resolver_from_its_own_answers`). - DESVIACIÓN del diseño y de la descripción de la tarea (decisión mía, a confirmar): las tres acciones nuevas entran en el vocabulario (`apps.manage`, `invites.manage`, `tokens.ci`: enum abierto, G5) pero NO se publican todavía, porque `test_capabilities` exige `publicada <=> la ruta no da 403` y ninguna de sus rutas existe (T-46 `/v1/invitations`, T-69 el token de CI, T-70 aplicaciones conectadas): publicarlas ahora sería falso. Cada una de esas tareas debe añadir su fila a `ACTION_ROUTES`, mover la acción de `NOT_YET_PUBLISHED` a `ACTIONS` y publicarla en `_capabilities`. - `account.password` deja de publicarse, como pide la tarea, pero `web/src/account-panel.ts:13` abre «Mi cuenta» solo si recibe `account.password`: hasta que T-44 reescriba el panel, el portal muestra «Mi cuenta requiere una sesión de usuario» a todos (la ruta `POST /v1/auth/password` sigue viva hasta T-43). No se ha tocado el portal (fuera de `Archivos`); un cambio de una línea (`account.sessions`) lo evitaría si se quiere antes de T-44. - `docs/identity.md:195` y `docs/architecture.md:149` siguen diciendo que el portal abre «Mi cuenta» con `account.password`; los reescribe el documentador con T-44. - Ficheros fuera de `Archivos` declarados arriba: `store_access.py` (`_transfer_authorize`, `_may_share`, `_may_transfer`, `_project_quota`), `test_auth_cache.py` (`RESOLVERS`), `store_surface.json`, `docs/operations.md` (párrafo de `capabilities`). `contract_growth.json` no cambia (solo registra crecimientos de herramientas MCP). - Contrato: `Capabilities` gana `projects` y `project_quota` (opcionales, G4) y tres valores al final de `actions` (G5); el texto de la descripción del componente no cambia (F2).

**Cierre · 2026-12-18** Commit `bf051b8`. Suite completa en el cierre de T-18 (abajo). Suites Docker (módulos tocados): `test_capabilities` (21 pruebas con las 8 nuevas de `ProjectCapabilitiesTests` y `CapabilitiesTests` actualizadas), `test_contract_additive`, `test_contract_rule`, `test_access_authz`, `test_access_users`, `test_limits_quota`, `test_mcp_contract_copy`: 227 pruebas, 1 fallo (`test_store_surface`, instantánea de los métodos privados nuevos, regenerada en el mismo commit); las guardas estáticas de `test_auth_cache` (`EveryTransactionTests`, `WritersEmptyTheCacheTests`, `ResolverBoundaryTests`) y `test_store_surface` pasan. `CONTRACT` OK. La suite completa va al cierre de T-18.

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.


RED: `server/memory_platform/tests/test_capabilities.py::ProjectCapabilitiesTests` falló con capabilities no trae projects ni project_quota: KeyError y diferencias en los ocho perfiles de CapabilitiesTests, y el enum de actions sin x-kairos-open-enum · 2026-12-18.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

## Archivado 2026-12-23 — T-18 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `f4b2a0c70150b28a397a2d8ebc4d2251818d69eebe917886535fe910607953f2`.

**Notas**: Patrón: `server/memory_platform/tests/test_auth_cache.py` (guarda de access-control T-02).

**Notas · 2026-12-18** # T-18 notas  - `test_auth_cache.py` ya recorría `store_access.py` y todo el paquete (`PACKAGE.glob('*.py')`): los escritores nuevos de T-14 y T-16 (`transfer_project`, `set_member`, `remove_member`) estaban cubiertos desde sus tareas. T-18 los fija en el conjunto de escritores esperado de las dos guardas (una exploración que dejara de verlos pasaría por la razón equivocada) y añade el mutante. El recorrido del resolvedor (`ResolverBoundaryTests`, `EveryTransactionTests`, `RevocationTableTests`, `AccessRoutesTableTests`) ya incluye lo nuevo desde T-16: `list_members`, `set_member` y `remove_member` en `READ_EXCEPTIONS` (leen las concesiones del recurso, nunca deciden el acceso), `_share_authorize` y `_transfer_authorize` en `RESOLVERS`, las cuatro filas nuevas de `store_calls` y `GET /v1/users/lookup` en `ACCESS_ROUTES`. - Pruebas integrales de K1 (`test_revocation_matrix.py`, `K1MatrixTests`, sobre el pool de UNA conexión de la matriz, para que una caché que sobreviva a una transacción se vea): un usuario sin `is_admin` crea el proyecto con su sesión, fija la política, comparte a `read_write`, baja a `read`, quita y vuelve a compartir; tras cada paso la sesión y la clave del miembro ven el estado nuevo en la petición siguiente en `/v1`, en el `/mcp` interno y en el `/mcp` de kairos-mcp (el estado sale de `capture_allowed` de `capture_policy`: `allowed`, `read only`, `gone`); la transferencia da `admin` al nuevo propietario al instante y quita el derecho de transferir al anterior; un flujo abierto de actividad del miembro se cierra dentro de un sondeo y un margen al quitarle el proyecto. Mutante comprobado: `set_member` sin borrar los permisos anteriores deja en rojo la primera (1 fallo). - La clave del miembro la emite un administrador (un miembro sin `admin` no puede emitir claves de un proyecto): la prueba le da `admin` con SQL un instante. Los «tokens» OAuth de CA-11 no existen todavía (fase 17): cuando existan deben entrar en esta matriz. - `store_surface.json` no cambia en T-18 (los métodos nuevos entraron en T-16 y T-17). - Fallo de la primera suite completa, corregido en `96e01e3` (T-16 fix1): `test_redaction_routes` exige clasificar toda ruta que escribe; faltaban las dos de miembros (`PUT` y `DELETE`), sin texto libre (el nivel es una de tres palabras). - `docs/roadmap` tiene ficheros de otras iniciativas fuera de `Archivos` en el diff contra `main` (`scope-check` da exit 1 desde antes de esta fase: son de la rama, no de T-16 a T-18).

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.


RED: `server/memory_platform/tests/test_auth_cache.py::WritersEmptyTheCacheTests` falló con mutante comprobado en el código real: quitar la llamada a _access_changed de set_member deja en rojo las dos guardas (2 fallos: no vacía la caché tras la última escritura y no termina en la puerta); con el original restaurado, 6 de 6 en verde · 2026-12-18.


RED: `server/memory_platform/tests/test_revocation_matrix.py::K1MatrixTests` falló con mutante en set_member (sin borrar los permisos anteriores): bajar el nivel a read sigue viendo allowed en las cinco credenciales (1 fallo); sin el mutante, 3 de 3 en verde · 2026-12-18.

**Cierre · 2026-12-18** Commits `8b55270` y, para la clasificación de rutas de T-16, `96e01e3`. Suite completa (`docker build -f server/memory_platform/Dockerfile --target test`, PostgreSQL 17.12, sobre una exportación limpia de los ficheros de `96e01e3` hecha con `git ls-files | tar`, porque el hook del implementador no admite el comando de exportación de git): `MEMORY_TEST_RESULT` 2491 pruebas, 0 fallos, 0 errores, 0 omitidas, 0 llamadas al modelo (antes 2458: +33). Una primera suite sobre `8b55270` dio 2491 con 1 fallo (`test_redaction_routes`, corregido en `96e01e3`). `CONTRACT` OK dentro de la suite (`test_contract_additive`, `test_contract_rule`, `test_mcp_contract_copy`). El mínimo de pruebas de la CI (`.github/workflows/ci.yml`, hoy 2440) lo sube T-19. `MCPT` no se ha ejecutado: ninguna herramienta MCP ni `mcp/` cambian en la fase 5.

**Cierre · 2026-12-21** La revisión de T-19 (Opus 5.5, esfuerzo medio) no detectó hallazgos críticos. `8d0ba53` corrigió el acceso a «Mi cuenta» y `0f29d77` hizo visible `admin` en `ProjectMember` y unificó el camino de `lookup` para todas las búsquedas sin resultado. Suite Docker en `8384983` 2501/0/0 y MCP en `1f30108` 153/153.

## Archivado 2026-12-23 — T-19 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `a58ba1ff0c821caf71300e25f2d6e2ab1dd48e7b5135bed22573465533b06782`.

**Notas · 2026-12-21** La revisión de la fase 5 (lentes B y C, Opus 5.5, esfuerzo medio) encontró 0 Críticos, 2 Importantes y 2 Menores. `8d0ba53` corrigió el acceso a «Mi cuenta» con `account.sessions` y reservó el formulario de contraseña para `account.password`. `0f29d77` cerró el segundo Importante al mostrar el permiso `admin` que el miembro conservaba oculto. También cerró los dos Menores al unificar el recorrido de `lookup` para evitar diferencias de tiempo entre búsquedas fallidas y corregir la promesa «nunca un correo» del contrato.

**Límites declarados** La segunda revisión de `8d0ba53` y `0f29d77` (Opus, esfuerzo medio) registró 0 Críticos, 0 Importantes y 2 Menores. Añadir `admin` a `required` de `ProjectMember` sería incompatible con un cliente estricto. No existe ninguno porque el modelo aún no estaba en `main`. Con un servidor antiguo que solo anuncie `account.password`, el panel pediría `/v1/auth/sessions` y mostraría un 403.

**Cierre · 2026-12-21** En `0f29d77` (2491+… pruebas, 50 min con la máquina cargada) fallaron dos guardas de coste de `privacy.py` para ` sshpass`. El archivo no cambió y la medición local mostró crecimiento lineal. La suite Docker posterior en `8384983` pasó las 2501 pruebas sin fallos, errores ni omisiones. MCP pasó 153/153 en `1f30108`.

**Restricciones de la versión 16** (`user_code_hash` único con filas viejas, `pending_links_open_email` con caducados y `actor_identities_email` no único): ver las notas de T-16.

---

## Archivado 2026-12-23 — T-20 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `29150b829c07666228b1dea69ddd942868c61a7fd7cbadd20d72200c00e598a4`.

**Notas**: Incluye 2,25 h de revisión a 0,75 × (código de operación). Patrón: `scripts/rehearse-access-control.py:195-208`.

**OK del usuario · 2026-12-21**: «Yes, run it» antes del `up`.

**Resultado · 2026-12-21** Script de Codex en `781be63`, pruebas `scripts.tests.test_rehearse_identity_oauth` 6/6. En `a6be2f1`, `python scripts/rehearse-identity-oauth.py --project-name kairos-oauth-h1 --embed-stub --stage h1` terminó con exit 0. Los cuatro indicadores `aliases_equal`, `structured_content`, `tools_list_three_clients` y `share_revoked_next_request` dieron `true`. Con `cleanup: complete` no quedó ningún contenedor ni volumen de `kairos-oauth-h1`. No se tocó ningún recurso `knowledge-graphs-*`.

**Límite observado en T-21** La prueba `tools_list_three_clients` varía `User-Agent` y `clientInfo` contra el mismo servidor. No carga los tres clientes reales.

## Archivado 2026-12-23 — T-21 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `9536044292e1eb0cb9009ae743b15a1c2af49140f990e8fb788062699fb90d7e`.

**Notas · 2026-12-21** Dos revisores (Opus 5.5, esfuerzo medio, lentes A+B y C+D) revisaron los 127 ficheros de `origin/main...781be63`. Resultado inicial de 0 Críticos y 2 Importantes, ambos cerrados en `bfb8574`.

- Por decisión del usuario, la transferencia requiere aceptación del receptor y comprueba su cuota al aceptar (esquema v17 aditivo). Si `replace_grants` deja al propietario sin administración, devuelve 409 `project_owner`.
- Entre los Menores, `bfb8574` situó `features` en `capabilities.features`, mantuvo publicado `account.password` hasta H2 por decisión del usuario y corrigió el exceso de presupuesto de `structuredContent`. El fix3 de T-108 (`278e5fb`, `a6be2f1`) conserva `states` al retirar contenido y añade `include_content`. Se documentaron la migración bajo carga y el peor caso de `CHILD_DATES`.
- La segunda revisión de `bfb8574` (Opus, esfuerzo medio) dio 0 Críticos y 0 Importantes. Los 5 Menores se cerraron en `ada872b`. Ofrecer el proyecto a su propietario devuelve 409, el receptor deshabilitado pierde sus ofertas, `capabilities` excluye ofertas inválidas y los eventos quedan documentados.

**Verificación** En `a6be2f1`, suite con PostgreSQL 2517/0/0 y MCP OK.

## Archivado 2026-12-23 — T-23 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `c2b8966cc16095d60406331e88a6d1dfd9a385a795eae2a9b9031473fe4a432d`.

**Notas**: Adelanto: mapa herramienta → permiso (`docs/contracts/mcp-tool-permissions.json`, generado por `scripts/export-contracts.py` desde `server/memory_platform/tool_permissions.py`, que lee los `_require` del código; prueba `test_tool_permissions.py`). El traslado de `mcp-write-tools.json` se completó en `cd0bea6`. D-P2. Patrón: `scripts/export-contracts.py:159`, `scripts/deploy-memory.py:99-102`, `test_versions.py:148-169`. Conciliación con `plan-extraccion.md` §2.2: ver «Decisiones del planner» (D-P5).

**Resultado · 2026-12-21** En `cd0bea6` y `a1290d0`, `scripts/export-contracts.py` genera `docs/contracts/mcp-write-tools.json`. `server/VERSION` es el único origen y `test_versions.py` falla si difiere `mcp/VERSION`. Ningún fichero del servidor lee `client/`. La imagen prescinde de `client/` y Node.

El fix1 sustituyó los eventos locales por una copia vendorizada de `daycry/kairos-mem@7db5d86` en `docs/contracts/fixtures/kairos-mem/`, con origen y SHA-256 en `index.json`. Estos eventos revelaron que la ingesta rechazaba la forma cerrada del resumen de sesión de `kairos-mem`, que ahora acepta.

En `9fd2906`, `python scripts/export-contracts.py --check` confirma la lista de escritura y señala únicamente `memory-platform.openapi.json`. El exportador normaliza nueve mínimos a `0` que `48844a1` dejó como `0.0`.

- **Changelog**: El servidor publica la lista de herramientas de escritura en `docs/contracts/` y valida la ingesta con eventos reales de `kairos-mem` sin ejecutar Node. Ya acepta el resumen de sesión estructurado del cliente.

## Archivado 2026-12-23 — T-24 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `02df3e323486071187a99f14fd3d79cae863cdfa172e0a27f3cc9949b500ebd2`.

**Notas**: Revisión: 8 h a 0,5 × y la credencial (3 h) a 1,0 ×. Patrón: `admin.py:397` (`probe-provision`). Patrón: `scripts/deploy-memory.py:67,507,534` (`--embed-stub`).

**Resultado · 2026-12-21** En `3014b27` y `a1290d0`, `scripts/kairos-it.py` devuelve «OK 11 comprobaciones» o identifica el fallo y sale con código distinto de cero sin imprimir la credencial. Rechaza `http://` a hosts no locales y compara `tools/list` en orden.

`admin.py kairos-it-provision` crea una credencial `kind=service` de lectura y escritura sin `admin`, válida durante 2 h, en un fichero 0600 con `O_EXCL`. `kairos-it-retire` retira solo el proyecto sintético. El trabajo `kairos-it` de `publish-images.yml` usa imágenes por digest y `--embed-stub`, sin secretos del despliegue ni recursos `knowledge-graphs-*`. Publica `kairos-it-stack` para T-78 de `kairos-mem` con el Compose renderizado, los digests, `kairos-it.py`, `kairos-mcp.json` y `SHA256SUMS`.

**Release · 2026-12-21** Kairos publicó `v0.5.0` en `6eb1396`. El primer run registró digests equivocados al leer `RepoDigests` y no pudo copiar la credencial porque `/tmp` es tmpfs. `daycry/kairos#17` corrigió ambos problemas. En el run `50857277642` pasaron `publish` y `kairos-it` y se generó el artefacto `kairos-it-stack`.

- **Changelog**: Cada release comprueba la integración con una credencial temporal y publica la pila reproducible para que `kairos-mem` pueda repetir las 11 comprobaciones.

## Archivado 2026-12-23 — T-26 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `7e67e5169cc2d8a4984601aee0362161f96abeefd093664765216849947bf767`.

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

## Archivado 2026-12-23 — T-28 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `a31cdd0870d3c3979c8de81e8ca118f1e92551d823a74102a5b4993b70594243`.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@e2a8f32`, `daycry/kairos-mem@05b9eaf`, `daycry/kairos-mem@69df901`, `daycry/kairos-mem@f8c8eb2`.

- `daycry/kairos-mem@e2a8f32` y F1 de `docs/plan-extraccion.md` registran la revisión de secretos, los fines de línea y el SHA de origen. T-26 recoge la comparación de árboles.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- Lectura de `docs/review-k8a.md` en `daycry/kairos-mem@da92a9f`. La revisión conjunta de T-33 recoge correcciones y pruebas. No enumera Critical ni Important abiertos.

**Límites**: La revisión es conjunta con T-33. No consta un parte de horas de la fase 8.

- **Changelog**: Se documentaron la procedencia del cliente, la conservación de sus bytes y el resultado del análisis de secretos.

---

## Archivado 2026-12-23 — T-29 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `39ec9ae7b8d9ff338e6042e489a03fe87f4f5774db94f55cd2a19b0bdbf9a711`.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@cbadf00`, `daycry/kairos-mem@9db431c`, `daycry/kairos-mem@7cfcc90`, `daycry/kairos-mem@41937c2`, `daycry/kairos-mem@f8c8eb2`, `daycry/kairos-mem@907d640`, `daycry/kairos-mem@30517c7`.

- `daycry/kairos-mem@9db431c` retiró `legacy/0.4/`. La CLI de `lib/cli.mjs` prescinde del puente stdio, `--key-file`, el instalador por proyecto y las herramientas locales `code_*` de U-1.
- `lib/tokens.mjs` usa `~/.kairos/tokens/<sha256(resource)[:16]>.json`. Aplica `0600` o ACL por SID. `tests/login.test.mjs` cubre S1, S2, el fallo de protección y el administrador integrado de Windows.
- `lib/doctor.mjs` avisa de carpetas sincronizadas. `tests/doctor.test.mjs` comprueba el aviso y el remedio en E1.
- `envCredential` exige `KAIROS_MEM_TOKEN` junto a `KAIROS_MEM_RESOURCE`. `tests/cli.test.mjs` comprueba el rechazo de otro recurso y que `token` no entrega la credencial de CI. El código no exige que el proceso esté en CI.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.
- `node bin/kairos-mem.mjs mcp` devolvió 64 y `{"error":{"code":"usage","message":"unknown command mcp"}}`.

**Límites**: Ningún comando guarda una clave manual. Solo `login` escribe en el almacén el token OAuth concedido por el servidor.

- **Changelog**: Se retiró el cliente antiguo y se protegieron las credenciales OAuth por recurso.

## Archivado 2026-12-23 — T-30 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `a6969d305290f23103d0de878255a025441ff8a2378b4d60b14a326b566cb0ed`.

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

## Archivado 2026-12-23 — T-31 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `c0cf3f64004790276058ed03086b4213c757e9d770dd394c81c4cc99cb7a8bd9`.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@a296ccd`, `daycry/kairos-mem@92d381c`, `daycry/kairos-mem@3fd338b`, `daycry/kairos-mem@925992f`, `daycry/kairos-mem@68fcbe1`, `daycry/kairos-mem@053d875`, `daycry/kairos-mem@f8c8eb2`.

- `lib/setup.mjs` genera `.kairos/project.json` con esquema, URL, proyecto y preferencias. No añade credenciales. `tests/setup.test.mjs` comprueba la vista previa, `--yes`, la validación y el traslado de datos.
- `lib/register.mjs` configura `<url>/mcp` en Codex y OpenCode. Para Claude Code muestra `claude mcp add --transport http --scope user`. No edita `~/.claude.json`.
- `tests/register.test.mjs` verifica la fusión idempotente, `--replace`, la copia de seguridad y la escritura atómica. Conserva hooks ajenos en Claude Code y Codex. OpenCode carga el plugin npm.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.

**Límites**: El alta MCP de Claude Code requiere ejecutar el comando mostrado. OpenCode usa el plugin para los hooks. Como contexto, la fase L de memoria local (L1 a L8) y S3 de sincronización de retorno ampliaron el plan original de Kairos.

- **Changelog**: `setup` enlaza el proyecto y separa el estado privado por proyecto y recurso.

## Archivado 2026-12-23 — T-32 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `b86773d9e1e33c0bf1d9d9eff9a6a27fadd0103ad4336f729093d90c6948e0b1`.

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

## Archivado 2026-12-23 — T-33 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `d69e4c64a151aa685894a8eb7ab53b4aedd39ced1661783b52d1e095a15aacdf`.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@41937c2`, `daycry/kairos-mem@a9db0d8`, `daycry/kairos-mem@f8c8eb2`, `daycry/kairos-mem@0fbc5cb`, `daycry/kairos-mem@907d640`, `daycry/kairos-mem@30517c7`.

- `daycry/kairos-mem@f8c8eb2` documenta tres revisiones y dos comprobaciones posteriores. `tests/login.test.mjs` cubre el almacén en S1 y S2. `tests/contract-cli.test.mjs` cubre C5 y C13. `tests/cli.test.mjs` comprueba el token marcado en errores y trazas.
- `npm test` dio `fail 0` en `daycry/kairos-mem@da92a9f`.

**Límites**: Las 43,5 h de revisión y 0,5 h de cierre son previsiones sin parte de horas verificado.

- **Changelog**: Se corrigieron los hallazgos de permisos, contrato y datos locales con pruebas de regresión.

## Archivado 2026-12-23 — T-34 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `2bdaada75dc6d3eb61622c61642003b4e3cb491ab819f8260bc2ed142b61af18`.

**Notas**: El 2026-12-21 el usuario autorizó la apertura con «Sí, abre el PR». Después eligió la «rama base de revisión». El PR `daycry/kairos-mem#1` es solo de revisión y sigue abierto, sin fusionar.

**Cierre · 2026-12-21** Según `docs/ledger-k8a.md@20586c8` de `daycry/kairos-mem`. Commits de la tarea · `daycry/kairos-mem@f8c8eb2` (revisión), `daycry/kairos-mem@cf50419` (base) y `daycry/kairos-mem@da92a9f` (punta revisada en este corte).

- `git diff --shortstat cf50419..da92a9f` dio 189 ficheros, 30 804 inserciones y 15 eliminaciones. `daycry/kairos-mem@f8c8eb2` documenta las lentes de seguridad, contrato y datos locales.
- Lectura de `docs/review-k8a.md`. Las tablas relacionan defectos, correcciones y pruebas. El informe indica «Abiertos: ninguno».
- Para `gh pr view --repo daycry/kairos-mem --json state`, el usuario confirma `state: OPEN` en el [PR #1](https://github.com/daycry/kairos-mem/pull/1). La rama de origen es `main`. La base es `review/k8a-base` en `daycry/kairos-mem@cf50419`. El PR queda abierto y no se fusiona.

**Límites**: La revisión de `daycry/kairos-mem@f8c8eb2` precede a `daycry/kairos-mem@da92a9f`. El informe no desglosa una nueva revisión de todo el diff final frente a CA-72, CA-73, CA-75 y `docs/plan-extraccion.md`. El estado del PR procede del usuario.

- **Changelog**: Se abrió el PR #1 autorizado para revisar K8-a sin fusionarlo.

---

## Archivado 2026-12-23 — T-39 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `6bc77bda7cdc18f221d42c2d482c77053fe2f34d3fc3dd983f5e94a56c63ff76`.

**Notas · 2026-12-22** Commits `6c8bb08` (T-39), `bed8134` (fix1) y `3e46bc0` (fix2).

- RED: `test_oidc.GoogleTests` falló con 4 errores y 6 fallos en 5 pruebas nuevas (clave conocida tras caducar, petición cancelada, descarga colgada, descubrimiento con Google caído y extremos sin HTTPS) · 2026-12-22.
- Una clave conocida sirve hasta 24 h después de la última descarga buena. Es la vida máxima que DC-01 da a una respuesta buena, así que un fallo nunca alarga una clave más de lo que Google podría haber pedido. Sigue habiendo una descarga cada 5 minutos como mucho.
- Cada descarga es una tarea compartida. Quien se va deja la descarga en marcha para los demás, y no se abre otra.
- Un `kid` desconocido tras una descarga fallida da `google_unavailable`, no `access_denied`: puede ser una clave nueva de Google y no debe contar como fallo de la IP.
- Hallado al revisar contra DC-01: el descubrimiento fallaba entero al cumplir 24 h si Google no respondía, y reintentaba sin límite. Ahora sirve un día más y se reintenta cada 60 s. Se exige HTTPS también en `authorization_endpoint` y `token_endpoint`. Cada petición a Google acaba en 10 s, para que las tres de un callback quepan en los 45 s de nginx.
- fix2: una descarga fallida deja la línea `google_download_failed` con el tipo de excepción y qué descarga era (regla B-01), sin datos del proveedor.
- `_decode` ya no usa métodos privados de PyJWT: la API pública comprueba firma, algoritmo, `aud` y presencia, y las fechas se comparan en `oidc.py` con el reloj inyectado.

- **Changelog**: Un fallo breve de Google ya no impide entrar durante cinco minutos.

## Archivado 2026-12-23 — T-40 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `731faee073c953b2378705ecf26b5ce5ea0a242003e585157977a8840340ac27`.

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

## Archivado 2026-12-23 — T-41 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `7b14bea8ca7a59be637ca17994a918fded65a715d595a630b7d04039f5b4ee67`.

**Notas · 2026-12-22**

- Ningún rechazo abre sesión. Un rechazo suma un fallo a la IP, con el nombre fijo `oidc`, solo si el callback gastó un `state` iniciado en ese navegador (corregido en `T-42 fix1`: antes contaba también un `state` inventado). No cuentan los que no son culpa de quien entra: Google caído, secreto o redirección mal configurados y volver atrás en Google con un `state` bueno.
- Una imagen o un marco de otra página (`Sec-Fetch-Dest` distinto de `document`) se rechaza antes de mirar nada y sin contar. Eso no bastaba para que una página no pudiera bloquear la IP de quien la visita: la revisión (I-1) lo consiguió con ventanas y precargas. Lo cierra `T-42 fix1`.
- Sujeto desconocido y usuario deshabilitado: misma respuesta, byte a byte salvo el identificador de la petición y la fecha de la cookie, y ninguna fila nueva en ocho tablas.
- Mutantes: la primera pasada dejó vivos dos. `return_to` sin validar al guardar lo tapaba la validación de salida; buscar la identidad solo por emisor lo tapaba el `UPDATE`, que la vuelve a exigir. Se añadieron la comprobación de lo guardado y `test_each_subject_opens_its_own_user`. El mutante de la cookie moría por un SQL mal formado; corregido, lo mata `test_the_link_of_an_attacker_is_good_for_nothing_in_another_browser`.
- `test_oidc_negative` en la imagen Linux: 22 pruebas `OK`. La `SUITE` completa la pasa GitHub al subir la rama: pendiente de su resultado.

- **Changelog**: Un acceso con Google rechazado no dice por qué y cuenta para el bloqueo por IP si se había iniciado en ese navegador.

## Archivado 2026-12-23 — T-43 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `ccc20e3c126070696913d1e2eb737bfb07be79b9d8b0b7f71c5b7ea1fac3684f`.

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

## Archivado 2026-12-23 — T-44 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `122de19fe687359f7e35361ecf57a904e9a85783b2e3cc7ff1cb6b7d8085702b`.

**Notas · 2026-12-23** Commit `00b5dfe`.

- `GET /v1/auth/identities`: correo, fecha del vínculo y último acceso de las identidades propias, sin el sujeto. Solo con sesión (una clave recibe 403); nada de la petición elige el usuario.
- «Mi cuenta» muestra identidades y sesiones. La entrada tiene un solo botón, «Entrar con Google». Se retiran del portal el cambio de contraseña y el alta de usuarios; **Usuarios** solo aparece con `users.list`. Hasta la T-46 el portal no crea cuentas.
- El valor `account.password` sigue en el vocabulario del contrato, que solo crece.
- RED: 11 pruebas del portal y 5 del servidor fallaron antes del cambio (404 en la ruta, «missing button») · 2026-12-23.
- GREEN: 287 pruebas del servidor `OK` en la imagen Linux; `npm test` → 148 pruebas, `fail 0`; `typecheck` → exit 0. E2E con Chromium: 24 flujos en dos pasadas, el último tras corregir su prueba, que esperaba que un lector no viera **Proyectos y políticas** (lo ve desde la T-14).

- **Changelog**: «Mi cuenta» muestra las cuentas de Google vinculadas y las sesiones abiertas; ya no hay formulario de contraseña.

## Archivado 2026-12-23 — T-47 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `873b42c363c0763be756bb6a74f01b46c0447788fd711480b91f4c26213f8efe`.

**Notas**: Patrón: `server/memory_platform/tests/test_auth_race.py`.

**Decisión · 2026-12-22 (coordinador)** Un sujeto ya vinculado que llega con `purpose=invitation` recibe `already_registered`, sin abrir sesión y sin consumir la invitación: DC-03 manda sobre el caso general de DC-02. El punto está marcado en `routes_identity.py`.

**Notas · 2026-12-23** Commits `bc91623` y `b742532`. `Archivos` ampliado: portal, E2E e inventarios.

- RED: test_invitations y test_pending_links fallaron con 403 `access_denied` (37 fallos, 3 errores) · 2026-12-23. Las pruebas del portal no tienen RED.
- GREEN: 27 + 8 pruebas y el resto de módulos tocados `OK`; `npm test` 161, `fail 0`; E2E 25 de 25. Mutantes de T-46 y T-47: 23 de 24 muertos; el otro es equivalente y muere al quitar también el segundo control.
- Decisión: si quien invitó ya no es administrador activo, la invitación entera es `invitation_invalid`, más estricto que DC-03. Los rechazos de una invitación no cuentan contra la IP.
- Límite: el historial global del navegador puede guardar la primera visita al enlace.

- **Changelog**: Un enlace de invitación crea la cuenta con Google, con un proyecto personal y los accesos ofrecidos.

## Archivado 2026-12-23 — T-48 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `4c5f0341985e78820965d5743ea10d5bcbb2c23104068c19022575da9343de2b`.

**Notas**: Patrón: `server/memory_platform/admin.py:368-397`.

**Notas · 2026-12-23** Commit `bf03e9f`. `T-45 fix1` en `11e1f9b`: m-1 (índice en la purga) y m-2 (401 en un retroceso); sus ficheros están en este `Archivos`.

- RED: test_admin y otros cuatro módulos fallaron con «invalid choice: link-identity» (18 fallos, 14 errores) · 2026-12-23.
- GREEN: los módulos tocados `OK`; `AdminPostgresTests` en una base limpia, porque la compartida arrastraba documentos de otros módulos. Mutantes: 17 de 17 muertos, con los de `T-45 fix1`.
- Decisión: `set-admin --off` y `unlink-identity` exigen que quede otro administrador activo con cuenta vinculada; `disable-user` conserva su regla. El criterio lo cierra la T-50.

- **Changelog**: El operador puede vincular cuentas de Google, nombrar administradores y revocar las claves de un usuario desde la consola.

## Archivado 2026-12-23 — T-109 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `5893202e55f57de05b0216e6c29c1759be01bc12e99475768dac12580990d66a`.

**Notas**: Sale de la T-43.

RED: `test_standalone_*.py` falló con 87 pruebas, 3 fallos y 83 errores (sin IDENTITY, Invalid, public_origin ni configure-google) · 2026-12-23.

GREEN: `test_standalone_*` 88 OK en Linux y Windows; `test_ci_workflow` 54, `test_docs_bilingual` 8 y `test_kairos_it` 4 OK. Docker, con Google simulado: alta con Chromium; 0.5.0 publicada → actualizada (clave, búsqueda y MCP siguen; `oidc_not_configured`, sin 500) → `configure-google` → entra `admin`; SIGKILL antes de cada tipo de escritura y repetición; los dos pasos del workflow. Corregido: el reinicio incluye `memory-web` (nginx guardaba una IP vieja y MCP daba 502). Sin probar: Google real y `memory-egress` en ese camino (los sustituye el doble).
Deuda: páginas pendientes de T-107 sin el volumen `identity` (`docs/operations.md`).

## Archivado 2026-12-23 — T-108 · Notas y cierre (bytes sin cambios)

SHA-256 del bloque: `22b0ce5e64c6a6274e0dfc8d7ddee347b6fe1e7638c7d1ed6ca4dd974d20ba60`.

**Cierre · 2026-12-21** Revisión de `886f365` (lentes B, C y D, Opus 5.5, esfuerzo medio) con 0 Críticos, 1 Importante y 2 Menores. El fix1 (`8384983`) cerró el Importante de rendimiento al buscar el evento de generación por clave sin recorrer `events` y el Menor del valor por defecto `observed`. Queda como límite menor la subconsulta del padre, acotada a su primer evento. El fix2 (`1f30108`) actualizó la regla de identidad del contrato MCP.

**Fix3 · 2026-12-21** `278e5fb` y `a6be2f1` permiten pedir solo estados con `include_state: true` e `include_content: false` (REST y ambos MCP). Con contenido solicitado por defecto, ambos MCP conservan `states` al retirar `items` por presupuesto y lo indican con `structured_omitted: true`. Suite con PostgreSQL 2517/0/0 y MCP OK en `a6be2f1`.

## Archivado 2026-12-24 — T-54 · Notas (bytes sin cambios)

SHA-256 del bloque: `a91a17ff1e25ad1b6102ecde5dc588ec83c0df087d75d12796d78179e0509154`.

**Notas**: medido el 2026-12-23 con Claude Code 2.1.357, Codex CLI 0.180.0 y OpenCode 1.19.6 en un contenedor desechable; una fila por cliente y las consecuencias C1 a C8 en «Valores medidos» de `improvement-plan.md`. P-21: `https://claude.ai/oauth/claude-code-client-metadata` y `https://chatgpt.com/oauth/codex/client.json`; OpenCode solo usa DCR. **Contradicción con DC-06 por decidir antes de T-59 (C1)**: los tres registran `grant_types` con `refresh_token`, y rechazarlo los deja fuera. Sin comprobar: el 401 con una sesión ya abierta (se midió al conectar) y `codex mcp logout`, que falla sin llavero en el contenedor.

## Archivado 2026-12-24 — T-56 · Notas (bytes sin cambios)

SHA-256 del bloque: `74474e6b94b542ccfa9bb54c782dec404c1a47309214fc3111bf62f447824e86`.

**Notas**: Patrón: `mcp/kairos_mcp/auth.py:60,93` y `server/memory_platform/errors.py:14-16`. Son tres los 401 de `RequireBearer`, no dos (sin credencial, comprobación previa y rechazo durante la llamada), y los tres llevan la cabecera. Si llegó un token se mira en la petición, dentro de `error()`, y no en `Unauthorized`: así vale para todo 401 de `/v1`. **Actualizar desde la 0.6.0**: el Compose usa `${MEMORY_PUBLIC_URL:-}` y el paquete rápido lee el ajuste guardado, o vacío si no existe, de modo que ninguna instalación se queda sin MCP; quien tenga un Compose propio debe añadir la variable (`docs/operations-upgrade.es.md`). OpenAPI regenerado en `python:3.13`: 25 respuestas 401 ganan la cabecera (G4). **fix1** (revisión de la fase 15): `/mcp` sin barra final respondía 307 a `http://<Host>/mcp/`, y detrás de HTTPS el cliente perdía `Authorization`. `kairos-mcp` atiende ahora `/mcp` y `/mcp/` con el mismo endpoint; el MCP interno, igual. nginx no redirige: `location /mcp` pasa la ruta tal cual, también en el paquete rápido, que usa ese mismo fichero. La API y `kairos-mcp` ya no redirigen por una barra final (`redirect_slashes` apagado), así que sobra la ruta comodín de `/.well-known` de T-55. Corregida la nota C4 del plan.
- RED (fix1): `WithoutTheSlashTests` falló con 307 y `Location: http://localhost:8791/mcp/` donde se espera 401 (6 fallos y 1 error en 13 pruebas), y `NoRedirectTests` con 307 y `Location: http://evil.example/…` donde se espera 404 (6 fallos en 2 pruebas) · 2026-12-23

## Archivado 2026-12-24 — T-57 · Notas (bytes sin cambios)

SHA-256 del bloque: `6146c4f6930825d48815c29d59f9ee7ee2da3fa3042acdcbde2fe8e97f585c8d`.

**Notas**: Patrón: `server/memory_platform/auth.py:88-95` y `test_revocation_matrix.py`. Sin migración: el esquema 16 ya tenía las columnas. La matriz de revocación se repite entera con un token `oauth` (caducado, revocado, usuario deshabilitado, proyecto retirado y flujo abierto). Un `Auth` sin recursos rechaza todo token `oauth`. `issue_token` aún no tiene ruta: la usarán T-63 y T-69. Se adelanta de T-71 el 409 `reconnect_required` al rotar un `oauth`, porque la rotación daría una clave `mp_` sin recurso. **fix2** (revisión de la fase 15, CA-34): para `oauth` bastan los permisos del nivel en cada proyecto, sin `admin`; `ci` sigue con `_delegate`. **fix1** (CI de `896baa0`): los tipos del portal ganan `kind` y `client_name`, y `test_path_text` aparta el 404 de `/.well-known`. Una ruta nueva de la fase 16 tiene que entrar en las listas de `test_limits`, `test_capabilities`, `test_path_text` (si lleva parámetros) y `test_redaction_routes` (si escribe), y salir de `PENDING` en `test_oauth_metadata`.
- RED (fix2): `test_a_member_connects_an_agent_without_being_an_administrator` falló con `Forbidden`, con sesión y sin ella · 2026-12-23

## Archivado 2026-12-24 — T-59 · Notas (bytes sin cambios)

SHA-256 del bloque: `21b1ebbe36d7fe2cedd678bfd4f4e5da49b9c10c5f00f828a57dfa4eb7ccac13`.

**Notas**: T-59 fix1 (2026-12-23, Menores A-1, A-2, A-4 y A-5 de la revisión, y el recorrido de CSRF que falló en la CI de `b8e0a11`). RED: 31 fallos y 30 errores en 32 pruebas (`KeyError: 'retry-after'` y 201 donde se espera el rechazo; `/oauth/register` daba el sobre `/v1` en 413, 429 y 503). GREEN: `test_oauth_dcr`, `test_oauth_cimd`, `CsrfTests`, `test_redaction_routes` y `EveryTransactionTests`, 73 OK; nueve mutantes, todos detectados. Límite aceptado: quien ponga 10.000 registros desde muchas IP cierra el DCR a los clientes nuevos hasta que caduquen o un operador ejecute `prune-tables`; los que ya tienen `client_id`, CIMD y `kairos-mem` siguen. Patrón: `server/memory_platform/limits.py:142` (`RateLimiter`). La descripción nombraba también `custom-agents`; el diseño vigente (DC-06) y CA-48 lo excluyen, así que es un cliente desconocido. Decisiones: (1) sin `token_endpoint_auth_method` se rechaza, porque el RFC lo entiende como `client_secret_basic`; los tres clientes medidos envían `none`. (2) El cuerpo tiene que ser `application/json` y de 16 KB como máximo. (3) El host de loopback cuenta: `localhost` no vale por `127.0.0.1`. (4) Un host de `MEMORY_OAUTH_REDIRECT_HOSTS` solo vale en el puerto 443 y se vuelve a comprobar en cada uso. (5) Sin `MEMORY_PUBLIC_URL` o con `MEMORY_OAUTH_DCR=0`, la ruta responde 404. (6) Para `prune-tables`, «sin token» es `last_token_at` vacío, como en el diseño; además respeta un cliente con una concesión viva. No mira `api_keys`: la guarda del resolvedor de permisos no deja leerla desde `admin.py`. (7) El límite cuenta peticiones, también las rechazadas. El contrato de clientes decía 10 registros por hora; ahora dice 30, como la spec. **Para T-65**: un cliente registrado puede llamarse «Kairos Mem»; el consentimiento tiene que mostrar `Client.kind`. **Para T-63**: al emitir, poner `last_token_at` **en la misma transacción**: es lo único que salva a un cliente en uso de la limpieza de los 30 días.

## Archivado 2026-12-24 — T-60 · Notas (bytes sin cambios)

SHA-256 del bloque: `2729d4a2081c59519c81f4a7bc58c93f90e654db8969b9acdf074204ac324a5e`.

**Notas**: T-60 fix1 (2026-12-23, Menor A-3): `test_five_kilobytes` publica el documento válido comprimido de verdad con gzip y con deflate, menor de 5 KB; quitar la defensa de `egress.py` la hace fallar. Decisiones: (1) la dirección del documento tiene una forma cerrada: `https`, host en minúsculas, ruta, y sin puerto, consulta, fragmento, usuario, escapes ni segmentos `.` o `..`. (2) La API comprueba la lista antes de leer la copia: quitar un host de la lista deja fuera a sus clientes en cuanto se reinicia. (3) Una descarga fallida no recurre a la copia caducada. Tampoco se recuerda el fallo: cada intento vuelve a descargar, con 4 descargas a la vez como máximo, porque el proxy comparte sus túneles con Google. (4) `no-store` y `no-cache` se tratan como 5 minutos, el mínimo del diseño. (5) Una `redirect_uri` del documento que este servidor no admite no invalida el documento, pero nunca se acepta. (6) El registro de eventos guarda solo el tipo del error, no la dirección ni el host. (7) Cada copia nueva borra hasta 20 caducadas. **Para T-62**: ninguna ruta usa todavía `app.state.oauth_clients.resolve()`; `/oauth/authorize` tiene que pasar por su límite por IP antes de llamarlo, y comprobar la vuelta con `Client.accepts(uri, settings.oauth_redirect_hosts)`. No comprobado: una descarga real de `claude.ai` o `chatgpt.com` (CA-55).

## Archivado 2026-12-24 — T-62 · Notas (bytes sin cambios)

SHA-256 del bloque: `208ed33aa351a173a5b897452bb15c1626cb002e4e28c1a269403713b9dd8529`.

**Notas**: Sin migración: bastan las columnas del esquema 16. Decisiones: (1) el bloqueo de la decisión es `SELECT … WHERE status='pending' AND expires_at>… FOR UPDATE` y después el `UPDATE`, porque hay que leer `client_state` antes de borrarlo; el efecto es el de R4. (2) Un proyecto que no existe al decidir es 403, no 404: así 404 significa siempre «la petición ya no está». (3) Si el cliente ya no vale al decidir es 404, nunca su 401, que cerraría la sesión del portal. (4) Un parámetro vacío cuenta como ausente; un `scope` desconocido se ignora y solo es error si no queda ninguno. (5) Agotado el tope de descargas CIMD, 503 y no «cliente desconocido». (6) `redirect_to` viene siempre, y es `null` en el flujo de dispositivo. Límite aceptado: un cliente DCR sin token de más de 30 días puede borrarse entre la autorización y el canje; recibe `invalid_grant` y vuelve a registrarse. T-62 fix1 (2026-12-23): la CI de `6b73afe` (2.830 pruebas) falló solo en `test_no_except_exception_in_the_package_hides_a_failure_without_a_trace` (RED: `oauth_routes.py:190`): `authorize` guardaba la excepción y la registraba fuera del `except`. Ahora un solo `except Exception` registra y responde dentro; mismo evento, mismo 503 y mismo `Retry-After`. No hay más casos en los ficheros de OAuth. `test_observability`, `test_oauth_authorize` y `test_oauth_metadata`: 74 OK.

## Archivado 2026-12-24 — T-63 · Notas (bytes sin cambios)

SHA-256 del bloque: `6f51d69fbf12f4a2523a0d09ab7360845c52445d2db96f6aa79f7e058c179f07`.

**Notas**: Decisiones: (1) un `resource` ajeno en el canje es `invalid_grant` (CA-33); el ejemplo del contrato decía `invalid_target` y se ha corregido. (2) `invalid_client` 401 solo si el `client_id` no tiene la forma de un cliente; si la tiene pero no es el de la concesión, `invalid_grant`, sin consultar ni descargar nada (R11). (3) El canje de una concesión guarda en `expires_at` las 24 h de conservación, así que el barrido y `prune-tables` miran una sola columna. (4) El actor del canje es el usuario que aprobó, como `bootstrap`: sus permisos se comprueban con los de ese momento. (5) `urn:…:device_code` responde `unsupported_grant_type` hasta la fase 18. (6) Redacción: un bloque PEM sin final se rechaza antes de buscar tokens, en el servidor y en `client/`; así vale para todos los prefijos cuyo alfabeto tiene guion. Fuera a propósito: `code=` en una consulta y `Bearer` con una palabra larga.

## Archivado 2026-12-24 — T-65 · Notas (bytes sin cambios)

SHA-256 del bloque: `d5a1ff9fb2e33d6b0aa27c9788be410e52f11a20aca11a685f5c72d402f56eed`.

**Notas**: La página va en un módulo propio, `connect-page.ts`, y no en `entry-pages.ts`, porque el flujo de dispositivo (T-68) la reutiliza con `redirect_uri` nulo; por eso se amplía `Archivos`. Decisiones: (1) el título nunca lleva el nombre de una aplicación que no es la propia; un tipo desconocido se trata como sin verificar. (2) La vuelta solo se abre si es la dirección mostrada más la respuesta, y si es loopback, HTTPS o el esquema de una aplicación. (3) Un 403 al decidir relee la sesión y la petición y conserva lo elegido: cada `GET /v1/auth/me` renueva el token CSRF, así que otra pestaña abierta invalida el de esta. (4) No hay `<form>`: Intro en un campo no aprueba. Límites: un acceso con Google que falla vuelve a `/login` y hay que reabrir la petición desde el programa; si la sesión caduca con la página abierta, se vuelve a la misma petición pero lo elegido se pierde.

## Archivado 2026-12-24 — T-68 · Notas (bytes sin cambios)

SHA-256 del bloque: `0b92a621503e135272f0a62bf8634f3387a6fe41e83fceecfbce6bb061c94b3c`.

**Notas**: Reglas y pruebas: R15 `StartTests` y `RegistrationTests`; R16 y R17 `StartTests`; R18 y R19 `VerifyTests`; R20 `OwnerTests`; R21 `device-page.test.mjs`, `ReturnToTests` y E2E-04; R22 y R23 `PollTests`; R24 `LifeTests` y `test_an_approval_lasts_sixty_seconds`. Decisiones: (1) un código correcto no cuenta como intento, y uno mal formado se rechaza en la página sin preguntar al servidor. (2) `POST /oauth/device_authorization` y el sondeo tienen límites por IP propios, para que un equipo que espera no gaste los de los demás. (3) Quien pierde la respuesta con el token empieza de nuevo: repetir la pregunta revoca el token (R22). (4) `Archivos` crece con la página, sus pruebas, las tablas de rutas y la guía de operación.

## Archivado 2026-12-24 — T-69 · Notas (bytes sin cambios)

SHA-256 del bloque: `cafb060bbb037a7e43a851f48edde313e0e4c9b13ca43d72741b0f896c6dc56b`.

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

## Archivado 2026-12-24 — T-70 · Notas (bytes sin cambios)

SHA-256 del bloque: `e6e05da3c7d3faab1c5dca91c4bd029ab217ba89ce88ac164863339f44d555bf`.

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

## Archivado 2026-12-24 — T-71 · Notas (bytes sin cambios)

SHA-256 del bloque: `40a342c558632ac4dff4542cc88b8f7d06fc62b01fd2d6122623582fc4a36b14`.

**Notas**: Patrón: `store_access.py:290` (`rotate_key`). Patrón: `scripts/tests/test_contract_examples.py`.
- La rotación (R28, R29) y la clave nueva de la sonda como `service` ya están en T-69; el tipo «heredada» del portal, en T-70. Las pruebas de portal pendientes son `E2E-05-applications` y `E2E-03-agent-keys`.
- «Clave de una cuenta de servicio» se reconoce por la contraseña reservada de esas cuentas (`SERVICE_PASSWORD_HASH`), con la que nadie puede entrar. Por eso la orden respeta la clave de la sonda aunque `probe-provision` aún no la haya marcado.
- Solo se cuentan y revocan las claves que todavía entran. Marcar la clave reutilizada deja el evento `key.kind_set`, y se hace una vez.
- **Unión con T-68 (2026-12-24).** Los diez ejemplos del dispositivo se ejecutan contra el servidor, como los demás; se quitan `NOT_YET` y su guarda. Los diez coinciden. El único que no coincidía era `callback-declined`: el servidor escribe los espacios de la vuelta como `%20` (T-62 fix5) y el ejemplo llevaba `+`. Se corrige el ejemplo. El contrato es estable con todos sus ejemplos comprobados.
- **Cursor.** Según su documentación registra a la vez una dirección de loopback y `https://www.cursor.com/agents/mcp/oauth/callback`. Sin ese host en `MEMORY_OAUTH_REDIRECT_HOSTS`, `/oauth/register` rechaza las dos con 400 `invalid_redirect_uri`; con él, 201 (`test_oauth_dcr`). El comportamiento no cambia; queda en la guía de configuración. Sin probar con un Cursor real.
- Verificación de la unión: 64 módulos del servidor (los obligatorios, todos los `test_oauth_*` y los que usan `create_key`), 1356 pruebas, 0 fallos, errores y omitidas; web, 242 de 242 y `tsc` limpio; `e2e_portal` completo en Chromium, 29 de 29; `mcp/`, 189 OK; `scripts/tests`, 435 OK con 10 omitidas en Windows. OpenAPI regenerado en `python:3.13` sin cambios; respecto a `origin/main` no pierde ni cambia nada, y `kairos-mcp.json` es igual. `SUITE` completa: pendiente de la CI.
- **Revisión independiente (2026-12-24), M7.** «Retirar las claves anteriores» avisa de que también se retiran la clave de `--verify-key-file` y las de los guiones del administrador, y dice cómo sustituirlas antes. «Desde la 0.6.0» enlaza el cambio de `POST /v1/keys`.
- Verificación de M1 a M7: 28 módulos del servidor (los afectados y todos los de listas cerradas, con `test_no_password_reads`), 648 pruebas, 0 fallos, errores y omitidas; web, 243 de 243 y `tsc` limpio; `e2e_portal` completo en Chromium, 29 de 29; `scripts/tests`, 436 OK con 10 omitidas en Windows.

## Archivado 2026-12-25 — T-90 · Notas (bytes sin cambios)

SHA-256 del bloque: `c897e8881d6ecc56c91b0a9b1dbbd1406b400e26e756c89b76fce088f6c4fdb6`.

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

## Archivado 2026-12-25 — T-93 · Notas (bytes sin cambios)

SHA-256 del bloque: `b68542238e21704b233c5b09c405e5110cd85593d57335e813ef560a49048d27`.

**Notas**: Patrón: `web/tests/boundary-dom.mjs`.

**Evidencia (2026-12-24)**: `e2e_portal.py` entero en Chromium 156 con FastAPI y PostgreSQL reales, en un contenedor sin red con el `server/` y el `web/dist` de esta rama y datos sintéticos. No se ha usado ningún despliegue.
- **Primera ejecución, sobre `9d6d5e8`: 28 casos pasan y 6 fallan, los 6 por la prueba.** `E2E-08-seven-entries-redirects` leía el menú antes de dibujarse. `E2E-02-note-persistence-unicode`, `E2E-02-capture-off-no-transmission` y `E2E-03-correction-authority-tombstone` buscaban un `role=status` y el formulario tiene dos. `E2E-09-one-memory-card` usaba fechas fijas y la revisión empieza por la más reciente. `E2E-01-logout-readonly-ui` caía por el diálogo que dejaba abierto el anterior.
- **Con las correcciones, antes de unir T-92 y T-94: 40 pasan y 0 fallan.** La anterior dio 39 y 1: `A06-rules-observations-category-activity` miraba un anuncio que la relectura de la lista sustituye al momento, y ahora mira el recibo del diálogo.
- **Árbol unido con T-92, T-94 y los arreglos de su revisión, hasta `1f9919d`: 42 pasan y 0 fallan**, dos veces: antes y después de unir ese último commit. Los dos recorridos de T-92 no se habían ejecutado y fallaban por la prueba: `portal_details_flow` guardaba el token CSRF y luego abría otra página, que lo renueva; `member_exit_flow` buscaba por correo a una persona que aún no había entrado, y solo pasaba detrás de `sharing_flow`. En los dos, el portal estaba bien.
- **Comprobado también en el árbol unido**: `npm test`, 431 pruebas, `fail 0`; `tsc --noEmit` sin errores; `export-contracts.py --check` (Python 3.13), `test_portal_parity` (3), `test_docs_bilingual` (8), `test_manual_sections` (5), `test_no_personal_paths` (2) y `test_operator_programs` (4), `OK`. `SUITE`: pendiente de la CI.
- **Contrato de permisos de las herramientas**: al unir `1f9919d`, `export-contracts.py --check` y `test_tool_permissions` dieron rojo. El código consulta ahora `admin` en `team_brief`, `team_search` y `team_work_read`, y el contrato, que se deriva de él, habría dicho que lo exigen. Queda como `probed`, y `requires` sigue siendo `read`; también en la copia de `mcp/contract/`.
- **Casos nuevos**: `E2E-09-validate-keeps-extracted`, `E2E-09-correct-at-once` (dos personas corrigen y validan a la vez), `E2E-07-review-one-by-one`, `E2E-10-map-relations`, `E2E-01-two-pages` y `browser-console-clean`: la consola de todas las páginas, donde cada rechazo provocado está declarado en `PROVOKED`. Antes solo se guardaba la de una página y nadie la comprobaba. `E2E-06-sharing` cubre además la memoria que se leen los dos, la oferta de vuelta rechazada a 375 px y la expulsión con el proyecto abierto.
- **Defectos del portal, corregidos con su prueba en rojo primero**: (1) cada página que se abre renueva el único token CSRF de la sesión, y la otra pestaña recibía 403 en todo, también al buscar, hasta recargarla: ahora lee el token nuevo y envía una vez más, solo si la cuenta es la misma y nunca al responder a una aplicación. (2) Al abrir un proyecto se anunciaba como actividad nueva todo su historial, y las listas se leían dos veces. (3) El `pattern` del identificador no era válido con la opción `v` y el navegador no lo aplicaba. (4) Al rechazarse una validación o una retirada, el foco se perdía; el DOM simulado lo ocultaba, porque lo devolvía al rehabilitar el botón, y ya no lo hace. (5) Un 404 pedía volver a intentarlo.
- **Casos de `main` que ya no están con su nombre**: en `e2e_portal.py`, uno: `E2E-10-home-login-memory-default` es `E2E-10-home-login-home-default`. En `web/tests`, 17 de 117.
  - Ocho cambiaron en T-88 y siguen con otro nombre: ámbito no autorizado, entregas solo con metadatos, eventos sin envoltorio, directorio en Diagnóstico al crear usuarios, estado y texto de las operaciones, vista por defecto en Inicio, reglas y memorias por categoría, y tarea manual incierta. El del directorio es el caso «global creation refreshes directory…», que T-44 dejó sin formulario.
  - Seis eran de la contraseña y del alta de usuarios, que ya no existen (T-19 y T-44): entrar con contraseña (2), cerrar sesiones sin `account.sessions`, alta delegada (2) y alta denegada. En su lugar: «account.password opens nothing», «nobody creates a user from the portal», «own inventory is not offered without account.sessions» y las pruebas del acceso con Google.
  - Tres tienen equivalente en las claves de agente y en las esperas: «key creation disambiguates equal project names by ID», «a missing project selection focuses its labelled group» (T-69) y «only the limit codes wait: a refused start of the login…» (T-44).
- **Límites**: el arnés imita las rutas de nginx y simula Google y el modelo; no sirve el manual publicado (`/handbook`).
- Capturas repetidas con el portal nuevo y datos sintéticos: `mapa`, `buscar-contexto` y `memoria`, las de los README, y `corpus`, `actividad` y `operaciones`, que el manual de T-94 ya no enseña. Tampoco usa nadie `acceso.jpg` ni `manual-publicado.jpg`.
- **Para repetirlo**: `npm run build` en `web/` y `python -m memory_platform.tests.e2e_portal` en una imagen con PostgreSQL, Chromium y Playwright, sin ser `root`, con `web/dist` en `/web` y una carpeta de salida en `/qa`. `KAIROS_FOCUSED_BROWSER=people` ejecuta solo los casos de dos personas.

## Archivado 2026-12-25 — T-106 · Notas (bytes sin cambios)

SHA-256 del bloque: `3f29325bb9bedc907c4962ae27f163160a959ae46c1ed0b2976d86458b415bf8`.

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

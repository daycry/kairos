---
design: design.md
test-plan: test-plan.md
generacion:
  inicio: 2026-12-16T18:39:19Z
  fin: 2026-12-16T19:05:25Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 70000, cache_creacion: 250000, cache_lectura: 4000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 1.07          # estimado: 320.000 facturables / 300.000 tok/h
  duracion: 26m           # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
---

# 2026-12-16-identity-oauth

> Plan de implementación de «Identidad y autorización con OAuth»: Kairos entra solo con Google, emite sus propios tokens OAuth 2.1 (código con PKCE, dispositivo y CI), da propietario a los proyectos y los comparte, corrige el MCP según el informe de Social Scheduler, reorganiza el portal por tareas y extrae el cliente a `kairos-mem` (bloques K0 a K8, CA-01 a CA-75).

| | |
|---|---|
| **Fecha** | 2026-12-16 |
| **Estado** | borrador |
| **Tipo** | Nueva Funcionalidad |
| **Prioridad** | Alta |
| **Solicitante** | Daycry (`/goal` del 2026-12-16: «implementa todo… de la forma más limpia posible») |
| **Responsable** | Daycry |
| **Spec** | [`spec.md`](spec.md) — aprobada, CA-01 a CA-75 (CA-73 ampliado en `b140fcb`) |
| **Evaluación** | [`evaluation.md`](evaluation.md) — go con condiciones, 4 hitos, un PR por hito; no cubre K8 |
| **Diseño** | [`design.md`](design.md) — opción elegida O1 «servidor de autorización propio en `memory-api`»; DC-01 a DC-17 |
| **Ledger** | [`tasks.md`](tasks.md) — ledger canónico · [`test-plan.md`](test-plan.md) |

---

## Cuadro de mando

| Métrica | Estimado | Real | Confianza |
|--------|---------|------|-----------|
| Tiempo humano | **2.105,9 h** (1.754,9 h base +20 %) | 0 h | Media-Baja |
| Tiempo IA (ejecución) | **241,5 h** (201,3 h base +20 %) (+ 60,4 h supervisión) | 0 h | Media-Baja |
| Coste total | **105.294 €** de desarrollo + tokens ⚠️ verificar | 0 € | Media-Baja (desarrollo) / sin cifra (tokens) |
| Tokens IA | **60,38 M** (in 55,55 M / out 4,83 M) | 0 | Baja |
| Multiplicador productividad | **×7,0** | — | — |
| Tareas | **105** en 26 fases, 4 hitos y el bloque K8 | 0 hechas | — |

> **Frente a la evaluación** (1.436 h base, 1.723,2 h y 86.160 € con margen, 49,34 M tokens, 164,5 h IA base). El plan hereda las horas por bloque y no re-estima. La diferencia es K8, que la evaluación no cubría, y el trabajo que el diseño y el orquestador añadieron:
>
> | Origen | Qué añade | Horas base | Dónde |
> |---|---|---|---|
> | K8 (`kairos-mem`), estimado con la misma calibración | Contratos para un repo externo, extracción, CLI de contrato, plugin, `login`, integración, traslado y publicación | +263,0 h (290,0 h, de las que 27 h ya estaban en K5) | Fases 7, 8, 9 y 20, T-97 y T-105 |
> | DC-09 | Regla de contrato por dirección con registro y un mutante por G y F (no solo filtros `without_*`) | +16 h (8 + 8 de revisión a 1,0 ×) | T-06 |
> | DC-08 | Proxy `CONNECT` propio en lugar de una imagen de terceros | +10,5 h (6 + 4,5 a 0,75 ×) | T-35 |
> | CA-15 ampliado (`89c0619`) | `capabilities.projects` con permisos efectivos por proyecto | +8 h (4 + 4) | T-17 |
> | Orquestador: un ensayo aislado por hito | Etapas `h1` a `h3` del ensayo (H4 ya tenía CA-55) | +21 h (12 + 9 a 0,75 ×) | T-20, T-51, T-73 |
> | Redondeo | La evaluación da 158 h a la revisión de K4; 132 h × 1,2 = 158,4 h | +0,4 h | Fases 15 a 17 |
> | **Total** | | **+318,9 h base** | |
>
> Se mueven sin cambiar la suma: el `kairos login` de K5 (18 h + 9 h de revisión) pasa a `kairos-mem login` en K8-b (DC-14 → DC-17); el borrador del contrato de CA-48 (3 h + 1,5 h) y la lista de predicados de CA-70 (2 h + 1 h) se adelantan a H1. Con margen: 2.105,9 h humanas y 105.294 €, frente a 1.723,2 h y 86.160 €. Horas humanas e IA no se suman (LES-007).

---

## Estimación por hito y por fase

| Hito | Evaluación (base) | Plan (base) | Plan con margen | Coste € | Tokens | Horas IA (con margen) |
|---|---|---|---|---|---|---|
| H1 | 271,0 h | 307,8 h | 369,3 h | 18.465 € | 11,93 M | 47,7 h |
| K8 | — | 290,0 h | 348,0 h | 17.400 € | 10,15 M | 40,6 h |
| H2 | 299,5 h | 317,0 h | 380,4 h | 19.020 € | 10,39 M | 41,6 h |
| H3 | 452,0 h | 429,6 h | 515,6 h | 25.779 € | 14,64 M | 58,5 h |
| H4 | 413,5 h | 410,5 h | 492,6 h | 24.630 € | 13,27 M | 53,1 h |
| **Total** | **1.436 h** | **1.754,9 h** | **2.105,9 h** | **105.294 €** | **60,38 M** | **241,5 h** |

> K8 reúne las fases 7 a 9 (K8-a, tras H1 y en paralelo con H2) y 20 (K8-b, tras H3), más el traslado de `client/` y la publicación de H4. Las filas de hito agrupan cada tarea por su bloque: el traslado y la publicación cuentan en K8 aunque estén en fases de H4.

| Fase | Hito | Tareas | Estimado (h, con margen) | Tokens (in / out) | Coste € |
|------|------|--------|-------------|-------------------|---------|
| 1 — Puerta de entrada y mediciones de H1 (CA-07, CA-67, CA-48 borrador) | H1 | 5 | 21,0 | 2173 k / 189 k | 1.050 |
| 2 — Regla de contrato por dirección y alias del MCP (CA-02, CA-03, DC-09) | H1 | 3 | 72,6 | 1714 k / 149 k | 3.630 |
| 3 — MCP correcto: `structuredContent`, extracción, `confidence`, `/v1/auth/me` y Cloudflare (CA-01, CA-04 a CA-07, CA-09, CA-77) | H1 | 5 | 107,4 | 2536 k / 221 k | 5.370 |
| 4 — Esquema 16 y proyectos con propietario (CA-10, CA-12, CA-14) | H1 | 3 | 57,0 | 1346 k / 117 k | 2.850 |
| 5 — Compartir, búsqueda exacta y capacidades por proyecto (CA-11 a CA-13, CA-15) | H1 | 4 | 106,2 | 2508 k / 218 k | 5.310 |
| 6 — Cierre del hito H1: MCP correcto y proyectos propios | H1 | 3 | 12,3 | 867 k / 75 k | 615 |
| 7 — K8-a en el monorepo: contratos para un repositorio externo (CA-74, DC-17) | K8-a | 3 | 58,2 | 1374 k / 120 k | 2.910 |
| 8 — K8-a en `kairos-mem`: importación con historia y contratos vendorizados (F1) | K8-a | 3 | 31,2 | 737 k / 64 k | 1.560 |
| 9 — K8-a en `kairos-mem`: rediseño 1.0 sin `login` (F2; CA-72, CA-73, CA-75) | K8-a | 6 | 247,2 | 6905 k / 600 k | 12.360 |
| 10 — Salida controlada y configuración de Google (CA-21, CA-49, DC-08) | H2 | 3 | 70,2 | 1658 k / 144 k | 3.510 |
| 11 — Login con Google (CA-16 a CA-18, DC-01, DC-02) | H2 | 5 | 125,4 | 2961 k / 257 k | 6.270 |
| 12 — Sin contraseñas y «Mi cuenta» (CA-19, CA-20) | H2 | 3 | 43,8 | 1034 k / 90 k | 2.190 |
| 13 — Invitaciones, vínculos y recuperación por CLI (CA-22 a CA-27, DC-03) | H2 | 5 | 125,4 | 2961 k / 257 k | 6.270 |
| 14 — Cierre del hito H2: identidad con Google | H2 | 3 | 15,6 | 945 k / 82 k | 780 |
| 15 — Prototipo de clientes, metadatos, 401 y recurso (CA-28, CA-29, CA-35, CA-36) | H3 | 5 | 84,6 | 2712 k / 236 k | 4.230 |
| 16 — Clientes OAuth: propios, DCR y CIMD (CA-30, CA-31, DC-06, DC-15) | H3 | 3 | 79,8 | 1884 k / 164 k | 3.990 |
| 17 — Autorización, consentimiento, emisión y revocación (CA-32 a CA-34, CA-37 a CA-39) | H3 | 6 | 190,7 | 4503 k / 392 k | 9.534 |
| 18 — Dispositivo, token de CI y «Aplicaciones conectadas» (CA-40 a CA-46, CA-48) | H3 | 5 | 142,8 | 3372 k / 293 k | 7.140 |
| 19 — Cierre del hito H3: OAuth para clientes | H3 | 4 | 17,7 | 995 k / 86 k | 885 |
| 20 — K8-b en `kairos-mem`: `login`, integración y distribución (F3; CA-47, CA-72, CA-74, CA-75) | K8-b | 6 | 168,0 | 4822 k / 420 k | 8.400 |
| 21 — API aditiva del portal: A1 a A6 y A9 (CA-62 a CA-65, CA-67) | H4 | 3 | 93,0 | 2196 k / 191 k | 4.650 |
| 22 — Mapa con relaciones y estado de proyección (CA-69 a CA-71, DC-12) | H4 | 2 | 54,6 | 1289 k / 112 k | 2.730 |
| 23 — Portal orientado a tareas: armazón, Inicio, Memoria y Diagnóstico (CA-58 a CA-61, DC-11) | H4 | 3 | 87,0 | 2054 k / 179 k | 4.350 |
| 24 — Proyecto, mejoras P3, pruebas del portal y manual (CA-05, CA-08, CA-66, CA-68, CA-76) | H4 | 6 | 156,6 | 3699 k / 322 k | 7.830 |
| 25 — Despliegue, migración, documentación, traslado de `client/` y 0.5.0 (CA-50 a CA-53, CA-72) | H4 | 3 | 61,2 | 1445 k / 126 k | 3.060 |
| 26 — Revisión de seguridad, ensayo final y publicación conjunta (CA-54 a CA-57) | H4 | 7 | 77,4 | 2404 k / 209 k | 3.870 |
| **Total** | | **107** | **2.306,9** | **61096 k / 5313 k** | **115.344 €** |

---

## Presupuesto económico

**Coste = (horas × tarifa) + coste de tokens de IA.** Todos los importes en **EUR**.

### Supuestos (ajustables)

| Parámetro | Valor | Nota |
|-----------|-------|------|
| Tarifa de desarrollo | 50 €/h | Valor por defecto del kit; no hay `.claude/rates.json` |
| Modelo IA asumido | Claude Opus (implementa y revisa; sin Codex) | Decisión del usuario del 2026-12-14 |
| Precio input | ⚠️ verificar € / 1M tokens | Ejecutar la skill `rates-verify` |
| Precio output | ⚠️ verificar € / 1M tokens | Ídem |
| Tipo de cambio | 1 USD = 0,92 € | Valor por defecto |
| Margen de contingencia | 20 % | Sobre horas base humanas e IA, revisión incluida |
| Supervisión humana | 25 % de las horas IA | Valor por defecto |
| Ratio tokens → hora IA | 300.000 tok/h facturables | Default no calibrado, como en la evaluación |
| Tokens por hora humana base | 30.800 en implementación, revisión e integración; mediciones y revisiones de hito con horas IA propias | Método de la evaluación |
| Reparto entrada/salida | 92 % / 8 % | Ídem |
| Revisión | 1,2 × K4; 1,0 × lo expuesto a clientes o permisos (también el almacén de tokens, la CLI de contrato y `login` de K8); 0,75 × operación; 0,5 × resto | Factores de la evaluación aplicados a K8 |

### Desglose

| Concepto | Cálculo | Importe |
|----------|---------|---------|
| Desarrollo (humano, base) | 1.754,9 h × 50 €/h | 87.745 € |
| Margen de contingencia | +20 % sobre desarrollo base (351,0 h) | 17.549 € |
| Tokens IA (input) | 55,55 M × precio input | ⚠️ verificar |
| Tokens IA (output) | 4,83 M × precio output | ⚠️ verificar |
| **Total estimado (con margen)** | | **105.294 € + tokens ⚠️ verificar** |

---

## Previsión de tokens (por hito)

Base: Claude Opus · sin precio verificado.

| Hito | Input (tok) | Output (tok) | Total (tok) | Coste € |
|------|------------|-------------|-------------|---------|
| H1 | 10,97 M | 0,95 M | 11,93 M | ⚠️ verificar |
| K8 | 9,34 M | 0,81 M | 10,15 M | ⚠️ verificar |
| H2 | 9,56 M | 0,83 M | 10,39 M | ⚠️ verificar |
| H3 | 13,47 M | 1,17 M | 14,64 M | ⚠️ verificar |
| H4 | 12,21 M | 1,06 M | 13,27 M | ⚠️ verificar |
| **Total** | **55,55 M** | **4,83 M** | **60,38 M** | **⚠️ verificar** |

**Método de estimación:** 30.800 tokens facturables por hora humana base (implementación, revisión e integración), heredado de la evaluación; las mediciones (CA-67, CA-07, R-04) y las revisiones del diff de cada hito y de cada bloque de K8 llevan horas IA propias (3, 4, 3 y 2,5 h) a 300.000 tok/h. La lectura de caché no cuenta.

---

## Productividad IA (humano vs. IA)

| KPI | Valor |
|-----|-------|
| Horas humanas estimadas | 2.105,9 h (1.754,9 h base) |
| Horas IA (ejecución) | 241,5 h (201,3 h base) |
| Supervisión humana | 60,4 h |
| **Horas totales (IA + supervisión)** | **301,9 h** |
| Horas ahorradas | 1.804,0 h |
| **Ahorro** | **85,7 %** |
| **Multiplicador de productividad** | **×7,0** |
| FTE equivalentes *(opcional)* | 11,3 |

> Horas con el +20 % aplicado. Las horas IA son un supuesto (tokens ÷ 300.000): access-control midió un −21 % en sus fases con horas, pero no midió sus bucles de revisión, que llegaron al fix12; no se rebaja la cifra. No incluyen el reloj de la suite en contenedor, de los ensayos ni de Chromium.

---

## Resumen ejecutivo

El plan ejecuta los nueve bloques de la spec en 105 tareas y 26 fases, con la opción O1 del diseño: el servidor de autorización vive en `memory-api`, en módulos pequeños y sin dependencias nuevas (PyJWT ya está en la imagen). Respeta el corte de la evaluación (H1 MCP correcto y proyectos propios, H2 identidad con Google, H3 OAuth para clientes, H4 portal y cierre) y añade K8, la extracción del cliente a `kairos-mem`: K8-a tras H1 y en paralelo con H2, K8-b (`kairos-mem login`) tras H3, y la publicación conjunta en H4. Cuesta 2.105,9 h humanas (105.294 € con margen) y unas 242 h de ejecución IA; la revisión adversarial y de seguridad sigue siendo la partida mayor.

### Objetivos

- Cero contraseñas: todo acceso entra con Google y toda credencial nueva sale de un flujo OAuth con consentimiento, proyectos, nivel y caducidad (CA-16 a CA-21, CA-32 a CA-46).
- Claude Code, Codex y OpenCode se conectan sin cabecera, completan el flujo y reconectan tras revocar (CA-55).
- Proyectos con propietario que se comparten sin escalar permisos (CA-10 a CA-15).
- El MCP no falla en la primera llamada de un agente nuevo y devuelve `structuredContent` (CA-01 a CA-09).
- `kairos-mem` 1.0.0 se instala y funciona sola, con su CLI de contrato para custom-agents (CA-72 a CA-75).
- Revisión de seguridad con cero hallazgos altos abiertos (CA-56) y contratos que solo crecen (CA-52).

---

## Datos necesarios para un informe completo

- [x] **Requisitos funcionales** confirmados por el solicitante (spec aprobada, CA-01 a CA-75)
- [x] **Alcance** cerrado (spec «Alcance»; K8 por `f19a39e`, `53a3659` y `b140fcb`)
- [x] **Criterios de éxito / métricas** acordados
- [ ] **Accesos y credenciales**: falta el cliente OAuth de Google de prueba de CA-55, que aporta el usuario (T-99)
- [x] **Entornos** disponibles: PostgreSQL efímero, Compose aislado `kairos-oauth-*`, Chromium en Docker
- [x] **Stakeholders**: el usuario valida cada PR y cada publicación
- [ ] **Dependencias externas**: cierre de access-control (T-01) y custom-agents 5.0.0, que publica su propia sesión
- [x] **Restricciones** conocidas (`CLAUDE.md`, diseño §1)
- [ ] **Tarifa/hora y supuestos de coste**: sin `.claude/rates.json` ni precio de tokens verificado

---

## Valores medidos

Los rellenan las mediciones antes de las tareas que dependen de ellas.

| Medición | Tarea | Resultado | Decisión |
|---|---|---|---|
| Índices candidatos de la versión 16 (CA-67) | T-02 | 2026-12-17, repetida tras la revisión de fase (`ca898a9`): consultas A1 a A3 según DC-11, 1 M memorias, 1 M eventos, 2 M trabajos y 200 k sesiones repartidos en 730 días, `VACUUM ANALYZE` y 30 repeticiones ([JSON](measurements/v16-indexes.json)). p95 sin → con índice: Mapa `supersedes` 405 → 7,4 ms (build 2,2 s); `memory_items (project_id, occurred_at, id)` 277/60/456 → 0,16/0,34/0,24 ms (3,1 s); `jobs (project_id, created_at, id)` 931/786 → 0,14/0,16 ms (4,6 s); `jobs (project_id, state, created_at, id)` 294/556 → 0,12/0,22 ms (14,0 s); `sessions (project_id, started_at, id)` 60/43 → 0,14/0,16 ms (1,7 s). Informativas (CA-67): recuentos por estado de trabajos 514 ms (con el índice de estado empeora a 1720 ms), recuentos de validación 1168 ms (sin candidato), actividad por agente desde `events` 24 ms (índice existente) | **Entran cuatro**: Mapa, `memory_items (project_id, occurred_at, id)`, `jobs (project_id, created_at, id)` y `jobs (project_id, state, created_at, id)`. **No entra** `sessions` (`A2_sessions_since` sin índice ya está en 43 ms). La primera pasada (consultas inventadas, sin `VACUUM`) queda sustituida. **Riesgo para H4**: los recuentos de `/v1/overview` (validación 1,2 s y trabajos por estado 0,5 s sobre un proyecto de 1 M/2 M) no tienen índice que los arregle; T-84 (A1) debe resolverlos con contadores o con caché acotada, no con estos índices |
| Abstención por defecto en el MCP (CA-07) | T-03 | 2026-12-17, `bc39829`, banco `retrieval-eval` con el proveedor simulado (umbral 0,2022): `search` y `context` sin abstención recall@5 1,000, recall@10 1,000, MRR 0,972; con abstención por defecto recall@5 0,958, recall@10 0,958, MRR 0,937, abstención correcta 0,50 y falsa 0,042. La consulta del informe («Pinterest permisos») pasa de 10 resultados a `abstained: true` sin resultados. Con `nomic-embed-text` el umbral no está calibrado: on y off coinciden | **No se activa por defecto**: el recall del banco baja (1,000 → 0,958), y CA-07 solo la permite si no baja. T-10 publica `confidence` en `search` y `context` y deja la abstención como opción explícita (`abstain: true`), que el cliente puede pedir |
| Cliente real: Claude Code 2.1.357 (R-04, P-21) | T-54 | 2026-12-23, `claude mcp add --transport http` + `claude mcp login`. **Completa el flujo.** Descubre `oauth-protected-resource/mcp` → `oauth-authorization-server`; no pide `openid-configuration`. DCR con CIMD apagado; con CIMD anunciado usa `https://claude.ai/oauth/claude-code-client-metadata`. `redirect_uri` `http://localhost:<aleatorio>/callback`. PKCE S256, `state` y `resource=<url>/mcp` en autorización y token; `scope=read write`; token con método `none`. Guarda el `client_id` y lo reutiliza (con el mismo puerto) en el siguiente login; llama a `/oauth/revoke` antes de reconectar y al salir. Token revocado sin refresh: «Needs authentication», sin abrir el navegador. Espera 301 s | Sin cambios en T-55. Ver C1, C2, C3, C4 y C5 |
| Cliente real: Codex CLI 0.180.0 (R-04, P-21) | T-54 | 2026-12-23, `[mcp_servers.probe] url` + `codex mcp login`. **Completa el flujo.** `GET /mcp` sin token (espera el 401) → `oauth-protected-resource/mcp` → `oauth-authorization-server`, dos veces; no pide `openid-configuration`. DCR con CIMD apagado; con CIMD anunciado usa `https://chatgpt.com/oauth/codex/client.json`. `redirect_uri` `http://127.0.0.1:<aleatorio>/callback`. PKCE S256, `state` y `resource=<url>/mcp` en autorización y token; `scope=read write`; token con método `none`. Se registra de nuevo en cada login y no revoca el token anterior. Token revocado sin refresh: servidor «unavailable, authentication required». Espera 301 s | Sin cambios en T-55. Ver C1, C3, C4, C5 y C6 |
| Cliente real: OpenCode 1.19.6 (R-04, P-21) | T-54 | 2026-12-23, `opencode.json` (`type: remote`) + `opencode mcp auth`. **Completa el flujo.** `POST /mcp` (`initialize`, 401) → `oauth-protected-resource/mcp` → `oauth-authorization-server`; no pide `openid-configuration`. **Solo DCR**: ignora CIMD y sin DCR falla. `redirect_uri` fija `http://127.0.0.1:19876/mcp/oauth/callback`. PKCE S256, `state` y `resource=<url>/mcp` en autorización y token; `scope=read write`; token con método `none`. **Dos registros por login** (uno si ya guardaba cliente) y otro la primera vez que arranca sin credenciales; no revoca al salir. Token revocado sin refresh: «needs authentication». Espera 5 min (leído; 380 s medidos con el arranque) | Sin cambios en T-55. Ver C1, C3, C4 y C6 |

### Clientes reales: condiciones y consecuencias para H3 (T-54)

**Cómo se midió.** `scripts/prototype-oauth-clients.py` en loopback, dentro de un contenedor `node:24-slim` desechable con los paquetes npm oficiales, `HOME` vacío, sin sesión en ningún proveedor y con un navegador falso que sigue la URL. El servidor imita DC-06 y DC-07: el `issuer` y el recurso comparten origen, y los tres clientes lo aceptan. No hay refresh, `openid-configuration` responde 404 y se anuncia el flujo de dispositivo. Cada variante cambia una opción. Lo marcado **(leído)** sale del código publicado; el resto está medido.

**`openid-configuration`: ningún cliente la necesita.** Los tres completan el flujo con 404 en esa ruta y solo la prueban cuando falta `oauth-authorization-server` (Codex, también cuando faltan los metadatos del recurso). T-55 no la añade.

**Metadatos que envían al registrarse.** Los tres: una `redirect_uri`, `grant_types: [authorization_code, refresh_token]`, `response_types: [code]`, `token_endpoint_auth_method: none` y `scope: "read write"`. Claude Code y Codex añaden `application_type: native`; OpenCode, `client_uri`. `client_name`: `Claude Code (<nombre local del servidor>)`, `Codex` y `OpenCode`.

**Refresh y dispositivo.** Si se les da un refresh token, los tres lo usan ante un 401, y Claude Code y Codex también antes de caducar. Sin él, los tres aceptan la respuesta y piden reconectar a mano. Ninguno usa el flujo de dispositivo para un MCP aunque se anuncie; Codex y Claude Code lo llevan solo para sus propias pasarelas (leído). Sin navegador local, Claude Code y Codex aceptan pegar la URL de vuelta.

- **C1 · DCR debe admitir `refresh_token` en `grant_types` (T-59; contradice DC-06).** DC-06 exige que los `grant_types` estén entre los dos admitidos. Con esa regla, el registro responde 400 y **los tres clientes fallan**. Si el servidor responde 201 con la lista recortada a `authorization_code` (RFC 7591 §3.2.1 permite sustituir valores), los tres completan el flujo. El documento CIMD de Claude Code y el de Codex también declaran `refresh_token` (T-60).
- **C2 · Purgar un cliente DCR hace fallar el siguiente login de Claude Code (T-59, CA-30).** Claude Code reutiliza el `client_id` guardado, también el de un login abandonado. Si se ha purgado, `/oauth/authorize` lo rechaza en el navegador y el cliente no se entera: espera 5 min, falla y solo entonces olvida el `client_id`; el login siguiente se registra de nuevo y funciona. `claude mcp logout <nombre>` evita la espera. Codex y OpenCode se registran en cada login y no se ven afectados. La purga necesita una antigüedad mínima amplia, y la página de error de «cliente desconocido» (T-62) debe dar ese remedio.
- **C3 · El nivel pedido será siempre `write` (T-55, T-65, CA-34).** Los tres piden todo lo que anuncia `scopes_supported`, así que el consentimiento preseleccionará Escritura y no Lectura. Los tres aceptan un token con menos nivel del pedido. Un `scope="read"` en el `WWW-Authenticate` lo cambia en Codex y OpenCode, no en `claude mcp login`. Hay que decidir si CA-34 lo da por bueno.
- **C4 · Los metadatos de `/mcp` son imprescindibles (T-55, T-56).** Si faltan los metadatos del recurso, Claude Code y OpenCode no mandan `resource`, y DC-06 responde `invalid_request`. La prueba de nginx debe cubrir `/.well-known/oauth-protected-resource/mcp`. El 401 de `kairos-mcp` tiene que llegar también a un `GET /mcp` sin token. **Corrección (2026-12-23, revisión de la fase 15)**: esta nota decía que ya lo hacía, y no era así: `/mcp` sin barra final respondía 307 hacia `http://<Host>/mcp/`, y detrás de HTTPS el cliente perdía `Authorization`. La medición no lo vio porque su servidor de prueba atendía `/mcp` directamente. Desde T-56 fix1, `/mcp` y `/mcp/` responden lo mismo, sin redirección.
- **C5 · CIMD (T-60, P-21).** Los hosts son `claude.ai` y `chatgpt.com`; OpenCode no tiene. Los documentos miden 345 y 461 bytes, sin redirecciones y con `max-age=300`. Claude Code y Codex prefieren CIMD en cuanto se anuncia, y el anuncio es global: con un solo host en la lista, el otro cliente recibiría un rechazo en el navegador, sin volver a DCR (deducido de C2). Si se activa, deben ir los dos hosts, y DCR debe seguir activo para OpenCode. Los documentos registran `http://localhost/callback` y `http://127.0.0.1/callback` **sin puerto**: la regla de puerto libre de DC-06 tiene que aplicarse también a CIMD.
- **C6 · Límite de registro y credenciales huérfanas (T-59, T-70, DC-15).** Con 10 registros por hora e IP caben 5 logins de OpenCode, y una oficina tras una misma IP lo agota pronto; conviene subirlo. Codex al reconectar y OpenCode al salir no revocan el token anterior: «Aplicaciones conectadas» acumulará entradas vivas del mismo cliente.
- **C7 · `iss` no es opcional (T-62).** Con `authorization_response_iss_parameter_supported: true`, Claude Code y Codex rechazan una vuelta sin `iss`; OpenCode la acepta. Sin el anuncio, Codex cambia a `/callback/<id>` y a una URL de CIMD distinta por servidor. DC-06 ya lo cumple; falta la prueba de que `iss` es idéntico a `issuer`.
- **C8 · `localhost` y plazos (T-59, T-62).** Claude Code registra `localhost`, así que la excepción de DC-06 es obligatoria. Los clientes esperan unos 5 min y la concesión `pending` vive 10: aprobar después del quinto minuto lleva a un puerto cerrado.

### Clientes reales contra el servidor de H3 (T-67, 2026-12-23)

**Cómo se midió.** API, kairos-mcp, `memory-egress`, PostgreSQL y nginx con el `nginx.conf` del repositorio, sobre `dfc5dd1`, en contenedores Linux aislados. HTTPS con una CA de prueba. La aprobación la hizo un guion con una sesión sembrada, por las rutas del portal; las herramientas las llamó el cliente real con un modelo simulado.

| Programa | Registro | Resultado con `/mcp` y `/mcp/`, por HTTP y HTTPS |
|---|---|---|
| kairos-mem 1.4.3 | Cliente propio | Entrar, guardar, sincronizar, buscar, `status`, `doctor` y salir |
| Claude Code 2.1.357 | CIMD, o DCR con CIMD apagado | Entrar, 34 herramientas, leer, escribir, revocar y volver a entrar |
| Codex CLI 0.180.0 | CIMD, o DCR con CIMD apagado | Lo mismo |
| OpenCode 1.19.6 | Siempre DCR | Lo mismo |

- `memory-egress` descargó los documentos reales de `claude.ai` y `chatgpt.com`, y el servidor los aceptó.
- **C5, confirmada:** con un solo host en `MEMORY_OAUTH_CIMD_HOSTS`, el otro cliente no entra y la página de error no le ayuda. Se corrige en la fase 18.
- **C2 y C6, confirmadas** contra el servidor real.
- Tras revocar, los cuatro piden entrar de nuevo; ninguno abre el navegador solo.

---

## Análisis de impacto

La tabla de ficheros de `design.md` §5 es la referencia; aquí, solo lo que el plan añade o precisa.

- **`server/memory_platform/`** — módulos nuevos de O1 (`oidc.py`, `egress.py`, `egress_proxy.py`, `oauth_routes.py`, `oauth_clients.py`, `store_oauth.py`, `store_identity.py`, `routes_identity.py`, `routes_overview.py`, `mcp_aliases.py`); escritores nuevos en `store_access.py`; versión 16 en `schema.sql`.
- **`mcp/kairos_mcp/`** — alias, `structuredContent`, `WWW-Authenticate` y `KAIROS_PUBLIC_URL`.
- **`web/`** — armazón de 7 entradas, nueve paneles nuevos y `entry-pages.ts`; rutas nuevas en `nginx.conf`.
- **Contratos** — regla de DC-09 con `contract_growth.json` y la línea base `contracts_base_6d8590b`; `kairos-oauth-clients.md`; `mcp-write-tools.json` y los eventos «golden» en `docs/contracts/`.
- **Operación** — `memory-egress` y red `oidc-egress` en `docker-compose.yml`; secreto de Google en `deploy-memory.py`; `server/VERSION` como origen único.
- **`client/`** — se traslada a `daycry/kairos-mem` en H4 y deja solo `client/README.md`.
- **`daycry/kairos-mem`** (fuera de este repo) — historia importada, CLI de contrato v1, almacén de tokens, `setup`, plugin de los tres clientes, `login`, CI con `kairos-it` y release 1.0.0.

---

## Cambios arquitectónicos

- O1: servidor de autorización propio dentro de `memory-api`, con tokens opacos `mpo_` en `api_keys` y el resolvedor de siempre (diseño §4).
- Una sola tabla de concesiones para código y dispositivo y un solo consentimiento (DC-05, DC-06).
- Salida controlada `memory-egress` para Google y CIMD (DC-08); la salida general de `memory-api` sigue hasta la Iniciativa 5.
- Regla de contratos por dirección con alias G3 y sin combinadores en la raíz (DC-09).
- Cliente fuera del monorepo: `kairos-mem` con CLI de contrato v1 y un solo dueño de la captura (DC-17, CA-73, CA-74).

---

## Decisiones del planner

Cierran las preguntas que el diseño (§7) y `plan-extraccion.md` dejaban al plan. Ninguna reabre una decisión del usuario.

| ID | Decisión | Motivo |
|---|---|---|
| D-P1 | Un índice candidato entra en la versión 16 si baja su consulta de > 50 ms a < 10 ms de p95 y se construye en ≤ 60 s sobre el fixture de T-02 | Propuesta de DC-05, fijada antes de medir |
| D-P2 | La prueba del origen de versión va en `test_versions.py` (hoy ya lee la versión del cliente en `:148-169`); `mcp/VERSION` se conserva como copia que el test compara con `server/VERSION` | El contexto de construcción de `mcp/` no ve `server/` |
| D-P3 | Choque de nombre al aceptar una invitación → `invitation_invalid`, invitación sin usar y `link-identity` | Propuesta del diseño (§7) |
| D-P4 | A5 saca las tareas tocadas de las etiquetas de las memorias de la sesión; A9 usa el latido que ya registra el trabajador (`test_worker_heartbeat.py`) y, si no cubre a un ocioso, lo declara | La versión 16 no se reabre |
| D-P5 | Eventos «golden»: la primera versión sale del monorepo en T-23; desde T-78 los regenera la CI de `kairos-mem` y el monorepo los vendoriza con commit y hash | Concilia DC-17 («se generan en Kairos») y `plan-extraccion.md` §2.2 («los genera `kairos-mem`»); en los dos casos es la única dependencia inversa y no es código |
| D-P6 | CLI de contrato en `contracts/cli/v1/` con `contract: "1"` (cadena) | Manda el repo dueño (`plan-extraccion.md` §5.2, acordado con custom-agents); DC-17 decía `contract/cli.v1.json` y un entero |
| D-P7 | `kairos-mem login` solo tras H3 (T-77), aunque `plan-extraccion.md` F2 lo pruebe antes contra un servidor simulado | Orden fijado por el diseño y el orquestador |
| D-P8 | La CI de `kairos-mem` usa una imagen candidata `0.5.0-rc.h3` en GHCR (T-75), solo con OK; sin él, imágenes locales y el trabajo de CI espera a H4 | `plan-extraccion.md` F3 pide H3 por digest; la evaluación no publica 0.5.0 hasta H4 |
| D-P9 | `code_*` (tree-sitter) fuera de 1.0.0 salvo que el usuario conteste otra cosa a U-1; `@daycry/kairos-mem` también en npm (U-2) | Propuestas de `plan-extraccion.md` §10 |
| D-P10 | Si `store_access.py` supera ~700 líneas, se parte en mixins que terminan en `_access_changed` y se declara como ampliación del candidato de ADR | Diseño §6 |
| D-P11 | Ledger compacto: tareas fusionadas por fase, supervisión solo por fase y comandos abreviados en la cabecera de `tasks.md` | Límite de 120 KB del orquestador |

---

## Dependencias y prerequisitos

- **access-control cerrada** antes de tocar `store_auth.py`, `store_access.py` o `auth.py` (T-01).
- **K8-a** empieza tras el PR de H1; **K8-b**, tras el de H3 y la imagen candidata (o su alternativa local).
- **Cliente OAuth de Google de prueba** del usuario antes del ensayo de CA-55 (T-99 → T-102).
- **custom-agents 5.0.0** publica a la vez que `kairos-mem` 1.0.0, con la entrada en el marketplace `daycry` (su sesión; fuera del plan).
- **OK expreso del usuario** para cada `docker compose up` de ensayo, cada PR, cada publicación en npm o GHCR y el cliente de Google.

---

## Criterios de aceptación (global)

- [ ] CA-01 a CA-75 cerrados en `tasks.md`, cada uno con su evidencia
- [ ] Migraciones solo aditivas; la versión 16 definida una vez (CA-51)
- [ ] Contratos que solo crecen frente a su base; 34 herramientas MCP en el mismo orden (CA-03, CA-52)
- [ ] Revisión de seguridad sin altos abiertos y cada medio decidido (CA-56)
- [ ] Suites de servidor, MCP, portal, scripts y `kairos-mem` con 0 fallos y 0 omitidos (CA-57)
- [ ] Ensayo de CA-55 con los tres clientes y aceptación de la distribución de CA-75 registrados
- [ ] Nada publicado ni desplegado sin el OK del usuario

---

## Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|-------------|---------|------------|
| Bucles largos de revisión en K4 (como el fix12 de access-control) | Alta | Alto | Revisión a 1,2 ×; lista MUST por RFC como pruebas negativas; corregir la clase entera en el primer fix |
| access-control sin cerrar al empezar H1 | Media | Alto | Puerta T-01; mientras tanto, solo tareas que no tocan los tres módulos |
| Un cliente MCP no carga los alias o no completa el flujo | Media | Alto | `tools/list` con los tres clientes en el ensayo de H1; prototipo R-04 al empezar H3; CA-55 |
| SSRF por CIMD o por la salida | Media | Alto | CIMD apagado por defecto, lista exacta, sin direcciones no globales ni redirecciones |
| La regla nueva de contratos deja pasar un daño que la anterior detectaba | Media | Alto | Mutantes de todos los daños actuales más uno por G y F; se revisa como código de seguridad |
| Corte sin retrocompatibilidad de `kairos-mem` 1.0.0 | Alta | Alto | Publicación conjunta en H4 con guía de actualización; el servidor sigue aceptando `mp_` |
| Los ensayos tocan la instalación viva | Baja | Alto | Proyectos `kairos-oauth-*`, OK previo, sin recrear servicios reales |
| El ledger supera 120 KB | Alta | Bajo | `ledger-archive.py` al cerrar cada fase; notas breves |
| Revisor y autor con el mismo modelo (CA-56) | Media | Medio | Instancia de Opus con contexto propio que no implementó la superficie; matriz hallazgo → test |

---

## Métricas de éxito

- Claude Code, Codex y OpenCode completan OAuth sin cabecera y reconectan tras revocar (CA-55, registrado en el ledger).
- Una credencial revocada recibe 401 en la petición siguiente en `/v1`, ambos `/mcp` y un flujo abierto (CA-35).
- `kairos-mem` sola: login, captura y búsqueda correctos en los tres clientes (CA-75).
- Horas IA medidas por tarea e intento frente a las estimadas, para calibrar `CALIBRATION.md`.

---

## Changelog del plan

| Fecha | Cambio | Autor |
|-------|--------|-------|
| 2026-12-16 | Creación del plan sobre `b140fcb`: 105 tareas en 26 fases; hereda la evaluación por bloque y estima K8 con su calibración; usa `plan-extraccion.md` de `kairos-mem` (`cf50419`) | planner |
| 2026-12-17 | Añade T-106 (CA-76) en la fase 24: reconfigurar la generación de texto desde el portal y `memory-admin` sin deshacer el sellado, a petición del usuario. Suma 16 h base (19,2 h con margen, 960 €, 495 k tokens); las tablas de resumen por bloque y de coste conservan la estimación de creación más este delta | orquestador |
| 2026-12-17 | Añade T-107 (CA-77) en la fase 3: el servidor descarta `<private>…</private>`, a propuesta de `kairos-mem` (paridad con claude-mem). Suma 6 h base (7,2 h con margen, 360 €, 185 k tokens); la compresión en el cliente queda fuera, para `kairos-mem` 1.x | orquestador |
| 2026-12-17 | Reparto de la memoria decidido por el usuario: CA-74 cambia y entran CA-78 a CA-81 (`kairos-mem` local primero con sincronización, journal útil, curación de memoria, proveedor intercambiable kairos-mem o claude-mem). Las fases 9 y 20 (K8) quedan pendientes de reestimar con el plan de `kairos-mem` | orquestador |
| 2026-12-17 | Reestimación de K8 con el plan local primero de `kairos-mem` (c657f24): fase 9 de 108,5 a 206 h base, fase 20 de 92 a 140 h base; +174,6 h con margen y +8.730 € | orquestador |

---

## Siguiente paso

Con el **OK del plan** del usuario, `implementer` (Claude Opus) ejecuta fase a fase en `feat/oauth-identity`, marcando `tasks.md` como ledger canónico. La primera tarea ejecutable es **T-01** (puerta de access-control); tras ella pueden ir en paralelo T-02, T-03 y T-04. Las tareas de K8 se ejecutan en `daycry/kairos-mem`. Al terminar cada hito, `qa` con `test-plan.md` y el PR con el OK del usuario.

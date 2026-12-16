---
generacion:
  inicio: 2026-12-16T17:56:25Z
  fin: 2026-12-16T18:04:39Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 45000, cache_creacion: 180000, cache_lectura: 2500000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 0.75          # estimado: 225.000 facturables ÷ 300.000 tok/h
  duracion: 8m            # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
---

# 2026-12-16-identity-oauth

> Evaluación de coste y conveniencia de la iniciativa «Identidad y autorización con OAuth» (bloques K0 a K7, 71 criterios), para decidir si se planifica, en qué orden y en cuántos hitos.

| | |
|---|---|
| **Fecha** | 2026-12-16 |
| **Estado** | en-revision |
| **Prioridad global** | Alta |
| **Solicitante** | Daycry (encargo del orquestador; `/goal`: «implementa todo incluyendo el análisis de oauth», «de la forma más limpia posible») |
| **Spec** | [`spec.md`](spec.md) (estado `aprobada`, commit `6148188` con CA-69 a CA-71) |
| **Plan** | [`improvement-plan.md`](improvement-plan.md) (2026-12-16; hereda estas cifras por bloque y añade K8) |
| **Características evaluadas** | 8 bloques (K0 a K7) + 3 líneas transversales |

---

## Cuadro de mando

| Métrica | Total estimado | Confianza |
|--------|----------------|-----------|
| Esfuerzo humano equivalente | **1.723,2 h** (1.436 h base +20 %), de las que 786 h son revisión (655 h base: adversarial por bloque y revisión de seguridad) | Media-Baja: las horas humanas no se han registrado en ninguna iniciativa |
| Tiempo IA (ejecución) | **197,4 h** nominales (164,5 h base +20 %) (+ 49,3 h supervisión); **≈ 156 h** si se repite la desviación de access-control en las fases medidas (−21 %) | Media-Baja |
| Coste | **86.160 €** de desarrollo + tokens IA ⚠️ verificar | Media-Baja (desarrollo) / sin cifra (tokens) |
| Tokens IA facturables | **~49,3 M** (in 45,4 M / out 3,9 M) | Baja |
| Multiplicador productividad | **×7,0** | — |
| Características | **8 bloques** (71 criterios de aceptación) | — |

> Horas humanas (lo que vale el trabajo) y horas IA (lo que tarda el ciclo) van por separado y no se suman (LES-007). Es la iniciativa más grande del plan director: 3,0 veces access-control en horas base (1.436 h frente a 485 h). Calendario orientativo: de 4 semanas al ritmo de la Iniciativa 3 (≈ 7 h IA por día) a unas 14 semanas al ritmo medido de access-control (≈ 2 h IA por día, frenado por los bucles de revisión).

---

## Resumen ejecutivo

Se presupuestan los ocho bloques de la spec: K0 (informe de Social Scheduler), K1 (proyectos propios y compartir), K2 (identidad con Google), K3 (invitaciones y recuperación), K4 (servidor de autorización OAuth 2.1), K5 (dispositivo, CI y aplicaciones conectadas), K6 (despliegue, ensayo y revisión) y K7 (portal orientado a tareas, con el Mapa con relaciones de CA-69 a CA-71). El total es de **1.723 h humanas equivalentes (86.160 € con margen)** más tokens, con **~197 h nominales de ejecución IA**. K4 concentra el riesgo y el 20 % del coste: Kairos pasa a ser servidor de autorización, y su revisión se presupuesta a 1,2 veces la implementación.

El reconocimiento sobre `6148188` confirma los hechos de la spec y añade seis que cambian el coste o el orden:

1. **access-control no está cerrada.** Su spec sigue `aprobada` y su ledger, en 94 de 106 tareas: faltan la revisión del diff de los hitos B y C, la revisión de seguridad (fase 17) y el ensayo de cierre (fase 18) (`2026-11-19-access-control/tasks.md:1967-2837`). El análisis (§10) fija que esta iniciativa empieza cuando aquella se cierre, y K1, K2 y K4 reescriben los mismos módulos (`store_auth.py`, `auth.py`, `api_keys`).
2. **La regla de contrato es más estricta de lo que dice P-20.** Además de exigir `required` idéntico, `tool_differences` compara cada herramienta clave a clave y solo tolera las adiciones con su propio filtro `without_*` (`test_contract_additive.py:75-120`), y un cambio de texto en una descripción es una violación (`layout`, `:36-38`). Marcar los nombres antiguos como «obsoleto» en su descripción (CA-02) rompe la regla; hay que anunciarlo con una clave añadida (`deprecated: true`) o ampliar la regla. Hay 61 apariciones de los nombres antiguos en `kairos-mcp.json`.
3. **No hay biblioteca JOSE.** `server/memory_platform/requirements.txt` solo trae `httpx` para HTTP; validar la firma RS256 del `id_token` necesita una dependencia nueva, que además debe entrar en el paquete sin conexión. La elección va al diseño (la API de la biblioteca no se ha verificado en esta evaluación).
4. **«Conectar un agente» sin clave (CA-08, P3) depende de K4**: las órdenes sin cabecera solo funcionan con OAuth. Y la spec entrega los P3 «dentro de la estructura de K7». Por eso K0 se parte: lo de servidor y MCP va primero y los P3 del portal van con K7.
5. **El Mapa solo dibuja aristas de hechos.** `graph_data` crea un enlace por hecho nativo y nada más (`store_graph.py:67-106`), así que sin extracción todas las memorias salen aisladas. `capabilities.features` no existe todavía en `models.py`: CA-71 lo añade al contrato de `/v1/auth/me`.
6. **La versión 16 se define entera en el primer hito que toca el esquema (K1)**, pero incluye los índices de K7 (CA-67), cuyo coste hay que medir antes. La medición y las decisiones D-04 y D-07 deben estar cerradas antes del primer hito.

Se propone **cuatro hitos, un PR por hito**: **H1 «MCP correcto y proyectos propios»** (K0 servidor y MCP, K1; 325 h), **H2 «Identidad con Google»** (K2, K3 y la salida controlada de K6; 359 h), **H3 «OAuth para clientes»** (K4, K5; 542 h) y **H4 «Portal y cierre»** (K7 con los P3 de K0, ensayo y revisión de seguridad de K6; 496 h). Veredicto: **go con condiciones**: cerrar antes access-control, pasar por `architect`, medir primero y resolver la marca de obsolescencia del contrato.

---

## Requerimientos recibidos

Cada característica es un bloque de la spec, con su mismo nombre.

| ID | Característica | Requisito origen (ref.) | Clase | ¿Claro? |
|----|---------------|-------------------------|-------|---------|
| K0 | Informe de Social Scheduler | spec §K0 · CA-01…CA-09 | Defecto + capacidad nueva, **visible para clientes** | Parcial: la marca «obsoleto» de CA-02 choca con la regla de contrato (hecho 2); P-20 decide `required` |
| K1 | Proyectos propios y compartir | spec «Proyectos propios», «Compartir» · CA-10…CA-15 | Capacidad nueva | Sí; D-05 (forma de `capabilities`) al diseño |
| K2 | Identidad con Google | spec «Login», «Flujo web» · CA-16…CA-21 | Capacidad nueva + retirada de contraseñas | Sí; D-03 y la biblioteca JOSE al diseño |
| K3 | Invitaciones y recuperación | spec «Invitaciones», «Vínculo por CLI» · CA-22…CA-27 | Capacidad nueva | Sí |
| K4 | Servidor de autorización OAuth 2.1 | spec «Tokens» a «Revocación» · CA-28…CA-39 | Capacidad nueva, **visible para clientes** | Sí en el qué; D-02 (quién sirve `/oauth/authorize`) y D-06 al diseño. R-04 (clientes reales) sin verificar |
| K5 | Dispositivo, CI y aplicaciones conectadas | spec «Flujo de dispositivo», «Token de CI» · CA-40…CA-48 | Capacidad nueva | Sí; CA-47 depende de P-24 (resuelta: entra) |
| K6 | Despliegue, ensayo y revisión | spec «Salida hacia Google» · CA-49…CA-57 | Proceso + documentación | Parcial: D-01 (forma del proxy de salida); CA-55 necesita un cliente de Google de prueba que debe crear el usuario |
| K7 | Portal orientado a tareas y Mapa con relaciones | spec §K7 · CA-58…CA-71 | Capacidad nueva + reorganización | Parcial: D-07 (forma de `overview` e índices), D-08 (redirecciones); CA-69 no fija el tope de aristas (hoy 100 enlaces por respuesta) |

**Ambigüedades / información que falta:**

- Marca de obsolescencia (CA-02) frente a la regla de contrato (hecho 2): decisión de diseño antes del plan.
- Tope de nodos y aristas del Mapa con las aristas estructurales (CA-69): hoy `graph_data` corta en 100 enlaces (`store_graph.py:104`); con cinco tipos de arista nuevos el tope se agota antes. Supuesto: se mantiene el tope y se prioriza por tipo.
- Reparto entre «revisor distinto» (CA-56) y «Opus implementa y revisa» (decisión del usuario del 2026-12-14): supuesto, una instancia de revisión con contexto propio y lentes de OAuth; no es un modelo distinto.
- Cuenta de Google de prueba y cliente OAuth de prueba para CA-55: dependencia del usuario, sin fecha.

---

## Datos necesarios para una evaluación completa

- [x] **Requerimientos** completos y sin ambigüedades (salvo las cuatro anteriores)
- [x] **Alcance** de cada característica acotado (qué entra y qué NO)
- [x] **Criterios de aceptación / éxito** por característica (71, con 27 GWT)
- [x] **Restricciones** (CLAUDE.md: fixtures aislados, migraciones aditivas, contrato MCP)
- [ ] **Dependencias externas** identificadas: falta el cliente OAuth de prueba de Google (CA-55) y el cierre de access-control
- [x] **Contexto técnico** del proyecto disponible (reconocimiento sobre `6148188`)
- [ ] **Tarifa/hora y supuestos de coste** confirmados: no hay `.claude/rates.json`; tarifa por defecto y precio de tokens sin verificar

---

## Supuestos económicos (ajustables)

**Coste = (horas × tarifa) + coste de tokens de IA.** Importes en **EUR**.

| Parámetro | Valor | Nota |
|-----------|-------|------|
| Tarifa de desarrollo | 50 €/h | Valor por defecto del kit (no hay `.claude/rates.json`) |
| Modelo IA asumido | Claude Opus 5.5 (implementa y revisa; sin Codex por decisión del usuario) | Base de la previsión de tokens |
| Precio input | ⚠️ verificar € / 1M tokens | Sin `precioTokens` fiable; ejecuta la skill `rates-verify` |
| Precio output | ⚠️ verificar € / 1M tokens | Ídem |
| Tipo de cambio | 1 USD = 0,92 € | Valor por defecto del kit |
| Margen de contingencia | 20 % | Sobre horas base humanas e IA, revisión incluida |
| Supervisión humana | 25 % de las horas IA | Valor por defecto |
| Ratio tokens→hora IA | 300.000 tok/h facturables | **Default no calibrado**: `CALIBRATION.md` tiene tres filas, todas `(estimado)` |
| Tokens por hora humana base | 30.800 en implementación y revisión; mediciones y revisión de hito con horas IA propias | Método de access-control, heredado de la Iniciativa 3 (−1 % en el agregado de fases con horas) |
| Reparto entrada/salida | 92 % / 8 % | Igual que access-control |
| Revisión adversarial | **1,2 ×** en K4; **1,0 ×** en K1, K2, K3, en la parte de K0, K5 y K7 expuesta a clientes o a permisos; **0,75 ×** en el código de operación de K6; **0,5 ×** en el resto | Retro de la Iniciativa 2 (el doble en servicios expuestos); K4 sube por ser servidor de autorización (R-01) |
| Tokens facturables | entrada no cacheada + creación de caché + salida | La lectura de caché no cuenta |

**Método de esfuerzo humano**: estimación por componentes sobre el código medido (rutas, comandos, pantallas, tablas y tests nuevos, con su `fichero:línea`). Es un punto medio realista sin colchón; el margen se aplica después.

**Calibración aplicada**:

- **`CALIBRATION.md`**: tres filas sin ratio medido (mediana de 0 muestras), así que se usa el default de 300.000 tok/h. Las tres retros piden lo mismo: la revisión como partida propia (≥ 0,5 ×, el doble en servicios expuestos), la revisión del diff de cada hito (≥ 2 h IA), un intento completo por cada fix en código de operación y ~4 h IA por medición.
- **access-control (Iniciativa 4, sin retro todavía)**: en sus fases 1 a 13, con horas medidas, la suma de filas da 50,45 h IA frente a 64,0 h estimadas (−21 %). La fila TOTAL de su ledger dice 41,52 h y no cuadra con la suma de sus filas; se toma la suma. Lo que no midió son los bucles de revisión: la fase 1 llegó al fix12 y la fase 9, al intento 8, y la iniciativa ocupó 26 días de calendario (2026-11-19 a 2026-12-15) para 94 tareas. Por eso la cifra nominal no se rebaja, y el −21 % se da solo como cota.
- **Revisión**: 655 h base, el 46 % del total y el 89 % de la implementación (736 h); en access-control fue el 83 %. Sube por K4 a 1,2 × (LES-001 y LES-009).
- **Mediciones previas** como tareas propias al principio de su hito (10 h IA): banco de recuperación para la abstención (CA-07, 4 h), coste de los índices de la versión 16 sobre una tabla grande (CA-67, 3 h) y prototipo del flujo OAuth con los tres clientes reales contra un servidor simulado (R-04, 3 h).
- **Revisión del diff de cada hito**: 2,5 h IA × 4 hitos (retro de la Iniciativa 3: se estimaron 0,13 h y fueron 3,41 h).
- **Medir antes de fijar metas**: la abstención por defecto en el MCP (CA-07) depende de una medición; ninguna cifra del presupuesto depende de su resultado.
- **Doctrina del plugin**: LES-001 y LES-009 (la revisión es la partida grande), LES-005 (TDD encarece la ejecución y abarata la revisión: los 27 GWT van a tests), LES-007 (horas humanas e IA por separado) y LES-008 (coste de proceso aparte).
- La memoria del proyecto (`docs/knowledge/`) no tiene lecciones aprobadas; hay cuatro candidatas pendientes, dos de ellas recogidas arriba («revisar cada fix como código nuevo» y «recrear un servicio de Compose pierde sus overrides»). El diario no tiene entradas de esta iniciativa. No existe `docs/CONSTITUTION.md`.

---

## Evaluación por característica

### K0 — Informe de Social Scheduler (visible para clientes)

- **Requisito origen**: spec §K0; CA-01…CA-09.
- **Descripción**: quita los fallos que hacen fallar la primera llamada de cada agente (Cloudflare, nombres de parámetros, `structuredContent` como texto) y los resultados vacíos (extracción apagada, abstención), añade `project_ids` y `scopes` a `/v1/auth/me` y los seis P3 del portal.
- **Complejidad**: Media-Alta.
- **Esfuerzo**: 193 h base (231,6 h con margen) · confianza Media. Se parte en dos:
  - **K0-a, servidor y MCP (H1)**: 127 h base (70 h de implementación + 57 h de revisión). Cloudflare en la guía y en la sonda 6 h; alias y regla de contrato (P-20, filtros `without_*`, marca de obsolescencia) 22 h; `structuredContent` en 22 herramientas con su `outputSchema` 18 h; estado y reproceso de la extracción 14 h; `confidence` 6 h; `/v1/auth/me` 4 h. Revisión a 1,0 × en lo visible para clientes (44 h) y a 0,5 × en el resto.
  - **K0-b, P3 del portal (H4, dentro de K7)**: 66 h base (44 h + 22 h de revisión a 0,5 ×). Seis mejoras con pruebas en los dos niveles; «Conectar un agente» necesita K4.
- **Previsión IA**: 5,47 M in / 0,48 M out tok (19,8 h IA base, más 4 h de la medición de CA-07) · ⚠️ verificar €.
- **Coste**: (231,6 h × 50 €/h) + tokens = **11.580 € + tokens**.
- **Impacto / áreas afectadas**: `mcp/kairos_mcp/translate.py:162-174`, `tools.py`, `docs/contracts/kairos-mcp.json`, `server/memory_platform/tests/test_contract_additive.py`, `models.py:129-141`, `app.py:430-438`, `worker.py:337`, `config.py:738`, `web/src/*`.
- **Dependencias y prerequisitos**: P-20 y la marca de obsolescencia decididas en el diseño; K0-b necesita K4 (órdenes sin clave) y la estructura de K7.
- **Riesgos**: R-09 de la spec (regla de contrato); el hallazgo de CPU de la validación de entrada de kairos-mcp (retro de la Iniciativa 2) puede reaparecer al añadir `anyOf` para los alias obligatorios.
- **Incógnitas / preguntas abiertas**: si la abstención se activa por defecto (se decide tras medir, CA-07).

### K1 — Proyectos propios y compartir

- **Requisito origen**: spec «Proyectos propios», «Compartir», «Buscar con quién compartir»; CA-10…CA-15.
- **Descripción**: propietario por proyecto, creación con cuota, miembros con tres niveles que pasan por `_delegate`, transferencia, búsqueda exacta y capacidades nuevas. Abre la versión 16 del esquema entera.
- **Complejidad**: Media-Alta.
- **Esfuerzo**: 127 h base (152,4 h con margen) · confianza Media. Desglose: versión 16 completa con todas las tablas, columnas e índices de la iniciativa y su test aditivo 10 h; propietario y creación con cuota 10 h; miembros y niveles 14 h; transferencia y asignación por el admin 6 h; búsqueda exacta con límite 5 h; `capabilities` (D-05) 6 h; caché de permisos (`test_auth_cache.py`) 5 h; tests 10 h; revisión 61 h (1,0 × salvo el esquema, a 0,5 ×).
- **Previsión IA**: 3,60 M in / 0,31 M out tok (13,0 h IA base) · ⚠️ verificar €.
- **Coste**: (152,4 h × 50 €/h) + tokens = **7.620 € + tokens**.
- **Impacto / áreas afectadas**: `schema.sql:4,304-328`, `store_auth.py:214-225,257`, `store_access.py`, `models.py:122`, `app.py`, `test_capabilities.py`, `test_migrations_additive.py`.
- **Dependencias y prerequisitos**: access-control cerrada; D-04 y D-07 cerradas y la medición de CA-67 hecha (la versión 16 lleva los índices de K7).
- **Riesgos**: escritor nuevo de permisos que no vacía la caché de `auth_scope.py`; un cambio de esquema que obligue a reabrir la versión 16 en un hito posterior.
- **Incógnitas / preguntas abiertas**: ninguna de alcance.

### K2 — Identidad con Google

- **Requisito origen**: spec «Login», «Flujo web», «Identidad»; CA-16…CA-21.
- **Descripción**: OIDC con Google en el portal, `actor_identities`, sesión local como hoy, retirada de todo uso de contraseñas (410 en las rutas y en `admin set-password`) y «Mi cuenta» sin contraseña.
- **Complejidad**: Alta.
- **Esfuerzo**: 156 h base (187,2 h con margen) · confianza Media. Desglose: módulo OIDC (descubrimiento, JWKS en caché, validación del `id_token`, biblioteca JOSE nueva en la imagen y en el paquete sin conexión) 18 h; proveedor OIDC simulado con su JWKS 10 h; `state`, `nonce` y PKCE (D-03), callback y sesión 12 h; retirada de contraseñas, 410 y test de que nada lee `password_hash` 10 h; casos negativos de CA-17 8 h; arranque sin configuración y secreto en fichero (CA-21) 8 h; «Mi cuenta» en los dos niveles 8 h; fallos de login por IP 4 h; revisión 78 h (1,0 ×).
- **Previsión IA**: 4,42 M in / 0,38 M out tok (16,0 h IA base) · ⚠️ verificar €.
- **Coste**: (187,2 h × 50 €/h) + tokens = **9.360 € + tokens**.
- **Impacto / áreas afectadas**: módulo OIDC nuevo, `auth.py:88-124`, `passwords.py`, `app.py:421-438`, `admin.py`, `config.py`, `requirements.txt`, `web/src/account-panel.ts`, `scripts/deploy-memory.py`.
- **Dependencias y prerequisitos**: K1 (versión 16); la salida controlada (K6-a) en el mismo hito; biblioteca JOSE elegida en el diseño.
- **Riesgos**: R-02 de la spec (quedarse fuera): mitigado por K3 en el mismo hito; validación criptográfica con huecos (algoritmo `none`, claves fuera del JWKS).
- **Incógnitas / preguntas abiertas**: P-25 (instalaciones sin Internet) queda como requisito documentado.

### K3 — Invitaciones y recuperación

- **Requisito origen**: spec «Invitaciones», «Aceptar una invitación», «Vínculo por CLI»; CA-22…CA-27.
- **Descripción**: invitaciones del admin de un solo uso, aceptación con Google que crea usuario, identidad y proyecto personal, vínculos pendientes y los comandos de recuperación de `memory-admin`.
- **Complejidad**: Media.
- **Esfuerzo**: 104 h base (124,8 h con margen) · confianza Media-Alta. Desglose: invitaciones (crear, revocar, hash, solo admin) 10 h; aceptación con proyecto personal, accesos y concurrencia 14 h; vínculos pendientes consumidos en el callback 8 h; `link-identity`, `set-admin`, `unlink-identity`, `list-identities` y `bootstrap --google-email` con protección del último admin 12 h; test de la guía (CA-27) 8 h; revisión 52 h (1,0 ×).
- **Previsión IA**: 2,95 M in / 0,26 M out tok (10,7 h IA base) · ⚠️ verificar €.
- **Coste**: (124,8 h × 50 €/h) + tokens = **6.240 € + tokens**.
- **Impacto / áreas afectadas**: `admin.py:365-420`, `store_auth.py:281`, módulo de invitaciones nuevo, `docs/identity.md`.
- **Dependencias y prerequisitos**: K2 (callback de Google); K1 (proyecto personal con propietario).
- **Riesgos**: carrera en la aceptación simultánea (CA-24); `admin.py` es código de operación que cambia a menudo (retro de la Iniciativa 3).
- **Incógnitas / preguntas abiertas**: ninguna.

### K4 — Servidor de autorización OAuth 2.1 (visible para clientes)

- **Requisito origen**: spec «Tokens» a «Revocación por protocolo»; CA-28…CA-39.
- **Descripción**: metadatos RFC 9728 y RFC 8414, CIMD y DCR, Authorization Code con PKCE S256 e `iss`, consentimiento, tokens `mpo_` ligados al recurso en `api_keys`, `WWW-Authenticate` en `kairos-mcp` y `memory-api`, y revocación RFC 7009.
- **Complejidad**: Muy alta.
- **Esfuerzo**: 290 h base (348 h con margen) · confianza Media-Baja. Desglose: metadatos 6 h; `WWW-Authenticate` en los dos servicios 8 h; `kind`, `client_id` y `resource` en el resolvedor y ligado al recurso 14 h; DCR con límite por IP y purga 12 h; CIMD seguro frente a SSRF, por la salida controlada, con caché y servidor simulado 18 h; `/oauth/authorize` y la vista de consentimiento (D-02) 18 h; códigos, `/oauth/token` y revocación por reutilización 14 h; `/oauth/revoke` 6 h; CSRF, origen, `frame-ancestors` y `state` 6 h; test estático del resolvedor (CA-39) 4 h; cliente OAuth de pruebas 12 h; test de que ningún token sale a un host externo 4 h; consentimiento en los dos niveles del portal 8 h; rutas de nginx 2 h; revisión 158 h (1,2 ×).
- **Previsión IA**: 8,22 M in / 0,71 M out tok (29,8 h IA base, más 3 h del prototipo de R-04) · ⚠️ verificar €.
- **Coste**: (348 h × 50 €/h) + tokens = **17.400 € + tokens**.
- **Impacto / áreas afectadas**: módulo nuevo de servidor de autorización, `auth.py`, `store_auth.py:349-384`, `limits.py`, `mcp/kairos_mcp/auth.py:60,76,93`, `mcp/kairos_mcp/errors.py`, `web/nginx.conf:32-81`, `web/src/` (consentimiento).
- **Dependencias y prerequisitos**: K2 (login con Google para el consentimiento); salida controlada (CIMD); prototipo con los tres clientes al empezar (R-04).
- **Riesgos**: R-01 (un fallo afecta a todo el acceso), R-03 (SSRF por CIMD), R-04 (un cliente no completa el flujo). Es la fase con más probabilidad de bucles largos de revisión, como la fase 1 de access-control (hasta el fix12).
- **Incógnitas / preguntas abiertas**: qué URL de CIMD usa cada cliente (P-21, se verifica en CA-55).

### K5 — Dispositivo, CI y aplicaciones conectadas

- **Requisito origen**: spec «Flujo de dispositivo», «Token de CI», «Aplicaciones conectadas», «Claves heredadas», «Rotación»; CA-40…CA-48.
- **Descripción**: RFC 8628 con la página de código, token de CI desde el portal, lista y revocación de tokens, claves heredadas, rotación, clave de servicio de la sonda, `kairos login` en el cliente y el contrato para custom-agents.
- **Complejidad**: Alta.
- **Esfuerzo**: 150 h base (180 h con margen) · confianza Media. Desglose: flujo de dispositivo con sondeo, `slow_down` y límite de intentos 20 h; token de CI y el cambio de `POST /v1/keys` 8 h; «Aplicaciones conectadas» del usuario y del admin 14 h; heredadas y `revoke-legacy-keys` 6 h; rotación 4 h; credencial de servicio de la sonda y `verify` 5 h; `kairos login` (loopback, `--device`, aviso a 14 días, reloj controlado) 18 h; contrato de custom-agents con su test 7 h; pruebas de portal 4 h; revisión 64 h (1,0 × en dispositivo, CI y aplicaciones; 0,5 × en el resto).
- **Previsión IA**: 4,25 M in / 0,37 M out tok (15,4 h IA base) · ⚠️ verificar €.
- **Coste**: (180 h × 50 €/h) + tokens = **9.000 € + tokens**.
- **Impacto / áreas afectadas**: servidor de autorización, `store_access.py:62-346`, `admin.py`, `client/` (`bin`, `lib`, `tests`), `web/src/access-panel.ts`, `docs/contracts/`.
- **Dependencias y prerequisitos**: K4 (el mismo consentimiento, tokens `mpo_`).
- **Riesgos**: R-05 (phishing del dispositivo); el cliente guarda el token donde hoy va la clave y debe conservar sus permisos de fichero.
- **Incógnitas / preguntas abiertas**: ninguna de alcance.

### K6 — Despliegue, ensayo y revisión

- **Requisito origen**: spec «Salida hacia Google», «Despliegue»; CA-49…CA-57.
- **Descripción**: proxy de salida con lista permitida y su guarda, URL pública, secreto de Google en el despliegue, migración desde 0.4.2, documentación y versión 0.5.0, ensayo con los tres clientes reales y revisión de seguridad.
- **Complejidad**: Media (Alta en la revisión de seguridad).
- **Esfuerzo**: 126 h base (151,2 h con margen) · confianza Media-Baja. Se parte en dos:
  - **K6-a, salida controlada (H2)**: 31,5 h base. Proxy y guarda sobre `docker compose config` 12 h; `MEMORY_PUBLIC_URL` y secreto en `deploy-memory.py` 6 h; revisión 13,5 h (0,75 ×: código de operación, un intento más por fix).
  - **K6-b, cierre (H4)**: 94,5 h base. Test de nginx 2 h; migración con datos de 0.4.2 6 h; documentación, CHANGELOG, tabla de paridad y 0.5.0 14 h; ensayo de CA-55 16 h; revisión 16,5 h; **revisión de seguridad de CA-56 40 h** (24 h de revisión y 16 h de fixes con su revisión completa).
- **Previsión IA**: 3,57 M in / 0,31 M out tok (12,9 h IA base) · ⚠️ verificar €.
- **Coste**: (151,2 h × 50 €/h) + tokens = **7.560 € + tokens**.
- **Impacto / áreas afectadas**: `docker-compose.yml:179,354-367`, `scripts/deploy-memory.py`, `web/nginx.conf`, `docs/{architecture,identity,configuration,operations}.md`, `CHANGELOG*.md`, `VERSION`.
- **Dependencias y prerequisitos**: CA-55 necesita un cliente OAuth de Google de prueba creado por el usuario y una instancia aislada; CA-56, todo el diff.
- **Riesgos**: aprendizaje 3 de la Iniciativa 2 y gotcha de la Iniciativa 3: `docker-compose.yml` y `nginx.conf` los usa la instalación viva; el número de hallazgos de seguridad no se conoce de antemano (las 16 h de fixes son un supuesto).
- **Incógnitas / preguntas abiertas**: D-01 (forma del proxy).

### K7 — Portal orientado a tareas y Mapa con relaciones

- **Requisito origen**: spec §K7; CA-58…CA-71 (CA-69 a CA-71 añadidos en `6148188`).
- **Descripción**: Inicio como vista por defecto, menú de 12 a 7 entradas con una casa por dato, ficha de memoria única, Proyecto y Diagnóstico, API aditiva A1 a A9 (sin A7), manual reescrito y Mapa con aristas estructurales, lista cerrada de predicados y estado de la proyección.
- **Complejidad**: Alta.
- **Esfuerzo**: 245 h base (294 h con margen) · confianza Media-Baja. Desglose:
  - API (A1 10 h, A2 con cursor e índices en cinco listados 12 h, A3 4 h, A4 4 h, A5 6 h, A6 4 h, A9 4 h): 44 h.
  - Portal: Inicio 14 h; menú, vistas absorbidas y redirecciones (D-08) 14 h; ficha de memoria 12 h; Proyecto (Compartir, Claves, Conectar agente) 10 h; Diagnóstico 6 h; reescribir las pruebas existentes (117 casos de DOM en `web/tests/` y el arnés de Chromium) 14 h; manual y su test 6 h; paridad 2 h: 78 h.
  - **Mapa con relaciones (CA-69 a CA-71)**: aristas estructurales acotadas en `graph_data` con un test por tipo 14 h; estilo y filtro por tipo en el Mapa 4 h; lista cerrada y versionada de predicados en `docs/integration.md` con su estilo 6 h; `capabilities.features` en `/v1/auth/me` y avisos en Proyecto e Inicio 6 h: 30 h.
  - Revisión: 93 h (1,0 × en lo que decide visibilidad: A1, A4, A6, A9, Diagnóstico y `capabilities.features`; 0,5 × en el resto).
- **Previsión IA**: 6,94 M in / 0,60 M out tok (25,2 h IA base, más 3 h de la medición de CA-67) · ⚠️ verificar €. El Mapa supone 1,54 M tokens y 5,1 h IA base (6,2 h con margen), dentro de los 1,5 a 2 días que calcula el orquestador si se suma su ciclo de revisión.
- **Coste**: (294 h × 50 €/h) + tokens = **14.700 € + tokens** (Mapa: 50 h base, 60 h con margen, 3.000 €).
- **Impacto / áreas afectadas**: `web/src/memory-portal.ts:7-21,34,144-148,438-448,501-540` (695 líneas), `web/src/memory-map.ts`, `server/memory_platform/store_graph.py:67-106`, `portal_store.py`, `store_documents.py:244-255`, `models.py` (`Capabilities`), `docs/manual.md`, `docs/integration.md`.
- **Dependencias y prerequisitos**: K1, K3 y K5 (Compartir, invitaciones, Claves); índices en la versión 16 medidos antes (H1); CA-70 es la entrada del bloque F2 de custom-agents.
- **Riesgos**: R-11 (índices bloquean escrituras en `admin migrate`); R-12 (romper las pruebas del portal y los hábitos); el tope de 100 enlaces del Mapa se agota antes con cinco tipos de arista nuevos.
- **Incógnitas / preguntas abiertas**: tope y prioridad de aristas en el Mapa; D-07 y D-08.

### Líneas transversales (no son características, pero se presupuestan aparte)

| Línea | Base | Con margen | Coste | Tokens (in / out) | Horas IA base | Motivo |
|---|---|---|---|---|---|---|
| Revisión adversarial y de seguridad | 655 h | 786 h | 39.300 € | (incluida en cada bloque) | (incluida) | 1,2 × K4; 1,0 × K1, K2, K3 y las partes expuestas de K0, K5 y K7; 0,75 × operación de K6; 0,5 × resto; 40 h de CA-56 |
| Mediciones previas | 13 h | 15,6 h | 780 € | 2,76 M / 0,24 M | 10,0 h | CA-07 (4 h) y CA-67 (3 h) al empezar H1; prototipo de R-04 (3 h) al empezar H3 |
| Revisión del diff de cada hito | 16 h | 19,2 h | 960 € | 2,76 M / 0,24 M | 10,0 h | 4 hitos × 2,5 h IA (≥ 2 h): retro de la Iniciativa 3 |
| Integración y cierres de hito | 16 h | 19,2 h | 960 € | 0,45 M / 0,04 M | 1,6 h | Suite completa, contratos regenerados, ledger archivado y PR en cada hito |
| Proceso (spec, evaluación, diseño y plan) | — | — | tokens | medido en `generacion:` | ~2–3 h IA | LES-008: diseño con `architect` y plan, fuera del total |

---

## Comparativa

Ordenada por el orden de trabajo recomendado. Las horas incluyen la revisión de cada bloque.

| # | Característica | Hito | Complejidad | Horas (con margen) | Coste € | Tokens | Riesgo | Prioridad | Confianza |
|---|---------------|------|-------------|-------|---------|--------|--------|-----------|-----------|
| K0 | Informe de Social Scheduler (a: servidor y MCP; b: P3 del portal) | H1 (a) y H4 (b) | Media-Alta | 231,6 h (152,4 + 79,2) | 11.580 € | 5,95 M | Medio | Alta | Media |
| K1 | Proyectos propios y compartir | H1 | Media-Alta | 152,4 h | 7.620 € | 3,91 M | Medio | Alta | Media |
| K2 | Identidad con Google | H2 | Alta | 187,2 h | 9.360 € | 4,81 M | Alto | Crítica | Media |
| K3 | Invitaciones y recuperación | H2 | Media | 124,8 h | 6.240 € | 3,20 M | Medio | Crítica | Media-Alta |
| K4 | Servidor de autorización OAuth 2.1 | H3 | Muy alta | 348 h | 17.400 € | 8,93 M | Muy alto | Crítica | Media-Baja |
| K5 | Dispositivo, CI y aplicaciones conectadas | H3 | Alta | 180 h | 9.000 € | 4,62 M | Alto | Alta | Media |
| K7 | Portal orientado a tareas y Mapa | H4 | Alta | 294 h | 14.700 € | 7,55 M | Medio-Alto | Alta | Media-Baja |
| K6 | Despliegue, ensayo y revisión (a: salida; b: cierre) | H2 (a) y H4 (b) | Media | 151,2 h | 7.560 € | 3,88 M | Alto | Crítica | Media-Baja |
| — | Mediciones previas | H1 y H3 | — | 15,6 h | 780 € | 3,00 M | — | — | Media |
| — | Revisión del diff de hito | H1 a H4 | — | 19,2 h | 960 € | 3,00 M | — | — | Media |
| — | Integración y cierres | H1 a H4 | — | 19,2 h | 960 € | 0,49 M | — | — | Media |
| | **Total** | | | **1.723,2 h** | **86.160 €** | **49,34 M** | | | |

**Corte propuesto en hitos, un PR por hito** (no quita alcance):

| Hito | Contenido | Base | Total con margen |
|---|---|---|---|
| H1 · MCP correcto y proyectos propios | Mediciones de CA-07 y CA-67; K0-a; K1 con la versión 16 completa | 271 h | **325,2 h · 16.260 €** |
| H2 · Identidad con Google | K2, K3 y K6-a (salida controlada) | 299,5 h | **359,4 h · 17.970 €** |
| H3 · OAuth para clientes | Prototipo de R-04; K4; K5 | 452 h | **542,4 h · 27.120 €** |
| H4 · Portal y cierre | K7 con K0-b y el Mapa; K6-b (ensayo de CA-55, revisión de seguridad de CA-56, 0.5.0) | 413,5 h | **496,2 h · 24.810 €** |

> Suma de los cuatro hitos: 1.436 h base, 1.723,2 h y 86.160 € con margen. H3 es el mayor; si su diff resulta difícil de revisar, el planner puede partirlo en dos PR (K4 y K5) a cambio de una revisión de hito más (2,5 h IA, unas 4,8 h humanas con margen).

---

## Presupuesto total

| Concepto | Cálculo | Importe |
|----------|---------|---------|
| Desarrollo (humano, base) | 1.436 h × 50 €/h (736 h de implementación + 655 h de revisión + 13 h de mediciones + 16 h de revisión de hito + 16 h de integración) | 71.800 € |
| Margen de contingencia | +20 % sobre desarrollo base (287,2 h) | 14.360 € |
| Tokens IA (input) | 45,39 M tok × precio input | ⚠️ verificar |
| Tokens IA (output) | 3,95 M tok × precio output | ⚠️ verificar |
| **Total estimado (con margen)** | 86.160 € + (45,39 × P_in + 3,95 × P_out) €, con P en €/1M tokens | **86.160 € + tokens ⚠️ verificar** |

> Variantes fuera del total. Diferir CIMD (implementado pero apagado por P-21; los tres clientes usan DCR hoy) ahorra unas 40 h base (48 h y 2.400 € con margen) en K4. Si K4 se revisara a 1,0 × en vez de 1,2 ×, bajaría 26,4 h base (1.584 € con margen); no se recomienda. El paso de diseño con `architect` es coste de proceso y no está en el total.

---

## Productividad IA (humano vs. IA)

| KPI | Valor |
|-----|-------|
| Horas humanas estimadas | 1.723,2 h (1.436 h base) |
| Horas IA (ejecución) | 197,4 h (164,5 h base = 49,34 M tokens facturables ÷ 300.000 tok/h) |
| Supervisión humana | 49,3 h (25 % de 197,4 h) |
| **Horas totales (IA + supervisión)** | **246,7 h** |
| Horas ahorradas | 1.476,5 h |
| **Ahorro** | **85,7 %** |
| **Multiplicador de productividad** | **×7,0** |
| FTE equivalentes *(opcional)* | 9,2 |

> Horas con el margen del 20 % ya aplicado. Si se repite el −21 % de access-control en sus fases medidas, las horas IA serían ≈ 156 h y la supervisión ≈ 39 h; no se aplica a la cifra nominal porque los bucles de revisión de access-control no se midieron. Las horas IA no incluyen el reloj de la suite en contenedor (unos 2.057 tests del servidor), de los ensayos en Compose aislado ni de las imágenes de Chromium, que se ejecutan de uno en uno. Para calibrar, cada `T-XX` **y cada intento de revisión** deben abrir y cerrar `usage-meter`.

---

## Recomendación

- **Veredicto**: **go con condiciones**, en cuatro hitos.
  1. **Cerrar access-control antes de empezar H1**: revisión de los diff de los hitos B y C, revisión de seguridad (fase 17) y ensayo de cierre (fase 18), con su spec `implementada`. Esta iniciativa reescribe el resolvedor, `api_keys` y el login que aquella revisa (análisis §10).
  2. **Pasar por `architect` antes de `planner`** con D-01 a D-08 y tres puntos más: la biblioteca JOSE (y su entrada en el paquete sin conexión), la forma de marcar los nombres obsoletos sin romper `test_contract_additive.py` (clave `deprecated` añadida frente a ampliar la regla, junto con P-20) y el tope y la prioridad de aristas del Mapa.
  3. **Medir primero**: el coste de los índices (CA-67) y el banco de abstención (CA-07) al empezar H1, porque la versión 16 se cierra en H1; el prototipo con los tres clientes (R-04) al empezar H3.
  4. **Pedir al usuario el cliente OAuth de Google de prueba** con antelación: sin él, CA-55 no se puede cerrar.
  5. **No publicar 0.5.0 hasta H4**: tras H2 la rama principal ya no tiene contraseñas y aún no tiene OAuth; los hitos se integran en `main`, pero no se publican ni se despliegan.
  6. **`usage-meter` por tarea y por intento de revisión**, y ledger archivado al cerrar cada fase.
- **Quick wins** (bajo coste, alto valor):
  - Dentro de K0-a: `/v1/auth/me` con `project_ids` y `scopes` (4 h), la guía de Cloudflare (6 h) y los alias: desbloquean Social Scheduler y las fases F3 y F6 de custom-agents.
  - La lista cerrada de predicados de CA-70 (unas 2 h de su documentación): conviene publicarla en H1 aunque su estilo en el Mapa llegue en H4, porque es la entrada del bloque F2 de custom-agents.
  - K1 entero: multiusuario real sin depender de Google.
- **Costosas / a valorar**:
  - K4 (348 h con margen, el 20 % del total y el mayor riesgo).
  - K7 (294 h): la reorganización del portal reescribe pruebas existentes.
  - La revisión adversarial y de seguridad (786 h con margen) es la partida mayor, el 46 % del total.
- **Orden sugerido**: diseño → **K0-a → K1** (H1) → **K2 → K3** con K6-a (H2) → **K4 → K5** (H3) → **K7** con K0-b y el Mapa → **K6-b** (H4).
  - K0-a y K1 no dependen de Google ni de OAuth, y dan multiusuario y un MCP correcto antes que nada.
  - K1 abre la versión 16 entera; K2 necesita sus tablas.
  - K2 y K3 van juntos: retirar las contraseñas sin invitaciones ni vínculos pendientes deja fuera a todos (R-02).
  - K4 necesita el login con Google para el consentimiento; K5 reutiliza el consentimiento de K4.
  - K7 integra las pantallas de K1, K3 y K5, y los P3 de K0 caben en su estructura («Conectar un agente» necesita K4).
  - K6-b cierra: ensayo con los tres clientes y revisión de seguridad sobre el diff completo.
- **Dependencias de custom-agents** (análisis §7 y §10.1): F3 y F6 dependen de K0 → disponibles al cerrar H1. F4 (modo OAuth en `/setup`) depende de K4 y F5 (dispositivo) de K5 → disponibles al cerrar H3. Para que el plugin pueda empezar F4 y F5 en paralelo, conviene publicar un borrador del contrato de CA-48 al salir del diseño, y cerrar su test en H3. El bloque F2 del plugin (hechos deterministas) depende de la lista de CA-70.
- **Fuera de alcance recomendado**: lo que ya excluye la spec. No se recomienda quitar ningún bloque; la única variante con ahorro claro es diferir CIMD (ver «Presupuesto total»).

---

## Riesgos transversales

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|-------------|---------|------------|
| **Bucles de revisión en K4**: servidor de autorización con muchas variantes de un mismo fallo (como la CPU de la Iniciativa 2 y la guarda del resolvedor de access-control, que llegó al fix12) | Alta | Alto | Revisión a 1,2 ×; corregir la clase entera en el primer fix; lentes con la lista de comprobación de OAuth 2.1; mutantes por control |
| **access-control sin cerrar** cuando empiece H1 | Media | Alto | Condición 1 del veredicto; si no, H1 no toca `store_auth.py` hasta cerrarla |
| **Quedarse fuera al retirar las contraseñas** (R-02 de la spec) | Media | Alto | K2 y K3 en el mismo hito; `bootstrap --google-email` y `link-identity`; CA-51 con datos de 0.4.2; 0.5.0 solo en H4 |
| **Regla de contrato** (hecho 2): marcar como «obsoleto» o tocar `required` rompe `test_contract_additive.py` | Alta | Medio | Decidir en el diseño la marca (clave añadida) y la regla de P-20; filtros `without_*` por cada adición |
| **SSRF por CIMD** (R-03 de la spec) | Media | Alto | Lista de hosts vacía por defecto, salida controlada, test con intento de SSRF; variante de diferir CIMD |
| **Un cliente MCP no completa el flujo** (R-04 de la spec) | Media | Alto | Prototipo al empezar H3; DCR mantenido; CA-55 |
| **Revisor y autor con el mismo modelo** (Opus en los dos papeles; CA-56 pide «revisor distinto») | Media | Medio | Instancia de revisión con contexto propio; lentes de seguridad dedicadas; matriz hallazgo → test que falla si se retira el control |
| **Ficheros de la instalación viva** (`docker-compose.yml`, `nginx.conf`) | Media | Alto | Ensayos con nombre de proyecto propio; recrear servicios con los mismos `-f` (gotcha de la Iniciativa 3) |
| **Índices de la versión 16 en tablas grandes** (R-11 de la spec) | Media | Medio | Medir en H1 (CA-67); ventana declarada en `docs/operations.md` |
| **Tests con tiempo** (códigos de 60 s, dispositivo de 600 s, invitaciones de 72 h, tokens de 90 a 365 días) | Alta | Medio | Reloj inyectado; filas fechadas hacia atrás; nada de `sleep` (aprendizaje 2 de la Iniciativa 2) |
| **Tamaño del ledger** (access-control llegó a 224 KB con 106 tareas) | Alta | Bajo | `ledger-archive.py` al cerrar cada fase |

---

## Siguiente paso

Para **ejecutar** lo aprobado, primero el paso de diseño con **`architect`** (D-01 a D-08, biblioteca JOSE, marca de obsolescencia del contrato y tope del Mapa), y después el plan con **`planner`**, que crea `improvement-plan.md` y `tasks.md` en esta carpeta. Se recomienda aprobar **los ocho bloques**, en cuatro hitos con un PR cada uno: H1 (K0-a → K1), H2 (K2 → K3 con K6-a), H3 (K4 → K5) y H4 (K7 con K0-b → K6-b). El `planner` hereda horas y costes por bloque y no re-estima desde cero. Además:

- presupuesta la revisión por fase con los factores de esta evaluación (1,2 × en K4);
- pone las tres mediciones como tareas propias al principio de su hito;
- pone la revisión del diff de cada hito como tarea propia de 2,5 h IA;
- suma un intento de revisión por cada fix en `deploy-memory.py`, `admin.py` y `docker-compose.yml`;
- exige `usage-meter` por `T-XX` y por intento de revisión;
- actualiza la fila **Plan** de esta evaluación y el campo `plan:` de la spec.

---

## Changelog

- 2026-12-16 — Creación (evaluator) sobre `6148188`, con CA-69 a CA-71 (Mapa con relaciones) incluidos en K7. Estado `en-revision`; la puerta go/no-go la aplica `roadmap-sync.py gate`.

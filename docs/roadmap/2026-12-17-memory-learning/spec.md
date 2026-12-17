---
spec: memory-learning
descripcion: Memoria que mejora con el uso — refuerzo por uso, envejecimiento y caducidad con curación, detección de contradicciones, contexto inyectado con presupuesto y medición de utilidad, repartido entre Kairos y kairos-mem, con un banco reproducible que mide paridad o superioridad frente a claude-mem.
estado: aprobada          # borrador | aprobada | implementada | obsoleta
creado: 2026-12-17
actualizado: 2026-12-17
evaluacion: n/a
design: n/a
plan: n/a
dependencias: identity-oauth (CA-69 a CA-71, CA-77 a CA-81; el bloque K8 de kairos-mem)
generacion:
  inicio: 2026-12-17T00:00:00Z
  fin: 2026-12-17T00:00:00Z
  fuente: estimado        # usage-meter no ejecutado en esta sesión; sin medida
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: null
---

# Memoria que mejora con el uso (iniciativa memory-learning)

> **Estado:** borrador. Se ejecuta **después** de identity-oauth (incluido K8, `kairos-mem` 1.0). No se evalúa ni se planifica hasta que el usuario apruebe esta spec.
> **Origen:** petición del usuario del 2026-12-17: «sí, prepara esa iniciativa después de identity-oauth, claude-mem es un buen plugin, pero hemos de tener igual o mejor de calidad y utilidad». Parte de una conversación del mismo día: hoy las memorias mejoran porque se curan, no porque aprendan solas.
> **Base:** rama `feat/oauth-identity`. Los hechos con `fichero:función` se verificaron el 2026-12-17; los de identity-oauth que aún no existen se citan por su CA y se marcan como **previstos**.

> **Terminología:**
> - **Uso**: señal anónima y sin texto de que una memoria sirvió o no sirvió. Nunca guarda el prompt, la respuesta ni el contenido de la memoria.
> - **Señal de uso**: `injected` (se inyectó o se devolvió en `context`), `cited` (la respuesta del agente la cita por su `ref`), `confirmed` (la curación la valida), `corrected` (la curación la corrige o la sustituye) o `ignored` (se inyectó varias veces sin que se cite).
> - **Puntuación de uso**: número acotado que resume las señales con decaimiento temporal. Es una señal de **ranking reversible**, no un estado de la memoria.
> - **Cola de revisión**: lista de propuestas (`archive`, `contradiction`, `lesson`) que solo la curación resuelve.
> - **Memoria validada**: `validation_status = validated`. Nada de esta iniciativa la borra, la oculta ni la cambia sin una decisión humana.
> - **Propuesta del analista**: valor que el usuario no ha fijado y que la spec propone para poder presupuestar. Se confirma o se cambia en la puerta de aprobación.
> - **Hecho** frente a **hipótesis** o **propuesta**: se marcan así.

## Contexto y objetivo

Kairos guarda, busca y sirve memoria con calidad medida (recall@5 y MRR con puerta en CI, abstención medida, relaciones y Mapa). Pero la memoria **no aprende sola**: una observación que el agente consulta cien veces pesa lo mismo que una que nadie ha vuelto a ver, una memoria vieja no pierde peso, y una memoria nueva puede contradecir otra validada sin que nadie lo note. Quien mantiene la calidad es la persona que cura.

El usuario pide tres capacidades y una vara de medir:

1. **Refuerzo por uso**: lo que se consulta y resulta útil sube.
2. **Envejecimiento y caducidad** de lo que no se usa.
3. **Detección de contradicciones** entre una memoria nueva y una validada.
4. **Paridad o superioridad con claude-mem** en calidad y utilidad, **medida**, no declarada.

**Regla de la casa (no se negocia):** la memoria no aprende sola sin validación. Lo automático **propone** y la curación **decide**. La única excepción son las **señales de ranking reversibles**: mover el orden de resultados, nunca cambiar, ocultar ni borrar una memoria.

**Objetivo medible:** al cerrar la iniciativa, con el mismo corpus sintético y las mismas preguntas, el banco muestra que (a) el refuerzo mejora el ranking de lo útil sin bajar la puerta de recall actual, (b) el contexto inyectado cabe en un presupuesto de tokens y su tasa de uso se mide, (c) las contradicciones con una memoria validada se detectan con precisión y recall publicados y (d) la tabla de paridad frente a claude-mem no tiene huecos sin decisión.

### Estado de partida (hechos, verificados el 2026-12-17)

| Punto | Estado hoy | Evidencia |
|---|---|---|
| Ranking | Fusión RRF de capas (`episodic`, `documental`, `semantic`) más un bono fijo a lo `validated` y no `superseded` (`fusion_validated_bonus`, decisión D-7). Sin señal de uso ni de edad | `server/memory_platform/retrieval.py:Retrieval.search` |
| Estados | `validation_status` ∈ `observed`, `unverified`, `validated`, `unknown`; `superseded_by` en `memory_items`; versiones en `item_versions` | `models.py:312-316`, `schema.sql` (`memory_items`, `item_versions`) |
| Contexto | `context` concatena hasta `max_chars` caracteres de los primeros resultados y avisa de lo no validado o sustituido. Sin presupuesto en tokens, sin mezcla de recientes, validadas y relevantes, sin índice | `retrieval.py:Retrieval.context` |
| Uso | No hay ninguna tabla ni contador de uso de memorias. Solo `api_keys.last_used_at` (credenciales) | `schema.sql` (búsqueda de `last_used`) |
| Contradicciones | No hay detección. Existe `superseded_by` por decisión humana | `schema.sql` |
| Banco | `retrieval_eval` con `dataset-v1` (congelado), negativos, puerta de recall@5 ≥ 0,80 y MRR ≥ 0,60, proveedor de embeddings simulado, sin red | `tests/retrieval_eval/thresholds.json`, `README.md` |
| Abstención | Medida; **no** se activa por defecto porque baja el recall. `confidence` es opcional | `identity-oauth/improvement-plan.md`, «Valores medidos» (T-03) |
| Herramientas MCP | `search`, `context`, `timeline`, `get_observations`, `important_workflow`, `work_state_*`. Contrato fijado en `docs/contracts/kairos-mcp.json`; solo se amplía de forma aditiva | `agent_tools.py`, `CLAUDE.md` |

### Lo previsto por identity-oauth (se da por existente al empezar)

- Relaciones y Mapa (CA-69 a CA-71), `<private>` en servidor (CA-77).
- `kairos-mem` 1.0: local primero con almacén propio, sincronización por cola idempotente, journal útil, curación local (`validate`, `promote`, `forget`, `search`, `show`) y contrato de proveedor de memoria v1 (CA-72 a CA-75, CA-78 a CA-81). Contrato: `kairos-mem/contracts/memory/v1/` (`save`, `search`, `context`, `status`, `candidates`).
- custom-agents 5.0.0 no guarda memoria de agentes: la pide al proveedor (CA-74, CA-81).

## Tabla de paridad con claude-mem

Referencia: README, docs.claude-mem.ai, releases de GitHub (hasta la v17.13.0 del 16-12) y cmem.ai, leídos el 2026-12-17. La columna final da el **estado en ellos** (publicado, opt-in, beta, anunciado, no consta, a verificar) y la fuente. No se encontró un CHANGELOG ni una hoja de ruta con elementos «beta»; claude-mem publica por releases, y lo único marcado como futuro es TeamBrain en la portada de cmem.ai. Lo que esos documentos **no** mencionan se marca «no consta»: no es una afirmación de que claude-mem no lo haga.

Leyenda de **destino**: **Ya** (existe hoy), **IO** (lo trae identity-oauth), **Aquí** (entra en esta iniciativa), **Fuera** (con motivo), **Otra** (va a otra iniciativa).

| Función de claude-mem | Kairos / `kairos-mem` | Posición | Destino | Estado en ellos · fuente (leído 2026-12-17) |
|---|---|---|---|---|
| Captura por hooks del ciclo de vida, varios clientes | `kairos-mem`: hooks para Claude Code, Codex y OpenCode (CA-72, CA-75) | Paridad en los tres clientes que usa el equipo | IO. Más clientes: **Fuera**, es alcance de cliente, no calidad | **Publicado.** README y releases v17.x |
| Observador LLM (Haiku) que comprime actividad en observaciones y resumen de sesión | Captura heurística en cliente y extracción opcional en servidor (`generate`, CA-76) | **Hueco de calidad de la observación.** No se cierra aquí | **Otra**: compresión con LLM del usuario en `kairos-mem` 1.x, ya declarada fuera por identity-oauth. Aquí solo se mide (CA-20) para saber cuánto pesa | **Publicado.** README; en v17.6.0 añade un observador de «señales de conversación» por turno (activo por defecto) |
| SQLite con FTS5 y embeddings locales, RRF | PostgreSQL con texto, pgvector y RRF; banco con puerta (es, typo_id, long) | Mejor medido en servidor. En local, el almacén de `kairos-mem` usa búsqueda léxica | **Ya** (servidor). Embeddings locales en `kairos-mem`: **Fuera** de 1.0 de esta iniciativa; se decide con la medición de CA-19 | **Publicado.** Arquitectura en docs.claude-mem.ai; desde v17.5.0 el modelo semántico es local, sin Python ni Chroma |
| Inyección al inicio de un índice de las últimas N observaciones | Reinyección del journal al arrancar (CA-78) | Hueco: sin presupuesto, sin mezcla, sin índice de refs | **Aquí** (CA-13 a CA-16) | **Publicado.** README (índice por capas) |
| Inyección semántica por prompt (opcional) | `context` bajo demanda por MCP; sin hook por prompt | Hueco | **Aquí**, opcional y apagada por defecto, con el mismo presupuesto (CA-15) | **Publicado, opt-in.** Configuración de contexto; v17.12.0 añade «Drex», opt-in, que elige qué memorias se añaden a cada prompt (sin documentar el criterio; **a verificar**) |
| `search`, `timeline`, `get_observations` en tres capas con divulgación progresiva | Las tres herramientas existen con los mismos nombres | Paridad | **Ya**. El índice compacto de CA-14 completa la divulgación progresiva | **Publicado.** README y docs.claude-mem.ai/usage/search-tools |
| `smart_search`, `smart_outline`, `smart_unfold` | Análisis de código local en `kairos-mem` (`code_*`, apagado, «no son memoria») | Es análisis de código, no memoria | **Fuera**: no mejora la memoria y duplica al editor y al agente | **Publicado.** README; v17.13.0 les prohíbe operar en el directorio personal |
| `save_memory` | `remember` y `observation_add` | Paridad | **Ya** | **Publicado.** README |
| `work_state` | `work_state_write` / `work_state_read` | Paridad | **Ya** | **Publicado.** README; usado por el auto-clear |
| `import_review_cards` | Sin equivalente | No consta qué aporta a la calidad de la memoria | **Fuera**: sin evidencia de demanda. Reabrible con un caso de uso | **Publicado.** docs.claude-mem.ai/usage/my-work (lotes de 1 a 12 tarjetas) |
| Visor web | Portal K7 con Inicio, ficha de memoria única y Mapa con relaciones | Mejor | **IO** | **Publicado.** My Work en `localhost:37777` y `/viewer` |
| `<private>` y redacción de secretos (opcional, apagada) | `<private>` en cliente y servidor (CA-77); redacción activa por defecto con `redaction-cases.json` | Mejor | **IO** | **Publicado.** `<private>` (docs.claude-mem.ai/usage/private-tags) y redacción automática por expresiones regulares (auto-redaction). Que esté apagada por defecto lo dijo el usuario: **a verificar** |
| File Read Gate (bloquea lecturas completas de ficheros grandes con historial) | Sin equivalente | Valorado en esta spec | **Fuera de 1.0**, aviso opcional en 1.x (ver «File Read Gate y auto-clear») | **Publicado, activo por defecto** (docs.claude-mem.ai/file-read-gate): bloquea solo lecturas completas de ficheros de código de 32 KB o más, con historial y sin cambios; falla abierto |
| Auto-clear al 33 % del contexto (opt-in) con reanudación por work state | `work_state_*` ya reanuda | Es comportamiento del anfitrión, no de la memoria | **Fuera** (mismo apartado) | **Publicado, opt-in** (Greptile sobre el repo): umbral por defecto del **33 %**, no el 40 % que se anotó al principio (**corregido**); exige work state y guarda el estado antes de `/clear` |
| Reglas aprendidas (`MY-RULES.md`) | Curación con `promote` a regla (CA-80); lecciones candidatas a `knowledge-curator` | Paridad, con decisión humana y evidencia | **IO**. Las candidatas mejoran con la señal de uso (CA-06) | **Publicado**: pestaña «My Rules» y `MY-RULES.md`; **cómo se aprenden las reglas no está documentado** (a verificar). El escaneo de descubrimiento envía el texto de los prompts a cmem.ai si el usuario lo pide |
| **Refuerzo por uso** (en claude-mem, refuerzo por confirmación; ACT-R no confirmado) | Sin equivalente | Hueco, y con señal más rica (cita, confirmación) que la de ellos | **Aquí** (CA-01 a CA-07) | **No confirmado.** Ninguna página leída nombra ACT-R. Lo documentado es el **refuerzo por confirmación**: un duplicado exacto o una fusión por título añade el día UTC a un historial de hasta 10 días, y `CLAUDE_MEM_REINFORCE_ALPHA` > 0 (por defecto 0, apagado) lo usa para elegir las memorias antiguas del contexto de arranque. Sin fórmula publicada |
| Caducidad y envejecimiento | No consta en claude-mem; en Kairos, solo `superseded_by` manual | Hueco propio | **Aquí** (CA-08 a CA-10) | **No consta.** Solo decaimiento de ranking si alpha > 0; sin caducidad ni borrado |
| Contradicciones | No consta en claude-mem | Hueco propio, ventaja posible | **Aquí** (CA-11 a CA-13) | **No consta.** Las fusiones por título consolidan duplicados, no resuelven conflictos |
| Sincronización entre dispositivos y observador alojado (cmem.ai) | Cola idempotente y servidor propio; extracción en servidor opcional | Paridad con servidor propio, sin SaaS | **IO** | **Publicado, opt-in** (cmem.ai/pricing y docs.claude-mem.ai/cloud-sync); sin cifrado descrito en esa página (**a verificar**) |
| TeamBrain (memoria de equipo, en desarrollo) | Proyectos con propietario, miembros con tres niveles y permisos por proyecto (K1) | **Mejor**: permisos reales y auditoría | **IO** | **Parcial: publicado y anunciado.** La portada de cmem.ai lo marca «Coming soon» y pricing lo describe con socios de diseño; pero la v17.13.0 (16-12) ya comparte carpetas y apps elegidas por equipo, y teambrain tiene alta con asientos y acceso con Google o GitHub. **Estado real: a verificar** |
| Relaciones y grafo | Mapa con aristas estructurales y hechos con predicados cerrados (CA-69, CA-70) | **Mejor**; no consta en claude-mem | **IO**. Las contradicciones por hecho (CA-11) los reutilizan | **No consta.** |
| Curación con evidencia | `validation_status`, `superseded_by`, versiones, `evidence_refs` | **Mejor** | **Ya** | **No consta.** |
| Métricas publicadas de calidad y utilidad | Banco de recuperación propio; claude-mem no publica un banco comparable (no consta) | Hueco de verificación | **Aquí** (CA-17 a CA-20) | **No consta** un banco publicado; el README dice que el ahorro del índice (~una décima parte) no es una medida de recall ni de ahorro de extremo a extremo |

**Resumen:** de 23 filas, 3 huecos de producto entran aquí (refuerzo, envejecimiento, contradicciones) más el contexto inyectado y las métricas; 3 se quedan fuera con motivo (`smart_*`, `import_review_cards`, más clientes), 2 son decisiones valoradas (File Read Gate, auto-clear) y 1 va a otra iniciativa (observador LLM).

## Tabla de paridad con cmem.ai (nube y web)

Referencia: cmem.ai y cmem.ai/pricing, leídos el 2026-12-17. La página principal enlaza a «My Work», «Security», «Privacy», «Memory backups» y «Move your memory», que **no** se han leído: lo que dependa de ellas va marcado **(a verificar)**. Precios en USD, tal como los publica cmem.ai.

**Qué ofrece cmem.ai, según sus páginas:** Cloud Sync de la memoria **personal** entre dispositivos (12 $/mes con 30 días de prueba sin tarjeta, o 99 $/año); **tokens alojados** para generar memoria (Pro 30 $, Heavy 70 $, Max 100 $ al mes, con cupo mensual; al agotarse se cambia al proveedor propio); **Work View** remoto y recuperación privada por MCP desde clientes compatibles (incluidos en Cloud Sync); clientes citados: Claude, ChatGPT, Cursor y Codex; la memoria local sigue en el equipo si no se suscribe; **TeamBrain** (decisiones, tareas y relevos de proyectos compartidos en un espacio común), «próximamente», con socios de diseño y sin precio público. No describe grafo ni relaciones (solo «organize and connect across your work») ni exportación (a verificar).

Leyenda de destino: **IO** (lo cubre identity-oauth, H4 o K8), **Aquí** (`memory-learning`), **Aparte** (iniciativa propuesta, ver más abajo), **Fuera**.

| Área de cmem.ai | Qué tiene cmem.ai | Qué tiene Kairos (hoy o tras identity-oauth) | Qué nos falta | Qué hacemos mejor | Qué sería más útil para el usuario | Destino | Estado en ellos · fuente (leído 2026-12-17) |
|---|---|---|---|---|---|---|---|
| Sincronización entre dispositivos | Cloud Sync personal, de pago | Cola idempotente de `kairos-mem` hacia un servidor propio; login con Google (CA-78) | Nada funcional | Servidor propio en el VPS: sin cuota, datos bajo control, mismos datos para equipo y máquinas | Mostrar en el portal el **estado de sincronización por máquina** (última subida, cola pendiente, versión del cliente) | **IO** (CA-78) y estado por máquina: **Aparte** | **Publicado** (cmem.ai/pricing; docs.claude-mem.ai/cloud-sync). Estado de sincronización por `GET /api/sync/status` |
| Panel web (Work View, «My Work») | Panel remoto de lo que se trabaja (contenido exacto a verificar) | Portal orientado a tareas (K7): Inicio con avisos, memorias, sesiones, ficha única, Mapa con relaciones, Compartir, Aplicaciones conectadas (H4) | Una **vista de trabajo en curso** entre máquinas: qué hace cada agente ahora (work state, sesiones abiertas, iniciativa) | Mapa con relaciones; ficha única con evidencia; curación en el portal; estado de proyección visible (CA-71) | Un «Ahora» en Inicio: sesiones abiertas, `work_state` por iniciativa, últimas decisiones y propuestas pendientes de revisión | **Aquí** la cola de revisión y las métricas (L6); la vista «Ahora»: **Aparte** | **Publicado**: My Work local y, con Cloud Sync, privado en cmem.ai/work (imágenes; estado compartido si `CLAUDE_MEM_WORK_VIEW_SHARED_STATE`) |
| Observador alojado con tokens | Generación de memoria con cupo de pago | Extracción en servidor opcional con el proveedor que el admin configura, sin clave en el repo (CA-76, T-106) | Cupo y consumo visibles: cuánto gastó la generación este mes y por proyecto | Sin intermediario: el proveedor y el coste los elige el equipo; reconfigurable desde el portal sin deshacer el sellado | Panel de **consumo de generación** (tokens y trabajos por proyecto) y límite mensual configurable | **Aparte** (coste de generación); calidad de la observación: **Otra** (kairos-mem 1.x) | **Publicado** (cmem.ai/pricing) |
| Recuperación por MCP desde clientes compatibles | MCP privado en Cloud Sync | MCP con OAuth (K4) para Claude Code, Codex y OpenCode; herramientas `search`, `context`, `timeline`, `get_observations` con permisos por proyecto | Cursor y ChatGPT como clientes probados; no hay ensayo con ellos | Permisos por proyecto, consentimiento por nivel, revocación y «Aplicaciones conectadas» | Guía y ensayo de Cursor y de clientes web que acepten un MCP remoto con OAuth | **Fuera** de esta iniciativa; **Aparte** si el usuario los usa | **Publicado** (cmem.ai/pricing). Clientes citados en la portada: Claude, ChatGPT, Cursor y Codex |
| Memoria de equipo (TeamBrain) | En diseño con socios; decisiones, tareas y relevos compartidos | Proyectos con propietario, miembros en tres niveles, invitaciones del admin, auditoría (K1, K3) | **Relevos entre personas** (qué dejó quien se fue), notificaciones y un resumen de «qué ha cambiado en el equipo desde la última vez» | Existe ya, con permisos reales, y no depende de un socio de diseño | **Resumen de equipo por periodo** y «mis pendientes» a partir de `work_state` y la cola de revisión | La cola de revisión compartida: **Aquí**; resumen y relevos: **Aparte** (memoria de equipo avanzada) | **Parcial: anunciado y publicado** (ver fila TeamBrain arriba). Conectores a Linear, Slack y Granola; **a verificar** |
| Relaciones y grafo | No se ve; solo texto de marketing | Mapa con aristas estructurales, hechos con predicados cerrados, `superseded_by` (CA-69, CA-70) | Consultas sobre el grafo («qué depende de X», «qué contradice a Y») | Es una función real y visible | Contradicciones dibujadas como arista roja en el Mapa; búsqueda por relación | Contradicciones en el Mapa: **Aquí** (CA-11, CA-27); consultas de grafo: **Aparte** | **No consta.** |
| Calidad que mejora con el uso | No consta | Curación con evidencia | Refuerzo, envejecimiento, contradicciones | Eso es esta iniciativa | Ver la puntuación y el porqué en la ficha | **Aquí** (L1 a L3) | **No consta.** |
| Citas y evidencia | IDs citables | `ref` citables, corpus con respuestas citadas, `evidence_refs` | Nada | Respuestas citadas y verificables contra documentos | Enlace desde la cita al fragmento exacto | **IO** (corpus) | **Publicado** (IDs citables, README) |
| Copias y portabilidad | «Memory backups» y «Move your memory» (a verificar) | `memory-admin backup` y restauración probados (reliable-operations) | Exportar e importar la memoria de un proyecto en formato abierto, incluida la importación desde claude-mem | Copias con ensayo de restauración | **Importar la base de claude-mem a Kairos** al migrar de herramienta | **Aparte** (importación y exportación) | **A verificar**: «Memory backups» y «Move your memory» sin leer; v17.10.0 añade importación a gbrain (publicado) |
| Seguridad y privacidad | Páginas propias, sin leer (a verificar) | `<private>`, redacción por defecto, OAuth 2.1 con tokens opacos, auditoría, revisión de seguridad (CA-56, CA-77) | Nada que se sepa | Datos en servidor propio; permisos auditados | Informe visible de qué se redactó | **IO** | **A verificar**: páginas Security y Privacy sin leer |
| Precio | 12 $/mes + 30 a 100 $/mes de generación | Coste del VPS y del proveedor elegido | — | Sin suscripción por usuario | Contar el coste real de la memoria por proyecto | **Aparte** (consumo) | **Publicado** (cmem.ai/pricing) |

**Lo que sería más útil, en orden de valor propuesto:** (1) el «Ahora» en Inicio con el trabajo en curso de todas las máquinas; (2) el consumo de generación por proyecto; (3) el resumen de equipo y los relevos; (4) importar desde claude-mem. Ninguno cambia la regla de la casa.

**Reparto:** entran aquí la cola de revisión, las métricas de utilidad y las contradicciones en el Mapa. Ya lo cubre identity-oauth el portal H4, el login con Google, los permisos y las invitaciones, el servidor propio, la sincronización y la reconfiguración del LLM. Se proponen como **iniciativa aparte** (`team-workspace`, nombre provisional): vista «Ahora», estado de sincronización por máquina, consumo de generación, resumen de equipo y relevos, consultas de grafo, exportar e importar (incluido claude-mem) y ensayo con Cursor.

## Ideas de claude-mem y cmem.ai por valorar (publicadas o anunciadas)

Revisión del 2026-12-17 de README, docs.claude-mem.ai, releases hasta la v17.13.0 y cmem.ai. Cada idea lleva su estado en ellos y la decisión propuesta. «Aparte» es la iniciativa propuesta `team-workspace` (provisional) salvo que se indique otra.

| Idea | Estado en ellos · fuente | ¿Nos conviene? | Dónde y por qué |
|---|---|---|---|
| **Memoria por rama** (cada checkout ve sobre todo sus memorias) | Publicado, activa por defecto desde v17.7.0 (releases) | Sí, con cuidado | **Aquí**, como cupo de «recientes» y filtro opcional por la etiqueta de rama que ya envía el cliente (a verificar si la envía). Evita inyectar trabajo de otra rama |
| **Transcripción local recuperable por tramos** (`get_transcript_segment`) | Publicado, activa por defecto desde v17.6.0 | Parcial | **Fuera**: guardar transcripciones choca con `<private>` y con la privacidad por defecto. Reabrible solo local y opt-in en `kairos-mem` |
| **Señales de conversación** (observador extra por turno) | Publicado, activo por defecto (v17.6.0) | No por defecto | **Fuera**: añade un LLM por turno. Nuestra señal de cita (D-03) es determinista y sin coste |
| **Drex**: el sistema elige qué memorias añadir a cada prompt | Publicado, opt-in (v17.12.0); criterio no documentado, **a verificar** | Sí, es nuestra L4 | **Aquí**: hook por prompt opcional con presupuesto (CA-18) y utilidad medida, que es lo que no se ve en ellos |
| **Refuerzo por confirmación de duplicados** | Publicado, apagado por defecto (alpha = 0) | Sí, como señal adicional | **Aquí**: un duplicado exacto de una memoria existente cuenta como `confirmed_dup` (señal media, un día = una vez), además de la cita |
| **Reglas sugeridas desde el trabajo** (My Rules) | Publicado; mecanismo **a verificar** | Sí | **IO** (CA-80 candidatas a lección) y **Aquí** (la señal de uso las ordena, CA-06) |
| **Review Stack** (tarjetas para repasar, seguir o saltar) | Publicado (`import_review_cards`) | Sí, en otra forma | **Aquí**: nuestra cola de revisión (CA-09, CA-14) cubre lo mismo con decisión humana; añadir «posponer» y «seguir» como estados |
| **Agentes de conocimiento** (corpus consultables desde el historial) | Publicado (usage/knowledge-agents) | Ya lo tenemos | **IO**: corpus con respuestas citadas. Mejora posible: construir un corpus desde las memorias validadas de un proyecto, **Aparte** |
| **Contexto de carpeta** (`CLAUDE.md` generados por carpeta con su historial) | Publicado (usage/folder-context) | Con reservas | **Fuera**: escribe ficheros en el repo del usuario y duplica el canon. Alternativa: aviso opcional al leer un fichero (ver File Read Gate) |
| **File Read Gate** | Publicado, activo por defecto | Aviso, no bloqueo | **Fuera de 1.0**; aviso opcional en `kairos-mem` 1.x si CA-20 muestra ahorro (ver más abajo) |
| **Auto-clear con work state** | Publicado, opt-in (33 %) | No | **Fuera**: lo decide el anfitrión; ya hay reanudación con `work_state_*` |
| **Modos** (`code`, `chill`, idioma; modo por proyecto con `.claude-mem.json`) | Publicado (v17.8.0, 29 idiomas) | Parcial | **Aquí** solo el análogo «poco ruido»: un nivel de captura menos verboso por proyecto ya existe en `policy.capture_mode`. Idiomas: nuestro banco ya mide es y en |
| **Estado de sincronización** (`/api/sync/status`; «cero pendientes no prueba paridad») | Publicado | Sí | **Aparte**: estado por máquina en el portal. Y su lección entra como criterio: nuestro estado de sincronización debe distinguir «subido» de «recibido» |
| **Imágenes sincronizadas** | Publicado, opt-in | No | **Fuera**: ni imágenes ni capturas de pantalla en la memoria |
| **Exportar a gbrain** e importar | Publicado (v17.10.0) | Importación de claude-mem sí | **Aparte** (exportar e importar) |
| **Resumen del año** (`/2026`) | Publicado | Curiosidad | **Fuera**; las métricas de utilidad (CA-20) dan lo útil |
| **Telemetría anónima activa por defecto** | Publicado | No | **Fuera**: Kairos no envía telemetría; se declara como diferencia |
| **TeamBrain**: compartir carpetas y apps por equipo, listas de trabajo con autoría, hallazgos enlazados, conectores Linear, Slack y Granola, «lo que probó un compañero» con fuente | Anunciado en la portada («coming soon»); parcialmente publicado (v17.13.0); estado real **a verificar** | Sí, lo esencial | **IO** (proyectos compartidos, permisos, auditoría) y **Aparte**: «lo que probó un compañero» con cita a la fuente, relevos, y conectores (Linear, Slack) solo si el usuario los usa |
| **Briefs por equipo** (resumen para un equipo; sin efecto hasta que cmem.ai lo admita) | Anunciado (v17.5.0), **no activo** | Sí | **Aparte**: resumen de equipo por periodo |
| **Observador alojado con cupo mensual** | Publicado | No como producto | **Aparte**: consumo de generación por proyecto, con límite configurable |

**Conclusión de la revisión:** lo que claude-mem **publica** y que aquí no teníamos es poco: memoria por rama, el hook por prompt (Drex) y la confirmación por duplicado entran en esta iniciativa. Lo que **anuncia** (TeamBrain, briefs) es el terreno de la iniciativa aparte. Y hay tres cosas en las que ya vamos por delante: contradicciones, caducidad con curación y medición de utilidad, que no constan en ellos.

## Decisiones de diseño

Cada una es **propuesta del analista** hasta la aprobación.

| ID | Decisión | Motivo |
|---|---|---|
| D-01 | **Dónde se registra el uso.** El dato de uso vive en el **servidor** como **contadores por memoria** (`injected`, `cited`, `ignored`, `last_used_at`) en una tabla nueva y aditiva, sin texto, sin prompt, sin respuesta y **sin identidad del actor** en el contador (solo el proyecto y el `item_id`). En **local**, `kairos-mem` guarda los mismos contadores en su almacén y los sube por la cola con `event_id` idempotente | Una sola fuente de ranking para todo el equipo; privacidad por construcción. El modo local primero funciona sin servidor (CA-78) |
| D-02 | **Qué cuenta como «útil».** Tres niveles: **fuerte** (`confirmed`: la curación valida la memoria; `corrected`: la sustituye, cuenta en negativo), **medio** (`cited`: el `ref` aparece en la respuesta del agente; `confirmed_dup`: un duplicado exacto la reconfirma, una vez por día, como hace el refuerzo de claude-mem) y **débil** (`injected`: se inyectó; no refuerza por sí sola, solo alimenta la tasa de uso). `ignored` = inyectada al menos 5 veces sin una cita (propuesta) y resta | Inyectar no prueba que sirva; citar sí. Lo que decide la persona pesa más |
| D-03 | **Cómo se detecta una cita.** El cliente (`kairos-mem`, hook de fin de turno) compara los `ref` que inyectó con los que aparecen en la respuesta del agente y en sus llamadas a herramientas, **sin enviar el texto**: envía solo `{ref, señal, momento}` | Es el único sitio que ve la respuesta. La limitación (el agente usa la memoria sin citar el `ref`) se declara en R-01 |
| D-04 | **Cómo entra en el ranking.** Después de la fusión RRF y del bono a lo validado, se suma un **bono de uso acotado**: `usage_bonus = min(usage_bonus_max, k · puntuación_de_uso)`. Es un **re-ranking** de los candidatos ya recuperados: no añade candidatos ni quita ninguno. Apagado por defecto (`MEMORY_USAGE_RANKING=off`) hasta que el banco lo valide (CA-04) | No puede bajar el recall del conjunto candidato; el cambio de orden se mide con la puerta |
| D-05 | **Puntuación de uso (inspirada en ACT-R).** Activación base con decaimiento: `B = ln(Σ w_s · (t − t_s)^(−d))`, con `d = 0,5` (valor clásico de ACT-R, propuesta), `w` por señal (fuerte 3, medio 1; propuesta) y normalizada a [0,1]. Se mantiene incrementalmente con contadores por tramos de tiempo (día, semana, mes), sin guardar cada evento | ACT-R modela que lo reciente y lo frecuente se recuerda mejor; los tramos evitan una tabla de eventos sin límite |
| D-06 | **Envejecimiento = decaimiento de ranking, nunca borrado.** Una memoria no usada pierde puntuación; el factor de frescura tiene un suelo (propuesta 0,5) para que nada desaparezca del todo. **Lo validado no decae en el ranking**: solo recibe un aviso «sin uso desde hace N días, ¿revisar?» en la cola | Respeta «sin borrar lo validado» y la regla de la casa |
| D-07 | **Caducidad = propuesta de archivo.** Una memoria **no validada**, sin uso durante `archive_after_days` (propuesta 180) y sin relaciones entrantes se **encola** como `archive`. La curación acepta, pospone o rechaza. Aceptar la marca `archived` (reversible, fuera de las búsquedas por defecto, visible con `include_archived`); nunca borra | «Archivo u olvido con curación» sin pérdida de datos. Migraciones aditivas |
| D-08 | **Contradicciones: tres detectores, todos deterministas por defecto.** (a) **Hechos**: mismo sujeto y mismo predicado, objeto distinto, **solo para predicados declarados de valor único** en una lista cerrada y versionada (subconjunto de CA-70; p. ej. `pertenece_a`); (b) **similitud más polaridad**: coseno ≥ `contradiction_similarity` (se calibra con el banco) y marcadores de negación o de cambio opuestos en es/en (lista cerrada y versionada) entre una memoria nueva y una validada del mismo proyecto; (c) **LLM opcional** que solo **confirma o descarta** lo que (a) o (b) proponen, para bajar falsos positivos. Sin proveedor, (a) y (b) funcionan solos | Determinista y reproducible en CI; el LLM nunca es obligatorio ni es el único detector |
| D-09 | **Una contradicción nunca bloquea ni modifica.** Una escritura que contradice una memoria validada se guarda igual (el agente puede tener razón), crea una entrada `contradiction` en la cola y hace que `context` avise cuando devuelva cualquiera de las dos. Resolver (mantener la validada, validar la nueva y sustituir, o dos contextos distintos) es siempre una decisión humana con evidencia | Regla de la casa |
| D-10 | **Contexto con presupuesto en tokens.** `context` acepta `max_tokens` (aditivo; `max_chars` sigue valiendo). El estimador de tokens es determinista y documentado (propuesta: `ceil(caracteres / 4)`, sin dependencia de un tokenizador). Se reparte entre tres cupos: **recientes** (último resumen de sesión y work state), **validadas** (reglas y flujos importantes) y **relevantes al prompt** (resultados de búsqueda), con reparto por defecto 20/30/50 (propuesta) y reasignación de lo que un cupo no use | Hace explícito y medible el coste de inyectar |
| D-11 | **Divulgación progresiva en lo inyectado.** El contexto inicial lleva un **índice compacto** (`ref`, título, fecha, estado, coste en tokens de abrirla) y el texto completo solo de las de mayor puntuación; el agente abre el resto con `get_observations`. Es la misma idea de claude-mem, con coste visible | Menos tokens por memoria útil |
| D-12 | **Reparto de responsabilidad.** El **servidor** es dueño de: tabla de uso, puntuación, ranking, cola de revisión, detectores de contradicción, archivo, presupuesto en `context` y métricas agregadas. `kairos-mem` es dueño de: medir lo inyectado y lo citado (único sitio que ve la respuesta), el equivalente local de los contadores y del orden, la detección local de contradicciones deterministas, y los comandos y la vista de la cola. custom-agents **no** guarda ni calcula nada: declara las capacidades en el adaptador de claude-mem y lee `candidates`/`status` del contrato | Un solo dueño por función (decisión del usuario del 2026-12-17) |
| D-13 | **Contrato de herramientas MCP.** Solo cambios aditivos: parámetros opcionales (`max_tokens`, `include_archived`) y campos nuevos en las respuestas (`usage`, `warnings` de contradicción). Una herramienta nueva `memory_feedback` (señales de uso desde un cliente MCP puro) y `review_queue` (lista y resolución) se añaden en `docs/contracts/kairos-mcp.json` con la regla de `required` vigente | `CLAUDE.md`: conservar el contrato existente |

## Configuración / parámetros

Todos con valor por defecto **propuesto**; los de ranking se fijan con la medición de CA-04 y CA-19.

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_USAGE_RANKING` | `off` | Activa el bono de uso en `search` y `context` |
| `MEMORY_USAGE_BONUS_MAX` | por medir | Techo del bono de uso (en unidades del RRF) |
| `MEMORY_USAGE_DECAY` | `0.5` | Exponente `d` de D-05 |
| `MEMORY_FRESHNESS_FLOOR` | `0.5` | Suelo del factor de frescura |
| `MEMORY_ARCHIVE_AFTER_DAYS` | `180` | Sin uso y no validada → propuesta de archivo |
| `MEMORY_IGNORED_AFTER` | `5` | Inyecciones sin cita para contar `ignored` |
| `MEMORY_CONTRADICTION_SIMILARITY` | por medir | Umbral del detector (b) |
| `MEMORY_CONTRADICTION_LLM` | `off` | Confirmación opcional con el proveedor configurado |
| `MEMORY_CONTEXT_SPLIT` | `20/30/50` | Cupos recientes / validadas / relevantes |

## Arquitectura y componentes

| Componente | Cambio | Dueño |
|---|---|---|
| `schema.sql` | Tablas aditivas `memory.item_usage` (contadores y tramos), `memory.review_queue` (`kind`, `item_id`, `related_id`, `state`, `reason`, `created_at`, `resolved_by`) y columna `archived` aditiva. Sin borrar ni alterar lo existente. Versión de esquema la que siga a la de identity-oauth | servidor |
| `retrieval.py` | Bono de uso y frescura tras la fusión; cupos y presupuesto en `context`; avisos de contradicción | servidor |
| `worker.py` y `store_*.py` | Trabajo `contradiction_check` tras cada alta; trabajo periódico `usage_maintenance` (decaimiento, propuestas de archivo) | servidor |
| `agent_tools.py`, `docs/contracts/kairos-mcp.json` | `memory_feedback`, `review_queue`, parámetros aditivos | servidor |
| Portal | Ficha de memoria con su puntuación y señales (sin texto de uso); vista «Revisión» con la cola; métricas de utilidad por proyecto | servidor |
| `tests/retrieval_eval/` | `dataset-v2-usage.jsonl` (corpus con historiales de uso simulados), `dataset-v1-contradictions.jsonl`, simulador de agente, medidas y umbrales | servidor |
| `kairos-mem` | Registro local de inyectadas y citadas, contadores locales, subida por la cola, índice compacto y presupuesto en la reinyección, comandos `memory review`, hook opcional por prompt | `kairos-mem` |
| custom-agents | Adaptador de claude-mem declara en `status.capabilities` lo que no tiene (`usage_feedback`, `contradictions`, `review_queue`) | custom-agents |

## Flujo (resumen)

1. Al empezar la sesión o al enviar un prompt, `kairos-mem` pide `context` con `max_tokens`. Recibe el índice compacto y el texto de las mejores, y anota localmente los `ref` inyectados (`injected`).
2. Al acabar el turno, compara esos `ref` con la respuesta y las llamadas a herramientas del agente. Anota `cited` o suma a `ignored`. Sube `{ref, señal, momento}` por la cola con `event_id`.
3. El servidor acumula el uso, recalcula la puntuación en el trabajo de mantenimiento y, con `MEMORY_USAGE_RANKING=on`, la aplica como bono acotado.
4. Cada alta dispara `contradiction_check` contra lo validado del proyecto. Si hay coincidencia, la entrada va a la cola y `context` avisa.
5. El trabajo de mantenimiento propone archivos. La persona resuelve la cola en el portal o con `kairos-mem memory review`.

## Alcance

- **Dentro:**
  - **L1 · Refuerzo por uso**: tabla de uso, señales, endpoint y herramienta `memory_feedback`, detección de citas en `kairos-mem`, puntuación con decaimiento y bono acotado en el ranking.
  - **L2 · Envejecimiento y caducidad**: factor de frescura con suelo, avisos de revisión para lo validado, propuestas de archivo en la cola, estado `archived` reversible.
  - **L3 · Contradicciones**: detectores (a) y (b), confirmación LLM opcional, cola `contradiction`, avisos en `context`, resolución por la curación.
  - **L4 · Contexto inyectado**: `max_tokens`, cupos, índice compacto, hook por prompt opcional en `kairos-mem`, medición de la tasa de uso.
  - **L5 · Banco y métricas**: bancos reproducibles sin LLM real, simulador de agente, métricas de utilidad por proyecto, informe de paridad y comparación manual con claude-mem.
  - **L6 · Portal**: vista «Revisión», métricas y contradicciones en el Mapa (CA-27).
- **Fuera:**
  - Que el sistema valide, sustituya, archive o borre **solo**. Todo lo que cambia una memoria lo decide la persona.
  - Compresión de observaciones con un LLM del usuario (observador): kairos-mem 1.x, según identity-oauth.
  - `smart_search`, `smart_outline`, `smart_unfold` e `import_review_cards`: motivo en la tabla de paridad.
  - File Read Gate y auto-clear en 1.0 (ver abajo).
  - Embeddings locales en `kairos-mem`: se decide con la medición de CA-19.
  - Memoria de equipo por encima de lo que ya da K1; otros proveedores de identidad.
  - Entrenar o afinar modelos con el uso; personalización por usuario del ranking (el uso se agrega por proyecto).
  - Reescribir `dataset-v1` o bajar sus umbrales.
  - Borrado físico de memorias; quitar tablas o columnas.
  - Lo que la segunda tabla de paridad manda a **Aparte** (iniciativa `team-workspace`, provisional): vista «Ahora», estado de sincronización por máquina, consumo de generación, resumen de equipo y relevos, consultas de grafo, exportar e importar (incluido claude-mem), ensayo con Cursor.
  - Despliegue real y corte al VPS (Iniciativa 5).

## File Read Gate y auto-clear (valoración)

| Idea | Qué aportaría | Qué cuesta | Decisión propuesta |
|---|---|---|---|
| **File Read Gate** | Ahorra tokens al evitar releer ficheros grandes con historial | Es un hook que **bloquea** una herramienta del agente: riesgo de romper el flujo, depende del anfitrión (Claude Code) y no mejora la memoria | **Fuera de 1.0.** En `kairos-mem` 1.x, como **aviso opcional sin bloqueo** («este fichero tiene 3 observaciones: refs») y solo si la medición de CA-20 muestra ahorro. Nunca apagado de otro modo que por defecto |
| **Auto-clear (33 % por defecto, opt-in)** | Evita degradación por contexto largo | Acciones sobre la sesión del anfitrión que no controlamos; ya existe reanudación con `work_state_*` | **Fuera.** Se mejora que el arranque tras limpiar reciba el work state en el cupo «recientes» (CA-14) |

## Manejo de errores

| Situación | Resultado |
|---|---|
| El cliente no puede subir uso | Se queda en la cola local y se reintenta; nunca bloquea la sesión |
| Señal de uso duplicada o con `event_id` repetido | Idempotente; se cuenta una vez |
| Señal sobre un `ref` sin permiso o inexistente | Se descarta con código tipado; no revela si existe |
| `contradiction_check` falla (proveedor caído) | Los detectores (a) y (b) deciden; el LLM se omite y se anota en la entrada |
| `max_tokens` menor que el mínimo del índice | Se devuelve el índice truncado con `truncated: true`, como hoy con `max_chars` |
| Cola de revisión llena (más de `N` abiertas) | No se crean más propuestas de `archive`; las de `contradiction` siguen (propuesta N = 500) |

## Criterios de aceptación

Convención: **[GWT]** se traduce 1:1 a un caso de prueba con el mismo ID. «No debe» recoge el efecto prohibido.

### L1 · Refuerzo por uso

- [ ] CA-01 — [GWT] Dado un proyecto con una memoria `M` que el agente cita en tres turnos distintos, Cuando el servidor recibe esas señales `cited` y recalcula, Entonces `GET` de la ficha de `M` muestra `usage.score > 0`, `cited = 3` y `last_used_at` del último turno. **No debe** guardar ni devolver texto del prompt, de la respuesta ni de las herramientas, ni el identificador del actor en el contador. Prueba de aceptación: un volcado de `memory.item_usage` tras el escenario solo contiene `project_id`, `item_id`, contadores y marcas de tiempo (test de esquema).
- [ ] CA-02 — Las señales tienen peso fijo y documentado: `confirmed` > `cited` > `injected` (que no refuerza por sí sola) y `corrected` e `ignored` restan. Un test unitario con reloj controlado comprueba el orden de las puntuaciones y que el decaimiento de D-05 baja la puntuación al pasar el tiempo sin uso.
- [ ] CA-03 — La señal es **idempotente y acotada**: repetir el mismo `event_id` no cambia la puntuación, y un cliente no puede subir la puntuación de una memoria por encima de `usage_bonus_max`, enviando más señales. **No debe** poder reforzar memorias de proyectos sin permiso `write` o `read` según la señal (`confirmed` solo desde la curación con `validate`). Test de permisos en los dos niveles.
- [ ] CA-04 — [GWT] Dado `dataset-v2-usage` (el corpus de `dataset-v1` más historiales de uso simulados y preguntas cuya memoria útil es la reforzada), Cuando se mide con `MEMORY_USAGE_RANKING=on` y con `off`, Entonces: (a) con `on`, **MRR del subconjunto `usage` sube al menos 10 puntos** (propuesta, se confirma con la medición); (b) **recall@5 y MRR sobre `dataset-v1` no bajan** respecto a `baseline.json` (cero regresión, ya que sin historial de uso el bono es 0); (c) `recall@10` no baja en ninguna pregunta (el re-ranking no quita candidatos). La puerta de CI falla si (a), (b) o (c) no se cumplen. Prueba de aceptación: `docker build --target retrieval-eval` con los tres informes.
- [ ] CA-05 — El bono de uso es **reversible**: con `MEMORY_USAGE_RANKING=off` el orden de `search` y `context` es idéntico bit a bit al de la versión anterior (test de igualdad sobre `dataset-v1`), y no se ha cambiado ningún dato de las memorias. Apagar y encender no pierde contadores.
- [ ] CA-06 — Las candidatas a lección de CA-80 (patrones repetidos) usan la puntuación de uso como criterio de orden y se ofrecen a `knowledge-curator` sin escribir el canon. **No debe** escribir en `docs/knowledge/approved/` (test de que `kairos-mem` no tiene escritura sobre esa ruta).
- [ ] CA-07 — `kairos-mem` mantiene los mismos contadores en su almacén local y los usa para ordenar la búsqueda local; sin cuenta, el refuerzo funciona. Prueba de aceptación: sin login, una memoria citada en tres sesiones sube por encima de otra de igual coincidencia léxica; tras el login, sus contadores aparecen en Kairos una sola vez.

### L2 · Envejecimiento y caducidad

- [ ] CA-08 — [GWT] Dado una memoria `unverified` sin uso con `occurred_at` hace 400 días y otra igual con uso hace 5 días, Cuando ambas coinciden igual con la consulta, Entonces la de uso reciente sale antes, y la antigua sigue apareciendo con su factor de frescura ≥ `MEMORY_FRESHNESS_FLOOR`. Una memoria `validated` de 400 días y sin uso **no pierde posición** por edad y recibe en la cola una entrada `review` («sin uso, ¿revisar?»). **No debe** borrar ni ocultar ninguna.
- [ ] CA-09 — [GWT] Dada una memoria no validada, sin uso ni relaciones durante más de `MEMORY_ARCHIVE_AFTER_DAYS`, Cuando corre `usage_maintenance`, Entonces se crea **una** entrada `archive` en la cola (idempotente por `item_id`) y la memoria **sigue** en las búsquedas hasta que la curación acepte. **No debe** proponer nunca el archivo de una memoria `validated`, ni de una con relaciones entrantes (CA-69), ni de una de un proyecto con captura apagada sin actividad (test de cada exclusión).
- [ ] CA-10 — Aceptar un `archive` marca `archived` (reversible, auditado con quién y cuándo): la memoria sale de `search` y `context` por defecto, aparece con `include_archived`, conserva sus versiones y relaciones, y «desarchivar» la devuelve idéntica. Rechazar la propuesta la silencia durante el doble de `archive_after_days`. Prueba de aceptación: archivar, buscar sin y con `include_archived`, desarchivar, y comprobar que el contenido y el hash canónico no cambian. Migración aditiva comprobada con una base de la versión anterior.

### L3 · Contradicciones

- [ ] CA-11 — [GWT] Dado un hecho validado `(Servicio A, pertenece_a, Proyecto X)` y una memoria nueva con `(Servicio A, pertenece_a, Proyecto Y)` (predicado declarado de valor único), Cuando se guarda la nueva, Entonces se crea una entrada `contradiction` que enlaza las dos, y `context` y la ficha de ambas muestran el aviso. Con un predicado **no** declarado de valor único (`toca`), **no** se crea entrada. **No debe** bloquear la escritura ni cambiar el estado de ninguna.
- [ ] CA-12 — Detector de similitud y polaridad con banco propio `dataset-v1-contradictions.jsonl` (sintético, es y en, congelado, con pares **contradictorios**, **consistentes**, **duplicados** y **cuasi-contradicciones** como cambio de fecha o de versión). Metas **propuestas**, que se fijan al medir: precisión ≥ 0,80 y recall ≥ 0,50 con el proveedor simulado, y **cero** pares consistentes de la lista «no debe disparar» marcados. La puerta de CI las comprueba y falla si baja una.
- [ ] CA-13 — La confirmación con LLM es opcional: con `MEMORY_CONTRADICTION_LLM=off` todo funciona con (a) y (b); con un proveedor simulado que contesta «confirma» o «descarta», solo se descartan propuestas, **nunca** se crean sin que (a) o (b) las propongan. Un test lo comprueba. **No debe** enviar al proveedor memorias de proyectos distintos al de la propuesta ni sin pasar por la redacción.
- [ ] CA-14 — Resolver una contradicción tiene tres salidas, todas humanas y auditadas: **mantener la validada** (descarta la nueva o la marca `superseded`), **validar la nueva** (la valida y sustituye a la anterior con `superseded_by`) o **ambas válidas** (se anota el contexto que las distingue y no se vuelve a proponer ese par). Prueba de aceptación en el portal y con `kairos-mem memory review`.

### L4 · Contexto inyectado

- [ ] CA-15 — [GWT] Dado un proyecto con 200 memorias, Cuando se pide `context` con `max_tokens = 800`, Entonces el estimador de tokens del texto devuelto es ≤ 800, el resultado indica el reparto real entre `recent`, `validated` y `relevant`, y un cupo vacío reasigna su presupuesto a los otros. Con `max_chars` solo, el comportamiento es el de hoy (test de igualdad). Contrato MCP: solo campos aditivos, comprobado por `test_contract_additive`.
- [ ] CA-16 — El contexto inicial lleva un **índice compacto** (ref, título, fecha, estado, coste de abrirla) y el texto completo solo de las de mayor puntuación; el agente puede abrir el resto con `get_observations`. Medida: con el mismo presupuesto, el índice permite referenciar **al menos el doble** de memorias que la inyección solo con texto (propuesta, se confirma al medir).
- [ ] CA-17 — [GWT] Dado un resumen de sesión reciente, una regla validada y una memoria muy relevante al prompt, Cuando se construye el contexto con presupuesto ajustado, Entonces las tres aparecen y ninguna memoria `superseded` o `archived` entra salvo aviso explícito. **No debe** inyectar contenido marcado `<private>` ni memorias de proyectos fuera de los permisos del token.
- [ ] CA-18 — El hook por prompt de `kairos-mem` es opcional y viene apagado. Activado, respeta el mismo presupuesto y no se ejecuta más de una vez por turno. Prueba de aceptación: sesión simulada con el hook activo y apagado, comparando tokens inyectados.

### L5 · Calidad, utilidad y paridad

- [ ] CA-19 — **Banco de utilidad reproducible.** `retrieval_eval` incorpora un simulador de agente determinista (sin LLM real) que, para cada pregunta, «usa» las memorias cuyas etiquetas esperadas figuran en el texto inyectado. Mide por cada configuración (sin refuerzo, con refuerzo, con índice, con presupuesto): **recall@5, MRR, tokens inyectados, tasa de uso** (citadas / inyectadas) y **tokens por memoria útil**. Corre en CI sin red y con el proveedor simulado. Las metas se fijan con la medición y se registran en «Valores medidos» del plan, como se hizo con la abstención.
- [ ] CA-20 — [GWT] Dado el corpus sintético y las preguntas del banco, Cuando se mide la **tasa de uso** de las memorias inyectadas con el simulador, Entonces el informe la publica por proyecto y la envía a `GET` de métricas (agregado, sin texto), y una caída de más de 10 puntos entre versiones falla el banco (propuesta). En producción, `kairos-mem` calcula la misma tasa con citas reales y la muestra en `doctor` y en el portal.
- [ ] CA-21 — **Comparación con claude-mem.** Un informe versionado (`measurements/claude-mem-comparison.md`), de **ejecución manual** y no de CI (claude-mem necesita su observador y su modelo), corre el mismo corpus sintético y las mismas preguntas de `dataset-v1` contra una instalación aislada de claude-mem y contra Kairos, con las mismas métricas de CA-19. La puerta de cierre es **no peor que claude-mem en recall@5 y en tokens por memoria útil**, y se documenta cada diferencia. Si no se puede automatizar una parte, el informe lo dice y por qué. Sin datos de cuentas del usuario en el repo.
- [ ] CA-22 — Las dos tablas de paridad de esta spec (claude-mem y cmem.ai) se copian a `docs/` y se mantiene: cada fila tiene un destino con enlace al CA o a la iniciativa que la cubre, y una prueba (`test_parity_table`) falla si una fila no tiene destino o enlaza a un CA inexistente.

- [ ] CA-27 — [GWT] Dado un par de memorias con una entrada `contradiction` abierta, Cuando se abre el Mapa del proyecto, Entonces el par se dibuja unido por una arista de tipo `contradice` con estilo propio y filtro, que desaparece al resolver la entrada. **No debe** dibujar aristas de contradicción entre memorias de proyectos distintos ni para quien no tiene permiso `read`.

### Transversales

- [ ] CA-23 — **Privacidad.** Ningún texto de prompt, respuesta o memoria sale del cliente en las señales de uso; el servidor no guarda actor en los contadores; `<private>` se aplica antes de todo cálculo. Prueba de aceptación: un evento con un bloque `<private>` y una señal de uso de su memoria no deja el texto en ninguna tabla nueva ni en los registros (test de volcado).
- [ ] CA-24 — **Regla de la casa verificada.** Un test recorre todo el código nuevo y comprueba que ninguna ruta cambia `validation_status`, `superseded_by` ni `archived` sin una acción de curación autenticada con permiso `validate`; las únicas escrituras automáticas son los contadores de uso y las entradas de la cola.
- [ ] CA-25 — **Compatibilidad.** El contrato `docs/contracts/kairos-mcp.json` y el de proveedor `contracts/memory/v1/` solo ganan campos y herramientas opcionales (test aditivo). Las migraciones son aditivas y se prueban sobre una base de la versión anterior en un PostgreSQL aislado, nunca contra la base desplegada. Las suites existentes pasan sin cambios.
- [ ] CA-26 — **Operación.** `usage_maintenance` y `contradiction_check` tienen métricas (duración, propuestas creadas, fallos), un límite de coste por ejecución y no degradan la latencia de `search` por encima del 10 % (propuesta) medido con el banco.

## Pruebas

- Suite del servidor en PostgreSQL aislado con reloj controlado (decaimiento, archivo, envejecimiento).
- Banco `retrieval_eval` ampliado: `dataset-v2-usage.jsonl` y `dataset-v1-contradictions.jsonl` congelados con su SHA-256; `dataset-v1` no se toca.
- Simulador de agente determinista y proveedor LLM simulado para la confirmación de contradicciones.
- Pruebas de contrato aditivo del MCP y del proveedor de memoria.
- Pruebas de `kairos-mem` con almacén local y servidor simulado (señales, cola, índice).
- Prueba de volcado para la privacidad (CA-23) y análisis estático para la regla de la casa (CA-24).
- Ensayo manual aislado con los tres clientes y comparación con claude-mem (CA-21), registrado en el ledger.

## Preguntas abiertas

| ID | Pregunta | Propuesta | Quién decide |
|---|---|---|---|
| P-01 | ¿Los pesos y exponentes de D-02 y D-05 sirven, o se calibran con datos reales del equipo? | Empezar con los valores clásicos y calibrar con el banco; revisar tras un mes de uso | Usuario y banco |
| P-02 | ¿Un agente que usa una memoria sin citar su `ref` se cuenta como útil? | No; se compensa con el aviso de que `cited` es una cota inferior (R-01) | Usuario |
| P-03 | ¿`memory_feedback` y `review_queue` como herramientas MCP nuevas, o solo API y CLI? | Herramientas nuevas y aditivas, para clientes MCP sin `kairos-mem` | Usuario |
| P-04 | ¿Los cupos 20/30/50 y `archive_after_days = 180` encajan con el uso real? | Valores iniciales; ajustables por proyecto en `policy` | Usuario |
| P-05 | ¿El contrato de proveedor v1 admite una operación `feedback`, o va a v1.1? | Aditiva en v1.1, acordada con la sesión de custom-agents | Sesiones kairos-mem y custom-agents |
| P-06 | ¿Hay un claude-mem instalable y reproducible para la comparación manual (CA-21), con qué modelo para su observador? | Versión fijada y modelo por defecto; si no es reproducible, el informe lo dice | Usuario |
| P-07 | ¿Qué predicados se declaran de valor único? | Solo los que el equipo confirme; `toca` y `se_apoya_en` no | Usuario y custom-agents |
| P-08 | ¿El archivo debe aplicarse también a memorias de equipos compartidos? | Sí, solo con permiso `validate` del proyecto | Usuario |

## Riesgos

| ID | Riesgo | Mitigación |
|---|---|---|
| R-01 | La cita se subestima: el agente usa una memoria sin nombrar su `ref` | Doble señal (ref en la respuesta y en las herramientas); `cited` se declara como cota inferior; el refuerzo medio no depende solo de ella (`confirmed`) |
| R-02 | **Bucle de retroalimentación:** lo que sube se inyecta más, se cita más y sube aún más; lo valioso pero nuevo no emerge | Bono con techo, decaimiento, `ignored` resta, y cupo de «recientes» fuera del refuerzo; se mide un subconjunto de memorias nuevas en el banco |
| R-03 | El refuerzo baja el recall del banco | Es un re-ranking de candidatos; cero regresión sobre `dataset-v1` como puerta (CA-04) y apagado por defecto |
| R-04 | Falsos positivos en contradicciones saturan la cola | Predicados de valor único en lista cerrada, umbral calibrado con banco, LLM solo confirma, techo de la cola |
| R-05 | Un proyecto compartido: alguien envenena el uso o la cola con señales falsas | Contadores acotados e idempotentes, permisos por señal, `confirmed` solo con `validate`, auditoría |
| R-06 | Privacidad: el uso revela hábitos | Solo contadores por proyecto y memoria, sin actor ni texto (CA-23) |
| R-07 | La comparación con claude-mem no es reproducible o no es justa (observador LLM, modelo de embeddings distinto) | Se documenta la configuración de cada lado y se separa la comparación de recuperación (justa) de la de observación (otra iniciativa) |
| R-08 | Tamaño y orden: depende de que `kairos-mem` 1.0 esté hecho | Hitos: L5 (banco) y L1 en servidor primero; `kairos-mem` después |
| R-09 | Alcance que se desborda hacia la compresión con LLM | Declarada fuera; solo se mide en CA-21 |
| R-10 | Migración sobre tablas grandes | Tablas nuevas y aditivas; medir antes, como CA-67 de identity-oauth |

## Referencias

- `docs/roadmap/2026-12-16-identity-oauth/spec.md`: CA-69 a CA-71, CA-77 a CA-81 y «Decisiones del usuario»; su `improvement-plan.md` («Valores medidos»).
- `server/memory_platform/retrieval.py`, `models.py`, `schema.sql`, `agent_tools.py`; `server/memory_platform/tests/retrieval_eval/` (`README.md`, `thresholds.json`).
- cmem.ai y cmem.ai/pricing, leídos el 2026-12-17 (las páginas de seguridad, privacidad y copias, sin leer).
- Repo `daycry/kairos-mem`: `docs/plan-extraccion.md` y `contracts/memory/v1/` (solo lectura).
- cmem.ai: portada, `/pricing` y `/teambrain`, leídos el 2026-12-17.
- claude-mem: releases de GitHub (v17.4.1 a v17.13.0), docs.claude-mem.ai (`file-read-gate`, `usage/my-work`, `cloud-sync`, `usage/search-tools`) y páginas de Greptile sobre el repo (refuerzo y auto-clear), leídos el 2026-12-17.
- ACT-R: modelo de activación base con decaimiento potencial (Anderson), como inspiración del peso; no se implementa el modelo completo.

## Decisiones del usuario (2026-12-17)

- «Sí, prepara esa iniciativa después de identity-oauth, claude-mem es un buen plugin, pero hemos de tener igual o mejor de calidad y utilidad».
- Alcance pedido en la conversación: refuerzo por uso, envejecimiento y caducidad, detección de contradicciones y paridad o superioridad con claude-mem.
- Todo lo demás de esta spec (D-01 a D-13, umbrales y cupos) es **propuesta del analista** pendiente de aprobación.

## Supuestos

- **Hecho técnico:** el ranking actual no usa edad ni uso (`retrieval.py:Retrieval.search`).
- **Hecho técnico:** no existe tabla de uso de memorias en `schema.sql`.
- **Hecho técnico:** la abstención por defecto no se activa porque baja el recall (T-03 de identity-oauth): el mismo cuidado manda aquí.
- **Hipótesis:** `kairos-mem` puede leer la respuesta del agente y sus llamadas a herramientas desde los hooks de fin de turno en los tres clientes — se verifica en el primer hito de L1.
- **Hipótesis:** un estimador de tokens `caracteres / 4` basta para presupuestar (error aceptable del orden del 20 % en es y en) — se mide en CA-15.
- **Hipótesis:** claude-mem se puede instalar de forma aislada para la comparación manual — P-06.
- **Restricción de negocio (access-control P-01):** el usuario y de 2 a 5 personas más; el volumen de señales es bajo y no exige infraestructura nueva.
- **Restricciones del proyecto (`CLAUDE.md`):** nunca pruebas destructivas contra la base desplegada; migraciones aditivas; se conserva el contrato de las herramientas MCP.
- Las cifras de esta spec (pesos, umbrales, porcentajes) son propuestas hasta que el banco las mida; ninguna se presenta como medida.

## Aprobación

- 2026-12-17: el usuario aprueba la spec («sí, apruébala y sigue con identity-oauth»), con sus decisiones D-01 a D-13 como propuestas. La evaluación y el plan se hacen después de identity-oauth; las cifras se fijan midiendo.

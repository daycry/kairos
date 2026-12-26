---
design: design.md         # manda sobre el contrato de este plan (ver su apartado 4.6)
test-plan: test-plan.md
generacion:
  inicio: 2026-12-26T07:31:32Z
  fin: 2026-12-26T07:44:28Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 50000, cache_creacion: 280000, cache_lectura: 4000000 }  # estimado
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 1.10          # estimado: 330.000 facturables ÷ 300.000 tok/h
  duracion: 13m           # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
---

# 2026-12-17-memory-learning

> Un agente que empieza sabiendo lo que importa, en menos tokens; y una persona que ve en un sitio lo que espera su decisión. Entregas 1 y 2 al detalle; 3 a 5, esbozadas.

| | |
|---|---|
| **Fecha** | 2026-12-26 |
| **Estado** | borrador |
| **Tipo** | Nueva Funcionalidad |
| **Prioridad** | Alta |
| **Solicitante** | Daycry |
| **Responsable** | Daycry; implementa y revisa Opus 5.6 |
| **Spec** | [`spec.md`](spec.md) |
| **Evaluación** | [`evaluation.md`](evaluation.md) |
| **Diseño** | `design.md`, lo produce T-02 antes de cualquier código |

---

## Cuadro de mando

| Métrica | Estimado | Real | Confianza |
|--------|---------|------|-----------|
| Tiempo humano | **711,6 h** (593,0 h base +20 %) | 0 h | Media |
| Tiempo IA (ejecución) | **83,0 h** (+ 20,8 h supervisión) | 0 h | Baja: ratio sin calibrar |
| Coste total | **35.580 €** + tokens (⚠️ verificar precio) | 0 € | Media |
| Tokens IA | **24,9 M** (in 22,91 M / out 1,99 M) | 0 | Baja |
| Multiplicador productividad | **×6,9** | — | — |
| Tareas | **17**, 4 condicionadas | 0 hechas | — |

Sin las cuatro condicionadas: 13 tareas, 590,4 h, 70,5 h IA y 29.520 €.

---

## Estimación por fase

| Fase | Estimado (h) | Horas IA | Tokens (in / out) | Coste € |
|------|-------------|----------|-------------------|---------|
| Entrega 1 — Kairos (T-02 a T-06) | 225,6 | 23,2 | 6,40 M / 0,56 M | 11.280 |
| Entrega 1 — kairos-mem (T-07 a T-09) | 172,8 | 17,8 | 4,91 M / 0,43 M | 8.640 |
| Entrega 1 — medición y cierre (T-01, T-10) | 28,8 | 10,7 | 2,95 M / 0,26 M | 1.440 |
| Entrega 2 — Kairos (T-11 a T-14) | 217,2 | 22,3 | 6,16 M / 0,54 M | 10.860 |
| Entrega 2 — kairos-mem (T-15, T-16) | 52,8 | 5,4 | 1,49 M / 0,13 M | 2.640 |
| Entrega 2 — cierre (T-17) | 14,4 | 3,6 | 0,99 M / 0,09 M | 720 |
| **Total** | **711,6 h** | **83,0** | **22,91 M / 1,99 M** | **35.580 €** |

Las cifras son las de la evaluación, repartidas. Cuatro ajustes, sin cambiar los totales:

- T-02 sale de C-01 (7,2 h) y C-02 (14,4 h). El diseño de la cola se cuenta en T-11.
- La página «Contexto» y la ficha (T-06) salen de C-01 y C-02.
- T-01 sale de «cierre y mediciones».
- T-16 sale de C-09. Por eso, decir que no a la decisión 1 quita 92,4 h, 9,5 h IA y 4.620 €: 9,6 h más que las 82,8 h de la evaluación.

---

## Presupuesto económico

**Coste = (horas × tarifa) + coste de tokens de IA.** Importes en **EUR**.

### Supuestos (ajustables)

| Parámetro | Valor | Nota |
|-----------|-------|------|
| Tarifa de desarrollo | 50 €/h | Valor por defecto; no hay `.claude/rates.json` |
| Modelo IA | Opus 5.6 | Implementa y revisa. Sin Codex |
| Precio input / output | ⚠️ verificar | No se suma a ningún total |
| Tokens por hora IA | 300.000 | Sin calibrar: `CALIBRATION.md` no tiene medida propia |
| Supervisión | 25 % de las horas IA | |
| Margen de contingencia | 20 % | Incluido en todas las horas |

### Desglose

| Concepto | Cálculo | Importe |
|----------|---------|---------|
| Desarrollo (base) | 593,0 h × 50 €/h | 29.650 € |
| Margen de contingencia | +20 % | 5.930 € |
| Tokens IA | 24,9 M × precio | ⚠️ verificar |
| **Total estimado (con margen)** | 711,6 h × 50 €/h | **35.580 € + tokens** |

---

## Previsión de tokens (por fase)

| Fase | Input (tok) | Output (tok) | Total (tok) | Coste € |
|------|------------|-------------|-------------|---------|
| Entrega 1 | 14,27 M | 1,24 M | 15,51 M | ⚠️ verificar |
| Entrega 2 | 8,64 M | 0,75 M | 9,39 M | ⚠️ verificar |
| **Total** | **22,91 M** | **1,99 M** | **24,90 M** | ⚠️ verificar |

**Método:** horas IA de la evaluación × 300.000 tokens, 92 % de entrada y 8 % de salida. No incluye la lectura de caché.

---

## Productividad IA (humano vs. IA)

| KPI | Valor |
|-----|-------|
| Horas humanas estimadas | 711,6 h |
| Horas IA (ejecución) | 83,0 h |
| Supervisión humana | 20,8 h |
| **Horas totales (IA + supervisión)** | **103,8 h** |
| Horas ahorradas | 607,8 h |
| **Ahorro** | **85,4 %** |
| **Multiplicador de productividad** | **×6,9** |
| FTE equivalentes | 3,8 |

Horas con el margen incluido. Las horas IA son un supuesto hasta que una iniciativa se mida por tarea.

---

## Resumen ejecutivo

La entrega 1 mejora lo que recibe el agente y empieza a medir si le sirve. La entrega 2 da a la persona una papelera, un archivo reversible y una cola de decisiones. Nada decide solo: las únicas escrituras automáticas son cuentas y propuestas.

### Objetivos

- Contexto con presupuesto: la respuesta entera cabe en los tokens pedidos y nombra al menos el doble de memorias.
- Una tasa de uso real por proyecto, sin guardar textos ni quién.
- Recuperar algo retirado o archivado sin tocar la base de datos.
- Saber, antes de planificar la entrega 3, si hay señal suficiente para reordenar por uso.

---

## Decisiones

### Tomadas

| Asunto | Decisión |
|---|---|
| Herramientas MCP (P-03, P-18) | Ninguna nueva. Rutas de `/v1` y CLI; el servidor cuenta las aperturas |
| Contradicciones (P-24) | Fuera de este plan; solo si la medición lo avala |
| P-19 a P-23 y P-25 a P-27 | La recomendación de la spec. En estas entregas solo aparece una variable, `MEMORY_ARCHIVE_AFTER_DAYS` |
| Borrado definitivo (CA-28) | Se cumple desde la entrega 1 |

### Pendientes del usuario

| Decisión | Tareas que dependen | Si es que no |
|---|---|---|
| 1. Papelera (K-18) y Diagnóstico con títulos (K-25) | T-13, T-14, T-16 | Se cancelan. La entrega 2 queda en T-11, T-12, T-15 y T-17. Ahorra 92,4 h, 9,5 h IA y 4.620 € |
| 2. Descargar lo validado del proyecto a cada equipo (P-17) | T-08 | Se cancela. El agente sigue viendo solo lo de su equipo y lo que busque en Kairos. Ahorra 28,8 h, 3,0 h IA y 1.440 € |

Ninguna otra tarea depende de ellas. La migración de la papelera es la última (24) y su diseño va dentro de T-13. K-18 y K-25 también se pueden contestar por separado: T-14 no necesita T-13 ni T-16.

---

## Qué se hace según lo que se mida

T-01 va primero. Los umbrales son una **propuesta de este plan**, no una medida.

| Resultado | Qué se hace |
|---|---|
| Se cita alguna memoria en el 10 % de las sesiones o más | T-09 como está escrita |
| Entre el 2 % y el 10 % | Se cuenta igual, y T-09 prueba una línea en el contexto que pida nombrar el id. La entrega 3 se apoyaría en aperturas y validación |
| Menos del 2 % | T-09 no detecta citas: cuenta inyectadas y abiertas. La tasa pasa a ser abiertas / inyectadas |
| Tampoco se abren | Se publica el contexto mejorado y la entrega 3 no se planifica |
| `caracteres / 4` se equivoca un 20 % o menos | Se queda en 4 |
| Se queda corto en más de un 20 % en español | Un divisor menor, el mismo para todos los idiomas y en los dos repositorios. La respuesta dice cuál se usó |

### Valores medidos

Los rellenan T-01, T-05 y T-10.

| Medida | Valor | Fecha y tarea |
|---|---|---|
| Sesiones con alguna cita | **Sin medir para `kairos-mem`**: ninguna de las sesiones guardadas del equipo del usuario tenía su contexto. Con la memoria propia de custom-agents, 2 de 9, provisional y sin valor para decidir (menos de 30, y las 2 son de repositorios donde esos ids son el tema). T-09 se hace como está escrita, para que mida ella; la entrega 3 no se decide todavía | 2026-12-26, T-01 |
| Sesiones con alguna apertura | Sin medir para `kairos-mem`, por lo mismo. Con custom-agents, 1 de 9 | 2026-12-26, T-01 |
| Error del estimador, español e inglés | `caracteres / 4` se queda corto siempre: −42 % de media en español (peor −54 %) y −27 % en inglés (peor −51 %), con 8 textos sintéticos por idioma. Se cumple la fila «más de un 20 %»: el divisor pasa a 2, que en líneas de índice da −8 % y −2 %. Falta medirlo con las líneas reales de Kairos | 2026-12-26, T-01 |
| Tasa de uso y tokens por memoria útil, simulados | Con 2 caracteres por token. Sin presupuesto: 72 útiles de 720 nombradas (0,1) y 9.068 tokens de respuesta por memoria útil. Con 1.000: 72 de 641 (0,11) y 982. En una sonda con 20 validadas, 1.000 no pierde ninguna de las 72 y 800 pierde 2. Recomendado: 1.000 | 2026-12-26, T-05 |
| p95 de `search`, `context` y `get_observations` frente a la 0.10.0 | **Sin certificar**: el equipo estaba tan cargado que la 0.10.0 contra sí misma ya difería un 20 % y un 24 %. Con llamadas gemelas (800 por versión y serie, 4.000 memorias, `12636e6`): `search` +1,5 % [−5,8, +9,1]; `context` +7,9 % [0,0, +12,4] en una serie y −6,1 % [−9,8, −0,6] en otra; `get_observations` +0,5 % [−5,8, +9,6]. Sin indicio de que empeore. Falta repetirlo con el equipo libre | 2026-12-26, T-10 |

---

## Orden y trabajo en paralelo

**Entrega 1**

| Paso | Kairos | `kairos-mem` (su sesión) |
|---|---|---|
| 1 | T-02, diseño y lentes. Aparte, el simulador de T-05 | T-01, medición. Después T-07, que se publica sola |
| 2 | T-03 y T-04 a la vez, en ramas distintas | T-08, si entra; T-09 contra el servidor simulado |
| 3 | Entra T-03. T-04 trae `main`, **regenera** el contrato y entra | T-09 adopta el contrato |
| 4 | T-06, y T-05 con las cifras del presupuesto | T-09 contra un Kairos aislado |
| 5 | T-10, los dos repositorios | |

**Entrega 2**

| Paso | Kairos | `kairos-mem` (su sesión) |
|---|---|---|
| 1 | T-11 | T-15 contra el servidor simulado |
| 2 | T-12 y T-14 a la vez | T-15 adopta el contrato |
| 3 | T-13 | T-16, después de T-13 |
| 4 | T-17, los dos repositorios | |

**Ficheros compartidos, y quién entra antes**

| Fichero | Tareas | Regla |
|---|---|---|
| `mp/models.py`, `mp/app.py` | T-03, T-04 | T-03 primero. T-04 solo añade a `Context` |
| `mp/retrieval.py` | T-03 (`details`), T-04 (`context`) | Funciones distintas; la lógica va en módulos nuevos |
| OpenAPI y contrato MCP | T-03, T-04, T-11, T-13, T-14 | El último en entrar regenera. Nunca se resuelve el conflicto a mano |
| `mp/erasure.py`, `mp/erasure_schema.py` | T-03, T-11, T-13 | En ese orden, una migración cada una |
| `mp/portal_store.py` | T-11, T-14 | T-14 empieza con T-11 dentro |
| `mp/tests/e2e_portal.py` | T-06, T-12, T-13, T-14 | Un flujo nuevo por tarea; T-12 entra antes que T-14 |
| `.github/workflows/ci.yml` (`KAIROS_MIN_TESTS`) | T-03, T-04, T-05, T-11, T-13 | El que entra después suma sobre el valor de `main` |
| `docs/manual.md` y `docs/manual.es.md` | T-06, T-12, T-13 | Apartados distintos |

---

## Contrato entre Kairos y kairos-mem

Es la propuesta que T-02 confirma o corrige. Una vez cerrada, `kairos-mem` la adopta con el commit y el hash, como hasta ahora.

> **Corregido en el diseño (2026-12-26).** Hay diez cambios sobre lo que sigue, en [`design.md`](design.md#46-qué-cambia-del-contrato-del-plan), y manda el [contrato exacto](design.md#47-contrato-exacto) de ese documento.

### Cómo sabe el cliente qué admite el servidor

`GET /v1/auth/me` añade claves a `capabilities.features`. Si falta la clave, el cliente no llama. Un 404 o un 405 en una ruta anunciada vale como «no admitido» hasta la siguiente lectura de `/v1/auth/me`.

| Clave | Desde | Significa |
|---|---|---|
| `usage: true` | 0.11.0 | Rutas de uso |
| `context_tokens: true` | 0.11.0 | `context` acepta `max_tokens` |
| `review: true` | 0.12.0 | Cola, archivado y campo `archived` |
| `trash: true` | 0.12.0, solo si entra T-13 | Papelera |

### Subir el uso — `POST /v1/projects/{project_id}/usage`

Permiso `read`. Un envío gasta 1 de la cuota diaria de escritura, lleve las memorias que lleve.

```json
{"event_id": "0b0e4c1e-6d0a-4a55-9a53-1f0f3d1c2b7a",
 "items": [{"item_id": "id de Kairos", "day": "2026-12-26", "injected": 3, "cited": 1}]}
```

| Campo | Límite |
|---|---|
| `event_id` | UUID, único por proyecto. Se recuerda 90 días |
| `items` | De 1 a 200, sin repetir `item_id` y `day` |
| `item_id` | El id de Kairos, no el `km_…`. De 1 a 200 caracteres |
| `day` | Fecha UTC, de 30 días atrás a mañana. El cliente tira lo más antiguo |
| `injected`, `cited`, `opened` | Enteros de 0 a 100, 0 si faltan; al menos uno mayor que 0. `opened` solo lleva los `memory show` locales: lo abierto por MCP ya lo cuenta Kairos |
| Cualquier otro campo | 422 |

Respuesta 200: `{"event_id": "…", "accepted": 180, "ignored": 20, "duplicate": false}`. `ignored` junta lo que no existe, está retirado o borrado, o es de otro proyecto, sin decir cuáles. Repetido: `duplicate: true` y ninguna cuenta cambia.

| Respuesta | Qué hace `kairos-mem` |
|---|---|
| 401, 403, 404 de proyecto | Para, conserva el lote y lo dice como hoy en la sincronización |
| 404 o 405 de ruta | No admitido. Conserva las cuentas en local |
| 413, 422 | Descarta el lote, lo anota y `doctor` lo cuenta. No insiste |
| 429 | Espera lo que diga `Retry-After` |
| 5xx, corte o plazo | Repite el mismo `event_id` con el mismo cuerpo |

El uso va después de las memorias en cada pasada, y su fallo no detiene la sincronización.

### Leer el uso

| Ruta | Permiso | Respuesta |
|---|---|---|
| `GET /v1/projects/{project_id}/usage?days=30` (1 a 180) | `read` | `{"project_id", "days", "measured_since", "injected", "cited", "opened", "items_used", "rate"}`. `rate` es citadas / inyectadas, o `null` sin inyectadas |
| `GET /v1/notes/{item_id}/usage?project_id=…` | `read` | `{"item_id", "measured_since", "injected", "cited", "opened", "last_used_at"}`; 404 si no existe, no se puede leer o se retiró |

La puntuación (`usage.score` de CA-01) es de la entrega 3.

### Contexto con presupuesto

`max_tokens` es opcional, de 200 a 8.000, en `/v1` y en la herramienta `context`. Con él, la respuesta añade `budget` (`max_tokens`, `estimated_tokens`, `chars_per_token` y `split` con `recent`, `validated` y `relevant`) y los `items` llevan `excerpt: ""`, porque el campo es obligatorio. Si se envía también `max_chars`, manda el más estricto. Sin `max_tokens`, nada cambia. El arranque de `kairos-mem` no lo usa: su hook no toca la red.

### Memoria validada del equipo (solo si entra T-08)

No hay nada nuevo en Kairos: `GET /v1/notes?project_id=…&validation_status=validated&order=recent&limit=10`, tres páginas como mucho. La respuesta trae el contenido entero, hasta unos 100 KB por memoria: el cliente corta la lectura a 4 MB por página y guarda 300 caracteres. Si una página pasa de ahí o llega `scan_limited`, usa lo que tenga completo y lo dice en `doctor`.

### Cola y archivado (entrega 2)

| Ruta | Permiso | Qué hace |
|---|---|---|
| `GET /v1/projects/{project_id}/review?status=open&limit=50&cursor=…` | `validate` | `items` con `id`, `kind` (`archive` o `review`), `status` (`open`, `snoozed`, `accepted`, `rejected`), `item_id`, `title`, `validation_status`, `reason`, `created_at`, `snoozed_until`. `limit` de 1 a 100 |
| `POST /v1/projects/{project_id}/review/{id}` | `validate` | `{"action": "accept" \| "snooze" \| "reject", "snooze_days": 1 a 365}`; 30 días si falta |
| `POST /v1/notes/{item_id}/archive?project_id=…` y `…/unarchive` | `validate` | `{"item_id", "archived", "archived_at"}`. Repetirlo no cambia nada |

- `title` se lee de la memoria al contestar; la cola no lo guarda. `reason` es un código (`unused`), nunca un fragmento.
- Aceptar `archive` archiva. Aceptar `review` significa «sigue valiendo» y calla el doble del plazo.
- 409 si otra persona ya decidió algo distinto; la respuesta trae el estado actual. Repetir la misma decisión da 200.
- `include_archived` es un parámetro de `/v1/search`, `/v1/context` y `/v1/notes`. El MCP no lo tiene.
- `get_observations` y `observations/get` añaden `archived: true` y **mantienen `state: "live"`**.

### Papelera (solo si entra T-13)

`GET /v1/projects/{project_id}/trash` lista con `write`. `POST /v1/projects/{project_id}/trash/{item_id}/restore` recupera con `write`, y con `validate` si lo que vuelve estaba validado. Un texto borrado de forma definitiva responde 404, como algo que nunca existió.

### Qué pasa con versiones cruzadas

| Kairos | `kairos-mem` | Resultado |
|---|---|---|
| 0.10.0 o anterior | nuevo | Sin `usage` ni `review`: ninguna llamada nueva. El contexto de T-07 y la descarga de T-08 funcionan. Lo contado espera en el equipo y, tras actualizar Kairos, suben los últimos 30 días |
| nuevo | 1.9.0 o anterior | Todo responde como hoy. Kairos solo cuenta aperturas, así que no propone archivar nada de ese proyecto. Una memoria archivada sigue visible en ese equipo; una recuperada sigue oculta |
| nuevo | nuevo | Todo |
| vuelve de 0.11.0 a 0.10.0 | nuevo | Las tablas nuevas se quedan sin usar. Al volver a subir se limpia lo borrado entre medias |
| vuelve de 0.12.0 a 0.11.0 | cualquiera | Lo archivado se vuelve a ver hasta actualizar otra vez. No se pierde |

---

## Datos necesarios para un informe completo

- [x] **Alcance** cerrado: entregas 1 y 2
- [x] **Spec y evaluación** con cifras por característica
- [x] **Repositorios** leídos: Kairos 0.10.0 y `kairos-mem` 1.9.0
- [ ] **Decisión 1** del usuario: T-13, T-14 y T-16
- [ ] **Decisión 2** del usuario: T-08
- [ ] **Permiso del usuario** para que T-01 lea en local sus transcripciones. Sin él, T-01 mide solo el estimador y T-09 sigue la fila «entre el 2 % y el 10 %»
- [ ] **Precio de los tokens**

---

## Análisis de impacto

- **`mp/agent_store.py` y `mp/retrieval.py`** — son el camino de lectura del agente. El recuento se añade ahí sin escribir en la petición.
- **`mp/erasure.py`** — cada tabla nueva entra en el borrado definitivo y en su prueba de inventario.
- **Once módulos con consultas a `memory_items`** — filtran lo archivado en T-11.
- **`mp/worker.py`** — gana su primera tarea periódica.
- **`docs/contracts/`** — campos y rutas nuevas; siguen siendo 34 herramientas.
- **`lib/memory/sync.mjs` de `kairos-mem`** — gana dos pasos, uso y archivado, que no pueden parar lo que ya hace.

---

## Cambios arquitectónicos

- **Una fila por memoria y día, no una por evento.** Sirve para el decaimiento de la entrega 3 y no permite reconstruir qué hizo una persona.
- **Contar en memoria y volcar aparte**, como la cuota diaria. Una caída brusca pierde como mucho un minuto de aperturas; es aceptable en una cuenta aproximada.
- **`confirmed` y `corrected` no se guardan.** Se pueden sacar del estado y de las versiones cuando la entrega 3 los necesite.
- **Archivado es una columna, no un estado del contrato.** Un estado nuevo pararía la sincronización de `kairos-mem` 1.9.0.
- **La inactividad se cuenta desde que se mide.** El plazo parte de la más reciente entre la fecha de la memoria y la primera subida de uso del proyecto.
- **Código nuevo en módulos nuevos.** Permite trabajar en paralelo y quitar lo condicionado entero.

---

## Archivos a crear/modificar

La lista exacta está en cada tarea. Lo nuevo:

| Archivo | Acción | Propósito |
|---------|--------|-----------|
| `mp/usage.py`, `mp/usage_schema.py` | Crear | Uso y esquema 22 (T-03) |
| `mp/context_budget.py` | Crear | Presupuesto y reparto (T-04) |
| `mp/tests/retrieval_eval/simulated_agent.py` | Crear | Agente simulado (T-05) |
| `mp/review.py`, `mp/review_schema.py`, `web/src/review-panel.ts` | Crear | Cola y archivado, esquema 23 (T-11, T-12) |
| `mp/trash.py`, `mp/trash_schema.py`, `web/src/trash-panel.ts` | Crear, condicionado | Papelera, esquema 24 (T-13) |
| `lib/memory/usage.mjs`, `lib/kairos-api.mjs`, `lib/memory/review.mjs` | Crear en `kairos-mem` | Uso, cliente de `/v1` y cola (T-09, T-15) |
| `lib/memory/team.mjs` | Crear en `kairos-mem`, condicionado | Validadas del equipo (T-08) |

---

## Dependencias y prerequisitos

- Kairos 0.10.0 publicado y la rama de evaluación fusionada.
- La sesión de `kairos-mem` libre para T-01 y T-07, que no esperan a Kairos.
- Las lentes de T-02 cerradas antes del primer commit de código en T-03, T-04 y T-11.
- La entrega 2 empieza con la 1 publicada: así se mide uso real desde el principio.

---

## Criterios de aceptación (global)

**Entrega 1**

- [ ] CA-15, CA-16, CA-17, CA-20, CA-23, CA-25 y CA-28.
- [ ] CA-01, CA-03 y CA-19 en lo que no es puntuación ni refuerzo.
- [ ] Un equipo que no actualiza `kairos-mem` no nota ningún cambio.

**Entrega 2**

- [ ] CA-09, CA-10, CA-24 y CA-26, y el aviso de lo validado sin uso de CA-08.
- [ ] CA-28 también para la cola.

**Las dos**

- [ ] Ninguna memoria cambia de estado sin una persona.
- [ ] Ensayo del paquete completo y ninguna revisión abierta al fusionar o publicar.

---

## Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|-------------|---------|------------|
| Casi nunca se cita una memoria | Alta | Alto | T-01 lo mide antes; aperturas y validación no dependen de la cita |
| Queda una consulta sin filtrar lo archivado | Media | Alto | `test_archived_reads.py` recorre todas las lecturas y falla con una nueva |
| Contar al leer frena la búsqueda | Media | Alto | Volcado fuera de la petición, prototipo medido en T-02 y puerta del 10 % en T-10 |
| Un volcado o un lote tardío resucita el uso de algo borrado | Media | Alto | Se escribe unido a la memoria viva y bajo su bloqueo; prueba con las dos cosas a la vez |
| La sincronización de `kairos-mem` se cuenta como uso | Alta sin cuidado | Medio | No cuenta ninguna lectura con `include_state`, que la 1.9.0 siempre envía; prueba con su llamada real |
| Se archiva lo que sí se usa, desde equipos sin actualizar | Media | Alto | Solo propone en proyectos que envían uso, y siempre decide una persona |
| Las pruebas de navegador no corren porque la PR solo cambia `web/` | Alta sin cuidado | Medio | Cada tarea del portal cambia `e2e_portal.py` y enlaza la ejecución |
| Texto de otras personas en cada equipo (T-08) | Segura si entra | Medio | 30 memorias, 300 caracteres, se borra al perder el acceso y lo dicen las guías |
| La respuesta de `/v1/notes` trae todo el contenido | Media | Medio | Páginas de 10, corte a 4 MB, en segundo plano |
| Las revisiones cuestan más que el código | Media | Medio | El cierre es una tarea con sus horas; se cierra sin Critical |

---

## Entregas 3 a 5: esbozo, sin tareas

No se planifican hasta ver los valores medidos de la entrega 1.

| Entrega | Qué da | Estimado en la evaluación | Qué hace falta para planificarla |
|---|---|---|---|
| 3. Lo útil sube | Un bono pequeño dentro de los primeros resultados, frescura, orden local y contexto por mensaje opcional | 165,6 h, 22,9 h IA, 8.280 € | Unas semanas de uso real y señal suficiente |
| 4. Contradicciones | Aviso cuando algo nuevo contradice lo validado | 267,6 h, 35,3 h IA, 13.380 € | Que el banco de CA-12 llegue a sus metas con los modelos reales |
| 5. Comparación con claude-mem | Una respuesta con cifras | 64,8 h, 13,4 h IA, 3.240 € | La entrega 3 cerrada |

---

## Métricas de éxito

- Tasa de uso por proyecto, visible en el portal y en `doctor`, con al menos 30 sesiones detrás.
- Tokens por memoria útil: menos con presupuesto que sin él, en el banco de T-05.
- Propuestas de archivo rechazadas: si pasan de la mitad, el plazo de 180 días es corto.
- Horas y tokens medidos en las 17 tareas, para tener el primer ratio propio.

---

## Changelog del plan

| Fecha | Cambio | Autor |
|-------|--------|-------|
| 2026-12-26 | Creación del plan: entregas 1 y 2 al detalle, 3 a 5 esbozadas | planner |

---

## Siguiente paso

El usuario contesta las decisiones 1 y 2 y da el visto bueno. Mientras tanto se puede empezar por T-01, T-02 y T-07, que no dependen de ellas.

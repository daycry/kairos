---
generacion:
  inicio: 2026-12-26T07:18:37Z
  fin: 2026-12-26T07:29:28Z
  fuente: estimado        # usage-meter degradó: «carpeta de transcripciones no disponible»; tokens y horas estimados a juicio
  tokens_reales: { entrada: 0, salida: 50000, cache_creacion: 260000, cache_lectura: 4000000 }  # estimado; incluye poner la spec al día
  eur: null               # sin coste: sin medida ni tarifa verificada
  horas_ia: 1.03          # estimado: 310.000 facturables ÷ 300.000 tok/h
  duracion: 11m           # reloj según usage-meter
  ratio_usado: 300000     # default no calibrado
---

# 2026-12-17-memory-learning

> Evaluación de «Memoria que mejora con el uso», para decidir qué se planifica, en qué orden y en cuántas entregas.

| | |
|---|---|
| **Fecha** | 2026-12-26 |
| **Estado** | en-revision |
| **Prioridad global** | Alta |
| **Solicitante** | Daycry |
| **Spec** | [`spec.md`](spec.md) (aprobada el 2026-12-17, hechos al día el 2026-12-26) |
| **Plan** | [`improvement-plan.md`](improvement-plan.md) (entregas 1 y 2) |
| **Características evaluadas** | 16, en 5 entregas |

---

## Cuadro de mando

| Métrica | Total estimado | Confianza |
|--------|----------------|-----------|
| Esfuerzo humano equivalente | **1.209,6 h** (1.008 h base +20 %), de las que 508,8 h son revisión | Media-Baja: nunca se han registrado horas humanas |
| Tiempo IA (ejecución) | **154,7 h** nominales (128,9 h base +20 %) (+ 38,7 h supervisión) | Media-Baja |
| Coste | **60.480 €** de desarrollo + tokens ⚠️ verificar | Media-Baja / sin cifra |
| Tokens IA facturables | **~46,4 M** (in 42,7 M / out 3,7 M) | Baja |
| Multiplicador productividad | **×6,3** | — |
| Características | **16** en **5 entregas** | — |

Las horas humanas dicen lo que vale el trabajo y las horas IA, lo que cuesta al ciclo: no se suman. Las horas IA nominales tampoco son tiempo de reloj; la referencia de calendario está en «Productividad IA».

---

## Resumen ejecutivo

La spec sigue siendo buena y casi todo está por hacer: no hay señal de uso, envejecimiento ni contradicciones. Lo que ha cambiado es el punto de partida. `kairos-mem` ya construye el contexto del arranque con un tope de 4.000 caracteres, así que el ahorro de tokens empieza ahí y no en el servidor.

**Veredicto: go con condiciones.** Planificar ya las entregas 1 a 3, que dan contexto mejor, papelera, revisión y refuerzo. La entrega 4, contradicciones, solo después de medir. La 5 cierra con la comparación con claude-mem.

La primera entrega es la más útil: se nota en cada sesión, y además empieza a contar el uso. Sin esa cuenta no funcionan ni el refuerzo ni el envejecimiento.

---

## Entregas propuestas

Cada una se publica sola. Horas con el margen del 20 %; «cierre» incluye la revisión del conjunto y las mediciones.

| # | Entrega | Qué nota la persona | Kairos | `kairos-mem` | Cierre | Total | Horas IA | Coste |
|---|---|---|---|---|---|---|---|---|
| 1 | **Contexto útil y medido** | El agente empieza sabiendo lo que decidió todo el equipo, en menos tokens, y también tras `/clear` | 225,6 h | 172,8 h | 28,8 h | **427,2 h** | 51,7 | 21.360 € |
| 2 | **Papelera y revisión** | Recupera lo que retiró por error y ve en un sitio lo que espera su decisión | 217,2 h | 52,8 h | 14,4 h | **284,4 h** | 31,3 | 14.220 € |
| 3 | **Lo útil sube** | Lo que sirve aparece antes; lo viejo y sin uso, después | 75,6 h | 66,0 h | 24,0 h | **165,6 h** | 22,9 | 8.280 € |
| 4 | **Contradicciones** (tras medir) | Un aviso cuando algo nuevo contradice lo validado | 196,8 h | 42,0 h | 28,8 h | **267,6 h** | 35,3 | 13.380 € |
| 5 | **Comparación con claude-mem** | Una respuesta con cifras a «¿es igual o mejor?» | 43,2 h | — | 21,6 h | **64,8 h** | 13,4 | 3.240 € |
| | **Total** | | **758,4 h** | **333,6 h** | **117,6 h** | **1.209,6 h** | **154,7** | **60.480 €** |

- **La entrega 1 son dos publicaciones.** El contexto de `kairos-mem` sale sin esperar a Kairos: las memorias validadas ya se pueden leer con `GET /v1/notes`. Solo la subida de señales necesita el Kairos nuevo, y con uno anterior se quedan en el equipo.
- **custom-agents no tiene trabajo obligatorio.** Usa `kairos-mem` y recibe el contexto mejorado sin cambiar nada.
- **Un repositorio, una sesión.** Kairos publica primero su contrato y `kairos-mem` lo adopta con su commit y su hash, como hasta ahora.

---

## Decisiones que necesita el usuario

| # | Decisión | Recomendación | Efecto |
|---|---|---|---|
| 1 | **¿Entran la papelera (K-18) y Diagnóstico con títulos (K-25)?** Amplían el alcance aprobado (P-16) | **Sí las dos**, en la entrega 2. Recuperar lo retirado y desarchivar son la misma pantalla. K-24 (búsqueda), a una versión del portal. K-19 (worker con dos carriles), solo si se activa la confirmación con LLM | Incluidas: 82,8 h, 8,5 h IA, 4.140 €. K-19 no está incluida: 57,6 h, 5,9 h IA, 2.880 € |
| 2 | **¿Se descarga a cada equipo la memoria validada del proyecto?** Hoy el agente no recibe lo que validó otra persona (P-17) | **Sí, solo lo validado y acotado.** A cambio, hay texto de otras personas en cada equipo que pueda leer el proyecto, hasta que sincronice otra vez | Incluida: unas 28,8 h, 3 h IA |
| 3 | **¿Sin herramientas MCP nuevas?** La spec preveía dos, pero la regla del contrato no admite ninguna (P-03) | **Sí: rutas de la API y CLI**, y que Kairos cuente solo cuándo un agente abre una memoria (P-18). Añadirlas obligaría a cambiar esa regla y gastaría contexto en cada sesión | Sin efecto en el coste |
| 4 | **¿Contradicciones solo si la medición lo avala?** (P-24) | **Sí.** Medir cuesta 43,2 h y 10,2 h IA. Si no llega a las metas de CA-12, publicar solo el detector por hechos o parar | Parar ahorra unas 224 h, 25 h IA y 11.220 € |

Lo demás (P-19 a P-23, P-25 a P-27) lo resuelve el plan con la recomendación de la spec. P-25 añade un criterio, CA-28, que exige que un texto borrado no deje rastro en el uso ni en la cola. Está incluido en el presupuesto.

---

## Requerimientos recibidos

| ID | Característica | Repositorio | Origen en la spec | ¿Claro? |
|----|---------------|---|-------------------|---------|
| C-01 | `context` con presupuesto en tokens, cupos e índice | Kairos | L4: CA-15, CA-16, CA-17 | Sí, con P-23 |
| C-02 | Señales y contadores de uso, con su borrado | Kairos | L1: CA-01, CA-03, CA-23, CA-24, CA-28 propuesto | Ambiguo: qué cuenta como uso (P-18) |
| C-03 | Banco de utilidad con simulador de agente | Kairos | L5: CA-19, CA-20 | Sí; metas por medir |
| C-04 | Contexto del arranque: índice, coste, equipo y `/clear` | `kairos-mem` | L4: CA-16, CA-17 | Ambiguo: la spec lo situaba en el servidor (P-17) |
| C-05 | Medir lo inyectado, citado y abierto, y subirlo | `kairos-mem` | L1: CA-07 (contadores), CA-20, CA-23 | Ambiguo: cuánto se cita de verdad |
| C-06 | Papelera: recuperar lo retirado | Kairos | K-18 de la auditoría | Pendiente de la decisión 1 |
| C-07 | Diagnóstico con títulos y enlaces | Kairos | K-25 de la auditoría | Pendiente de la decisión 1 |
| C-08 | Cola de revisión, archivado y avisos por falta de uso | Kairos | L2 y L6: CA-09, CA-10, vista «Revisión» | Sí, con P-22 |
| C-09 | `memory review` y aceptar que una memoria vuelva | `kairos-mem` | CA-14 (parte), K-18 | Sí |
| C-10 | Refuerzo y frescura en el ranking | Kairos | CA-02, CA-04, CA-05, CA-08 | CA-04 (c), con P-19 |
| C-11 | Orden local por uso y candidatas ordenadas | `kairos-mem` | CA-06, CA-07 | Sí; CA-06 no tiene hoy quien lo use |
| C-12 | Contexto por mensaje, opcional y apagado | `kairos-mem` | CA-18 | Sí, con P-26 |
| C-13 | Detectores, avisos, resolución y Mapa | Kairos | L3: CA-11, CA-13, CA-14, CA-27 | Sí, con P-07 |
| C-14 | Banco de contradicciones | Kairos | CA-12 | Metas sin medir |
| C-15 | Detección y resolución en local | `kairos-mem` | D-12, CA-14 | Sí |
| C-16 | Comparación con claude-mem y tablas de paridad | Kairos | CA-21, CA-22 | Ambiguo: si claude-mem es reproducible (P-06) |

CA-25 (compatibilidad) y CA-26 (operación) son transversales: su coste está dentro de cada característica.

---

## Datos necesarios para una evaluación completa

- [x] **Requerimientos** completos
- [ ] **Requerimientos sin ambigüedades**: faltan las cuatro decisiones de arriba
- [x] **Alcance** acotado
- [x] **Criterios de aceptación** (CA-01 a CA-27; CA-28, propuesto)
- [x] **Restricciones**: migraciones aditivas, contrato que solo crece, nada contra la base desplegada, documentación en los dos idiomas
- [x] **Dependencias externas**: identity-oauth, publicada
- [x] **Contexto técnico**: contrastado con Kairos 0.10.0 y `kairos-mem` 1.9.0
- [ ] **Tarifa y precio de tokens**: sin `rates.json`; valores por defecto

---

## Supuestos económicos (ajustables)

**Coste = (horas × tarifa) + coste de tokens de IA.** Importes en **EUR**.

| Parámetro | Valor | Nota |
|-----------|-------|------|
| Tarifa de desarrollo | 50 €/h | Valor por defecto |
| Modelo IA asumido | Claude Opus 5.6, implementa y revisa | Decisión vigente del usuario |
| Precio input y output | ⚠️ verificar | Sin tarifa verificada; `rates-verify` la actualiza |
| Tipo de cambio | 1 USD = 0,92 € | Valor por defecto |
| Margen de contingencia | 20 % | Sobre horas base, revisión incluida |
| Supervisión humana | 25 % de las horas IA | Valor por defecto |
| Ratio tokens→hora IA | 300.000 tok/h | **No calibrado**: `CALIBRATION.md` tiene cuatro filas y ninguna mide el ratio |
| Tokens por hora humana base | 30.800 | El mismo de access-control e identity-oauth, para poder comparar |
| Reparto entrada/salida | 92 % / 8 % | Ídem |

**Método.** Horas por componentes sobre el código real: tablas, rutas, pantallas y consultas que cambian, con pruebas y documentación bilingüe. Es un punto medio sin colchón.

**Qué se ha tomado del histórico:**

- **La revisión es una partida propia** (las cuatro filas lo piden): 1,0 veces la implementación en lo que ven los clientes, los permisos o el borrado; 0,75 en ranking y detección local; 0,5 en bancos, documentación y pantallas de solo lectura. Suma 424 h base, el 87 % de la implementación; en access-control fue el 83 %.
- **Las mediciones van aparte** (reliable-operations: unas 4 h IA cada una): 22 h IA base en cuatro entregas.
- **Ninguna meta numérica se da por buena antes de medir** (misma fila).
- **La revisión del conjunto de cada entrega** cuesta 3 h IA base.
- **No se rebajan las horas IA** aunque las cuatro iniciativas acabaran entre un 27 % y un 73 % por debajo: son cotas inferiores, con horas sin registrar. Si se repitiera el −27 % de la última, serían unas 113 h.

---

## Evaluación por característica

Horas con margen. Coste sin tokens, cuyo precio está por verificar.

### Entrega 1 — Contexto útil y medido

#### C-01 — `context` con presupuesto (Kairos)

- **Descripción**: `max_tokens` opcional, cupos de recientes, validadas y relevantes, e índice con el coste de abrir cada memoria. Sin el parámetro nuevo, la respuesta no cambia.
- **Complejidad**: Media · **Esfuerzo**: 81,6 h · confianza Media
- **Previsión IA**: 2,31 M in / 0,20 M out · 8,4 h IA · **Coste**: **4.080 €**
- **Áreas**: `retrieval.py`, `models.py`, los dos MCP, `contract_growth.json`, página «Contexto» del portal
- **Riesgos**: cambiar sin querer el texto de hoy. Lo evita una prueba de igualdad.
- **Incógnitas**: error real del estimador `caracteres / 4` en español.

#### C-02 — Señales y contadores de uso (Kairos)

- **Descripción**: versión 22 del esquema con contadores por memoria y recibos de envío, ruta por lotes, cuenta de lecturas completas, borrado definitivo, limpieza y métricas. No cambia ningún resultado: solo cuenta.
- **Complejidad**: Alta · **Esfuerzo**: 100,8 h · confianza Media
- **Previsión IA**: 2,85 M in / 0,25 M out · 10,4 h IA · **Coste**: **5.040 €**
- **Áreas**: esquema, módulo nuevo de uso, `erasure.py`, `erasure_schema.py`, `admin.py`, `observability.py`, OpenAPI
- **Riesgos**: escribir al leer frena la búsqueda; hay que acumular en memoria y volcar, como la cuota diaria. Una señal tardía no puede resucitar lo borrado.
- **Incógnitas**: si abrir una ficha en el portal cuenta como uso.

#### C-03 — Banco de utilidad (Kairos)

- **Descripción**: simulador de agente determinista que mide tokens inyectados, tasa de uso y tokens por memoria útil.
- **Complejidad**: Media · **Esfuerzo**: 43,2 h · confianza Media
- **Previsión IA**: 1,22 M in / 0,11 M out · 4,4 h IA · **Coste**: **2.160 €**
- **Áreas**: `tests/retrieval_eval/`, CI
- **Riesgos**: que el simulador premie lo que él mismo espera. Se contrasta con citas reales de C-05.

#### C-04 — Contexto del arranque (`kairos-mem`)

- **Descripción**: cada línea lleva fecha, estado, id y coste de abrirla; se añaden las memorias validadas del proyecto, también las de otras personas; y se inyecta tras `/clear` y compactar.
- **Complejidad**: Media-Alta · **Esfuerzo**: 96,0 h · confianza Media
- **Previsión IA**: 2,72 M in / 0,24 M out · 9,9 h IA · **Coste**: **4.800 €**
- **Áreas**: `lib/memory/context.mjs`, `lib/journal/context.mjs`, `lib/memory/sync.mjs`, almacén
- **Dependencias**: decisión 2
- **Riesgos**: más contexto no es mejor contexto. El tope de 4.000 caracteres no sube.
- **Incógnitas**: cuántas memorias validadas tiene un proyecto real.

#### C-05 — Medir lo que sirve (`kairos-mem`)

- **Descripción**: contadores locales de lo inyectado, citado y abierto, subida por lotes, `forget` que también los borra, y tasa de uso en `doctor`.
- **Complejidad**: Media · **Esfuerzo**: 76,8 h · confianza Media-Baja
- **Previsión IA**: 2,18 M in / 0,19 M out · 7,9 h IA · **Coste**: **3.840 €**
- **Áreas**: hook `Stop`, almacén, sincronización, `doctor`
- **Dependencias**: la subida necesita C-02
- **Riesgos**: que casi nunca se cite. Por eso la primera tarea es medirlo en sesiones reales (3 h IA, en el cierre).

### Entrega 2 — Papelera y revisión

#### C-06 — Papelera (Kairos, K-18)

- **Descripción**: ver lo retirado y recuperarlo con sus versiones. Nunca lo borrado de forma definitiva.
- **Complejidad**: Media-Alta · **Esfuerzo**: 57,6 h · confianza Media
- **Previsión IA**: 1,63 M in / 0,14 M out · 5,9 h IA · **Coste**: **2.880 €**
- **Áreas**: `store_ingest.py`, ruta nueva, portal, auditoría
- **Riesgos**: lo extraído de una memoria se retira con ella y hoy no queda anotado por qué. Hay que registrarlo desde esta versión; para lo anterior, volver a extraer.

#### C-07 — Diagnóstico con títulos (Kairos, K-25)

- **Descripción**: título y enlace a la ficha en vez de identificadores, con los datos técnicos plegados.
- **Complejidad**: Baja · **Esfuerzo**: 25,2 h · confianza Alta
- **Previsión IA**: 0,71 M in / 0,06 M out · 2,6 h IA · **Coste**: **1.260 €**
- **Áreas**: `diagnostics-panel.ts`, `sessions-panel.ts`
- **Riesgos**: no enseñar títulos a quien no puede leer el proyecto.

#### C-08 — Cola de revisión y archivado (Kairos)

- **Descripción**: vista «Revisión» con propuestas que se aceptan, posponen o rechazan; estado archivado reversible; aviso «sin uso, ¿revisar?» para lo validado.
- **Complejidad**: Alta · **Esfuerzo**: 134,4 h · confianza Media-Baja
- **Previsión IA**: 3,81 M in / 0,33 M out · 13,8 h IA · **Coste**: **6.720 €**
- **Áreas**: versión 23 del esquema, 27 líneas de consulta en 11 módulos, tarea periódica nueva, borrado, portal
- **Dependencias**: C-02
- **Riesgos**: olvidar un filtro deja lo archivado a la vista. Prueba que recorra todas las lecturas.
- **Incógnitas**: ninguna propuesta de archivo aparecerá hasta 180 días después de empezar a medir.

#### C-09 — Revisar desde la terminal (`kairos-mem`)

- **Descripción**: `memory review` lista y resuelve la cola; una memoria recuperada en Kairos vuelve también al equipo.
- **Complejidad**: Media · **Esfuerzo**: 52,8 h · confianza Media
- **Previsión IA**: 1,50 M in / 0,13 M out · 5,4 h IA · **Coste**: **2.640 €**
- **Áreas**: `curation.mjs`, `sync.mjs`, CLI
- **Riesgos**: el estado «borrada en el servidor» deja de ser definitivo.

### Entrega 3 — Lo útil sube

#### C-10 — Refuerzo y frescura (Kairos)

- **Descripción**: puntuación con decaimiento y un bono pequeño que reordena la respuesta. Apagado hasta que el banco lo avale. La ficha enseña la puntuación y su porqué.
- **Complejidad**: Media-Alta · **Esfuerzo**: 75,6 h · confianza Media
- **Previsión IA**: 2,14 M in / 0,19 M out · 7,8 h IA · **Coste**: **3.780 €**
- **Áreas**: `retrieval.py`, `config.py`, `dataset-v2-usage`, ficha
- **Dependencias**: C-02, C-03 y unas semanas de uso real
- **Riesgos**: que lo popular tape lo nuevo (R-02). La meta de +10 puntos de MRR es una propuesta sin medir.

#### C-11 — Orden local por uso (`kairos-mem`)

- **Descripción**: la búsqueda local, el contexto y las candidatas a lección usan los mismos contadores.
- **Complejidad**: Baja-Media · **Esfuerzo**: 32,4 h · confianza Media
- **Previsión IA**: 0,92 M in / 0,08 M out · 3,3 h IA · **Coste**: **1.620 €**
- **Áreas**: `search.mjs`, `context.mjs`, `curation.mjs`
- **Dependencias**: C-05
- **Riesgos**: CA-06 no se notará hasta que custom-agents pida las candidatas.

#### C-12 — Contexto por mensaje (`kairos-mem`)

- **Descripción**: hook opcional y apagado que añade lo relevante para el mensaje, solo con memoria local.
- **Complejidad**: Media · **Esfuerzo**: 33,6 h · confianza Media
- **Previsión IA**: 0,95 M in / 0,08 M out · 3,5 h IA · **Coste**: **1.680 €**
- **Áreas**: hook `UserPromptSubmit` de los cuatro clientes
- **Riesgos**: espera en cada mensaje (de 40 a 80 ms según `kairos-mem`) y ruido si acierta poco. Es lo primero que se puede quitar.

### Entrega 4 — Contradicciones

#### C-13 — Detectores, avisos y resolución (Kairos)

- **Descripción**: detector por hechos y por similitud, LLM opcional que solo descarta, avisos en `context` y en la ficha, tres salidas y arista en el Mapa.
- **Complejidad**: Muy alta · **Esfuerzo**: 168,0 h · confianza Baja
- **Previsión IA**: 4,76 M in / 0,41 M out · 17,3 h IA · **Coste**: **8.400 €**
- **Áreas**: `worker.py`, `store_vectors.py`, `store_graph.py`, `retrieval.py`, portal, borrado
- **Dependencias**: C-08, C-14 y decisión 4
- **Riesgos**: avisos falsos que hagan ignorar la cola. Con LLM, el worker de un solo carril retrasa la indexación (K-19).

#### C-14 — Banco de contradicciones (Kairos)

- **Descripción**: pares en español e inglés, congelados, con casos que no deben disparar.
- **Complejidad**: Media · **Esfuerzo**: 28,8 h · confianza Media
- **Previsión IA**: 0,82 M in / 0,07 M out · 3,0 h IA · **Coste**: **1.440 €**
- **Áreas**: `tests/retrieval_eval/`
- **Riesgos**: el proveedor simulado no representa a los modelos reales. Se mide también con E5 Small y con el del despliegue avanzado.

#### C-15 — Detección local (`kairos-mem`)

- **Descripción**: detector por hechos sin servidor, aviso en el contexto y resolución en `memory review`.
- **Complejidad**: Media · **Esfuerzo**: 42,0 h · confianza Media-Baja
- **Previsión IA**: 1,19 M in / 0,10 M out · 4,3 h IA · **Coste**: **2.100 €**
- **Dependencias**: C-09, C-13
- **Riesgos**: poca utilidad con un solo predicado de valor único.

### Entrega 5 — Comparación con claude-mem

#### C-16 — Informe y tablas de paridad (Kairos)

- **Descripción**: mismo corpus y mismas preguntas en los dos, con `kairos-mem` con y sin su resumen con IA; más Memsearch y LoCoMo para la búsqueda (P-09). Tablas de paridad en `docs/`, en los dos idiomas.
- **Complejidad**: Media · **Esfuerzo**: 43,2 h más 21,6 h de medición y cierre · confianza Baja
- **Previsión IA**: 1,22 M in / 0,11 M out · 4,4 h IA · **Coste**: **2.160 €**
- **Dependencias**: entrega 1; mejor después de la 3
- **Riesgos**: claude-mem gasta modelo propio y puede no ser reproducible. Y puede salir que somos peores en algo: ese es su valor.

---

## Comparativa

Las filas de cierre no son características, pero cuestan.

| # | Característica | Repositorio | Complejidad | Horas | Coste € | Tokens | Prioridad | Confianza |
|---|---------------|---|-------------|-------|---------|--------|-----------|-----------|
| C-01 | `context` con presupuesto | Kairos | Media | 81,6 h | 4.080 € | 2,51 M | Alta | Media |
| C-02 | Señales de uso | Kairos | Alta | 100,8 h | 5.040 € | 3,10 M | Alta | Media |
| C-03 | Banco de utilidad | Kairos | Media | 43,2 h | 2.160 € | 1,33 M | Alta | Media |
| C-04 | Contexto del arranque | `kairos-mem` | Media-Alta | 96,0 h | 4.800 € | 2,96 M | Alta | Media |
| C-05 | Medir lo que sirve | `kairos-mem` | Media | 76,8 h | 3.840 € | 2,37 M | Alta | Media-Baja |
| C-06 | Papelera | Kairos | Media-Alta | 57,6 h | 2.880 € | 1,77 M | Alta | Media |
| C-07 | Diagnóstico con títulos | Kairos | Baja | 25,2 h | 1.260 € | 0,78 M | Media | Alta |
| C-08 | Cola y archivado | Kairos | Alta | 134,4 h | 6.720 € | 4,14 M | Media | Media-Baja |
| C-09 | Revisar desde la terminal | `kairos-mem` | Media | 52,8 h | 2.640 € | 1,63 M | Media | Media |
| C-10 | Refuerzo y frescura | Kairos | Media-Alta | 75,6 h | 3.780 € | 2,33 M | Media | Media |
| C-11 | Orden local por uso | `kairos-mem` | Baja-Media | 32,4 h | 1.620 € | 1,00 M | Media | Media |
| C-12 | Contexto por mensaje | `kairos-mem` | Media | 33,6 h | 1.680 € | 1,03 M | Baja | Media |
| C-13 | Contradicciones | Kairos | Muy alta | 168,0 h | 8.400 € | 5,17 M | Media | Baja |
| C-14 | Banco de contradicciones | Kairos | Media | 28,8 h | 1.440 € | 0,89 M | Media | Media |
| C-15 | Detección local | `kairos-mem` | Media | 42,0 h | 2.100 € | 1,29 M | Baja | Media-Baja |
| C-16 | Comparación y paridad | Kairos | Media | 43,2 h | 2.160 € | 1,33 M | Media | Baja |
| | Mediciones | los dos | — | 52,8 h | 2.640 € | 7,92 M | — | Baja |
| | Revisión del conjunto y cierre | los dos | — | 64,8 h | 3.240 € | 4,86 M | — | Media |
| | **Total** | | | **1.209,6 h** | **60.480 €** | **46,4 M** | | |

---

## Presupuesto total

| Concepto | Cálculo | Importe |
|----------|---------|---------|
| Implementación (base) | 486 h × 50 €/h | 24.300 € |
| Revisión (base) | 424 h × 50 €/h | 21.200 € |
| Mediciones y cierres (base) | 98 h × 50 €/h | 4.900 € |
| Margen de contingencia | +20 % sobre 50.400 € | 10.080 € |
| Tokens IA (input) | 42,7 M × precio | ⚠️ verificar |
| Tokens IA (output) | 3,7 M × precio | ⚠️ verificar |
| **Total estimado (con margen)** | | **60.480 € + tokens** |

El coste de proceso va aparte: poner la spec al día, esta evaluación y el plan son unas 2 h IA, por lo que costaron en identity-oauth.

---

## Productividad IA (humano vs. IA)

| KPI | Valor |
|-----|-------|
| Horas humanas estimadas | 1.209,6 h |
| Horas IA (ejecución) | 154,7 h |
| Supervisión humana | 38,7 h |
| **Horas totales (IA + supervisión)** | **193,4 h** |
| Horas ahorradas | 1.016,2 h |
| **Ahorro** | **84 %** |
| **Multiplicador de productividad** | **×6,3** |
| FTE equivalentes | 6,4 |

**Referencia de calendario.** Con varias sesiones en paralelo, identity-oauth tenía 266,7 h IA nominales y cerró 102 de sus 109 tareas en unos 9 días. A ese ritmo, la entrega 1 son unos 2 días y el total, entre 5 y 6, sin contar la espera de decisiones ni el tiempo de uso real que necesita la entrega 3. Es una sola referencia: confianza baja.

---

## Recomendación

- **Veredicto**: **go con condiciones**. Planificar las entregas 1 a 3 en cuanto se tomen las decisiones 1 a 3. La 4, condicionada a su medición. La 5, después de la 3.
- **Quick wins**: C-04 (se nota en cada sesión y no espera a Kairos), C-07 y C-06.
- **Costosas o a valorar**: C-13 (la más cara y la menos segura), C-12 y C-15 (las primeras que se pueden quitar).
- **Orden sugerido**: 1 → 2 → 3 → 4 → 5. La 1 empieza a contar el uso; la 2 trae la cola que necesita la 4; y entre la 1 y la 3 se junta uso real para calibrar.
- **Fuera de alcance recomendado**: K-24, herramientas MCP nuevas, hook por cada herramienta, embeddings locales y subir el tope de 4.000 caracteres.

**¿Igual o mejor que claude-mem?** Ya vamos por delante en curación, permisos y Mapa. La entrega 1 cierra lo que se nota a diario: lo del equipo, el índice con coste y el contexto tras `/clear`. Las entregas 2 a 4 añaden lo que claude-mem no tenía en el código revisado el 17-12: caducidad con decisión humana, refuerzo por uso real y contradicciones. Hasta la entrega 5 no hay cifras que lo demuestren.

---

## Riesgos transversales

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|-------------|---------|------------|
| Casi nunca se cita una memoria y la señal queda vacía | Alta | Alto: sin ella, el refuerzo no aporta | Medirlo al principio de la entrega 1. `opened` y la validación no dependen de la cita. Si aun así no hay señal, no se planifica C-10 |
| Un texto borrado deja rastro en contadores, cola o copia local | Media | Alto: rompe lo prometido en la 0.10.0 | CA-28 propuesto, pasos de borrado en la misma entrega que cada tabla y copia local que se rehace al sincronizar |
| Cadena de arreglos en la revisión | Alta | Medio | Revisión presupuestada aparte; cada arreglo se revisa como código nuevo; se cierra sin hallazgos críticos |
| Los dos repositorios se desfasan | Media | Medio | Kairos publica primero; `kairos-mem` funciona con uno anterior |
| Lo popular tapa lo nuevo | Media | Medio | Bono con techo, solo dentro de la respuesta, y cupo de recientes |
| Más avisos y pantallas de las que una persona atiende | Media | Medio: vuelve el «mucho dato y poca utilidad» | Una sola vista «Revisión», tope de propuestas y ningún aviso sin acción |
| Estimación sin ratio medido | Alta | Medio | Registrar tokens y horas por tarea desde la primera; revisar el presupuesto al cerrar la entrega 1 |

---

## Siguiente paso

Con las cuatro decisiones, el agente **`planner`** crea `improvement-plan.md` y `tasks.md` en esta carpeta. Recomendación: planificar al detalle solo las entregas 1 y 2, y las demás después de ver la señal real. Hereda estas horas por característica.

---

## Changelog

- 2026-12-26: primera versión, contrastada con Kairos 0.10.0 y `kairos-mem` 1.9.0.

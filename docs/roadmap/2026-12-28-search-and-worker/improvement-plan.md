---
generacion:
  inicio: 2026-12-28T11:00:00Z
  fin: 2026-12-28T11:30:00Z
  fuente: estimado        # sin medida de tokens en esta sesión
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: 300000     # default no calibrado
---

# Buscar mejor en el portal y tener antes lo nuevo

> Encontrar en el portal lo que se busca, y que una memoria recién guardada no espere a las extracciones. Es el alcance propuesto para Kairos 0.13.0.

| | |
|---|---|
| **Fecha** | 2026-12-28 |
| **Estado** | en-progreso |
| **Tipo** | Mejora |
| **Prioridad** | Media |
| **Solicitante** | Daycry |
| **Responsable** | Daycry; implementa y revisa Opus 5.6 |
| **Origen** | K-24 y K-19 de la [auditoría de la 0.9.0](../2026-12-25-production-ready/analysis.md) |
| **Diseño** | [`design.md`](design.md), que manda sobre este plan |
| **Tareas** | [`tasks.md`](tasks.md) |

## Qué pasa hoy

Comprobado en el código de `main` (`e4746c2f`). `mp/` es `server/memory_platform/`.

| Hoy | Dónde |
|---|---|
| El portal pide 20 resultados y no hay forma de ver más. El servidor admite hasta 100 | `web/src/memory-portal.ts:494`, `mp/models.py:634` |
| No se puede buscar por fechas, y un resultado no dice de cuándo es | `mp/models.py:626` y `:646` |
| El texto de cada resultado son los primeros 500 caracteres, contengan o no lo buscado | `mp/store_documents.py:169` y `:242` |
| Con más de 20 proyectos y ninguno elegido, «Buscar», «Preparar contexto» y el Mapa dan error | `web/src/memory-portal.ts:448` y `:498` |
| El worker hace un trabajo cada vez. Una extracción puede ocuparlo hasta 190 segundos, y lo que llega detrás no se encuentra por significado hasta que acaba | `mp/worker.py`, `run` y `run_once`; `MEMORY_PROVIDER_TIMEOUT` |

Lo que ya ayuda: la cola reparte sin repetir entre varios trabajadores, y existe un índice por proyecto y fecha (`memory_items_occurred`). **En principio no hay migración.** Solo la habría si T-01 mide que coger trabajos por carril necesita un índice.

## Qué se decide aquí

| # | Decisión | Por qué |
|---|---|---|
| D-01 | «Ver más» pide 100 y añade debajo los que faltan. La primera petición sigue siendo de 20 | Pedir 100 desde el principio cambiaría el orden de los primeros: entran más candidatos y se activa más la búsqueda por parecido |
| D-02 | El texto que coincide se pide con `highlight: true` | Añadirlo siempre gastaría tokens de los agentes, que no lo necesitan |
| D-03 | El servidor devuelve el texto en trozos y el portal pinta las marcas | Ningún texto de una memoria se convierte en HTML |
| D-04 | Los dos carriles van en el mismo proceso, no en otro contenedor | No gasta más memoria base ni cambia la instalación |
| D-05 | La lista de más de 20 proyectos vale para las tres páginas que hoy fallan | Es el mismo error en las tres |

## Decisiones que necesita el usuario

**Contestadas el 2026-12-28:** las dos, como se recomienda.

| # | Pregunta | Recomendación | Alternativa |
|---|---|---|---|
| 1 | Los documentos no guardan fecha. ¿Qué pasa con ellos al filtrar por fechas? | **No salen, y la página lo avisa.** Sin migración | Guardar la fecha desde ahora: obliga a una migración, y los ya guardados seguirían sin ella |
| 2 | ¿Dos carriles desde el principio, o apagados hasta que alguien los active? | **Encendidos**, con `MEMORY_WORKER_LANES=1` para volver a uno. En el paquete rápido, los embeddings tienen su propio servicio y no compiten con la extracción | Apagados: nadie nota la mejora sin configurarla. En el despliegue avanzado, un mismo Ollama puede atender las dos cosas e ir más lento |

## Estimación

| Fase | Horas humanas | Horas IA | Tokens (in / out) | Coste |
|---|---|---|---|---|
| Fase 1 — Búsqueda: servidor | 40,8 | 4,2 | 1,16 M / 0,10 M | 2.040 € |
| Fase 2 — Búsqueda: portal | 26,4 | 2,7 | 0,75 M / 0,06 M | 1.320 € |
| Fase 3 — Worker con dos carriles | 57,6 | 5,9 | 1,63 M / 0,14 M | 2.880 € |
| Fase 4 — Cierre | 14,4 | 3,6 | 0,99 M / 0,09 M | 720 € |
| **Total** | **139,2** | **16,4** | **4,53 M / 0,39 M** | **6.960 €** + tokens (⚠️ verificar precio) |

**Supuestos.** Margen del 20 % incluido. 50 €/h. Supervisión del 25 % de las horas IA (4,1 h). 300.000 tokens por hora IA, sin calibrar. El worker usa la cifra de K-19 en la [evaluación de memory-learning](../2026-12-17-memory-learning/evaluation.md) (57,6 h y 5,9 h IA). La búsqueda no estaba estimada: se calcula aquí, tarea a tarea.

**Referencia de calendario.** La entrega 2 de memory-learning tenía 31,3 h IA nominales y se publicó en unos dos días. A ese ritmo, este plan es de alrededor de un día, sin contar la espera de decisiones. Es una sola referencia: confianza baja.

## Orden y trabajo en paralelo

T-01 va primero. Después, la búsqueda (T-02 a T-05) y el worker (T-06 y T-07) no comparten ficheros de código y pueden ir a la vez. Los dos regeneran o citan guías comunes, así que se juntan antes de T-08. T-02 y T-03 tocan `mp/retrieval.py`: van en orden.

| PR | Contiene | Se puede publicar sola |
|---|---|---|
| 1 | T-01, diseño y medidas | No cambia el producto |
| 2 | T-02 y T-03 | Sí: solo añade opciones |
| 3 | T-04 y T-05 | Sí, con la 2 |
| 4 | T-06 y T-07 | Sí |
| 5 | T-08 | Es la publicación |

## Riesgos

| Riesgo | Prob. | Impacto | Qué se hace |
|---|---|---|---|
| El filtro de fechas se olvida en una de las rutas de búsqueda | Media | Alto: saldrían resultados fuera del plazo | Una prueba por ruta, como se hizo con lo archivado en T-11 de memory-learning |
| Con un plazo estrecho, el índice vectorial se deja resultados | Media | Medio | Se compara con la búsqueda exacta. La comprobación de respuestas cortas ya existe (`rank_ann`) |
| Marcar textos muy largos hace lenta la búsqueda | Media | Medio | Solo se marcan los resultados finales, con un tope de texto por resultado, y se mide |
| Un carril colgado queda tapado por el otro | Media | Alto: la cola se para sin aviso | El latido guarda el plazo del más atrasado, y hay una prueba con cada carril parado |
| Extracción e indexación de la misma memoria se bloquean entre sí | Baja | Alto | Prueba que termina las dos a la vez, muchas veces, en PostgreSQL |
| Con un solo Ollama, las dos cosas a la vez van más lentas | Media | Medio | `MEMORY_WORKER_LANES=1` y una nota en la guía de ajuste |
| La latencia no se puede certificar con el equipo cargado | Alta | Medio | Comparación por llamadas gemelas, y se declara si no sale limpia |

## Valores medidos

Los rellenan T-01 y T-08.

| Medida | Antes | Después |
|---|---|---|
| Tiempo hasta indexar una memoria nueva, con 0, 1 y 4 extracciones de 3 s delante (simuladas; crece en línea recta con lo que dura cada una) | 0,7 s · 3,0 s · 12,7 s | 0,9 s · 1,0 s · 1,0 s. Con 10 extracciones de 60 s y el proceso real, 3,2 s |
| Coger un trabajo con 10.000 extracciones en cola, en la base de datos | 3,5 ms, sin índice nuevo | La misma consulta: entre 3,4 ms con el equipo libre y 33 ms de p95 con el equipo saturado |
| `search` con 20 resultados y el paquete completo, sin y con `highlight` (134 pares, equipo cargado) | mediana 707 ms · p95 1.269 ms | mediana 742 ms (+5 %) · p95 1.200 ms. Unos 31 ms más por búsqueda |
| Lo mismo solo con la capa de texto, sin la semántica (25 pares, equipo cargado) | mediana 158 ms | mediana 184 ms (+17 %) |
| Mediana de `search` con 100 resultados de 2 KB, sin y con `highlight` | 196 ms | 343 ms |
| Memoria máxima del worker con los dos carriles ocupados | — | 84 MB el proceso, de 1 GB de límite |

## Qué queda fuera

- **Fechas para los agentes por MCP.** El contrato de las herramientas no gana argumentos. Se puede añadir después si se usa en el portal.
- **Páginas más allá de 100 resultados.** Con tantos, sirve más concretar la búsqueda.
- **Varias extracciones a la vez.** Sigue habiendo una: el proveedor suele ser el límite.
- **Un documento muy largo** seguirá reteniendo a los demás embeddings, hasta unos 1.030 segundos con los valores por defecto. Es otro problema y no lo empeora este plan.
- **Portal en inglés (K-26)** y las entregas 3 a 5 de memory-learning.

## Reglas para quien lo implemente

- El progreso se marca en [`tasks.md`](tasks.md), que es el único registro.
- Cada tarea se prueba en una base aislada. Nunca contra la desplegada.
- Las migraciones, si las hay, solo añaden. `docs/contracts/kairos-mcp.json` conserva su contrato.
- El contrato se regenera con `scripts/export-contracts.py`; no se edita a mano.
- Revisa otro Opus 5.6 que no haya escrito ese código. Se cierra sin ningún Critical; lo demás se corrige o se declara.
- Quien añade pruebas sube `KAIROS_MIN_TESTS`. Toda tarea del portal pone al día `e2e_portal.py`.

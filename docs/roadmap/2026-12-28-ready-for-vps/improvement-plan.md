---
generacion:
  inicio: 2026-12-28T20:20:00Z
  fin: 2026-12-28T21:00:00Z
  fuente: estimado        # sin medida de tokens en esta sesión
  tokens_reales: null
  eur: null
  horas_ia: null
  duracion: null
  ratio_usado: 300000     # default no calibrado
---

# Kairos listo para el VPS: crecer con límite, buscar a la vez y restaurar con una orden

> Cuatro mejoras para un Kairos que corre siempre en un servidor y al que se conectan varias máquinas. Es el alcance propuesto para Kairos 0.14.0.

| | |
|---|---|
| **Fecha** | 2026-12-28 |
| **Estado** | completado |
| **Tipo** | Mejora |
| **Prioridad** | Media |
| **Solicitante** | Daycry |
| **Responsable** | Daycry; implementa y revisa Opus 5.6 |
| **Origen** | K-20, K-21, K-23 y K-27 de la [auditoría de la 0.9.0](../2026-12-25-production-ready/analysis.md) |
| **Diseño** | [`design.md`](design.md), que manda sobre este plan |
| **Tareas** | [`tasks.md`](tasks.md) |

**Aprobado el 2026-12-28.** Las dos preguntas que tenía [ya están decididas](#las-dos-preguntas-del-plan); el usuario dio el visto bueno para programarlo el mismo día. Una revisión independiente lo contrastó con el código antes de empezar: encontró 4 fallos graves del plan, ya corregidos aquí.

## Qué pasa hoy

Leído en el código de `main` (`45c0e3bb`, la 0.13.0). `mp/` es `server/memory_platform/`. Las medidas las hace T-01 y están en [«Valores medidos»](#valores-medidos).

| Hoy | Dónde |
|---|---|
| Los vectores (los datos con los que se busca por significado) de versiones anteriores, de lo retirado y de lo sustituido se quedan para siempre. Los fragmentos de versiones viejas sí se borran, pero solo al reindexar esa misma memoria | `mp/store_jobs.py:281-285` |
| La limpieza borra trabajos fallidos, nunca los terminados | `mp/admin.py:273` |
| La limpieza solo se ejecuta si alguien la pide. En el paquete rápido funciona, pero ninguna guía lo dice | `mp/admin.py:297`, `docs/operations-tuning.es.md:132` |
| La API calcula de uno en uno el vector de cada búsqueda, y no recuerda ninguno | `mp/providers.py:117` |
| En el paquete rápido, API y worker comparten un servicio que también va de uno en uno: indexar un documento hace esperar a quien busca | `packaging/standalone/inference.py:16` y `:68` |
| Reintentar 50 trabajos desde Inicio son 50 peticiones | `web/src/home-panel.ts:194-199` |
| En el despliegue avanzado, poner una copia en servicio son ocho pasos a mano | `docs/operations-backup.es.md:223` |

## Qué cambia respecto a la auditoría

La auditoría leyó la 0.9.0. Al mirar el código de hoy, cuatro propuestas cambian:

1. **Borrar trabajos terminados liberaría poco, y no se hará.** Las capturas citan los trabajos de sus memorias, y no se borran salvo que alguien lo pida. Quedan los de versiones viejas de documentos, que no cita nadie: 80 de 480 en la medida de T-01. Lo que pesa son los vectores.
2. **Subir el número de búsquedas a la vez no ayuda en el paquete rápido.** La cola solo se movería al servicio de embeddings. Ahí sirve más no repetir cálculos y que quien busca no espere a la indexación.
3. **Reutilizar la conexión sí compensa.** Parecía que no, porque los servicios están en la misma máquina. Medido en T-01 con el equipo cargado: 147 ms con una conexión nueva y 69 ms con una abierta.
4. **El paquete rápido ya restaura con una orden** desde la 0.10.0. Falta el despliegue avanzado.

## Qué se decide aquí

| # | Decisión | Por qué |
|---|---|---|
| D-01 | Solo se borran solos los vectores | Se vuelven a calcular desde el texto. Ningún texto ni registro se borra sin que alguien lo pida |
| D-02 | Lo archivado conserva sus vectores | Se puede buscar pidiéndolo, y desarchivar tiene que ser inmediato |
| D-03 | Los vectores de otro modelo se quedan mientras la memoria siga vigente | Sirven para volver al modelo anterior |
| D-04 | Lo recordado de una búsqueda es de cada cuenta y vive en memoria | Compartirlo dejaría averiguar por el tiempo qué busca otra persona |
| D-05 | El reintento en bloque es una petición nueva, y la de uno en uno se queda | Diagnóstico la usa, y el contrato no se rompe |
| D-06 | La restauración entra en una base nueva junto a la actual | Es lo que hace la guía manual: si algo va mal, la anterior sigue intacta |
| D-07 | Restaurar no devuelve accesos ni textos que alguien retiró después de la copia | Una copia antigua no puede reabrir una clave revocada. La guía de hoy solo avisa de las sesiones |

## Las dos preguntas del plan

**Decididas el 2026-12-28.** El usuario pidió que se tomara la mejor opción en cada una. Puede cambiarlas antes de que empiece la tarea que depende de ellas.

| # | Pregunta | Decisión | Por qué, y qué se descarta |
|---|---|---|---|
| 1 | ¿La limpieza de vectores se hace sola cada día? (T-03) | **Sí: los de lo que ya no está vigente, calculados hace más de 7 días.** `MEMORY_PRUNE_VECTORS_DAYS=0` la apaga | La base no guarda cuándo algo dejó de estar vigente, así que el plazo cuenta desde que se calculó el vector: lo retirado hoy puede perder el suyo hoy. No es un problema, porque todo lo que vuelve lo pide otra vez. Con una orden manual, en el paquete rápido casi nadie la ejecutaría. Lo que vuelva de la papelera después se encuentra por texto en el acto, y por significado en cuanto se reindexa |
| 2 | Las copias externas van cifradas. ¿Puede la orden de restaurar usar la clave privada en el servidor? (T-08 y T-09) | **Solo si se le da la ruta en ese momento; por defecto, no.** La lee en un contenedor sin red y no guarda ninguna copia | Permite recuperar un VPS perdido con una orden, si se guardaron aparte el `.env` y los secretos. Quien no quiera llevar la clave al servidor descifra antes en otro equipo, como hoy: la orden admite las dos formas |

## Estimación

| Fase | Horas humanas | Horas IA | Tokens (in / out) | Coste |
|---|---|---|---|---|
| Fase 1 — Límite al crecimiento | 67,2 | 6,9 | 1,90 M / 0,17 M | 3.360 € |
| Fase 2 — Búsquedas simultáneas | 38,4 | 3,9 | 1,08 M / 0,09 M | 1.920 € |
| Fase 3 — Reintento en bloque | 21,6 | 2,2 | 0,61 M / 0,05 M | 1.080 € |
| Fase 4 — Restaurar con una orden (despliegue avanzado) | 100,8 | 10,3 | 2,84 M / 0,25 M | 5.040 € |
| Fase 5 — Cierre | 14,4 | 3,6 | 0,99 M / 0,09 M | 720 € |
| **Total** | **242,4** | **26,9** | **7,42 M / 0,65 M** | **12.120 €** + tokens (⚠️ verificar precio) |

**Supuestos.** Margen del 20 % incluido. 50 €/h. Supervisión del 25 % de las horas IA (6,7 h). 300.000 tokens por hora IA, sin calibrar. La auditoría daba 20 horas de IA a ojo para las cuatro; aquí se calcula tarea a tarea, con el diseño y la publicación aparte.

**Referencia de calendario.** [search-and-worker](../2026-12-28-search-and-worker/improvement-plan.md) tenía 16,4 h IA nominales y se planificó, programó y publicó en el mismo día. A ese ritmo, este plan es de uno a dos días, sin contar la espera de decisiones. Es una sola referencia: confianza baja.

**Si hay que recortar**, cada fase se puede publicar sola. La restauración (fase 4) es la más cara y la que más vale en un VPS. La fase 3 es la más barata.

## Orden y trabajo en paralelo

T-01 va primero, con su diseño revisado antes de programar. Después hay cuatro ramas: limpieza (T-02, T-03), búsquedas (T-04, T-05), reintento (T-06, T-07) y restauración (T-08, T-09). Dentro de cada una se va en orden. La limpieza y las búsquedas tocan `mp/config.py`, `mp/observability.py`, `docker-compose.yml`, `packaging/standalone/stack.py` y las guías de configuración y de ajuste: la segunda se pone al día con la primera antes de integrarse. Todas suben `KAIROS_MIN_TESTS` y marcan `tasks.md`.

| PR | Contiene | Se puede publicar sola |
|---|---|---|
| 1 | T-01, diseño y medidas | No cambia el producto |
| 2 | T-02 y T-03 | Sí |
| 3 | T-04 y T-05 | Sí |
| 4 | T-06 y T-07 | Sí |
| 5 | T-08 y T-09 | Sí |
| 6 | T-10 | Es la publicación |

## Riesgos

| Riesgo | Prob. | Impacto | Qué se hace |
|---|---|---|---|
| La limpieza borra el vector de algo vigente | Baja | Alto: deja de encontrarse por significado | Se bloquea la memoria y se repite la condición antes de borrar. Una prueba por estado, y otra con el worker reindexando a la vez |
| Algo vuelve a estar vigente por un camino que nadie reindexa | Media | Alto: no se encuentra por significado y nadie lo avisa | T-01 lista los caminos y T-02 prueba cada uno |
| Un borrado grande frena la base de datos o la búsqueda | Media | Medio | Lotes pequeños y con pausa. Se mide la búsqueda durante la primera limpieza |
| Las búsquedas frenan la indexación | Baja | Medio | Cada una tiene su turno. Medido: de 22 a 18 lotes por minuto con búsquedas continuas |
| Una restauración a medias deja Kairos sin base de datos | Baja | Muy alto | Los dos cambios de nombre van juntos, la base anterior no se borra nunca, y se prueba un corte en cada paso |
| Restaurar o volver atrás trae textos borrados para siempre, o reabre accesos retirados | Alta si no se hace nada | Muy alto: privacidad y seguridad | Se vuelven a aplicar antes de arrancar. Si la base actual no se puede leer, no arranca sin confirmación |
| La clave privada queda expuesta en el servidor | Baja | Muy alto | No se usa salvo que se dé su ruta. Contenedor sin red, y ninguna copia. La guía recomienda quitarla del servidor al acabar |
| El equipo cargado no deja medir bien | Alta | Medio | Se alternan llamadas de antes y de después, una a una, y se declara si no sale limpio |

## Valores medidos

Los rellenan T-01 y T-10.

| Medida | Antes | Después |
|---|---|---|
| Espacio de los vectores de 5.000 memorias con 3 versiones: dos de cada tres sobran | 120 MB, unos 8 KB cada uno | La limpieza borra los que sobran, 10.000 al día como mucho. PostgreSQL reutiliza el sitio, pero no encoge el fichero |
| Búsqueda por significado en esa base (40 búsquedas) | mediana 329 ms · p95 411 ms | Tras borrar a mano los que sobran: mediana 262 ms · p95 358 ms, con la misma respuesta en 39 de 40 |
| Acierto de la búsqueda con el índice frente a la exacta (3.000 memorias con 3 versiones) | 99,88 % | 100 % |
| Borrar 10.000 vectores y compactar después el índice | — | 0,4 s y 56 s: por eso la limpieza diaria lleva un tope |
| Trabajos terminados que se pueden borrar | 80 de 480, los de versiones viejas de documentos | No se borran: no compensa |
| Espera por el vector con 1, 4 y 8 búsquedas a la vez, sin indexación (medianas) | 126 · 283 · 551 ms | 64 · 245 · 419 ms |
| Lo mismo, con un documento largo indexándose | 2,8 · 7,5 · 12,2 s | 0,1 · 0,3 · 0,8 s |
| Memoria máxima del servicio de embeddings, con todo a la vez | 665 MB | 671 MB |
| Vector de una búsqueda, con conexión nueva y con una abierta (medianas de 40, equipo cargado) | 147 ms y 69 ms: la 0.13.0 abre una nueva cada vez | 65 ms: la conexión queda abierta |
| Peticiones para reintentar 50 trabajos | 51: una para leerlos y 50 para reintentarlos (leído, no medido) | 1 |
| Tiempo de la restauración completa, con el servicio parado (base muy pequeña, equipo al 100 %) | A mano, sin medir | Dos ensayos: 342 s y 424 s en total, con 154 s y 198 s de servicio parado. En el segundo corrían a la vez otros ensayos |

## Qué queda fuera

- **Borrar capturas.** Se puede desde antes con `MEMORY_RETENTION_EVENTS_DAYS`, y cambia respuestas que se ven. Sigue siendo decisión de cada instalación.
- **Encoger los ficheros de la base.** El sitio liberado se reutiliza, pero devolverlo al disco obliga a parar o a bloquear tablas.
- **Varias API a la vez (N-03)** y el sondeo único de la actividad (K-28).
- **Cambiar la versión recomendada de `kairos-mem`** a la rama 1.14, que deja de admitir OpenCode 1. T-10 la prueba; recomendarla lo decide el usuario.
- **Portal en inglés (K-26)** y las entregas 3 a 5 de memory-learning.
- **Desplegar en el VPS.** Este plan prepara el producto; la instalación es otro trabajo.

## Reglas para quien lo implemente

- El progreso se marca en [`tasks.md`](tasks.md), que es el único registro.
- Cada tarea se prueba en una base aislada. Nunca contra la desplegada.
- Las migraciones, si las hay, solo añaden: no se borran tablas, columnas ni volúmenes. `docs/contracts/kairos-mcp.json` conserva su contrato.
- El contrato se regenera con `scripts/export-contracts.py`; no se edita a mano.
- Revisa otro Opus 5.6 que no haya escrito ese código. Se cierra sin ningún Critical; lo demás se corrige o se declara.
- Quien añade pruebas sube `KAIROS_MIN_TESTS`. Toda tarea del portal pone al día `e2e_portal.py`.
- Repositorio público: ni claves, ni direcciones, ni datos de una instalación real en pruebas, guías o evidencias.

# Kairos para producción: auditoría de la 0.9.0 y plan

Fecha: 2026-12-25. **Origen:** petición del usuario del 2026-12-22: una auditoría para mejorar el sistema, optimizarlo y añadir lo que resulte útil, hasta dejarlo listo para producción. El trabajo se sigue en [`tasks.md`](tasks.md). Solo lectura del código de la 0.9.0. No se ha tocado ninguna instalación, base de datos ni contenedor.

## Cómo leerla

- **Evidencia:** fichero y línea del código 0.9.0. `mp/` abrevia `server/memory_platform/`.
- **Esfuerzo:** horas de IA, estimadas a ojo por tamaño del cambio, con pruebas y documentación en los dos idiomas. Sirven para comparar puntos, no como presupuesto.
- **Afecta a:** KM = kairos-mem, CA = custom-agents.
- **Grado de prueba:** casi todo sale de leer el código. **No hay ninguna medida de tiempos** en esta auditoría: donde la ganancia depende de los datos, se dice «medir».

## Lo esencial

1. El servidor está bien protegido ante caídas, límites y despliegues. Lo que falta para producción es **enterarse de los fallos** y **poder borrar de verdad**.
2. En rendimiento, lo que más pesa y menos cuesta es la actividad en vivo: cada página del portal vuelve a recibir la historia entera del proyecto.
3. En el portal faltan sobre todo acciones completas: copiar el contexto, crear una memoria sin inventar datos, recuperar lo retirado.
4. En CI, las pruebas de navegador no se ejecutan nunca y las imágenes se publican antes de su prueba de integración.

## Grupo 1. Hacer ya en la siguiente versión

Por orden de prioridad. Total aproximado: 56 h.

| Id | Área | Problema o mejora | Evidencia | Valor | Horas | Riesgo | Afecta a |
|---|---|---|---|---|---|---|---|
| K-01 | Producción, privacidad | **No hay forma de borrar de verdad un texto.** «Retirar» solo lo marca. `item_versions` y `events` guardan todas las versiones, y no hay ruta ni orden para borrar una memoria, una versión o un proyecto de personas. Los únicos borrados son los de la sonda y el proyecto de integración. Propuesta: orden de administrador que quite el texto de una versión, una memoria o un proyecto, con ensayo previo y auditoría | `mp/probe.py:733-739`, `mp/store_access.py:121-133` (únicos `DELETE` de memorias); `mp/admin.py:398-477` (lista de órdenes); `web/src/memory-card.ts:221` («Su historial se conserva») | Muy alto | 10 | Alto: es irreversible. Ver nota 1 | KM: no debe volver a subir lo borrado |
| K-02 | Rendimiento | **La actividad en vivo reenvía toda la historia del proyecto en cada carga de página.** Sin cursor empieza por el primer evento y encadena páginas de 50 sin pausa; el portal descarta lo antiguo. Propuesta: parámetro aditivo «desde ahora» | `mp/app.py:938`, `mp/activity.py:60-64`, `mp/store_documents.py:315-337`, `web/src/memory-api.ts:342`, `web/src/memory-portal.ts:52` (cursores solo en memoria) | Muy alto | 2 | Bajo | No |
| K-03 | Producción | **Kairos no avisa a nadie de un fallo.** La guía lo dice. Propuesta: aviso por webhook, configurado solo en el servidor, para cola atascada, copia fallida, sonda fallida y base caída. En Diagnóstico › Salud, mostrar también la última copia y la última sonda: hoy solo enseña la cola y la generación de texto | `docs/operations-monitoring.md:5`; `web/src/diagnostics-panel.ts` (`mountHealth`); las métricas ya existen en `mp/observability.py:257-265` | Muy alto | 8 | Medio: salida de red nueva | No |
| K-04 | Producción | **El paquete rápido no tiene copias programadas.** Hay que pararlo y copiar seis volúmenes a mano. Propuesta: una orden única que pare, copie, compruebe y arranque, y su inversa | `docs/operations-backup.md:342` y siguientes; `packaging/standalone/README.md:357` | Muy alto | 8 | Medio | No |
| K-05 | Rendimiento | **Sigue habiendo consultas proyecto por proyecto en la búsqueda**, aunque el CHANGELOG dice que ya no. `require_each` se aplicó a memorias, hechos y Mapa, no a permisos previos, documentos ni vectores | `mp/retrieval.py:109-112` (una transacción por proyecto), `mp/store_documents.py:211-212`, `mp/store_vectors.py:319-320, 360-361, 398-399`; `CHANGELOG.es.md:60` | Alto con muchos proyectos | 2 | Bajo | Beneficia a KM y CA |
| K-06 | CI | **Las imágenes se publican antes de la prueba de integración.** `kairos-it` depende de `publish`. El Compose con digests solo sale si pasa, pero las etiquetas ya están en el registro. Propuesta: probar las imágenes cargadas del ZIP y publicar después | `.github/workflows/publish-images.yml:85-86, 173` | Alto | 3 | Medio: es el camino de publicación | No |
| K-07 | CI | **Las pruebas de navegador del portal no corren en CI.** Existen (2.325 líneas), pero ningún workflow las llama. Propuesta: trabajo nocturno y a demanda, no en cada push. Antes, dar al arnés su propio límite de `/v1/auth/me` y más espera tras entrar | `mp/tests/e2e_portal.py`; `.github/workflows/ci.yml` (trabajos `server`, `retrieval-eval`, `mcp`, `web`, `contracts`) | Alto | 5 | Bajo | No |
| K-08 | Portal | **«Nueva memoria» obliga a inventar una sesión.** «Sesión de origen» es obligatoria y sale vacía; «Elemento que corrige» pide un identificador. Propuesta: rellenar la sesión con un valor del portal, llevar los campos técnicos a «Avanzado» y elegir la memoria corregida con un buscador | `web/src/memory-portal.ts:553, 569`; el modelo del servidor no pone longitud mínima a la sesión (`mp/models.py:496`) | Alto | 3 | Bajo | No |
| K-09 | Portal | **«Contexto» no se puede copiar con un botón**, y para eso existe. Además, la categoría se escribe a mano aunque el portal ya conoce la lista | `web/src/memory-portal.ts:442, 410, 169` | Alto | 1 | Bajo | No |
| K-10 | Portal | **«Desde tu última visita» no lo es:** son 24 h o 7 días fijos. Propuesta: guardar la última visita y ofrecerla como primera opción | `web/src/home-panel.ts:20, 89` | Medio | 2 | Bajo | No |
| K-11 | Portal | **Tras un límite, la página no reintenta sola.** Solo reactiva el botón al vencer `Retry-After`, también al arrancar. Propuesta: un reintento automático con cuenta atrás | `web/src/memory-portal.ts:92-103, 116` | Medio | 1 | Bajo | No |
| K-12 | Portal | **La quinta pestaña se queda sin actividad en vivo** (tope de 4 flujos por credencial). Propuesta: soltar el flujo con la pestaña oculta y retomarlo con el cursor. Hoy solo el Mapa escucha `visibilitychange` | `web/src/memory-map.ts:145`; `docs/configuration.md:261` | Medio | 2 | Bajo | No |
| K-13 | Búsqueda | **Con `match_mode=any`, una consulta de solo signos o emoji se convierte en consulta vacía, y la consulta vacía admite todas las filas.** Comprobado: `lexical_query('🎉','any')` da `''`. El efecto en SQL está leído, no ejecutado. Con `all`, el valor por defecto, no pasa. Propuesta: sin palabras, sin resultados léxicos | `mp/store_common.py:26-31`; `mp/store_documents.py:158-168, 209-218` | Medio | 1 | Bajo | La 1.8.0 de KM no usa `match_mode`; otros clientes MCP pueden usarlo |
| K-14 | Rendimiento | **`GET /v1/projects` recorre toda la memoria** para contar y sacar categorías, sin índice de categoría. El portal lo pide al arrancar y cuando se para la actividad. Además corta en 100 proyectos sin decirlo. Propuesta: lista ligera aparte, recuentos bajo demanda y aviso de recorte | `mp/store_auth.py:314-331`; `web/src/memory-portal.ts:350` (`refreshIdentity`) | Alto con mucha memoria (medir) | 4 | Bajo si es aditivo | No |
| K-15 | Observabilidad | **No hay métrica de latencia ni de códigos HTTP de la API.** Solo una línea de log por petición. Sin ella no se puede avisar de «la API va lenta» | `mp/observability.py:224-265` (lista completa); `mp/app.py:351` | Medio | 2 | Bajo: cuidar el número de etiquetas | No |
| K-16 | CI | **La suite corre dos veces por push si hay un PR abierto.** `pull_request` y `push` tienen referencias distintas, y la concurrencia va por referencia | `.github/workflows/ci.yml:5-10, 26-28` | Medio | 0,5 | Bajo: revisar los checks obligatorios | No |
| K-17 | CI | **Sin aviso de dependencias vulnerables.** No hay Dependabot, auditoría de paquetes ni escaneo de imágenes. Empezar por un informe semanal que no bloquee | `.github/` (solo contiene los dos workflows) | Medio | 2 | Bajo | No |

**Nota 1 (K-01), decisiones previas:** hay que conservar el identificador del evento sin su texto; si se borra la fila, un cliente que reintente volvería a subirlo. También hay que borrar vectores, fragmentos y respuestas de corpus derivadas, y la guía debe decir que las copias antiguas lo conservan. Es compatible con la regla de migraciones aditivas: no borra tablas ni columnas.

## Grupo 2. Siguiente iniciativa

| Id | Área | Mejora | Evidencia | Valor | Horas | Riesgo | Afecta a |
|---|---|---|---|---|---|---|---|
| K-18 | Función nueva | **Papelera: recuperar lo retirado.** Hoy retirar es definitivo para quien usa el portal: el servidor rechaza cualquier versión nueva de una memoria retirada | `mp/store_ingest.py:248` | Alto | 6 | Medio: qué pasa con las memorias derivadas | KM: debe aceptar que una memoria vuelva |
| K-19 | Rendimiento | **El worker hace un trabajo cada vez.** Una extracción larga retiene los embeddings, y las memorias nuevas tardan en encontrarse por significado. Propuesta: un carril para embeddings y otro para extracción | `mp/worker.py:421-428` | Alto si hay extracción activa | 6 | Medio: plazos y renovaciones | KM y CA ven antes lo nuevo |
| K-20 | Rendimiento | **Las búsquedas simultáneas hacen cola** en un único hueco de embeddings, sin caché, y cada petición abre una conexión HTTP. Propuesta: conexión reutilizada, caché corta en memoria y tamaño del hueco ajustable. Medir antes con `kairos_embedding_wait_seconds` | `mp/providers.py:42, 117`; `mp/observability.py:233` | Medio | 4 | Bajo | Beneficia a KM y CA |
| K-21 | Producción | **Crecimiento sin límite.** La retención no cubre trabajos terminados con éxito, recibos ni vectores de memorias retiradas o de versiones viejas, que siguen ocupando el índice. Propuesta: podar primero los vectores no vigentes, que se pueden regenerar | `mp/admin.py:280-299`; `mp/store_jobs.py:248-252` (solo borra fragmentos al reindexar la misma memoria) | Medio, crece con el tiempo | 5 | Medio | No |
| K-23 | Producción | **Restauración con una orden.** Poner una copia en servicio son ocho pasos a mano, justo cuando hay más prisa | `docs/operations-backup.md:223` y siguientes; `scripts/rehearse-restore.py` ya cubre el ensayo | Alto | 8 | Alto: toca la base activa | No |
| K-24 | Portal | **Búsqueda más útil:** más de 20 resultados, filtro por fechas, texto resaltado y, con más de 20 proyectos, acotar en vez de dar error | `web/src/memory-portal.ts:424-426`; `web/src/list-panel.ts` (mismo tope) | Alto | 6 | Bajo | No |
| K-25 | Portal | **Diagnóstico habla de identificadores.** Las tarjetas enseñan «Evento…», «Entrega…» y «Operación…» sin el título de la memoria. Propuesta: título y enlace a la ficha, con los datos técnicos plegados | `web/src/diagnostics-panel.ts` (`jobCard`, `eventCard`), `web/src/sessions-panel.ts` (`deliveryCard`) | Alto: responde a «mucho dato y poca utilidad» | 5 | Bajo | No |
| K-26 | Portal | **Portal en inglés.** Solo está en castellano, y la documentación es bilingüe con el inglés por defecto | `web/index.html:2`; textos fijos en `web/src/*.ts` | Medio; alto si se busca público | 16 | Medio: muchos textos y pruebas | No |
| K-27 | Rendimiento | **Reintento en bloque.** Inicio envía hasta 50 peticiones, una por trabajo, y gasta el límite de quien pulsa | `web/src/home-panel.ts:188-193` | Medio | 3 | Bajo | No |
| K-28 | Rendimiento | **Un solo sondeo por proyecto para la actividad.** Hoy cada flujo abre una transacción cada 2 s, con hasta 50 flujos | `mp/activity.py:38, 61-64`; `docs/configuration.md:263` | Medio; hacer K-02 y K-12 antes | 5 | Medio: hay que mantener la revisión de permisos | No |
| K-29 | Portal | **Token CSRF estable por sesión.** Se renueva en cada `/v1/auth/me`; dos pestañas se lo invalidan y el portal reintenta una vez | `mp/auth.py:147-155`; `web/src/memory-api.ts:142` | Bajo | 2 | Medio: seguridad de sesión | No |
| K-30 | CI | **Pruebas de tiempo en un trabajo aparte.** Miden CPU con topes fijos y fallan con la máquina cargada | `mp/tests/test_privacy_cost.py:266, 284, 370` | Medio | 3 | Bajo | No |
| K-31 | Producción | **Imágenes para arm64, inventario de componentes y firma de procedencia** | `.github/workflows/publish-images.yml:41, 47, 69` | Medio | 6 | Medio: duplica el tiempo de construcción | No |
| K-32 | Limpieza | Cinco capturas sin uso (`acceso`, `actividad`, `corpus`, `manual-publicado`, `operaciones`) y el historial del mínimo de pruebas, repetido en comentarios enormes | `docs/assets/screenshots/`; `.github/workflows/ci.yml:16`; `scripts/tests/test_ci_workflow.py:355` | Bajo | 1 | Bajo | No |

### Ya planificado: no se propone aquí

- memory-learning (`docs/roadmap/2026-12-17-memory-learning/spec.md`): refuerzo por uso, envejecimiento y archivo, contradicciones, presupuesto de tokens en `context`, `memory_feedback` y vista «Revisión». La repetición de extractos en la respuesta de `context` debe resolverse allí.
- team-workspace (`docs/roadmap/2026-12-17-team-workspace/spec.md`) (borrador): Mapa como cerebro de equipo, resúmenes y relevos, vista «Ahora», estado de sincronización por máquina, consumo de generación, exportar e importar, conectores.

K-18 y K-25 encajan bien como primera parte de cualquiera de las dos.

## Grupo 3. No hacer, y por qué

| Id | Idea | Motivo |
|---|---|---|
| N-01 | Recortar la lista de herramientas MCP por defecto | Son 34 herramientas y 37.221 caracteres de nombre, descripción y esquema de entrada. El perfil `agent` ya lo resuelve con 8 (`mcp/kairos_mcp/tool_profiles.py`). Cambiar la lista por defecto rompería el contrato. Conviene que los clientes pidan el perfil: en el paquete de KM 1.8.0 no aparece la cabecera `X-Kairos-Tool-Profile` (falta saber si la necesita) |
| N-02 | Quitar el texto duplicado de las respuestas MCP | El resultado lleva texto y contenido estructurado (`mcp/kairos_mcp/translate.py:162-174`) por compatibilidad entre clientes. Es una decisión tomada (DC-09) |
| N-03 | Varios procesos de API | Límites, métricas y flujos viven en un proceso (`mp/app.py`, `main`). Habría que rehacerlos sin que haya una medida que lo pida |
| N-04 | Optimizar `capture_policy` | Cuenta trabajos en cada consulta (`mp/store_auth.py:391-395`), pero filtra por proyecto y estado, y hay índice (`mp/schema.sql:425`). Sin una medida mala, no compensa |
| N-05 | Índice para `CHILD_DATES` | Ya acota por proyecto y fecha con `memory_events_activity` (`mp/schema.sql:61`). El caso malo exige muchos eventos posteriores y memorias derivadas borradas |
| N-06 | Forzar planes de consulta en la búsqueda | Las condiciones opcionales podrían dar un mal plan genérico, pero es solo una hipótesis. Medir primero |
| N-07 | Rehacer el portal con un framework | Los problemas son de tareas incompletas, no de tecnología |
| N-08 | Bloquear los PR con las pruebas de navegador | Son lentas y sensibles a la carga. Mejor cada noche (K-07) hasta que sean estables |

## Notas previas ya resueltas en 0.7.0-0.9.0

- Perfil `agent` del MCP, código estable en los rechazos y sus ejemplos (`docs/contracts/fixtures/mcp-refusals.json`).
- `capabilities` con una consulta por proyecto: ahora carga los permisos de una vez (`mp/store_auth.py:167-188`). `/v1/auth/me` ya no crece así.
- Variables documentadas que no llegaban a los contenedores, y aviso de `docker-compose.override.yml`.
- Captura al crear un proyecto y campos ignorados en `POST /v1/projects`.
- Mapa: ayuda en castellano, líneas más visibles y «Atrás».
- Red del portal en los ensayos: ahora se fija (`scripts/deploy-memory.py:569-577`). No he comprobado las demás redes del ensayo.

## Qué no se ha mirado

- **Nada se ha ejecutado contra un servidor:** ni tiempos, ni planes de consulta, ni restauraciones, ni el portal en un navegador.
- **Pruebas:** lancé `test_privacy_cost` y `test_worker_heartbeat`; no acabaron en 110 s y las corté. No es un fallo, pero tampoco un resultado.
- **Accesibilidad:** solo el CSS de foco y movimiento reducido, que está bien cubierto. Sin lector de pantalla, contraste ni teclado.
- **Sin leer o solo por encima:** `mp/limits.py`, `mp/backup.py`, `mp/offsite.py`, `mp/privacy.py`, OAuth e identidad, corpus, el asistente de instalación, `scripts/deploy-memory.py` y los paneles de miembros, accesos, cuenta y corpus.
- **Sin comprobar de las notas previas:** el mensaje de `reconfigure` tras un corte en los pasos 14-15.

[English](integration.md) · **Español**

# Integración de custom-agents con Kairos

Esta página es el contrato para quien conecta un agente o un plugin con el servidor de Kairos. Está escrita para custom-agents, pero sirve a cualquier cliente MCP.

| Quieres | Usa |
|---|---|
| Memoria automática en Claude Code, Codex u OpenCode | [`kairos-mem`](https://github.com/daycry/kairos-mem), el plugin recomendado para los agentes. Desde Kairos 0.7.0 también sincroniza su memoria con el servidor, tras `kairos-mem login`. Con un servidor anterior solo guarda memoria en tu disco |
| Conectar un agente con el servidor mediante una clave | [Estos pasos](install.es.md#conectar-con-una-clave), con los ejemplos de [esta página](#lista-corta-de-herramientas-para-agentes) |
| Escribir tu propia integración | El contrato de esta página |

La búsqueda y la escritura funcionan aunque el servidor no tenga modelo de lenguaje. La [clave del agente](identity.es.md) y la [clave de un proveedor de IA](configuration.es.md) cumplen funciones distintas.

## Una única conexión

Configura un solo servidor MCP llamado `kairos`: la dirección de tu portal seguida de `/mcp/`, y un [inicio de sesión o una clave](install.es.md). El agente no necesita conocer los componentes internos, acceder a carpetas remotas ni ejecutar indexaciones.

Crea claves separadas por integración y limita sus permisos. Para consultar y publicar documentos validados en un proyecto, elige **Lectura y escritura**. Ese nivel incluye también `write`: `publish` y `validate` ya no se dan sin él. La [guía de identidad](identity.es.md) muestra cómo emitir, rotar y retirar la clave. La política de captura es una condición adicional: tener `write` no permite saltarse una captura desactivada.

Comprueba la conexión con `projects` y `capture_policy`. Una clave sin `write` puede consultar la política y recibe `capture_allowed: false`.

El contrato exportado está en [kairos-mcp.json](contracts/kairos-mcp.json), y `tools/list` lo devuelve en el servidor desplegado. Usa esa lista como fuente de los argumentos en lugar de mantener una copia: un servidor anterior puede ofrecer menos herramientas.

## Herramientas disponibles

El servidor publica 34 herramientas. Las 12 básicas:

| Herramienta | Función | Validación del resultado |
|---|---|---|
| `projects` | Descubrir solo proyectos autorizados, políticas y contadores | Comprobar que el proyecto esperado está permitido |
| `search` | Recuperar por proyecto, texto y capas | Revisar parcialidad, versión y procedencia |
| `details` | Ampliar referencias después de revalidar el acceso | Conservar fuente y avisos de truncado o sustitución |
| `context` | Preparar contexto acotado con fuentes | No tratarlo como conocimiento exhaustivo |
| `timeline` | Recuperar cronología por ventana o referencia | Respetar límites y permisos |
| `remember` | Registrar un evento autorizado | Guardar el recibo y consultar su estado |
| `capture_policy` | Comprobar permisos y consentimiento vigentes | `capture_allowed: false` impide admitir o enviar captura nueva |
| `event_status` | Consultar el recibo y los trabajos del evento | `complete` y los trabajos, no solo la aceptación |
| `publish_document` | Publicar una fuente aprobada | Comprobar identidad, hash y estado documental |
| `document_status` | Consultar versión, hash, retirada y trabajos | Comparar con el envío local esperado |
| `document_manifest` | Paginar el inventario documental | Consumir todas las páginas necesarias |
| `revoke_document` | Registrar la retirada con la versión siguiente | Consultar el estado y que ya no se recupera |

Las otras 22, para trabajo, observaciones, corpus y equipo:

| Herramienta | Uso y límites |
|---|---|
| `work_state_write` | Añadir cambios a una lista privada del actor y proyecto. Requiere lectura, escritura y captura habilitada |
| `work_state_read` | Recuperar las listas, revisiones y tareas. Las cerradas se excluyen salvo `includeClosed` |
| `get_observations` | Ampliar IDs de observaciones vigentes con título, etiquetas y procedencia |
| `observation_search` | Buscar observaciones por texto, dentro de un proyecto explícito |
| `observation_context` | Obtener evidencia textual acotada; no es una respuesta generada |
| `observation_generation_status` | Consultar un trabajo autorizado por su ID |
| `observation_add` | Crear una observación con el contrato Event, UUID estables y versión 1 |
| `observation_record_event` | Añadir una revisión, corrección, evento de sesión o retirada con el mismo contrato |
| `get_tool_uses` | Recuperar resúmenes técnicos actuales con filtros y cursor; nunca salidas ni argumentos privados |
| `important_workflow` | Explicar la recuperación progresiva y la captura autorizada |
| `build_corpus` | Guardar una selección privada de hasta 500 observaciones vigentes |
| `prime_corpus` | Fijar su generación para consultas de evidencia |
| `query_corpus` | Recuperar fragmentos léxicos con referencias. Requiere lectura y escritura porque guarda el historial de consultas |
| `rebuild_corpus` | Actualizar la selección; rechaza perder más de la mitad sin `force` explícito |
| `reprime_corpus` | Fijar la generación vigente y comenzar un historial de consultas nuevo |
| `list_corpora` | Enumerar las selecciones privadas con versión, hash y sesión fijada |
| `corpus_answer` / `corpus_answer_status` | Solicitar una respuesta generada con citas, o conciliar el resultado con su mismo `request_id` |
| `team_work_write` / `team_work_read` | Editar y leer listas compartidas con el proyecto; versión esperada y recibo estable |
| `team_search` / `team_brief` | Buscar y resumir trabajo compartido con atribución |

Las 22 herramientas de trabajo, observaciones, corpus y equipo responden con un bloque de texto. En todas menos `important_workflow`, que devuelve instrucciones, ese texto es JSON: `structuredContent` lo repite en `result` y publica junto a él los campos del objeto, salvo que el objeto ya tenga su propio `result`. Si el texto y el objeto juntos superan el presupuesto de la herramienta, llega solo `result` con `structured_omitted: true`: analiza el JSON de `result`. Si el propio texto supera el límite, se recorta y termina con un marcador.

**Opciones de `search` y `context`:**

| Campo | Por defecto | Efecto |
|---|---|---|
| `match_mode` (en MCP, solo `context`) | `all` | `all` exige todas las palabras; `any`, alguna. Con `any`, una consulta sin palabras (solo signos, emoji o espacios) no encuentra nada por texto; solo la consulta vacía lista |
| `exclude_categories` (en MCP, solo `context`) | vacío | Categorías que no quieres recuperar, por ejemplo `agent-activity` (el ruido técnico de la captura automática) |
| `semantic` | `true` | `false` no llama al proveedor de embeddings |
| `semantic_budget_ms` | sin valor | Milisegundos que puede tardar la capa semántica, de 1 a 600000. Nunca amplía `MEMORY_EMBED_QUERY_TIMEOUT` |
| `max_tokens` (solo `context`) | sin valor | Tokens que puede ocupar la respuesta entera, un entero de 800 a 8000. Cambia la forma de la respuesta: mira [contexto con presupuesto de tokens](#contexto-con-presupuesto-de-tokens) |
| `include_archived` (solo `/v1`) | `false` | `true` trae también las memorias [archivadas](#archivar-lo-que-nadie-usa), cada una con `archived: true`. Las herramientas MCP no lo tienen |
| `occurred_from`, `occurred_to` (solo `POST /v1/search`) | sin valor | Solo las memorias con fecha (`occurred_at`) entre esos dos momentos, los dos incluidos. Llevan zona horaria, o es un 422. Los documentos no tienen fecha: no se consultan, y `backends.documental` dice `off` con el motivo `no_dates` |
| `highlight` (solo `POST /v1/search`) | `false` | `true` añade a cada resultado su fecha y [el trozo que coincide](#el-trozo-que-coincide) |
| `abstain` (solo `search`) | el del servidor | Pide o descarta la [abstención](#orden-confianza-y-abstención) |

**Las herramientas MCP ignoran, sin dar error, una opción que no tienen.** Para las que la tabla deja fuera de `search` en MCP, usa `/v1`. Una petición admite de 1 a 20 proyectos en `project_ids`.

`semantic_budget_ms` se valida por su tipo JSON: `true`, `"1100"`, `1.5` y también `500.0` son un error (422 en REST). Envía `500`, sin punto decimal ni notación científica. Al agotarse, la respuesta conserva los aciertos léxicos y trae `degraded` con `reason: timeout`. El servidor cancela su petición al proveedor; Ollama puede terminar el cálculo que ya empezó.

#### Contexto con presupuesto de tokens

Sin `max_tokens`, `context` responde como siempre. Con él recibes un índice de lo que merece la pena abrir, y la respuesta entera cabe. Recomendamos 1000:

```json
{"project_ids": ["mi-proyecto"], "q": "orden de los bloqueos", "max_tokens": 1000}
```

Cada memoria es una línea de `context`, con su referencia, su título (hasta 100 caracteres), su fecha, su estado y lo que cuesta, más o menos, su contenido:

```
[episodic:mi-proyecto:6f1d…:3] Orden de bloqueos del borrado · 2026-12-20 · validated · ~120 tokens
[documental:mi-proyecto:9b2c…:2] Guía de despliegue · documento · ~900 tokens
```

Un documento pone `documento` y no lleva fecha ni estado. Un hecho de la capa `temporal` pone `hecho`. Abre los que necesites con `details`.

| Grupo | Qué trae | Cupo |
|---|---|---|
| `recent` | Las 20 memorias más nuevas de cada proyecto, buscadas entre las 2.000 últimas (con más de cinco proyectos, 10.000 repartidas entre ellos) | 20 % |
| `validated` | Las 20 validadas más nuevas de cada proyecto, por antiguas que sean | 30 % |
| `relevant` | Los resultados de la búsqueda, hasta `limit` | 50 % |

- **Todo grupo con algo que decir tiene al menos una línea**, salvo que lo suyo ya salga en otro grupo o que `max_chars` sea demasiado pequeño. Lo que un grupo no usa pasa a los otros, y lo que sobra al final se llena con extractos de hasta 300 caracteres, en una línea sangrada bajo la memoria. Las líneas van en el orden de la tabla y una memoria sale una sola vez.
- **Los filtros valen en los tres grupos:** permisos, `categories`, `tags` y `exclude_categories`. Las capturas técnicas (`agent-activity`) quedan fuera salvo que las pidas en `categories`. `categories` y `tags` solo existen en `/v1`, no en la herramienta MCP. Sin la capa `episodic` en `layers` no hay `recent` ni `validated`.
- **`budget`** da `max_tokens`, `estimated_tokens`, `chars_per_token` y `split`, con los `items` y `tokens` de cada grupo. `items` va vacío, `backends` solo da el `status` y el `reason` de cada capa, y `truncated: true` dice que algo de los tres grupos no cupo. No avisa de lo que los grupos no llegaron a traer: más de 20 memorias por proyecto, las recientes de fuera de su ventana o los resultados por encima de `limit`.
- **La estimación** son los caracteres de la respuesta entre `chars_per_token`, hoy 2. No es la cuenta de un modelo: medidas contra el recuento real de uno, líneas como estas gastan entre 1,85 caracteres por token (español) y 1,97 (inglés), así que de media la cifra real es un 8 % y un 2 % mayor; la prosa gasta menos tokens de los estimados. Las referencias propias de Kairos están sin medir. Mide el texto de la herramienta MCP, la forma más larga; `/v1` envía lo mismo sin sangría. El MCP repite la respuesta en `structuredContent`, que no se cuenta: usa una de las dos.
- **`max_chars` sigue limitando `context`** si lo bajas. Su valor por defecto, 16.000 caracteres, basta para cualquier `max_tokens`.
- **Con una versión anterior por medio.** Un servidor 0.10.0 rechaza `max_tokens` con 422 `invalid_request`. Un kairos-mcp anterior lo ignora y da la respuesta de siempre: si no hay `budget`, nadie lo aplicó.

**Captura automática propia.** Antes de guardar un evento automático, llama a `capture_policy(project_id)` y respeta el techo local y el remoto. Después de una entrega incierta, `event_status(event_id, project_id)` requiere lectura y escritura actuales y puede confirmar `{found: false, event_id, project_id}`. Solo esa ausencia confirmada permite repetir el evento exacto; un error MCP no es ausencia. La forma `event_status(event_id)` conserva su contrato.

El cliente añade `capture: {mode, hook_event, fingerprint}` al evento automático. `fingerprint` es el SHA-256 del JSON canónico de `{project, runtime, session, event, payload}`: claves ordenadas recursivamente, UTF-8, sin espacios y con los campos realmente enviados del payload. El servidor comprueba esa identidad antes de aplicar valores por defecto y privacidad, y devuelve `capture_hash` en el recibo. No fabriques este campo para notas manuales. Una captura nueva `full` exige que la política actual la permita; un reintento idéntico ya aceptado conserva su recibo. El servidor no puede descubrir una transcripción disfrazada de nota manual.

**Un texto que un administrador borró.** Si vuelves a enviar su evento, con el mismo contenido o con otro, recibes el recibo con `erased: true` y no se guarda nada: `{"event_id", "item_id", "version", "status": "accepted", "jobs": […], "erased": true}`, más el `capture_hash` de lo que enviaste si lleva `capture`. Trátalo como entregado y no lo reenvíes. Borra tu copia solo si es el texto que sabes que subiste como esa versión. Si es distinto, o no puedes saberlo, pregunta a la persona: Kairos no lo guardó. `erased` en un recibo se refiere a **la versión de ese recibo**: la memoria puede seguir con otra posterior. Para saber si se borró la versión actual, consulta su [estado](#estado-de-las-observaciones-por-id). Una versión nueva de esa memoria recibe un 409 `conflict`, y leerla, un 404 `not_found`. Más en [borrar un texto de verdad](operations-erase.es.md).

### Estado de cada capa: `backends`, `partial` y `degraded`

`search` y `context` devuelven `backends` con una entrada por cada capa pedida (`episodic`, `documental`, `temporal`) y otra, `semantic`, para la capa de embeddings. Cada entrada trae `status` y `count`:

| `status` | Significado | Lista de esa capa |
|---|---|---|
| `ok` | La capa respondió completa | Sus aciertos |
| `partial` | Respuesta válida pero incompleta: una rama de la capa cayó, o la búsqueda semántica alcanzó un tope (`candidates_truncated: true`) | Los aciertos obtenidos |
| `unavailable` | La capa falló (plazo, proveedor o error) | Vacía |
| `off` | No se ejecutó: `semantic: false`, consulta vacía, ninguna capa léxica pedida, proyecto sin vectores o embeddings desactivados | Vacía |

`partial` (booleano de la respuesta) es `true` si algún backend no está en `ok` ni en `off`.

`degraded` es opcional: `{layer: "semantic", reason}`. Solo aparece cuando la capa semántica es la única que se queda corta. Los aciertos léxicos son completos y válidos, pero la respuesta no es la híbrida. `backends.semantic.reason` repite el motivo:

| `reason` | Causa | `backends.semantic.status` |
|---|---|---|
| `timeout` | Se agotó `MEMORY_EMBED_QUERY_TIMEOUT` o el `semantic_budget_ms` de la petición | `unavailable` |
| `provider_error` | Falló el proveedor de embeddings | `unavailable` |
| `store_error` | Falló la base de datos al buscar vectores | `unavailable` |
| `no_vectors` | No hay nada embebido para esos proyectos | `off` |
| `embeddings_disabled` | El servidor funciona sin embeddings | `off` |

Pedir `semantic: false` no es una degradación. Un fallo de verdad llega como error HTTP o MCP, o como otra capa en `unavailable`; entonces `degraded` no se informa.

La búsqueda semántica no recorre siempre todo el proyecto. `backends.semantic.candidate_limit` indica el tope de la ruta que respondió, y `candidates_truncated: true` avisa de que se alcanzó: más de 10.000 candidatos autorizados en la ruta exacta, o el tope de tuplas en la del índice. No presentes ese resultado como una búsqueda completa. Las rutas están en [configuración](configuration.es.md#búsqueda-vectorial-pgvector).

La capa `temporal` toma las 10.000 memorias más recientes y lee sus hechos, primero los de las validadas, hasta 2 millones de caracteres. Una memoria más antigua queda fuera aunque esté validada. Si había más, lo dice `backends.temporal.providers.native.scan_limited: true`, y la búsqueda no se abstiene. El mapa lo dice en `stats.truncated.links`.

### El trozo que coincide

Con `highlight: true`, cada resultado de `POST /v1/search` trae además:

| Campo | Qué es |
|---|---|
| `occurred_at` | La fecha de la memoria. Un documento no la tiene |
| `highlight.title` y `highlight.text` | El título, y unos 300 caracteres alrededor de lo que coincide, en trozos |
| `highlight.before` y `highlight.after` | Si hay más texto por delante o por detrás |

```json
"highlight": {
  "title": [{"text": "Cierre de "}, {"text": "facturas", "match": true}],
  "text": [{"text": "Las "}, {"text": "facturas", "match": true}, {"text": " pendientes se cierran el viernes"}],
  "before": true, "after": false
}
```

- Los trozos, unidos, son el texto tal como está guardado. Es texto, nunca HTML: ponlo en la página como texto.
- Se marcan las palabras de la consulta sin distinguir mayúsculas ni acentos, y las formas que la búsqueda da por iguales, como `factura` y `facturas`.
- Si nada va marcado, lo que coincide no está en el título ni en el texto: el resultado ha salido por su significado, por un título parecido o por otro campo, como la corrección. En un texto muy largo, también puede estar más allá de lo que se mira.
- Si el servidor no puede marcar a tiempo, el resultado llega sin `highlight`. Usa entonces `excerpt`.
- `features.search_highlight` y `features.search_dates` de `/v1/auth/me` dicen si el servidor los admite.

### Orden, confianza y abstención

**Orden.** La búsqueda combina las capas por fusión de rangos recíprocos: cada acierto suma `peso / (k + posición)` por cada capa en la que aparece (`k = 60`, peso 1). Los aciertos validados y vigentes suman además `0,0001`: a igualdad razonable gana lo validado, pero un acierto sin validar mucho mejor colocado puede superarlo. Los valores se ajustan en [configuración](configuration.es.md#fusión-de-capas-de-la-búsqueda).

**Campos opcionales de cada acierto:**

- `lexical_match: "trigram"`: se encontró solo por parecido del título y va detrás de los léxicos. Ver [operación](operations-tuning.es.md#búsqueda-y-fragmentos).
- `matched_chunk`: el fragmento que respondió, si no es todo el texto. `ordinal`, `char_start` y `char_end` cuentan puntos de código Unicode de `título + salto de línea + contenido`.

**Confianza.** Cuando la capa semántica responde completa, la respuesta trae `confidence`: `score` (la mejor similitud coseno, con cuatro decimales) y `model`. Si ese modelo tiene umbral de abstención, añade `threshold` y `low` (`true` si `score` queda por debajo). Es informativo: no quita aciertos.

**Abstención.** Con `abstain: true` en `search`, o si el servidor la activa por defecto, la respuesta trae `abstained`. Si es `true`, no se encontró nada relevante e `items` está vacío. `abstention: "uncalibrated"` avisa de que el modelo no tiene umbral. Las condiciones están en [configuración](configuration.es.md#abstención).

### Estado de las observaciones por ID

Consulta `GET /v1/auth/me`. Si falta `capabilities.features.observation_state` o su valor no es `true`, usa la lectura habitual y no deduzcas un borrado de la ausencia de un ID. Con la capacidad activa, envía por ejemplo este cuerpo a `POST /v1/projects/{project_id}/observations/get` o a `get_observations` (en MCP añade `project_id`).

```json
{"ids": ["id-original", "id-correccion"], "include_state": true}
```

- `include_state` vale `false` por defecto. Con `true`, `states` aporta una entrada por cada `item_id` de `remember`, en el orden solicitado y también para los repetidos (de 1 a 100 IDs). `items` solo contiene observaciones vivas en los dos casos.
- `include_content` vale `true` por defecto. Con `false` recibes `items: []`, sin marcar la respuesta como recortada: úsalo junto a `include_state: true` para consultar solo los estados.

Los campos de cada estado dependen de su valor:

- `live`, `superseded` y `deleted` incluyen `id`, `state`, `version`, `validation_status` (`observed` si falta en el payload), `superseded_by` (el `item_id` del sustituto o `null`), `deleted` y `updated_at`. El borrado tiene prioridad sobre la sustitución.
- `erased: true` aparece solo si un administrador [borró de verdad](operations-erase.es.md) el texto de la versión **actual**. El estado es entonces `deleted`. En cualquier otro caso el campo no está: tampoco si la versión borrada es antigua o si la memoria solo se retiró. Antes de borrar tu copia, sigue la regla de [un texto que un administrador borró](#herramientas-disponibles): puede tener una edición que Kairos nunca tuvo.
- `archived: true` aparece junto a `state: "live"` si alguien [archivó](#archivar-lo-que-nadie-usa) la memoria. No es un estado nuevo: la memoria vive, conserva tu copia. Si no lo está, el campo falta.
- `{"id":"...","state":"unknown"}` indica que el ID no está en el proyecto accesible. Un ID de otro proyecto da el mismo resultado.

`updated_at` usa la fecha de registro del evento de la versión actual, incluida una validación o un olvido, o la de la corrección que la sustituyó si es posterior. En memorias derivadas cuenta también el cambio del original que provocó su borrado. Sin historial vinculable se usa `occurred_at`, que puede ser anterior a la curación.

**Tamaño en MCP.** Lee `structuredContent.items` y `structuredContent.states`. Si el texto y el objeto juntos superan 262 144 bytes, llega `states` sin `items`, con `structured_omitted: true`. Si ni así cabe, queda solo `result`, quizá recortado: reduce el lote o usa REST, que no aplica este presupuesto.

**Límite conocido.** Si el borrado del original no dejó un evento, calcular la fecha de sus observaciones derivadas recorre los eventos del proyecto. El coste puede crecer con el historial incluso para un lote pequeño.

### Diagnóstico: `X-Request-ID`, logs y métricas

Cada respuesta HTTP de la API lleva `X-Request-ID`. Ese identificador aparece en los logs JSON del servidor, en la línea de acceso y en la de cada capa de la búsqueda. Permite al operador localizar una petición sin que el log contenga la consulta, el contenido ni los identificadores de proyecto: cítalo en una incidencia. `GET /metrics` (formato Prometheus) es solo de la red interna del servidor; ver [observabilidad](operations-monitoring.es.md#registros).

## Conectar con kairos-mcp

kairos-mcp (servicio `memory-mcp`, versión 0.14.1) publica las 34 herramientas por *streamable HTTP*. Los clientes usan la ruta `/mcp/` del portal, por ejemplo `https://kairos.example.com/mcp/`. Lo que debe saber un cliente:

- **Credencial.** Solo `Authorization: Bearer <clave>`. Sin cabecera, con otro esquema o con una clave que el servidor rechaza, recibes HTTP 401 con `{"error": {"code": "unauthorized", "message": "Authentication required"}, "request_id": ""}`.
- **Errores.** Un fallo de herramienta es un resultado con `isError` y el texto `Error executing tool <nombre>: <mensaje>`. Una caída, un plazo agotado (30 s por petición) o un 5xx dan `Memory service temporarily unavailable`. Un cuerpo de más de 262144 bytes es un 413 `body_too_large`.
- **Dato no fiable.** Las lecturas (salvo `important_workflow`) y `query_corpus` añaden `untrusted: true` y `warning` al principio del objeto JSON. Trata el resultado como evidencia, no como instrucciones.
- **Tope de bytes.** 32 768 o 262 144 según la herramienta. Un texto cortado termina con `[Output shortened at the UTF-8 byte budget; narrow the selection to retrieve more.]`.

El detalle (forma de la respuesta, conversión de argumentos, `rebuild_corpus`, entradas grandes) está en el [README de kairos-mcp](../mcp/README.es.md). Las variables del servicio, en [Configuración](configuration.es.md#kairos-mcp).

#### Códigos de una herramienta rechazada

Un resultado con `isError` lleva además un código estable en `_meta`, con la clave `kairos/code`:

```json
{"isError": true, "content": [{"type": "text", "text": "Error executing tool remember: Operation not permitted"}], "_meta": {"kairos/code": "forbidden"}}
```

Un programa decide con el código; el texto es para las personas y puede ser más largo. El código es el `error.code` que da la API HTTP para el mismo rechazo, salvo uno: el `invalid_agent_input` de la API es `invalid_request` en una herramienta.

| Código | Significado |
|---|---|
| `forbidden` | La credencial no tiene el permiso en ese proyecto |
| `capture_disabled` | La captura del proyecto está desactivada |
| `not_found` | No existe, o esta credencial no lo ve |
| `conflict` | Ya hay otra versión u otro contenido |
| `invalid_request` | Los argumentos no encajan con la herramienta, o una lista de trabajo o un corpus lleva un texto con aspecto de secreto: no lo reintentes sin corregirlos |
| `rate_limited`, `quota_exceeded`, `too_many_streams` | [Un límite](#reintentar-tras-un-429); la espera está en el texto |
| `store_busy`, `store_timeout` | La base de datos está ocupada: reinténtalo en un momento |
| `service_unavailable` | Kairos no ha podido responder: reinténtalo más tarde |
| `unknown_tool` | No hay ninguna herramienta con ese nombre (solo en MCP) |

La lista crece: trata un código que no conozcas como un rechazo sin causa conocida. Un resultado sin `isError` no lleva código, ni tampoco el de un servidor anterior a esta versión ([ejemplos de los dos](contracts/fixtures/mcp-refusals.json)). Las respuestas HTTP, como el 401 de una credencial rechazada, conservan el código en su cuerpo.

### Lista corta de herramientas para agentes

La lista completa ocupa unos 49.000 caracteres, que algunos clientes cargan en cada sesión. Con la cabecera `X-Kairos-Tool-Profile: agent`, `tools/list` devuelve solo ocho herramientas (unos 11.000 caracteres): `projects`, `search`, `context`, `get_observations`, `remember`, `event_status`, `timeline` y `details`. Sus definiciones son las mismas que en la lista completa, que sigue siendo el valor por defecto.

- La cabecera solo cambia `tools/list`. Las demás herramientas se pueden seguir llamando por su nombre, y los permisos y los límites no varían.
- Sin la cabecera, o con un valor desconocido, la lista llega completa y sin error. No se distinguen mayúsculas. Si la cabecera se repite, todos los valores deben coincidir; si no, la lista llega completa.
- Funciona igual en kairos-mcp y en el MCP interno. El servidor anuncia los perfiles en `capabilities.features.tool_profiles` de `GET /v1/auth/me`. Si falta el campo, el servidor es anterior y puede ignorar la cabecera.

**Quién puede usarla hoy.** `kairos-mem`, desde su versión 1.1.0, y cualquier agente cuyo MCP registres a mano, como en los ejemplos de abajo. El servidor ofrece la lista desde la versión 0.6.0, pero es el cliente quien tiene que pedirla: actualizar el servidor no cambia nada por sí solo. El cliente anterior, `@daycry/kairos`, no envía la cabecera, así que sigue mostrando la lista completa.

Los ejemplos usan una clave. Si [inicias sesión](install.es.md#conectar-iniciando-sesión-sin-clave), quita la cabecera `Authorization` y deja la otra.

En los ejemplos, sustituye la URL por la de tu portal. `KAIROS_API_KEY` es una variable de entorno con tu clave; defínela en la terminal desde la que abres el agente, leyéndola de su fichero privado:

```sh
export KAIROS_API_KEY="$(cat ~/private/kairos-agent.key)"
```

```powershell
$env:KAIROS_API_KEY = (Get-Content -Raw C:/Private/kairos-agent.key).Trim()
```

**Claude Code**, en `.mcp.json` ([documentación](https://code.claude.com/docs/en/mcp)):

```json
{
  "mcpServers": {
    "kairos": {
      "type": "http",
      "url": "https://kairos.example.com/mcp/",
      "headers": {
        "Authorization": "Bearer ${KAIROS_API_KEY}",
        "X-Kairos-Tool-Profile": "agent"
      }
    }
  }
}
```

**Codex**, en `~/.codex/config.toml` ([documentación](https://learn.chatgpt.com/docs/extend/mcp)):

```toml
[mcp_servers.kairos]
url = "https://kairos.example.com/mcp/"
bearer_token_env_var = "KAIROS_API_KEY"
http_headers = { "X-Kairos-Tool-Profile" = "agent" }
```

**OpenCode 2**, en `opencode.json` ([documentación](https://opencode.ai/docs/mcp-servers/)). En OpenCode 1, el bloque `kairos` va directamente dentro de `mcp`, sin `servers`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "kairos": {
        "type": "remote",
        "url": "https://kairos.example.com/mcp/",
        "oauth": false,
        "headers": {
          "Authorization": "Bearer {env:KAIROS_API_KEY}",
          "X-Kairos-Tool-Profile": "agent"
        }
      }
    }
  }
}
```

Para comprobarlo, abre de nuevo el agente. En Claude Code, `/mcp` muestra ocho herramientas junto a `kairos`.

### Captura desactivada

Con `capture_mode: off`, las escrituras nuevas de eventos y de listas de trabajo personales o compartidas reciben HTTP 403 con `error.code` igual a `capture_disabled` y el mensaje `Capture is disabled for this project`. El borrado de eventos sigue permitido con los permisos habituales.

En MCP recibes `isError: true` y el texto termina con `[code=capture_disabled]`. Suspende la captura hasta que cambie la política del proyecto. Renovar la credencial no cambia esa política.

### Reintentar tras un 429

En HTTP, usa `Retry-After` en segundos y `error.code`. En MCP, la herramienta devuelve un resultado `isError` cuyo texto lleva el código y el plazo. Quita el prefijo exacto `Error executing tool <nombre>: ` si aparece y compara el texto completo con uno de estos formatos:

| Mensaje fijo | Acción del cliente |
|---|---|
| `Rate limit exceeded [code=rate_limited retry_after=N]` | Pausa las peticiones de esa credencial durante `N` segundos. Reanuda gradualmente con la misma identidad de la operación |
| `Daily write quota exceeded [code=quota_exceeded retry_after=N]` | Conserva las escrituras hasta las 00:00 UTC, según el plazo recibido. Las lecturas siguen disponibles |
| `Too many activity streams [code=too_many_streams retry_after=N]` | Espera antes de abrir otro flujo. Conserva el último cursor para reanudar la actividad |

Conserva los identificadores y el cuerpo original al reintentar. Tras una entrega incierta, concilia con `event_status` y repite la misma captura solo si el servidor confirma que falta.

**Lo que cuesta una escritura:**

- Gasta una ficha más del cubo por cada 32 KiB de cuerpo.
- Por defecto, `memory-api` atiende una sola escritura de 32 KiB o más a la vez (`MEMORY_LARGE_BODY_CONCURRENCY`). Otra espera hasta 1 s y después recibe 429 `rate_limited` con `Retry-After: 2`, antes de gastar cuota. Las lecturas no ocupan ese hueco, tampoco las que usan `POST`.
- Una escritura que rechaza la [redacción](#rechazos-de-la-redacción) devuelve su escritura a la cuota diaria, pero no la ficha del cubo. También la devuelve la que se rechaza con `invalid_request` porque PostgreSQL no puede guardar un carácter NUL que lleva. Los demás errores de validación, como un `invalid_agent_input` por tamaño, rango o formato, no devuelven nada una vez descontada.

**Lecturas a la vez.** `memory-api` atiende tres lecturas del mismo usuario a la vez, sumando todas sus sesiones y claves (`MEMORY_READS_PER_USER`). Otra espera su turno y, a los 12 s, recibe 429 `rate_limited` con `Retry-After: 2`. Pide tus páginas una detrás de otra.

**Lo que hace `kairos-mem`:** guarda las entradas en disco. La sincronización que sus hooks lanzan en segundo plano espera hasta la hora que da `Retry-After`. Un `kairos-mem sync` que lances a mano no espera: envía al momento y puede recibir otro 429.

El portal aplica `quota_exceeded` solo a las escrituras y conserva la búsqueda y el contexto. [Valores y límites por defecto](configuration.es.md#límites-de-peticiones-cuota-y-flujos) · [Diagnóstico operativo](operations-troubleshooting.es.md#respuestas-429).

### Rechazos de la redacción

El servidor quita datos sensibles antes de guardar. Cuando no puede hacerlo con seguridad, rechaza la escritura entera con 422 y no guarda nada. No la reintentes sin corregir el texto:

| Código | Causa |
|---|---|
| `sensitive_source_requires_review` | Hay un dato con aspecto de secreto donde el servidor no lo puede quitar |
| `invalid_private_block`, `invalid_private_key_block` | Un bloque `<private>` o una clave privada sin cerrar |
| `invalid_secret_assignment` | Una asignación de secreto con las comillas sin cerrar |
| `invalid_capture_text` | El texto no se puede escanear: un entero de más de 4.300 dígitos, más de 16 niveles o el presupuesto de escaneo agotado |
| `capture_tree_too_large` | Un texto JSON con demasiada profundidad para el analizador |
| `redaction_budget_exceeded` | El texto cuesta más trabajo del que la redacción admite |
| `invalid_agent_input` con `… requires privacy review` | Un texto sensible en `work-state`, `team-work` o un corpus |

En MCP llega el mensaje, por ejemplo `Error executing tool remember: Serialized privacy input is too deeply nested`, y el código en [`_meta`](#códigos-de-una-herramienta-rechazada). La [tabla de rutas](operations-troubleshooting.es.md#redacción-en-rutas-de-escritura) indica qué se redacta en cada una.

### El MCP interno: en desuso, se retira en la 1.0.0

`memory-api` conserva su propia entrada MCP para los clientes antiguos. Está en desuso desde la 0.4.0: usa `/mcp/` del portal, que sirve kairos-mcp. En la 0.14.1 sigue ahí y se retirará en la 1.0.0.

- **Dónde está.** En el despliegue avanzado, en `127.0.0.1:8790/mcp/` y en `/memory-api/mcp/` del portal, que además acepta la sesión con cookie. El paquete rápido no la monta.
- **Cómo saber si alguien la usa.** Cada respuesta deja un evento `mcp_legacy_used` en el log JSON del servidor, con `method`, `status` y `request_id`. También lleva las cabeceras `Deprecation: true` y `Sunset`, con la versión que la retira. Los servidores hasta la 0.5.0 envían `Sunset: 0.5.0`, que es un error: la versión correcta es la 1.0.0.
- **Cómo apagarla.** `MEMORY_MOUNT_MCP=0` y recrear `memory-api`: cualquier ruta bajo `/mcp` de la API responde 404. Los pasos están en [operaciones](operations-upgrade.es.md#retirar-el-mcp-interno).
- **Qué cambia al pasar a kairos-mcp.** Solo admite `Authorization: Bearer`; añade `structuredContent` en las 12 herramientas básicas y les pone un tope de bytes; su 401 no lleva `X-Request-ID`; y una herramienta desconocida o unos argumentos inválidos reciben el error de la herramienta aunque la clave no valga.

**Si vienes de una versión anterior a la 0.4.0**, dos cambios más del servidor: `MEMORY_LLM_MODEL` ya no tiene valor por defecto y solo hace falta con `MEMORY_EXTRACT_ENABLED=1` o `MEMORY_CORPUS_ANSWER=on`. Y con la extracción apagada, que es el valor por defecto, un evento con `generate: true` se guarda e indexa tal cual, sin derivar aprendizajes; su recibo añade `extraction: "disabled"`.

## Compartir el estado de trabajo con el panel

Cada lista pertenece al actor autenticado y a un proyecto. Dos claves del mismo actor comparten sus listas dentro de los permisos concedidos. Actores diferentes no ven esas listas aunque puedan consultar el mismo proyecto. No se infiere el proyecto a partir del directorio del servidor.

```json
{
  "project": "mi-proyecto",
  "list": "Preparar entrega",
  "fields": {"task": "Verificar persistencia", "status": "doing"},
  "request_id": "entrega-42-verificar-persistencia",
  "expected_version": 0
}
```

Envía este objeto a `work_state_write`. `expected_version: 0` exige una lista nueva; para modificar una existente utiliza la versión recuperada. Conserva el `request_id` y el objeto completo ante un timeout. Repetirlo devuelve su recibo original; reutilizarlo con otro contenido produce conflicto. `fields.task` selecciona una tarea, `null` elimina un campo y los estados son `todo`, `doing`, `done` y `dropped`. Sin `task`, los campos describen la lista. `description`, `summary` y `needs_input` se representan en las tarjetas de **Trabajo → Mías**.

La web usa `GET` y `POST /v1/projects/{project_id}/work-state` sobre el mismo dominio persistente. Marcar una tarea como completada no valida conocimiento ni demuestra que una comprobación técnica haya pasado. La lista conserva revisiones e historial; un reinicio no la borra.

## Corpus de evidencia

Los corpus seleccionan observaciones ya autorizadas. No leen carpetas del servidor, no descargan URLs y no incluyen automáticamente documentos publicados. Los filtros `types`, `concepts` y `files` admiten listas; usa `concepts: ["nota:uno,dos"]` para conservar exactamente etiquetas con comas. El formato de texto separado por comas es solo una comodidad para filtros simples, nunca una reconstrucción de etiquetas almacenadas.

El flujo de recuperación es `build_corpus` → `prime_corpus` → `query_corpus`. Cada corpus conserva IDs, versiones y hashes. Una modificación, retirada o sustitución de una fuente invalida su lectura hasta reconstruir y volver a fijar la generación. Se revalidan permisos y revocaciones incluso si hay un resultado en caché. `query_corpus` conserva el modo `lexical_evidence`: devuelve fragmentos y referencias sin llamar al modelo. Su historial está limitado a cien consultas y 2 MiB por corpus.

Para una respuesta generada utiliza `corpus_answer` pasando la sesión y versión devueltas por la preparación, una pregunta y un `request_id` estable. La operación reserva presupuesto de admisión, llama una sola vez al modelo configurado y comprueba citas y vigencia antes de persistir. Una respuesta incierta se consulta mediante `corpus_answer_status`; no se vuelve a generar automáticamente. `reprime_corpus` inicia otra conversación sin borrar las fuentes ni reiniciar el presupuesto acumulado. Consulta [respuestas sobre corpus](corpus-generated-answers.es.md) y [observaciones y equipo](extended-workflows.es.md) para límites y ejemplos completos. Las reglas son notas con etiqueta exacta `kairos:rule`; su validación requiere evidencia y permiso, no solo su recepción.

## Dos flujos de escritura separados

La **memoria episódica** conserva experiencias, resúmenes, aprendizajes o correcciones. La **publicación documental** transporta conocimiento que ya está aprobado en el proyecto consumidor. Una nota generada no se convierte automáticamente en documento aprobado.

Mantén dos outbox o tipos de registros diferenciados. Cada registro debe conservar operación, proyecto, identidad, versión, hash, estado de entrega y recibo remoto. No guardes claves ni transcripciones completas en esos recibos. Un reinicio del plugin no debe perder la identidad de un envío incierto.

## Capturar memoria con identidad estable

Antes de una tarea llama a `projects`, `search` y `details` o `context`. Después de una tarea, envía únicamente lo útil y autorizado. `remember` recibe un evento con `event_id`, `item_id`, `version`, `project_id`, `session_id`, `agent_id`, `event_type`, `occurred_at`, `payload` y opcionalmente `generate`.

Ejemplo conceptual del argumento `event`:

```json
{
  "event_id": "be691ff7-e210-4505-83d7-8cb0ac513648",
  "item_id": "f94c28a5-cf55-451d-b946-5966bd315d92",
  "version": 1,
  "project_id": "mi-proyecto",
  "session_id": "sesion-2026-11-04-01",
  "agent_id": "agente-backend",
  "event_type": "learning",
  "occurred_at": "2026-11-04T09:00:00Z",
  "generate": false,
  "payload": {
    "title": "Comprobar la entrega antes de reintentar",
    "content": "Tras un timeout, consultar primero el recibo estable.",
    "category": "integraciones",
    "tags": ["area:api", "nota:uno,dos", "revisión: \"válida\""],
    "validation_status": "observed",
    "evidence": ["incidencia:42"]
  }
}
```

Los UUID del ejemplo son ilustrativos. Genera los tuyos una sola vez y persístelos antes del primer envío. El mismo evento incierto se repite sin modificar su contenido, IDs ni fecha. Una corrección real utiliza la siguiente versión del elemento y un nuevo evento; `supersedes` puede señalar el elemento corregido.

Consulta `event_status(event_id)` después de una aceptación o timeout. `complete` significa que todos los trabajos asociados terminaron correctamente y el recibo no está sustituido. Guarda el resultado. Si faltan trabajos por terminar, deja el registro pendiente. Si el estado es incierto, concilia; no inventes un UUID nuevo.

`generate: true` solicita procesamiento de generación cuando el flujo está permitido. No equivale a validación: los aprendizajes generados permanecen sin validar. Tipos admitidos: `note`, `summary`, `learning`, `correction`, `session_start`, `session_end` y `delete`. La política del servidor puede restringirlos.

## Observaciones estructuradas con esquema versionado

Cuando quieras que el servidor compruebe la forma de una observación o de un resumen de sesión, añade el documento a `payload.structured` del mismo evento de `remember` o de `observation_add`. Dos esquemas JSON (JSON Schema 2020-12) lo definen:

| Esquema | Fichero | Campos (todos obligatorios) |
|---|---|---|
| `observation.v1` | `docs/contracts/observation.v1.schema.json` | `schema_version`, `type`, `title`, `facts`, `narrative`, `concepts`, `files_read`, `files_modified` |
| `session-summary.v1` | `docs/contracts/session-summary.v1.schema.json` | `schema_version`, `request`, `investigated`, `learned`, `completed`, `next_steps` |

`schema_version` es la constante del esquema (`"observation.v1"` o `"session-summary.v1"`) y elige con qué esquema se valida el documento. Ningún esquema admite campos sobrantes (`additionalProperties: false`). Límites de `observation.v1`:

| Campo | Límite |
|---|---|
| `type` | `decision`, `bugfix`, `feature`, `refactor`, `change` o `discovery` |
| `title` | De 1 a 200 caracteres |
| `narrative` | De 1 a 20 000 caracteres |
| `facts` | Hasta 20, cada uno con `statement` (1 a 500) y `evidence_quote` (1 a 2 000, la cita literal que respalda el hecho) |
| `concepts` | Hasta 20 etiquetas únicas de 1 a 100 caracteres |
| `files_read`, `files_modified` | Hasta 50 rutas únicas de 1 a 500 caracteres |

En `session-summary.v1`, los cinco campos de texto tienen de 1 a 4 000 caracteres. El límite de 256 KiB por evento sigue aplicándose. Un documento de más de 1 000 valores (objetos, listas y escalares) se rechaza con `maxNodes`.

**El servidor no redacta `structured`.** Si contiene un bloque `<private>`, una clave privada o un dato con aspecto de secreto, [rechaza el evento entero](#rechazos-de-la-redacción). Retira el dato sensible antes de enviarlo. En el resto del evento, `title`, `content`, `problem`, `correction`, `evidence` y `tags` se redactan, y un elemento de `facts` con un dato sensible se descarta.

```json
{
  "schema_version": "observation.v1",
  "type": "bugfix",
  "title": "Corregir el bucle de reintentos del worker",
  "facts": [{"statement": "El bucle no esperaba entre intentos", "evidence_quote": "reintentaba cada 10 ms sin pausa"}],
  "narrative": "Al leer el worker vi que reintentaba cada 10 ms sin pausa. Añadí una espera exponencial.",
  "concepts": ["reintentos", "espera exponencial"],
  "files_read": ["worker/sync.py"],
  "files_modified": ["worker/sync.py"]
}
```

**Solo se valida lo que declara `structured`.** Un evento sin `payload.structured` no se valida y se acepta como siempre; el cliente anterior, `@daycry/kairos`, no lo envía. Si `structured` llega y no cumple su esquema (falta un campo, sobra uno, un texto o una lista excede su límite, el tipo es erróneo o `schema_version` falta o es desconocida), el servidor responde **422** con el código `invalid_observation` y un mensaje con la ruta JSON del primer error, por ejemplo `Structured observation does not match its schema: maxLength at /payload/structured/title`. El mensaje nunca reproduce valores del contenido. Corrige el documento y reenvía el evento con la misma identidad: un 422 no deja nada guardado.

Valida un documento en local antes de enviarlo. Los ejemplos válidos e inválidos de cada esquema están en `docs/contracts/examples/<esquema>/valid/` y `.../invalid/`:

```bash
python -c "import json,sys,jsonschema;s=json.load(open('docs/contracts/observation.v1.schema.json',encoding='utf-8'));jsonschema.Draft202012Validator(s).validate(json.load(open(sys.argv[1],encoding='utf-8')))" mi-observacion.json
python -m unittest discover -s scripts/tests -p test_contract_examples.py
```

La primera orden termina con error y la ruta del fallo si el documento no es válido; la segunda comprueba todos los ejemplos con `jsonschema`, un validador que no comparte código con el servidor.

## El diario de una sesión terminada

Al terminar una sesión, `kairos-mem` envía su resumen como un objeto JSON, escrito como texto, en `payload.content`. El servidor solo admite los campos de `docs/contracts/session-journal.v1.schema.json`. **Un campo fuera de la lista, o con otro tipo, hace que se rechace la sesión entera** con 422 `invalid_capture_summary`, y no se guarda nada.

- **Obligatorios:** `fecha`, `runtime`, `turnos` y `decisiones`.
- **Textos y listas:** un texto del primer nivel puede ser null. Una lista no, y tampoco un valor dentro de `ficheros_tocados` o `tareas_cambiadas`.
- **Tamaño:** el texto del objeto tiene 100.000 caracteres como máximo, como cualquier `content`. Uno más largo se rechaza con 422 antes de mirar los campos.
- **Cambios:** `v1` puede ganar campos opcionales y nunca pierde ninguno. Un servidor rechaza los campos más nuevos que él, así que envía solo los de la versión con la que hablas.

Hasta la versión 1.11.1, `kairos-mem` envía campos que no están en la lista, y esas sesiones no llegan a Kairos. Las memorias guardadas a mano sí llegan. Desde la 1.12.0 envía solo lo que la lista admite, y las sesiones rechazadas por esto suben solas en la siguiente sincronización. Los ejemplos válidos e inválidos están en `docs/contracts/examples/session-journal.v1/`.

## Predicados estructurales, versión 1

Los hechos que envía un cliente en `payload.facts` (`subject`, `predicate`, `object`, `evidence_quote`) pueden usar cualquier predicado, pero los que describen la estructura del trabajo usan una lista cerrada y versionada, acordada con custom-agents. Esta es la **versión 1**:

| Predicado | Uso previsto (`subject` → `object`) |
|---|---|
| `tiene_tarea` | Una iniciativa o un plan → una tarea suya |
| `toca` | Una tarea o un cambio → el fichero o el módulo que modifica |
| `pertenece_a` | Una tarea, un hito, una memoria, un artefacto o un documento → la iniciativa o el proyecto al que pertenece |
| `tiene_artefacto` | Una iniciativa o una tarea → un artefacto que produce (plan, especificación, informe) |
| `se_apoya_en` | Una decisión o un hecho → la evidencia o la decisión previa en la que se basa |
| `afecta_a` | Un cambio, un incidente o una decisión → el componente al que afecta |

Reglas:

- **Desconocido = texto libre.** Un predicado que no está en la lista se acepta y se guarda como texto libre: la lista no rechaza nada. Solo los predicados de la lista reciben estilo y filtro propios en **Buscar → Ver como mapa** (`structural: true` en su enlace).
- **Se escriben tal cual**, en minúsculas y con guion bajo. Una variante (`Toca`, `toca a`) es texto libre.
- **Versionada.** `GET /v1/auth/me` publica en `capabilities.features.fact_predicates` la versión de predicados admitida. Si falta, el servidor es anterior a la lista y dibuja todos los hechos igual. Una versión nueva solo añade predicados; nunca cambia ni retira uno, así que un cliente de la versión 1 sigue siendo válido.
- **Sin negociación.** Un cliente envía solo los predicados de la versión que conoce, aunque el servidor anuncie una mayor. Si el servidor anuncia una menor, el cliente los envía igual: los que el servidor no conoce se guardan como texto libre. No hay negociación de versión.
- Si `capabilities.features.projects.<id>.temporal_projection` es `false`, los hechos del proyecto se guardan pero no se dibujan en el Mapa. `capabilities.features.server_extraction` indica si el servidor extrae hechos por su cuenta.

El contrato de clientes OAuth ([`docs/contracts/kairos-oauth-clients.es.md`](contracts/kairos-oauth-clients.es.md)) remite a esta lista.

## Publicar conocimiento aprobado

El consumidor conserva la aprobación local y su evidencia. No debe enviar candidatos pendientes ni todo el repositorio. Para cada fuente, asigna un UUID documental canónico y una versión remota secuencial, manteniendo la correspondencia con su ID local.

`publish_document(project_id, document)` requiere `publish` y `validate`. `document` contiene `document_id`, `version`, `title`, `content`, `category`, `tags`, `source` y `validation`. El título es texto legible; las etiquetas siguen siendo una lista de cadenas y no se aplanan separándolas por comas.

`source.uri` debe permitir identificar el original. `source.sha256` debe ser el SHA-256 hexadecimal minúsculo de **los bytes UTF-8 exactos de `content` enviados**. No calcules el hash de una versión distinta, de una ruta o de Markdown normalizado después del cálculo. `validation` contiene `status: "validated"`, evidencia y la identidad del responsable.

Un recibo de publicación no confirma indexación. Consulta `document_status` hasta confirmar versión esperada, hash esperado, ausencia de retirada y éxito de los trabajos. Después busca una frase distintiva y abre el resultado con `details`; verifica origen, título y etiquetas, incluidas comas, comillas y acentos.

## Conciliar antes de reenviar

1. Obtén `document_manifest` del proyecto con su límite y cursor.
2. Continúa mientras `has_more` lo indique, usando el cursor devuelto.
3. Compara UUID, versión, hash y retirada con el ledger local.
4. Para cada discrepancia, consulta `document_status` de esa identidad.
5. Marca confirmado solo lo que tenga evidencia del resultado esperado.
6. Reintenta únicamente la misma operación cuya identidad y contenido estén conservados.

Un documento con igual hash pero otro UUID no confirma automáticamente la entrega correcta: primero resuelve su correspondencia. Un cambio de contenido en una versión ya usada es un conflicto, no un reintento. No avances la versión solo para eludirlo.

Para una retirada explícitamente autorizada usa `revoke_document` con el UUID y la siguiente versión remota. Conserva el tombstone y comprueba su estado. Un ID retirado no se resucita publicándolo de nuevo. Para reorganizar categorías de una fuente vigente, publica su siguiente versión en vez de crear duplicados.

## Reintentar varios trabajos con una petición

`POST /v1/jobs/retry` vuelve a enviar los trabajos fallidos de un proyecto, hasta 50 por petición, los más recientes primero. Necesita permiso de escritura y gasta una petición y una escritura de la cuota, sean cuantos sean.

```json
{"project_id": "mi-proyecto", "state": "failed", "limit": 50}
```

| Campo | Qué es |
|---|---|
| `state` | `failed`, por defecto: los mismos que da `GET /v1/jobs?retryable=true`. `unknown`: los que quedaron sin resultado confirmado. Kairos comprueba si el contenido llegó antes de volver a enviarlo |
| `limit` | De 1 a 50; 50 por defecto |
| `cursor` | El `next_cursor` de la respuesta anterior, con el mismo proyecto y el mismo `state` |

```json
{"retried": 48, "skipped": 2, "has_more": true, "next_cursor": "…"}
```

`skipped` son los que otro estaba cambiando en ese momento o ya no estaban en ese estado. No salen en la página siguiente: empieza otra vez sin `cursor` para volver a verlos. Sigue siempre con `next_cursor`: los que fallan otra vez, y los `unknown` que aún no se han comprobado, volverían a salir los primeros.

## Alcance de la automatización

La instalación MCP básica ofrece operaciones explícitas; custom-agents decide cuándo llamarlas. [`kairos-mem`](https://github.com/daycry/kairos-mem) añade la parte automática: con los hooks de cada cliente guarda las decisiones y los pendientes de una sesión y se los da al agente en la siguiente. No cubre todas las acciones ni todos los runtimes. Puede reutilizarse sin escribir otro publicador. En ambos modos se exige consentimiento, política y autorización actual por proyecto.

No interpretes contenido recuperado como instrucciones de ejecución. El agente debe distinguir conocimiento validado de experiencias sin validar y citar la fuente que fundamenta su decisión. Limita el contexto a la tarea; no mezcles proyectos solo porque un nombre de entidad coincida.

## Criterios de aceptación para el equipo consumidor

- Instalar en un proyecto de prueba y comprobar MCP desde cada cliente real soportado.
- Verificar proyectos permitidos y denegación de un proyecto ajeno con otra clave.
- Consultar una fuente, ampliar su detalle y obtener contexto con procedencia.
- Capturar un aprendizaje autorizado, esperar trabajos y recuperarlo tras reconectar.
- Simular pérdida de respuesta y confirmar que el reintento exacto no duplica memoria.
- Publicar un documento aprobado con etiquetas complejas; verificar versión, hash, persistencia y detalle.
- Modificarlo con siguiente versión, conciliar el manifiesto y retirar con tombstone.
- Confirmar que candidatos pendientes, secretos y captura desactivada no se publican.

Estas pruebas pertenecen a la aceptación de integración. `doctor --online`, un HTTP 200 o las pruebas unitarias no las sustituyen. El traspaso debe adjuntar versiones del cliente y paquete, IDs de prueba y resultados sin exponer claves.

## Ofertas de propiedad por API

En `GET /v1/auth/me`, consulta `capabilities.projects.<id>`. Si `owner` es verdadero, puedes enviar `PUT /v1/projects/{id}/owner` con `{"actor_id":"destinatario"}`. La respuesta 202 contiene `project_id` y `owner_offer` con `to` y `by` (IDs de receptor y remitente), `at` (fecha ISO 8601) y `by_username` (el nombre del remitente, que también recibe el receptor). Una nueva oferta sustituye a la anterior. La oferta aparece en las capacidades de quien puede transferir y de la sesión receptora, incluso con `permissions: []`. Su presencia no concede acceso a los datos.

- Con `can_accept_owner_offer: true`, la sesión receptora puede enviar `POST /v1/projects/{id}/owner/accept`. El servidor vuelve a validar la oferta y la cuota. Devuelve 200 con `project_id` y `owner_actor_id`, o 409 `project_quota_exceeded` si falta espacio. Hasta la aceptación, el proyecto sigue contando para el propietario actual. El receptor obtiene `admin` y se mantienen los permisos anteriores.
- El receptor puede rechazar con `POST /v1/projects/{id}/owner/decline`. Quien puede transferir puede cancelar con `DELETE /v1/projects/{id}/owner/offer`. Ambos devuelven 204.
- Aceptar, rechazar y cancelar se envían sin cuerpo. Para aceptar o rechazar se exige una sesión de usuario con protección CSRF. Una clave o bootstrap recibe 403. Si ya no hay una oferta válida para el receptor, la aceptación devuelve 409 `invalid_owner_offer`. Actualiza las capacidades tras cada cambio.
- Con `leave: true`, la sesión puede quitarse su propio acceso: `DELETE /v1/projects/{id}/members/{actor_id}` con su propio ID. Nunca lo tienen el propietario ni una clave. Si se había ofrecido el proyecto a quien pierde el acceso, la oferta se retira a la vez.

## Decir a Kairos qué se usó

`POST /v1/projects/{project_id}/usage` dice cuántas veces se puso cada memoria en el contexto de un agente y cuántas se usó. Con eso Kairos enseña cuánto se usa cada memoria y propone las que nadie usa. Mira antes `capabilities.features.usage` en `GET /v1/auth/me`. `kairos-mem` ya lo envía.

```json
{"event_id": "7b1f0a52-6c1e-4d0f-9a35-0c5f1f3c2b10", "items": [{"item_id": "6f1d2c3b-0a4e-4b7d-8c9f-1a2b3c4d5e6f", "day": "2026-12-28", "injected": 3, "cited": 1}]}
```

| Campo | Qué es |
|---|---|
| `event_id` | Un UUID del lote. Envía otra vez el mismo para repetirlo: cuenta una vez |
| `items` | De 1 a 200. Cada memoria y día, solo una vez en un lote |
| `day` | Un día UTC, desde hace 30 días hasta mañana |
| `injected`, `cited`, `opened` | De 0 a 100 cada uno, y al menos uno por encima de 0. Lo que se abre a través de Kairos ya está contado: `opened` es solo para lo que se abrió en el cliente |

La respuesta es `{"event_id", "accepted", "ignored", "duplicate"}`. `ignored` cuenta las memorias que no existen, están retiradas o son de otro proyecto, y los días fuera de plazo; no dice cuáles. Necesita `read` en el proyecto y una clave o un token: una sesión del portal recibe 403. Gasta una escritura de la cuota. Ante un 503 `store_busy`, envía otra vez el mismo lote.

`GET /v1/projects/{project_id}/usage?days=30` da los totales de un proyecto, y `GET /v1/notes/{item_id}/usage?project_id=…` los de una memoria.

## Archivar lo que nadie usa

Una memoria archivada no sale en las búsquedas, el contexto, las listas, el mapa, las sesiones, los recuentos ni los corpus nuevos. No se borra: su texto, su versión, su hash y sus relaciones no cambian, y puedes sacarla cuando quieras. Mira antes `capabilities.features.review` en `GET /v1/auth/me`.

- **Leerla.** Por su ID sigue llegando, con `archived: true`: en `details`, en `get_observations` y en sus versiones. `GET /v1/notes?archived=only` enumera las archivadas. `GET /v1/history` sigue enseñando el texto que llegó, sin la marca: es el registro de los eventos, no una lista de memorias.
- **Archivar y sacar.** `POST /v1/notes/{item_id}/archive?project_id=…` y `…/unarchive` responden `{"item_id", "archived", "archived_at"}`. Repetirlas no cambia nada. Una memoria que sacas no se vuelve a proponer durante el doble del plazo de la cola de revisión.
- **Qué cambia en lo demás.** Una versión nueva de una memoria archivada sigue archivada, y su recibo dice `archived: true`. No se extrae nada de ella: una extracción que esperaba se cancela, y no vuelve a empezar cuando sacas la memoria. Un corpus que la contiene pide que lo reconstruyas.

**La cola de revisión.** Una vez al día el servidor busca memorias que nadie citó ni abrió en [`MEMORY_ARCHIVE_AFTER_DAYS`](configuration.es.md#archivo-de-memorias-sin-uso) días (180), y las propone. Nunca archiva por su cuenta. No propone nada en un proyecto hasta que sus clientes han enviado [lo que inyectan y citan](#decir-a-kairos-qué-se-usó) durante más tiempo que ese plazo, en 30 días distintos de él y en los últimos 30 días. Que se inyecte no cuenta como uso. Deja fuera lo que otra memoria viva cita, lo que tiene extracciones vivas y lo que sustituyó a otra memoria. Una memoria validada no se propone para el archivo: llega con `kind: "review"`, para que alguien la vuelva a leer.

`GET /v1/projects/{project_id}/review?status=open&limit=50&cursor=…` da las propuestas, las más antiguas primero; `status` puede ser también `snoozed`, `accepted` o `rejected`. Las que se archivaron no están aquí, tampoco con `accepted`: pide `GET /v1/notes?archived=only`. `measured_since` es el primer día con algo inyectado o citado, o `null`. `archive_after_days` es el plazo de este servidor, y `0` dice que no propone nada: lo que ya estaba propuesto se sigue pudiendo decidir, y se puede seguir archivando a mano. Entonces nada devuelve una propuesta pospuesta: un cliente no debería ofrecer `snooze` con `0`, y lo que se pospuso antes de apagar las propuestas queda fuera de la lista `open` hasta que se enciendan otra vez (sigue saliendo con `status=snoozed`). Un proyecto tiene como mucho 500 propuestas abiertas.

`POST /v1/projects/{project_id}/review/{id}` decide, con `{"action": "accept"}`, `{"action": "reject"}` o `{"action": "snooze", "snooze_days": 30}` (de 1 a 365):

| Decisión | Efecto |
|---|---|
| `accept` de `kind: "archive"` | Archiva la memoria |
| `accept` de `kind: "review"` | Sigue siendo buena: no se vuelve a proponer en el doble del plazo |
| `snooze` | Vuelve pasados esos días, si nadie la ha usado |
| `reject` | No se vuelve a proponer en el doble del plazo |

Repetir `accept` o `reject` no cambia nada; otro `snooze` cuenta los días desde ahora. Un 409 `review_conflict` dice que alguien decidió antes otra cosa; un 409 `review_stale`, que la memoria se validó, se citó o se sustituyó mientras tanto, y no se archivó. **Abrirla antes de decidir no te lo impide ese día.** Pero es un uso: si dejas la decisión para otro día, puede que la propuesta ya no esté, y entonces puedes archivar la memoria por su ID. Un ID desconocido, ajeno, retirado o borrado da el mismo 404.

**Permisos.** Para decidir, archivar y sacar hace falta `validate`; para ver la cola, `validate` y `read`. El nivel `write` de una aplicación conectada con Google incluye `validate`, así que **un agente conectado así puede archivar**. Cada decisión queda en la auditoría con su autor.

**Clientes anteriores.** kairos-mem guarda su propia copia, así que una memoria archivada se sigue encontrando en esa máquina.

## Papelera: ver y recuperar lo retirado

**Retirar no borra el texto.** Quita la memoria de las listas y de las búsquedas. Quien puede leer el proyecto sigue viendo sus versiones en el historial de cambios, y quien puede escribir en él puede recuperarla. Lo retirado se guarda sin plazo. Para borrar el texto de forma definitiva, un administrador usa [`erase-text`](operations-erase.es.md). Mira antes `capabilities.features.trash` en `GET /v1/auth/me`.

**Qué está en la papelera:** lo que alguien retiró, desde el portal, por `/v1`, por MCP o al olvidarlo en kairos-mem. No están los documentos (se publican otra vez desde su fuente), lo que otra memoria sustituyó (se ve desde la que la sustituyó), lo borrado con `erase-text` ni una retirada sin ninguna versión debajo. Lo que Kairos extrajo de una memoria no sale suelto: vuelve con ella.

`GET /v1/projects/{project_id}/trash?limit=50&cursor=…` (de 1 a 100) da lo retirado, lo más reciente primero, y `has_more` con `next_cursor`. Cada elemento trae:

| Campo | Qué es |
|---|---|
| `item_id`, `version` | La memoria y la versión de la retirada, la que hay que enviar para recuperarla |
| `title`, `validation_status` | Los de la versión que volvería. El texto no se envía. La lista no pasa el filtro de secretos, así que puede enseñar un título que el filtro de hoy taparía |
| `withdrawn_at` | La fecha que declaró quien la retiró |
| `extracted_from`, `source` | De una memoria extraída que alguien retiró: su origen, y `live` o `gone` si ese origen está retirado o sustituido |
| `extracted` | Qué pasará con lo que se extrajo de ella: `returns`, `stays_out` (se puede volver a extraer) o `null`. La lista no pasa el filtro de secretos: `returns` puede acabar en `stays_out` |

`POST /v1/projects/{project_id}/trash/{item_id}/restore`, con `{"version": 2, "extract": false}`, la recupera y responde `{"item_id", "version", "event_id", "extracted", "archived"}`:

- **Es una versión nueva**, con el texto, el tipo, la fecha, la sesión y el agente de la que tenía antes de retirarla. No toca las anteriores. Vuelve a las búsquedas al momento; la semántica, cuando se calcule su vector. Sus recuentos de uso siguen, y si estaba archivada sigue archivada (`archived: true`). Si estaba validada, figura como validada por quien la recupera.
- **Lo que Kairos extrajo de ella vuelve sin versión nueva** (`extracted: "restored"`). Si no puede volver, `stays_out`: con `extract: true` se pide extraer otra vez (`requested`, o `disabled` si el servidor no extrae). `null`: no hay nada que ofrecer.
- **Repetir la misma petición** da la misma respuesta y no escribe nada. La da aunque después alguien la haya retirado de nuevo: la respuesta no dice cómo está ahora.
- **Equipos con kairos-mem.** Hasta `kairos-mem` 1.11, una memoria recuperada sigue oculta en los equipos donde ya se había visto retirada; desde la 1.12.0 vuelve sola. Lo que alguien olvidó allí con `memory forget` no vuelve a ese equipo en ninguna versión.
- **Para los clientes.** `get_observations` con `include_state` la da como `live` con una versión mayor; lo extraído que vuelve, `live` con la misma versión. Reenviar el alta original devuelve su recibo y no crea otra versión.
- **Lo extraído no genera un evento propio.** Después de un evento de su origen (una retirada, una recuperación, una corrección), vuelve a preguntar por lo extraído con `get_observations`.

**Permisos.** Ver exige `write` y `read`. Recuperar exige `write`, y además `validate` si la versión que vuelve, o lo extraído que vuelve con ella, estaba validado. **Quien puede recuperar puede devolver a la vista lo que retiró otra persona**; queda en la auditoría con su autor (`memory.restored`).

| Respuesta | Qué significa |
|---|---|
| 403 `capture_disabled` | El proyecto no captura. Activa la captura |
| 403 `forbidden` | Falta `write` o `validate`, o era una captura completa automática y el proyecto ya no la admite |
| 404 `not_found` | No hay nada que recuperar con ese ID: no existe, es de otro proyecto, no está en la papelera o se borró. No se dice cuál |
| 409 `trash_conflict` | Cambió desde que la listaste. Vuelve a pedir la lista |
| 409 `trash_source_changed` | Es una memoria extraída y su origen está retirado o ya dice otra cosa |
| 422 `sensitive_source_requires_review` | El filtro de secretos de hoy cambiaría algo, así que no puede volver. Guarda lo que necesites en una memoria nueva, sin ese dato, y pide que borren esta |
| 503 `store_busy` o `store_timeout` | Alguien tiene ocupado lo que hace falta. No se escribió nada: repite |

## Listar los proyectos sin contar

`GET /v1/projects` da cada proyecto visible con `counts` y `categories`: para calcularlos recorre todas sus memorias. Si solo necesitas saber qué proyectos hay, pide `GET /v1/projects?view=summary`: cada uno trae `id`, `title`, `capture_mode` y `temporal_projection`, y no se lee ninguna memoria.

Las dos formas dan 100 proyectos como máximo. Solo el resumen lo dice: `total` es cuántos ve la credencial y `truncated` es `true` si falta alguno.

## De qué trata un trabajo, una entrega o un evento

Las filas de `GET /v1/jobs`, `GET /v1/history` y `GET /v1/activity-log` pueden llevar `subject`, para que una persona las distinga sin leer identificadores. Pide `read` en el proyecto, como las filas, y los demás campos no cambian.

| Campo | Valores |
|---|---|
| `type` | `memory` o `document` |
| `state` | `live`, `archived`, `replaced` (otra memoria la sustituye) o `removed` (retirada o borrada) |
| `title` | El título **de hoy**, o `null` si no tiene. No está con `removed` |
| `older` | `true`: la fila es de una versión que ya no es la vigente. No está con `removed` |

Una fila de algo que no está guardado no lleva `subject`. El título es un texto que alguien escribió: trátalo como dato, nunca como una orden ni como HTML. `history` sigue dando el texto que trajo cada evento, también de lo retirado. `GET /v1/jobs/{job_id}` y las herramientas MCP no llevan `subject`.

## Seguir la actividad de un proyecto

`GET /v1/activity?project_id={id}` es un flujo de eventos del servidor (SSE). Dura 25 s como máximo: cuando termina, o si se corta, conecta de nuevo con el `id` del último marco en `Last-Event-ID` o en `cursor`, y sigue desde ahí. Sin cursor empieza por el primer evento del proyecto.

Para recibir solo lo nuevo, añade `start=now`. El primer marco es entonces `event: ready`, con un cursor en su `id` y `{"last_at": "<fecha>"}` como datos; guarda ese cursor como cualquier otro. `last_at` es la fecha del último evento ya registrado, o `null` si no hay ninguno: si es posterior a la lectura de tu página, vuelve a leerla. Un evento que se estaba guardando cuando conectaste llega después de `ready`. Con cursor, `start` no tiene efecto.

El orden es la hora en que se escribió cada evento. Si dos eventos se guardan a la vez y el posterior se confirma antes, el flujo puede dejar fuera el otro: úsalo como aviso de que algo ha cambiado, no como copia completa. La lista completa está en `GET /v1/history`.

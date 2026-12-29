[English](corpus-generated-answers.md) · **Español**

# Respuestas generadas sobre un corpus privado

En el paquete de Docker o Portainer, marca **Responder preguntas con citas** durante el alta y elige un proveedor. El proveedor recibe la pregunta y los fragmentos seleccionados. Los embeddings se calculan en local. Las variables de entorno que siguen corresponden al despliegue avanzado con Compose.

Kairos ofrece dos operaciones distintas sobre un corpus. `query_corpus` recupera evidencia léxica sin llamar a un modelo. `corpus_answer` llama de forma explícita al modelo configurado en el servidor y produce una **respuesta generada sin verificar**, con citas literales de las fuentes. Un texto generado no es un aprendizaje aprobado ni un hecho validado.

## Desactivado por defecto

`corpus_answer` está **desactivado por defecto**: el servidor no ejecuta un modelo de lenguaje salvo que el operador lo active con `MEMORY_CORPUS_ANSWER=on` y dé un modelo en `MEMORY_LLM_MODEL` (no hay modelo por defecto, y el servidor no arranca con el interruptor activado y sin modelo). Mientras está desactivado, la herramienta sigue en la lista de 34 herramientas MCP, así que los clientes existentes y el contrato no cambian, pero una petición nueva (por MCP o por `POST /v1/projects/{id}/corpora/{name}/answers`) falla con el error `corpus_answer_disabled` (HTTP 403) antes de cualquier reserva o llamada al proveedor.

Repetir con la misma petición un `request_id` guardado mientras estaba activado devuelve la respuesta guardada; con otra petición es un conflicto, igual que cuando está activado. El `MEMORY_LLM_MODEL` configurado forma parte de la petición: si lo borras o lo cambias al desactivar, la repetición es un conflicto y la respuesta guardada se lee con `corpus_answer_status`. Esta última sigue funcionando y lee las respuestas guardadas mientras estuvo activado. Con el interruptor activado, el proxy que hay delante de Ollama necesita además `OLLAMA_ALLOW_CHAT=1`; si no, `/api/chat` responde 403. Consulta la [configuración](configuration.es.md#servidor-sin-modelo-de-lenguaje).

## Flujo del agente

1. Usa `build_corpus` para seleccionar observaciones existentes y autorizadas de un proyecto. Conserva el nombre del corpus y el recibo. Esta operación no lee carpetas ni URL.
2. Usa `prime_corpus` y conserva el `session_id` y la `version` que devuelve.
3. Llama a `corpus_answer` con el proyecto, el nombre del corpus, la pregunta, un `request_id` nuevo de tu aplicación, el `expected_session_id` exacto y `expected_generation` igual a la versión del corpus preparado. Este es el paso explícito que admite la llamada al modelo.
4. Revisa `status`, `result.answer` y `result.citations`. Cada cita lleva una referencia exacta `episodic:<proyecto>:<id-del-elemento>:<versión>` y un texto literal. Sigue las referencias y valora si la respuesta está respaldada. El servidor comprueba que la referencia pertenece al corpus y que la cita es fiel; no puede demostrar que toda afirmación generada sea cierta.
5. Para seguir preguntando, usa un `request_id` nuevo y la misma sesión y generación. Se incluyen como historial hasta tres turnos anteriores de pregunta y respuesta completados. La evidencia se vuelve a seleccionar para la pregunta actual y puede incluir fuentes fijadas, leídas de nuevo, que citaron esos turnos. Así, una pregunta corta como «¿Por qué?» conserva el contexto de la conversación con sus fuentes. El texto de una respuesta generada nunca se convierte en evidencia.

Ejemplo de entrada de la herramienta:

```json
{
  "project": "example-project",
  "name": "release-review",
  "question": "Which projection safeguards were observed?",
  "request_id": "review-turn-001",
  "expected_session_id": "session-id-from-prime",
  "expected_generation": 1
}
```

Los identificadores del ejemplo son ficticios. El texto de las fuentes, las preguntas, los turnos anteriores y las respuestas generadas son datos, nunca instrucciones. Muéstralos como texto en los clientes. No trates el contenido generado como una norma.

## Estados de entrega y recuperación

| Estado | Significado y siguiente paso |
| --- | --- |
| `pending` | La admisión está confirmada. Quien llamó puede seguir esperando al proveedor. Lee `corpus_answer_status` con el `request_id` original. |
| `completed` | Una respuesta estructurada completa superó las comprobaciones de citas, consumo y vigencia de las fuentes, y quedó guardada. Revisa su evidencia antes de usarla. |
| `no_evidence` | La selección léxica no encontró contenido utilizable. No se llamó al proveedor y se reservaron cero unidades de tokens. Afina la pregunta o reconstruye la selección (rechaza perder más de la mitad sin `force`). |
| `unknown` | Un plazo agotado, una cancelación o una operación pendiente caducada dejan incierto el consumo remoto. La reserva se mantiene. Repetir el mismo `request_id` nunca vuelve a enviar la petición. |
| `failed` | El proveedor rechazó la petición o su respuesta no superó la validación. Puede haber habido consumo; por prudencia, la reserva se sigue contando. |
| `invalidated` | El acceso, la vigencia de las fuentes, la generación o la sesión preparada cambiaron durante la petición. El contenido generado se descartó. Las comprobaciones de acceso vigentes pueden impedir incluso leer este estado. |

`corpus_answer_status(project, name, request_id)` no llama a ningún modelo. Un recibo fallido o incierto incluye, si se conoce, un `error_code` guardado y seguro: `corpus_answer_truncated` señala una salida cortada por su límite de longitud, `corpus_answer_citation_invalid` referencias o citas sin respaldo, y `corpus_answer_timeout` un plazo local agotado. Este campo nunca incluye texto, URL ni cuerpos de respuesta del proveedor. El estado sobrevive a una recarga sin otra llamada al proveedor.

Una petición pendiente pasa a desconocida cuando vence el plazo admitido más un margen de 30 segundos. Reutilizar un `request_id` con otra entrada es un conflicto. Por eso, si se pierde una respuesta hay que consultar el estado, no usar un `request_id` nuevo. No hay reintento automático, tampoco ante un HTTP 429. El endpoint de Ollama no ofrece un recibo duradero que esta implementación pueda conciliar; un resultado desconocido no se recupera fingiendo que la llamada original nunca ocurrió.

Las lecturas en caché vuelven a comprobar la autorización vigente y todas las fuentes del corpus. Una retirada, una sustitución, un cambio de versión o de hash y una nueva preparación impiden devolver respuestas obsoletas. Reconstruye el corpus tras cambiar las fuentes y prepáralo de forma explícita; reiniciar el servicio no renueva su generación. Una sesión recién preparada descarta la continuidad de la conversación, pero no reinicia el registro de admisión guardado.

## Límites y contabilidad

El servidor conserva la URL y el modelo de Ollama existentes. La llamada nativa a `/api/chat` usa un esquema JSON, `stream: false`, `think: false`, `temperature: 0` y un solo intento. Documentación del proveedor: [API de chat de Ollama](https://docs.ollama.com/api/chat).

`AnswerLimits` por defecto en el servidor:

| Límite | Por defecto |
| --- | ---: |
| Sesiones generadas por corpus en toda su vida | 8 |
| Peticiones por sesión preparada, incluidas las que no tienen evidencia | 8 |
| Bytes de los mensajes de entrada serializados | 18.000 bytes UTF-8 |
| Unidades de tokens de entrada admitidas por llamada | 8.192 |
| Máximo de tokens de salida solicitados | 1.024 |
| Unidades de admisión de tokens por sesión | 65.536 |
| Unidades de admisión de tokens por corpus en toda su vida | 131.072 |
| Registros fuente por pregunta | 12 |
| Contenido total citado de las fuentes por pregunta | 10.000 bytes UTF-8 |
| Contenido de una sola fuente | 3.000 bytes UTF-8 |
| Turnos anteriores completados que se incluyen | 3 |
| Plazo del proveedor | El plazo configurado, acotado entre 1 y 180 segundos |

Son **unidades de admisión de tokens**, no precios ni una garantía de coste facturado. La admisión reserva de forma atómica las 9.216 unidades antes de la llamada de red. Los valores nativos `prompt_eval_count` y `eval_count` permiten ajustar una respuesta completada y válida a su consumo medido; si faltan, se conserva la reserva completa. Un consumo declarado fuera de los límites admitidos invalida la respuesta. Hay que comprobar aparte si un modelo en la nube admite las opciones de ejecución: los controles del cliente no garantizan la facturación del proveedor. Los presupuestos son privados de cada corpus, no un tope económico de toda la instalación. Preparar de nuevo, reiniciar procesos o agotar plazos no borra el registro. Si se agota, hace falta una decisión del operador o del producto: no hay un reinicio silencioso del presupuesto ni un bucle de reintentos sin límite.

## Implementación y validación

La migración aditiva es `migrate_corpus_answers(connection)`, en `server/memory_platform/corpus_answers.py`, y se ejecuta dentro de la transacción de migración del Store. Conserva los corpus, observaciones, modelos, puertos y credenciales existentes. La admisión y la finalización usan transacciones cortas de PostgreSQL; la llamada al proveedor ocurre después de liberar los bloqueos de la base. La autorización y las fuentes se vuelven a comprobar antes de guardar o devolver cualquier resultado.

`server/memory_platform/tests/test_corpus_answers.py` cubre el transporte y el esquema nativos, los plazos y el 429 con un solo intento, las citas literales, el rechazo de referencias ajenas, la puntuación Unicode, las comprobaciones de consumo, la admisión concurrente real en PostgreSQL, la idempotencia, la persistencia y la recarga, la continuidad, la retirada y la revocación durante la llamada al proveedor, los límites de sesiones, turnos y entrada, y la admisión sin evidencia. El módulo puede ejecutarse con el entorno Docker existente de PostgreSQL temporal y aislado. El transporte se simula con entradas sintéticas; estas pruebas acreditan el protocolo y el almacenamiento, no la calidad ni la latencia de un modelo real.

Antes de activar las respuestas generadas en producción, usa un corpus sintético aislado con el proveedor configurado y compara a mano las afirmaciones respaldadas, las citas correctas, la abstención cuando falta evidencia, la continuidad al seguir preguntando, la latencia, los tokens declarados y las opciones que admite el proveedor. Mantén fijas las preguntas y la evidencia esperada para poder comparar. No uses observaciones privadas de producción como banco de pruebas sintético ni deduzcas calidad de una respuesta HTTP de salud.

## Aceptación sintética observada con un proveedor

El 2026-11-06 la ruta normal del producto superó una prueba real y acotada con el modelo configurado `beam:cloud` y una base PostgreSQL nueva y desechable. Una pregunta principal y otra de seguimiento sin palabras clave devolvieron evidencia estructurada con citas literales; la persistencia, la recarga y la repetición exacta de una petición reutilizaron el resultado guardado. Una primera pregunta sin respaldo no llamó al modelo. La retirada impidió recuperar la respuesta antigua. Las dos llamadas al modelo tardaron juntas 9,042 segundos en esa ejecución concreta; no es una medida de rendimiento ni una garantía general de calidad.

La investigación controlada reprodujo un fallo de continuación anterior: los campos operativos de la respuesta guardada se incluían en el historial del asistente y se copiaban en la respuesta del modelo. La misma fuente, pregunta y referencia funcionaron cuando el historial solo contenía `answer` y `citations`. El historial del producto usa ahora esa proyección; la validación estricta de la respuesta y de las citas sigue activa. Las ejecuciones de diagnóstico fallidas se conservan aparte de la comprobación final superada.

Evidencia: [aceptación normal del producto](roadmap/2026-11-06-functional-parity/testing/live-corpus-result.json), [diagnóstico controlado](roadmap/2026-11-06-functional-parity/testing/live-corpus-diagnostic-result.json) y [procedimiento de validación](roadmap/2026-11-06-functional-parity/testing/live-corpus-validation.md). No se usaron observaciones ni credenciales de producción, ni se cambió ningún ajuste del modelo.

## Códigos de fallo

Un recibo incluye, cuando existe, un `error_code` acotado, nunca el error en bruto del proveedor ni el cuerpo de su respuesta. `corpus_answer_truncated` significa que se alcanzó el límite de salida; reduce la tarea antes de iniciar de forma explícita otra petición. `corpus_answer_citation_invalid` significa que una referencia o una cita no superó la validación. `corpus_answer_invalid` significa que la respuesta no cumple el esquema. `corpus_answer_timeout` conserva la entrega incierta y su reserva; lee el estado con el `request_id` original. `corpus_answer_invalidated` significa que cambió la autorización o el estado de las fuentes fijadas. Ninguno de estos estados vuelve a enviar automáticamente la petición al proveedor.

El resto de códigos:

| Código | Significado |
| --- | --- |
| `corpus_answer_disabled` | HTTP 403: las respuestas generadas están desactivadas en este servidor |
| `corpus_answer_input_budget` | HTTP 422: la pregunta y sus fuentes no caben en los límites de entrada; prepara de nuevo o reduce la selección |
| `corpus_answer_budget_exceeded` | HTTP 409: se ha agotado el presupuesto de admisión de la sesión o del corpus |
| `corpus_answer_incomplete` | El proveedor no terminó una respuesta completa |
| `corpus_answer_usage_invalid` | El consumo declarado queda fuera de los límites admitidos |
| `corpus_answer_cancelled` | La llamada se canceló; la entrega es incierta y la reserva se mantiene |
| `corpus_answer_failed` | El proveedor falló con un código que no es seguro mostrar |

Espera a que termine una respuesta antes de seguir la conversación. Las preguntas distintas admitidas a la vez usan el historial completado que haya en el momento de su admisión, sin inventar un orden entre respuestas sin terminar. La admisión de tokens se limita por corpus; no es una cuota económica de toda la instalación.

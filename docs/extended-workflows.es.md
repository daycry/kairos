[English](extended-workflows.md) · **Español**

# Observaciones, resúmenes de herramientas y trabajo en equipo

El asistente de la instalación rápida permite que un administrador active la extracción automática con independencia de las respuestas generadas. Comprueba la política de captura del proyecto antes de enviar observaciones. Un proveedor de extracción externo recibe el texto de la captura que procesa.

Estos flujos usan los mismos permisos de proyecto, el mismo consentimiento de captura y el mismo almacenamiento duradero en PostgreSQL que el resto de Kairos. No cambian las listas de trabajo privadas ni ascienden a conocimiento validado la información capturada.

## Escribir observaciones

`observation_add(event)` crea un elemento nuevo en la versión 1. El evento es un objeto estructurado con los UUID `event_id` e `item_id`, `project_id`, `session_id`, `agent_id`, `occurred_at` con zona horaria, `event_type`, `version`, `payload` y, de forma opcional, `generate` y `capture`. El `payload` contiene un título y un contenido, y opcionalmente categoría, etiquetas (una lista ordenada de textos), procedencia, evidencia y hechos. Solo se aceptan los campos del esquema MCP publicado. Un evento tiene un máximo de 256 KiB, y también se aplican los límites de cada campo.

`observation_record_event(event)` registra una revisión, una corrección, un evento de sesión o una retirada con el mismo contrato de evento. Para revisar un elemento, conserva su `item_id`, aumenta su versión exactamente en uno y da un UUID de evento nuevo. Para sustituir otro elemento vigente, usa una corrección y `payload.supersedes`. Para retirar un elemento, registra un evento con `event_type: "delete"` y la versión siguiente. Un elemento retirado no puede revivir con otra revisión: recupéralo de la [papelera](integration.es.md#papelera-ver-y-recuperar-lo-retirado).

Genera las identidades del evento y del elemento una sola vez, antes de enviar. Si la entrega es incierta, repite el evento exacto con las mismas identidades y el mismo contenido. Reutilizar el UUID de un evento con otro contenido devuelve un conflicto. Un recibo correcto significa que la aceptación es duradera. Si pediste generación, consulta `event_status(event_id)` y revisa todos los trabajos antes de dar la extracción por terminada. El modelo no puede validar lo que él mismo ha generado; validar exige permiso y evidencia.

Los adaptadores REST aceptan el mismo JSON de evento: `POST /v1/observations` crea una observación y `POST /v1/observations/events` registra los eventos posteriores.

## Observaciones estructuradas

Un evento puede llevar un documento estructurado en `payload.structured`, validado contra un JSON Schema (2020-12) versionado de `docs/contracts/`: `observation.v1` (`type`, `title`, `facts` con un `evidence_quote` literal, `narrative`, `concepts`, `files_read`, `files_modified`) o `session-summary.v1` (`request`, `investigated`, `learned`, `completed`, `next_steps`). El `schema_version` del propio documento elige el esquema; los campos desconocidos se rechazan y cada texto tiene un límite de longitud. Un documento que no cumple es un 422 `invalid_observation` cuyo mensaje da la ruta JSON del primer error y nunca repite contenido. Un evento sin `payload.structured` no se valida y se acepta como antes. Los límites y la validación local están en [integración](integration.es.md) y en los [contratos](contracts/README.es.md).

## Recuperar resúmenes de herramientas

`get_tool_uses(project, session_id?, tool?, limit=20, cursor?)` devuelve los resúmenes vigentes y autorizados de las capturas de uso de herramientas. El tamaño de página es 20 por defecto y 100 como máximo. Cada entrada identifica su evento, elemento, versión, hash canónico, sesión, agente, hora de registro, evento del hook y una referencia de evidencia estable.

En el resumen solo pueden aparecer los campos técnicos `tool`, `status`, `exit_code` y `event`. Se excluyen los argumentos en bruto, la salida en bruto, el texto del detalle y las transcripciones, también cuando la fuente se capturó con consentimiento completo. Las capturas con consentimiento completo que no contienen metadatos técnicos estructurados tienen un resumen vacío. Las notas normales no se tratan como capturas de herramientas. Se excluyen las versiones borradas, sustituidas e históricas de un elemento, aunque sus eventos de auditoría inmutables sigan existiendo.

Usa `next_cursor` mientras `has_more` sea verdadero, conservando los filtros de proyecto, sesión y herramienta. Un cursor no sirve para otra selección. Un recorrido examina como máximo 500 registros de captura vigentes; `scan_limited` señala ese límite. Una página puede venir vacía y con otro cursor cuando un filtro estrecho exige seguir recorriendo. La respuesta tiene además un tope de 240.000 bytes UTF-8; `byte_limited` lo señala y el cursor siguiente continúa antes del registro omitido. `occurred_at` es la hora que declara la fuente; `recorded_at`, la hora en que el servidor lo guardó. El historial de herramientas refleja los eventos capturados con éxito; no puede reconstruir llamadas que un cliente nunca envió.

## Trabajo de equipo compartido

El trabajo privado y el compartido están separados a propósito:

| Flujo | Visibilidad |
| --- | --- |
| `work_state_read` / `work_state_write` | Solo las listas del actor autenticado |
| `team_work_read` / `team_work_write` | Todos los actores con permiso de lectura vigente en el proyecto |

`team_work_write(project, list, fields, request_id, expected_version?)` añade una actualización con autor. `fields` es un objeto de valores escalares. `task` elige una tarea, `status` acepta `todo`, `doing`, `done` o `dropped`, y un valor nulo elimina un campo. Un nombre es un texto literal, nunca una ruta. El equipo puede guardar otros campos escalares, como `owner` o `due`; son datos descriptivos, no reglas de autorización.

Lee la versión vigente antes de cambiar el trabajo compartido. Da `expected_version: 0` para una lista nueva o la versión observada para una actualización. Si otro actor ya la ha cambiado, Kairos devuelve un conflicto: vuelve a leer, revisa y envía una petición nueva. Reutiliza el mismo `request_id` y el contenido exacto en los reintentos de transporte. La identidad de la petición pertenece al actor y al proyecto, mientras que la lista y la versión son comunes a todos. Las lecturas incluyen `updated_by_username` y `updated_with`, quién la editó por última vez y con qué: `{"kind": "session", "name": null}` desde el portal, o la clase y el nombre de la credencial (`oauth`, `ci`, `legacy`); es nulo en una edición anterior a esta versión. El nombre es nulo salvo que la edición sea tuya o administres el proyecto. Los recibos incluyen `updated_by`; la entrada inmutable también conserva su actor. Quien escribe el último no puede hacerse pasar por otro poniendo un campo en el estado.

`team_work_read(project, list?, include_closed=false)` lee las listas compartidas. `team_search(project, query="", limit=20)` hace una búsqueda de texto simple, sin distinguir mayúsculas, en los nombres de las listas y los campos de las tareas abiertas. `team_brief(project, limit=20)` da una vista acotada del trabajo compartido vigente. Son vistas de evidencia, no informes generados ni conocimiento validado. Las tareas terminadas y descartadas se ocultan por defecto. Usa `include_closed` para verlas en una lista concreta.

Una lista que ya no hace falta se archiva desde el portal, o con `POST /v1/projects/{project_id}/team-work/archive` y `{ "list": "release", "expected_version": 3 }` (`work-state/archive` para una propia). Deja de salir en las lecturas, la búsqueda y el resumen, pero no se borra nada: sigue contando en las cuotas. Para verla, pídela por su nombre o usa `include_archived=true` en REST; lleva `archived_at`. Vuelve con `"archived": false`, o al guardar en ella otra tarea.

REST usa `GET /v1/projects/{project_id}/team-work` y `POST` en la misma ruta. El cuerpo del POST es `{ "list": "release", "fields": { "task": "Review sources", "status": "doing" }, "request_id": "stable-request-id", "expected_version": 0 }`.

Escribir exige permisos vigentes de lectura y escritura en el proyecto y la captura activada. Leer exige permiso de lectura. Se vuelven a comprobar las claves revocadas, los usuarios deshabilitados y los permisos retirados; las filas de autorización existentes quedan bloqueadas hasta que termina la transacción. Ninguna lista privada se copia automáticamente al trabajo compartido.

Las cuotas compartidas de un proyecto son 100 listas, 10.000 entradas de actualización y 8 MiB de recibos. Cada entrada tiene como máximo 16 KiB, y cada lista, 500 tareas y 128 KiB de estado. La salida de lectura y búsqueda se limita a 240.000 bytes UTF-8 e indica `truncated`. Si está truncada, pide una lista por su nombre o reduce la búsqueda. Las cuotas fallan de forma explícita; Kairos no descarta trabajo antiguo en silencio.

## Migración y pruebas

La migración aditiva extendida solo crea las tablas del trabajo compartido y un índice; no reescribe observaciones, no elimina listas privadas ni cambia permisos de proyecto. Ejecútala con la transacción de migración y el bloqueo asesor habituales del Store. Al volver a una aplicación anterior, estas tablas pueden quedarse; borrarlas destruiría el trabajo compartido y no es un procedimiento de recuperación.

Desde la raíz del repositorio, el objetivo de pruebas con PostgreSQL aislado es:

```sh
docker build --no-cache --target test -f server/memory_platform/Dockerfile -t kairos-memory-tests .
```

Para pruebas concretas contra una base PostgreSQL desechable, pon en `MEMORY_TEST_DSN` esa base de pruebas y ejecuta:

```sh
PYTHONPATH=server python -m unittest memory_platform.tests.test_extended_tools memory_platform.tests.test_extended_gateway -v
```

Sin `MEMORY_TEST_DSN`, los casos de integración se omiten. Ese resultado no acredita la base de datos. No apuntes nunca la suite a la base del producto. Las pruebas cubren el uso compartido entre actores y las carreras, la separación de lo privado, los reintentos exactos, las versiones obsoletas, la revocación de permisos, el rechazo por política, la retirada, los resúmenes acotados, los límites UTF-8 y la igualdad de los recibos por HTTP y MCP.

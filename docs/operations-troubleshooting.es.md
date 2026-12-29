[English](operations-troubleshooting.md) · **Español**

# Resolver problemas

Busca el síntoma, mira qué significa y haz lo que dice la última columna. Los mensajes del instalador y de los despliegues están en [actualizar](operations-upgrade.es.md#códigos-de-salida), y los de las copias, en [copias](operations-backup.es.md#códigos-de-error).

## Por dónde empezar

```sh
docker compose ps -a
docker compose logs --tail 100 memory-api memory-worker
python scripts/diagnose-deployment.py
```

La última orden es solo para el despliegue avanzado. Reúne el estado y los últimos registros sin cambiar nada. **Revisa su salida antes de compartirla.**

| Síntoma | Causa habitual | Qué hacer |
|---|---|---|
| El portal no abre | `memory-web` o el proxy HTTPS | Prueba `http://127.0.0.1:5173/health/live` en el servidor. Si responde, el problema está en tu proxy |
| Nadie puede entrar con Google | Google no configurado o sin salida | Mira el aviso del portal y la [salida hacia Google](operations-access.es.md#salida-hacia-google) |
| Una persona no puede entrar | No tiene usuario, está deshabilitada o su cuenta no está vinculada | `list-identities`, y después `link-identity` o una invitación ([identidad](identity.es.md)) |
| Lo guardado no aparece en la búsqueda | El trabajador no avanza | [Cola atascada](operations-monitoring.es.md#cola-atascada) |
| La búsqueda encuentra palabras pero no significados | Ollama no responde o falta el modelo | [Conectar con Ollama](operations-tuning.es.md#conectar-con-ollama) |
| Un agente no guarda nada | Captura desactivada en el proyecto, o cola en el equipo | Política del proyecto en **Proyecto → Captura**, y `kairos-mem doctor --online` en el equipo |
| `memory-worker` en `unhealthy` | No llega a la base o el bucle se paró | [Healthchecks](operations-monitoring.es.md#healthchecks-de-los-servicios) |
| Todos reciben 429 | La API ve la IP del proxy | [IP del cliente](operations-access.es.md#si-todos-reciben-429-a-la-vez) |
| `migrate` falla a los 5 s | Otra sesión o una copia usa las tablas | [Si la migración falla](operations-upgrade.es.md#si-la-migración-falla) |
| La base parece vacía | Otro nombre de proyecto o de volumen | **No configures nada.** Para los servicios y comprueba qué volúmenes usan |

## Respuestas de acceso

| Respuesta | Código | Qué significa | Qué hacer |
|---|---|---|---|
| 401 | `unauthorized` | Falta la credencial, o la clave o la sesión está revocada, caducada o es de una cuenta deshabilitada. No dice cuál | Prueba con otra clave o vuelve a entrar |
| 403 | `forbidden` | La credencial no puede hacer eso, o la petición viene de una dirección web no admitida | Revisa los permisos y `MEMORY_ALLOWED_ORIGINS` |
| 403 | `capture_disabled` | El proyecto tiene la captura desactivada | Cambia la política del proyecto si procede |
| 403 | `invitation_invalid` | La invitación está usada, revocada, caducada o ya no es válida | Crea otra |
| 404 | `not_found` | No existe, o la credencial no puede verlo | Comprueba el proyecto y los permisos |
| 409 | `conflict` | El cambio no es posible en ese estado: el último administrador, una clave ya rotada… | Lee el mensaje |
| 409 | `project_owner` | Quieres quitar permisos al dueño de un proyecto | Transfiere antes el proyecto |
| 410 | `password_auth_removed`, `use_invitation` | El cliente usa contraseñas o altas directas, que ya no existen | Entra con Google; invita con un enlace |
| 409 | `reconnect_required` | El token de una aplicación no se rota | Vuelve a conectar la aplicación |
| 422 | `invalid_key_expiry` | Falta `ttl_days` al crear un token, no es 90, 180 ni 365, o la petición lleva `expires_at` | Envía `ttl_days` y quita `expires_at` |
| 422 | `invalid_level` | Los permisos de un token no son exactamente los de un nivel | Envía los de [un nivel](identity.es.md) |
| 422 | `invalid_request`, `invalid_grants`, `invalid_user_update`, `invalid_email` | Los datos no cumplen el contrato | Corrige la petición |

## Respuestas 429

Todas llevan `Retry-After` con los segundos de espera. `kairos-mem` conserva las entradas, y su sincronización en segundo plano espera sola. Un `kairos-mem sync` lanzado a mano no espera; `kairos-mem doctor` enseña cuántas esperan.

| Código | Qué significa | Qué hacer |
|---|---|---|
| `rate_limited` | Demasiadas peticiones, demasiados accesos, una escritura grande cuando ya hay otra o demasiadas lecturas lentas de un usuario a la vez (las dos últimas, `Retry-After: 2`) | Reduce el ritmo. Un programa que no termina de leer una respuesta conserva uno de los turnos de su usuario hasta que cierra la conexión. Si el registro tiene `quota_save_deferred`, mira PostgreSQL |
| `quota_exceeded` | La clave gastó sus escrituras del día. Las lecturas siguen | Espera a las 00:00 UTC o da a la clave [límites propios](operations-access.es.md#dar-límites-propios-a-una-clave) |
| `too_many_codes` | Cinco códigos erróneos de un equipo sin navegador en 15 minutos | Espera lo que dice la página, 15 minutos como mucho. No se detiene nada más |
| `too_many_streams` | Demasiadas pestañas o flujos de actividad abiertos | Cierra los que sobren. Cada uno libera su sitio en 30 s |

El registro anota cada rechazo como `limit_rejected`, con el `key_id` o el `user_id`, como mucho una vez por minuto. La métrica es `kairos_limit_rejections_total`.

**Durante una espera larga** la cola de cada equipo sigue llenándose, y tiene un tope de 200 capturas y 8 MiB. Las que no caben se pierden y se cuentan como `capture_queue_full`. No esperes un día entero: sube la cuota de esa clave.

## Respuestas 503

| Código | Qué significa | Qué hacer |
|---|---|---|
| `store_busy` | Todas las conexiones con la base están ocupadas, o alguien está cambiando lo mismo en ese momento | Repite en unos segundos. Si persiste, busca [consultas lentas](operations-tuning.es.md#conexiones-y-plazos-de-la-base) antes de subir el número de conexiones |
| `store_timeout` | Una consulta superó su plazo, o una escritura esperó 2 segundos a un [`erase-text`](operations-erase.es.md) en curso | Si alguien está borrando, repite la petición. Si no, mira qué consulta es antes de subir el plazo |
| `service_unavailable` | La base no responde, u otro fallo no previsto | `memory-postgres` y su espacio en disco. Si está sana, busca `unhandled_exception` por `request_id` |
| `not_ready` | Lo da `/health/ready` cuando no puede usar la base | `memory-postgres` y la fase `migrate` |
| `google_unavailable`, `oidc_not_configured` | Google no responde, o el servidor no tiene cliente de Google | [Salida hacia Google](operations-access.es.md#salida-hacia-google) o [identidad](identity.es.md) |

Una búsqueda en la que solo falla una capa responde 200 con `partial`. No es una caída.

## Trabajos fallidos

Cada escritura deja trabajos que el servidor hace después. El administrador global los ve en el portal, en **Diagnóstico → Operaciones**. Quien no lo es, y tiene `write` en el proyecto, ve la causa en **Inicio → Avisos**, con **Ver la causa**, y reintenta desde ahí. Las memorias están guardadas aunque su trabajo falle: solo falta indexarlas.

| Código | Qué significa | Qué hacer |
|---|---|---|
| `provider_unavailable`, `provider_transport`, `provider_timeout` | Ollama no respondió, o no a tiempo | Comprueba Ollama y [sus plazos](operations-tuning.es.md#el-trabajador-y-sus-reintentos) |
| `provider_rejected`, `provider_rate_limited` | Ollama rechazó la petición | Comprueba que el modelo está descargado (`ollama list`) y, si es de nube, su sesión |
| `provider_invalid_json`, `embedding_invalid`, `embedding_unverified`, `extraction_invalid` | El modelo contestó algo que no sirve | Comprueba el modelo configurado |
| `provider_error` | Error no previsto al procesarlo | Registros de `memory-worker` |
| `embedding_empty_input` | No hay texto que indexar | Nada |
| `extraction_disabled` | La extracción está apagada | Nada, o [actívala](operations-tuning.es.md#servidor-sin-modelo-de-lenguaje) |
| `superseded` | Hay una versión más nueva | Nada |
| `attempts_exhausted` | El trabajador se perdió en cada intento | Mira si `memory-worker` se reinicia o se queda sin memoria, y reintenta |
| `store_error` | La base dio un error al guardar | Registros de `memory-worker` y de `memory-postgres` |
| `destination_retired`, `unsupported_destination` | Trabajo de una versión antigua | Nada |

Corrige primero la causa. Después pulsa **Reintentar** en la tarjeta de la operación o en el aviso de Inicio, o `POST /v1/jobs/{id}/retry`. El aviso de Inicio reintenta hasta 50 cada vez, con [una sola petición](integration.es.md#reintentar-varios-trabajos-con-una-petición). Para muchos documentos a la vez usa [`backfill-chunks --retry-failed`](operations-tuning.es.md#rellenar-los-fragmentos-que-faltan).

**«Por conciliar» no es lo mismo que «Fallido».** El destino puede haber recibido el contenido. Pulsa **Conciliar resultado**, que lo comprueba antes de volver a enviar.

## Envíos con resultado incierto

Si se corta la conexión al enviar, puede que el servidor lo haya guardado. El cliente lo resuelve solo: pregunta por el identificador del evento y lo reenvía si hace falta.

- No borres la cola del equipo ni crees el mismo contenido con otro identificador: duplicarías memorias.
- No publiques otra copia de un documento porque tarde en indexarse. Consulta antes su estado con `document_status`.
- Si haces una integración propia, sigue el [contrato de integración](integration.es.md).

## Redacción en rutas de escritura

Antes de guardar, Kairos busca secretos en el texto. En las capturas los oculta; en documentos, listas de trabajo y corpus rechaza la petición.

| Método | Ruta | Campos de texto persistidos | Comportamiento ante secretos |
| --- | --- | --- | --- |
| `POST` | `/v1/events` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacta contenido libre, etiquetas y evidencias, y retira hechos sensibles (202, `redacted`). Rechaza metadatos o fuentes validadas sensibles (422 `sensitive_source_requires_review`). JSON que no se puede escanear: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/observations` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacta contenido libre, etiquetas y evidencias, y retira hechos sensibles (202, `redacted`). Rechaza metadatos o fuentes validadas sensibles (422 `sensitive_source_requires_review`). JSON que no se puede escanear: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/observations/events` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacta contenido libre, etiquetas y evidencias, y retira hechos sensibles (202, `redacted`). Rechaza metadatos o fuentes validadas sensibles (422 `sensitive_source_requires_review`). JSON que no se puede escanear: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/documents` | `title`, `content`, `category`, `tags`, `source`, `validation.evidence`, `validation.validated_by` | Rechaza (422 `sensitive_source_requires_review`). JSON que no se puede escanear: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/work-state` | `list`, `request_id`, nombres y valores de `fields` | Redacta valores numéricos y booleanos con nombre sensible. Rechaza texto sensible (422 `invalid_agent_input`). JSON que no se puede escanear en `list`, `request_id` o un nombre o valor de `fields`: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/team-work` | `list`, `request_id`, nombres y valores de `fields` | Redacta valores numéricos y booleanos con nombre sensible. Rechaza texto sensible (422 `invalid_agent_input`). JSON que no se puede escanear en `list`, `request_id` o un nombre o valor de `fields`: 422 `invalid_capture_text` o `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/corpora` | `name`, `description`, filtro `query`, `types`, `concepts`, `files`, `date_start`, `date_end` | Rechaza (422 `invalid_agent_input`). JSON que no se puede escanear: 422 `invalid_capture_text`, o `capture_tree_too_large` en los filtros `types`, `concepts` y `files` (hasta 8.000 B). |
| `POST` | `/v1/projects/{project_id}/corpora/{name:path}/query` | `question` y resultado léxico derivado | Rechaza (422 `invalid_agent_input`). JSON que no se puede escanear en `question` (hasta 4.000 B): 422 `invalid_capture_text`, o `capture_tree_too_large` si el corte del intérprete cabe en ese tamaño. |
| `POST` | `/v1/projects/{project_id}/corpora/{name:path}/answers` | `question`, `request_id`, respuesta y citas generadas | Rechaza entrada (422 `invalid_agent_input`; JSON que no se puede escanear en `question`, como en `query`), respuesta (`corpus_answer_invalid`) o cita (`corpus_answer_citation_invalid`). Una respuesta o cita que no se puede escanear cuenta como sensible. |
| `POST` | `/v1/projects` | `id`, `title` | Rechaza (422 `invalid_request`), también si el JSON no se puede escanear. |
| `POST` | `/v1/keys` | `name` | Rechaza (422 `invalid_request`), también si el JSON no se puede escanear. |
| `POST` | `/oauth/register` | `client_name`, `redirect_uris` | Rechaza (400 `invalid_client_metadata`), también si el JSON no se puede escanear. |
| `POST` | `/v1/generation/requests` | `model`, `endpoint` | Rechaza (422 `invalid_generation_model` o `invalid_generation_endpoint`), también una cadena larga sin separadores en `model`. |

## Textos rechazados por privacidad

| Código (siempre 422) | Qué significa | Qué hacer |
|---|---|---|
| `sensitive_source_requires_review`, `invalid_agent_input` (con `requires privacy review`) | El texto parece contener un secreto | Quítalo y repite. Si era una clave real, cámbiala también en su origen |
| `invalid_private_block` | Hay una etiqueta `<private>` mal escrita o un cierre suelto | Corrige la etiqueta |
| `invalid_private_key_block`, `invalid_secret_assignment` | Hay una clave privada o un secreto con un formato incompleto | Quita ese fragmento |
| `invalid_capture_text`, `capture_tree_too_large` | El texto lleva JSON que no se puede revisar: demasiado anidado o con números enormes | Simplifícalo o guárdalo como texto resumido |
| `redaction_budget_exceeded` | Revisar el texto cuesta demasiado | Divídelo o acórtalo |

Un rechazo no guarda nada ni gasta cuota. Un `<private>` sin cerrar oculta todo lo que sigue en esa captura. En `structured`, los **nombres** de los campos y los números siguen visibles: no pongas ahí datos privados. La lista de formatos reconocidos está en [configuración](configuration.es.md).

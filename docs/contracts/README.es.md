[English](README.md) · **Español**

# Contratos

El stack de Docker del paquete rápido expone los mismos contratos MCP y REST a través del portal. El asistente inicial solo se ocupa de la instalación. Su endpoint temporal de alta no es una API para integrar clientes.

| Fichero | Qué es |
|---|---|
| `memory-platform.openapi.json` | OpenAPI de la API REST, exportado por `scripts/export-contracts.py` |
| `kairos-mcp.json` | Las 34 herramientas MCP con sus esquemas de entrada y las extensiones `x-kairos-*`, exportadas por el mismo script |
| `mcp-tool-permissions.json` | El permiso de proyecto que pide cada una de las 34 herramientas (`read`, `write`, `publish`, `validate`; `none` para una herramienta sin proyecto), leído del código del servidor y exportado por el mismo script; un permiso que depende de los argumentos es una entrada `conditional` con su `when`. `kairos-mem` lo compara con `key.scopes` y `capabilities` de `/v1/auth/me` |
| `mcp-write-tools.json` | Nombres ordenados que `memory_platform.limits.MCP_TOOL_CLASSES` clasifica como escrituras para el ritmo y la cuota |
| `fixtures/kairos-mem/index.json` y los ficheros que lista | Eventos de referencia que pertenecen a `daycry/kairos-mem`, fijados por commit y SHA-256 |
| `fixtures/extracted-memory.json` | Qué cambios de una memoria conservan lo que Kairos extrajo de ella y cuáles lo retiran: casos que comparten el servidor y el portal |
| `fixtures/mcp-refusals.json` | La respuesta de una herramienta rechazada con `forbidden` y con `capture_disabled`, con el código en `_meta` y sin él, como la da la 0.7.0. Una prueba los compara con los dos servidores MCP |
| `redaction-cases.json` | Entradas de privacidad compartidas y la salida saneada que se espera |
| `privacy-budget-cases.json` | Textos anidados en capas de JSON, y si la redacción los acepta o los rechaza porque leerlos cuesta demasiado |
| `observation.v1.schema.json` | JSON Schema 2020-12 de una observación estructurada |
| `session-summary.v1.schema.json` | JSON Schema 2020-12 de un resumen de sesión estructurado |
| `session-journal.v1.schema.json` | JSON Schema 2020-12 del diario que `kairos-mem` envía en `payload.content` al terminar una sesión: la lista cerrada de campos que el servidor admite |
| `examples/<schema>/valid/`, `examples/<schema>/invalid/` | Ejemplos que el esquema correspondiente debe aceptar / rechazar |
| `kairos-oauth-clients.md`, `kairos-oauth-clients.examples.json` | Cómo obtiene y usa un token OAuth `kairos-mem`, el único cliente propio, con ejemplos comprobados contra el servidor |

Los cuatro primeros se generan: no los edites a mano. Los esquemas y los ejemplos se escriben a mano y tienen versión: un cambio incompatible recibe un nombre nuevo (`observation.v2`), nunca una edición de `v1`.

## Copiar los contratos desde Kairos

Fija un commit de Kairos y copia los cuatro contratos JSON generados junto con `redaction-cases.json`. Incluye los esquemas versionados y los ejemplos si validas eventos estructurados. Anota en el repositorio que los consume el commit y el SHA-256 de cada fichero. Usa la lista de escrituras para los límites y el mapa de permisos para la autorización. Ejecuta `python scripts/export-contracts.py --check` en el checkout de Kairos para detectar diferencias.

### Stack de integración de la release

Descarga el artefacto de Actions **kairos-it-stack** de la ejecución correcta de `publish-images.yml` para la release elegida. Comprueba que su SHA coincide con el commit previsto del workflow. Todos los trabajos usan esa revisión. El workflow prueba las imágenes del ZIP de la release antes de publicarlas y después genera el mismo stack con los digests del trabajo de publicación. El artefacto solo existe si la prueba pasó y las imágenes publicadas son las probadas. Este stack no incluye la imagen `inference`: el workflow la arranca aparte y le pide un embedding. El archivo contiene `kairos-it.json` (sustituto de embeddings e imágenes del registro fijadas por digest), `digests.txt`, `scripts/kairos-it.py`, `docs/contracts/kairos-mcp.json` y `SHA256SUMS`. Conserva juntos esas rutas y esos bytes en el repositorio externo.

Desde la raíz descomprimida ejecuta `sha256sum --check SHA256SUMS`. Anota en el repositorio consumidor el identificador de la ejecución, el commit y `sha256sum SHA256SUMS`, y compara con ese valor de confianza en las comprobaciones posteriores. Una suma dentro del propio archivo no puede acreditar su origen. Usa un proyecto de Compose nuevo y completa el alta inicial como hace el workflow. En el contenedor de la API crea un proyecto de pruebas dedicado con `python -m memory_platform.admin kairos-it-provision --project kairos-ci --credential-file /tmp/kairos-it.key`. La API monta `/tmp` como tmpfs. En el equipo de pruebas, lee la clave con `exec` y redirígela directamente a un fichero privado nuevo. Mantén la redirección para que la clave no se imprima.

```bash
(
  set -eu
  umask 077
  key=$(mktemp)
  trap 'rm -f "$key"' EXIT
  docker compose exec -T memory-api cat /tmp/kairos-it.key > "$key"
  docker compose exec -T memory-api rm -f /tmp/kairos-it.key
  python scripts/kairos-it.py --base-url http://127.0.0.1:15173 --project kairos-ci --credential-file "$key"
)
```

Usa HTTPS fuera de loopback. La sonda comprueba el orden de las herramientas además de sus definiciones.

En un stack que vayas a conservar, detén la sonda y ejecuta `python -m memory_platform.admin kairos-it-retire --project kairos-ci` en el contenedor de la API. En una sola transacción elimina la clave de servicio creada, sus permisos, el actor, las observaciones sintéticas, las versiones, los trabajos, los embeddings y el proyecto. Los registros de auditoría se conservan. Un proyecto normal o unos eventos ajenos provocan el rechazo. Borra los ficheros de clave en las dos máquinas, también cuando hayan pasado las dos horas de su caducidad. La CI destruye en su lugar sus volúmenes aislados. No guardes nunca credenciales en un repositorio.

### Eventos de referencia y cobertura del servidor

Los cinco eventos son sintéticos y salen de entradas fijas. Sus identificadores son deterministas.

| Fichero | Qué es |
|---|---|
| `session-summary.remember.json` | Una sesión terminada: `event_type: summary`, `category: agent-session`, `structured` con `session-summary.v1` |
| `session-full.remember.json` | Una sesión con todos los campos que el servidor admite en su diario |
| `session-changed.remember.json` | La misma sesión tras un cambio local: el mismo `item_id`, `version: 2` y un `event_id` nuevo |
| `milestone.remember.json` | Un hito de custom-agents guardado con `memory save`: `category`, una etiqueta de la iniciativa y un `fact` que cita literalmente el `content` |
| `forget.remember.json` | El olvido de la sesión ya enviada: `event_type: delete`, el mismo `item_id`, la versión siguiente y sin texto |

`daycry/kairos-mem` es dueño de `contracts/events/v1/`. El servidor copia sus dos README y los cinco ficheros originales `{tool, arguments: {event}}` en `fixtures/kairos-mem/`. El índice que los acompaña guarda el commit de origen y el SHA-256 de cada fichero en bruto, así que se conservan tal como vinieron. Al actualizar, extrae los blobs de ese commit sin convertir los fines de línea. Desde `docs/contracts/` comprueba las copias con este código.

```python
import hashlib, json
from pathlib import Path

folder = Path("fixtures/kairos-mem")
for name, expected in json.loads((folder / "index.json").read_bytes())["sha256"].items():
    if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Capture mismatch in {name}")
```

Desde `server/`, con el paquete MCP disponible, ejecuta `python -m unittest memory_platform.tests.test_capture_fixtures`. Las pruebas comprueban que el MCP reenvía los eventos sin cambios y que la ingesta los valida. Con un `MEMORY_TEST_DSN` aislado reasignan el proyecto y los UUID, recalculan la huella de la sesión y reproducen el resumen, la actualización, el hito y el borrado en PostgreSQL. Para los resúmenes estructurados `agent-session` en `SessionEnd`, el cliente v1 calcula el hash de `{projectId, runtime, session, payload}` y envía un journal con un conjunto cerrado de campos. Los demás hooks conservan la huella original y las reglas del resumen plano.

Las entradas sintéticas del servidor cubren los reintentos por ritmo y cuota, los siete casos de redacción S01, la captura completa y los acuses perdidos. La sonda del ciclo de vida comprueba que el bloque privado en bruto se rechaza, lo quita antes de calcular la huella, envía dos veces el mismo evento y comprueba que queda una sola versión guardada. `kairos-mem` cubre la cola persistente del cliente, lo que se guarda en disco, el reinicio, los hooks nativos y `doctor`. Su sincronización en segundo plano no reintenta antes del plazo; un `kairos-mem sync` lanzado a mano no lo espera. La opción `--roundtrip` del despliegue escribe y encuentra una observación a través de kairos-mcp.

## Observaciones estructuradas

Un cliente que quiera que el servidor compruebe una observación pone el documento en `payload.structured` del evento que envía a `POST /v1/observations` (o a la herramienta `observation_add`). El documento lleva su propio `schema_version`, que elige el esquema. Si no cumple, la respuesta es un 422 `invalid_observation` con la ruta JSON del primer error y sin contenido. Un evento sin `payload.structured` no se valida. Los límites están en los ficheros de esquema (`maxLength`, `maxItems`), y [integración](../integration.es.md#observaciones-estructuradas-con-esquema-versionado) los recoge.

## Validar un documento en local

```bash
python -c "import json,sys,jsonschema;s=json.load(open('docs/contracts/observation.v1.schema.json',encoding='utf-8'));jsonschema.Draft202012Validator(s).validate(json.load(open(sys.argv[1],encoding='utf-8')))" my-observation.json
python -m unittest discover -s scripts/tests -p test_contract_examples.py
```

El segundo comando comprueba cada ejemplo con `jsonschema`, un validador que no comparte código con el servidor; la prueba del propio servidor pasa los mismos ejemplos por su módulo.

[English](operations-erase.md) · **Español**

# Borrar un texto de verdad

**Retirar** esconde una memoria, pero su texto sigue en la base de datos, sin plazo: quien lee el proyecto ve sus versiones en el historial, y quien escribe en él puede [recuperarla desde la papelera](integration.es.md#papelera-ver-y-recuperar-lo-retirado). `erase-text` quita el texto y todo lo que Kairos hizo con él. Úsalo cuando se guardó por error un secreto o un dato personal.

**Si era un secreto, cámbialo ya, antes que nada.** Borrarlo aquí no se lo quita a quien ya lo haya visto.

`erase-text` es una orden de consola: no hay botón en el portal, ruta HTTP ni herramienta MCP. En el despliegue avanzado:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text <opciones>
```

En el paquete rápido (con el ZIP, omite `-f kairos-compose.yaml`):

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin erase-text <opciones>
```

Si tu proyecto no se llama `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe su nombre detrás de `-p` (`docker compose ls` lo enseña). Con otro nombre borrarías en otra instalación.

## Elige qué borrar

| Opciones | Qué borra |
|---|---|
| `--project P --memory ID` | Todas las versiones de una memoria |
| `--project P --memory ID --version N` | Esa versión y sus copias: las que se recuperaron de la papelera a partir de ella (o de las que ella se recuperó), la retirada puesta encima de cualquiera de ellas, que puede llevar el título, y, si la extrajo Kairos, las que tengan el mismo texto. Si alcanza la actual, la memoria queda además retirada y sale de la papelera |
| `--event ID` | La versión de la memoria que escribió ese evento, con sus copias recuperadas de la papelera y las retiradas puestas encima |
| `--project P --document ID` | Todas las versiones de un documento |
| `--project P --whole-project` | Todos los textos del proyecto, sus listas de trabajo y sus colecciones de conocimiento. El proyecto y sus miembros se quedan |

El identificador de una memoria es la tercera parte de la `ref` que devuelve `search`: `episodic:<proyecto>:<identificador>:<versión>`. El de un documento está en el mismo sitio de `documental:…`.

Lo que se extrajo de una memoria se va con ella. Con `--version N`, también lo que se extrajo de una versión **anterior**: esa extracción pudo leer una posterior, y Kairos no puede saberlo.

**Lo que escribió una persona solo se borra si lo nombras.** Si alguien editó una memoria extraída, su versión conserva el texto y la respuesta la nombra en `not_included`. Si solo la validó, sin cambiar el texto, no es suya: se borra también. `--whole-project` sí borra todo.

**La versión que alguien editó queda retirada con su origen y no se recupera con el mismo identificador.** Si quieres conservarla, guárdala como memoria nueva antes de confirmar.

**Para borrar algo de la papelera usa `--memory` sin `--version`.** El `version` que da la papelera es el de la retirada, que solo es el aviso: borrarlo deja el texto en la versión anterior, a la vista en el historial. El ensayo y el resultado lo dicen entonces con `warning`, y `text_left` da la versión que conserva el texto.

## Bórralo

1. **Evita que vuelva.** Si lo envió la captura automática, corrige su origen o pon la captura del proyecto en `off`. Comprueba que la API y el worker son de esta versión: [uno anterior a la 0.10.0](#con-una-versión-anterior-de-kairos) puede recuperarlo.
2. **Busca todas las copias.** La orden no busca el texto en otras memorias. Esta da todas las memorias y documentos que lo tienen, con sus versiones antiguas, retiradas y sustituidas, que `search` no enseña. Escribe solo un trozo del texto, porque la orden se queda en el historial de tu consola. **El trozo solo puede tener letras y números**: con comillas, saltos de línea, `\` o `$` la orden puede dar cero filas aunque el texto esté, y entonces cero filas no prueba nada.

   ```sh
   docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT 'memory' AS kind, item_id AS id, version FROM memory.item_versions WHERE project_id = 'mi-proyecto' AND body::text ILIKE '%trozo%' UNION ALL SELECT 'document', document_id, version FROM memory.document_versions WHERE project_id = 'mi-proyecto' AND body::text ILIKE '%trozo%'"
   ```

   En el paquete rápido, empiézala por `docker compose -p kairos -f kairos-compose.yaml exec`. Sin acceso a la base, `GET /v1/history?project_id=mi-proyecto&q=…` también ve esas versiones, pero solo busca en los **títulos** de las memorias.
3. **Ensaya.** Sin `--confirm` no cambia nada:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project mi-proyecto --memory 6f1d0c52-0000-4000-8000-000000000001
   ```

4. **Lee la respuesta.** Tiene recuentos e identificadores, nunca el texto:

   | Campo | Significado |
   |---|---|
   | `status` | `dry_run` (ensayo), `erased` (borrado) o `nothing_to_erase` (no hay nada que borrar) |
   | `rows` | Filas de cada tabla que cambiarán |
   | `memories` | Versiones que se borrarán. `withdrawn`: la memoria dejará de estar disponible. `extracted`: la hizo Kairos a partir del texto que borras |
   | `events`, `documents` | Sus identificadores. Cada lista enseña como mucho 200; `rows` siempre tiene la cuenta completa |
   | `erased_whole` | Respuestas y consultas de colecciones de conocimiento que mezclan varias memorias. No se puede separar la parte borrada, así que se van enteras |
   | `not_included` | Lo que se queda y puede tener el mismo texto, de todas las memorias de `memories`: `versions` (`extracted: false`: la escribió una persona), las memorias que sustituyeron (`replaced`) o que las sustituyeron (`replaced_by`), y aquella de la que se extrajo |
   | `statistics` | Solo al borrar. `refreshed`, o `failed` si PostgreSQL puede conservar aún [muestras del texto](#lo-que-postgresql-aún-conserva) |
   | `vacuum` | La orden del [último paso](#lo-que-postgresql-aún-conserva) |

5. **Mira `not_included`.** Ensaya y borra uno a uno los que tengan el texto.
6. **Confirma.** Di quién eres y por qué. `--as` es el nombre de un administrador general activo:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project mi-proyecto --memory 6f1d0c52-0000-4000-8000-000000000001 --confirm --as ana --reason "Dato personal guardado por error"
   ```

   **No se puede deshacer.** Lo hace todo o no hace nada. No escribas en `--reason` lo que estás borrando: la auditoría lo guarda.
7. **Repite la búsqueda del paso 2**, que no debe dar filas, y haz el [último paso](#lo-que-postgresql-aún-conserva).

Si falla, escribe `erase_text_failed: <código>` y no se ha borrado nada:

| Código | Qué hacer |
|---|---|
| `not_found` | Revisa el proyecto, el identificador y la versión |
| `operator_unknown` | `--as` tiene que ser un administrador general activo |
| `invalid_reason` | Escribe entre 3 y 300 caracteres, sin nada que parezca un secreto. Si repite una palabra poco común del texto, dilo de otra forma |
| `erase_busy` | Algo está escribiendo en el proyecto. Repítelo dentro de un rato |
| `erase_incomplete` | Una tabla aún tenía el texto, así que se deshizo todo. Para la API y el worker y repítelo |

Mientras trabaja, las escrituras de ese proyecto esperan como mucho 2 segundos. Después reciben un 503 `store_timeout`, que el cliente tiene que repetir, para que los demás proyectos sigan. `prune-tables` u otro borrado se pueden cancelar igual: repítelos. No lances mientras una actualización ni un `VACUUM FULL`: esperan a que el borrado termine, y lo que venga después los espera a ellos. **Para `--whole-project`, para antes `memory-api` y `memory-worker`**: en un proyecto grande puede tardar minutos. Si usas `memory-alerts`, páralo también, o avisará de un fallo. En el paquete rápido, con la API parada, escribe `run --rm --no-deps --entrypoint python memory-api` en lugar de `exec memory-api python`.

### Con una versión anterior de Kairos

Un worker o una API anteriores a la 0.10.0 no saben que un texto se borró y pueden volver a guardarlo. No borres mientras haya uno en marcha, por ejemplo a mitad de una actualización. Si vuelves a la 0.9.0 después de borrar, no reenvíes los eventos de lo borrado ni extraigas otra vez sus orígenes, y repite la búsqueda del paso 2 cuando regreses.

La 0.10.0 borra el texto, pero no conoce los [recuentos de uso](#qué-se-conserva), y ni ella ni la 0.11.0 conocen la cola de revisión. Se van al actualizar otra vez.

La 0.11.0 y las anteriores no conocen la papelera. Si vuelves a una de ellas, **borra con `--memory`**: su `--version` y su `--event` no siguen las copias recuperadas ni la retirada, aunque las nombran en `not_included`. Si ya borraste allí con `--version`, al actualizar repite el borrado con `--memory` y sin `--version`.

## Qué se conserva

- **Los identificadores**: del proyecto, la memoria, sus versiones, el evento, la sesión y el agente, con sus fechas. En lugar del texto hay un aviso: «Texto borrado / Text erased».
- **El identificador del evento**, para que un programa que lo reenvíe no vuelva a guardarlo. Recibe un recibo normal con `erased: true`. `prune-tables` nunca borra estos eventos.
- **Una memoria o un documento borrados quedan cerrados**: no admiten versiones nuevas. Para escribir de lo mismo, crea otra.
- **La auditoría**: una fila `text.erased` con quién, cuándo, qué identificadores, cuántas filas y el motivo. No guarda el texto ni un hash suyo. [`prune-tables`](operations-tuning.es.md#borrar-datos-antiguos-prune-tables) la borra a los 365 días.
- **Los recuentos de uso, no**: cuántas veces se inyectó, citó y abrió cada memoria se borra con ella, y lo que llegue después no cuenta. Se quedan si solo borras una versión antigua de una memoria que sigue. `--whole-project` borra también los recibos de los lotes; uno que llegue después solo tiene un identificador y una fecha, y se va a los 90 días.
- **Su entrada en la [cola de revisión](integration.es.md#archivar-lo-que-nadie-usa), no**: se va con la memoria.
- **Los nombres que alguien eligió**: los de sesiones, agentes y peticiones. Con `--whole-project`, también los ajustes del proyecto.
- **El nombre, la descripción y los filtros de una colección de conocimiento, y las listas de trabajo**, salvo que borres el proyecto entero.

## Dónde sigue estando el texto

Kairos no puede borrar estos sitios. Revísalos uno a uno:

- **Las copias de seguridad anteriores**, incluidas las `kairos-before-*`, las externas y las copias de volúmenes. Bórralas o deja que caduquen. Una copia que se estuviera haciendo durante el borrado también lo tiene. **Si restauras una a mano, o una del paquete rápido, el texto vuelve**: repite el borrado. La [restauración con una orden](operations-backup.es.md#restaurar-y-poner-en-servicio-con-una-orden) repite por sí sola los que conoce la base en uso. Guarda la respuesta de la orden fuera de Kairos, porque la auditoría restaurada no la tendrá.
- **Lo que dejó una restauración**: los volúmenes del proyecto anterior del paquete rápido y, en el despliegue avanzado, las bases `agent_memory_before`, `agent_memory_before_*`, `agent_memory_undone_*` y `memory_restore_*`. Descártalos cuando ya no te hagan falta: [los del paquete](operations-backup.es.md#descartar-una-restauración), y [los del despliegue avanzado](operations-backup.es.md#restaurar-y-poner-en-servicio-con-una-orden), con la orden que la restauración enseña al final.
- **Los equipos con `kairos-mem`.** Guarda su propia copia y su cola de envíos pendientes. Bórralo también allí. Desde `kairos-mem` 1.11.0, los equipos de las demás personas del proyecto pueden guardar también una copia corta de lo que validó el equipo. Cada equipo sustituye esa copia la próxima vez que sincroniza el proyecto entero. Un equipo que no vuelve a sincronizar la conserva hasta que esa persona cierra la sesión de `kairos-mem`.
- **Lo que un agente ya leyó**: su conversación, sus ficheros y los registros de su proveedor.
- **Los ficheros hechos a partir de Kairos**, como el resultado de `content-manifest` o lo que alguien copió.
- **El registro de PostgreSQL**, si una escritura falló y el error citó la fila.

## Lo que PostgreSQL aún conserva

Después de la orden, ninguna tabla tiene el texto. PostgreSQL guarda además muestras de las columnas para planificar sus consultas (`pg_stats`): la orden las renueva al terminar, y `statistics` dice si pudo. Si vale `failed`, el texto está borrado de las tablas pero puede seguir en esas muestras:

- Repite la misma orden. Basta si la tabla estaba ocupada.
- Si vuelve a fallar, el usuario de la base no es superusuario y una tabla se quedó vacía: PostgreSQL solo renueva las muestras de las tablas con filas. El usuario de los paquetes de Docker es superusuario. Con otro, pide a quien administre PostgreSQL que borre las filas de esa tabla en `pg_statistic`.

Pero PostgreSQL no limpia el disco en el momento: las filas antiguas siguen en los ficheros de las tablas hasta un `VACUUM`, y los cambios siguen en su diario (WAL) hasta que reutiliza esos ficheros. Alguien con acceso al disco podría leerlos. Kairos no lanza esta limpieza por su cuenta, porque bloquea.

El campo `vacuum` de la respuesta tiene la orden exacta. `VACUUM (FULL, ANALYZE)` reescribe las tablas y sus índices: **bloquea cada tabla mientras trabaja** y necesita espacio libre para una copia de ella. Para antes los servicios:

```sh
docker compose --profile memory --profile backup --profile probe --profile alerts stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe memory-alerts
docker compose exec memory-postgres psql -U memory -d agent_memory -c "VACUUM (FULL, ANALYZE) memory.events, memory.item_versions, memory.memory_items, pg_catalog.pg_statistic"
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pg_switch_wal()" -c "CHECKPOINT"
```

Después arranca de nuevo los servicios que estaban en marcha. En el paquete rápido, para solo `memory-web`, `memory-mcp`, `memory-api` y `memory-worker`, y añade `-p kairos -f kairos-compose.yaml` a cada orden.

Si no puedes parar el servicio, usa `VACUUM (ANALYZE)` con las mismas tablas. No bloquea y deja que PostgreSQL escriba encima de las filas antiguas, pero no garantiza que desaparezcan.

Ninguna de las dos limpia el espacio libre del disco, sus instantáneas ni los ficheros del WAL que PostgreSQL aún no ha reutilizado. Si eso importa en tu caso, cifra el disco o pasa la base a un volumen nuevo.

[English](operations-erase.md) · **Español**

# Borrar un texto de verdad

**Retirar** esconde una memoria, pero su texto sigue en la base de datos. `erase-text` quita el texto y todo lo que Kairos hizo con él. Úsalo cuando se guardó por error un secreto o un dato personal.

**Si era un secreto, cámbialo ya, antes que nada.** Borrarlo aquí no se lo quita a quien ya lo haya visto.

`erase-text` es una orden de consola: no hay botón en el portal, ruta HTTP ni herramienta MCP. En el despliegue avanzado:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text <opciones>
```

En el paquete rápido (con el ZIP, omite `-f kairos-compose.yaml`):

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin erase-text <opciones>
```

## Elige qué borrar

| Opciones | Qué borra |
|---|---|
| `--project P --memory ID` | Todas las versiones de una memoria |
| `--project P --memory ID --version N` | Solo esa versión. Si es la actual, la memoria queda además retirada |
| `--event ID` | La versión de la memoria que escribió ese evento |
| `--project P --document ID` | Todas las versiones de un documento |
| `--project P --whole-project` | Todos los textos del proyecto, sus listas de trabajo y sus colecciones de conocimiento. El proyecto y sus miembros se quedan |

El identificador de una memoria es la tercera parte de la `ref` que devuelve `search`: `episodic:<proyecto>:<identificador>:<versión>`. El de un documento está en el mismo sitio de `documental:…`.

La orden no busca el texto en otras memorias. Búscalo antes y borra cada una que lo tenga.

## Bórralo

1. **Evita que vuelva.** Si lo envió la captura automática, corrige su origen o pon la captura del proyecto en `off`.
2. **Ensaya.** Sin `--confirm` no cambia nada:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project mi-proyecto --memory 6f1d0c52-0000-4000-8000-000000000001
   ```

3. **Lee la respuesta.** Tiene recuentos e identificadores, nunca el texto:

   | Campo | Significado |
   |---|---|
   | `status` | `dry_run` (ensayo), `erased` (borrado) o `nothing_to_erase` (no hay nada que borrar) |
   | `rows` | Filas de cada tabla que cambiarán |
   | `memories` | Versiones que se borrarán. `withdrawn`: la memoria dejará de estar disponible. `extracted`: la hizo Kairos a partir del texto que borras |
   | `events`, `documents` | Sus identificadores. Cada lista enseña como mucho 200; `rows` siempre tiene la cuenta completa |
   | `erased_whole` | Respuestas y consultas de colecciones de conocimiento que mezclan varias memorias. No se puede separar la parte borrada, así que se van enteras |
   | `not_included` | Lo que se queda y puede tener el mismo texto: otras versiones, las memorias que esta sustituyó o que la sustituyeron, y aquella de la que se extrajo |
   | `vacuum` | La orden del [último paso](#lo-que-postgresql-aún-conserva) |

4. **Confirma.** Di quién eres y por qué. `--as` es el nombre de un administrador general activo:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project mi-proyecto --memory 6f1d0c52-0000-4000-8000-000000000001 --confirm --as ana --reason "Dato personal guardado por error"
   ```

   **No se puede deshacer.** Lo hace todo o no hace nada. No escribas en `--reason` lo que estás borrando: la auditoría lo guarda.
5. **Vuelve a buscar el texto** y haz el [último paso](#lo-que-postgresql-aún-conserva).

Si falla, escribe `erase_text_failed: <código>` y no se ha borrado nada:

| Código | Qué hacer |
|---|---|
| `not_found` | Revisa el proyecto, el identificador y la versión |
| `operator_unknown` | `--as` tiene que ser un administrador general activo |
| `invalid_reason` | Escribe entre 3 y 300 caracteres, sin nada que parezca un secreto |
| `erase_busy` | Algo está escribiendo en el proyecto. Repítelo dentro de un rato |

Mientras trabaja, las escrituras de ese proyecto esperan. En un proyecto grande, hazlo en un momento tranquilo.

## Qué se conserva

- **Los identificadores**: del proyecto, la memoria, sus versiones, el evento, la sesión y el agente, con sus fechas. En lugar del texto hay un aviso: «Texto borrado / Text erased».
- **El identificador del evento**, para que un programa que lo reenvíe no vuelva a guardarlo. Recibe un recibo normal con `erased: true`. `prune-tables` nunca borra estos eventos.
- **Una memoria o un documento borrados quedan cerrados**: no admiten versiones nuevas. Para escribir de lo mismo, crea otra.
- **La auditoría**: una fila `text.erased` con quién, cuándo, qué identificadores, cuántas filas y el motivo. No guarda el texto ni un hash suyo. [`prune-tables`](operations-tuning.es.md#borrar-datos-antiguos-prune-tables) la borra a los 365 días.
- **Los nombres que alguien eligió**: los de sesiones, agentes y peticiones. Con `--whole-project`, también los ajustes del proyecto.
- **El nombre, la descripción y los filtros de una colección de conocimiento, y las listas de trabajo**, salvo que borres el proyecto entero.

## Dónde sigue estando el texto

Kairos no puede borrar estos sitios. Revísalos uno a uno:

- **Las copias de seguridad anteriores**, incluidas las `kairos-before-*`, las externas y las copias de volúmenes. Bórralas o deja que caduquen. **Si restauras una, el texto vuelve**: repite el borrado. Guarda la respuesta de la orden fuera de Kairos, porque la auditoría restaurada no la tendrá.
- **Los equipos con `kairos-mem`.** Guarda su propia copia y su cola de envíos pendientes. Bórralo también allí.
- **Lo que un agente ya leyó**: su conversación, sus ficheros y los registros de su proveedor.
- **Los ficheros hechos a partir de Kairos**, como el resultado de `content-manifest` o lo que alguien copió.
- **El registro de PostgreSQL**, si una escritura falló y el error citó la fila.

## Lo que PostgreSQL aún conserva

Después de la orden, ninguna consulta devuelve el texto. Pero PostgreSQL no limpia el disco en el momento: las filas antiguas siguen en los ficheros de las tablas hasta un `VACUUM`, y los cambios siguen en su diario (WAL) hasta que reutiliza esos ficheros. Alguien con acceso al disco podría leerlos. Kairos no lanza esta limpieza por su cuenta, porque bloquea.

El campo `vacuum` de la respuesta tiene la orden exacta. `VACUUM (FULL, ANALYZE)` reescribe las tablas y sus índices: **bloquea cada tabla mientras trabaja** y necesita espacio libre para una copia de ella. Para antes los servicios:

```sh
docker compose --profile memory --profile backup --profile probe stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe
docker compose exec memory-postgres psql -U memory -d agent_memory -c "VACUUM (FULL, ANALYZE) memory.events, memory.item_versions, memory.memory_items"
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pg_switch_wal()" -c "CHECKPOINT"
```

Después arranca de nuevo los servicios que estaban en marcha. En el paquete rápido, para solo `memory-web`, `memory-mcp`, `memory-api` y `memory-worker`, y añade `-p kairos -f kairos-compose.yaml` a cada orden.

Si no puedes parar el servicio, usa `VACUUM (ANALYZE)` con las mismas tablas. No bloquea y deja que PostgreSQL escriba encima de las filas antiguas, pero no garantiza que desaparezcan.

Ninguna de las dos limpia el espacio libre del disco, sus instantáneas ni los ficheros del WAL que PostgreSQL aún no ha reutilizado. Si eso importa en tu caso, cifra el disco o pasa la base a un volumen nuevo.

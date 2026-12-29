[English](operations-upgrade.md) · **Español**

# Actualizar Kairos y volver atrás

Esta página cubre el **despliegue avanzado** (el Compose del repositorio y `scripts/deploy-memory.py`). Para actualizar el paquete rápido, sigue sus propios pasos: [desde la 0.14.0](server-install.es.md#actualizar-desde-la-0140), [desde la 0.13.0](server-install.es.md#actualizar-desde-la-0130), [desde la 0.12.1](server-install.es.md#actualizar-desde-la-0121), [desde la 0.12.0](server-install.es.md#actualizar-desde-la-0120), [desde la 0.11.0](server-install.es.md#actualizar-desde-la-0110), [desde la 0.10.0](server-install.es.md#actualizar-desde-la-0100), [desde la 0.9.0](server-install.es.md#actualizar-desde-la-090), [desde la 0.8.0](server-install.es.md#actualizar-desde-la-080), [desde la 0.7.0](server-install.es.md#actualizar-desde-la-070), [desde la 0.6.0](server-install.es.md#actualizar-desde-la-060) o [desde la 0.5.0](server-install.es.md#actualizar-desde-la-050).

| Quiero… | Orden |
|---|---|
| Ver qué haría el despliegue, sin cambiar nada | `python scripts/deploy-memory.py` |
| Actualizar | `python scripts/deploy-memory.py --apply` |
| Actualizar con parada de la API y del trabajador durante la migración | `python scripts/deploy-memory.py --apply --stop-services-before-migrate` |
| Volver a la versión anterior sin tocar los datos | `python scripts/deploy-memory.py --apply --rollback` |

Ejecuta las órdenes desde la raíz del repositorio. En Linux el intérprete suele llamarse `python3`.

## Antes de actualizar

1. Lee las entradas nuevas del [CHANGELOG](../CHANGELOG.es.md).
2. **Desde la 0.8.0 o anterior, busca `MEMORY_RETENTION_` en tu `.env`.** Ahí no hacía nada. Después de actualizar, el siguiente `prune-tables` borra las filas más antiguas que ese valor, y no se puede deshacer: mira [qué hacer antes](#desde-la-080-las-variables-de-env-cuentan).
3. Comprueba que `MEMORY_SECRETS_DIR` apunta a tu directorio privado, fuera del repositorio y de carpetas sincronizadas. Una ruta insegura termina con `secrets_dir_unsafe`.
4. Comprueba el [espacio libre](#espacio-y-memoria-para-migrar) y si alguna migración pendiente [necesita una ventana](#qué-bloquea-cada-migración).
5. Mira cuándo se hace la copia programada (`memory-backup`). Una copia en curso puede hacer fallar la migración; véase [si la migración falla](#si-la-migración-falla).
6. Prepara una clave de API con lectura en todos los proyectos si quieres que el despliegue compruebe `/mcp/` y los documentos.
7. Si el cambio es grande, [ensáyalo](#ensayar-un-despliegue) antes.

Las migraciones solo añaden: conservan memorias, documentos, identidades y hashes, y no obligan a reenviar fuentes. **Nunca uses `down -v`, limpiezas de volúmenes ni una restauración sobre la base en uso como parte de una actualización.** Los volúmenes contienen todos tus datos.

El Compose conserva el nombre `knowledge-graphs` para el proyecto y sus volúmenes. No lo cambies: Docker crearía una base vacía junto a la tuya.

Actualiza primero el servidor y después los clientes. Las colas locales de los clientes se conservan, pero están ligadas a la dirección del servidor y al proyecto: no copies una cola a otra conexión.

### Desde la 0.8.0: las variables de `.env` cuentan

Muchas variables que nombraban las guías no hacían nada en `.env`. Ahora llegan a [los servicios](configuration.es.md#qué-variables-llegan-a-los-contenedores), con lo que escribieras y olvidaras ahí.

**Las que empiezan por `MEMORY_RETENTION_` borran datos.** La actualización no borra nada, pero el siguiente `prune-tables` sí, y también la copia programada si la ejecutas con `--prune-tables`: en ese caso, párala o quita la variable antes de actualizar. El script nombra en el plan y en el informe las que tienes. Quítalas de `.env`, o mira cuánto borrarían antes de podar:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
```

Si un servicio rechaza un valor, el script se detiene en la fase `settings`, antes de la copia y de la migración. Corrige `.env` y repítelo.

### Desde la 0.8.0: con HTTPS, todos vuelven a entrar

Con `MEMORY_COOKIE_SECURE=1` la cookie de sesión cambia de nombre, así que las sesiones abiertas del portal dejan de valer una vez. Cada persona vuelve a entrar con Google. Las claves, los tokens y los agentes no lo notan. La primera vez que una persona entra o sale, la cookie antigua se borra y su sesión se cierra. Si vuelves a la 0.8.0, quien lo haya hecho vuelve a entrar. Sin HTTPS no cambia nada.

### Desde la 0.6.0: `KAIROS_PUBLIC_URL`

kairos-mcp necesita ahora la variable `KAIROS_PUBLIC_URL`. El Compose del repositorio y el del paquete rápido ya la ponen a partir de `MEMORY_PUBLIC_URL`, así que con ellos no hay nada que hacer, aunque no tengas URL pública. **Si usas un Compose propio, o solo cambias la imagen, añádela a `memory-mcp` antes de actualizar**, con el valor de `MEMORY_PUBLIC_URL` o vacía. Sin ella el contenedor no arranca, su log nombra la variable y los agentes se quedan sin `/mcp/`.

**Si un programa tuyo crea o rota claves con `POST /v1/keys`, cámbialo antes de actualizar**: necesita `ttl_days` y un nivel, y solo funciona con una sesión del portal. Qué cambiar está en el [CHANGELOG](../CHANGELOG.es.md#070---2026-12-24). Las claves que ya tienes siguen valiendo hasta que las [retires](operations-access.es.md#retirar-las-claves-anteriores).

### Desde la 0.5.0: entrar con Google

Desde la 0.4.x los pasos son los mismos, y se pasa directamente a esta versión. Actualiza con `--stop-services-before-migrate`, porque hay más [migraciones](#qué-bloquea-cada-migración) pendientes.

Desde la 0.6.0 las personas entran solo con Google. Los datos y las claves se conservan y los agentes siguen funcionando, pero **nadie puede entrar en el portal hasta que termines estos pasos**:

1. Crea un cliente de Google de tipo **Aplicación web** con la URI de redirección `<dirección del portal>/oauth/google/callback`, por ejemplo `https://kairos.example.com/oauth/google/callback`. Los detalles están en [Configuración de Google](configuration.es.md#configuración-de-google-en-memory-api).
2. En `.env`, pon en `MEMORY_PUBLIC_URL` la dirección del portal, por ejemplo `https://kairos.example.com`, y en `MEMORY_OIDC_GOOGLE_CLIENT_ID` el ID del cliente. La misma dirección debe estar en `MEMORY_ALLOWED_ORIGINS`.
3. Con un editor, guarda el secreto del cliente, en una línea, en el fichero `google_client_secret` de `MEMORY_SECRETS_DIR`. En Linux ese directorio debe tener permisos `0700`.
4. [Actualiza](#actualizar) con `--apply`. Si falta alguno de estos ajustes, el despliegue acaba con un aviso que lo nombra.
5. Vincula tu cuenta de Google al administrador y entra antes de 72 horas. `--google-email` no sirve aquí: es solo para una instalación nueva.

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin@example.com
   ```

6. Vincula las demás cuentas igual, cada una con su `--username`. `list-identities` las muestra todas.

Si necesitas deshacerlo, mira [volver a una versión con contraseñas](#volver-a-una-versión-con-contraseñas).

## Actualizar

Primero trae el código de la última versión publicada. `main` puede ir por delante:

```sh
git fetch --tags origin
git checkout $(git describe --tags --abbrev=0 --match "v*" origin/main)
```

Después mira el plan. No cambia nada:

```sh
python scripts/deploy-memory.py
```

Y aplícalo:

```sh
python scripts/deploy-memory.py --apply --stop-services-before-migrate --verify-key-file /ruta-privada/clave-de-lectura
```

Esta versión pide `--stop-services-before-migrate`: mira [qué bloquea cada migración](#qué-bloquea-cada-migración).

Kairos no tiene contraseñas, así que el script no puede abrir una sesión para comprobarse. Con `--verify-key-file` consulta `/mcp/`, el catálogo de herramientas, los documentos y sus hashes. Sin esa opción solo comprueba que los servicios responden y escribe `mcp_checked: false` en el informe.

Espera a la línea final. `Kairos deployment verified.` significa que ha terminado bien. `Kairos deployment verified; /mcp not checked: …` significa que los servicios responden pero `/mcp/` no se comprobó. Cualquier otro final es un fallo: el script nunca anuncia un éxito parcial.

Si detrás de esa línea sale un `WARNING` que dice `nobody can sign in to the portal` (nadie puede entrar en el portal), no es un fallo y el código de salida sigue siendo 0: la actualización ha terminado bien, pero falta configurar la entrada con Google. El aviso nombra lo que falta. Si tu servidor es solo para agentes, puedes ignorarlo.

Después, haz la [comprobación funcional](operations.es.md#comprobar-una-instalación).

Si importas muchas memorias de golpe, `context` con `max_tokens` puede tardar unos segundos hasta que PostgreSQL actualice solo sus estadísticas; `docker compose exec memory-postgres psql -U memory -d agent_memory -c "ANALYZE memory.memory_items"` lo adelanta.

### Qué hace cada fase

| Fase | Qué hace | Plazo |
|---|---|---|
| `engine` | Comprueba Docker y los volúmenes originales. Se niega a arrancar una base vacía en lugar de la tuya | 120 s por orden |
| `configuration` | Lee la configuración y los secretos. No sustituye ningún secreto existente | 120 s |
| `build` | Etiqueta las imágenes de la última versión buena y construye las nuevas | 1.800 s |
| `settings` | Comprueba con las imágenes nuevas que cada servicio acepta tu configuración. Si uno la rechaza, nombra la variable, nunca su valor | 120 s por servicio |
| `database` | Arranca PostgreSQL con la imagen nueva | 120 s |
| `inspect` | Lee el estado y el manifiesto del contenido | `--backup-timeout` (3.600 s) para el manifiesto |
| `backup` | Hace la copia `/backups/kairos-before-<fecha>.dump` y comprueba su huella | `--backup-timeout` |
| `verify_backup` | Solo con `--verify-backup`: restaura la copia en un PostgreSQL temporal y la compara | `--backup-timeout` |
| `migrate` | Aplica el esquema en una sola transacción, y después una limpieza corta | 3.600 s |
| `bootstrap` | Prepara lo mínimo; no repite el alta en una instalación existente | 120 s |
| `backfill` | Para `memory-worker` y encola los fragmentos que falten | 1.800 s |
| `start` | Recrea los servicios y espera a que estén sanos | 90 s de espera por la salud |
| `verify` | Comprueba salud, manifiesto y, con clave, `/mcp/` | 120 s por orden |

Un fallo detiene las fases siguientes. El resultado y la ruta de la copia (`backup.path`) quedan en `.private/deployment-status.json`, que Git ignora.

El script no importa fuentes ni cambia políticas de captura, modelos o puertos. Si el contenido cambia mientras lo compara, pide conciliarlo en vez de dar por bueno el despliegue.

`memory-probe`, `memory-backup` y `memory-alerts` son opcionales. Si estaban en marcha, el despliegue los recrea con la imagen nueva (`probe_recreated`, `backup_recreated`, `alerts_recreated`). Si no puede saber con qué ficheros Compose se crearon, no los toca, lo anota (`probe_recreate_skipped`, `backup_recreate_skipped`, `alerts_recreate_skipped`) y escribe la orden que debes ejecutar.

### Opciones

| Opción | Uso |
|---|---|
| `--apply` | Aplica los cambios. Sin ella solo se imprime el plan |
| `--secret-dir <dir>` | Directorio privado de secretos, si no usas `MEMORY_SECRETS_DIR` |
| `--verify-key-file <fichero>` | Clave de lectura en todos los proyectos para comprobar `/mcp/` y los documentos |
| `--verify-backup` | Restaura la copia en un PostgreSQL aislado antes de migrar. Si difiere, no migra. Desactivada por defecto en la instalación; activada en un ensayo (`--no-verify-backup` la quita) |
| `--stop-services-before-migrate` | Para `memory-api` y `memory-worker` antes de migrar. `start` los levanta |
| `--backup-timeout <s>` | Plazo de la copia, su manifiesto y su comprobación: de 1 a 86.400 s, 3.600 por defecto |
| `--rollback` | [Vuelve a las imágenes anteriores](#volver-a-la-versión-anterior---rollback) |
| `--break-lock` | Solo para un [bloqueo de otro equipo](#un-despliegue-a-la-vez) |
| `--fresh`, `--google-email <correo>` | Solo para una [instalación nueva](server-install.es.md#despliegue-avanzado-desde-el-repositorio). No uses `--fresh` para esquivar un problema con los volúmenes |
| `--project-name`, `--api-port`, `--web-port`, `--embed-stub`, `--roundtrip` | Solo para un [ensayo aislado](#ensayar-un-despliegue) |

### Códigos de salida

| Código | Significado | Qué hacer |
|---|---|---|
| 0 | Terminado bien | Haz la comprobación funcional |
| 1 | Una fase falló | Lee la fase y el mensaje; mira `failed_phase` en el informe |
| 3 | `deployment_locked`: hay otro despliegue en marcha | Espera a que termine |
| 4 | `no_previous_images`: no hay versión a la que volver | Lee el motivo en el mensaje |
| 5 | `already_at_previous`: ya estás en la versión anterior | Nada |
| 130, 143, 129 | Interrumpido por Ctrl-C, SIGTERM o SIGHUP | Véase [un despliegue interrumpido](#un-despliegue-interrumpido) |

### Si cambias el secreto de Google

El despliegue crea un fichero `google_client_secret` vacío si falta, porque Compose necesita que exista. En Linux, cuando el fichero tiene contenido, el directorio de secretos debe tener permisos `0700`. Después de cambiar el valor, recrea la API para que lo lea:

```sh
docker compose --profile memory up -d --no-deps --force-recreate memory-api
```

La configuración de Google está en [Configuración de Google](configuration.es.md#configuración-de-google-en-memory-api).

## Qué bloquea cada migración

`migrate` ejecuta todo el esquema en **una sola transacción**. O se aplica entero o no cambia nada. Después, una limpieza corta en otra transacción borra los recuentos de uso y las propuestas de revisión de los textos que borraste con la 0.10.0 o la 0.11.0. Si solo falla esa limpieza, el esquema ya está aplicado: repite la misma orden. Cada bloqueo dura hasta el final de la transacción completa, y la versión anterior sigue en marcha durante esa fase: sus peticiones esperan o fallan por sus propios plazos.

Mira qué versiones tienes aplicadas:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT version, applied_at FROM memory.schema_versions ORDER BY version"
```

Solo te afectan las versiones que faltan:

| Versión | Qué añade | Qué espera mientras migra |
|---|---|---|
| 8 | Vectores pgvector y su índice | Lecturas y escrituras de `embeddings`: ni búsqueda semántica ni trabajos de embedding |
| 9 | Búsqueda en español, inglés y por trigramas | Lecturas y escrituras de `documents` y `memory_items`: casi todo |
| 10 | Fragmentos de textos largos | Escrituras en `projects`; décimas de segundo |
| 11 y 12 | Índices de la cola de trabajos | Escrituras en `jobs` |
| 13, 14 y 15 | Datos de claves, sesiones e intentos de acceso | Uso de claves, sesiones e intentos de acceso; tablas pequeñas |
| 18 | Índice de memorias por sesión | Escrituras en `memory_items` |
| 19 | Índice de los trabajos fallidos que se pueden reintentar | Escrituras en `jobs` |
| 16 | Identidades, invitaciones y cuatro índices | Escrituras en `memory_items` y `jobs`; al final, también `api_keys` y `projects` |
| 17 | Ofertas de propiedad de un proyecto | `projects`, un instante |
| 20 | Con qué se hizo la última edición de una lista de equipo | Lecturas y escrituras de `team_work_lists`, un instante |
| 21 | Marcas de los [textos borrados](operations-erase.es.md) | Lecturas y escrituras de `events`, `memory_items` y `documents`. Desde la 0.9.0 o anterior, hasta que la versión 22 termina de crear su índice |
| 22 | Cuántas veces se usa cada memoria, y un índice de las validadas | Escrituras en `memory_items` mientras se crea el índice, y después en `projects`, un instante |
| 23 | El archivo de memorias y su cola de revisión | Lecturas y escrituras de `memory_items`, y escrituras en `projects`, un instante |
| 24 | Un índice de la papelera, y dos correcciones de filas antiguas que se repiten en cada migración | Escrituras en `memory_items` mientras se crea el índice. Desde la 0.10.0 o la 0.11.0 esperan también las lecturas, hasta el final de la migración, porque la versión 23 ya tiene la tabla |

La tabla sigue el orden en que se aplican: la 18 y la 19 van antes que la 16, y de la 20 a la 24 van las últimas.

Tiempos medidos en una base aislada. Tómalos como orden de magnitud, porque dependen del disco y de la CPU:

- Versión 8, 768 dimensiones: 54 s con 20.000 vectores y 114 s con 50.000.
- Versión 9: 87 s con 20.000 documentos y 20.000 notas.
- Versión 16: de 2 a 14 s por índice con 1 a 2 millones de filas.
- Versión 22: de 1 a 4 s con 400.000 memorias.
- Una migración repetida, sin versiones pendientes: décimas de segundo. Con 100.000 memorias y 500.000 filas de recuentos de uso, medio segundo: cada vez busca recuentos de memorias borradas.

Un instante es lo que tarda el cambio, pero para empezar espera a las peticiones en curso, y las nuevas esperan detrás. Si no le toca en 5 segundos, la migración falla y no cambia nada.

**Para actualizar a esta versión, hay que parar los servicios antes de migrar, sea cual sea el tamaño de la instalación:**

```sh
python scripts/deploy-memory.py --apply --stop-services-before-migrate
```

El portal seguirá abierto, pero devolverá errores de la API hasta la fase `start`. **Si el despliegue se detiene antes de `start`, los servicios quedan parados**: el mensaje final dice cómo arrancarlos.

Esta opción es del despliegue avanzado. El paquete rápido los para en sus propios pasos; en Portainer [los paras tú](../packaging/standalone/README.es.md#actualizar-desde-la-060).

### Títulos que dejó un borrado anterior

Un `erase-text --version` de la 0.11.0 o anterior no borraba la retirada puesta encima de la versión, que puede llevar el título de la memoria. Al migrar, la memoria figura como borrada y sale de la papelera, pero **ese título sigue guardado**. Esta orden lista esos casos, con la versión que se borró:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT w.project_id, w.item_id, v.version FROM memory.item_versions v JOIN memory.item_versions w ON w.project_id = v.project_id AND w.item_id = v.item_id AND w.version = v.version + 1 WHERE v.body->'payload' ? 'erased' AND w.body->>'event_type' = 'delete' AND NOT w.body->'payload' ? 'erased'"
```

En el paquete rápido, empieza con `docker compose -p kairos -f kairos-compose.yaml exec`. Para cada fila, [bórrala otra vez](operations-erase.es.md#bórralo), primero como ensayo y después con `--confirm`, `--as` y `--reason`:

- **Si no quieres conservar nada de esa memoria**, con `--project <project_id> --memory <item_id>` y **sin `--version`**. Es lo seguro: una versión anterior pudo borrar solo una copia recuperada de la papelera, y el texto original sigue en otra versión.
- **Si quieres conservar sus otras versiones**, añade `--version <version>` y mira `not_included` en la respuesta: nombra las versiones que conservan su texto.

Una lista vacía no prueba que el texto se haya ido, solo que no queda ninguno de estos títulos. Si volviste a la 0.11.0 y borraste allí con `--version` una memoria recuperada de la papelera, la lista no la enseña: bórrala otra vez con `--memory` y sin `--version`. Lo prueba la búsqueda del paso 2 de [Bórralo](operations-erase.es.md#bórralo).

### Espacio y memoria para migrar

- La versión 9 deja `documents` en unas 2,5 veces su tamaño y `memory_items` en unas 3 veces. Reescribe `documents`, así que necesita además sitio para una segunda copia de la tabla y para el registro de transacciones.
- Los fragmentos ocupan unos 8,5 KB cada uno, con índices. Un texto de 20.000 caracteres son unos 15; uno de 200.000, unos 150.
- El índice de vectores se construye rápido mientras cabe en `maintenance_work_mem`: 256 MB por defecto, suficiente para unas 65.000 filas de 768 dimensiones (calculado). Si tienes más, sube `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`, por ejemplo a `1GB`. Medido con 100.000 filas: cada índice tardó entre 7 y 15 minutos con `256MB`, y la mitad con `1GB`.
- No hace falta aumentar `shm_size`: los índices se construyen sin procesos paralelos.

Añadir un modelo o una dimensión a `MEMORY_VECTOR_INDEXES` construye otro índice en la siguiente migración y bloquea las escrituras de vectores mientras dura. Las búsquedas siguen.

### Migración 14: nombres de usuario en la copia

La versión 14 sustituye los nombres guardados en `login_attempts` por resúmenes SHA-256 irreversibles. La copia `kairos-before-*.dump` hecha justo antes **conserva los nombres en claro**. Si vienes de una versión anterior a la 14:

1. Actualiza sin tráfico de acceso: `python scripts/deploy-memory.py --apply --verify-backup --stop-services-before-migrate`.
2. Anota el fichero exacto (`backup.path` del informe).
3. Mientras quieras conservarlo, guarda ese dump y su manifiesto en un sitio cifrado y con acceso restringido fuera de `/backups`, porque la retención local lo borrará al hacer copias nuevas.
4. Cuando ya no lo necesites, borra el dump, su manifiesto y todas sus réplicas.

### Si la migración falla

**La migración espera como mucho 5 segundos por cada bloqueo.** Si otra sesión usa una tabla que necesita, falla entera, no cambia nada y basta con repetirla. Si lo que falla es la limpieza final, el esquema ya está aplicado y también basta con repetirla. La causa más habitual es una copia en curso: `pg_dump` mantiene sus bloqueos de lectura hasta que termina. También ocurre con una sesión de `psql` olvidada con una transacción abierta.

1. Mira qué está conectado:

   ```sh
   docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pid, application_name, state, wait_event_type, xact_start, left(query, 80) FROM pg_stat_activity WHERE datname = 'agent_memory' ORDER BY xact_start"
   ```

2. Espera a que termine la copia o cierra tu sesión.
3. Repite `python scripts/deploy-memory.py --apply --stop-services-before-migrate`. Hará otra copia antes de migrar.

**Si `migrate` agota sus 3.600 s**, el script para y retira su contenedor, y PostgreSQL deshace la transacción. Si Docker no contesta, el informe lo anota en `unreaped_containers`. Entonces comprueba con `docker ps` que ese contenedor ya no existe, y con la consulta anterior que no queda ninguna migración, antes de repetir.

**Si falla al crear una extensión**, el rol de la conexión no tiene permiso para `CREATE EXTENSION vector`. El rol `memory` de la imagen de Kairos sí lo tiene.

## Volver a la versión anterior (`--rollback`)

```sh
python scripts/deploy-memory.py --apply --rollback --verify-key-file /ruta-privada/clave-de-lectura
```

Pasa por las fases `engine`, `configuration`, `rollback` y `verify`:

1. Lee en el informe las imágenes de la última versión buena (`images.previous`) y comprueba que siguen en Docker.
2. Vuelve a apuntar a ellas la etiqueta `:latest` (`rollback.retagged`).
3. Recrea `memory-api`, `memory-worker`, `memory-mcp` y `memory-web` si ejecutan otra imagen (`rollback.recreated`).
4. Lee el `content-manifest` antes y después. Debe ser idéntico.

El retroceso está completo cuando los contenedores Y `:latest` apuntan a la versión anterior. Si un despliegue falló antes de `start`, los contenedores no cambiaron: el retroceso solo corrige `:latest`, para que un `docker compose up` posterior no arranque la versión fallida.

**Los datos no cambian.** No migra, no restaura, no para la base y no borra volúmenes. El código anterior funciona sobre el esquema nuevo porque las migraciones solo añaden, y lo escrito después de actualizar se conserva. Para devolver los *datos* a un momento anterior hace falta [restaurar una copia](operations-backup.es.md#restaurar-desde-la-copia-externa).

`--rollback` no admite `--fresh`, `--stop-services-before-migrate` ni `--verify-backup`.

| Resultado | Significado |
|---|---|
| `rolled_back` en el informe | Terminó bien. La versión recuperada pasa a ser la última buena |
| `no_previous_images`, código de salida **4** | No hay versión registrada a la que volver, falta alguna de las cuatro imágenes de servicio o una etiqueta ya no está en Docker. No cambió nada. `No release is recorded as good (images.good)` significa que ningún despliegue ha terminado bien todavía |
| `already_at_previous`, código de salida **5** | Ya estabas en la versión anterior. No cambió nada |

Para avanzar de nuevo, corrige el problema y ejecuta `--apply`: construirá otra vez.

### Volver a la 0.11.0

**Las memorias archivadas se vuelven a ver.** La 0.11.0 no conoce el archivo: vuelven a las búsquedas, el contexto, las listas, el mapa y los recuentos, y vuelve a extraer de ellas. No se pierde nada: al actualizar otra vez quedan archivadas como antes, y la cola de revisión sigue donde estaba. Mientras tanto, un programa que envíe `include_archived` recibe un 422, y las rutas del archivo un 404.

**La papelera desaparece, y lo recuperado sigue visible**: es una versión normal. Si tienes que borrar un texto allí, [usa `--memory`](operations-erase.es.md#con-una-versión-anterior-de-kairos). Si borraste allí con `--version`, al actualizar repítelo con `--memory` y sin `--version`.

### Volver a la 0.10.0

No se pierde nada. Los recuentos de uso se quedan en la base: la 0.10.0 no los enseña ni los suma, y se vuelven a usar cuando actualices otra vez. Mientras tanto, un programa que pida `context` con `max_tokens` recibe [un 422](integration.es.md#contexto-con-presupuesto-de-tokens) por `/v1`, y la respuesta entera, sin el límite, por `/mcp/`. Si vas a borrar un texto con la 0.10.0, mira [qué pasa con sus recuentos](operations-erase.es.md#con-una-versión-anterior-de-kairos).

Lo que hace la [0.11.0](#volver-a-la-0110) con las memorias archivadas y con la papelera pasa también aquí.

### Volver a la 0.9.0

La versión 0.9.0 no tiene [avisos por webhook](operations-monitoring.es.md#avisos-por-webhook). Si `memory-alerts` estaba en marcha, `--rollback` lo para, lo dice y lo anota en el informe (`alerts_stopped`): **nadie recibe avisos** hasta que vuelvas a actualizar. La actualización no lo arranca; hazlo tú:

```sh
docker compose --profile alerts up -d memory-alerts
```

Con la variante privada, añade sus dos `-f`. La copia y la sonda de la 0.9.0 no escriben cómo terminan, así que hasta que termine la siguiente el portal y los avisos pueden decir que van con retraso.

**Si borraste un texto de verdad**, lee antes de volver [qué hace con él una versión anterior](operations-erase.es.md#con-una-versión-anterior-de-kairos).

### Volver a la 0.7.0

La 0.7.0 no conoce las listas de trabajo archivadas, así que las vuelve a enseñar con las demás. No se pierde nada. Al actualizar otra vez vuelven a quedar archivadas, también las que editaste en la 0.7.0: búscalas en **Trabajo**, con el estado **Archivadas**.

### Volver a la 0.6.0

**Revoca los tokens `mpo_` antes de volver**, tanto los de las aplicaciones conectadas como los de CI. La 0.6.0 los deja entrar hasta que caducan, como si fueran claves de API:

- No comprueba que un token se emitiera para la dirección de este servidor.
- No tiene `/oauth/revoke`: una aplicación no puede terminar su propio token.
- No los oculta en los registros ni en las memorias que guarda.

Como administrador general, revócalos en **Proyecto → Claves**, con **Ver los de todos los proyectos**. En la 0.7.0 la página es **Configuración → Tokens y claves**. También puedes revocar desde la consola todo lo de una persona, **incluidas sus claves `mp_`**:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-keys --username lucia@example.com
```

Si ya has vuelto, hazlo igualmente: la 0.6.0 tiene la misma orden. Las aplicaciones no pueden conectarse con OAuth en la 0.6.0, así que da a cada agente una clave de API ([conectar con una clave](install.es.md#conectar-con-una-clave)).

### Volver a una versión con contraseñas

Las versiones hasta la 0.5.0 entraban con contraseña. Si vuelves a una de ellas:

- Cada cuenta antigua entra con la contraseña que tenía. La versión actual no usa ni cambia esos hashes.
- Las cuentas creadas después de actualizar no tienen contraseña y no pueden entrar.
- El fichero `bootstrap_password` antiguo solo sirve para que el retroceso compruebe `/mcp/`. Con `--verify-key-file` no hace falta.
- La API antigua vuelve a guardar en claro los nombres de los intentos de acceso.

### Quitar `memory-egress` tras volver a la 0.5.0

Las versiones hasta la 0.5.0 no tienen el contenedor `memory-egress`, y `--rollback` no lo quita. Cuando el retroceso haya terminado:

1. Vuelve también al código de esa versión. Con el fichero Compose de la 0.6.0, cualquier `docker compose up` crea otra vez el contenedor, que se reinicia sin fin con `No module named memory_platform.egress_proxy`. Los demás servicios siguen funcionando.

   ```sh
   git checkout v0.5.0
   ```

2. Para y quita el contenedor. Usa `docker`, no `docker compose`: el fichero Compose de la 0.5.0 no conoce el servicio y contesta `no such service`.

   ```sh
   docker rm --force knowledge-graphs-memory-egress-1
   ```

No guarda datos. Cuando vuelvas a actualizar, el despliegue lo crea.

### Volver a una imagen de PostgreSQL sin pgvector

`--rollback` nunca cambia la imagen de `memory-postgres`, y casi nunca hace falta. **No es un cambio simétrico:** una copia hecha después de la migración 8 contiene `CREATE EXTENSION vector` y no se puede restaurar en un PostgreSQL sin pgvector (`extension "vector" is not available`).

Si el problema está en la propia imagen de PostgreSQL, usa la copia hecha **antes** de esa migración y restáurala en un servidor nuevo con un volumen nuevo. **Pierdes todo lo escrito después de esa copia.** No la restaures sobre el volumen en uso.

## Un despliegue a la vez

`--apply` y `--rollback` toman un bloqueo del proyecto sobre `deployment.lock`, en el directorio `.private/`. Si hay otro en marcha, el segundo termina con `deployment_locked` y código de salida **3**, sin ejecutar ninguna fase. El mensaje dice qué proceso, equipo y hora tiene el bloqueo.

El bloqueo es del sistema operativo (`flock` en Linux y macOS, `msvcrt.locking` en Windows). Se libera solo cuando el proceso termina, también tras un corte de luz o un `kill -9`. Por eso **no tienes que borrar el fichero nunca** en este equipo.

| Mensaje | Qué significa | Qué hacer |
|---|---|---|
| `deployment_locked` | Otro despliegue sigue en marcha, o el fichero no se puede abrir (permisos, o un disco sin bloqueos) | Espera, o corrige el permiso. No detengas un proceso ajeno |
| `did not end` | El despliegue anterior de este equipo murió a medias. El nuevo continúa y lo anota en `previous_run_interrupted` | Comprueba los contenedores y la migración |
| `may still be running` | El fichero lo escribió otro equipo. En un disco compartido el bloqueo puede no propagarse hasta aquí | Asegúrate en ese equipo de que ha terminado |

- **`--break-lock`: solo para un bloqueo de otro equipo.** Únicamente deja constancia de que retomas un bloqueo ya libre (`lock broken`, y `lock_broken` en el informe). No quita un bloqueo activo y no borra ni renombra nunca ningún fichero. Si un disco de red conserva el bloqueo de un proceso que ya no existe, libéralo en el sistema de ficheros.
- El fichero debe ser un fichero normal con un solo nombre. El script lo abre sin seguir enlaces (`O_NOFOLLOW`; en Windows, `FILE_FLAG_OPEN_REPARSE_POINT`): si alguien lo cambió por un enlace, termina con `deployment_locked` y no toca el destino.
- El PID, el equipo y la hora que enseña el mensaje se escriben con los caracteres de control escapados.

### Un despliegue interrumpido

Con Ctrl-C el código de salida es **130**; con otra señal, 128 más su número. El informe queda con `status: interrupted` en cualquier fase salvo `engine`, que aún no ha cambiado nada: ahí se queda el informe anterior, salvo que ya se hubiera guardado como `in_progress`. Tras un `kill -9` o un corte de luz queda `in_progress`.

Los contenedores que lanza el script se llaman `kairos-deploy-<orden>-<id>`. Al interrumpirse, los para y los retira. Si Docker no contesta, sus nombres quedan en `unreaped_containers` y pueden seguir en marcha.

Antes de repetir un despliegue que se interrumpió:

1. Lee `status`, `failed_phase` y `unreaped_containers` en `.private/deployment-status.json`.
2. Mira `docker compose ps -a` y `docker ps`. Si queda un `kairos-deploy-…`, espera a que termine o retíralo con `docker rm --force <nombre>`.
3. Repite `--apply`. La migración es segura de repetir. Si quieres volver atrás, usa `--rollback`: solo funciona si hay una versión buena registrada, y el mensaje te lo dice.

## Si el despliegue se detiene en `start`

`start` espera a que todos los servicios estén sanos. El caso más habitual es `ollama` en `unhealthy`: el proxy no llega a tu servidor Ollama.

1. Mira el estado: `docker compose ps` y `docker compose logs --tail 20 ollama`. `Connection refused` confirma que no hay nada escuchando en `OLLAMA_UPSTREAM`.
2. Arranca Ollama y comprueba `http://127.0.0.1:11434/api/version` en su equipo. En Linux, lee además [conectar con Ollama](operations-tuning.es.md#conectar-con-ollama).
3. Comprueba con `ollama list` que está el modelo de `MEMORY_EMBEDDING_MODEL`. El de `MEMORY_LLM_MODEL` solo hace falta si activaste la extracción o las respuestas de corpus.
4. Repite `python scripts/deploy-memory.py --apply`.

Si es otro servicio, lee sus registros con `docker compose logs --tail 50 <servicio>`. `python scripts/diagnose-deployment.py` reúne el estado y las últimas líneas de cada uno sin cambiar nada. **Revisa su salida antes de compartirla.**

El despliegue también puede quedarse sin un rango de red libre. El mensaje nombra la variable `MEMORY_PORTAL_*`: elige otra subred que no choque con tus redes de Docker ([red del portal](server-install.es.md)).

## Etiquetas de las imágenes y versión buena

Antes de construir, `--apply` etiqueta las imágenes de la **última versión que terminó bien** como `kairos-<imagen>:<versión>-<marca>`. Lo hace con `api`, `worker`, `mcp`, `web` y `operator`; nunca con `postgres`. La marca es la fecha y hora UTC. Son las que usa `--rollback`.

- Un despliegue fallido o interrumpido nunca se toma como versión buena.
- Se conservan las **dos** marcas más recientes por imagen y, siempre, la de destino del retroceso. De las demás solo se quita la etiqueta.
- Una etiqueta manual con otro formato no se toca.
- En el primer despliegue con este script, las imágenes en uso se registran al empezar, antes de la fase `configuration`. Si falta el contenedor de algún servicio no se registra nada (un aviso lo dice), y `--rollback` no funcionará hasta que un despliegue termine bien.
- Un identificador del informe que no sea exactamente `sha256:` y 64 dígitos hexadecimales se ignora con un aviso.

Míralas con `docker image ls kairos-api`. En el informe, `images.good` es la última versión buena, `images.previous` el destino del retroceso e `images.current` lo que se acaba de construir. No edites ese fichero.

Que una imagen se haya construido no demuestra que esté en uso. Lo dice `docker inspect --format '{{.Image}}' <contenedor>`.

## Ensayar un despliegue

Un ensayo usa otro proyecto de Compose, con sus propios volúmenes, redes, imágenes, puertos y secretos. Usa solo datos inventados. Este ensayo recorre la cadena completa sin tu Ollama:

```sh
python scripts/deploy-memory.py --apply --fresh --project-name kairos-rehearsal --api-port 18790 --web-port 15173 --secret-dir /ruta-privada/secretos-de-ensayo --embed-stub --roundtrip
```

| Opción | Qué hace |
|---|---|
| `--project-name` | Nombre del ensayo. No puede contener `knowledge-graphs` |
| `--api-port`, `--web-port` | Puertos del ensayo. No pueden ser 8790 ni 5173 |
| `--embed-stub` | Sustituye Ollama por un simulador y falla si algo llama a un modelo de lenguaje |
| `--roundtrip` | Necesita `--embed-stub`. Escribe una observación con `remember` por kairos-mcp y la busca con `search` |

`--roundtrip` no necesita nada instalado: el script habla con kairos-mcp por HTTP. Usa una clave temporal, que nunca escribe en disco, y la revoca al terminar, también si falla.

Al terminar bien aparecen `PASS no language model: chat calls 0; …` y `PASS roundtrip: …`.

- La configuración del ensayo está en `.private/rehearsal-<proyecto>/`. El script no lee tu `.env` y descarta las variables `MEMORY_*`, `COMPOSE_*` y `KAIROS*` de tu terminal.
- Usa la red `10.245.238.0/28`. Si está ocupada, pon otro `/28` libre en `MEMORY_REHEARSAL_PORTAL_SUBNET`, dentro del `memory-platform.env` del ensayo.
- Para ensayar una *actualización*, despliega antes la versión anterior en el mismo proyecto de ensayo.
- Para ensayar el retroceso, haz dos despliegues y después `--apply --rollback` con el mismo `--project-name`.

El script no borra el ensayo. Para retirarlo, usa **los dos** ficheros Compose. Sin el segundo, la orden nombraría redes de tu instalación:

```sh
docker compose -p kairos-rehearsal --env-file .private/rehearsal-kairos-rehearsal/memory-platform.env -f docker-compose.yml -f .private/rehearsal-kairos-rehearsal/compose.override.yml --profile memory --profile memory-admin config
```

Comprueba en la salida que todos los nombres de volúmenes y redes empiezan por `kairos-rehearsal`. Solo entonces repite la orden cambiando `config` por `down -v`. **`down -v` borra los volúmenes.** Después borra las imágenes `rehearsal-kairos-rehearsal-*`, el directorio `.private/rehearsal-kairos-rehearsal/` y los secretos del ensayo.

## Imagen de PostgreSQL y pgvector

Kairos construye su imagen, `kairos-postgres`, sobre la oficial de PostgreSQL 17 (Debian bookworm), fijada por su huella, y le añade pgvector en una versión fija. Un despliegue normal reutiliza tu volumen sin `pg_upgrade`.

Si la construcción falla porque el repositorio de PostgreSQL retiró esa versión del paquete:

1. Mira las disponibles con `apt-cache madison postgresql-17-pgvector` en un contenedor de la imagen base, después de `apt-get update`.
2. Cambia `PGVECTOR_VERSION` en [`server/memory_platform/Dockerfile`](../server/memory_platform/Dockerfile).
3. Ensaya el despliegue antes de aplicarlo.

No cambies a otra versión mayor de PostgreSQL cambiando solo la imagen: el volumen no sería compatible.

## Retirar el MCP interno

`/mcp/` en la entrada web lo sirve `memory-mcp` (kairos-mcp). La API conserva además un MCP interno en `http://127.0.0.1:8790/mcp/` y en `/memory-api/mcp/` de la entrada web. Está en desuso. La versión 1.0.0 lo quitará. Puedes apagarlo ya:

1. Busca clientes que aún lo usen: `docker compose logs memory-api` y filtra por `mcp_legacy_used`.
2. Pásalos a la dirección de la entrada web ([integración](integration.es.md)).
3. Cuando no aparezca ninguno durante un tiempo representativo, pon `MEMORY_MOUNT_MCP=0` en `.env` y recrea la API con `docker compose --profile memory up -d memory-api`. Esas direcciones pasarán a responder 404.

Para volver a activarlo, pon `MEMORY_MOUNT_MCP=1`. El paquete rápido ya lo trae apagado.

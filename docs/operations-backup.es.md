[English](operations-backup.md) · **Español**

# Copias de seguridad y restauración

| Quiero… | Sección |
|---|---|
| Una copia ahora mismo | [Copia manual](#hacer-una-copia-ahora) |
| Copias diarias cifradas fuera del servidor | [Copia externa programada](#copia-externa-programada) |
| Recuperar una copia | [Restaurar desde la copia externa](#restaurar-desde-la-copia-externa) |
| Saber qué significa un error de copia | [Códigos de error](#códigos-de-error) |
| Copiar o recuperar el paquete rápido, con una orden | [Copiar el paquete rápido](#copiar-el-paquete-rápido) |

Salvo esa última sección, todo lo que sigue es para el despliegue avanzado.

## Qué tienes que guardar

| Qué | Dónde está | Entra en la copia de la base |
|---|---|---|
| Memorias, documentos, usuarios, claves (solo sus huellas), políticas y auditoría | Volumen `knowledge-graphs_memory-postgres-data` | Sí |
| `.env` y los ficheros de `MEMORY_SECRETS_DIR` | Tu equipo | **No**: guárdalos aparte, protegidos |
| Clave privada `age` | Fuera del servidor | **No**: guarda dos copias en sitios distintos |
| `backup-config/` (claves públicas y `rclone.conf`) | Tu equipo | **No** |

Una copia sin cifrar contiene todos los datos. Trátala como la propia base. Y un volumen del mismo servidor no es una copia de seguridad: si pierdes el servidor, pierdes los dos.

## Hacer una copia ahora

Cada despliegue ya hace una copia antes de migrar. Para hacer otra, elige un nombre nuevo con el patrón `kairos-<tipo>-<fecha UTC>.dump`:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backup --output /backups/kairos-manual-20270115T090000Z.dump
docker compose --profile memory-admin run --rm --no-deps memory-admin verify-backup --backup /backups/kairos-manual-20270115T090000Z.dump
```

La primera orden termina con `"status": "backed_up"` y escribe dos ficheros en el volumen `memory-backups`: la copia y su manifiesto, `<copia>.json`. La segunda vuelve a comprobar la huella. La orden nunca sobrescribe una copia. La retención solo borra nombres con ese patrón.

La base puede seguir recibiendo escrituras: la copia y el manifiesto salen de la misma instantánea.

Para sacar la copia del volumen a una carpeta tuya:

```sh
docker run --rm -v knowledge-graphs_memory-backups:/backups:ro -v "$PWD/copias:/salida" --user 0 --entrypoint sh kairos-operator:latest -c 'cp /backups/kairos-manual-20270115T090000Z.dump* /salida/'
```

### Qué comprueba el manifiesto

El manifiesto guarda la huella SHA-256 y el tamaño del fichero, los del volcado sin cifrar, la versión del esquema, la hora y una huella por tabla. Una copia sin manifiesto está incompleta.

> El manifiesto detecta corrupción, no manipulación. Quien pueda escribir en el directorio puede cambiar la copia y su manifiesto a la vez. Protege el directorio y guarda las huellas en otro sitio si eso te preocupa.

### Cifrar una copia manual

`memory-admin` no ve la carpeta `backup-config/`. Monta las claves públicas en la orden e indica dónde están:

```sh
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_BACKUP_RECIPIENTS_FILE=/run/keys/recipients.txt -v "$PWD/backup-config/recipients.txt:/run/keys/recipients.txt:ro" memory-admin backup --output /backups/kairos-manual-20270115T100000Z.dump
```

La copia se llama `<nombre>.dump.age`. El volcado en claro no llega a escribirse en el disco. Con `-e MEMORY_BACKUP_REQUIRE_ENCRYPTION=1` la copia falla si no hay claves públicas, en vez de guardarse en claro.

### Borrar copias antiguas

Añade `--prune` a una copia nueva. Conserva las 7 más recientes, o las que digas con `--keep N`:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backup --output /backups/kairos-manual-20270116T090000Z.dump --prune --keep 14
```

Solo borra copias completas con el nombre de Kairos, y siempre deja al menos `N` verificadas. No toca otros ficheros, enlaces, copias sin manifiesto ni copias fechadas en el futuro: las lista en `skipped`. No es una auditoría de las antiguas, que se borran sin volver a leerlas.

### Cuánto tarda

Además del volcado, Kairos lee cada fila para calcular su huella. En un equipo de desarrollo fueron unos 2 ms por cada vector de 768 dimensiones: 30.000 filas, un minuto. El despliegue da 3.600 s a cada orden de copia; en una base de varios GB mide antes y sube `--backup-timeout`.

## Copia externa programada

El servicio opcional `memory-backup` hace un ciclo cada 24 horas: copia cifrada, comprobación, envío al destino, lectura de vuelta de la huella y retención en los dos sitios.

### Prepararla

1. **Crea las claves fuera del servidor.** En otro equipo con `age` instalado:

   ```sh
   age-keygen -o identity.txt
   ```

   `identity.txt` es la clave **privada**. Copia al servidor solo la línea pública (`age1…`).

   > **Si pierdes la clave privada, pierdes las copias.** No hay forma de recuperarlas. Guárdala fuera del servidor, con una segunda copia en otro lugar. No la montes en ningún contenedor de los servicios.

2. **Deja la clave pública** en `backup-config/recipients.txt`, una por línea. `#` empieza un comentario.
3. **Elige el destino** en `.env`:

   | Destino | Valor | Preparación |
   |---|---|---|
   | Una carpeta montada | `MEMORY_BACKUP_DESTINATION=dir:/offsite/kairos` | `MEMORY_BACKUP_OFFSITE_DIR` es la carpeta del equipo que se monta en `/offsite`. Crea dentro el directorio `kairos` antes de empezar |
   | Un remoto de rclone | `MEMORY_BACKUP_DESTINATION=rclone:<remoto>:<ruta>` | Pon tu `rclone.conf` en `backup-config/`. No lo subas nunca al repositorio |

   En Linux, el contenedor usa el usuario 10001: la carpeta de destino debe permitirle escribir, y `backup-config/` leer.

4. **Arranca el servicio.** Para una carpeta:

   ```sh
   docker compose --profile backup up -d memory-backup
   ```

   Para rclone, añade el fichero que le da salida a Internet:

   ```sh
   docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup
   ```

5. **Comprueba el primer ciclo** con `docker compose logs memory-backup`, y que la copia y su `.json` están en el destino.
6. **Ensaya la restauración** con esa copia. Hasta entonces no sabes si sirve.

Da a cada instalación su propio destino. La retención remota borra según los manifiestos que encuentra, así que dos instalaciones en el mismo sitio se borrarían copias.

### Ajustes

| Variable | Por defecto | Uso |
|---|---|---|
| `MEMORY_BACKUP_DESTINATION` | vacío | Destino. Sin valor, el servicio no arranca |
| `MEMORY_BACKUP_INTERVAL` | `24h` | Tiempo entre ciclos (`s`, `m`, `h`, `d`), de 1 segundo a 30 días |
| `MEMORY_BACKUP_KEEP` | `7` | Copias en el volumen local |
| `MEMORY_BACKUP_REMOTE_KEEP` | `30` | Copias en el destino |
| `MEMORY_BACKUP_CONFIG_DIR` | `./backup-config` | Carpeta con `recipients.txt` y `rclone.conf` |
| `MEMORY_BACKUP_OFFSITE_DIR` | `./offsite` | Carpeta del equipo para un destino `dir:` |

Después de cambiar un valor, repite la orden `up` del paso 4.

### Qué pasa cuando falla

- No se borra ninguna copia local. El ciclo siguiente reenvía las copias recientes que falten en el destino.
- Una copia sin cifrar nunca sale del servidor. Las que deja cada despliegue (`kairos-before-*`) aparecen en `offsite.skipped_plain` y como el aviso `backup_offsite_plain_skipped`. No es un fallo.
- `kairos_backup_offsite_success` pasa a 0 en el fichero `kairos-offsite.prom` del volumen de copias. Alerta también si `kairos_backup_offsite_last_run_timestamp_seconds` deja de avanzar ([supervisión](operations-monitoring.es.md#qué-vigilar)).
- Los registros muestran `backup_offsite_failed` (problema con el destino) o `backup_cycle_failed` (cualquier otra etapa), con un código y sin rutas ni credenciales.

La retención remota comprueba la copia recién enviada, no las antiguas. Verifica alguna antigua de vez en cuando.

### Cambiar de clave

Añade la línea pública nueva a `recipients.txt` y recrea el servicio. Conserva la privada anterior mientras exista alguna copia hecha solo con ella.

## Restaurar desde la copia externa

Este procedimiento restaura una copia en un PostgreSQL nuevo y comprueba que el contenido es idéntico al original. Para practicarlo con datos sintéticos usa [`scripts/rehearse-restore.py`](../scripts/rehearse-restore.py). **No toca la base en uso.** Hazlo en otro equipo con Docker, porque necesita la clave privada `age` y deja los datos en claro mientras trabajas.

Necesitas las imágenes `kairos-operator:latest` y `kairos-postgres:latest`. Se construyen desde el repositorio, en la misma versión que hizo la copia: `docker compose --profile memory --profile memory-admin build memory-postgres memory-admin`.

En las órdenes, sustituye `<copia>` por el nombre real, por ejemplo `kairos-cycle-20270115T030000000000Z.dump.age`, y `<marca>` por letras minúsculas y números. Son para una terminal de Linux o macOS; en Windows usa WSL.

1. **Prepara una carpeta privada.** Los contenedores usan el usuario 10001, así que las subcarpetas deben ser legibles y escribibles por él; la carpeta que las contiene, solo por ti:

   ```sh
   mkdir -m 700 kairos-restore && cd kairos-restore
   mkdir -m 777 restore keys
   ```

2. **Descarga la copia y su manifiesto** a `restore/`:

   ```sh
   cp /mnt/offsite/kairos/<copia> /mnt/offsite/kairos/<copia>.json restore/
   # o, con rclone:
   rclone copyto <remoto>:<ruta>/<copia> restore/<copia>
   rclone copyto <remoto>:<ruta>/<copia>.json restore/<copia>.json
   chmod 644 restore/*
   ```

3. **Comprueba la descarga.** No necesita la clave. Debe decir `"status": "verified"` y `"encrypted": true`:

   ```sh
   docker run --rm --network none -v "$PWD/restore:/work:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin verify-backup --backup /work/<copia>
   ```

4. **Descifra con la clave privada.** Copia `identity.txt` a `keys/` y dale lectura con `chmod 644 keys/identity.txt`:

   ```sh
   docker run --rm --network none -v "$PWD/keys:/keys:ro" -v "$PWD/restore:/restore" --entrypoint age kairos-operator:latest --decrypt -i /keys/identity.txt -o /restore/plain.dump /restore/<copia>
   ```

5. **Comprueba el contenido descifrado.** Debe decir `"verified": "content"`:

   ```sh
   docker run --rm --network none -v "$PWD/restore:/restore:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin verify-backup --backup /restore/plain.dump --manifest /restore/<copia>.json
   ```

6. **Arranca un PostgreSQL nuevo**, sin puertos y en una red sin salida. No tiene contraseña porque nadie más está en esa red:

   ```sh
   docker network create --internal kairos-restore-net
   docker run -d --name kairos-restore-pg --network kairos-restore-net -e POSTGRES_DB=agent_memory -e POSTGRES_USER=memory -e POSTGRES_HOST_AUTH_METHOD=trust kairos-postgres:latest
   docker exec kairos-restore-pg pg_isready -h 127.0.0.1 -U memory -d agent_memory
   ```

   Repite la última orden hasta que diga `accepting connections`. Después crea la base vacía. Su nombre debe empezar por `memory_restore_`:

   ```sh
   docker exec kairos-restore-pg psql -U memory -d agent_memory -v ON_ERROR_STOP=1 -c "CREATE DATABASE memory_restore_<marca>"
   echo "postgresql://memory@kairos-restore-pg:5432/memory_restore_<marca>" > restore/target.dsn
   chmod 644 restore/target.dsn
   ```

7. **Restaura y compara.** `MEMORY_DSN` es obligatoria, pero con `--from-manifest` no se usa: por eso apunta a un nombre que no existe:

   ```sh
   docker run --rm --network kairos-restore-net -e MEMORY_DSN=postgresql://memory@source.invalid:5432/agent_memory -v "$PWD/restore:/restore:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin restore-check --backup /restore/plain.dump --target-dsn-file /restore/target.dsn --from-manifest /restore/<copia>.json
   ```

   El resultado correcto es `"status": "restored_and_content_verified"`: todas las tablas coinciden con el manifiesto. Si no, `backup_restore_mismatch` nombra las que difieren.

8. **Borra lo que está en claro** cuando termines: `restore/plain.dump`, la copia de trabajo de la clave y el servidor temporal.

   ```sh
   docker rm --force --volumes kairos-restore-pg
   docker network rm kairos-restore-net
   rm -f restore/plain.dump keys/identity.txt
   ```

Si tienes `age` instalado, el paso 4 también se puede hacer sin contenedor: `age --decrypt -i keys/identity.txt -o restore/plain.dump restore/<copia>`.

Con una copia **sin cifrar** salta el paso 4 y usa el fichero `.dump` directamente: en el paso 7, `--from-manifest` sin valor lee `<copia>.json`.

### Restaurar y poner en servicio con una orden

Es el camino de vuelta cuando los datos en uso están dañados o se pierde el servidor. Vale para el despliegue avanzado, desde la 0.14.0; el paquete rápido tiene [la suya](#recuperar-el-paquete-rápido). Ejecútala en el servidor, desde la raíz del repositorio, en la versión que hizo la copia o en una posterior:

```sh
python scripts/restore-memory.py --copy /ruta-privada/<copia>.dump.age --identity /ruta-privada/identity.txt
```

Así solo dice qué haría. Añade `--apply` para hacerlo. Necesita el fichero de la copia y su manifiesto, `<copia>.json`, en la misma carpeta. Con una copia sin cifrar no hace falta `--identity`. Una que siga en el volumen `memory-backups`, como las `kairos-before-*` de cada despliegue, se da así: `--copy volume:<copia>.dump`.

**Qué hace.** Con Kairos en marcha, construye las imágenes, restaura la copia en una base nueva y la compara con su manifiesto, tabla a tabla. Si algo falla hasta ahí, nada ha cambiado. Después para los servicios, vuelve a aplicar lo que se retiró desde la copia, intercambia las dos bases y arranca. **La base anterior nunca se borra.**

**Qué no vuelve con la copia.** La orden lo mira en la base que está en uso:

- Los textos que borraste con [`erase-text`](operations-erase.es.md) se borran otra vez.
- Las claves revocadas, los usuarios desactivados, los permisos quitados, las invitaciones usadas y las cuentas de Google desvinculadas siguen cerrados. Las sesiones del portal se cierran todas.
- Los usuarios creados después de la copia no estarán: te dice cuántos son, para que los invites otra vez. La captura de cada proyecto y los límites de cada clave vuelven a los de la copia.

Todo lo escrito después de la copia deja de verse. Sigue en la base anterior, y la orden te enseña cómo volver a ella:

```sh
python scripts/restore-memory.py --undo --apply
```

`--undo` pone en servicio la base anterior, repite en ella solo lo que se borró o se cerró desde la restauración, y conserva la restaurada. Si en la anterior hay usuarios, claves o permisos que no están en la que usas, te dice cuántos son: míralos al acabar.

**La clave privada** se lee en un contenedor sin red. La orden no la copia ni cambia sus permisos, y deja de necesitarla al acabar: quítala del servidor. Si no quieres llevarla allí, descifra la copia en otro equipo con los pasos de arriba y da el fichero descifrado con el manifiesto de la copia: `--copy plain.dump --manifest <copia>.json`. Mientras trabaja, la copia está en claro en `restore-<proyecto>/work`, dentro del directorio de tus secretos; la borra al terminar, también si falla.

| Si dice | Qué hacer |
|---|---|
| `The database in use cannot be read or is empty`, `another one was in use when this copy was made` o `could not be compared with the copy` | Nadie puede saber todo lo que se retiró. Con `--accept-unknown` sigue: cierra las sesiones, **revoca todas las claves** (`--keep-keys` las deja como en la copia) y retira lo que la base en uso sí sabe. Después revisa usuarios, permisos y cuentas de Google, y repite los `erase-text` que tengas apuntados |
| `Nobody can tell whether these projects were erased whole after the copy` | La copia es más antigua que la auditoría, o el proyecto ya se había borrado antes de la copia y se siguió usando. Si borraste el proyecto entero, añade `--project-erased <id>`; si fueron solo algunas memorias o documentos, `--project-kept <id>` |
| `This copy is older than your last restore` | Lo que se borró o se cerró después de esa copia solo está en la base que apartó tu última restauración. Vuelve a ella con `--undo --apply` y restaura entonces la copia |
| `nobody can tell whether the same number is the same text` | Solo con `--undo` y una [retención de eventos](operations-tuning.es.md) puesta. Borraste esas versiones después de restaurar y ya no se puede saber si en la base anterior son el mismo texto. Sigue con `--accept-unknown`, míralas y borra con `erase-text` las que sobren |
| `The copy is of a later version of Kairos` | Actualiza el repositorio a la versión que hizo la copia, o a una posterior |
| `restore_no_admin` | No quedaría ningún administrador que pueda entrar. Sigue con `--accept-no-admin` y, al acabar, da una cuenta de Google a uno con [`link-identity`](identity.es.md) |
| `Command unavailable or timed out` mientras restaura o compara | Una base grande necesita más de la hora que tiene cada orden. No ha cambiado nada: repite la orden con `--backup-timeout 14400`, que son cuatro horas |
| `There may be no room` | Libera sitio: hace falta el de otra base más. Es una estimación prudente |
| `the databases ARE exchanged and the start did not end` | Repite la misma orden, que sigue donde se quedó, o usa `--undo` |

**Cuánto tarda.** En el ensayo, con una base muy pequeña y un equipo muy cargado, la orden entera tardó entre 6 y 7 minutos, y Kairos estuvo parado unos tres. Con más datos, restaurar y comparar tardan más, pero mientras tanto Kairos sigue en marcha. Medido con 2 procesadores, también en un equipo muy cargado:

| Memorias | Restaurar y comparar | Con `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM=1GB` en tu `.env` |
|---|---|---|
| 40.000 | 12 minutos | No hace falta |
| 100.000 | 43 minutos | 31 minutos |

La orden da una hora a esos dos pasos. Con una base más grande, añade `--backup-timeout 14400`, que son cuatro horas. Lo que borraste para siempre después de la copia se repite con Kairos parado: con 40.000 memorias, menos de 2 segundos por cada borrado.

**Si se corta** porque se apaga el equipo o cierras el terminal, repite la misma orden. Si las bases no se habían intercambiado, vuelve a arrancar lo que había, limpia el intento y empieza de nuevo. Si ya se habían intercambiado, termina.

**En un servidor nuevo** añade `--fresh --accept-unknown`. Necesitas el repositorio, la copia y tres cosas que **no van en ella**: tu `.env`, el directorio de `MEMORY_SECRETS_DIR` y la clave privada. Guárdalas aparte desde hoy. Al acabar, [prepara la copia programada](#prepararla) y [la sonda](operations-monitoring.es.md#ponerla-en-marcha) otra vez.

> **Un `erase-text` posterior no llega a las bases que se conservan**, `agent_memory_before_*` y `agent_memory_undone_*`: guardan sus textos. Cuando estés seguro, bórralas con la orden que se enseña al final, y con ellas el fichero `open-….json` que nombra, que guarda los identificadores de las cuentas de Google. No se puede deshacer.

### Poner en servicio la base restaurada

Es el camino de vuelta cuando se pierde el servidor o su volumen de datos, o cuando los datos en uso están dañados. Es el procedimiento manual, por si [la orden](#restaurar-y-poner-en-servicio-con-una-orden) no te sirve: la copia entra en una segunda base junto a la activa, se compara con su manifiesto y solo entonces las dos intercambian el nombre. La base anterior se conserva hasta que la borres.

Si solo falla la versión nueva y los datos están bien, no restaures: usa [`--rollback`](operations-upgrade.es.md#volver-a-la-versión-anterior---rollback).

**Un texto que borraste después de esta copia vuelve con ella**, y la auditoría restaurada no dice que se borró. Repite [`erase-text`](operations-erase.es.md) antes de que nadie use la base restaurada. **También vuelven los accesos que retiraste**: claves revocadas, usuarios desactivados y permisos. A mano tienes que cerrarlos tú; la orden de arriba lo hace sola.

Necesitas:

- La copia descifrada `plain.dump` y su manifiesto `<copia>.json`, comprobados con los pasos 1 a 5 de arriba, en una carpeta privada del servidor. **Si la copia está sin cifrar y sigue en el volumen `memory-backups`**, como las que deja cada despliegue (`kairos-before-*`), no hace falta sacarla: el paso 4 dice cómo.
- Tu `.env` y el directorio de `MEMORY_SECRETS_DIR` con `dsn`, `postgres_password` y `google_client_secret`. No están en la copia.
- El repositorio en la versión que hizo la copia, o en una posterior.

Todo lo escrito después de la copia se pierde. Ejecuta las órdenes desde la raíz del repositorio, en el mismo terminal. Para ensayarlas antes con un [proyecto aislado](operations-upgrade.es.md#ensayar-un-despliegue), añade a **cada** `docker compose` el `-p`, el `--env-file` y los dos `-f` de esa sección, y a cada `deploy-memory.py` sus opciones: sin ellos, las órdenes actúan sobre tu instalación real.

1. **Solo en un servidor nuevo, o si el volumen de datos ya no existe,** crea una instalación vacía con tu `.env` y tus secretos. Nunca sustituye un secreto que exista:

   ```sh
   python scripts/deploy-memory.py --apply --fresh
   ```

   No hagas caso al aviso de la cuenta sin identidad de Google: las cuentas vienen en la copia. Si el servidor conserva su base, sáltate este paso.
2. **Para todo lo que usa la base.** PostgreSQL sigue en marcha:

   ```sh
   docker compose --profile memory --profile backup --profile probe --profile alerts stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe memory-alerts
   ```

3. **Crea la segunda base** y el fichero con su dirección. Las dos primeras líneas son tus carpetas; `<marca>` son letras minúsculas y cifras. La tercera crea la carpeta si te saltaste los pasos 1 a 5 de la copia externa:

   ```sh
   RESTORE=/ruta-privada/kairos-restore/restore
   SECRETS=/ruta-privada/kairos-secrets
   [ -d "$RESTORE" ] || (umask 077 && mkdir -p "$RESTORE" && chmod 755 "$RESTORE")
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d agent_memory -c "CREATE DATABASE memory_restore_<marca>"
   sed 's#/agent_memory#/memory_restore_<marca>#' "$SECRETS/dsn" > "$RESTORE/target.dsn"
   chmod 644 "$RESTORE"/*
   ```

4. **Restaura y compara.** Debe decir `"status": "restored_and_content_verified"`. Con cualquier otra cosa, no sigas: la base activa no ha cambiado.

   ```sh
   docker compose --profile memory --profile memory-admin run --rm --no-deps -v "$RESTORE:/restore:ro" memory-admin restore-check --backup /restore/plain.dump --target-dsn-file /restore/target.dsn --from-manifest /restore/<copia>.json
   ```

   Con una copia sin cifrar que está en el volumen `memory-backups`, usa `--backup /backups/<copia>` y `--from-manifest` sin valor. Esto lista las copias, la más reciente al final:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps --entrypoint ls memory-admin -1tr /backups
   ```

   Para probar con otra copia, repite los pasos 3 y 4 con otra `<marca>`.
5. **Intercambia los nombres:**

   ```sh
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "ALTER DATABASE agent_memory RENAME TO agent_memory_anterior"
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "ALTER DATABASE memory_restore_<marca> RENAME TO agent_memory"
   ```

   Si responde `is being accessed by other users`, queda algún servicio en marcha: vuelve al paso 2. Para deshacer el cambio, renómbralas al revés.
6. **Despliega como siempre.** Hace su propia copia, migra el esquema si la versión es posterior y arranca los servicios:

   ```sh
   python scripts/deploy-memory.py --apply
   ```

   **No arranca la copia programada, la sonda ni los avisos**, porque las paró el paso 2. Si las usas, vuelve a arrancarlas, la copia con la misma orden que en [Prepararla](#prepararla):

   ```sh
   docker compose --profile backup up -d memory-backup
   docker compose --profile probe up -d memory-probe
   docker compose --profile alerts up -d memory-alerts
   ```

   En un servidor nuevo, antes devuelve `backup-config/` a su sitio y [prepara la sonda](operations-monitoring.es.md#ponerla-en-marcha) otra vez: su clave estaba en el volumen perdido.
7. **Compruébalo.** Un agente funciona con la clave que tenía, y tú entras con **Entrar con Google**. Las sesiones del portal vuelven como estaban en la copia: cierra en **Mi cuenta** las que no reconozcas.
8. **Limpia** cuando estés seguro. La primera línea borra los datos en claro; la segunda, la base anterior, para siempre:

   ```sh
   rm -f "$RESTORE/plain.dump" "$RESTORE/target.dsn"
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "DROP DATABASE agent_memory_anterior"
   ```

   Si probaste con otras copias, borra sus bases igual: `memory_restore_<marca>`.

## Comprobar copias sin restaurarlas a mano

**Durante un despliegue**, `--verify-backup` restaura la copia en un PostgreSQL temporal, sin red hacia fuera, y la compara antes de migrar. Si difiere, el despliegue se detiene sin migrar. Si la copia está cifrada, solo comprueba su huella (`integrity_only`), porque la clave privada no está en el servidor.

**Ensayo completo automático**, con datos inventados, una clave temporal y un proyecto aislado que se borra al final:

```sh
python scripts/rehearse-restore.py --project-name kairos-ops-ensayo --embed-stub
```

El nombre debe empezar por `kairos-ops-`. Restaura una copia cifrada, la pone en servicio con [la orden](#restaurar-y-poner-en-servicio-con-una-orden), vuelve atrás y la restaura en un servidor vacío. Con `--cuts` además corta la orden en cada paso; tarda mucho más. Termina con `restored_and_content_verified`, o con `incomplete: …` si no pudo borrar algo. No usa tu Ollama ni tu instalación, y por eso tampoco demuestra que *tus* copias se restauren: para eso sigue el procedimiento de arriba, al menos cada vez que cambies de destino o de clave.

## Códigos de error

| Código | Qué significa | Qué hacer |
|---|---|---|
| `backup_not_found` | El fichero no existe, o no es un fichero normal | Revisa la ruta *dentro del contenedor* |
| `backup_manifest_missing` | Falta `<copia>.json`: copia interrumpida o descarga a medias | Descarga los dos ficheros o usa otra copia |
| `backup_manifest_invalid` | El manifiesto está dañado o es de otra copia | Usa otra copia |
| `backup_manifest_format_unsupported` | Manifiesto de un formato antiguo | Haz una copia nueva |
| `backup_checksum_mismatch` | El fichero no es el que se guardó | No lo uses. Vuelve a descargarlo o usa otra copia |
| `backup_encryption_required` | Se exige cifrado y no hay claves públicas | Revisa `recipients.txt` |
| `backup_recipients_invalid` | `recipients.txt` está vacío, no se puede leer o contiene una clave privada | Deja solo claves públicas `age1…` |
| `backup_recipients_mismatch` | La copia está cifrada para otras claves | Usa la clave que le corresponde |
| `backup_encryption_unavailable`, `backup_encryption_failed` | `age` no está o ha fallado | Comprueba que la imagen es `kairos-operator` y el espacio libre |
| `backup_dump_unavailable` | No se pudo ejecutar `pg_dump` | Comprueba que la imagen es `kairos-operator` |
| `backup_destination_invalid` | El destino falta, no es `dir:` ni `rclone:`, o es el propio directorio local | Corrige `MEMORY_BACKUP_DESTINATION` |
| `backup_offsite_failed` | El destino no responde, no deja escribir o no tiene espacio | Comprueba permisos, credenciales, espacio y, con rclone, el segundo fichero Compose |
| `backup_keep_invalid`, `backup_config_invalid` | Un valor de configuración no es válido | El mensaje nombra la variable |
| `backup_prune_failed` | La copia es buena, pero no se pudo borrar alguna antigua | Revisa permisos del directorio |
| `backup_created_in_the_future` | Aparece en `skipped`: la fecha del manifiesto está más de un día en el futuro | Corrige el reloj del equipo |
| `backup_encrypted` | Intentas restaurar sin descifrar | Descifra antes |
| `backup_restore_mismatch` | Alguna tabla restaurada difiere | No uses esa copia. Prueba con otra |

## Copiar el paquete rápido

El paquete rápido no incluye `memory-admin` ni la copia programada. Se copia parado, y sus seis volúmenes van **siempre juntos**: la contraseña de uno abre los datos de otro. El guion `kairos-backup` lo hace con una orden, y restaura con otra. Solo necesita Docker, y sirve para instalaciones de la 0.6.0 o posteriores.

**Dónde está.** El ZIP lo trae junto a `compose.yaml`, desde la 0.10.0. Si instalaste con `kairos-compose.yaml`, descárgalo en la misma carpeta: [kairos-backup.ps1](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.ps1) para Windows, o [kairos-backup.sh](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sh) para Linux y macOS. Para comprobarlo, descarga también [kairos-backup.sha256](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sha256), que tiene las huellas de los dos. En Windows, esto debe responder `True`:

```powershell
Select-String -Quiet (Get-FileHash kairos-backup.ps1).Hash kairos-backup.sha256
```

En Linux debe responder `OK`. En macOS, escribe `shasum -a 256 -c` en lugar de `sha256sum -c`:

```sh
grep 'kairos-backup.sh$' kairos-backup.sha256 | sha256sum -c
```

En Windows, con PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy C:\copias-kairos\2027-01-15
```

En Linux o macOS:

```sh
sh kairos-backup.sh copy ~/copia-kairos-2027-01-15
```

La carpeta tiene que ser nueva: la orden nunca escribe sobre una copia. En Linux y macOS, la carpeta que la contiene debe existir. Si no das ninguna, crea `kairos-copy-<fecha>` donde estés. Si tu proyecto no se llama `kairos`, añade `-Project nombre` en Windows o `--project nombre` en Linux y macOS. `docker compose ls` muestra su nombre: después de una restauración suele ser `kairos2`. Sin nombre, la orden se niega a copiar un `kairos` parado mientras otro Kairos está en marcha, porque sus datos serían antiguos.

**Qué hace:**

1. Comprueba que están los seis volúmenes, que no los usa otro contenedor, que Docker puede escribir en la carpeta, que hay sitio y que el fichero Compose es el de la versión instalada. Si algo falla, termina sin parar nada.
2. Para Kairos. Los agentes y el portal no funcionan hasta que termina.
3. Copia cada volumen en un fichero `.tar`, y compara el SHA-256 del fichero con el del volumen, leído otra vez. Guarda también el fichero Compose, tu `.env`, la versión y la lista de huellas, `SHA256SUMS`.
4. Vuelve a arrancar lo que estaba en marcha, también si algo falla o pulsas Ctrl+C. Lo que ya estaba parado sigue parado.

Los mensajes están en inglés. La copia es buena si ves `The copy is valid` (la copia es válida) y la carpeta no contiene `INVALID.txt`, aunque el código no sea 0. Si no, bórrala y repite. Con una copia buena, un código distinto de 0 indica que Kairos no ha vuelto a arrancar: conserva la copia y arranca Kairos con `docker compose -p kairos start`. Haz lo mismo si cierras la ventana o se apaga el equipo a medias: esa copia no es buena.

> La copia contiene contraseñas, claves de proveedor y el secreto del cliente de Google. El guion deja la carpeta abierta solo a tu usuario, pero no la cifra. Si el disco no tiene permisos, como muchas memorias USB, lo dice con `WARNING`. Guárdala cifrada y en otro equipo, y no la hagas en una carpeta que se sincronice con la nube, como OneDrive o Dropbox.

**Antes de actualizar Kairos**, páralo primero con `docker compose -p kairos stop`, o con el nombre de tu proyecto: la copia lo deja parado, y no se escribe nada entre la copia y la actualización. Si ya has puesto el `kairos-compose.yaml` nuevo en lugar del anterior, da el anterior con `-Compose` o `--compose`, por ejemplo `--compose kairos-compose-previous.yaml`.

**Con Portainer**, ejecuta la orden en una terminal del servidor, porque Portainer no puede parar un stack y copiar sus volúmenes en un solo paso. Reúne en una carpeta el fichero Compose que subiste y un `.env` con las variables que cambiaste en el stack. Después da el nombre del stack y ese fichero:

```sh
sh kairos-backup.sh copy --project kairos --compose kairos-compose.yaml
```

### Recuperar el paquete rápido

> **Restaura solo copias que hayas hecho tú y que nadie más haya podido cambiar.** `SHA256SUMS` detecta daños, no manipulación: quien cambia una copia puede cambiar también sus huellas. El fichero Compose de una copia decide qué se ejecuta en tu equipo.

Todo lo escrito después de la copia se pierde, y **un texto que borraste después vuelve**: repite [`erase-text`](operations-erase.es.md) cuando la restaurada esté en marcha. La orden restaura **al lado** de lo que tienes, con otro nombre de proyecto, y no arranca nada:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 restore C:\copias-kairos\2027-01-15
```

```sh
sh kairos-backup.sh restore ~/copia-kairos-2027-01-15
```

Comprueba la copia con su `SHA256SUMS`, crea los seis volúmenes de `kairos2`, los rellena y los compara con la copia. Nunca escribe en un volumen que exista. En la carpeta donde estés crea `kairos2`, con el fichero Compose y el `.env` de la copia. Para usar otro nombre, añade `-Project nombre` o `--project nombre`. En un equipo nuevo puede ser `kairos`, el mismo de antes.

Si dice que la copia `was not checked` (no se ha comprobado), la copia puede ser buena: Docker no ha podido descargar la imagen, arrancarla o leer los ficheros. No la borres. Resuélvelo y repite.

Al final muestra las órdenes que faltan, con tus rutas:

1. **Quitar los contenedores del Kairos que está en marcha**, si hay uno en este equipo, se llame como se llame: dos no pueden usar el mismo puerto ni la misma red. Sin `-v`, sus volúmenes se quedan. Nunca uses `down -v`: los borra todos.
2. **Arrancar la restaurada.** Compose avisa de que los volúmenes no los creó Docker Compose. Es lo esperado: no cambies nada.
3. **Para volver** a la que estaba en marcha, quitar los contenedores de la restaurada y arrancar la otra. También muestra la vuelta a una que ya estaba parada, y lo dice, porque sus datos pueden ser más antiguos. Guarda estas órdenes: al quitar los contenedores, Docker olvida dónde estaban sus ficheros.

Desde entonces el proyecto se llama `kairos2`: escribe ese nombre en lugar de `kairos` en **todas** las órdenes de las guías que llevan `-p kairos`, y dáselo al guion con `--project` o `-Project`. Con el nombre anterior, las órdenes actúan sobre la instalación anterior, con datos antiguos.

- **Con el ZIP**, carga antes las imágenes de la versión que hizo la copia: `docker image load -i images.tar`, en su carpeta. Con `kairos-compose.yaml`, Docker las descarga.
- **Con Portainer**, ejecuta la orden en una terminal del servidor. Después para el stack anterior y crea uno llamado `kairos2` con el `compose.yaml` y las variables de la carpeta nueva, en lugar de la orden que lo arranca. No borres los volúmenes del stack anterior.

**Compruébalo:** un agente funciona con la clave que tenía, y tú entras con **Entrar con Google**. Si ha cambiado la dirección con la que se abre Kairos, [cámbiala](../packaging/standalone/README.es.md#cambiar-de-cliente-de-correo-o-de-dirección) antes. Practícalo una vez antes de necesitarlo, con `--project kairos-test`, y [descártala](#descartar-una-restauración) después.

### Descartar una restauración

Para una restauración de prueba, o que no terminó. **Esto no se puede deshacer:** los datos de los seis volúmenes que borres se pierden para siempre. Antes de empezar, ten una [copia buena](#copiar-el-paquete-rápido) del Kairos que usas, en otro disco. Si la restaurada es ahora el Kairos que usas, no sigas esta sección.

Docker se niega a borrar los volúmenes de una instalación que tiene contenedores, y eso protege la tuya. Por eso la tuya va primero, y aquí nunca se quitan sus contenedores. El ejemplo borra `kairos-test`, restaurada con `--project kairos-test`. Si diste otro nombre, escríbelo en lugar de `kairos-test`.

1. **Vuelve al Kairos que usas**, con las órdenes que `restore` mostró bajo `To go back`: quitan los contenedores de la prueba y arrancan el tuyo. Si nunca arrancaste la prueba, el tuyo sigue en marcha: continúa.
2. **Mira qué está en marcha:**

   ```sh
   docker compose ls
   ```

   El Kairos que usas tiene que aparecer en la lista, y el que vas a borrar no. Si falta el tuyo, o aparece el otro, **para aquí**: ibas a borrar el que no es, o el paso 1 no ha terminado.
3. **Borra los seis volúmenes** de la prueba, por su nombre completo y sin `-f`:

   ```sh
   docker volume rm kairos-test_memory-postgres-data kairos-test_db-password kairos-test_api-dsn kairos-test_settings kairos-test_provider kairos-test_identity
   ```

   Si Docker responde `volume is in use`, no ha borrado ese volumen: el nombre es el de una instalación con contenedores. No los quites para insistir: vuelve al paso 2. Si la restauración no terminó, puede responder `no such volume` para alguno.
4. **Borra la carpeta** `kairos-test`, que tiene contraseñas en su `.env`.

No uses nunca `docker volume prune` ni `down -v`: no preguntan qué volúmenes.

### A mano, sin el guion

Para una instalación 0.5.0, que solo tiene cinco volúmenes (quita `identity` de las listas), o un equipo que no te deja ejecutar guiones. Mira antes el nombre de tu proyecto con `docker compose ls`. Si no es `kairos`, cámbialo en `-p kairos` y en `kairos_${v}`: con el nombre equivocado copias datos antiguos, o volúmenes vacíos. Para copiar, en Linux o macOS:

```sh
docker compose -p kairos stop
mkdir -m 700 kairos-copia &&
for v in memory-postgres-data db-password api-dsn settings provider identity; do
  docker run --rm -e V="$v" -v "kairos_${v}:/source:ro" -v "$PWD/kairos-copia:/copy" alpine sh -c 'tar -C /source -cpf /copy/$V.tar . && tar -C /source -cpf - . | cmp - /copy/$V.tar' || { echo "NO COPIADO: kairos_${v}"; break; }
done
docker compose -p kairos start
```

En Windows, con PowerShell:

```powershell
docker compose -p kairos stop
if (New-Item -ItemType Directory kairos-copia) {
  foreach ($v in 'memory-postgres-data', 'db-password', 'api-dsn', 'settings', 'provider', 'identity') {
    docker run --rm -e "V=$v" -v "kairos_${v}:/source:ro" -v "${PWD}/kairos-copia:/copy" alpine sh -c 'tar -C /source -cpf /copy/$V.tar . && tar -C /source -cpf - . | cmp - /copy/$V.tar'
    if ($LASTEXITCODE) { Write-Host "NO COPIADO: kairos_${v}"; break }
  }
}
docker compose -p kairos start
```

Si `kairos-copia` ya existe no se copia nada, para no perder una copia anterior: cambia el nombre en los dos sitios. Si ves `NO COPIADO`, esa copia no sirve. Guarda con la copia `kairos-compose.yaml` y tu `.env`. Si copias para actualizar, no ejecutes la última línea.

Para restaurar, quita los contenedores del Kairos que está en marcha, sin `-v`. Escribe el nombre que muestra `docker compose ls` en lugar de `NAME`:

```sh
docker compose -p NAME down
```

Después rellena volúmenes nuevos, con el prefijo `kairos2_`. Si tu Kairos ya se llama `kairos2`, usa otro nombre aquí y en la última orden. En Linux o macOS:

```sh
for v in memory-postgres-data db-password api-dsn settings provider identity; do
  docker run --rm -e V="$v" -v "kairos2_${v}:/target" -v "$PWD/kairos-copia:/copy:ro" alpine sh -c 'test $(ls -A /target | wc -l) = 0 && tar -C /target -xpf /copy/$V.tar' || { echo "NO RECUPERADO: kairos2_${v}"; break; }
done
```

En Windows, con PowerShell:

```powershell
foreach ($v in 'memory-postgres-data', 'db-password', 'api-dsn', 'settings', 'provider', 'identity') {
  docker run --rm -e "V=$v" -v "kairos2_${v}:/target" -v "${PWD}/kairos-copia:/copy:ro" alpine sh -c 'test $(ls -A /target | wc -l) = 0 && tar -C /target -xpf /copy/$V.tar'
  if ($LASTEXITCODE) { Write-Host "NO RECUPERADO: kairos2_${v}"; break }
}
```

Si ves `NO RECUPERADO`, no sigas: ese volumen no estaba vacío, o su `.tar` falta o está dañado. Si no, arráncalo con `docker compose -p kairos2 -f kairos-compose.yaml up -d`, con el fichero Compose de la versión que hizo la copia.

Estas órdenes usan la imagen pública `alpine`. **Sin conexión**, usa la de la API que vino en el ZIP: escribe `--user 0 --entrypoint sh kairos-local/api:<versión> -c` en lugar de `alpine sh -c`.

[English](README.md) · **Español**

# Kairos · Instalación rápida en Docker o Portainer

Paquete para un único host Linux x86-64 con Docker Engine 28+, o Docker Desktop con contenedores Linux. Requiere Compose 2.33.1+ por la prioridad de las redes. En Portainer utiliza Docker Standalone con un motor de Compose compatible. No se ha preparado para Swarm. El ZIP de distribución incluye los modelos y las imágenes.

A Kairos se entra con una cuenta de Google. No tiene contraseñas. Los agentes usan claves de API y no necesitan Google.

## Antes de empezar

1. **Decide la dirección definitiva.** En el propio equipo sirve `http://127.0.0.1:5173` o `http://localhost:5173`: usa siempre la misma. En un servidor remoto prepara antes un proxy HTTPS con un nombre de dominio, que conserve la cabecera Host y el origen de la petición. Google no admite direcciones IP ni HTTP fuera del propio equipo.
2. **Ten a mano una cuenta de Google** que pueda crear un cliente en [Google Cloud, Clientes](https://console.cloud.google.com/auth/clients). Es gratuito. El asistente te muestra la dirección exacta que debes registrar.

## Instalación desde el registro

[**Descargar kairos-compose.yaml**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Última versión](https://github.com/daycry/kairos/releases/latest)

Elige **una** ruta para una instalación nueva. Docker y Portainer descargan las cinco imágenes desde `ghcr.io/daycry/kairos`. Si el host está desconectado o el archivo Compose aún no figura en **Assets**, usa el ZIP sin conexión.

### Docker Compose

Guarda [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) en una carpeta vacía y abre una terminal allí. En Linux también puedes descargarlo con `curl -fLO https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml`. Para comprobar que el archivo es el publicado, guarda junto a él `kairos-compose.yaml.sha256` de la misma versión y ejecuta `sha256sum -c kairos-compose.yaml.sha256`; debe responder `OK`. La 0.4.2 no lo tiene. Desde la 0.5.0, cada imagen va fijada por su digest: Docker descarga exactamente el contenido publicado aunque una etiqueta cambie.

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

Si la API está arrancando, espera unos segundos y repite únicamente el segundo comando. En Git Bash de Windows, pon `MSYS_NO_PATHCONV=1` delante de ese comando o usa PowerShell.

### Portainer Standalone

1. Abre **Stacks → Add stack**, asigna el nombre `kairos` y elige **Upload**.
2. Sube [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) y pulsa **Deploy the stack**. El host necesita acceso a `ghcr.io`. En local puedes dejar las variables predeterminadas.
3. En **Containers**, abre la consola de `memory-api`, selecciona `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`.

### Primer acceso

Abre [el portal en el host Docker](http://127.0.0.1:5173/) o la dirección HTTPS definitiva, y sigue el asistente:

1. **Código.** Escribe el código temporal. Cambia si reinicias la API antes de terminar.
2. **Google.** En un proyecto nuevo de Google Cloud, Google pide antes la pantalla de consentimiento: nombre de la aplicación, correo de contacto y público. Si dejas la aplicación en modo de pruebas, añade a sus usuarios de prueba el correo de cada persona que vaya a entrar. El asistente muestra la dirección de retorno, por ejemplo `http://127.0.0.1:5173/oauth/google/callback`, con un botón para copiarla. En Google crea un cliente de tipo **Aplicación web** y añade esa dirección en **URIs de redireccionamiento autorizados**. Copia en el asistente el ID y el secreto del cliente, y escribe tu correo de Google.
3. **Memoria.** Deja la generación de texto desactivada o elige proveedor y funciones.
4. **Confirmación.** Revisa la dirección y pulsa **Instalar Kairos**.

Cuando el portal vuelva, pulsa **Entrar con Google** con ese correo: serás el usuario `admin`. Tienes 72 horas para esa primera entrada. Después abre **Proyecto → Captura** y crea tu primer proyecto.

Si se pasan las 72 horas, o escribiste mal el correo, prepara otro vínculo con el correcto. Con el ZIP, omite `-f kairos-compose.yaml`; con Portainer, ejecuta en la consola de `memory-api` la parte que empieza por `python`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username admin --email admin@example.com
```

## Instalación sin conexión con el ZIP

[**Descargar Kairos 0.14.1 · Linux x86-64 · ZIP de 420 MB**](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

En [GitHub Releases](https://github.com/daycry/kairos/releases/latest), abre **Assets** y elige el ZIP que termina en `-linux-amd64.zip`. Los archivos **Source code** solo contienen el código fuente. Descarga también el archivo `.sha256` de la misma versión para verificar el ZIP antes de extraerlo.

En Linux, guarda ambos archivos juntos y ejecuta este comando desde la carpeta de descarga.

```sh
sha256sum -c kairos-0.14.1-linux-amd64.zip.sha256
```

En PowerShell, compara el resultado de `Get-FileHash .\kairos-0.14.1-linux-amd64.zip -Algorithm SHA256` con el valor del archivo `.sha256`. Si no coinciden, vuelve a descargar ambos archivos.

Descomprime el ZIP en una carpeta nueva y elige una de las dos rutas siguientes. Para uso local no necesitas configurar variables ni instalar Python, Ollama o un modelo adicional. La búsqueda y los agentes funcionan sin conexión; para entrar en el portal, el servidor y el navegador necesitan llegar a Google.

### Docker Compose sin conexión

Abre una terminal en la carpeta que contiene `compose.yaml`.

```sh
docker image load -i images.tar
docker compose -p kairos up -d
docker compose -p kairos exec memory-api cat /tmp/kairos-setup-code
```

Espera al arranque de la API antes de consultar el código y sigue los pasos del [primer acceso](#primer-acceso).

### Portainer sin conexión

1. En el entorno de destino abre **Images → Import** y carga `images.tar`. Si el proxy limita el tamaño de las subidas, utiliza `docker image load -i images.tar` en ese host. Comprueba que se han cargado las cinco imágenes `kairos-local/*` descritas en `images.json`.
2. Abre **Stacks → Add stack → Upload**, usa el nombre `kairos` y sube `compose.yaml`. Utiliza las imágenes locales sin forzar nuevas descargas. Puedes cargar `variables.env` o indicar solo los valores que quieras cambiar.
3. Pulsa **Deploy the stack**. Los trabajos `prepare` y `memory-migrate` finalizan con código 0. Es normal que el resto de los servicios espere al asistente. El trabajo `seal` también lo espera y finaliza con código 0 al terminar el alta.
4. En **Containers**, abre la consola de `memory-api`, elige `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`. Sigue los pasos del [primer acceso](#primer-acceso).

## Actualizar desde la 0.14.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.14.0.yaml`. La base de datos sigue en la versión 24 del esquema, no hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar.

### Volver a la 0.14.0

Arranca el fichero de Compose de la 0.14.0, con el mismo `.env`. Usa el que renombraste o guarda [el publicado](https://github.com/daycry/kairos/releases/download/v0.14.0/kairos-compose.yaml) con ese nombre:

```sh
docker compose -p kairos -f kairos-compose-0.14.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.14.0 sin `-f kairos-compose-0.14.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.14.0. No pierdes nada: las dos versiones guardan los datos igual.

## Actualizar desde la 0.13.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.13.0.yaml`. La base de datos sigue en la versión 24 del esquema, no hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar. Desde el primer día, el worker borra solo [los vectores que ya no usa nadie](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie); no se pierde ningún texto.

### Volver a la 0.13.0

Arranca el fichero de Compose de la 0.13.0, con el mismo `.env`. Usa el que renombraste o guarda [el publicado](https://github.com/daycry/kairos/releases/download/v0.13.0/kairos-compose.yaml) con ese nombre:

```sh
docker compose -p kairos -f kairos-compose-0.13.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.13.0 sin `-f kairos-compose-0.13.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.13.0. No pierdes nada: las dos versiones guardan los datos igual.

## Actualizar desde la 0.12.1

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.12.1.yaml`. La base de datos sigue en la versión 24 del esquema. No hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar. El worker hace ahora [dos trabajos a la vez](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.es.md#uno-o-dos-carriles): si un mismo Ollama hace la extracción y los embeddings, lee antes cuándo te conviene uno.

### Volver a la 0.12.1

Arranca el fichero de Compose de la 0.12.1, con el mismo `.env`. Usa el que renombraste o guarda [el publicado](https://github.com/daycry/kairos/releases/download/v0.12.1/kairos-compose.yaml) con ese nombre:

```sh
docker compose -p kairos -f kairos-compose-0.12.1.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.12.1 sin `-f kairos-compose-0.12.1.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.12.1. No pierdes nada: las dos versiones guardan los datos igual.

## Actualizar desde la 0.12.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.12.0.yaml`. La base de datos sigue en la versión 24 del esquema. No hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar. Si usas `kairos-mem`, actualízalo también a la 1.12.0: [por qué](https://github.com/daycry/kairos/blob/main/CHANGELOG.es.md).

### Volver a la 0.12.0

Arranca el fichero de Compose de la 0.12.0, con el mismo `.env`. Usa el que renombraste o guarda [el publicado](https://github.com/daycry/kairos/releases/download/v0.12.0/kairos-compose.yaml) con ese nombre:

```sh
docker compose -p kairos -f kairos-compose-0.12.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.12.0 sin `-f kairos-compose-0.12.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.12.0. No pierdes nada: las dos versiones guardan los datos igual.

## Actualizar desde la 0.11.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060): paran los servicios antes de que la base pase a la versión 24 del esquema, y tienen que estar parados. Cambia el nombre de tu fichero anterior a `kairos-compose-0.11.0.yaml`. No hay nada que cambiar en tu `.env`, y nadie tiene que volver a entrar. Si alguna vez borraste un texto con `erase-text --version`, busca al actualizar [los títulos que pudo dejar](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.es.md#títulos-que-dejó-un-borrado-anterior).

### Volver a la 0.11.0

Arranca el Compose de la 0.11.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.11.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.11.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.11.0 sin `-f kairos-compose-0.11.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.11.0. No pierdes datos. **Las memorias archivadas se vuelven a ver y no hay papelera** hasta que actualices otra vez: mira [qué cambia al volver](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.es.md#volver-a-la-0110). **Si borraste un texto de verdad**, lee antes [qué pasa con él al volver](https://github.com/daycry/kairos/blob/main/docs/operations-erase.es.md#con-una-versión-anterior-de-kairos).

## Actualizar desde la 0.10.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060): paran los servicios antes de que la base pase a la versión 24 del esquema, y tienen que estar parados. Cambia el nombre de tu fichero anterior a `kairos-compose-0.10.0.yaml`. No hay nada que cambiar en tu `.env`, y nadie tiene que volver a entrar. Si alguna vez borraste un texto con `erase-text --version`, busca al actualizar [los títulos que pudo dejar](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.es.md#títulos-que-dejó-un-borrado-anterior).

### Volver a la 0.10.0

Arranca el Compose de la 0.10.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.10.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.10.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.10.0 sin `-f kairos-compose-0.10.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.10.0. No pierdes datos. Los recuentos de uso se quedan en la base: la 0.10.0 no los enseña ni los suma, y se vuelven a usar cuando actualices otra vez. Las memorias archivadas se vuelven a ver y no hay papelera: mira [qué cambia al volver](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.es.md#volver-a-la-0110). **Si borraste un texto de verdad**, lee antes [qué pasa con él al volver](https://github.com/daycry/kairos/blob/main/docs/operations-erase.es.md#con-una-versión-anterior-de-kairos).

## Actualizar desde la 0.9.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.9.0.yaml`. No hay nada que cambiar en tu `.env`, y nadie tiene que volver a entrar.

### Volver a la 0.9.0

Arranca el Compose de la 0.9.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.9.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.9.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.9.0 sin `-f kairos-compose-0.9.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.9.0. No pierdes nada. **Si borraste un texto de verdad**, lee antes [qué hace con él una versión anterior](https://github.com/daycry/kairos/blob/main/docs/operations-erase.es.md#con-una-versión-anterior-de-kairos).

## Actualizar desde la 0.8.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

1. **Revisa antes tu `.env`.** Algunas de las [variables opcionales](#variables-opcionales) no hacían nada en la 0.8.0 y ahora cuentan. Si nunca escribiste ninguna, no hay nada que hacer.
2. Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.8.0.yaml`. Los programas que conectaste con OAuth siguen conectados.

### Volver a la 0.8.0

Arranca el Compose de la 0.8.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.8.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.8.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.8.0 sin `-f kairos-compose-0.8.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.8.0. No pierdes nada: las dos versiones guardan los datos igual.

## Actualizar desde la 0.7.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.7.0.yaml`. Los programas que conectaste con OAuth siguen conectados.

### Volver a la 0.7.0

**Si ejecutaste `reconfigure` y se cortó a medias, termínalo antes.** La 0.7.0 no sabe terminar ese cambio: podría usar el modelo nuevo con el proveedor anterior, y la extracción de aprendizajes fallaría. Con la versión nueva todavía puesta, haz una de estas dos cosas:

- Ejecuta otra vez [`reconfigure`](#cambiarla-después-del-alta).
- O arranca de nuevo el Compose nuevo, que termina el cambio solo: `docker compose -p kairos -f kairos-compose.yaml up -d`.

Después arranca el Compose de la 0.7.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.7.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.7.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.7.0 sin `-f kairos-compose-0.7.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.7.0.

Se conservan los datos, las claves, los programas conectados y el modelo en uso. La 0.7.0 no conoce las listas de trabajo archivadas, así que las enseña otra vez con las demás. Al volver a actualizar quedan archivadas de nuevo, también las que editaste en la 0.7.0: búscalas en **Trabajo**, con el estado **Archivadas**. Si allí ya falla la extracción, vuelve a la versión nueva, ejecuta `reconfigure` y repite.

## Actualizar desde la 0.6.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Se conservan los datos, las cuentas, las claves, los permisos, los ajustes y el cliente de Google. **No ejecutes `configure-google`**: solo es para instalaciones sin cliente de Google, o para [cambiarlo](#cambiar-de-cliente-de-correo-o-de-dirección).

Si un programa tuyo crea o rota claves con `POST /v1/keys`, [cámbialo antes de actualizar](https://github.com/daycry/kairos/blob/main/CHANGELOG.es.md).

1. Cambia el nombre de tu `kairos-compose.yaml` a `kairos-compose-0.6.0.yaml`, que necesitas para volver atrás, y guarda en su lugar el de la versión nueva. Descarga sus imágenes, sin parar nada:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml pull
   ```

2. Para el stack y haz una [copia de sus seis volúmenes](#copias-de-seguridad), con el fichero Compose de la versión anterior. Los agentes y el portal se paran desde aquí hasta que termina el paso 3. En Linux o macOS:

   ```sh
   docker compose -p kairos stop
   sh kairos-backup.sh copy --compose kairos-compose-0.6.0.yaml
   ```

   En Windows, la segunda línea es `powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy -Compose kairos-compose-0.6.0.yaml`.
3. Desde la misma carpeta y con el mismo `.env`, actualiza:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

El portal puede tardar dos o tres minutos en volver. Las personas y los agentes entran como antes.

- **Con el ZIP sin conexión**, extrae la versión nueva en otra carpeta y copia allí tu `.env`. En el paso 1 ejecuta en ella `docker image load -i images.tar`, en el paso 2 quita `--compose` y su fichero, y en el paso 3 usa el mismo comando sin `-f kairos-compose.yaml`. No borres la carpeta anterior: la necesitas para volver atrás.
- **Con Portainer**, después de la copia y **antes de actualizar el stack**, para `memory-web`, `memory-mcp`, `memory-api` y `memory-worker` en **Containers**, y deja `memory-postgres` en marcha. Si siguen, la migración espera a sus peticiones y puede fallar. Después actualiza el stack con el Compose nuevo: los vuelve a arrancar.

### Volver a la 0.6.0

Revoca antes los tokens `mpo_` que hayas creado (aplicaciones conectadas y CI). La 0.6.0 [los deja entrar hasta que caducan, sin sus protecciones](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.es.md#volver-a-la-060). Hazlo en **Proyecto → Claves**, o revoca todo lo de una persona, **incluidas sus claves `mp_`**:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin revoke-keys --username lucia@example.com
```

Después arranca de nuevo el Compose de la 0.6.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.6.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.6.0.yaml up -d
```

Con el ZIP, ejecútalo en la carpeta de la 0.6.0 sin `-f kairos-compose-0.6.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.6.0.

Se conservan los datos, las demás claves y la entrada con Google. También lo escrito después de actualizar.

## Actualizar desde la 0.5.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

La 0.5.0 entraba con contraseña. Desde esta versión solo se entra con Google, y una instalación existente recibe su cliente con el trabajo `configure-google`. Conserva los datos, las claves, los permisos y los ajustes.

Antes de actualizar, para el stack y copia todos sus volúmenes [a mano](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#a-mano-sin-el-guion): el guion necesita los seis de la 0.6.0. Los agentes y el portal se paran desde ahí hasta que termina el `up -d` del paso 1: lo que tarden la copia y la descarga de las imágenes. La base solo gana un índice. Después, desde la misma carpeta y con el mismo `.env`:

1. Cambia el nombre de tu `kairos-compose.yaml` a `kairos-compose-0.5.0.yaml`, que necesitas para volver atrás, guarda en su lugar el de la versión nueva y actualiza:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

   Los agentes vuelven a funcionar con sus claves de siempre. El portal responde «El acceso con Google no está configurado en este servidor» hasta que termines.

2. Configura Google. El comando muestra la dirección exacta que debes registrar y pide el ID de cliente, el secreto (no se ve al escribirlo) y tu correo de Google:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml run --rm configure-google
   ```

3. Aplica el cambio:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-mcp memory-web
   ```

El portal puede tardar dos o tres minutos en volver. Ábrelo y pulsa **Entrar con Google** antes de 72 horas. Vincula después las demás cuentas, como se explica en [cuentas](#cuentas).

- **Con el ZIP sin conexión**, extrae la versión nueva en otra carpeta, copia tu `.env`, ejecuta primero `docker image load -i images.tar` y usa los mismos comandos sin `-f kairos-compose.yaml`.
- **Con Portainer**, actualiza el stack con el Compose nuevo. Portainer no puede hacer las preguntas del paso 2: ejecútalo en una terminal del host con el mismo archivo y el mismo nombre de stack en `-p`. Reinicia después `memory-api`, `memory-mcp` y, al final, `memory-web` desde **Containers**.

### Si algo se interrumpe

Repite el comando. `configure-google` comprueba todas las respuestas antes de escribir y cambia de configuración en un solo paso: si se corta, queda la anterior o la nueva, enteras, y la API arranca con cualquiera de las dos. Si se corta antes de preparar tu entrada, repetirlo la prepara. Si estabas cambiando la dirección, repítelo antes de reiniciar: MCP la lee de un segundo archivo.

### Volver a la 0.5.0

Arranca de nuevo el Compose de la 0.5.0, con el mismo `.env`. Usa el que renombraste, o guarda con ese nombre [el publicado](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-compose.yaml):

```sh
docker compose -p kairos -f kairos-compose-0.5.0.yaml up -d --remove-orphans
```

Con el ZIP, ejecútalo en la carpeta de la 0.5.0 sin `-f kairos-compose-0.5.0.yaml`. Con Portainer, vuelve a poner en el stack el fichero de la 0.5.0.

Se conservan los datos y las claves, y las personas entran con la contraseña que tenían. Las cuentas creadas con Google no tienen contraseña y no pueden entrar. Si más adelante vuelves a actualizar, el cliente de Google sigue configurado.

### Cambiar de cliente, de correo o de dirección

`configure-google` sirve también más adelante. Intro conserva el valor actual. Reinicia los tres servicios en cuanto termine, como en el paso 3 de la actualización: hasta entonces nadie puede entrar con Google. A los agentes no les afecta. Si cambias la dirección con la que se abre Kairos, cambia también el origen que admiten el portal y MCP; registra antes en Google la dirección de retorno nueva. Un correo nuevo se añade al que ya estaba vinculado; `unlink-identity` retira el anterior. Con `--username nombre` la cuenta de Google se vincula a otro administrador.

El comando necesita permiso para usar Docker en el host. Ningún servicio ni ninguna página del portal puede ejecutarlo.

Para automatizarlo, pásale un objeto JSON por la entrada estándar, con `client_id`, `client_secret`, `email` y, si cambia, `public_url`. Guarda ese fichero con permisos solo para tu cuenta y bórralo al terminar:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm -T configure-google < google.json
```

En PowerShell:

```powershell
Get-Content -Raw google.json | docker compose -p kairos -f kairos-compose.yaml run --rm -T configure-google
```

## Cuentas

Invita a otras personas desde **Diagnóstico → Usuarios**. Para un usuario que ya existía en la 0.5.0, prepara el vínculo desde la consola. Dura 72 horas:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username lucia --email lucia@example.com
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin list-identities
```

El primer comando también recupera a un administrador que ha perdido su cuenta de Google. La [guía de identidad](https://github.com/daycry/kairos/blob/main/docs/identity.es.md) explica el resto: donde escribe `docker compose --profile memory-admin run --rm --no-deps memory-admin`, usa `docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin`.

## Variables opcionales

Ninguna es obligatoria para uso local. En Docker Compose copia `variables.env` a `.env` antes de levantar el stack si quieres modificar estos valores.

| Variable | Predeterminado | Para qué sirve |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | IP del host que recibe las conexiones al portal |
| `KAIROS_PORT` | `5173` | Puerto del portal y de los accesos a la API y MCP mediante el portal |
| `KAIROS_NET` | `10.245.238` | Tres primeros octetos de una red privada libre. Se usan las subredes .0/29 y .8/29 |
| `KAIROS_EMBED_THREADS` | `2` | Hilos de CPU del motor semántico, entre 1 y 32 |
| `KAIROS_TRUSTED_PROXIES` | `<KAIROS_NET>.2/32,<KAIROS_NET>.9/32` | Proxies cuya cabecera `X-Forwarded-For` acepta la API para conocer la IP del cliente. El valor sustituye la lista completa: si añades un proxy HTTPS de otro equipo, conserva las dos direcciones predeterminadas y añade solo la IP exacta de ese proxy. Sin él, todos sus clientes comparten la IP del proxy y su bloqueo de inicio de sesión. Usa direcciones o redes de al menos /24 (IPv4) o /64 (IPv6) y nunca las de los clientes |
| `MEMORY_OAUTH_DCR` | `1` | `0` impide que se registren solas nuevas aplicaciones OAuth. Las ya registradas se quedan |
| `MEMORY_OAUTH_REDIRECT_HOSTS` | Vacía | Hosts, además del equipo del usuario, a los que una aplicación puede devolver el navegador. Nombres exactos, separados por comas |
| `MEMORY_OAUTH_CIMD_HOSTS` | Vacía | Hosts cuyos documentos de aplicación (CIMD) puede descargar el servidor. Nombres exactos, separados por comas |
| `MEMORY_SESSION_TTL` | `43200` | Segundos que dura una sesión del portal |
| `MEMORY_LOGIN_IPV6_PREFIX` | `64` | Las direcciones IPv6 que comparten estos bits comparten el bloqueo por accesos fallidos |
| `MEMORY_REQUEST_TIMEOUT`, `MEMORY_EMBED_QUERY_TIMEOUT` | `30`, `10` | Segundos de una búsqueda y de su parte por significado. Con una CPU lenta, sube la segunda |
| `MEMORY_EMBED_QUERY_CACHE_SECONDS` | `300` | Segundos durante los que una búsqueda igual de la misma cuenta no repite el cálculo de su significado. `0` lo repite siempre |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` | Segundos para indexar un texto corto |
| `MEMORY_PROVIDER_TIMEOUT` | `180` | Segundos de un texto generado. El motor del paquete espera 165 como mucho |
| `MEMORY_MAX_ATTEMPTS`, `MEMORY_LEASE_SECONDS`, `MEMORY_WORKER_DB_BACKOFF_MAX`, `MEMORY_WORKER_WRITE_RETRY_SECONDS` | `3`, `240`, `60`, la de `MEMORY_LEASE_SECONDS` | Intentos y esperas de los trabajos |
| `MEMORY_WORKER_LANES` | `2` | Trabajos a la vez: una extracción y una indexación. Con `1`, de uno en uno |
| `MEMORY_POOL_MIN`, `MEMORY_POOL_MAX`, `MEMORY_POOL_TIMEOUT`, `MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS` | `1`, `10`, `5`, `3`, `15000` en la API y `30000` en el trabajador | Conexiones con la base y sus plazos |
| `MEMORY_TCP_KEEPALIVES_IDLE`, `MEMORY_TCP_KEEPALIVES_INTERVAL`, `MEMORY_TCP_KEEPALIVES_COUNT`, `MEMORY_TCP_USER_TIMEOUT_MS` | `30`, `10`, `3`, `30000` | Cuándo se descarta una conexión que dejó de responder |
| `MEMORY_ARCHIVE_AFTER_DAYS` | `180` | Días sin uso tras los que una memoria se propone para el archivo, de 90 a 365; `0` no propone nada |
| `MEMORY_PRUNE_VECTORS_DAYS` | `7` | Días tras los que se borra el vector de algo que ya no está vigente; no se pierde ningún texto. `0` no borra ninguno |

Los valores de las doce últimas filas sirven a casi todo el mundo. Antes de cambiar uno, lee [Límites, rendimiento y ajuste](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.es.md). Hasta la 0.8.0 no hacían nada aquí, `MEMORY_ARCHIVE_AFTER_DAYS` no hace nada hasta la 0.11.0, `MEMORY_WORKER_LANES` no hace nada hasta la 0.12.1, y `MEMORY_PRUNE_VECTORS_DAYS` y `MEMORY_EMBED_QUERY_CACHE_SECONDS`, hasta la 0.13.0. Un valor fuera de su [rango](https://github.com/daycry/kairos/blob/main/docs/configuration.es.md#opciones-avanzadas-de-los-procesos) detiene el servicio, y su registro nombra la variable.

Las tres `MEMORY_OAUTH_*` se explican en [Aplicaciones OAuth](https://github.com/daycry/kairos/blob/main/docs/configuration.es.md#aplicaciones-oauth). Por ejemplo, para Cursor añade esta línea a `.env`:

```sh
MEMORY_OAUTH_REDIRECT_HOSTS=www.cursor.com
```

Tras cualquier cambio en `.env`, ejecuta otra vez `docker compose -p kairos -f kairos-compose.yaml up -d` (con el ZIP, sin `-f kairos-compose.yaml`). En Portainer, cambia las variables del stack y actualízalo.

Si el proxy HTTPS está en el propio host, puede dirigirse a `127.0.0.1:5173`. Si está en otro equipo, elige en `KAIROS_BIND` una IP privada accesible solo desde el proxy. El portal registra el origen exacto del navegador, incluido el puerto, y utiliza cookies seguras en HTTPS. No expongas directamente el puerto HTTP a Internet.

## Inteligencia artificial

El paquete incluye [Multilingual E5 Small en CPU](EMBEDDINGS.es.md). La búsqueda local y las herramientas MCP de recuperación funcionan sin cuenta externa, Ollama ni GPU. La generación de texto está **desactivada por defecto**. Durante el alta puedes elegir un servidor compatible con OpenAI que admita Chat Completions y esquemas JSON, OpenAI, Anthropic u OpenCode Cloud. Selecciona únicamente las funciones que necesites. La extracción envía al proveedor la captura que deba procesarse y las respuestas envían la pregunta y las fuentes seleccionadas. Pueden generar costes.

### OpenCode Cloud

En **Memoria** elige **OpenCode Cloud**, introduce una clave de API de OpenCode Console y el ID del modelo sin prefijo. El asistente sugiere algunos modelos del [catálogo de Chat Completions](https://opencode.ai/docs/console/models/). Comprueba que el modelo elegido admita `response_format` con `json_schema`. El asistente guarda la configuración sin realizar llamadas de pago. La [API de OpenCode](https://opencode.ai/docs/console/api/inference/) requiere un modelo disponible para clientes externos. Los modelos gratuitos de chat están restringidos a OpenCode. Kairos no simula sesiones de agentes de programación ni garantiza la cobertura de [Go](https://opencode.ai/docs/console/go/). Revisa la facturación de tu espacio de trabajo.

### Otros servidores

Para un servidor compatible en el host, indica la URL base, por ejemplo `http://host.docker.internal:8080/v1`. Usa HTTPS si requiere clave. El nombre del modelo debe existir en el proveedor. Las credenciales de las aplicaciones de escritorio no se utilizan.

Kairos rechaza las direcciones que apuntan a sí mismo: `localhost`, sus propios servicios y la dirección de metadatos de una nube. No comprueba a qué resuelve un nombre público: usa solo servidores de confianza.

No escribas nunca una clave en el modelo ni en la dirección. Kairos rechaza lo que parece una, pero no puede reconocerlas todas: una corta y sin prefijo conocido quedaría en la auditoría y se vería en el panel. Si te pasa, revócala en el proveedor.

### Cambiarla después del alta

Puedes activar o apagar la generación de texto, o cambiar el proveedor, el modelo o la clave, en cualquier momento. Un administrador prepara el cambio en el portal y lo aplica quien tiene Docker en el servidor:

1. En el portal, abre **Diagnóstico → Salud**, rellena el cambio y pulsa **Pedir el cambio**. Queda como **Pendiente**: todavía no ha cambiado nada.
2. En el servidor, ejecuta la orden que muestra el panel. Con el ZIP, quita `-f kairos-compose.yaml`:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure
   ```

3. La orden muestra el cambio. Comprueba la dirección y responde `s`. Si hace falta una clave, escríbela ahí: no se muestra.
4. `memory-api` y `memory-worker` se reinician solos. La API deja de responder entre 30 y 65 segundos, medidos con el equipo cargado, porque antes termina las conexiones abiertas. Durante ese tiempo no funcionan ni el portal ni los agentes. Si hay un trabajo largo en marcha, el trabajador lo termina antes.

La clave nunca pasa por el portal: no está en la base de datos, la auditoría, la orden ni las variables. El panel solo dice si hay una. Si cambia el proveedor o la dirección, la orden vuelve a pedir la clave: la anterior nunca se envía a otro sitio.

Sin el portal, la misma orden pregunta todos los datos. Usa `--manual` para saltarte un cambio pendiente: al aplicar otro, el pendiente se descarta. Para automatizarla, dale un objeto JSON por la entrada estándar y borra ese fichero al terminar:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm -T reconfigure < generation.json
```

En PowerShell:

```powershell
Get-Content -Raw generation.json | docker compose -p kairos -f kairos-compose.yaml run --rm -T reconfigure
```

```json
{"provider": "openai", "model": "id-del-modelo", "extraction": true, "answers": false, "key": "tu-clave"}
```

`provider` es `off`, `local`, `openai`, `anthropic` u `opencode`; `local` necesita además `endpoint`. Sin `key` se conserva la clave en uso si el destino es el mismo.

Para quitar la clave de un servidor propio con `https://`, escribe `-` cuando la orden la pida, o envía `"key": ""` en el JSON.

**Si se corta a medias, repítela.** Queda entera la configuración anterior o la nueva. La orden suele decir si el intento anterior se terminó o se descartó. Si no dice nada, se cortó al principio del todo o al final del todo: mira **En uso** en **Diagnóstico → Salud** para saber cuál tienes. Si es la nueva, sal de la orden con Ctrl+C: no cambia nada hasta que confirmas.

Portainer no puede hacer las preguntas: ejecuta la orden en una terminal del host, con el mismo fichero y el nombre de tu stack en `-p`.

## Dónde se guardan los secretos

El secreto del cliente de Google y la clave del proveedor de IA se guardan en ficheros de dos volúmenes privados, `identity` y `provider`, fuera del YAML, de las variables de entorno y de `docker inspect`. El motor de inferencia no monta el de Google. Kairos no cifra estos volúmenes: protege el acceso al host y las copias de seguridad.

Solo los escriben el asistente y dos órdenes del servidor: `configure-google` y `reconfigure`. En cuanto termina el alta, el trabajo `seal` pasa a root y deja en solo lectura esos dos volúmenes y el de configuración (`settings`), que guarda las opciones del alta. La API no empieza a servir hasta que los tres están sellados.

- **Antes de sellar** comprueba que cada volumen contiene solo los ficheros normales que escribe el asistente. Si encuentra un enlace, una carpeta o cualquier otra entrada, se detiene sin sustituir ningún fichero, con los volúmenes ya cerrados a la API, que no arranca hasta que lo revises.
- **Al sellar**, root no cambia el dueño y el modo de cada fichero en su sitio: escribe una copia en un fichero nuevo y la renombra sobre el original. Un descriptor de escritura que la API hubiera abierto antes ya no alcanza lo sellado.
- **Al acabar** deja la marca `sealed`. La API solo da el sellado por bueno con esa marca y con todos los ficheros de root y en solo lectura.
- **Al arrancar**, la API y el trabajador solo aplican las opciones que escriben el asistente y las dos órdenes, e ignoran, con un aviso en el registro, cualquier otra variable del fichero.

`configure-google` y `reconfigure` escriben como root los ficheros ya sellados y nunca devuelven los volúmenes a la API. Ningún contenedor tiene el socket de Docker: una página del portal solo puede pedir un cambio. Si `seal` falla, la API no arranca; revisa su registro con `docker compose -p kairos logs seal`.

## Operación

Usa `docker compose -p kairos ps -a` para comprobar los servicios, con `-f kairos-compose.yaml` si instalaste desde el registro. El portal expone `/health/ready` una vez configurado. Para parar y volver a levantar el stack conserva el nombre del proyecto y todos sus volúmenes. No uses la opción `-v` de `down`. Cambiar de modelo de embeddings requiere reindexar el contenido.

Las credenciales de PostgreSQL se generan al inicio. El asistente no vuelve a ejecutarse: cada arranque usa la configuración sellada. Si en unos volúmenes ya instalados falta `installed.json`, `prepare` se detiene con un error y no reabre los volúmenes; restaura entonces el conjunto original. No apuntes este paquete a la base de otro despliegue. Los perfiles avanzados de copias externas, sonda y operador del repositorio se gestionan por separado.

### Limpiar datos antiguos

Kairos borra solo, cada día, los [vectores que ya no usa nadie](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie), que no son texto. Los demás datos que solo crecen, como la auditoría o los intentos de acceso, los borras tú cuando quieras. Mira primero cuánto borraría:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin prune-tables --dry-run
```

Sin `--dry-run` borra, y no se puede deshacer: haz antes una copia. [Qué borra y a partir de cuándo](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.es.md#borrar-datos-antiguos-prune-tables). Con el ZIP, escribe la orden sin `-f kairos-compose.yaml`. Aquí los plazos de esa orden no se cambian en `.env`, salvo `MEMORY_PRUNE_VECTORS_DAYS`: añade `-e` a `exec`, por ejemplo `exec -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-api`.

### Copias de seguridad

Una orden para Kairos, copia **juntos** sus seis volúmenes, compara la copia con ellos y vuelve a arrancarlo. El ZIP trae el guion. Si instalaste con `kairos-compose.yaml`, descarga [kairos-backup.ps1](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.ps1) (Windows) o [kairos-backup.sh](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sh) (Linux y macOS) en la misma carpeta. Solo necesita Docker.

En Windows, con PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 restore kairos-copy-20270115-090000
```

En Linux o macOS:

```sh
sh kairos-backup.sh copy
sh kairos-backup.sh restore kairos-copy-20270115-090000
```

`copy` crea la carpeta `kairos-copy-<fecha>`. La copia solo sirve si termina con `The copy is valid`. `restore` nunca toca los volúmenes que tienes: restaura al lado, como el proyecto `kairos2`, no arranca nada y muestra las órdenes para cambiar de uno a otro y volver. Un texto que [borraste de verdad](https://github.com/daycry/kairos/blob/main/docs/operations-erase.es.md) después de la copia vuelve con ella: bórralo otra vez.

La copia contiene contraseñas y claves. Solo tu usuario puede abrir la carpeta, pero no está cifrada: guárdala cifrada, en otro equipo, y no la hagas en una carpeta que se sincronice con la nube. La guía [Copiar el paquete rápido](https://github.com/daycry/kairos/blob/main/docs/operations-backup.es.md#copiar-el-paquete-rápido) tiene las demás opciones, Portainer y cómo hacerlo a mano, que es lo que necesita una instalación 0.5.0.

Guías de Portainer para [importar imágenes](https://docs.portainer.io/user/docker/images/import) y [crear stacks](https://docs.portainer.io/user/docker/stacks/add).

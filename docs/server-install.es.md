[English](server-install.md) · **Español**

# Instalar el servidor desde cero

Esta guía instala una instancia nueva. Para actualizar una instalación rápida con datos, ve a [actualizar desde la 0.14.0](#actualizar-desde-la-0140), [desde la 0.13.0](#actualizar-desde-la-0130), [desde la 0.12.1](#actualizar-desde-la-0121), [desde la 0.12.0](#actualizar-desde-la-0120), [desde la 0.11.0](#actualizar-desde-la-0110), [desde la 0.10.0](#actualizar-desde-la-0100), [desde la 0.9.0](#actualizar-desde-la-090), [desde la 0.8.0](#actualizar-desde-la-080), [desde la 0.7.0](#actualizar-desde-la-070), [desde la 0.6.0](#actualizar-desde-la-060) o [desde la 0.5.0](#actualizar-desde-la-050); para un despliegue avanzado, utiliza [operación y recuperación](operations-upgrade.es.md#actualizar). Para conectar un agente a un servidor que ya funciona utiliza [instalación de clientes](install.es.md).

| Modalidad | Para quién | Embeddings |
|---|---|---|
| [Paquete de instalación rápida](#paquete-de-instalación-rápida) | Un host con Docker o Portainer | E5 Small incluido, en CPU |
| [Despliegue avanzado](#despliegue-avanzado-desde-el-repositorio) | Quien gestiona el servidor con los scripts de operador | Tu servidor Ollama |

## Paquete de instalación rápida

Para una instancia nueva usa Docker Engine 28+ y Compose 2.33.1+ en Linux x86-64 o Docker Desktop con contenedores Linux x86-64. El paquete funciona con CPU, sin Ollama. Al portal se entra con Google, así que necesitas una cuenta de Google que pueda crear un cliente en [Google Cloud](https://console.cloud.google.com/auth/clients), que es gratuito. Los agentes usan claves de API y no necesitan Google.

[**Descargar kairos-compose.yaml**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Última versión](https://github.com/daycry/kairos/releases/latest)

Elige **una** ruta para una instalación nueva. Docker y Portainer pueden descargar las cinco imágenes desde `ghcr.io/daycry/kairos`. Si el host está desconectado o el archivo Compose aún no figura en **Assets**, usa el ZIP sin conexión.

### Docker Compose

Guarda [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) en una carpeta vacía y abre una terminal allí. En Linux también puedes descargarlo con `curl -fLO https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml`.

Desde la 0.5.0, cada imagen del archivo va fijada por su digest (`ghcr.io/daycry/kairos:<versión>-<rol>@sha256:…`): Docker descarga exactamente el contenido publicado aunque una etiqueta cambie. Para comprobar el archivo, guarda junto a él `kairos-compose.yaml.sha256` de la misma release y ejecuta `sha256sum -c kairos-compose.yaml.sha256`; debe responder `OK`.

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

Si la API está arrancando, espera unos segundos y repite únicamente el segundo comando. En Git Bash de Windows, pon `MSYS_NO_PATHCONV=1` delante de ese comando o usa PowerShell.

### Portainer Standalone

1. Abre **Stacks → Add stack**, asigna el nombre `kairos` y elige **Upload**.
2. Sube [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) y pulsa **Deploy the stack**. El host necesita acceso a `ghcr.io`. Puedes dejar las variables predeterminadas en local.
3. En **Containers**, abre la consola de `memory-api`, selecciona `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`.

### Primer acceso

Abre [el portal en el host Docker](http://127.0.0.1:5173/). En un servidor remoto prepara primero un proxy HTTPS con un nombre de dominio, que conserve Host y el origen del navegador: Google no admite direcciones IP ni HTTP fuera del propio equipo. La configuración inicial solo publica el puerto en el propio host.

1. Escribe el código temporal.
2. En un proyecto nuevo de Google Cloud, Google pide antes la pantalla de consentimiento: nombre de la aplicación, correo de contacto y público. Si dejas la aplicación en modo de pruebas, añade a sus usuarios de prueba el correo de cada persona que vaya a entrar.
3. El asistente muestra la dirección de retorno, por ejemplo `http://127.0.0.1:5173/oauth/google/callback`, con un botón para copiarla. En [Google Cloud, Clientes](https://console.cloud.google.com/auth/clients) crea un cliente de tipo **Aplicación web** y añade esa dirección, tal cual, en **URIs de redireccionamiento autorizados**.
4. Copia en el asistente el ID y el secreto del cliente, y escribe tu correo de Google.
5. En **Memoria**, deja la generación desactivada o selecciona las funciones y el proveedor. Revisa la dirección y pulsa **Instalar Kairos**.

Cuando el portal vuelva, pulsa **Entrar con Google** con ese correo: serás el usuario `admin`. Tienes 72 horas para esa primera entrada. Después abre **Proyecto → Captura** para crear tu primer proyecto. El código desaparece tras el alta. Consulta [operación](operations.es.md) si el portal no vuelve a estar disponible.

Si se pasan las 72 horas, o escribiste mal el correo, prepara otro vínculo con el correcto. Con el ZIP, omite `-f kairos-compose.yaml`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username admin --email admin@example.com
```

## Instalación sin conexión con el ZIP

[**Descargar Kairos 0.14.1 · Linux x86-64 · ZIP de 420 MB**](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

En [GitHub Releases](https://github.com/daycry/kairos/releases/latest), abre **Assets** y elige el ZIP que termina en `-linux-amd64.zip`. Los archivos **Source code** solo contienen el código fuente. Descarga también el archivo `.sha256` de la misma versión si quieres verificar el ZIP antes de extraerlo.

En Linux, guarda ambos archivos juntos y ejecuta este comando desde la carpeta de descarga.

```sh
sha256sum -c kairos-0.14.1-linux-amd64.zip.sha256
```

En PowerShell, compara el resultado de `Get-FileHash .\kairos-0.14.1-linux-amd64.zip -Algorithm SHA256` con el valor del archivo `.sha256`. Si no coinciden, vuelve a descargar ambos archivos.

Descomprime el ZIP en una carpeta nueva. Elige una de las dos rutas siguientes. Para uso local no necesitas configurar variables ni instalar Python, Ollama o un modelo adicional.

### Docker Compose sin conexión

Desde la carpeta descomprimida ejecuta los siguientes comandos. Si quieres modificar el puerto o la red, consulta primero la [configuración](configuration.es.md).

```sh
docker image load -i images.tar
docker compose -p kairos up -d
docker compose -p kairos exec memory-api cat /tmp/kairos-setup-code
```

Si la API aún está arrancando, espera unos segundos y repite el último comando.

### Portainer sin conexión

1. En **Images → Import** carga `images.tar` y comprueba las cinco imágenes de `images.json`. Si el proxy limita la carga, ejecuta `docker image load -i images.tar` en el host de destino.
2. En **Stacks → Add stack → Upload** crea el stack `kairos` con `compose.yaml`. Utiliza las imágenes locales. Puedes cargar `variables.env` antes de pulsar **Deploy the stack**.
3. En **Containers**, abre la consola de `memory-api` con `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`.

### Completar el alta

Sigue los pasos del [primer acceso](#primer-acceso). La búsqueda y los agentes funcionan sin conexión. Para entrar en el portal, el servidor y el navegador necesitan llegar a Google.

## Actualizar desde la 0.14.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.14.0.yaml`. La base de datos sigue en la versión 24 del esquema, no hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar.

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.14.0.yaml up -d
```

No pierdes nada: las dos versiones guardan los datos igual. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0140) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.13.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.13.0.yaml`. La base de datos sigue en la versión 24 del esquema, no hay nada que cambiar en tu `.env` y nadie tiene que volver a entrar. Desde el primer día, el worker borra solo [los vectores que ya no usa nadie](operations-tuning.es.md#los-vectores-que-ya-no-usa-nadie); no se pierde ningún texto.

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.13.0.yaml up -d
```

No pierdes nada: las dos versiones guardan los datos igual. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0130) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.12.1

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.12.1.yaml`. La base de datos sigue en la versión 24 del esquema y no hay nada que cambiar en tu `.env`. El worker hace ahora [dos trabajos a la vez](operations-tuning.es.md#uno-o-dos-carriles): si un mismo Ollama hace la extracción y los embeddings, lee antes cuándo te conviene uno.

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.12.1.yaml up -d
```

No pierdes nada: las dos versiones guardan los datos igual. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0121) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.12.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.12.0.yaml`. La base de datos sigue en la versión 24 del esquema y no hay nada que cambiar en tu `.env`. Si usas `kairos-mem`, [actualízalo también a la 1.12.0](install.es.md#memoria-automática-con-kairos-mem).

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.12.0.yaml up -d
```

No pierdes nada: las dos versiones guardan los datos igual. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0120) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.11.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060): paran los servicios antes de que la base pase a la versión 24 del esquema, y tienen que estar parados. Cambia el nombre de tu fichero anterior a `kairos-compose-0.11.0.yaml`. No hay nada que cambiar en tu `.env`. Si alguna vez borraste un texto con `erase-text --version`, busca al actualizar [los títulos que pudo dejar](operations-upgrade.es.md#títulos-que-dejó-un-borrado-anterior).

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.11.0.yaml up -d
```

No pierdes datos. **Las memorias archivadas se vuelven a ver y no hay papelera** hasta que actualices otra vez: mira [qué cambia al volver](operations-upgrade.es.md#volver-a-la-0110). Si borraste un texto de verdad, lee antes [qué pasa con él al volver](operations-erase.es.md#con-una-versión-anterior-de-kairos). La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0110) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.10.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060): paran los servicios antes de que la base pase a la versión 24 del esquema, y tienen que estar parados. Cambia el nombre de tu fichero anterior a `kairos-compose-0.10.0.yaml`. No hay nada que cambiar en tu `.env`. Si alguna vez borraste un texto con `erase-text --version`, busca al actualizar [los títulos que pudo dejar](operations-upgrade.es.md#títulos-que-dejó-un-borrado-anterior).

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.10.0.yaml up -d
```

No pierdes datos. Los recuentos de uso se quedan en la base: la 0.10.0 no los enseña ni los suma, y se vuelven a usar cuando actualices otra vez. Las memorias archivadas se vuelven a ver y no hay papelera: mira [qué cambia al volver](operations-upgrade.es.md#volver-a-la-0110). Si borraste un texto de verdad, lee antes [qué pasa con él al volver](operations-erase.es.md#con-una-versión-anterior-de-kairos). La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-0100) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.9.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.9.0.yaml`. No hay nada que cambiar en tu `.env`.

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.9.0.yaml up -d
```

No pierdes datos. Si borraste un texto de verdad, lee antes [qué hace con él una versión anterior](operations-erase.es.md#con-una-versión-anterior-de-kairos). La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-090) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.8.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Revisa antes tu `.env`: algunas variables no hacían nada en la 0.8.0 y ahora cuentan. Si usas HTTPS, todos vuelven a entrar una vez en el portal. Después sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.8.0.yaml`.

Para volver, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.8.0.yaml up -d
```

No pierdes datos. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-080) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.7.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Sigue los pasos de [Actualizar desde la 0.6.0](#actualizar-desde-la-060) y cambia el nombre de tu fichero anterior a `kairos-compose-0.7.0.yaml`.

### Volver a la 0.7.0

Si ejecutaste `reconfigure` para cambiar el modelo de lenguaje y se cortó a medias, **ejecútalo otra vez antes de volver**, o arranca de nuevo el Compose nuevo con `up -d`. La 0.7.0 no sabe terminar ese cambio, y la extracción de aprendizajes fallaría. Después, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.7.0.yaml up -d
```

La [guía del paquete](../packaging/standalone/README.es.md#volver-a-la-070) tiene los detalles, también para el ZIP y Portainer.

## Actualizar desde la 0.6.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Se conservan los datos, las cuentas, las claves, los ajustes y el cliente de Google. **No ejecutes `configure-google`**: solo es para instalaciones sin cliente de Google, o para cambiarlo.

1. Si un programa tuyo crea o rota claves con `POST /v1/keys`, [cámbialo antes](../CHANGELOG.es.md).
2. Cambia el nombre de tu `kairos-compose.yaml` a `kairos-compose-0.6.0.yaml`, que necesitas para volver atrás, y guarda en su lugar el de la versión nueva. Descarga sus imágenes, sin parar nada:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml pull
   ```

3. Para el stack y copia sus seis volúmenes con [`kairos-backup`](operations-backup.es.md#copiar-el-paquete-rápido), dándole el fichero Compose de la versión anterior. La copia deja el stack parado. Los agentes y el portal se paran hasta que termina el paso 4. En Linux o macOS:

   ```sh
   docker compose -p kairos stop
   sh kairos-backup.sh copy --compose kairos-compose-0.6.0.yaml
   ```

   En Windows, la segunda línea es `powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy -Compose kairos-compose-0.6.0.yaml`.
4. Desde la misma carpeta y con el mismo `.env`, ejecuta:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

El portal puede tardar dos o tres minutos en volver. Las personas y los agentes entran como antes.

Con el ZIP, extráelo en otra carpeta y copia allí tu `.env`. En el paso 2 ejecuta en ella `docker image load -i images.tar`, en el paso 3 quita `--compose` y su fichero, y en el paso 4 omite `-f kairos-compose.yaml`. No borres la carpeta anterior: la necesitas para volver atrás. Con Portainer, actualiza el stack con el Compose nuevo.

**Para volver atrás**, revoca antes los tokens `mpo_` que hayas creado, porque [la 0.6.0 no los trata bien](operations-upgrade.es.md#volver-a-la-060). Después ejecuta la misma orden con `kairos-compose-0.6.0.yaml`. La [guía del paquete](../packaging/standalone/README.es.md#volver-a-la-060) tiene los detalles.

## Actualizar desde la 0.5.0

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

La 0.5.0 entraba con contraseña. Desde esta versión solo se entra con Google. Se conservan los datos, las claves, los permisos y los ajustes. Para antes el stack y copia todos sus volúmenes [a mano](operations-backup.es.md#a-mano-sin-el-guion). Después cambia el nombre de tu `kairos-compose.yaml` a `kairos-compose-0.5.0.yaml`, que necesitas para volver atrás, guarda en su lugar el de la versión nueva y ejecuta, desde la misma carpeta y con el mismo `.env`:

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml run --rm configure-google
docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-mcp memory-web
```

El segundo comando muestra la dirección exacta que debes registrar en Google y pide el ID de cliente, el secreto y tu correo de Google. Si se interrumpe, repítelo. Los agentes y el portal se paran desde la copia hasta que termina el primer comando: lo que tarden la copia y la descarga de las imágenes. La base solo gana un índice. Desde entonces los agentes funcionan con sus claves, y hasta que termines el portal avisa de que Google no está configurado. El portal puede tardar un minuto en volver tras el tercer comando. Después pulsa **Entrar con Google** antes de 72 horas.

Con el ZIP, ejecuta primero `docker image load -i images.tar` y omite `-f kairos-compose.yaml`. Con Portainer, actualiza el stack y ejecuta el segundo comando en una terminal del host. La [guía del paquete](../packaging/standalone/README.es.md#actualizar-desde-la-050) tiene los detalles, las demás cuentas y cómo cambiar de cliente más adelante.

## Construir el paquete

### Construir el ZIP desde el código fuente

Para construirlo desde el repositorio, abre una terminal en la raíz y usa Python 3.11+ con Docker activo, en un host Linux x86-64 o en Docker Desktop con contenedores Linux x86-64. La primera compilación descarga dependencias y verifica los pesos de E5.

```sh
python -m pip install PyYAML==6.0.3
python packaging/standalone/bundle.py
```

El ZIP y su carpeta descomprimida quedan en `.cache/`. Consulta `SHA256SUMS` para comprobar los ficheros. La [guía del paquete](../packaging/standalone/README.es.md) también viaja dentro del ZIP.

### Publicar el archivo del registro de una release

Ejecuta el workflow **Publish Kairos images** con el SHA-256 del ZIP de la release. Primero prueba las imágenes de ese ZIP: arranca Kairos con un sustituto de los embeddings y pasa la prueba de integración, y arranca la imagen `inference` aparte, sin red, y le pide un embedding. Si algo falla, no sube ninguna etiqueta. Después publica esas mismas imágenes y compara lo que tiene el registro con lo probado. Nunca sustituye una etiqueta que ya existe. Al terminar, su artefacto `kairos-compose` contiene cinco archivos: `kairos-compose.yaml`, generado con los digests publicados, los dos guiones de copia, que son los de ese ZIP, y sus huellas, `kairos-compose.yaml.sha256` y `kairos-backup.sha256`. Adjunta **los cinco** a la release:

```sh
gh run download <ejecución> --name kairos-compose --dir kairos-compose
cd kairos-compose
sha256sum -c kairos-compose.yaml.sha256 kairos-backup.sha256
gh release upload v<versión> kairos-compose.yaml kairos-compose.yaml.sha256 kairos-backup.sh kairos-backup.ps1 kairos-backup.sha256 --repo daycry/kairos
```

Para generarlos a mano, guarda en `digests.txt` las cinco líneas `imagen@sha256:…` del resumen del workflow y ejecuta `python packaging/standalone/bundle.py registry --digests digests.txt`. Los cinco quedan en `.cache/kairos-<versión>-linux-amd64/`. Sin `--digests` el empaquetador se niega a generarlos.

### Cambiar la versión recomendada de kairos-mem

El portal da la orden que instala `kairos-mem` con una versión fija. Después de **cada** versión de `kairos-mem`, cambia `recommendedKairosMem` en `web/src/agent-panel.ts` y la misma orden en `docs/install.md`, en `client/README.md` y en sus versiones en español. Una prueba los compara. Comprueba antes que el paquete de esa versión ya está adjunto a su release, porque la orden lo descarga. El cambio llega a la gente con la siguiente versión de Kairos.

## Despliegue avanzado desde el repositorio

El resto de la guía describe la instalación con el Compose del repositorio y un servidor Ollama externo. Elige esta modalidad si necesitas gestionar el despliegue mediante los scripts de operador.

## Requisitos

- Docker Desktop funcionando en Windows, o Docker Engine 28 o posterior y Compose 2.33.1 o posterior en Linux. El Compose usa `gw_priority` para la pasarela de entrada y `volume.subpath` para montar subdirectorios de volúmenes.
- Python 3.11 o posterior para los scripts del operador. El backend y sus dependencias se construyen dentro de Docker.
- Git.
- Acceso de red para descargar las imágenes y dependencias durante la primera construcción.
- Un servidor Ollama accesible con los modelos configurados disponibles y, para modelos cloud, su sesión autorizada. El servicio `ollama` del Compose es un proxy hacia ese servidor; no instala ni descarga modelos por sí mismo.

Los accesos locales usan `5173` para la web y `8790` para la API. Comprueba que esos puertos estén libres. PostgreSQL no publica su puerto. Los volúmenes tienen nombres estables para conservar instalaciones existentes; no levantes otra copia del repositorio suponiendo que será una instancia independiente.

## Descargar y preparar la configuración

Desde una carpeta de trabajo:

```powershell
git clone https://github.com/daycry/kairos.git
cd kairos
git checkout $(git describe --tags --abbrev=0 --match "v*")
Copy-Item -LiteralPath .env.example -Destination .env
```

La tercera orden te sitúa en la última versión publicada: `main` puede ir por delante. En Linux y macOS, usa `cp .env.example .env` en lugar de `Copy-Item …`.

En la raíz del repositorio están `docker-compose.yml`, `.env.example` y las carpetas `server`, `mcp`, `web`, `ollama-proxy`, `packaging`, `scripts` y `docs`.

Edita `.env` según la [referencia de configuración](configuration.es.md). En Windows, el ejemplo utiliza `C:/docker-secrets/knowledge-memory` para los secretos, fuera del repositorio. Conserva el modelo de embeddings y el destino de Ollama si ya los tienes preparados. El valor predeterminado de esta distribución para embeddings es `nomic-embed-text`; `MEMORY_LLM_MODEL` no tiene valor por defecto y solo se necesita si activas la extracción o las respuestas generadas. Una instalación nueva debe comprobar que su proveedor permita usarlos.

En Linux, selecciona una ruta privada accesible para el operador y Docker, por ejemplo `/srv/kairos/secrets`, y configura esa misma ruta en `MEMORY_SECRETS_DIR`. El destino `host.docker.internal` del ejemplo está pensado para Docker Desktop: en otro entorno define un destino de Ollama que sea realmente accesible desde el contenedor.

Configura `MEMORY_SECRETS_DIR` antes de usar Compose. Su directorio debe quedar fuera del repositorio y de carpetas sincronizadas. El despliegue comprueba las rutas léxicas y resueltas y termina con `secrets_dir_unsafe` si la ubicación es insegura. Se comprueban OneDrive, Dropbox, GoogleDrive y Google Drive (incluidos los nombres con esos prefijos), My Drive, Mi unidad, Shared drives, Unidades compartidas, iCloud Drive, iCloudDrive, Mobile Documents y Library/CloudStorage. También se comprueban las rutas configuradas por OneDrive, OneDriveCommercial y OneDriveConsumer, y las cuentas de Dropbox en `Dropbox/info.json` de `LOCALAPPDATA` y `APPDATA` en Windows.

No copies credenciales a `.env.example`, al README ni al repositorio. `.env` y `.private` están excluidos de Git.

Kairos no tiene contraseñas: se entra en el portal con Google, y sin un cliente de Google no puede entrar nadie. Configúralo antes de instalar, con las variables de [Configuración de Google](configuration.es.md#configuración-de-google-en-memory-api). Crea tú el directorio de `MEMORY_SECRETS_DIR` (en Linux, `install -d -m 700 /srv/kairos/secrets`) y guarda el secreto del cliente, en una línea, en su fichero `google_client_secret`: el instalador lo conserva.

## Primera instalación

Sitúate en la raíz del repositorio. Primero muestra el plan, sin iniciar servicios ni crear secretos:

```powershell
python scripts/deploy-memory.py
```

Solo en una instalación nueva de Windows, aplica:

```powershell
python scripts/deploy-memory.py --apply --fresh --secret-dir C:/docker-secrets/knowledge-memory --google-email admin@example.com
```

En Linux utiliza la ruta que configuraste en `.env`:

```sh
python3 scripts/deploy-memory.py --apply --fresh --secret-dir /srv/kairos/secrets --google-email admin@example.com
```

Cambia `admin@example.com` por la dirección de tu cuenta de Google: será la del primer administrador.

El script comprueba Docker, prepara los archivos privados que falten, construye imágenes, inicia la base, aplica las migraciones y prepara el usuario inicial. No reemplaza secretos existentes. Si encuentra una instalación existente conserva sus datos y realiza una copia previa antes de migrar. No uses `--fresh` para eludir un problema con un volumen o unas credenciales.

El despliegue ha terminado bien cuando escribe `Kairos deployment verified`. En una primera instalación esa línea sigue con `; /mcp not checked: …`, y es normal: todavía no hay ninguna clave. Si detrás sale un aviso de que nadie puede entrar (`nobody can sign in`), dice qué falta. Si falla una fase, las posteriores no se ejecutan. Inspecciona el estado antes de repetir. Una construcción correcta o un HTTP 200 no sustituyen la verificación final de herramientas MCP y manifiestos documentales.

## Acceso inicial y primer proyecto

Abre `http://127.0.0.1:5173/app/` y pulsa **Entrar con Google** con la cuenta que indicaste en `--google-email`. La primera vez queda vinculada al usuario `admin`. Tienes 72 horas (`MEMORY_INVITE_TTL`). Si se pasa el plazo, te equivocaste de dirección o instalaste sin esa opción, prepara otro vínculo:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin@example.com
```

En Windows restringe los permisos NTFS de la carpeta privada al operador y al acceso que necesite Docker Desktop. La [guía de identidad](identity.es.md) explica cómo invitar a otras personas.

En **Proyecto → Captura** crea el proyecto y decide su política de captura. En **Proyecto → Compartir** da acceso a otras personas. La instalación no importa repositorios, conversaciones ni candidatos pendientes. La captura empieza desactivada en proyectos nuevos. Para conectar Claude Code, Codex, OpenCode o Cursor, copia las órdenes de **Proyecto → Conectar agente**: no necesitas ninguna clave. En [instalación de clientes](install.es.md) están los demás casos.

Prueba una memoria sintética, comprueba su recibo y procesamiento y recupérala por su proyecto y procedencia. El [manual de usuario](manual.es.md) explica las vistas, filtros, reglas, trabajo y consultas.

## Instalar en un servidor remoto

Utiliza un nombre DNS y un proxy HTTPS. El ejemplo [Caddyfile.example](../server/memory_platform/Caddyfile.example) redirige hacia la web local. Si el VPS usa HestiaCP, su nginx hace de proxy: sigue [Instalar el servidor en un VPS con HestiaCP](server-install-hestia.es.md), que incluye las plantillas, las precauciones de convivencia y el uso de Portainer. Mantén `5173` y `8790` enlazados a loopback; no expongas directamente PostgreSQL.

Antes de recrear los servicios, pon el origen HTTPS exacto en `MEMORY_PUBLIC_URL` y en `MEMORY_ALLOWED_ORIGINS`, define `MEMORY_COOKIE_SECURE=1` y registra `<origen>/oauth/google/callback` como URI de redirección de tu cliente de Google. Un origen es el esquema y el dominio, sin rutas ni barra final. Para los clientes, la URL base será la dirección HTTPS del servidor y MCP estará en `/mcp/`; no necesitan acceso a carpetas remotas.

Comprueba en el VPS la cadena Caddy → `portal-edge` → nginx → API. El script de despliegue no abre ninguna sesión, así que no comprueba que llegue la IP del cliente: sigue la comprobación manual de [Claves y acceso](operations-access.es.md#límites-de-acceso-y-ip-del-cliente).

### Cloudflare delante del servidor

Si el dominio pasa por Cloudflare, su **Browser Integrity Check** rechaza las peticiones de los clientes MCP (Claude Code, Codex, OpenCode, `kairos-mcp`) porque no llevan la firma de un navegador. El síntoma es un **403 con el error 1010** (`browser_signature_banned`; también puede ser otro 1xxx, como 1020) en `/mcp`, aunque la credencial sea válida y el servidor esté sano.

Crea **una regla de configuración** (Rules → Configuration Rules) que apague Browser Integrity Check para estas rutas del hostname público (aquí `kairos.example.com`):

| Rutas | Para qué |
|---|---|
| `/mcp` (y `/mcp/`) | el endpoint MCP |
| `/.well-known/` | los metadatos de OAuth que leen los clientes antes de entrar |
| `/oauth/` | la vuelta de Google (`/oauth/google/callback`) y la entrada de las aplicaciones OAuth |

Expresión de ejemplo: `(http.host eq "kairos.example.com") and (starts_with(http.request.uri.path, "/mcp") or starts_with(http.request.uri.path, "/.well-known/") or starts_with(http.request.uri.path, "/oauth/"))`, con **Browser Integrity Check: Off**. Si tienes reglas WAF o de «Bot Fight Mode» que también actúan sobre esas rutas, ponles una excepción equivalente. No apagues el control para el resto del dominio: el portal sigue protegido.

**Cómo se reconoce.** `memory-admin probe` (y el servicio `memory-probe`) llaman **`blocked_by_proxy`** a un 403 que trae la cabecera `cf-ray` **y** un error 1xxx de Cloudflare en el cuerpo (`error_code` entre 1000 y 1999, o el texto `error code: 1xxx`), y lo distinguen de `unauthorized`, que es una credencial que el servidor rechazó. Con `blocked_by_proxy` no revoques ni rotes la clave: corrige la regla. Un 403 con `cf-ray` pero sin error 1xxx, o un 1010 sin `cf-ray`, sigue siendo lo que diga el servidor. La sonda no imprime lo que dijo el proxy, solo el código.

## Actualizar, comprobar y recuperar

En una instalación existente, trae el código de la versión nueva como en [Actualizar Kairos](operations-upgrade.es.md#actualizar) y ejecuta la orden de abajo. Desde la 0.5.0, [configura antes la entrada con Google](operations-upgrade.es.md#desde-la-050-entrar-con-google): sin ella nadie puede entrar en el portal.

```powershell
python scripts/deploy-memory.py --apply
```

El procedimiento conserva configuración, secretos, modelos y volúmenes; no cambia la política de captura ni reenvía fuentes. Para pasar de 0.4.x a 0.14.1 añade `--stop-services-before-migrate` y reserva una ventana de mantenimiento. `--rollback` vuelve a las imágenes anteriores ([retroceso](operations-upgrade.es.md#volver-a-la-versión-anterior---rollback)). Para diagnosticar sin modificar servicios:

```powershell
python scripts/diagnose-deployment.py
```

El despliegue registra su resultado privado en `.private/deployment-status.json`. Para comprobar también las herramientas y los documentos, usa `--verify-key-file` con una clave existente de lectura para los proyectos necesarios. Las copias, restauraciones aisladas, recuperación de trabajos y problemas de conexión están documentados en [operación](operations.es.md).

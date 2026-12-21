# Kairos · Instalación rápida en Docker o Portainer

Paquete para una **instalación nueva**, un único host Linux x86-64, Docker Engine 28+ o Docker Desktop con contenedores Linux. Requiere Compose 2.33.1+ por la prioridad de las redes. En Portainer utiliza Docker Standalone con un motor de Compose compatible. No se ha preparado para Swarm. Los modelos y las imágenes están incluidos en el ZIP de distribución.

## Instalación desde el registro

[**Descargar kairos-compose.yaml**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Última versión](https://github.com/daycry/kairos/releases/latest)

Elige **una** ruta para una instalación nueva. Docker y Portainer pueden descargar las cinco imágenes desde `ghcr.io/daycry/kairos`. Si el host está desconectado o el archivo Compose aún no figura en **Assets**, usa el ZIP sin conexión.

### Docker Compose

Guarda [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) en una carpeta vacía y abre una terminal allí. En Linux también puedes descargarlo con `curl -fLO https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml`. Para comprobar que el archivo es el publicado, descarga también `kairos-compose.yaml.sha256` de la misma versión, guárdalo junto a él y ejecuta `sha256sum -c kairos-compose.yaml.sha256`; debe responder `OK`. En las versiones posteriores a 0.4.2, cada imagen del archivo va fijada por su digest (`ghcr.io/daycry/kairos:<versión>-<rol>@sha256:…`), de modo que Docker descarga exactamente el contenido publicado aunque una etiqueta cambie. El archivo de 0.4.2 solo usa etiquetas y no tiene `.sha256`.

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

Si la API está arrancando, espera unos segundos y repite únicamente el segundo comando.

### Portainer Standalone

1. Abre **Stacks → Add stack**, asigna el nombre `kairos` y elige **Upload**.
2. Sube [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) y pulsa **Deploy the stack**. El host necesita acceso a `ghcr.io`. Puedes dejar las variables predeterminadas en local.
3. En **Containers**, abre la consola de `memory-api`, selecciona `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`.

### Primer acceso

Abre [el portal en el host Docker](http://127.0.0.1:5173/). En un servidor remoto prepara primero un proxy HTTPS que conserve Host y el origen del navegador. La configuración inicial solo publica el puerto en el propio host.

Introduce el código temporal, crea una contraseña de al menos 12 caracteres para `admin` y confirma el asistente. Entra en **Configuración** para crear tu primer proyecto.

## Instalación sin conexión con el ZIP

[**Descargar Kairos 0.5.0 · Linux x86-64 · ZIP de 448 MB**](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

En [GitHub Releases](https://github.com/daycry/kairos/releases/latest), abre **Assets** y elige el ZIP que termina en `-linux-amd64.zip`. Los archivos **Source code** solo contienen el código fuente. Descarga también el archivo `.sha256` de la misma versión si quieres verificar el ZIP antes de extraerlo.

En Linux, guarda ambos archivos juntos y ejecuta este comando desde la carpeta de descarga.

```sh
sha256sum -c kairos-0.5.0-linux-amd64.zip.sha256
```

En PowerShell, compara el resultado de `Get-FileHash .\kairos-0.5.0-linux-amd64.zip -Algorithm SHA256` con el valor del archivo `.sha256`. Si no coinciden, vuelve a descargar ambos archivos.

Descomprime el ZIP en una carpeta nueva. Elige una de las dos rutas siguientes. Para uso local no necesitas configurar variables ni instalar Python, Ollama o un modelo adicional.

### Docker Compose sin conexión

Abre una terminal en la carpeta que contiene `compose.yaml`.

```sh
docker image load -i images.tar
docker compose -p kairos up -d
docker compose -p kairos exec memory-api cat /tmp/kairos-setup-code
```

Espera al arranque de la API antes de consultar el código. Abre [el portal](http://127.0.0.1:5173/). Usa el código en privado, elige una contraseña para `admin` y confirma la configuración. El código temporal cambia si reinicias la API antes de terminar. Tras el alta dejará de existir. Entra con tu contraseña y crea el primer proyecto desde **Configuración**.

### Portainer sin conexión

1. En el entorno de destino abre **Images → Import** y carga `images.tar`. Si el proxy limita el tamaño de las subidas, utiliza `docker image load -i images.tar` en ese host. Comprueba que se han cargado las cinco imágenes `kairos-local/*` descritas en `images.json`.
2. Abre **Stacks → Add stack → Upload**, usa el nombre `kairos` y sube `compose.yaml`. Utiliza las imágenes locales sin forzar nuevas descargas. Puedes cargar `variables.env` o indicar solo los valores que quieras cambiar.
3. Pulsa **Deploy the stack**. Los trabajos `prepare` y `memory-migrate` finalizan con código 0. Es normal que el resto de los servicios espere al asistente. El trabajo `seal` también lo espera y finaliza con código 0 al terminar el alta.
4. En **Containers**, abre la consola de `memory-api`, elige `/bin/sh` y ejecuta `cat /tmp/kairos-setup-code`. Abre [el portal en el host Docker](http://127.0.0.1:5173/) o la dirección HTTPS del servidor remoto. Introduce el código y crea la contraseña de `admin` con al menos 12 caracteres.

## Variables opcionales

Ninguna es obligatoria para uso local. En Docker Compose copia `variables.env` a `.env` antes de levantar el stack si quieres modificar estos valores.

| Variable | Predeterminado | Para qué sirve |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | IP del host que recibe las conexiones al portal |
| `KAIROS_PORT` | `5173` | Puerto del portal y de los accesos a la API y MCP mediante el portal |
| `KAIROS_NET` | `10.245.238` | Tres primeros octetos de una red privada libre. Se usan las subredes .0/29 y .8/29 |
| `KAIROS_EMBED_THREADS` | `2` | Hilos de CPU del motor semántico, entre 1 y 32 |
| `KAIROS_TRUSTED_PROXIES` | `<KAIROS_NET>.2/32,<KAIROS_NET>.9/32` | Proxies cuya cabecera `X-Forwarded-For` acepta la API para conocer la IP del cliente. El valor sustituye la lista completa: si añades un proxy HTTPS de otro equipo, conserva las dos direcciones predeterminadas y añade solo la IP exacta de ese proxy. Sin él, todos sus clientes comparten la IP del proxy y su bloqueo de inicio de sesión. Usa direcciones o redes de al menos /24 (IPv4) o /64 (IPv6) y nunca las de los clientes |

En un servidor remoto prepara un proxy HTTPS que conserve la cabecera Host y el origen de la petición. Si el proxy está en el propio host, puede dirigirse a `127.0.0.1:5173`. Si está en otro equipo, elige una IP privada accesible solo desde el proxy. Abre el asistente desde la dirección HTTPS definitiva. El portal registra el origen exacto del navegador, incluido el puerto, y utiliza cookies seguras en HTTPS. HTTP solo admite direcciones locales. No expongas directamente el puerto HTTP a Internet.

## Inteligencia artificial

El paquete incluye [Multilingual E5 Small en CPU](EMBEDDINGS.md). La búsqueda local y las herramientas MCP de recuperación funcionan sin cuenta externa, Ollama ni GPU. La generación de texto está **desactivada por defecto**. Durante el alta puedes elegir un servidor compatible con OpenAI que admita Chat Completions y esquemas JSON, OpenAI, Anthropic u OpenCode Cloud. Selecciona únicamente las funciones que necesites. La extracción envía al proveedor la captura que deba procesarse y las respuestas envían la pregunta y las fuentes seleccionadas. Pueden generar costes.

### OpenCode Cloud

En **Memoria** elige **OpenCode Cloud**, introduce una clave de API de OpenCode Console y el ID del modelo sin prefijo. El asistente sugiere algunos modelos del [catálogo de Chat Completions](https://opencode.ai/docs/console/models/). Comprueba que el modelo elegido admita `response_format` con `json_schema`. El asistente guarda la configuración sin realizar llamadas de pago. La [API de OpenCode](https://opencode.ai/docs/console/api/inference/) requiere un modelo disponible para clientes externos. Los modelos gratuitos de chat están restringidos a OpenCode. Kairos no simula sesiones de agentes de programación ni garantiza la cobertura de [Go](https://opencode.ai/docs/console/go/). Revisa la facturación de tu espacio de trabajo.

### Otros servidores y almacenamiento de claves

Para un servidor compatible en el host, indica la URL base, por ejemplo `http://host.docker.internal:8080/v1`. Usa HTTPS si requiere clave. El nombre del modelo debe existir en el proveedor. Las claves de API se guardan en un volumen privado del stack, fuera del YAML y de las variables de entorno. Solo el asistente lo escribe: en cuanto termina el alta, el trabajo `seal` lo pasa a root y lo deja en solo lectura para los servicios. Hace lo mismo con el volumen de configuración (`settings`), que guarda las opciones del alta, y la API no empieza a servir hasta que los dos están sellados. Antes de sellar, `seal` comprueba que el volumen de configuración solo contiene ficheros normales y que el de proveedor solo contiene `generation.json`; si encuentra un enlace, una carpeta o cualquier otra entrada, se detiene sin sustituir ningún fichero (con ambos volúmenes ya cerrados a la API, de modo que no arranca hasta que lo revises). Para sellar, root no cambia el dueño y el modo de cada fichero en su sitio, sino que escribe una copia en un fichero nuevo y la renombra sobre el original: un descriptor de escritura que la API hubiera abierto antes queda apuntando a un fichero que ya nadie alcanza y no puede alterar lo sellado. Al acabar deja la marca `sealed`, propiedad de root, y la API solo da el sellado por bueno con esa marca y con todos los ficheros de root y en solo lectura. Al arrancar, la API y el trabajador solo aplican las cinco opciones que escribe el asistente e ignoran, con un aviso en el registro, cualquier otra variable del fichero. Si `seal` falla, la API no arranca; revisa su registro con `docker compose -p kairos logs seal`. Este volumen no está cifrado por la aplicación. Protege el acceso al host y las copias de seguridad. Las credenciales de las aplicaciones de escritorio no se utilizan.

## Operación

Usa `docker compose -p kairos ps -a` para comprobar los servicios. El portal expone `/health/ready` una vez configurado. Para parar y volver a levantar el stack conserva el nombre del proyecto y todos sus volúmenes. No elimines los volúmenes ni uses la opción `-v` de `down`. La base, los ficheros de conexión y la configuración constituyen un conjunto. Cambiar de modelo de embeddings requiere reindexar el contenido.

Las credenciales de PostgreSQL se generan al inicio. El asistente no vuelve a ejecutarse: cada arranque usa la configuración sellada en el alta. Si en unos volúmenes ya instalados falta `installed.json`, `prepare` se detiene con un error y no reabre los volúmenes; restaura entonces el conjunto original. No apuntes este paquete a una base existente ni lo uses como actualización de otro despliegue. Los perfiles avanzados de copias externas, sonda y operador del repositorio se gestionan por separado.

Guías de Portainer para [importar imágenes](https://docs.portainer.io/user/docker/images/import) y [crear stacks](https://docs.portainer.io/user/docker/stacks/add).

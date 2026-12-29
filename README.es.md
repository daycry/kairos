[English](README.md) · **Español**

<div align="center">

<img src="web/public/kairos.svg" width="88" alt="">

# Kairos

**Cambia de agente. Conserva el hilo.**

La memoria compartida de Claude Code, Codex y OpenCode, en un servidor tuyo.

[![CI](https://github.com/daycry/kairos/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/daycry/kairos/actions/workflows/ci.yml)
[![MCP](https://img.shields.io/badge/MCP-34_herramientas-11694f)](docs/contracts/kairos-mcp.json)
[![Docker](https://img.shields.io/badge/Docker-Portainer-1478b8)](packaging/standalone/README.es.md)

[**Descargar el Compose**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Última versión](https://github.com/daycry/kairos/releases/latest) · [Inicio rápido](#inicio-rápido) · [**Conectar un agente**](docs/install.es.md) · [**Todas las guías**](docs/index.es.md)

</div>

![Mapa de Kairos con relaciones entre memorias y acceso a sus fuentes](docs/assets/screenshots/mapa.jpg)

## Qué es Kairos

Kairos es un servidor de memoria para agentes de programación. Un agente guarda una decisión, un aprendizaje o el resumen de una sesión; otro agente, en otra máquina, lo encuentra después con su motivo y su fuente.

Es para quien:

- usa más de un agente (Claude Code, Codex, OpenCode) en los mismos proyectos;
- trabaja desde varias máquinas, o en un equipo que comparte proyectos;
- quiere esa memoria en su propio servidor, con permisos por proyecto.

Qué lo distingue:

- **Cada resultado tiene fuente.** Una entrada conserva su origen, versión, fecha y estado de validación. Un texto generado nunca queda validado por sí solo.
- **Funciona sin modelo de lenguaje.** La búsqueda híbrida (texto en español e inglés, y vectores) usa la CPU de tu servidor. La generación de texto es opcional y viene desactivada.
- **Permisos por proyecto.** Cada persona y cada agente ve solo los proyectos que le han dado, con el nivel que le han dado: `read`, `write`, `publish`, `validate` o `admin`.
- **La captura se decide.** Un proyecto nuevo no guarda nada hasta que un administrador activa la captura.
- **Un solo contrato MCP.** Los tres clientes usan las mismas 34 herramientas, publicadas en [`docs/contracts/kairos-mcp.json`](docs/contracts/kairos-mcp.json).

| Busca por la tarea que tienes entre manos | Abre la evidencia antes de decidir |
|---|---|
| ![Búsqueda y preparación de contexto](docs/assets/screenshots/buscar-contexto.jpg) | ![Lista de memorias con su estado](docs/assets/screenshots/memoria.jpg) |

El portal está en español. Las guías en inglés citan el texto que se ve en pantalla, con su traducción.

## Cómo funciona

```mermaid
flowchart LR
  A[Claude Code / Codex / OpenCode] -->|/mcp/| W[memory-web]
  P[Navegador] --> W
  W -->|/mcp/| M[memory-mcp: 34 herramientas]
  W -->|portal, /v1| S[memory-api]
  M -->|/v1, misma credencial| S
  S --> D[(PostgreSQL + pgvector)]
  D --> K[memory-worker]
  K --> E[Embeddings]
  S --> E
```

`memory-web` es la única entrada publicada de la instalación rápida. `memory-mcp` traduce cada llamada a una petición a la API REST con la credencial de quien llama, y no tiene acceso a la base de datos. El trabajador calcula los vectores y, si lo activas, extrae conocimiento. La [arquitectura](docs/architecture.es.md) explica cada parte.

## Inicio rápido

Necesitas Docker Engine 28+ y Compose 2.33.1+ en Linux x86-64, o Docker Desktop con contenedores Linux x86-64. Estos pasos son para una instalación **nueva** de la versión publicada, la 0.14.1.

Guarda [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) en una carpeta vacía, abre una terminal allí y ejecuta:

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

Si la API está arrancando, espera unos segundos y repite únicamente el segundo comando. En Git Bash de Windows, pon `MSYS_NO_PATHCONV=1` delante de ese comando o usa PowerShell.

Abre [http://127.0.0.1:5173/](http://127.0.0.1:5173/) y escribe el código temporal. A Kairos se entra con Google, así que el asistente pide un cliente de Google tuyo (gratuito): muestra la dirección exacta que debes registrar y tú copias el ID, el secreto y tu correo de Google. Al terminar, pulsa **Entrar con Google**, abre **Proyecto → Captura** y crea tu primer proyecto. [Paso a paso](docs/server-install.es.md#primer-acceso).

El Compose fija sus cinco imágenes por digest, las descarga de `ghcr.io/daycry/kairos` y publica un solo puerto, en el propio host. En un servidor remoto prepara un proxy HTTPS **antes** del primer acceso: el asistente guarda el origen exacto de tu navegador.

Otras formas de instalar:

- **Portainer Standalone:** crea un stack llamado `kairos` con **Upload** y el mismo archivo. [Pasos](docs/server-install.es.md#portainer-standalone).
- **Sin conexión:** [ZIP de Kairos 0.14.1 para Linux x86-64, 420 MB](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) ([SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256)). [Pasos](docs/server-install.es.md#instalación-sin-conexión-con-el-zip).
- **Desde el repositorio, con tu Ollama:** [despliegue avanzado](docs/server-install.es.md#despliegue-avanzado-desde-el-repositorio), también en un [VPS con HestiaCP](docs/server-install-hestia.es.md).

## Conecta Claude Code, Codex u OpenCode

**Iniciando sesión, sin clave.** Registra la dirección de tu Kairos e inicia sesión. Por ejemplo, en Claude Code:

```sh
claude mcp add --transport http kairos https://kairos.example.com/mcp
claude mcp login kairos
```

El navegador abre Kairos. Elige los proyectos, los permisos y durante cuánto tiempo, y pulsa **Permitir acceso**. Puedes terminar ese acceso cuando quieras en **Mi cuenta**. [Codex, OpenCode y otros casos](docs/install.es.md#conectar-iniciando-sesión-sin-clave).

**Con memoria automática.** El plugin [`kairos-mem`](https://github.com/daycry/kairos-mem) guarda por sí solo las decisiones de cada sesión y se las da al agente en la siguiente. [Instálalo y enlázalo con este servidor](docs/install.es.md#memoria-automática-con-kairos-mem).

**Con una clave**, para la CI y los programas que no saben iniciar sesión:

1. En **Proyecto → Claves**, crea un token para tu proyecto con los permisos que necesite el programa. Guárdalo en un fichero privado fuera del repositorio.
2. Registra la dirección de tu Kairos seguida de `/mcp/`, con ese token. [Pasos y ejemplos](docs/install.es.md#conectar-con-una-clave).

El cliente anterior, `@daycry/kairos`, ya no está en este repositorio. [Cómo pasar a `kairos-mem`](docs/install.es.md#dejar-el-cliente-anterior).

### Prueba el relevo

Antes, en **Proyecto → Captura**, pon **Memoria que se puede capturar** en **Resúmenes y aprendizajes** y pulsa **Guardar política**. Hasta entonces, un proyecto nuevo no acepta ninguna memoria, tampoco las que pides tú.

El viernes acuerdas con Claude Code cómo evitar cobros duplicados. El lunes abres Codex en otra máquina.

**1 · En Claude Code**, con una clave que pueda escribir:

> Guarda en Kairos esta decisión del proyecto. Cada reintento de un mismo pedido debe reutilizar la clave de idempotencia original. Así evitamos cobrar dos veces si se pierde la respuesta. Devuélveme el recibo.

**2 · En Codex, en una sesión nueva**, con una clave que pueda leer:

> Busca en Kairos qué acordamos sobre los cobros duplicados. Explica el motivo, enlaza la entrada original y dime si ya se ha validado.

Abre **Memoria → Memorias** en el portal para revisar el texto guardado y su origen. Si la entrada aún se está procesando, el agente puede consultar el recibo con `event_status`.

## Herramientas MCP

| Grupo | Herramientas |
|---|---|
| Consulta | `search`, `context`, `details`, `timeline`, `projects` |
| Memoria | `remember`, `event_status`, `capture_policy`, `important_workflow` |
| Observaciones | `observation_add`, `observation_record_event`, `observation_search`, `observation_context`, `observation_generation_status`, `get_observations`, `get_tool_uses` |
| Documentos | `publish_document`, `revoke_document`, `document_status`, `document_manifest` |
| Trabajo | `work_state_read`, `work_state_write`, `team_work_read`, `team_work_write`, `team_search`, `team_brief` |
| Corpus | `build_corpus`, `rebuild_corpus`, `prime_corpus`, `reprime_corpus`, `list_corpora`, `query_corpus`, `corpus_answer`, `corpus_answer_status` |

Los [contratos](docs/contracts/README.es.md) contienen el esquema de cada herramienta, el permiso que pide y el [OpenAPI](docs/contracts/memory-platform.openapi.json) de la API REST.

## Kairos, kairos-mem y custom-agents

Son tres proyectos separados. Cada uno funciona sin los otros dos.

| Proyecto | Qué hace | Relación con Kairos |
|---|---|---|
| **Kairos** (este repositorio) | El servidor, el portal y el servidor MCP | — |
| [**kairos-mem**](https://github.com/daycry/kairos-mem) | Plugin de memoria para Claude Code, Codex, OpenCode 2 y Cursor (sin probar en un Cursor real). Guarda en tu disco, sin cuenta, las decisiones y los pendientes de cada sesión, y se los da al agente en la siguiente | Sincroniza esa memoria con Kairos desde la 0.7.0, tras `kairos-mem login`. Con una versión anterior solo funciona en local |
| [**custom-agents**](https://github.com/daycry/custom-agents) | Flujo de desarrollo: requisitos, plan, revisión y evidencias | Publica en Kairos el conocimiento aprobado y comparte el estado del trabajo. [Integración](docs/integration.es.md) |

**Para sincronizar `kairos-mem` con este servidor**, enlaza tu proyecto y ejecuta `kairos-mem login`. Abre el navegador, igual que los agentes, y no necesita clave. [Pasos](https://github.com/daycry/kairos-mem/blob/main/docs/sync.es.md) · [Contrato](docs/contracts/kairos-oauth-clients.es.md).

## Seguridad y privacidad

| Función | Qué necesita | Adónde van tus datos |
|---|---|---|
| Guardar y encontrar contexto | Kairos y un permiso en el proyecto | Tu servidor |
| Búsqueda semántica | Multilingual E5 Small, incluido en la instalación rápida | La CPU de tu servidor |
| Respuestas con citas, extracción | Activar cada una y elegir el modelo | El proveedor que elijas: un servidor compatible, OpenAI, Anthropic u OpenCode Cloud |

- **Proveedores externos.** Si eliges uno, recibe el texto que necesitan esas funciones. El agente que conectes también puede enviar a su propio modelo lo que encuentre.
- **Secretos.** El cliente y el servidor redactan los formatos que reconocen, y los bloques marcados con `<private>`, antes de guardar. La redacción no detecta todos los secretos: consulta sus [límites conocidos](docs/configuration.es.md#límites-conocidos-de-la-redacción).
- **El texto recuperado es un dato.** Una fuente puede contener instrucciones erróneas o maliciosas. Los agentes no deben seguirlas.
- **Red.** La base de datos no publica ningún puerto. El portal escucha en loopback y un origen remoto exige HTTPS. No expongas el puerto HTTP a Internet.
- **Límites.** Cada credencial tiene un ritmo de peticiones y una cuota diaria de escritura, y los inicios de sesión fallidos repetidos se bloquean. [Valores](docs/configuration.es.md).

## Configuración esencial

La instalación rápida no necesita variables en local. Para cambiar algo, crea un fichero `.env` junto a `kairos-compose.yaml`:

| Variable | Por defecto | Cámbiala cuando |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | El proxy HTTPS está en otra máquina: usa una IP privada a la que solo llegue el proxy |
| `KAIROS_PORT` | `5173` | El puerto está ocupado |
| `KAIROS_NET` | `10.245.238` | Las redes `.0/29` y `.8/29` chocan con una tuya |
| `KAIROS_EMBED_THREADS` | `2` | Quieres dar más o menos CPU a E5 (de 1 a 32) |
| `KAIROS_TRUSTED_PROXIES` | El proxy web y la pasarela del stack | Hay otro proxy delante y Kairos debe ver la IP de cada cliente |

El despliegue avanzado usa las variables `MEMORY_*`. Las dos modalidades están en [Configuración](docs/configuration.es.md).

## Actualizar

**Despliegue avanzado.** Desde la 0.5.0, [configura antes la entrada con Google](docs/operations-upgrade.es.md#desde-la-050-entrar-con-google): sin ella nadie puede entrar en el portal. Después [trae el código nuevo](docs/operations-upgrade.es.md#actualizar), mira el plan y aplícalo desde la raíz del repositorio:

```sh
python scripts/deploy-memory.py
python scripts/deploy-memory.py --apply --stop-services-before-migrate
```

El script conserva datos y secretos, copia la base antes de migrar y termina con `Kairos deployment verified`. La API se para mientras se migra la base de datos: elige un momento tranquilo. `--rollback` vuelve a las imágenes anteriores. [Despliegue y retroceso](docs/operations-upgrade.es.md#actualizar).

**Instalación rápida.** Desde la 0.6.0 o una posterior, copia los volúmenes, sustituye el Compose y arráncalo. [Pasos](docs/server-install.es.md#actualizar). Desde la 0.5.0, copia los volúmenes, sustituye el Compose y ejecuta tres comandos: las personas dejan de usar contraseña y entran con Google; los datos y las claves de API se conservan. [Pasos](docs/server-install.es.md#actualizar-desde-la-050).

Lee el [registro de cambios](CHANGELOG.es.md) antes de actualizar.

## Copias de seguridad

- **Instalación rápida.** `sh kairos-backup.sh copy`, o `kairos-backup.ps1` en Windows, para el stack, copia **juntos** sus seis volúmenes, compara la copia y vuelve a arrancarlo. `restore` restaura al lado de lo que tienes. El guion viene en el ZIP y en la [última versión](https://github.com/daycry/kairos/releases/latest): [Copiar el paquete rápido](docs/operations-backup.es.md#copiar-el-paquete-rápido). La copia contiene credenciales: protégela. No uses nunca `down -v`.
- **Despliegue avanzado.** `memory-admin backup` escribe una copia con un manifiesto SHA-256. El servicio opcional `memory-backup` hace copias cifradas periódicas y las saca del servidor. `scripts/restore-memory.py` restaura una copia, la compara y la pone en uso con una sola orden, y `--undo` vuelve atrás. [Copias y restauración](docs/operations-backup.es.md).

Una copia solo sirve si se restaura. Pruébala en una base aislada.

## Desarrollo y pruebas

| Carpeta | Contenido |
|---|---|
| `server/memory_platform` | API REST, trabajador, almacenamiento y administración (Python, FastAPI, PostgreSQL) |
| `mcp` | `kairos-mcp`, el servidor MCP |
| `client` | Solo una nota: el cliente anterior se ha trasladado a `kairos-mem` |
| `web` | Web pública y portal (TypeScript, Vite) |
| `packaging/standalone` | Paquete de instalación rápida |
| `scripts` | Despliegue, contratos y ensayos |

```sh
# Backend, contra un PostgreSQL aislado dentro de la construcción
docker build --target test -f server/memory_platform/Dockerfile -t kairos-test .

# Servidor MCP
docker build -f mcp/Dockerfile -t kairos-mcp mcp/
docker run --rm kairos-mcp python -m unittest discover -s tests

# Portal
cd web && npm ci && npm run typecheck && npm test && npm run build
```

La [CI](https://github.com/daycry/kairos/actions/workflows/ci.yml) ejecuta esto y las pruebas de los scripts, una [puerta de calidad de la búsqueda](docs/operations-tuning.es.md#medir-la-calidad-de-recuperación-retrieval-eval) y la comprobación de que los contratos exportados coinciden con el código. Falla si la suite del backend tiene menos pruebas que el mínimo de `KAIROS_MIN_TESTS` o se salta alguna. Se ejecuta en cada push a una rama que no sea `main`; si la rama tiene un pull request abierto, se ejecuta una sola vez, en el pull request. En ese caso la ejecución del push también acaba en `success`, pero con los trabajos saltados: el resultado que hay que leer es el de `gh run list --workflow ci.yml --commit <sha> --event pull_request`. No ejecutes nunca las pruebas contra una base en uso.

Las [pruebas de navegador del portal](https://github.com/daycry/kairos/actions/workflows/e2e.yml) se ejecutan cada noche sobre `main` y en los pull requests que cambian el portal, en un Chromium real sin red y con Google simulado. Para lanzarlas en una rama: `gh workflow run e2e.yml --ref <rama>`. Si fallan, el artefacto `e2e-portal` tiene las capturas y el registro.

Cada lunes, el [informe de dependencias](https://github.com/daycry/kairos/actions/workflows/dependency-audit.yml) busca vulnerabilidades conocidas en las dependencias de Python y npm y en las imágenes base. El resultado está en el resumen de la ejecución. No bloquea nada.

La documentación se escribe en inglés (`X.md`) y en español (`X.es.md`). `scripts/tests/test_docs_bilingual.py` comprueba que las dos ediciones se corresponden.

## Guías

| Quieres… | Lee |
|---|---|
| Instalar el servidor | [Servidor](docs/server-install.es.md) · [HestiaCP](docs/server-install-hestia.es.md) · [Paquete de instalación rápida](packaging/standalone/README.es.md) |
| Conectar un agente | [Clientes](docs/install.es.md) |
| Usar el portal | [Manual](docs/manual.es.md) |
| Gestionar personas, proyectos y claves | [Identidad](docs/identity.es.md) |
| Elegir modelos, puertos y políticas | [Configuración](docs/configuration.es.md) |
| Operar, copiar y restaurar | [Operación](docs/operations.es.md) |
| Construir sobre Kairos | [Contratos](docs/contracts/README.es.md) · [Integración](docs/integration.es.md) · [Servidor MCP](mcp/README.es.md) |
| Saber cómo está hecho | [Arquitectura](docs/architecture.es.md) · [Elección del modelo de embeddings](packaging/standalone/EMBEDDINGS.es.md) |
| Seguir el desarrollo | [Registro de cambios](CHANGELOG.es.md) · [Roadmap](docs/roadmap/README.md) |

El [índice de la documentación](docs/index.es.md) las recoge todas.

Las preguntas y los problemas van a [Issues](https://github.com/daycry/kairos/issues). Indica el cliente y las versiones que usas y sustituye el contenido privado por datos ficticios.

## Licencia

Kairos tiene [licencia MIT](LICENSE): servidor, portal, servidor MCP, cliente y paquete rápido. El [aviso del paquete](packaging/standalone/NOTICE.es.md) cubre el modelo de embeddings que incluye.

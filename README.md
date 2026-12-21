<div align="center">

<img src="web/public/kairos.svg" width="88" alt="">

# Kairos

**Cambia de agente. Conserva el hilo.**

La memoria compartida de Claude Code, Codex y OpenCode.

Guarda una decisión en una sesión y recupera su motivo y su fuente en la siguiente.

[![CI](https://github.com/daycry/kairos/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/daycry/kairos/actions/workflows/ci.yml)
[![MCP](https://img.shields.io/badge/MCP-34_herramientas-11694f)](docs/contracts/kairos-mcp.json)
[![Docker](https://img.shields.io/badge/Docker-Portainer-1478b8)](packaging/standalone/README.md)

[**Descargar Compose**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Última versión](https://github.com/daycry/kairos/releases/latest) · [Docker Compose](#docker-compose) · [Portainer](#portainer-standalone) · [**Ver la demo**](#prueba-el-relevo) · [**Conectar un agente**](docs/install.md) · [**Manual**](docs/index.md)

</div>

![Mapa de Kairos con relaciones entre memorias y acceso a sus fuentes](docs/assets/screenshots/mapa.jpg)

## Prueba el relevo

El viernes acuerdas con Claude Code cómo evitar cobros duplicados. El lunes abres Codex en otra máquina. ¿Cuánto contexto tienes que volver a escribir?

Conecta Claude Code y Codex al mismo proyecto de prueba. Si añades OpenCode para el último paso, dale acceso de lectura. Da permiso de escritura al primero y de lectura al segundo. Activa la captura que necesites en el proyecto.

**1 · En Claude Code**

> Guarda en Kairos esta decisión del proyecto. Cada reintento de un mismo pedido debe reutilizar la clave de idempotencia original. Así evitamos cobrar dos veces si se pierde la respuesta. Devuélveme el recibo.

**2 · En Codex, en una sesión nueva**

> Busca en Kairos qué acordamos sobre los cobros duplicados. Explica el motivo, enlaza la entrada original y dime si ya se ha validado.

**3 · Opcional, en OpenCode o en otra sesión de Codex**

> Recupera esa decisión y propón una prueba que demuestre que un segundo intento del mismo pedido produce un único cobro.

Comprueba el resultado en **Memoria y aprendizajes**. Puedes revisar el texto guardado, identificar su origen y corregirlo. Si la entrada aún se está procesando, consulta el recibo con `event_status`. Los mensajes son un ejemplo para probar con tus agentes.

| Busca por la tarea que tienes entre manos | Abre la evidencia antes de decidir |
|---|---|
| ![Búsqueda y preparación de contexto](docs/assets/screenshots/buscar-contexto.jpg) | ![Detalle de una memoria y su estado](docs/assets/screenshots/memoria.jpg) |

## Instala Kairos

Necesitas Docker Engine 28+ y Compose 2.33.1+ en Linux x86-64 o Docker Desktop con contenedores Linux x86-64.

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

### Instalación sin conexión

[**Descargar Kairos 0.5.0 · Linux x86-64 · ZIP de 448 MB**](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

Descomprime el ZIP en una carpeta vacía. En Docker ejecuta `docker image load -i images.tar` y sigue los comandos anteriores cambiando `kairos-compose.yaml` por `compose.yaml`. En Portainer importa primero `images.tar` en **Images → Import** y sube el archivo `compose.yaml` del ZIP. [Guía de instalación y verificación](docs/server-install.md).

¿Ya tienes datos? Consulta [operación y recuperación](docs/operations.md) antes de actualizar.

## Tú decides qué sale de tu equipo

| Función | Qué necesitas | Dónde se procesa |
|---|---|---|
| Guardar y recuperar contexto | Kairos y permisos de proyecto | Tu servidor |
| Búsqueda semántica | Multilingual E5 Small, incluido en el ZIP | CPU local, 384 dimensiones |
| Respuestas con citas y extracción | Activar cada función y elegir modelo | Servidor compatible, OpenAI, Anthropic u OpenCode Cloud |
| Análisis de código opcional | Activar la extensión del cliente | Equipo del agente |

La instalación rápida arranca sin Ollama, GPU ni claves de IA. La generación viene desactivada. Si eliges un proveedor externo, recibirá los textos necesarios para las funciones que actives. El agente que conectes también puede enviar a su propio modelo el contexto que recupere.

En la [comparativa con datos sintéticos](packaging/standalone/EMBEDDINGS.md), E5 situó la fuente correcta entre las cinco primeras en **72 de 72 consultas**. En 70 quedó primera. Puedes repetir la prueba con el [script de evaluación](packaging/standalone/compare.py).

## Conecta tu primer agente

1. Crea un proyecto en **Configuración** y emite una clave con los permisos necesarios en **Claves para agentes**.
2. Sigue la [instalación del cliente](docs/install.md) para Claude Code, Codex u OpenCode. Elige el origen del portal y guarda la clave fuera del repositorio.
3. Ejecuta `node .kairos/runtime/0.4.2/bin/kairos.mjs doctor --root . --online` desde el proyecto consumidor y comprueba que aparece tu proyecto antes de [probar el relevo](#prueba-el-relevo).

## Herramientas MCP

El servidor expone 34 herramientas agrupadas por tarea.

| Grupo | Herramientas |
|---|---|
| Consulta | `search`, `context`, `details`, `timeline`, `projects` |
| Memoria | `remember`, `event_status`, `capture_policy`, `important_workflow` |
| Observaciones | `observation_add`, `observation_record_event`, `observation_search`, `observation_context`, `observation_generation_status`, `get_observations`, `get_tool_uses` |
| Documentos | `publish_document`, `revoke_document`, `document_status`, `document_manifest` |
| Trabajo | `work_state_read`, `work_state_write`, `team_work_read`, `team_work_write`, `team_search`, `team_brief` |
| Corpus | `build_corpus`, `rebuild_corpus`, `prime_corpus`, `reprime_corpus`, `list_corpora`, `query_corpus`, `corpus_answer`, `corpus_answer_status` |

Contratos: [`docs/contracts/kairos-mcp.json`](docs/contracts/kairos-mcp.json) y [`docs/contracts/memory-platform.openapi.json`](docs/contracts/memory-platform.openapi.json).

## Explora el proyecto

| Quieres… | Empieza aquí |
|---|---|
| Ver el panel y sus flujos | [Manual con capturas](docs/manual.md) |
| Elegir modelos, puertos y políticas | [Configuración](docs/configuration.md) |
| Administrar personas y equipos | [Identidad y claves](docs/identity.md) |
| Entender cómo viaja un dato | [Arquitectura](docs/architecture.md) |
| Integrar herramientas | [MCP](docs/contracts/kairos-mcp.json) · [OpenAPI](docs/contracts/memory-platform.openapi.json) · [custom-agents](docs/integration.md) |
| Desplegar con infraestructura propia | [Servidor avanzado](docs/server-install.md) · [HestiaCP](docs/server-install-hestia.md) |
| Seguir el desarrollo | [Roadmap](docs/roadmap/README.md) · [CI](https://github.com/daycry/kairos/actions): suite completa del backend contra PostgreSQL aislado (2528 pruebas) |

## ¿Qué decisión te gustaría dejar de explicar?

Prueba el relevo entre dos agentes y [cuéntanos cómo te ha ido](https://github.com/daycry/kairos/issues). Incluye los clientes que usaste, una pregunta de ejemplo y qué fuente esperabas recuperar. Sustituye el contenido privado por datos ficticios.

Si el experimento te ha ahorrado una conversación, comparte el ejemplo con tu equipo o deja una ⭐ en [Kairos](https://github.com/daycry/kairos).

[English](index.md) · **Español**

# Índice de la documentación de Kairos

Última actualización: 2026-12-22.

[**Descargar el Compose**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Kairos 0.5.0 · Linux x86-64 · ZIP de 420 MB](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

**¿Primera instalación?** Sigue la [ruta rápida para Docker o Portainer](server-install.es.md). Si ya tienes un servidor, ve directamente a [conectar tu agente](install.es.md).

## Empieza por tu objetivo

| Quieres… | Documento |
|---|---|
| Entender la herramienta y utilizar el panel | [Manual completo](manual.es.md) |
| Instalar y preparar un servidor nuevo | [Servidor desde cero](server-install.es.md) |
| Instalar el servidor en un VPS con HestiaCP | [VPS con HestiaCP](server-install-hestia.es.md) |
| Consultar variables, modelos, puertos y políticas | [Configuración](configuration.es.md) |
| Conectar Claude Code, Codex u OpenCode | [Instalación de clientes](install.es.md) |
| Dar de alta o baja personas y equipos, rotar claves o recuperar el acceso | [Identidad y claves](identity.es.md) |
| Integrar custom-agents con una única conexión MCP | [Contrato de integración](integration.es.md) |
| Gestionar observaciones y trabajo compartido | [Observaciones y equipo](extended-workflows.es.md) |
| Generar respuestas citadas sobre memorias | [Consultas de corpus](corpus-generated-answers.es.md) |
| Explorar código local de forma explícita | [Análisis local](code-analysis.es.md) |
| Validar un cliente contra los esquemas y las herramientas | [Contratos](contracts/README.es.md) · [OAuth para clientes (borrador)](contracts/kairos-oauth-clients.es.md) |
| Verificar el paquete del cliente y su publicación | [Entrega CLI](release-cli.es.md) |
| Desplegar, comprobar trabajos o recuperar una copia | [Operación](operations.es.md) |
| Conocer componentes, permisos y límites implementados | [Arquitectura](architecture.es.md) |
| Saber por qué E5 Small es el modelo local | [Elección del modelo](../packaging/standalone/EMBEDDINGS.es.md) |
| Localizar fuentes para mantenimiento o agentes | [Índice de conocimiento](RAG-INDEX.es.md) |
| Ver qué cambió en cada versión | [Registro de cambios](../CHANGELOG.es.md) |

El manual explica el panel. La guía del servidor cubre el primer despliegue y la referencia de configuración describe sus parámetros. Instalación de clientes explica la conexión de agentes. Identidad cubre usuarios, permisos y claves. Integración define entrega y conciliación. Operación reúne mantenimiento y recuperación. Arquitectura explica cómo encajan los componentes.

Los README de los componentes entran en el detalle de cada uno: [cliente](../client/README.es.md), [servidor MCP](../mcp/README.es.md) y [paquete de instalación rápida](../packaging/standalone/README.md).

## Estado de esta documentación

Describe la implementación de este repositorio: 34 herramientas MCP de servidor, almacenamiento central, procesamiento asíncrono y el portal. Las herramientas locales de código son una opción independiente del cliente.

| Componente | Versión | Cómo se distribuye |
|---|---|---|
| Servidor, portal y `kairos-mcp` | 0.5.0 | [Release](https://github.com/daycry/kairos/releases/latest): Compose con las imágenes en `ghcr.io/daycry/kairos` y ZIP sin conexión |
| Cliente `@daycry/kairos` | 0.4.2 | Paquete que generas desde un clon. No está en npm |

La rama `main` y las ramas de desarrollo pueden ir por delante de la versión publicada; el [registro de cambios](../CHANGELOG.es.md) dice qué pertenece a cada una. Comprueba la lista real de herramientas de tu servidor: una compilación preparada no cambia un contenedor que ya está en marcha. Un recibo, una prueba unitaria o un estado de salud no acreditan por separado una integración completa con un cliente real.

La [aceptación de los tres clientes](roadmap/2026-11-05-automatic-memory/testing/native-acceptance-closure.md) es del 2026-11-06 y cubre las versiones que indica. Comprueba cada cliente en tu entorno.

No hay una sección de decisiones aprobadas, porque este repositorio no tiene conocimiento aprobado que indexar. Los planes y sus evidencias están en el [roadmap](roadmap/README.md).

## Idiomas

El inglés es el idioma por defecto (`X.md`) y la edición en español está a su lado (`X.es.md`). Estas páginas siguen en un solo idioma:

| Solo en español | Solo en inglés |
|---|---|
| [Manual](manual.es.md) | [Análisis local](code-analysis.es.md) |
| [Configuración](configuration.es.md) | [Entrega CLI](release-cli.es.md) |
| [Identidad](identity.es.md) | [Estudio del parser](cli-parser-research.es.md) |
| [Integración](integration.es.md) | |
| [Operación](operations.es.md) | |
| README del [cliente](../client/README.es.md), del [servidor MCP](../mcp/README.es.md) y del [paquete](../packaging/standalone/README.md) | |

El roadmap conserva el idioma en que se escribió cada plan.

## Retirados

No se ha retirado ningún documento de esta estructura.

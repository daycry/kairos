[English](index.md) · **Español**

# Índice de la documentación de Kairos

Última actualización: 2026-12-29.

[**Descargar el Compose**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Kairos 0.14.1 · Linux x86-64 · ZIP de 420 MB](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Última versión](https://github.com/daycry/kairos/releases/latest)

**¿Primera instalación?** Sigue la [ruta rápida para Docker o Portainer](server-install.es.md). Si ya tienes un servidor, ve directamente a [conectar tu agente](install.es.md).

## Empieza por tu objetivo

| Quieres… | Documento |
|---|---|
| Entender la herramienta y utilizar el panel | [Manual completo](manual.es.md) |
| Instalar y preparar un servidor nuevo | [Servidor desde cero](server-install.es.md) |
| Instalar el servidor en un VPS con HestiaCP | [VPS con HestiaCP](server-install-hestia.es.md) |
| Consultar variables, modelos, puertos y políticas | [Configuración](configuration.es.md) |
| Conectar Claude Code, Codex u OpenCode, o dejar el cliente anterior | [Conectar un cliente](install.es.md) |
| Dar de alta o baja personas y equipos, rotar claves o recuperar el acceso | [Identidad y claves](identity.es.md) |
| Integrar custom-agents con una única conexión MCP | [Contrato de integración](integration.es.md) |
| Gestionar observaciones y trabajo compartido | [Observaciones y equipo](extended-workflows.es.md) |
| Generar respuestas citadas sobre memorias | [Consultas de corpus](corpus-generated-answers.es.md) |
| Validar un cliente contra los esquemas y las herramientas | [Contratos](contracts/README.es.md) · [OAuth para clientes](contracts/kairos-oauth-clients.es.md) |
| Encontrar cualquier tarea de quien lleva el servidor | [Operación](operations.es.md) |
| Actualizar, o volver a la versión anterior | [Actualizar Kairos y volver atrás](operations-upgrade.es.md) |
| Hacer una copia, o ponerla en uso | [Copias de seguridad](operations-backup.es.md) |
| Vigilar Kairos y recibir avisos | [Supervisión](operations-monitoring.es.md) |
| Ajustar límites, rendimiento y datos antiguos | [Ajustes](operations-tuning.es.md) |
| Gestionar claves, sesiones y la auditoría | [Claves y acceso](operations-access.es.md) |
| Borrar un texto de verdad | [Borrar un texto](operations-erase.es.md) |
| Resolver un problema | [Problemas](operations-troubleshooting.es.md) |
| Conocer componentes, permisos y límites implementados | [Arquitectura](architecture.es.md) |
| Saber por qué E5 Small es el modelo local | [Elección del modelo](../packaging/standalone/EMBEDDINGS.es.md) |
| Localizar fuentes para mantenimiento o agentes | [Índice de conocimiento](RAG-INDEX.es.md) |
| Ver qué cambió en cada versión | [Registro de cambios](../CHANGELOG.es.md) |

El manual explica el panel. La guía del servidor cubre el primer despliegue y la referencia de configuración describe sus parámetros. Conectar un cliente explica la conexión de agentes. Identidad cubre usuarios, permisos y claves. Integración define entrega y conciliación. Operación reúne mantenimiento y recuperación. Arquitectura explica cómo encajan los componentes.

Los README de los componentes entran en el detalle de cada uno: [servidor MCP](../mcp/README.es.md) y [paquete de instalación rápida](../packaging/standalone/README.es.md).

## Estado de esta documentación

Describe la implementación de este repositorio: 34 herramientas MCP de servidor, almacenamiento central, procesamiento asíncrono y el portal.

| Componente | Versión | Cómo se distribuye |
|---|---|---|
| Servidor, portal y `kairos-mcp` | 0.14.1 | [Release](https://github.com/daycry/kairos/releases/latest): Compose con las imágenes en `ghcr.io/daycry/kairos` y ZIP sin conexión |
| Plugin `kairos-mem` | La suya | [Su propio repositorio](https://github.com/daycry/kairos-mem) |

La rama `main` y las ramas de desarrollo pueden ir por delante de la versión publicada; el [registro de cambios](../CHANGELOG.es.md) dice qué pertenece a cada una. Comprueba la lista real de herramientas de tu servidor: una compilación preparada no cambia un contenedor que ya está en marcha. Un recibo, una prueba unitaria o un estado de salud no acreditan por separado una integración completa con un cliente real.

`kairos-mem` se prueba en su repositorio, también dentro de los clientes reales. Comprueba cada cliente en tu entorno.

No hay una sección de decisiones aprobadas, porque este repositorio no tiene conocimiento aprobado que indexar. Los planes y sus evidencias están en el [roadmap](roadmap/README.md).

## Idiomas

El inglés es el idioma por defecto (`X.md`) y la edición en español está a su lado (`X.es.md`). Todas las páginas tienen las dos.

El roadmap conserva el idioma en que se escribió cada plan.

## Retirados

- **2026-12-24, con el cliente anterior `@daycry/kairos`:** la guía de su paquete, *Análisis local de código*, *Entrega CLI* y *Decisión del parser local*. La versión 0.8.0 los conserva: [guía del paquete](https://github.com/daycry/kairos/blob/v0.8.0/client/README.es.md), [análisis local de código](https://github.com/daycry/kairos/blob/v0.8.0/docs/code-analysis.es.md), [entrega CLI](https://github.com/daycry/kairos/blob/v0.8.0/docs/release-cli.es.md) y [decisión del parser](https://github.com/daycry/kairos/blob/v0.8.0/docs/cli-parser-research.es.md). [Por qué, y qué usar ahora](../client/README.es.md).

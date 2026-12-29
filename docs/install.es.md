[English](install.md) · **Español**

# Conectar un cliente mediante MCP

Si usas el [paquete Docker o Portainer](server-install.es.md), completa antes el alta. El código temporal del asistente no es una clave: caduca al terminar la instalación.

| Quieres | Haz esto |
|---|---|
| Un agente que lea y guarde memorias en Kairos | [Iniciar sesión, sin clave](#conectar-iniciando-sesión-sin-clave) |
| Una memoria que guarde sola cada sesión | [Instalar `kairos-mem`](#memoria-automática-con-kairos-mem) |
| La CI, o un programa que no sabe iniciar sesión | [Conectar con una clave](#conectar-con-una-clave) |
| Dejar el cliente anterior, `@daycry/kairos` | [Pasar a `kairos-mem`](#dejar-el-cliente-anterior) |

En el portal, **Proyecto → Conectar agente** te da las órdenes con la dirección de tu servidor, listas para copiar.

## Conectar iniciando sesión, sin clave

Claude Code, Codex y OpenCode pueden entrar en Kairos desde la 0.7.0 con tu cuenta. Necesitas la dirección de tu Kairos seguida de `/mcp` y acceso a un proyecto.

| Cliente | Órdenes |
|---|---|
| Claude Code | `claude mcp add --transport http kairos https://kairos.example.com/mcp` y después `claude mcp login kairos` |
| Codex | `codex mcp add kairos --url https://kairos.example.com/mcp` y después `codex mcp login kairos` |
| OpenCode | Añade el servidor a `opencode.json` y después `opencode mcp auth kairos` |

En OpenCode, la entrada es:

```json
{"mcp": {"kairos": {"type": "remote", "url": "https://kairos.example.com/mcp"}}}
```

1. El navegador abre Kairos. Si no tienes sesión, entra con Google.
2. Comprueba qué aplicación lo pide. Elige los proyectos, leer o escribir, y 90, 180 o 365 días. Pulsa **Permitir acceso**.
3. Vuelve al cliente. `claude mcp list`, `codex mcp list` u `opencode mcp list` muestra la conexión.

**Cuando se acaba el tiempo**, o si revocas el acceso, el cliente recibe un 401: vuelve a iniciar sesión. OpenCode pregunta antes si quieres hacerlo: responde **Yes**. Para revocarlo, abre **Mi cuenta**. Cerrar la sesión en Codex u OpenCode solo olvida el token en ese equipo: revócalo también en el portal.

**Otros casos:**

- Para que el agente vea solo las ocho herramientas habituales, usa la [lista corta](integration.es.md#lista-corta-de-herramientas-para-agentes).
- Para la CI, o un programa que no sabe iniciar sesión, [conéctalo con una clave](#conectar-con-una-clave).
- Qué aplicaciones pueden registrarse, y Cursor: [aplicaciones OAuth](configuration.es.md#aplicaciones-oauth).

## Memoria automática con kairos-mem

[`kairos-mem`](https://github.com/daycry/kairos-mem) es el plugin recomendado para Claude Code, Codex, OpenCode 2 y Cursor. Guarda en tu equipo las decisiones y los pendientes de cada sesión y se los da al agente en la siguiente. No necesita cuenta. Desde Kairos 0.7.0 también puede sincronizar esa memoria con tu servidor.

**Con OpenCode 1, quédate en `kairos-mem` 1.13.1**, que sigue funcionando con este servidor: las siguientes necesitan OpenCode 2.

1. [Instálalo](https://github.com/daycry/kairos-mem/blob/main/README.es.md) en Claude Code o Codex. Necesitas Node.js 20.12 o posterior, y git. **En Codex, escribe `/hooks` y aprueba los de kairos-mem**: hasta entonces no guarda nada. En OpenCode 2 y Cursor, empieza por el paso 2.
2. Instala también su orden. Los plugins de Claude Code y Codex no la ponen en tu terminal:

   ```sh
   npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v1.14.1/daycry-kairos-mem-1.14.1.tgz
   ```

   Sin ella, pide a tu agente que conecte el proyecto con Kairos: el plugin tiene una skill que dice cómo ejecutar cada paso.
3. En tu repositorio, enlaza el proyecto de Kairos:

   ```sh
   kairos-mem setup --url https://kairos.example.com --project mi-proyecto --yes
   ```

   En OpenCode 2 y Cursor, actívalo en la misma carpeta y reinicia el programa:

   ```sh
   kairos-mem setup --client opencode --yes
   ```

   Para Cursor, escribe `cursor` en lugar de `opencode`.
4. Inicia sesión con `kairos-mem login`. Si ese equipo no tiene navegador, usa `kairos-mem login --device`: da un código que escribes desde otro. En el navegador, marca **todos** los proyectos que uses con este Kairos: cada inicio de sesión sustituye al anterior.
5. Compruébalo con `kairos-mem doctor --online`. Si dice que la captura del proyecto está desactivada, quien administra el proyecto la activa en **Proyecto → Captura**.

El plugin no registra las herramientas de Kairos en tu agente. Si también las quieres, [conecta el agente](#conectar-iniciando-sesión-sin-clave).

La dirección es la del portal, sin `/app/`, `/v1` ni `/mcp/`. Lo demás está en sus propias guías: [sincronizar con Kairos](https://github.com/daycry/kairos-mem/blob/main/docs/sync.es.md) y [resolver problemas](https://github.com/daycry/kairos-mem/blob/main/docs/troubleshooting.es.md).

## Conectar con una clave

Para la CI y para los programas que no saben iniciar sesión. El programa tiene que admitir MCP por HTTP.

1. En **Proyecto → Claves**, crea un token para el proyecto con los permisos que necesite el programa.
2. Guarda su valor en un fichero privado fuera del repositorio, que solo pueda leer el usuario del programa. No lo pegues en una línea de comandos.
3. Registra la dirección de tu Kairos seguida de `/mcp/`, con la cabecera `Authorization: Bearer` y el token. [Ejemplos para Claude Code, Codex y OpenCode](integration.es.md#lista-corta-de-herramientas-para-agentes).
4. Comprueba que el programa muestra las herramientas de Kairos y pídele las memorias del proyecto.

Usa HTTPS con un servidor remoto. Un token acaba a los 90, 180 o 365 días: [cámbialo](operations-access.es.md#rotar-una-clave) antes. En la CI, `kairos-mem` toma el token de una variable: [pasos](https://github.com/daycry/kairos-mem/blob/main/docs/sync.es.md#en-ci).

## Dejar el cliente anterior

El cliente `@daycry/kairos` (la orden `kairos install`) ya no está en este repositorio. Lo sustituye `kairos-mem`. Una instalación que ya tengas sigue funcionando con su clave `mp_`, pero no recibe más correcciones.

- Para cambiar, sigue [actualizar desde 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.es.md). Envía antes lo que el cliente anterior tenga en su cola, también lo que falló: [cómo hacerlo](../client/README.es.md#pasar-a-kairos-mem).
- Con Codex, quita el cliente anterior de todos tus proyectos antes de registrar la dirección de Kairos. Si alguno lo tiene todavía, Codex no arranca en él (`url is not supported for stdio`).
- Qué no tiene sustituto, y dónde están el código y las guías del cliente anterior: [el cliente se ha trasladado](../client/README.es.md).
- No uses los dos en el mismo proyecto: el agente tendría las herramientas dos veces y capturarían los dos.

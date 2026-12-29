[English](README.md) · **Español**

# El cliente se ha trasladado a kairos-mem

El cliente `@daycry/kairos`, con su orden `kairos`, estaba en esta carpeta. Está retirado: su última versión es la 0.4.2. Lo sustituye [`kairos-mem`](https://github.com/daycry/kairos-mem), que tiene su propio repositorio y sus versiones.

## Si todavía lo usas

Hoy no deja de funcionar nada. El servidor lo acepta como antes, con su clave `mp_`. No recibe más correcciones, así que cambia cuando puedas.

## Pasar a kairos-mem

Necesitas Node.js 20.12 o posterior. Para sincronizar con el servidor necesitas Kairos 0.7.0 o posterior. Los pasos completos están en [actualizar desde 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.es.md). En resumen:

1. **Envía lo que espera.** Después del paso siguiente ya no podrás enviarlo. En cada proyecto, con tu versión en la ruta:

   ```sh
   node .kairos/runtime/0.4.2/bin/kairos.mjs sync --root .
   node .kairos/runtime/0.4.2/bin/kairos.mjs status --root .
   ```

   Repítelos hasta que `admission_pending`, `pending`, `unknown` y `failed`, dentro de `phases`, estén a 0, y también el `admission_pending` de fuera de `phases`. Esas capturas solo están en la memoria de un proceso: si apagas antes el equipo, se pierden. [Si no llegan a 0](#si-algo-no-sale).
2. **Desconecta el cliente anterior.** Guarda una copia de los ficheros de tu agente y quita de ellos su entrada `kairos` y sus hooks. No borres aún la clave ni `.kairos/runtime/`: con ellos puedes volver atrás. **Haz los pasos 1 y 2 en todos tus proyectos antes de seguir.** El plugin del paso 3 funciona en todos, así que en uno que conserve el cliente anterior cada sesión llegaría dos veces a Kairos. Además, con la entrada nueva del paso 6 en `~/.codex/config.toml` y la anterior todavía en un proyecto, Codex no arranca en él (`url is not supported for stdio`). Para volver atrás después del paso 6, quita también la entrada nueva.
3. **Instala `kairos-mem`** en [tu agente](https://github.com/daycry/kairos-mem/blob/main/README.es.md). Los plugins de Claude Code y Codex no ponen su orden en tu terminal, y los pasos siguientes la usan. Instálala también. **Con OpenCode 1, usa la 1.13.1** (cambia la versión en las dos partes de la dirección): las siguientes necesitan OpenCode 2.

   ```sh
   npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v1.14.1/daycry-kairos-mem-1.14.1.tgz
   ```

4. **Enlaza el proyecto:** `kairos-mem setup --url https://kairos.example.com --project mi-proyecto --yes`.
5. **Inicia sesión:** `kairos-mem login`. No necesita clave. En el navegador, marca **todos** los proyectos que uses con este Kairos: cada inicio de sesión sustituye al anterior. Las capturas de un proyecto que no marques esperan en tu equipo.
6. **Registra las herramientas de Kairos en tu agente.** El paso 2 quitó la entrada `kairos` anterior, y el plugin no añade la nueva. [Las órdenes de cada agente](../docs/install.es.md#conectar-iniciando-sesión-sin-clave).
7. **Compruébalo** con `kairos-mem doctor --online`. Para las herramientas, pide a tu agente que liste los proyectos de Kairos.
8. **Limpia**, cuando todo funcione:
   - En cada proyecto, borra `.kairos/runtime/`, `.kairos/installation.json`, `.kairos/backups/` y `.kairos/.gitignore`. **No borres la carpeta `.kairos/` entera:** `.kairos/project.json` ya es de `kairos-mem`.
   - Cuando ningún proyecto use el cliente anterior con esa clave, borra su fichero y revócala en **Proyecto → Claves**. Sin la clave, un proyecto que aún no hayas cambiado no puede enviar lo que espera.
   - Cuando ningún proyecto use el cliente anterior, borra su cola. Puede guardar texto que capturó. Está en `%LOCALAPPDATA%\Kairos\memory` en Windows y en `~/.local/state/Kairos/memory` en los demás sistemas, o en la carpeta que diste a `--state-dir`. No borres la carpeta `kairos-mem`, al lado de `Kairos`: es la memoria nueva.

### Si algo no sale

- **`failed` no está a 0.** Esas capturas agotaron sus intentos, y `sync` no las vuelve a enviar. `status` las enseña en `attention`, 20 como máximo. Con cada `event_id`, reinténtalo y repite `sync` y `status`:

  ```sh
  node .kairos/runtime/0.4.2/bin/kairos.mjs queue-retry --event-id <event_id> --root . --yes
  ```

  Si una no te hace falta, o vuelve a `failed`, descártala con `queue-retire` y las mismas opciones. Una con `capture_processing_failed` ya está en Kairos: no pierdes nada. Las demás no llegarán.
- **`automation_not_enabled`.** La captura automática está desactivada en ese proyecto. Si siempre lo estuvo, no hay nada que enviar: pasa al paso siguiente. Si la desactivaste con capturas pendientes, siguen en la cola: vuelve a activarla y repite el paso 1.
- **`dispatcher_start_timeout` o `dispatcher_not_running`.** El proceso que envía tardó demasiado en arrancar, o no está en marcha. Ejecuta `sync` otra vez.

## Qué no tiene sustituto

- **Las herramientas locales de código** (`--code-analysis on`). `kairos-mem` no lee el código de tu proyecto. Tu agente tiene su propia búsqueda.
- **El puente stdio.** Los agentes conectan ahora con Kairos por HTTP, [iniciando sesión o con una clave](../docs/install.es.md). Un programa que solo hable stdio no puede conectar directamente.

## Dónde está el código

Sigue en el historial de este repositorio. El último commit publicado que lo tiene es `af6db51e7ffcecdf33ab5efb0d92e1116afbf871`, la versión 0.8.0:

- [el código](https://github.com/daycry/kairos/tree/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client);
- [su guía](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client/README.es.md) y [la guía de instalación de entonces](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/docs/install.es.md).

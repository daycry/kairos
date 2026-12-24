[English](README.md) · **Español**

# El cliente se ha trasladado a kairos-mem

El cliente `@daycry/kairos`, con su orden `kairos`, estaba en esta carpeta. Está retirado: su última versión es la 0.4.2. Lo sustituye [`kairos-mem`](https://github.com/daycry/kairos-mem), que tiene su propio repositorio y sus versiones.

## Si todavía lo usas

Hoy no deja de funcionar nada. El servidor lo acepta como antes, con su clave `mp_`. No recibe más correcciones, así que cambia cuando puedas.

## Pasar a kairos-mem

Necesitas Node.js 20.12 o posterior. Para sincronizar con el servidor necesitas Kairos 0.7.0 o posterior. Los pasos completos están en [actualizar desde 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.es.md). En resumen:

1. **Envía lo que espera.** En cada proyecto, ejecuta `node .kairos/runtime/0.4.2/bin/kairos.mjs sync --root .`, con tu versión en la ruta. Repítelo con `status` hasta que no quede nada pendiente. Después del paso siguiente ya no podrás enviarlo.
2. **Desconecta el cliente anterior.** Quita su entrada `kairos` y sus hooks de los ficheros de tu agente. No borres aún la clave ni `.kairos/runtime/`: con ellos puedes volver atrás.
3. **Instala `kairos-mem`** en [tu agente](https://github.com/daycry/kairos-mem/blob/main/README.es.md).
4. **Enlaza el proyecto:** `kairos-mem setup --url https://kairos.example.com --project mi-proyecto --yes`.
5. **Inicia sesión:** `kairos-mem login`. No necesita clave.
6. **Compruébalo:** `kairos-mem doctor --online`.
7. **Limpia.** Cuando funcione, borra lo que quede del cliente anterior y revoca su clave en **Proyecto → Claves**.

## Qué no tiene sustituto

- **Las herramientas locales de código** (`--code-analysis on`). `kairos-mem` no lee el código de tu proyecto. Tu agente tiene su propia búsqueda.
- **El puente stdio.** Los agentes conectan ahora con Kairos por HTTP, [iniciando sesión o con una clave](../docs/install.es.md). Un programa que solo hable stdio no puede conectar directamente.

## Dónde está el código

Sigue en el historial de este repositorio. El último commit publicado que lo tiene es `af6db51e7ffcecdf33ab5efb0d92e1116afbf871`, la versión 0.8.0:

- [el código](https://github.com/daycry/kairos/tree/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client);
- [su guía](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client/README.es.md) y [la guía de instalación de entonces](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/docs/install.es.md).

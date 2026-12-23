[English](release-cli.md) · **Español**

# Preparar la entrega de la CLI y verificar su publicación

Para quien mantiene el proyecto. Esta página explica cómo generar y comprobar el paquete npm del [cliente](../client/README.es.md), y cómo verificar una publicación. El [servidor](server-install.es.md) tiene su propio paquete: generar o publicar uno no hace nada con el otro.

**Estado.** La versión actual es la 0.4.2. **No está publicada en npm** y por ahora no se prevé publicarla. Superó `release:check` el 2026-12-15 con Node 22 en Windows. Los README cambiaron después de esa fecha: repite la comprobación antes de entregar un paquete.

## Preparar sin publicar

Desde `client`:

```powershell
New-Item -ItemType Directory -Force ./artifacts | Out-Null
npm test
node tests/npx-smoke.mjs
npm pack --ignore-scripts --offline --pack-destination ./artifacts
node tests/artifact-report.mjs ./artifacts/daycry-kairos-0.4.2.tgz
npm run release:check
```

- **`npm run release:check`** lo hace todo de una vez: ejecuta todas las pruebas, instala el paquete con npx, sin red y con una caché vacía, en un proyecto inventado, y compara el contenido del paquete con el código. npm también lo ejecuta antes de cualquier publicación (`prepublishOnly`). No publica, no cambia tus clientes, no crea claves ni llama a un proveedor.
- **`artifact-report.mjs`** solo comprueba un paquete: la lista exacta de archivos, sus bytes y que no haya enlaces, duplicados ni rutas inseguras. Muestra el SHA-256 y la integridad SHA-512. No ejecuta pruebas ni consulta el registro, y su informe lo dice.
- Si tu entorno no deja que Node arranque subprocesos, la comprobación ha fallado, no se ha superado. Ejecútala en otro sitio.
- `client/Dockerfile.test` ejecuta las pruebas en Linux con una versión fija de Node.

No cambies un paquete ya entregado. Si cambia un byte, usa una versión nueva.

## Confirmar aparte la cuenta y el ámbito

Antes de publicar, una persona autorizada debe comprobar quién es y si puede publicar bajo `@daycry`:

```powershell
npm whoami --registry=https://registry.npmjs.org/
npm owner ls @daycry/kairos --registry=https://registry.npmjs.org/
```

La segunda orden solo funciona cuando el paquete existe. Si es nuevo, comprueba en npm que perteneces a la organización y que tienes derecho a publicar. Un nombre libre o una sesión abierta no demuestran que el ámbito sea tuyo.

npm pide un segundo factor para publicar. Con una passkey o una llave de seguridad no hay código para `--otp`: ejecuta `npm publish` en una terminal interactiva, para que npm pueda abrir el navegador. Sin ella recibes `EOTP`.

No pegues tokens, el contenido de `.npmrc` ni códigos de un solo uso en un informe. Publica exactamente el paquete revisado, con acceso público, y nunca sobre una versión existente.

## Verificar la distribución pública

Después de publicar, compara el paquete del registro con el revisado:

```powershell
node tests/registry-check.mjs 0.4.2 ./artifacts/daycry-kairos-0.4.2.tgz
```

No lee la configuración ni los tokens de npm, y solo consulta el registro oficial por HTTPS. Comprueba el nombre, la versión, la integridad SHA-512 y, si le das un paquete local, que los dos sean idénticos.

| Código de salida | Significado |
|---|---|
| 0 | Publicado, y coincide |
| 1 | La comprobación falló o no fue posible |
| 2 | Esa versión no está en el registro. No significa que el nombre esté libre ni que sea tuyo |

Después instala la versión **exacta**, nunca `latest`, con una caché de npm nueva, un proyecto y una clave inventados, y con la captura, el contexto y el análisis de código apagados. Comprueba la versión, la vista previa, el runtime estable, la configuración de los tres clientes, que una segunda instalación no cambie nada y `doctor`. Solo entonces cambia las instrucciones locales por la orden pública de `npx`.

[English](operations.md) · **Español**

# Operar Kairos

Esta es la entrada de la guía de operaciones: qué mirar, qué hacer y dónde está cada procedimiento. Para instalar un servidor nuevo, ve a [instalar el servidor](server-install.es.md).

## Quiero…

| Quiero… | Página |
|---|---|
| Actualizar Kairos | [Actualizar y volver atrás](operations-upgrade.es.md#actualizar) |
| Volver a la versión anterior | [`--rollback`](operations-upgrade.es.md#volver-a-la-versión-anterior---rollback) |
| Saber qué bloquea una migración | [Migraciones](operations-upgrade.es.md#qué-bloquea-cada-migración) |
| Probar un cambio sin tocar mi instalación | [Ensayar un despliegue](operations-upgrade.es.md#ensayar-un-despliegue) |
| Dejar de usar el MCP interno | [Retirar el MCP interno](operations-upgrade.es.md#retirar-el-mcp-interno) |
| Hacer una copia | [Copia manual](operations-backup.es.md#hacer-una-copia-ahora) o [copia diaria externa](operations-backup.es.md#copia-externa-programada) |
| Recuperar una copia | [Con una sola orden](operations-backup.es.md#restaurar-y-poner-en-servicio-con-una-orden), o [a mano](operations-backup.es.md#restaurar-desde-la-copia-externa) |
| Saber si Kairos está bien y recibir avisos | [Supervisión y alertas](operations-monitoring.es.md#qué-vigilar) |
| Comprobar que de verdad recuerda | [Sonda de ida y vuelta](operations-monitoring.es.md#sonda-de-ida-y-vuelta-y-cola) |
| Crear, rotar o cortar claves | [Claves y acceso](operations-access.es.md) |
| Subir el límite de una clave | [Límites propios](operations-access.es.md#dar-límites-propios-a-una-clave) |
| Mejorar el rendimiento o borrar datos antiguos | [Límites, rendimiento y ajuste](operations-tuning.es.md) |
| Conectar con mi Ollama | [Conectar con Ollama](operations-tuning.es.md#conectar-con-ollama) |
| Medir la calidad de la búsqueda | [`retrieval-eval`](operations-tuning.es.md#medir-la-calidad-de-recuperación-retrieval-eval) |
| Entender un error o un aviso | [Resolver problemas](operations-troubleshooting.es.md) |
| Borrar un secreto o un dato personal que se guardó por error | [Borrar un texto de verdad](operations-erase.es.md) |
| Saber qué texto se guarda y qué se oculta | [Redacción](operations-troubleshooting.es.md#redacción-en-rutas-de-escritura) |
| Cambiar el modelo que genera texto | Paquete rápido: [cambiarla después del alta](../packaging/standalone/README.es.md#cambiarla-después-del-alta). Avanzado: [servidor sin modelo de lenguaje](configuration.es.md#servidor-sin-modelo-de-lenguaje) |
| Configurar Google, la dirección pública o la salida hacia Google | [Configuración de Google](configuration.es.md#configuración-de-google-en-memory-api) y [salida](operations-access.es.md#salida-hacia-google) |
| Poner Cloudflare delante | [Regla que necesitan los agentes](server-install.es.md#cloudflare-delante-del-servidor) |
| Conocer todas las variables | [Configuración](configuration.es.md) |

## Qué instalación tienes

| | Paquete rápido | Despliegue avanzado |
|---|---|---|
| Qué es | `kairos-compose.yaml` o el ZIP, con Docker o Portainer | El repositorio y `scripts/deploy-memory.py` |
| Proyecto de Compose | `kairos` | `knowledge-graphs` |
| Embeddings | Incluidos | Tu servidor Ollama |
| Puertos en `127.0.0.1` | 5173 | 5173 (web) y 8790 (API) |
| Copias | [Copia de los volúmenes](operations-backup.es.md#copiar-el-paquete-rápido) | Órdenes y copia programada |
| Consola `memory-admin` | Sus órdenes de cuentas y claves, [dentro de `memory-api`](operations-access.es.md#órdenes-de-consola) | Sí |

No mezcles los dos: cada instalación tiene sus propios volúmenes. Salvo que se diga lo contrario, esta guía describe el despliegue avanzado, y sus órdenes se ejecutan desde la raíz del repositorio con el `.env` preparado.

## Operar el paquete rápido

> **Mira antes el nombre de tu proyecto** con `docker compose ls`. Si no es `kairos`, como después de una [restauración](operations-backup.es.md#recuperar-el-paquete-rápido), escribe el tuyo detrás de cada `-p`, y dáselo a `kairos-backup` con `--project` (`-Project` en Windows). Con el nombre equivocado, las órdenes actúan sobre otra instalación.

Si solo descargaste el Compose, añade `-f kairos-compose.yaml` después de `docker compose -p kairos`.

```sh
docker compose -p kairos ps -a
docker compose -p kairos logs --tail 100 memory-api
docker compose -p kairos stop
docker compose -p kairos start
```

`prepare`, `memory-migrate` y, tras el alta, `seal` aparecen terminados con código 0: es lo normal. Los demás deben estar en marcha.

| Síntoma | Qué hacer |
|---|---|
| El asistente rechaza el código | Lee el del contenedor actual de `memory-api`: cambia cada vez que reinicia antes de terminar el alta |
| El portal rechaza el origen | Revisa la dirección pública del alta y que tu proxy conserve `Host`, puerto y origen |
| El alta se corta al guardar | Comprueba el espacio libre, reinicia la API y abre otra vez el portal |
| Tras reiniciar vuelve a aparecer el asistente | **No completes el alta.** Comprueba el nombre del proyecto y que están conectados los volúmenes originales |
| `prepare` dice que falta `installed.json` | No crees volúmenes nuevos. Restaura el [conjunto original](operations-backup.es.md#copiar-el-paquete-rápido) |

Sus volúmenes contienen claves y contraseñas. Consérvalos juntos y protege las copias.

### Cambiar la generación de texto

Un administrador pide el cambio en **Diagnóstico → Salud**. Aplícalo en el servidor:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure
```

Muestra el cambio, pide que lo confirmes y, si hace falta, pide la clave. Después la API y el trabajador se reinician solos; la API deja de responder entre 30 y 65 segundos, medidos con el equipo cargado. [Todos los pasos](../packaging/standalone/README.es.md#cambiarla-después-del-alta).

Desde la consola puedes ver qué está en uso, dejar un cambio o retirarlo. Ninguna opción acepta una clave:

```sh
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-status
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-request --provider openai --model id-del-modelo --extraction
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-cancel
```

| Síntoma | Qué hacer |
|---|---|
| El panel sigue diciendo **Pendiente** | Nadie ha ejecutado `reconfigure`, o se cortó antes de acabar. Ejecútalo otra vez: suele decir si el intento anterior se terminó o se descartó. Si no dice nada, mira [qué hacer](../packaging/standalone/README.es.md#cambiarla-después-del-alta) |
| El cambio está aplicado pero sigue en uso el modelo anterior | Reinicia `memory-api` y `memory-worker` con `docker compose -p kairos restart memory-api memory-worker` |
| `reconfigure` dice que la configuración no está sellada | Ejecuta `docker compose -p kairos up -d`, espera a que termine `seal` y repite |

La auditoría guarda quién pidió cada cambio y cuándo se aplicó (`generation.requested`, `generation.cancelled` y `generation.applied`), sin la clave. En el despliegue avanzado el panel es de solo lectura: [cámbialo en `.env`](configuration.es.md#servidor-sin-modelo-de-lenguaje).

## Servicios del despliegue avanzado

| Servicio | Qué hace |
|---|---|
| `memory-postgres` | Guarda los datos. No publica ningún puerto |
| `memory-api` | API del servidor, en `127.0.0.1:8790` |
| `memory-worker` | Indexa lo que se guarda |
| `memory-mcp` | Atiende a los agentes en `/mcp/` |
| `memory-web` | Portal y entrada única, en `127.0.0.1:5173` |
| `memory-egress` | Única salida a Internet: Google, los hosts de `MEMORY_OAUTH_CIMD_HOSTS` y el webhook de los avisos |
| `ollama` | Proxy hacia tu servidor Ollama |
| `memory-migrate`, `memory-bootstrap`, `memory-files` | Preparan esquema, primer usuario y carpeta de copias, y terminan |
| `memory-admin` | Consola del operador. Se ejecuta por órdenes |
| `memory-backup`, `memory-probe`, `memory-alerts` | Opcionales: copia externa, sonda y avisos |

Los puertos solo escuchan en el propio equipo. Para entrar desde fuera pon un proxy HTTPS delante de `5173`, define `MEMORY_PUBLIC_URL`, `MEMORY_ALLOWED_ORIGINS` y `MEMORY_COOKIE_SECURE=1` y registra la nueva dirección de retorno en tu cliente de Google ([servidor remoto](server-install.es.md#instalar-en-un-servidor-remoto)). No publiques `8790`.

## Revisión habitual

**Cada día**, o mejor con alertas:

- `docker compose ps`: nada en `unhealthy` ni reiniciándose.
- La última copia externa salió bien.
- La sonda da `probe_ok` y la cola no crece.

**Cada mes:**

- Espacio libre en el disco.
- Claves y sesiones que nadie usa, y personas que ya no están.
- [`prune-tables --dry-run`](operations-tuning.es.md#borrar-datos-antiguos-prune-tables).
- Una copia antigua, verificada en el destino.

**Cada trimestre**, y al cambiar de destino o de clave: [restaura una copia](operations-backup.es.md#restaurar-desde-la-copia-externa) de verdad.

## Comprobar una instalación

Después de instalar, actualizar o volver atrás:

1. `docker compose ps`: todos los servicios sanos.
2. Entra al portal con Google y mira que están tus proyectos.
3. Busca algo que sabes que existe y abre su detalle.
4. En un proyecto de prueba con captura activa, guarda una memoria. Espera a que **Diagnóstico → Operaciones** la muestre como «Verificado» y búscala con otras palabras.
5. Desde un equipo con un agente, ejecuta `kairos-mem doctor --online`. Sin el plugin, pide al agente que busque en Kairos.
6. Revisa en **Diagnóstico → Operaciones** si hay trabajos fallidos.

`admin probe` hace automáticamente el [recorrido del paso 4](operations-monitoring.es.md#sonda-de-ida-y-vuelta-y-cola). Que `/health/ready` responda no basta: no comprueba el trabajador ni el modelo.

## Lo que nunca debes hacer

- **`docker compose down -v`** o borrar volúmenes de tu instalación. Pierdes todos los datos.
- Cambiar el nombre del proyecto o de los volúmenes: arrancaría una base vacía.
- Restaurar una copia sobre la base en uso.
- Guardar las copias solo en el mismo servidor, o su clave privada en él.
- Usar `--fresh` en una instalación que ya tiene datos.
- Subir al repositorio `.env`, `.private/`, claves o `rclone.conf`.
- Borrar la cola de un cliente porque «está atascada»: son capturas que aún no están en el servidor.

## Qué incluir en una incidencia

- Fecha, hora y zona horaria.
- Versión del servidor y del cliente, y si usas el paquete rápido o el avanzado.
- Servicio, código de error y `request_id` (cabecera `X-Request-ID`).
- Identificador del trabajo, evento o documento, y su versión.
- Qué hiciste justo antes: una actualización, una copia, un cambio de configuración.

Quita claves, cookies, correos, direcciones y contenido privado antes de compartir registros. Si crees que es un fallo de seguridad, no publiques los detalles: contacta en privado con quien mantiene el proyecto.

# Identidad, equipos y claves de Kairos

En una instalación rápida, el código temporal de `memory-api` sirve para crear la contraseña inicial de `admin`. Para cada agente emite después una clave de Kairos. La clave de un proveedor de IA, si lo activas, se configura por separado en el asistente y solo la usa el servidor.

Crea **un usuario por persona, una clave por máquina y otra por integración**. Limita cada clave a los proyectos y permisos que necesita. Registra el titular, el destino, el identificador de clave y la fecha de renovación. Guarda el valor secreto solo en el almacén privado del destino.

| Uso | Permisos en el proyecto |
|---|---|
| Consultar información | `read` |
| Consultar y guardar notas desde una máquina | `read`, `write` |
| Consultar y publicar documentos validados desde custom-agents | `read`, `publish`, `validate` |

La política de captura puede restringir aún más la escritura automática. `admin` permite administrar el proyecto y delegar permisos. La administración general de la instancia requiere una sesión de administrador general. Una clave permanece vinculada al usuario que la emitió, incluso si la rota otra persona. El servidor aplica la intersección entre permisos del titular y de la clave. Registra explícitamente en la cuenta los permisos que usarán sus claves.

En este ejemplo **Lucía administra el proyecto** `p1` y se responsabiliza también de la integración. Al darle de baja se detendrán ambas conexiones. Si la integración debe sobrevivir a su salida, su nuevo responsable debe emitir una clave propia y verificar la conexión antes de la baja. Para un usuario que solo consulta, marca únicamente `read`. Reserva la emisión de claves a los responsables autorizados del proyecto.

## Miembros de un proyecto

Solo los administradores del proyecto pueden listar sus miembros. El nombre de usuario puede ser un correo si la persona fue invitada con esa dirección. Cualquier usuario con sesión iniciada puede buscar a otra persona por su nombre o correo exacto y ver su nombre de usuario.

Al cambiar el nivel de acceso de un miembro con `PUT`, se conserva el permiso `admin` si ya lo tenía. Comprueba el campo `admin` en la respuesta o en el listado. Para retirar todos sus permisos sobre el proyecto, incluido `admin`, usa `DELETE` sobre ese miembro.

## Preparación

Elige una vía. En el portal abre **Configuración**. En la API usa una consola privada de Python 3 con `httpx` instalado y conserva las variables entre bloques. Parte del [primer acceso](server-install.md) y un proyecto existente. El ejemplo usa `p1` con captura de resúmenes para que la máquina pueda guardar una nota. En un proyecto nuevo la captura está desactivada. Revisa su política antes de habilitarla. Sustituye el origen local por el origen HTTPS admitido por tu instalación si es remota. Indica un directorio ya creado, fuera del repositorio y accesible solo por tu cuenta. En Windows comprueba sus permisos de acceso antes de continuar.

```python
import os
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from httpx import Client

origen = "http://127.0.0.1:5173"
directorio = Path(input("Directorio privado existente: ")).expanduser().resolve(strict=True)
proyecto = "p1"

def entrar(usuario):
    cliente = Client(base_url=origen, headers={"Origin": origen})
    datos = {"username": usuario, "password": getpass("Contraseña de " + usuario + ": ")}
    acceso = cliente.post("/v1/auth/login", json=datos).raise_for_status().json()
    cliente.headers["X-CSRF-Token"] = acceso["csrf_token"]
    return cliente

def guardar(respuesta):
    clave = respuesta.raise_for_status().json()
    ruta = directorio / (clave["id"] + ".key")
    with open(ruta, "x", opener=lambda ruta, flags: os.open(ruta, flags, 0o600)) as fichero:
        fichero.write(clave["token"])
    return clave["id"], ruta

def emitir(cliente, nombre, permisos):
    vence = datetime.now(timezone.utc) + timedelta(days=30)
    datos = {"name": nombre, "project_ids": [proyecto], "scopes": permisos,
             "expires_at": vence.isoformat()}
    return guardar(cliente.post("/v1/keys", json=datos))
```

Cada cliente conserva su propia cookie y cabecera CSRF. Si vuelves a consultar `GET /v1/auth/me` con una sesión, actualiza `X-CSRF-Token` con el nuevo `csrf_token`. Las claves se muestran solo al crearlas o rotarlas. Si se pierde la respuesta o falla la escritura del fichero, revisa el inventario y revoca la emisión sin guardar antes de repetir. No imprimas las respuestas de creación.

## 1. Alta de persona

**Portal.** En **Usuarios**, indica el usuario `lucia`, una contraseña inicial de 12 a 1024 caracteres y el proyecto `p1`. Para la responsable del ejemplo marca **Administrar**, **Consultar**, **Capturar memoria**, **Publicar documentos** y **Validar aprendizajes**. Pulsa **Crear usuario**. Los permisos seleccionados se aplican a todos los proyectos marcados. Para dar permisos distintos por proyecto, el administrador general puede usar **Editar permisos** y **Guardar permisos**. El administrador de proyecto ve las altas de esta visita y solo puede delegar los permisos disponibles.

**API.** Abre la sesión del administrador general y conserva el identificador devuelto.

```python
general = entrar(input("Administrador general: "))
persona = {"username": "lucia", "password": getpass("Contraseña inicial: "),
           "project_ids": [proyecto], "scopes": ["admin", "read", "write", "publish", "validate"]}
usuario_id = general.post("/v1/users", json=persona).raise_for_status().json()["id"]
del persona
```

Entrega la contraseña por un canal privado. Lucía puede sustituirla al entrar desde **Mi cuenta → Cambiar contraseña**. A partir de aquí, cada titular introduce su propia contraseña en su terminal. Si usáis consolas separadas, repetid la preparación en cada una y compartid solo los identificadores necesarios.

## 2. Alta de máquina

**Portal.** Como Lucía, abre **Claves para agentes**, pon `lucia-portatil`, elige `p1` y marca solo **Consultar** y **Capturar memoria**. Fija **Caducidad (hora local)** a 30 días. Pulsa **Crear clave**, guarda el valor en el equipo y pulsa **Cerrar**. Anota el nombre y el prefijo que aparecen bajo **Claves emitidas**. Si necesitas el identificador para operar por API, busca esa combinación en `GET /v1/keys`.

**API.** Este ejemplo y el siguiente solicitan 30 días de vigencia. Sin `expires_at` la clave carece de caducidad. Configura el [cliente](install.md) con el fichero indicado por `equipo_ruta`. El nombre del fichero corresponde al identificador de la clave.

```python
titular = entrar("lucia")
equipo_id, equipo_ruta = emitir(titular, "lucia-portatil", ["read", "write"])
```

## 3. Alta de integración

**Portal.** En **Claves para agentes**, elige `custom-agents` y `p1`. Marca solo **Consultar**, **Publicar documentos** y **Validar aprendizajes**. Fija la caducidad, pulsa **Crear clave** y guarda el valor en el almacén de la integración.

**API.** Entrega el fichero de `integracion_ruta` únicamente a la integración.

```python
integracion_id, integracion_ruta = emitir(titular, "custom-agents", ["read", "publish", "validate"])
```

Para comprobar la conexión MCP, llama a `projects` con `{}` y después a `capture_policy` con `{"project_id":"p1"}`. El proyecto debe figurar en la lista y la política debe devolver `capture_allowed: false` porque la clave de publicación carece de `write`. Consulta el [contrato de integración](integration.md) para probar la publicación.

## 4. Rotación

**Portal.** En **Claves para agentes**, localiza la clave por nombre y prefijo. Ajusta **Gracia en segundos** antes de pulsar **Rotar**. Para un corte inmediato indica 0 y pulsa **Confirmar** cuando se solicite. Guarda la nueva clave y sustituye el fichero configurado en el cliente.

**API.** El ejemplo corta el acceso anterior en la siguiente petición. Para una transición programada elige entre 1 y 604800 segundos. El valor predeterminado es 86400. La rotación conserva la caducidad original. Para ampliar la vigencia, emite una clave independiente y retira la anterior.

```python
anterior_id = equipo_id
equipo_id, nueva_ruta = guardar(titular.post(f"/v1/keys/{anterior_id}/rotate",
                                             json={"grace_seconds": 0}))
equipo_ruta = nueva_ruta.replace(equipo_ruta)
```

La última línea sustituye el fichero del paso 2 en el mismo directorio privado. Conserva la ruta configurada en el cliente para mantener su cola local. Si la sustitución falla, conserva el fichero nuevo y completa el cambio antes de continuar. Comprueba la conexión desde el cliente instalado. Si concediste gracia, revoca el identificador anterior cuando termine el cambio. Conserva los dos identificadores mientras ambos estén activos.

## 5. Baja de máquina

**Portal.** En **Claves para agentes**, selecciona la clave del equipo, pulsa **Revocar** y confirma. Repite con las anteriores que aún estén en gracia.

**API.** Como titular, retira la clave activa. Una petición posterior con esa clave recibe 401. Verifica que la integración sigue operativa y retira el fichero de la máquina.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
```

## 6. Baja de persona

**Portal.** Como administrador general, abre **Usuarios → Usuarios de la instancia**, localiza a Lucía, pulsa **Deshabilitar** y confirma. En **Claves para agentes**, revoca las claves restantes de su inventario si la baja es definitiva.

**API.** Deshabilitar cierra todas las sesiones e interrumpe el uso de todas las claves del titular. El ejemplo revoca además la clave de integración para impedir que vuelva a funcionar al rehabilitar la cuenta.

```python
_ = general.patch(f"/v1/users/{usuario_id}", json={"disabled": True}).raise_for_status()
_ = general.delete(f"/v1/keys/{integracion_id}").raise_for_status()
```

**Rehabilitar** devuelve el acceso a las claves vigentes que no se hayan revocado. Las sesiones cerradas permanecen cerradas. Para una suspensión temporal omite las revocaciones definitivas.

## 7. Portátil perdido

Este procedimiento es una alternativa a la baja normal. Desde otro equipo de confianza, usa una sesión del titular y el identificador del portátil perdido. Incluye cualquier clave anterior aún en gracia.

**Portal.** Pulsa **Revocar** en **Claves para agentes** y confirma. En **Mi cuenta**, pulsa **Cerrar las demás sesiones**. Si Lucía no puede entrar, el administrador general puede revocar la clave y pulsar **Cerrar sesiones** en **Usuarios**. Si el alcance de la pérdida es incierto, deshabilita temporalmente la cuenta.

**API.** Con el titular conectado desde el equipo de confianza, sustituye `equipo_id` por el identificador registrado y ejecuta ambos pasos. No hace falta recuperar el fichero perdido.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
_ = titular.post("/v1/auth/sessions/revoke-others").raise_for_status()
```

Si también se perdió la contraseña, cámbiala y revisa el inventario completo. Consulta los [procedimientos de operación](operations.md#claves-y-acceso) para comprobar las emisiones vinculadas a la clave.

## 8. Recuperación del administrador

**Portal.** Si aún conoces la contraseña, inicia sesión y abre **Mi cuenta → Cambiar contraseña**. Indica la actual y la nueva. La sesión actual se conserva y se cierran las demás. Si olvidaste la contraseña, el portal requiere primero la intervención del operador que se describe abajo. Después vuelve a iniciar sesión con la nueva contraseña.

**API con contraseña actual.** Usa la sesión general.

```python
_ = general.post("/v1/auth/password", json={
    "current_password": getpass("Contraseña actual: "),
    "new_password": getpass("Contraseña nueva: "),
}).raise_for_status()
```

**Comando si se olvidó.** En el host del servidor, desde la carpeta de Compose y con su configuración habitual, define en una consola POSIX `KAIROS_USERNAME` con el usuario administrador existente y `KAIROS_PASSWORD_FILE` con la ruta absoluta de un fichero privado UTF-8 que contenga la nueva contraseña. El contenedor lo lee con el uid 10001: haz que ese uid sea su propietario, por ejemplo con `sudo chown 10001 "$KAIROS_PASSWORD_FILE"` y `sudo chmod 0400 "$KAIROS_PASSWORD_FILE"`, o su grupo con `0440`. No lo hagas legible para todos (`chmod o+r`): cualquier usuario del host leería la contraseña. Ejecuta el operador una sola vez.

```sh
docker compose run --rm --no-deps -v "${KAIROS_PASSWORD_FILE:?}:/run/secrets/recovery:ro" memory-admin set-password --username "${KAIROS_USERNAME:?}" --password-file /run/secrets/recovery
```

**Paquete de instalación rápida.** El stack del ZIP o de `kairos-compose.yaml` no tiene el servicio `memory-admin`. El mismo operador viaja en la imagen de `memory-api`, que ya tiene la conexión a la base. Desde la carpeta del stack, define las dos variables como arriba y pasa el fichero por la entrada estándar, sin montarlo ni cambiar sus permisos. Con el archivo del registro añade `-f kairos-compose.yaml` después de `-p kairos`.

```sh
docker compose -p kairos exec -T memory-api python -m memory_platform.admin set-password --username "${KAIROS_USERNAME:?}" --password-file /dev/stdin < "${KAIROS_PASSWORD_FILE:?}"
```

El operador cierra todas las sesiones de la cuenta y mantiene sus claves de API. Añade `--revoke-keys` solo si también debes retirarlas. Si la cuenta estaba deshabilitada, otro administrador general debe pulsar **Rehabilitar** en **Usuarios**, o el operador puede usar `enable-user` como indica [Operación](operations.md#claves-y-acceso). Retira el fichero temporal conforme a las normas de tu instalación. El bootstrap se reserva para el alta inicial.

## Al terminar

Para la secuencia de los pasos 1 a 6, cierra la sesión general y ambos clientes. La sesión de Lucía ya se cerró en la baja. Si detenéis el ejemplo antes, usad también `POST /v1/auth/logout` con cada sesión que siga activa.

```python
_ = general.post("/v1/auth/logout").raise_for_status()
general.close()
titular.close()
```

<!-- portal-parity -->

## Equivalencias entre el portal, la API y la consola

La columna de capacidad indica la acción o el mapa que publica `GET /v1/auth/me`. En las operaciones de contenido indica el permiso del proyecto o la condición de acceso. El servidor comprueba cada operación. La columna de consola recoge equivalencias de `admin`. Un guion indica que se usa el portal o la API.

| Acción | Operación de la API | Capacidad o condición | Comando de consola |
|---|---|---|---|
| Entrar | `POST /v1/auth/login` | Cuenta activa | — |
| Entrar con Google | `POST /v1/auth/google/start` | Cuenta activa con su identidad de Google vinculada | — |
| Consultar la cuenta y sus capacidades | `GET /v1/auth/me` | Sesión | — |
| Salir | `POST /v1/auth/logout` | Sesión | — |
| Cambiar la contraseña propia | `POST /v1/auth/password` | Las sesiones reciben `account.password` mientras exista el acceso por contraseña, hasta la T-43 de H2. | `admin set-password` para recuperación |
| Ver mis sesiones | `GET /v1/auth/sessions` | `account.sessions` | — |
| Cerrar las demás sesiones | `POST /v1/auth/sessions/revoke-others` | `account.sessions` | — |
| Listar usuarios | `GET /v1/users/directory` | `users.list` | — |
| Crear usuario | `POST /v1/users` | `delegate` | — |
| Deshabilitar o rehabilitar | `PATCH /v1/users/{user_id}` | `users.manage` | `admin disable-user` / `admin enable-user` |
| Sustituir permisos | `PUT /v1/users/{user_id}/grants` | `users.manage` | — |
| Ver sesiones de un usuario | `GET /v1/users/{user_id}/sessions` | `users.manage` | — |
| Cerrar sus sesiones | `POST /v1/users/{user_id}/sessions/revoke` | `users.manage` | — |
| Listar claves y consultar su último uso | `GET /v1/keys` | Sesión propia o administración general | — |
| Crear clave con o sin caducidad | `POST /v1/keys` | `delegate_keys` | — |
| Rotar clave | `POST /v1/keys/{key_id}/rotate` | Titular o administración general, con capacidad para emitir los mismos permisos | — |
| Revocar clave | `DELETE /v1/keys/{key_id}` | Titular o administración de sus proyectos | — |
| Ver proyectos | `GET /v1/projects` | Proyectos visibles | — |
| Crear proyecto | `POST /v1/projects` | `projects.create` | — |
| Consultar política | `GET /v1/projects/{project_id}/policy` | Lectura (el portal la muestra al administrar) | — |
| Guardar política | `PUT /v1/projects/{project_id}/policy` | Administración del proyecto | — |
| Buscar | `POST /v1/search` | Lectura | — |
| Pedir contexto | `POST /v1/context` | Lectura | — |
| Ver detalle | `POST /v1/details` | Lectura | — |
| Explorar mapa | `POST /v1/graph` | Lectura | — |
| Guardar memoria | `POST /v1/events` | Escritura y política de captura | — |
| Leer notas | `GET /v1/notes` | Lectura | — |
| Leer observaciones | `GET /v1/observations` | Lectura | — |
| Ver reglas | `GET /v1/rules` | Lectura | — |
| Ver sesiones de trabajo | `GET /v1/sessions` | Lectura | — |
| Ver historial | `GET /v1/history` | Lectura | — |
| Seguir actividad | `GET /v1/activity` | Lectura | — |
| Consultar actividad | `GET /v1/activity-log` | Lectura | — |
| Consultar operaciones | `GET /v1/jobs` | Lectura | — |
| Reintentar una operación | `POST /v1/jobs/{job_id}/retry` | Escritura | — |
| Publicar documento | `POST /v1/projects/{project_id}/documents` | Publicación y validación | — |
| Retirar documento | `DELETE /v1/projects/{project_id}/documents/{document_id}` | Publicación y, para documentos validados, validación | — |
| Leer trabajo propio | `GET /v1/projects/{project_id}/work-state` | Lectura | — |
| Guardar trabajo propio | `POST /v1/projects/{project_id}/work-state` | Lectura y escritura | — |
| Leer trabajo de equipo | `GET /v1/projects/{project_id}/team-work` | Lectura | — |
| Guardar trabajo de equipo | `POST /v1/projects/{project_id}/team-work` | Lectura y escritura | — |
| Ver corpus | `GET /v1/projects/{project_id}/corpora` | Lectura | — |
| Crear corpus | `POST /v1/projects/{project_id}/corpora` | Lectura y escritura | — |
| Preparar o reiniciar conversación | `POST /v1/projects/{project_id}/corpora/{name}/prime` | Lectura y escritura | — |
| Reconstruir corpus | `POST /v1/projects/{project_id}/corpora/{name}/rebuild` | Lectura y escritura | — |
| Preguntar al corpus | `POST /v1/projects/{project_id}/corpora/{name}/answers` | Lectura y escritura | — |
| Consultar respuesta | `GET /v1/projects/{project_id}/corpora/{name}/answers/{request_id}` | Lectura y escritura | — |

El portal pide `GET /v1/users/directory` para mostrar el estado y los permisos exactos de cada proyecto. La ruta `GET /v1/users` conserva el resumen anterior. El alta delegada funciona sin consultar ese listado.

**Excepción de consola.** `admin set-key-limits` ajusta los límites individuales de una clave. Esta operación solo está disponible para el operador en consola.

## Transferir la propiedad de un proyecto

El propietario o el administrador general puede ofrecer un proyecto no personal con `PUT /v1/projects/{id}/owner` y el cuerpo `{"actor_id":"id-del-receptor"}`. Si el receptor ya es el propietario, el servidor responde 409 `offer_to_owner` y conserva la oferta anterior sin registrar ningún evento. Si admite la oferta, responde 202 y reemplaza la anterior. Hasta que el receptor acepte, el proyecto conserva su propietario, sus permisos y su cómputo de cuota.

La sesión del receptor solo ve una oferta válida en `capabilities.projects.<id>.owner_offer` aunque todavía no tenga acceso al contenido. Puede aceptar con `POST /v1/projects/{id}/owner/accept` o rechazar con `POST /v1/projects/{id}/owner/decline`. Las claves y el acceso de bootstrap no pueden responder. Quien tenga permiso para transferir puede retirar la oferta con `DELETE /v1/projects/{id}/owner/offer`.

Al aceptar, el servidor comprueba de nuevo la autoridad del remitente y la cuota del receptor. Si falta espacio, la oferta sigue pendiente. El nuevo propietario obtiene `admin` y el anterior conserva sus permisos. Si se deshabilita al receptor, se retiran todas sus ofertas pendientes. Rehabilitarlo no las recupera.

**Baja de un propietario.** Aunque la cuenta esté deshabilitada, `replace_grants` (`PUT /v1/users/{id}/grants`) rechaza con 409 `project_owner` toda la sustitución si se omite un proyecto propio o se le quita algún permiso en él. Para retirar esos permisos, el administrador general se ofrece cada proyecto no personal a sí mismo o lo ofrece a otro usuario activo. El receptor acepta desde su propia sesión. Una vez transferida la propiedad, el administrador puede retirar los permisos del antiguo propietario.

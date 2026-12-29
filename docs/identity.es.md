[English](identity.md) · **Español**

# Identidad, equipos y claves de Kairos

Las personas entran en el portal con su cuenta de Google. Kairos no tiene contraseñas. Una aplicación con OAuth se conecta sola y obtiene su token cuando la apruebas. Un proceso sin navegador usa un **token de CI** (`mpo_…`), que crea una persona y siempre caduca. Las claves `mp_…` de versiones anteriores siguen valiendo, pero ya no se crean. En esta guía, «clave» es cualquiera de las dos. La clave de un proveedor de IA, si lo activas, es otra cosa: la configura quien instala el servidor y solo la usa el servidor.

Crea **un usuario por persona, una clave por máquina y otra por integración**. Limita cada clave a los proyectos y permisos que necesita. Registra el titular, el destino, el identificador de clave y la fecha de renovación. Guarda el valor secreto solo en el almacén privado del destino.

| Uso | Permisos en el proyecto |
|---|---|
| Consultar información | `read` |
| Guardar notas y publicar documentos validados, sin consultar | `publish`, `validate`, `write` |
| Consultar, guardar notas y publicar documentos validados | `publish`, `read`, `validate`, `write` |

Un token de CI lleva exactamente los permisos de una de estas tres filas: en el portal, **Lectura**, **Escritura** o **Lectura y escritura**.

Reglas que conviene saber:

- La política de captura del proyecto puede restringir aún más lo que guarda una clave con `write`.
- `admin` permite administrar el proyecto y delegar permisos. Administrar la instancia entera requiere la sesión de un administrador general.
- Una clave pertenece siempre al usuario que la emitió, aunque la rote otra persona.
- Solo una sesión del portal crea o rota claves. Una clave no puede: recibe 403.
- Una clave nunca puede más que su titular: el servidor aplica la intersección de los permisos de ambos. `admin` en un proyecto equivale a todos ellos, pero la clave solo tiene los que se le dieron, y nunca `admin` si no lo lleva. Da a la cuenta los permisos que vayan a usar sus claves.

En este ejemplo **Lucía es la propietaria del proyecto** `equipo-datos`, lo comparte con Marta y se responsabiliza también de la integración. Al darle de baja se detendrán ambas conexiones. Si la integración debe sobrevivir a su salida, su nuevo responsable debe emitir una clave propia y verificar la conexión antes de la baja. Reserva la emisión de claves a los responsables autorizados del proyecto.

## Miembros de un proyecto

Solo los administradores del proyecto pueden listar sus miembros. El nombre de usuario puede ser un correo si la persona fue invitada con esa dirección. Cualquier usuario con sesión iniciada puede buscar a otra persona por su nombre o correo exacto y ver su nombre de usuario. Quien lee un proyecto ve además el nombre de usuario de la última persona que editó cada lista del equipo, pero solo esa persona y los administradores del proyecto ven el nombre de la aplicación, el token o la clave que usó.

Al cambiar el nivel de acceso de un miembro con `PUT`, se conserva el permiso `admin` si ya lo tenía. Comprueba el campo `admin` en la respuesta o en el listado. Para retirar todos sus permisos sobre el proyecto, incluido `admin`, usa `DELETE` sobre ese miembro.

## Preparación

Elige una vía. En el portal abre **Proyecto**. En la API usa una consola privada de Python 3 con `httpx` instalado y conserva las variables entre bloques. Parte de un [servidor instalado](server-install.es.md) con el [cliente de Google configurado](configuration.es.md#configuración-de-google-en-memory-api). Los comandos de consola se ejecutan en el servidor, desde la carpeta de Kairos. Cambia las direcciones `example.com` por las reales. Sustituye el origen local por el origen HTTPS admitido por tu instalación si es remota. Indica un directorio ya creado, fuera del repositorio y accesible solo por tu cuenta. En Windows comprueba sus permisos de acceso antes de continuar.

```python
import os
from getpass import getpass
from pathlib import Path
from httpx import Client

origen = "http://127.0.0.1:5173"
directorio = Path(input("Directorio privado existente: ")).expanduser().resolve(strict=True)
proyecto = "equipo-datos"

cookie = "__Host-memory_session" if origen.startswith("https:") else "memory_session"

def entrar(titular):
    cliente = Client(base_url=origen, headers={"Origin": origen})
    cliente.cookies.set(cookie, getpass("Cookie " + cookie + " de " + titular + ": "))
    acceso = cliente.get("/v1/auth/me").raise_for_status().json()
    cliente.headers["X-CSRF-Token"] = acceso["csrf_token"]
    return cliente

def guardar(respuesta, campo="token"):
    dato = respuesta.raise_for_status().json()
    ruta = directorio / (dato["id"] + ".key")
    with open(ruta, "x", opener=lambda ruta, flags: os.open(ruta, flags, 0o600)) as fichero:
        fichero.write(dato[campo])
    return dato["id"], ruta

def emitir(cliente, nombre, permisos, dias=90):
    datos = {"name": nombre, "project_ids": [proyecto], "scopes": permisos,
             "ttl_days": dias}
    return guardar(cliente.post("/v1/keys", json=datos))
```

Para usar la API como persona, entra antes en el portal con Google y copia el valor de la cookie de sesión desde las herramientas del navegador: `__Host-memory_session` con HTTPS, `memory_session` sin él. Es una credencial: escríbela solo en tu consola privada y cierra la sesión al terminar. Al leerla, la consola recibe un `X-CSRF-Token` nuevo, y el portal también lo renueva cuando lo necesita. Si la consola contesta entonces 403, vuelve a consultar `GET /v1/auth/me`.

Cada cliente conserva su propia cookie y cabecera CSRF. Si vuelves a consultar `GET /v1/auth/me` con una sesión, actualiza `X-CSRF-Token` con el nuevo `csrf_token`. Las claves y los enlaces de invitación se muestran solo al crearlos. Si se pierde la respuesta o falla la escritura del fichero, revisa el inventario y revoca la emisión sin guardar antes de repetir. No imprimas las respuestas de creación.

**Con el paquete rápido**, el asistente ya creó `admin`: sáltate el paso 1. En los comandos de consola, cambia `docker compose --profile memory-admin run --rm --no-deps memory-admin` por `docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin`. Con el ZIP, omite `-f kairos-compose.yaml`.

## 1. Primer administrador

`bootstrap` crea la primera cuenta, `admin`, en una base vacía. Con `--google-email`, la cuenta de Google que tenga esa dirección verificada entra como `admin` la primera vez que inicie sesión, dentro de las 72 horas siguientes (`MEMORY_INVITE_TTL`). Desde entonces la cuenta queda vinculada por su identificador de Google y la dirección deja de contar. Si instalaste con `deploy-memory.py --apply --fresh --google-email`, este paso ya está hecho.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin bootstrap --google-email admin@example.com
```

**Si actualizas desde la 0.5.0 o una versión anterior**, no ejecutes `bootstrap`: las cuentas ya existen y conservan permisos y claves, pero ninguna puede entrar en el portal hasta que tenga una cuenta de Google. Vincula primero la del administrador y después las demás con `link-identity`, como en el [paso 9](#9-recuperación-del-administrador). Las claves de los agentes siguen funcionando mientras tanto.

Abre el portal, pulsa **Entrar con Google** y elige esa cuenta. Para seguir por API, abre la sesión en la consola.

```python
general = entrar("administrador general")
```

## 2. Alta de persona

Nadie se da de alta por su cuenta: el administrador general crea un enlace de un solo uso y se lo envía por un canal privado. Kairos no manda correos. Con una dirección, solo sirve a la cuenta de Google que la tenga verificada; sin ella, sirve a quien reciba el enlace. Caduca a las 72 horas y se puede revocar mientras nadie lo acepte. Las altas con contraseña se retiraron: `POST /v1/users` responde 410 `use_invitation`.

**Portal.** Abre **Diagnóstico → Usuarios → Invitar a una persona**, indica el **Correo de Google**, elige los accesos a proyectos existentes, pulsa **Crear invitación** y copia el enlace.

**API.** Cada enlace queda en un fichero privado. Si la persona debe entrar ya con acceso a un proyecto, añade `"grants": [{"project_id": "id", "level": "read"}]` con el nivel `read`, `write` o `read_write`. Envía a cada una su enlace y borra después los dos ficheros.

```python
def invitar(correo):
    return guardar(general.post("/v1/invitations", json={"email": correo}), "url")

invitacion_lucia, enlace_lucia = invitar("lucia@example.com")
invitacion_marta, enlace_marta = invitar("marta@example.com")
```

Quien recibe el enlace lo abre y pulsa **Aceptar con Google**. Su usuario es la dirección de esa cuenta y recibe un proyecto personal, además de los accesos ofrecidos que quien invitó aún pueda dar.

| Aviso al aceptar | Motivo |
|---|---|
| «La invitación ya no sirve» | Está usada, revocada o caducada, quien la creó ya no es administrador general, o ya existe un usuario con ese nombre |
| «La invitación es para otra cuenta de Google» | La dirección de la cuenta de Google no es la de la invitación. El enlace sigue sirviendo |
| «Esa cuenta de Google ya tiene un usuario en Kairos» | Esa cuenta de Google ya está vinculada. Entra con **Entrar con Google**; el enlace no se gasta |

Un usuario que ya existe no necesita invitación: el operador le vincula su cuenta de Google con `link-identity`.

A partir de aquí, cada titular usa su propia sesión en su terminal. Si usáis consolas separadas, repetid la preparación en cada una y compartid solo los identificadores necesarios.

## 3. Proyecto propio y compartido

**Portal.** Como Lucía, crea el proyecto en **Proyecto → Captura**. Después abre **Proyecto → Compartir**, escribe el correo exacto de Marta, elige el nivel y pulsa **Dar acceso**. En la misma página cambias su nivel o le quitas el acceso.

**API.** Quien crea un proyecto es su propietario y tiene todos los permisos. La captura nace desactivada; el ejemplo la abre a resúmenes para que la máquina pueda guardar una nota. Marta debe haber aceptado su invitación.

La política se fija en su propia llamada. Si envías `capture_mode` o `temporal_projection` al crear el proyecto, no se aplican: la respuesta los nombra en `ignored`. Así, un script nunca empieza a guardar lo que escriben las personas sin que alguien lo decida.

```python
titular = entrar("lucia")
_ = titular.post("/v1/projects", json={"id": proyecto, "title": "Equipo de datos"}).raise_for_status()
_ = titular.put(f"/v1/projects/{proyecto}/policy", json={"capture_mode": "summary", "temporal_projection": False}).raise_for_status()
marta = titular.get("/v1/users/lookup", params={"q": "marta@example.com"}).raise_for_status().json()["actor_id"]
_ = titular.put(f"/v1/projects/{proyecto}/members/{marta}", json={"level": "read"}).raise_for_status()
```

## 4. Alta de máquina

**Portal.** Como Lucía, abre **Proyecto → Claves**, pon `lucia-portatil`, elige `equipo-datos`, los permisos **Lectura y escritura** y la caducidad **90 días**. Pulsa **Crear token**, guarda el valor en el equipo y pulsa **Cerrar**. Anota el nombre y el prefijo que aparecen bajo **Tokens y claves emitidos**. Si necesitas el identificador para operar por API, busca esa combinación en `GET /v1/keys`.

**API.** `ttl_days` es obligatorio y vale 90, 180 o 365. Los permisos tienen que ser exactamente los de un nivel, en cualquier orden. Configura el [cliente](install.es.md#conectar-con-una-clave) con el fichero indicado por `equipo_ruta`. El nombre del fichero corresponde al identificador de la clave.

```python
equipo_id, equipo_ruta = emitir(titular, "lucia-portatil", ["publish", "read", "validate", "write"])
```

## 5. Alta de integración

**Portal.** En **Proyecto → Claves**, pon `custom-agents`, elige `equipo-datos`, los permisos **Lectura y escritura** y la caducidad. Pulsa **Crear token** y guarda el valor en el almacén de la integración.

**API.** Entrega el fichero de `integracion_ruta` únicamente a la integración.

```python
integracion_id, integracion_ruta = emitir(titular, "custom-agents", ["publish", "read", "validate", "write"])
```

Para comprobar la conexión MCP, llama a `projects` con `{}` y después a `capture_policy` con `{"project_id":"equipo-datos"}`. El proyecto debe figurar en la lista, y `capture_allowed` dice si la política del proyecto deja guardar capturas con esa clave. Consulta el [contrato de integración](integration.es.md) para probar la publicación.

**Aplicaciones que entran solas.** Un agente con OAuth no necesita clave: [se registra, pide acceso y obtiene un token](configuration.es.md#aplicaciones-oauth). Para ello abre una página del portal en el navegador. Entra, comprueba qué aplicación lo pide y a dónde vuelve, elige **Nivel de acceso**, **Proyectos** y **Duración del acceso**, y pulsa **Permitir acceso** o **Rechazar**. Permítelo solo si acabas de iniciar tú esa conexión. Una aplicación que se ha registrado ella misma aparece como no verificada, aunque se llame Kairos. La petición vale 10 minutos; si caduca, vuelve a conectar desde el programa.

**Un equipo sin navegador.** En un servidor, o por SSH, `kairos-mem` entra con un código. Necesitas Kairos 0.7.0 o posterior y `kairos-mem` 1.4.3 o posterior:

1. En ese equipo, ejecuta `kairos-mem login --device`. Muestra una dirección (`/app/device` de tu Kairos) y un código de 8 letras, como `BCDF-GHJK`.
2. Abre la dirección en el navegador de cualquier otro dispositivo, como tu móvil, y entra con Google.
3. Escribe el código y pulsa **Continuar**. Si has abierto el enlace completo, el código ya está puesto.
4. Comprueba que el código de la página es el que muestra el programa. Elige el nivel, los proyectos y la duración, y pulsa **Permitir acceso**. El programa sigue solo en unos segundos.

Escribe solo un código que te haya dado un programa que acabas de iniciar tú. Si alguien te ha enviado el enlace o el código, recházalo: con tu aprobación, su equipo entraría con tu cuenta. El código vale 10 minutos. Tras cinco códigos erróneos hay que esperar hasta 15 minutos para escribir otro; el resto del portal sigue funcionando. Solo `kairos-mem` puede conectarse así.

**Aplicaciones conectadas.** En **Mi cuenta** ves todo lo que entra en Kairos con tu cuenta: aplicaciones, tokens de CI y claves anteriores, con su tipo, cómo empiezan, proyectos, permisos, creación, caducidad y último uso. Si usas el mismo programa en varios equipos, compara **Empieza por** con el token que guarda cada uno. Pulsa **Revocar** y confirma para cortar uno: su siguiente petición recibe 401. Solo ves lo tuyo. El propietario de un proyecto **no ve las aplicaciones de los demás miembros**; para cortar su acceso, quita a la persona del proyecto. El administrador general ve y revoca las de todos en **Proyecto → Claves**, con el usuario de cada una. Volver a conectar una aplicación no revoca su token anterior: revócalo aquí.

## 6. Rotación

**Portal.** En **Proyecto → Claves**, localiza la clave por nombre y prefijo. Ajusta **Segundos que sigue valiendo la actual** y **Caducidad del token nuevo**, y pulsa **Cambiar por un token nuevo**. Para un corte inmediato indica 0 segundos y pulsa **Confirmar** cuando se solicite. Guarda el token nuevo y sustituye el fichero configurado en el cliente.

**API.** El ejemplo corta el acceso anterior en la siguiente petición. Para una transición programada elige entre 1 y 604800 segundos. El valor predeterminado es 86400. El resultado es siempre un token de CI, que vale `ttl_days` días (90, 180 o 365; si no lo indicas, 90) y conserva titular, nombre, proyectos, permisos y límites. No se pueden rotar el token de una aplicación, la clave de un servicio ni una clave con `admin`: responden 409.

```python
anterior_id = equipo_id
equipo_id, nueva_ruta = guardar(titular.post(f"/v1/keys/{anterior_id}/rotate",
                                             json={"grace_seconds": 0}))
equipo_ruta = nueva_ruta.replace(equipo_ruta)
```

La última línea sustituye el fichero del paso 4 en el mismo directorio privado. Conserva la ruta configurada en el cliente. Si la sustitución falla, conserva el fichero nuevo y completa el cambio antes de continuar. Comprueba la conexión desde el cliente instalado. Si concediste gracia, revoca el identificador anterior cuando termine el cambio. Conserva los dos identificadores mientras ambos estén activos.

## 7. Portátil perdido

Desde otro equipo de confianza, usa una sesión del titular y el identificador del portátil perdido. Incluye cualquier clave anterior aún en gracia.

**Portal.** Pulsa **Revocar** en **Proyecto → Claves** y confirma. En **Mi cuenta**, pulsa **Cerrar las demás sesiones**. Si Lucía no puede entrar, el administrador general puede revocar la clave y pulsar **Cerrar sesiones** en **Diagnóstico → Usuarios**. Si el alcance de la pérdida es incierto, deshabilita temporalmente la cuenta.

**API.** Con el titular conectado desde el equipo de confianza, sustituye `equipo_id` por el identificador registrado y ejecuta los tres pasos: el último emite la clave del equipo nuevo. No hace falta recuperar el fichero perdido.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
_ = titular.post("/v1/auth/sessions/revoke-others").raise_for_status()
equipo_id, equipo_ruta = emitir(titular, "lucia-portatil-nuevo", ["publish", "read", "validate", "write"])
```

Si también se perdió el acceso a la cuenta de Google, recupérala con Google y revisa el inventario completo. Consulta los [procedimientos de operación](operations-access.es.md#claves-de-los-agentes) para comprobar las emisiones vinculadas a la clave.

## 8. Baja de máquina

**Portal.** En **Proyecto → Claves**, selecciona la clave del equipo, pulsa **Revocar** y confirma. Repite con las anteriores que aún estén en gracia.

**API.** Como titular, retira la clave activa. Una petición posterior con esa clave recibe 401. Verifica que la integración sigue operativa y retira el fichero de la máquina.

```python
_ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
```

## 9. Recuperación del administrador

Kairos no guarda contraseñas que recuperar. Si el administrador pierde su cuenta de Google y no puede recuperarla con Google, el operador le vincula otra desde la consola del servidor. Los mismos comandos sirven para cualquier usuario. No necesitan sesión ni clave, no muestran secretos y cada uno deja su evento en la auditoría, sin actor.

Mira primero quién puede entrar y prepara el vínculo. Dura 72 horas (`MEMORY_INVITE_TTL`), se gasta con el primer inicio de sesión de una cuenta de Google nueva que tenga esa dirección verificada y sustituye a los vínculos pendientes de ese usuario y de esa dirección. Comprueba bien la dirección: quien la tenga entrará como administrador.

**Usa una dirección de Gmail o de Google Workspace.** Google solo responde de quién tiene hoy la dirección en esos dos casos. Una cuenta de Google también puede llevar una dirección de otro proveedor, por ejemplo la de un dominio propio con el correo fuera de Google. Esa dirección figura como verificada porque su dueño lo demostró un día, pero no prueba quién la tiene ahora. Lo mismo vale para una invitación. Si todos usan Workspace, limita el acceso a vuestros dominios con [`MEMORY_OIDC_ALLOWED_DOMAINS`](configuration.es.md#configuración-de-google-en-memory-api). Después de que la persona entre, ejecuta otra vez `list-identities` y comprueba que la cuenta vinculada es la suya.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin list-identities
docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin-nueva@example.com
```

Entra en el portal con la cuenta nueva. Una cuenta de Google que ya pertenece a otro usuario entra siempre como ese usuario y no gasta el vínculo.

```python
general = entrar("administrador general")
```

Retira después la cuenta perdida. El comando cierra todas las sesiones del usuario, también la nueva: vuelve a entrar. Con `--all` en lugar de `--email` se retiran todas. Sus claves siguen activas hasta que las revoques.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin unlink-identity --username admin --email admin@example.com
```

`set-admin --username U` convierte a otra persona en administradora general y `set-admin --username U --off` le retira la función. Ni ese comando ni `unlink-identity` dejan la instancia sin un administrador activo que pueda entrar: terminan con `conflict` y no cambian nada. Ten siempre dos administradores generales.

Si la cuenta está deshabilitada, otro administrador general pulsa **Rehabilitar** en **Diagnóstico → Usuarios**, o el operador usa `enable-user`, antes de vincularla. `POST /v1/auth/password` y `admin set-password` se retiraron: responden `password_auth_removed`, sin cambiar nada.

## 10. Baja de persona

**Portal.** Como administrador general, abre **Diagnóstico → Usuarios**, localiza a Lucía, pulsa **Deshabilitar** y confirma. En **Proyecto → Claves**, revoca las claves restantes de su inventario si la baja es definitiva. Sus proyectos siguen siendo suyos: [transfiérelos](#transferir-la-propiedad-de-un-proyecto) si alguien debe continuar con ellos.

Kairos responde 409 si deshabilitas al último administrador activo o al único con una cuenta de Google vinculada. Antes, otro administrador tiene que poder entrar (`link-identity` y un primer acceso).

**API.** Deshabilitar cierra todas las sesiones e interrumpe el uso de todas las claves del titular.

```python
general = entrar("administrador general")
usuarios = general.get("/v1/users").raise_for_status().json()["items"]
usuario_id = next(u["id"] for u in usuarios if u["username"] == "lucia@example.com")
_ = general.patch(f"/v1/users/{usuario_id}", json={"disabled": True}).raise_for_status()
```

**Consola.** En una baja definitiva revoca además todas sus claves, para que no vuelvan a funcionar si algún día se rehabilita la cuenta.

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-keys --username lucia@example.com
```

**Rehabilitar** devuelve el acceso a las claves vigentes que no se hayan revocado. Las sesiones cerradas permanecen cerradas. Para una suspensión temporal omite las revocaciones definitivas.

## Al terminar

Cierra la sesión general y ambos clientes. La sesión de Lucía ya se cerró en la baja. Si detenéis el ejemplo antes, usad también `POST /v1/auth/logout` con cada sesión que siga activa.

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
| Entrar con Google o aceptar una invitación | `POST /v1/auth/google/start` | Cuenta activa con su identidad de Google vinculada, o el enlace de una invitación vigente | — |
| Consultar la cuenta y sus capacidades | `GET /v1/auth/me` | Sesión | — |
| Salir | `POST /v1/auth/logout` | Sesión | — |
| Ver mis identidades vinculadas | `GET /v1/auth/identities` | `account.sessions` | — |
| Ver mis sesiones | `GET /v1/auth/sessions` | `account.sessions` | — |
| Cerrar las demás sesiones | `POST /v1/auth/sessions/revoke-others` | `account.sessions` | — |
| Ver qué pide una aplicación | `GET /v1/oauth/requests/{request_id}` | Sesión | — |
| Permitir o rechazar su acceso | `POST /v1/oauth/requests/{request_id}/decision` | Sesión, y todos los permisos del nivel en cada proyecto elegido | — |
| Escribir el código de un equipo sin navegador | `POST /v1/oauth/device/verify` | Sesión | — |
| Listar usuarios | `GET /v1/users/directory` | `users.list` | — |
| Deshabilitar o rehabilitar | `PATCH /v1/users/{user_id}` | `users.manage` | `admin disable-user` / `admin enable-user` |
| Sustituir permisos | `PUT /v1/users/{user_id}/grants` | `users.manage` | — |
| Ver las invitaciones | `GET /v1/invitations` | `invites.manage` | — |
| Invitar a una persona | `POST /v1/invitations` | `invites.manage` | — |
| Revocar una invitación | `DELETE /v1/invitations/{invitation_id}` | `invites.manage` | — |
| Ver la generación de texto en uso | `GET /v1/generation` | Administrador general, con sesión | `admin generation-status` |
| Pedir un cambio de la generación de texto | `POST /v1/generation/requests` | Administrador general, con sesión | `admin generation-request` |
| Retirar el cambio pendiente | `DELETE /v1/generation/requests/{request_id}` | Administrador general, con sesión | `admin generation-cancel` |
| Ver sesiones de un usuario | `GET /v1/users/{user_id}/sessions` | `users.manage` | — |
| Cerrar sus sesiones | `POST /v1/users/{user_id}/sessions/revoke` | `users.manage` | — |
| Listar aplicaciones, tokens y claves, con su último uso (`?project_id=` filtra) | `GET /v1/keys` | Lo propio, o todo en la administración general | — |
| Crear un token de CI | `POST /v1/keys` | Sesión con `admin` en cada proyecto (`tokens.ci`) | — |
| Rotar clave | `POST /v1/keys/{key_id}/rotate` | Sesión del titular o de la administración general, con `admin` en cada proyecto | — |
| Revocar una aplicación, un token o una clave | `DELETE /v1/keys/{key_id}` | Titular o administración de sus proyectos | — |
| Ver proyectos (`?view=summary`, sin recuentos) | `GET /v1/projects` | Proyectos visibles | — |
| Crear proyecto | `POST /v1/projects` | `projects.create` | — |
| Consultar política | `GET /v1/projects/{project_id}/policy` | Lectura (el portal la muestra al administrar) | — |
| Guardar política | `PUT /v1/projects/{project_id}/policy` | Administración del proyecto | — |
| Ver quién puede entrar en un proyecto | `GET /v1/projects/{project_id}/members` | Administración del proyecto, con sesión | — |
| Buscar a una persona por su correo o usuario exacto | `GET /v1/users/lookup` | Sesión | — |
| Dar acceso o cambiar el nivel | `PUT /v1/projects/{project_id}/members/{actor_id}` | Administración del proyecto, con sesión | — |
| Quitar un acceso, o salir | `DELETE /v1/projects/{project_id}/members/{actor_id}` | Administración del proyecto, con sesión. Para salir, la propia persona con su sesión, si no es la propietaria | — |
| Ofrecer el proyecto a otra persona | `PUT /v1/projects/{project_id}/owner` | Propietario o administración general, con sesión | — |
| Retirar la oferta | `DELETE /v1/projects/{project_id}/owner/offer` | Propietario o administración general, con sesión | — |
| Aceptar un proyecto | `POST /v1/projects/{project_id}/owner/accept` | Sesión de quien recibe la oferta | — |
| Rechazar un proyecto | `POST /v1/projects/{project_id}/owner/decline` | Sesión de quien recibe la oferta | — |
| Ver si el servidor extrae hechos | `GET /v1/projects/{project_id}/capture-policy` | Lectura (el portal la muestra al administrar) | — |
| Extraer lo que se quedó parado al estar apagada | `POST /v1/projects/{project_id}/extraction/reprocess` | Administración del proyecto | — |
| Ver lo pendiente y lo nuevo (Inicio) | `GET /v1/overview` | Lectura | — |
| Buscar | `POST /v1/search` | Lectura | — |
| Pedir contexto | `POST /v1/context` | Lectura | — |
| Ver detalle | `POST /v1/details` | Lectura | — |
| Explorar mapa | `POST /v1/graph` | Lectura | — |
| Guardar memoria | `POST /v1/events` | Escritura y política de captura | — |
| Leer notas | `GET /v1/notes` | Lectura | — |
| Abrir la ficha de una memoria, con su historial | `GET /v1/notes/{item_id}/versions` | Lectura | — |
| Ver cuánto se usa una memoria, en su ficha | `GET /v1/notes/{item_id}/usage` | Lectura | — |
| Ver cuánto se usa la memoria de un proyecto | `GET /v1/projects/{project_id}/usage` | Lectura | — |
| Decir qué se inyectó y se usó, con una clave o un token | `POST /v1/projects/{project_id}/usage` | Lectura | — |
| Ver las propuestas de «Revisión» | `GET /v1/projects/{project_id}/review` | Validación y lectura | — |
| Aceptar, posponer o descartar una propuesta | `POST /v1/projects/{project_id}/review/{review_id}` | Validación | — |
| Archivar una memoria | `POST /v1/notes/{item_id}/archive` | Validación | — |
| Desarchivar una memoria | `POST /v1/notes/{item_id}/unarchive` | Validación | — |
| Ver lo retirado, en «Papelera» | `GET /v1/projects/{project_id}/trash` | Escritura y lectura | — |
| Recuperar una memoria retirada | `POST /v1/projects/{project_id}/trash/{item_id}/restore` | Escritura; también validación si ella, o lo que se extrajo de ella, estaba validado | — |
| Leer una memoria completa, para validarla o corregirla | `POST /v1/projects/{project_id}/observations/get` | Lectura | — |
| Ver reglas | `GET /v1/rules` | Lectura | — |
| Ver sesiones de trabajo | `GET /v1/sessions` | Lectura | — |
| Ver qué hizo una sesión | `GET /v1/sessions/{session_id}/summary` | Lectura | — |
| Ver historial | `GET /v1/history` | Lectura | — |
| Seguir actividad (`?start=now`, solo lo nuevo) | `GET /v1/activity` | Lectura | — |
| Consultar actividad | `GET /v1/activity-log` | Lectura | — |
| Consultar operaciones | `GET /v1/jobs` | Lectura | — |
| Reintentar una operación | `POST /v1/jobs/{job_id}/retry` | Escritura | — |
| Reintentar hasta 50 operaciones de un proyecto | `POST /v1/jobs/retry` | Escritura | — |
| Ver la cola, sus procesos y cómo terminaron la última copia programada y la última sonda | `GET /v1/queue` | Administración general, con sesión | — |
| Ver los documentos vigentes | `GET /v1/projects/{project_id}/manifest` | Lectura | — |
| Publicar documento | `POST /v1/projects/{project_id}/documents` | Publicación y validación | — |
| Retirar documento | `DELETE /v1/projects/{project_id}/documents/{document_id}` | Publicación y, para documentos validados, validación | — |
| Leer trabajo propio | `GET /v1/projects/{project_id}/work-state` | Lectura | — |
| Guardar trabajo propio | `POST /v1/projects/{project_id}/work-state` | Lectura y escritura | — |
| Archivar una lista propia o recuperarla | `POST /v1/projects/{project_id}/work-state/archive` | Lectura y escritura | — |
| Leer trabajo de equipo | `GET /v1/projects/{project_id}/team-work` | Lectura | — |
| Guardar trabajo de equipo | `POST /v1/projects/{project_id}/team-work` | Lectura y escritura | — |
| Archivar una lista del equipo o recuperarla | `POST /v1/projects/{project_id}/team-work/archive` | Lectura y escritura | — |
| Ver corpus | `GET /v1/projects/{project_id}/corpora` | Lectura | — |
| Crear corpus | `POST /v1/projects/{project_id}/corpora` | Lectura y escritura | — |
| Preparar o reiniciar conversación | `POST /v1/projects/{project_id}/corpora/{name}/prime` | Lectura y escritura | — |
| Reconstruir corpus | `POST /v1/projects/{project_id}/corpora/{name}/rebuild` | Lectura y escritura | — |
| Preguntar al corpus | `POST /v1/projects/{project_id}/corpora/{name}/answers` | Lectura y escritura | — |
| Consultar respuesta | `GET /v1/projects/{project_id}/corpora/{name}/answers/{request_id}` | Lectura y escritura | — |

El portal pide `GET /v1/users/directory` para mostrar el estado y los permisos exactos de cada proyecto. La ruta `GET /v1/users` conserva el resumen anterior. El alta delegada funciona sin consultar ese listado.

**Solo en consola.** `admin set-key-limits` ajusta los límites individuales de una clave. `admin link-identity`, `admin unlink-identity`, `admin list-identities` y `admin set-admin` gestionan las cuentas de Google y la función de administrador general, `admin revoke-keys` revoca de una vez todas las claves de un usuario y `admin revoke-legacy-keys`, las claves `mp_` de [todas las personas](operations-access.es.md#retirar-las-claves-anteriores). Solo están disponibles para el operador.

## Transferir la propiedad de un proyecto

**Portal.** En **Proyecto → Compartir**, elige a una de las personas con acceso y pulsa **Ofrecer el proyecto**. Verá la oferta en **Inicio** y podrá aceptarla o rechazarla. Hasta entonces no cambia nada, y puedes pulsar **Retirar la oferta**. Quitar el acceso a una persona retira también la oferta que tuviera, desde el portal y con la API.

El propietario o el administrador general puede ofrecer un proyecto no personal con `PUT /v1/projects/{id}/owner` y el cuerpo `{"actor_id":"id-del-receptor"}`. Si el receptor ya es el propietario, el servidor responde 409 `offer_to_owner` y conserva la oferta anterior sin registrar ningún evento. Si admite la oferta, responde 202 y reemplaza la anterior. Hasta que el receptor acepte, el proyecto conserva su propietario, sus permisos y su cómputo de cuota.

La sesión del receptor solo ve una oferta válida en `capabilities.projects.<id>.owner_offer` aunque todavía no tenga acceso al contenido. Puede aceptar con `POST /v1/projects/{id}/owner/accept` o rechazar con `POST /v1/projects/{id}/owner/decline`. Las claves y el acceso de bootstrap no pueden responder. Quien tenga permiso para transferir puede retirar la oferta con `DELETE /v1/projects/{id}/owner/offer`. Kairos también la retira cuando el receptor pierde el acceso al proyecto o se desactiva su cuenta. Bajarle el nivel no la retira.

Al aceptar, el servidor comprueba de nuevo la autoridad del remitente y la cuota del receptor. Si falta espacio, la oferta sigue pendiente. El nuevo propietario obtiene `admin` y el anterior conserva sus permisos. Si se deshabilita al receptor, se retiran todas sus ofertas pendientes. Rehabilitarlo no las recupera.

**Baja de un propietario.** Aunque la cuenta esté deshabilitada, `replace_grants` (`PUT /v1/users/{id}/grants`) rechaza con 409 `project_owner` toda la sustitución si se omite un proyecto propio o se le quita algún permiso en él. Para retirar esos permisos, el administrador general se ofrece cada proyecto no personal a sí mismo o lo ofrece a otro usuario activo. El receptor acepta desde su propia sesión. Una vez transferida la propiedad, el administrador puede retirar los permisos del antiguo propietario.

## Límites conocidos del acceso con Google

- **Dos pestañas a la vez.** El navegador guarda un solo inicio de sesión en curso. Si pulsas **Entrar con Google** o **Aceptar con Google** en dos pestañas, solo vale el último: el otro vuelve a la página de entrada con un error. Empieza de nuevo en una sola pestaña.
- **El enlace de invitación en el historial.** El enlace lleva su código detrás de `#`, así que no llega al servidor ni a sus registros, y el portal lo quita de la barra de direcciones al abrirlo. Aun así, el historial del navegador, o su sincronización entre equipos, puede conservarlo. El código deja de servir cuando se acepta, se revoca o caduca. No abras la invitación en un equipo compartido y revoca la que haya podido ver otra persona.

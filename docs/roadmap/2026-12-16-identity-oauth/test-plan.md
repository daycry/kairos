# Plan de pruebas — Identidad y autorización con OAuth (iniciativa identity-oauth)

| | |
|---|---|
| **Estado** | borrador |
| **Plan** | [`improvement-plan.md`](improvement-plan.md) · ledger [`tasks.md`](tasks.md) |
| **URL local** | n/a — el portal de pruebas vive en la imagen `server/memory_platform/Dockerfile.e2e`, con API, base y proveedor de Google simulados |

> **Restricción dura.** Ningún escenario se ejecuta contra el portal desplegado, contra recursos `knowledge-graphs-*` ni contra Google real, salvo M-01 (CA-55) en su instancia de prueba. `qa` no apunta Playwright a una URL: ejecuta el arnés aislado.

> **Dos niveles (CA-54, como access-control).** Un escenario E2E se da por verificado cuando pasa en los dos:
>
> | Nivel | Comando | Dónde corre |
> |---|---|---|
> | DOM de frontera | `cd web && npm run typecheck && npm test` | CI y Docker local |
> | Chromium real | `docker build -f server/memory_platform/Dockerfile.e2e --target checks --progress=plain .` | Solo Docker local |
>
> Los escenarios son flujos de `server/memory_platform/tests/e2e_portal.py` sobre la siembra de `e2e_fixture.py`, con el proveedor OIDC simulado de T-38. Los [GWT] de la spec llevan su mismo ID de criterio.

## Automáticos (E2E — los ejecuta `qa` con Playwright)

### E2E-01 — CA-16, CA-20 · Entrar con Google y «Mi cuenta»
- **Objetivo**: login con el proveedor simulado y «Mi cuenta» sin contraseña.
- **Precondiciones**: usuario con identidad vinculada; proveedor simulado activo.
- **Pasos**: abrir `/login`; pulsar «Entrar con Google»; completar el simulado; abrir «Mi cuenta».
- **Aserciones**:
  - [ ] Vuelve a `/app` con sesión, sin token de Google en la URL ni en el almacenamiento.
  - [ ] «Mi cuenta» muestra sesiones e identidades (correo y último acceso) y ningún campo de contraseña.
  - [ ] Un `state` repetido devuelve `/login?error=` sin sesión.
- **Cubre tareas**: T-40, T-44

### E2E-02 — CA-22, CA-23, CA-24 · Invitación de un solo uso
- **Objetivo**: el admin global invita y la persona entra con Google.
- **Precondiciones**: admin global con sesión; segundo contexto de navegador sin sesión.
- **Pasos**: Diagnóstico › Usuarios › crear invitación; abrir el enlace en el segundo contexto; entrar con Google; reabrir el enlace.
- **Aserciones**:
  - [ ] El enlace se muestra una sola vez y lleva el token en el fragmento.
  - [ ] Se crean usuario, identidad y proyecto personal; reabrir no crea nada.
  - [ ] Un usuario que no es admin global no ve el control.
- **Cubre tareas**: T-46, T-47

### E2E-03 — CA-32, CA-34 · Consentimiento del flujo de código
- **Objetivo**: aprobar un cliente con proyectos, nivel y validez.
- **Precondiciones**: cliente de pruebas registrado; usuario con `write` en A y `read` en B.
- **Pasos**: el cliente abre `/oauth/authorize`; el portal muestra `/app/connect`; elegir A, Escritura y 180 días; aprobar.
- **Aserciones**:
  - [ ] Muestra nombre del cliente y host de la `redirect_uri`; preselecciona el nivel pedido, ningún proyecto y 90 días.
  - [ ] B no se ofrece con Escritura.
  - [ ] Vuelve a la `redirect_uri` con `code`, `state` e `iss`; el token lleva solo A y el nivel elegido.
- **Cubre tareas**: T-65

### E2E-04 — CA-40, CA-41 · Código de dispositivo
- **Objetivo**: aprobar un proceso sin navegador.
- **Pasos**: el cliente pide `/oauth/device_authorization`; abrir `/app/device`; escribir el código; aprobar.
- **Aserciones**:
  - [ ] La página avisa de aprobar solo códigos propios y muestra el cliente.
  - [ ] Tras cinco códigos erróneos en 15 min, 429.
  - [ ] El sondeo siguiente devuelve el token.
- **Cubre tareas**: T-68

### E2E-05 — CA-42, CA-43, CA-45 · Aplicaciones conectadas y token de CI
- **Objetivo**: listar, emitir, rotar y revocar credenciales propias.
- **Pasos**: emitir un token de CI de 90 días; abrir «Aplicaciones conectadas»; revocar uno con confirmación.
- **Aserciones**:
  - [ ] El token se muestra una vez; cada fila con cliente, tipo, proyectos, nivel y fechas; las heredadas marcadas.
  - [ ] Tras revocar, la petición siguiente con él recibe 401.
  - [ ] Un usuario no ve credenciales ajenas; el admin global sí.
- **Cubre tareas**: T-70

### E2E-06 — CA-10, CA-11, CA-12, CA-66 · Proyecto › Compartir
- **Objetivo**: crear un proyecto y compartirlo sin escalar permisos.
- **Pasos**: crear proyecto; buscar un correo exacto; compartir con Lectura, subir a Lectura y escritura, quitar, transferir.
- **Aserciones**:
  - [ ] El miembro recibe exactamente los permisos del nivel; nunca `admin`.
  - [ ] Quitar al propietario se rechaza; transferir da `admin` al nuevo.
- **Cubre tareas**: T-91

### E2E-07 — CA-58, CA-59 · Inicio y avisos
- **Pasos**: abrir el portal sin ruta con el fixture de avisos de CA-59.
- **Aserciones**:
  - [ ] Inicio es la vista por defecto; cada aviso con su botón y confirmación cuando actúa.
  - [ ] Sin avisos, el bloque no aparece; nunca un aviso de un proyecto sin `read`.
- **Cubre tareas**: T-89

### E2E-08 — CA-60 · Menú de siete entradas y redirecciones
- **Pasos**: recorrer el menú; abrir cada `?view=` antiguo de DC-11.
- **Aserciones**:
  - [ ] Inicio, Buscar, Memoria, Trabajo, Sesiones, Proyecto y Diagnóstico, en ese orden; Diagnóstico solo para el admin global.
  - [ ] Cada vista antigua redirige a su casa nueva con `replaceState`.
- **Cubre tareas**: T-88

### E2E-09 — CA-61 · Ficha de memoria única
- **Pasos**: abrir la misma memoria desde Memoria, Buscar, Sesiones e Inicio; Validar.
- **Aserciones**:
  - [ ] Es la misma ficha, con historial v3 · v2 · v1; Validar crea la versión siguiente.
  - [ ] No ofrece acciones sin permiso.
- **Cubre tareas**: T-89

### E2E-10 — CA-69, CA-71 · Mapa con relaciones
- **Pasos**: abrir Buscar › Ver como mapa con el fixture de aristas; filtrar por tipo.
- **Aserciones**:
  - [ ] Ninguna memoria con relación aparece aislada; los predicados estructurales tienen estilo propio.
  - [ ] El aviso de proyección aparece si el proyecto no proyecta hechos.
- **Cubre tareas**: T-86

### E2E-11 — CA-08 · Mejoras P3 del portal
- **Pasos**: recorrer las seis mejoras de CA-08.
- **Aserciones**:
  - [ ] Ningún UUID suelto en sesiones, agentes ni «Última edición».
  - [ ] «Conectar un agente» sin clave; importar reglas con vista previa; archivar una lista no borra filas.
- **Cubre tareas**: T-91, T-92

## Manuales (M — para una persona)

### M-01 — CA-55 · Ensayo con Google real y los tres clientes
- **Requiere**: OK del usuario y su cliente OAuth de Google de prueba (T-99); instancia aislada, nunca el despliegue.
- **Pasos**: registrar Claude Code, Codex y OpenCode sin cabecera; completar el flujo; llamar a `context`; revocar en el portal; reconectar; obtener un token por dispositivo; `kairos-mem login`.
- **Resultado esperado**: versiones y resultado de cada cliente en el ledger; un cliente que falla queda como hallazgo con su causa.
- **Cubre tareas**: T-102

### M-02 — CA-75 · Instalación limpia de `kairos-mem`
- **Requiere**: OK del usuario; perfiles limpios de los tres clientes.
- **Pasos**: instalar solo `kairos-mem`; login, captura y búsqueda; repetir en Claude Code con custom-agents desde `daycry`.
- **Resultado esperado**: todo correcto sin custom-agents; con él, dependencia resuelta y un solo dueño de la captura.
- **Cubre tareas**: T-80

### M-03 — CA-68 · Manual frente al portal
- **Pasos**: leer `docs/manual.md` con el portal del arnés abierto.
- **Resultado esperado**: cada entrada del menú tiene su sección y ninguna menciona Observaciones como vista.
- **Cubre tareas**: T-94

## Fuera de este plan de pruebas

Contratos, servidor, `kairos-mcp` y `kairos-mem` se verifican con sus suites (campo `Verificación` de cada tarea). Los bloques API-xx y A11Y-xx no se incluyen: los endpoints tienen su `test_*.py` y el usuario no ha pedido auditoría de accesibilidad.

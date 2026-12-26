# Plan de pruebas — memory-learning, entregas 1 y 2

| | |
|---|---|
| **Estado** | borrador |
| **Plan** | [`improvement-plan.md`](improvement-plan.md) |
| **URL local** | la del portal que levanta `mp/tests/e2e_fixture.py`, con PostgreSQL aislado |

Los E2E son flujos de `server/memory_platform/tests/e2e_portal.py` y corren en GitHub con `e2e.yml`. Lo que se prueba sin navegador está en la `Verificación` de cada tarea.

## Automáticos (E2E)

### E2E-01 — Copiar un contexto con presupuesto
- **Objetivo**: el presupuesto elegido se respeta y se entiende.
- **Precondiciones**: proyecto con memorias recientes, validadas y otras.
- **Pasos**:
  1. Abrir «Contexto», escribir una consulta y elegir 800 tokens.
  2. Pulsar «Copiar».
- **Aserciones**:
  - [ ] La cifra de tokens es 800 o menos y se ve el reparto.
  - [ ] Lo copiado es el texto que se ve.
- **Cubre tareas**: T-06

### E2E-02 — El uso en la ficha
- **Objetivo**: la ficha enseña las cuentas y no las cambia al abrirse.
- **Precondiciones**: una memoria con uso y otra sin medir.
- **Pasos**:
  1. Abrir las dos fichas, recargar y volver a abrir la primera.
- **Aserciones**:
  - [ ] La primera muestra sus tres cuentas; la segunda, «aún sin medir».
  - [ ] «Abierta» no sube al recargar.
- **Cubre tareas**: T-06

### E2E-03 — Resolver una propuesta
- **Objetivo**: aceptar, posponer y rechazar.
- **Precondiciones**: tres propuestas abiertas; dos personas, una de ellas sin `validate`.
- **Pasos**:
  1. Con permiso, aceptar una, posponer otra y rechazar la tercera.
  2. Sin permiso, abrir la dirección de «Revisión».
- **Aserciones**:
  - [ ] Las tres salen de la lista abierta y la aceptada deja de salir en la búsqueda.
  - [ ] Sin permiso no hay entrada en el menú y la página lo explica.
- **Cubre tareas**: T-12

### E2E-04 — Archivar y desarchivar
- **Objetivo**: lo archivado vuelve igual.
- **Precondiciones**: una memoria con dos versiones.
- **Pasos**:
  1. Archivar desde la ficha, buscarla, desarchivar desde «Revisión» y buscarla otra vez.
- **Aserciones**:
  - [ ] Desaparece y reaparece con el mismo texto y las mismas versiones.
- **Cubre tareas**: T-12

### E2E-05 — Recuperar de la papelera (si entra la decisión 1)
- **Objetivo**: recuperar lo retirado, nunca lo borrado.
- **Precondiciones**: una memoria retirada y otra borrada con `erase-text`.
- **Pasos**:
  1. Abrir la papelera, recuperar la primera y buscarla.
- **Aserciones**:
  - [ ] La retirada vuelve a la búsqueda.
  - [ ] La borrada no aparece en ningún sitio.
- **Cubre tareas**: T-13

### E2E-06 — Diagnóstico con títulos (si entra la decisión 1)
- **Objetivo**: reconocer una fila sin leer identificadores.
- **Precondiciones**: un trabajo fallido de una memoria viva y otro de una retirada.
- **Pasos**:
  1. Abrir Diagnóstico, pulsar el título del primero y desplegar los datos técnicos.
- **Aserciones**:
  - [ ] El título lleva a la ficha; el segundo dice «retirada», sin texto.
- **Cubre tareas**: T-14

## Manuales (M)

### M-01 — ¿Se entiende la tasa de uso?
- **Qué revisar**: ficha y proyecto con mucho uso, poco y ninguno, en español e inglés, y en un móvil.
- **Por qué no se automatiza**: hay que juzgar si alguien la lee como una nota de calidad.
- **Criterio de aceptación**:
  - [ ] Una persona explica qué significa «citada» sin ayuda.
- **Cubre tareas**: T-06

### M-02 — ¿Se decide sin miedo?
- **Qué revisar**: la vista «Revisión» con 0, 3 y 200 propuestas.
- **Por qué no se automatiza**: es un juicio sobre el texto y el ritmo.
- **Criterio de aceptación**:
  - [ ] Queda claro que archivar no borra y cómo se deshace.
- **Cubre tareas**: T-12

## Cobertura (tarea → escenarios)

| Tarea | Cubierta por |
|-------|--------------|
| T-06 | E2E-01, E2E-02, M-01 |
| T-12 | E2E-03, E2E-04, M-02 |
| T-13 | E2E-05 |
| T-14 | E2E-06 |

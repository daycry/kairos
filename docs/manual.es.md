[English](manual.md) · **Español**

# Manual de uso de Kairos

Para quien trabaja con el portal: consultar, guardar y revisar memoria, y gestionar proyectos y claves. No hace falta conocer el servidor. Para instalarlo lee [instalar el servidor](server-install.es.md); para preguntas sobre cuentas y permisos, la [guía de identidad](identity.es.md).

Este manual escribe los nombres tal como salen en el portal. Hay una sección por cada entrada del menú, en el mismo orden.

## Tu primera sesión

1. Si acabas de instalar el servidor, abre el portal y completa [el asistente](server-install.es.md). Si tu equipo ya usa Kairos, entra con tu cuenta de Google.
2. En **Proyecto → Captura**, rellena **Crear proyecto** con un proyecto de prueba. En **Memoria que se puede capturar** elige **Resúmenes y aprendizajes**, porque empieza desactivada, y pulsa **Crear proyecto**.
3. En **Proyecto → Conectar agente** elige tu programa y copia sus órdenes. No necesitas ninguna clave.
4. Pide al agente que guarde una decisión de ejemplo con su motivo. Abre otra sesión y pídele que la recupere con su fuente.
5. Mira el resultado en **Memoria → Memorias**.

La búsqueda funciona sin modelo de lenguaje. Las respuestas generadas son opcionales: consulta [respuestas sobre corpus](corpus-generated-answers.es.md).

## Para qué sirve

Kairos conserva contexto útil entre tareas y agentes. Permite encontrar decisiones de un proyecto, aprender de errores concretos, publicar fuentes aprobadas y comprobar de dónde sale cada resultado.

Aprender significa conservar una experiencia que pueda recuperarse más adelante. No significa que se hayan cambiado los pesos del modelo. Una nota puede ser incorrecta, estar pendiente de revisión o haber sido sustituida. Comprueba su versión, evidencia y validación antes de aplicarla.

El flujo habitual es consultar antes de actuar, trabajar sobre el proyecto, guardar un resumen pequeño de lo aprendido y comprobar que se ha procesado. Las conversaciones completas y los repositorios enteros no son la unidad recomendada de captura.

## Primer acceso

Abre la dirección que te dé el administrador. En el propio servidor es `http://127.0.0.1:5173/`; `127.0.0.1` siempre se refiere a tu propio equipo. El panel privado está en `/app/` y la documentación publicada en `/docs/`.

Pulsa **Entrar con Google** y elige la cuenta vinculada a tu usuario. Kairos no tiene contraseñas. Si la cuenta no está vinculada, el portal responde «No se pudo entrar con esa cuenta de Google»: pide acceso al administrador.

Si has recibido una invitación, abre el enlace y pulsa **Aceptar con Google**. La primera vez crea tu usuario y un proyecto personal. El enlace vale una sola vez y caduca; si el portal dice que ya no sirve, pide otro.

Una clave de agente conecta un programa. No abre el portal.

## Orientarse

| Entrada | Para qué usarla | Sus páginas |
|---|---|---|
| **Inicio** | Ver qué tienes pendiente y qué ha pasado | — |
| **Buscar** | Encontrar conocimiento antes de una tarea | Buscar, Contexto, Preguntar, Ver como mapa |
| **Memoria** | Revisar, guardar, corregir y recuperar lo retirado | Memorias, Reglas, Documentos, y Papelera si puedes escribir y leer |
| **Revisión** | Decidir qué se archiva y recuperar lo archivado. Solo si puedes validar y leer | Propuestas, Archivadas |
| **Trabajo** | Seguir las listas de tareas de los agentes | Equipo, Mías |
| **Sesiones** | Ver qué hizo cada agente | — |
| **Proyecto** | Decidir qué se guarda, quién entra y cómo se conectan los agentes | Captura, Compartir, Claves, Conectar agente |
| **Diagnóstico** | Cuidar del servidor. Solo para el administrador global | Operaciones, Entregas, Eventos, Usuarios, Salud |

**Mi cuenta** y **Salir** están arriba. En una pantalla pequeña, **Menú** abre la barra lateral.

Las direcciones que guardaste del menú anterior siguen valiendo: cada una abre la página que la sustituye, con su proyecto y su categoría.

### Elegir el proyecto y la categoría

Cada proyecto es un espacio de memoria con sus propios permisos. Elige uno en la barra lateral, o **Todos los proyectos autorizados**. **Filtrar proyectos** acorta la lista de nombres; no busca dentro del contenido.

Abre un proyecto para ver sus categorías, por ejemplo `backend` o `despliegue`. Salen del propio contenido: aparece una cuando guardas una memoria o publicas un documento con ella. Escríbelas siempre igual, porque `Backend` y `backend` son distintas. **Todo el proyecto** quita la categoría. Las categorías se cargan la primera vez que despliegas un proyecto o el filtro **Categoría y etiquetas**, o al pulsar **Ver categorías**. Si tienes más de 100 proyectos, la barra muestra los 100 primeros y dice cuántos son en total. Las etiquetas son otra cosa: un elemento tiene una categoría y varias etiquetas.

| Control | Qué abarca |
|---|---|
| Proyecto de la barra | Lo que consulta cada página |
| Categoría de la barra | Búsquedas, mapa, listas, trabajo y selecciones nuevas de memorias. Inicio resume el proyecto entero |
| Filtro de texto de una lista | Solo los elementos ya cargados. **Cargar más** trae los siguientes |

Las listas y el trabajo admiten hasta 20 proyectos a la vez. Si tienes más, elige uno. **Buscar**, **Contexto** y el mapa también miran en 20 como mucho, y te dejan [elegir en cuáles](#buscar-1).

Con un proyecto elegido, una barra sigue su actividad. **Hay actividad nueva** viene con **Actualizar vista**. Lo que haces tú en esa página no sale como nuevo. **Puede haber actividad nueva** quiere decir que la barra ha tardado en conectar. Si se corta la conexión, pulsa **Reconectar actividad**. Una pestaña que dejas de ver suelta la actividad a los 10 segundos, para que la tengan las que usas, y al volver sigue donde estaba.

Si haces demasiadas peticiones seguidas, el servidor pide esperar. Las listas, la búsqueda, el mapa, las fichas e Inicio cuentan el tiempo que queda y lo vuelven a intentar solos una vez; si no sale, decides tú. Lo que guardas nunca se envía otra vez solo.

**Atrás** y **Adelante** del navegador cierran la ventana que tengas abierta y cambian de página. Si en ella hay algo escrito o elegido sin guardar, no te mueves: guárdalo, o cierra la ventana para descartarlo. Al salir del portal, el navegador te pregunta si en una ventana queda algo sin guardar, o si algo que has enviado, también desde un formulario de la página, sigue en camino o sin confirmar. Lo que solo has escrito en un formulario de la página, como **Crear proyecto**, se pierde sin aviso al cambiar de página o al salir.

### Lo que puedes hacer depende de tus permisos

Solo ves los botones que puedes usar en ese proyecto. Si falta uno, pide ese permiso a quien administre el proyecto. No lo rodees con la clave de un administrador.

| Permiso | Qué permite |
|---|---|
| `read` | Consultar el proyecto y sus fuentes |
| `write` | Guardar, corregir y retirar memorias, guardar tareas, reintentar trabajos |
| `publish` | Publicar y retirar documentos. Publicar necesita además `validate` |
| `validate` | Validar memorias, y corregir o retirar las validadas (con `write`). Archivar, desarchivar y decidir en [Revisión](#revisión) |
| `admin` | Decidir la captura, compartir el proyecto y crear tokens |

El administrador global tiene todos los permisos en todos los proyectos, y además Diagnóstico: usuarios, invitaciones, operaciones y estado del servidor.

El portal se puede usar con el teclado: Tab y Mayús + Tab para moverte, la barra espaciadora para las casillas, Intro para un botón y Esc para salir de un diálogo sin confirmar.

## Inicio

El portal se abre aquí. Resume el proyecto elegido, o todos los tuyos. Necesitas `read`; sin él, la página lo dice.

- **¿Qué necesitas saber?** busca directamente.
- **Avisos** vienen con su botón. Hablan de trabajos fallidos, resultados sin confirmar, un proyecto con la captura desactivada, hechos que se guardan pero no se dibujan, un token que caduca en menos de 7 días y un token sin usar desde hace 45 días.
- **Pendiente de ti** enseña las tareas que necesitan una respuesta y, si puedes validar, las memorias que nadie ha validado. **Revisar una a una** las abre seguidas.
- **Desde tu última visita** dice qué dejó cada agente desde que estuviste aquí. También puedes ver las últimas **24 h** o **7 d**. Volver tras más de media hora cuenta como otra visita; recargar la página, no. La fecha se guarda en tu navegador, para cada cuenta: en otro navegador, o si bloquea los datos de los sitios, empieza por 24 h. **Ver sesiones** abre aquellas en las que trabajó ese agente.
- **Trabajo en curso** enseña las tareas que alguien ha empezado.
- **Accesos rápidos** te lleva a preparar contexto, revisar el trabajo, ver las sesiones o conectar un agente, y a [Revisión](#revisión) si puedes revisar.

Si el proyecto está vacío, **Primeros pasos** te dice por dónde empezar. Si alguien te ofrece un proyecto, **Ver la oferta** te lleva a ella.

**Trabajos fallidos.** Con `write` puedes pulsar **Ver la causa**, corregirla y pulsar **Reintentar**. El administrador global los revisa en Diagnóstico. Si un trabajo no tiene resultado, pulsa **Conciliar resultado**: comprueba el destino antes de volver a enviar nada. Cada pulsación atiende hasta 50 trabajos; si dice **Quedan más: vuelve a pulsar para seguir**, pulsa otra vez.

## Buscar

Necesitas `read`. Lo que escribes en **Buscar** te acompaña a **Contexto**.

### Buscar

1. Escribe una pregunta concreta en **¿Qué necesitas resolver?** Por ejemplo: «¿Qué comprobaciones debemos hacer antes de desplegar el backend?».
2. Elige las capas: **Memoria**, **Documentos** y **Hechos y relaciones**.
3. Si quieres, acota en **Categoría y etiquetas**. La categoría se elige entre las que tienen tus proyectos. **Limpiar filtros** los quita.
4. Si buscas algo de una época, pon **Desde** y **Hasta**. Los dos días entran enteros, en tu hora. Los documentos no tienen fecha, así que no salen con este filtro.
5. Pulsa **Buscar**. Recibes hasta 20 resultados, cada uno con el trozo donde aparece lo que buscas, marcado, y su fecha. Abre un título para ver la ficha entera.
6. **Ver más** añade otros debajo, hasta 100 en total. Los que ya veías no se mueven.

**Si tienes más de 20 proyectos** y ninguno elegido en la barra, se busca en 20: los de actividad más reciente. Abre **Buscas en 20 de…** para elegir otros. Tu elección vale también para **Contexto** y el mapa, hasta que recargues la página.

Qué puedes esperar de la búsqueda:

- **Español e inglés, con o sin tildes.** `configuración` y `configuracion`, o un plural, encuentran lo mismo. No hace falta escribir en el idioma del documento.
- **Errores al teclear.** Si hay pocos resultados exactos, el servidor añade detrás títulos parecidos: `ERR4471` encuentra `ERR-4471`. Compruébalos antes de fiarte.
- **Textos largos.** Se indexa el texto entero por fragmentos, y el resultado enseña el que coincide. Si no hay ninguna palabra marcada, ha salido por su significado, porque su título se parece o porque coincide en otro campo, como la corrección. Un documento recién publicado se encuentra por su primera parte hasta que termina su trabajo.
- **Resultados parciales.** «Resultados parciales» quiere decir que una capa no ha respondido. El resto vale; repite más tarde si necesitas esa capa.
- **El orden no es la verdad.** Lo validado se prefiere ligeramente, pero un resultado que encaja mejor y está sin validar puede ir antes.

Un resultado vacío no demuestra que el conocimiento no exista. Revisa el proyecto, las capas y los filtros, y prueba palabras que aparezcan en la fuente.

### Contexto

**Preparar contexto para la tarea** devuelve un texto de hasta 12.000 caracteres, con la procedencia de cada parte, listo para dárselo a un agente: **Copiar** lo lleva al portapapeles. Si el navegador no lo permite, como en una dirección sin HTTPS, el texto queda seleccionado para que lo copies tú. Lee sus avisos: dicen si una capa no respondió o si algo no cabía. Es una selección, no una garantía de que esté todo lo relevante.

**Cuánto puede ocupar** pone un límite: 1000 (el que recomendamos), 2000, 4000 u 8000 tokens. En lugar de textos enteros recibes una lista corta, con una línea por memoria, de lo **reciente**, lo **validado** y lo **relevante** para tu tarea. El agente abre en Kairos lo que necesite. La página dice cuántos tokens ocupa la respuesta entera, con los avisos que recibe un agente; cuántos ocupa lo que copias, que es menos, y cómo se reparten; y si algo no ha cabido. Son estimaciones.

### Preguntar

Un modelo de lenguaje responde con citas, solo a partir de las memorias que selecciones. El servidor necesita tener las respuestas activadas ([Salud](#salud)), y tú necesitas `write`.

1. Elige un solo proyecto en la barra lateral.
2. Abre **Crear una selección de memorias**, ponle nombre y, si quieres, palabras de búsqueda y etiquetas. **Crear selección** toma hasta 500 memorias vigentes. La categoría de la barra la acota. Cada persona tiene sus propias selecciones.
3. Pulsa **Preparar corpus**. Fija qué versiones se usan, y no llama al modelo.
4. Escribe la pregunta y pulsa **Enviar al modelo**. Esto sí lo llama, y puede tener coste.
5. Revisa la respuesta y sus citas. Siempre está **Sin validar**: que una cita exista no quiere decir que se haya entendido bien.

Si la respuesta se pierde, pulsa **Comprobar consulta pendiente** en vez de enviarla otra vez. **Nueva conversación** empieza de cero. Si una fuente cambia o se retira, pulsa **Actualizar selección de fuentes** y prepara el corpus de nuevo. Si se fuera a perder más de la mitad de las fuentes, el portal lo rechaza: crea otro corpus, o pide a un agente que use `rebuild_corpus` con `force`. Si no hay evidencia suficiente, la respuesta lo dice. Los límites están en [respuestas sobre corpus](corpus-generated-answers.es.md).

### Ver como mapa

El mapa dibuja memorias, documentos y entidades con sus relaciones, a partir de 100 elementos como mucho. Escribe en **Buscar en el mapa** y pulsa **Aplicar al mapa** para otra selección. En el mismo formulario, **Contenido del mapa** elige los tipos de datos y **Etiquetas del mapa** deja solo algunas etiquetas. **Actualizar mapa** lo carga otra vez y **Centrar mapa** ajusta el encuadre. Arrastra el fondo para girarlo, usa la rueda para acercarte y el botón derecho para moverlo. Señala un elemento para resaltar sus relaciones. **Usar vista de lista** enseña lo mismo sin 3D: va mejor con teclado, en pantallas pequeñas o en equipos lentos.

Las líneas salen de los datos con los que se guardó cada memoria, sin modelo de lenguaje:

| Relación | Qué une | De dónde sale |
|---|---|---|
| Sustituye a | Una memoria y la anterior a la que corrige | La corrección |
| Se apoya en un documento | Una memoria y un documento publicado | Las referencias `documental:` de su evidencia |
| Menciona | Una memoria y las entidades de sus hechos | Los hechos de la memoria |
| Trabajo | Dos entidades, con un predicado de la [lista cerrada](integration.es.md#predicados-estructurales-versión-1) (`toca`, `tiene_tarea`…) | Los hechos de la memoria |
| Hechos | Dos entidades, con cualquier otro predicado | Los hechos de la memoria |
| Sesión | Una memoria y la sesión en que se guardó | La sesión |
| Iniciativa y Artefacto | Una memoria y lo que nombran sus etiquetas | Las etiquetas `iniciativa:` y `artefacto:` |

**Relaciones que se muestran** oculta cada tipo o lo recupera. **Menciona**, **Trabajo** y **Hechos** solo aparecen en proyectos que [conservan hechos y relaciones](#captura). Pulsa una memoria o un documento para abrir su ficha; una entidad no tiene, así que abre la evidencia de una de sus relaciones.

Los números del mapa cuentan lo dibujado, no el proyecto entero. Los colores solo distinguen las categorías. Dos elementos que se ven cerca no están relacionados si no los une una línea.

## Memoria

Lo que conserva el proyecto. El filtro de estas listas solo mira los elementos cargados; para buscar en todo, usa Buscar.

### Memorias

Notas, aprendizajes, correcciones y resúmenes de sesión vigentes. **Validación** los filtra en el servidor: Todas, Sin validar, Observadas o Validadas. «8 elementos visibles · 50 cargados · hay más páginas» quiere decir 8 que coinciden con tu texto, de 50 cargados, y que quedan más por cargar.

**La ficha de una memoria** es la misma desde todas las páginas:

- Su estado, tipo, versión, categoría y etiquetas, y su contenido y evidencia.
- **Origen**: el agente, la sesión, las fechas y la fuente. La fuente es texto, nunca un enlace: cópiala si te fías.
- **Historial**: sus versiones anteriores, a cuál sustituye y cuál la sustituye.
- **Uso**: cuánto les sirve a los agentes, para decidir si la conservas o la corriges.

| Uso | Qué cuenta |
|---|---|
| Entregada | Veces que un agente la recibió en su contexto |
| Citada | Veces que la nombró en su respuesta. Es un mínimo: puede usarla sin nombrarla |
| Abierta | Veces que pidió el texto entero. Lo que abres en el portal no cuenta |

Lo entregado y lo citado lo envía el programa del agente. De lo abierto, Kairos cuenta las veces que se le pide, una por credencial y día; el programa del agente puede sumar las suyas. **Aún sin medir** quiere decir que ningún programa ha enviado entregas ni citas de esa memoria, no que nadie la use.

| Estado | Cómo interpretarlo |
|---|---|
| Sin validar (`unverified`) | Nadie la ha comprobado todavía |
| Observado (`observed`) | Algo que ocurrió; no es una regla aprobada |
| Validado (`validated`) | Una persona la validó, con evidencia |
| Sustituido (`superseded`) | Mira la versión o la corrección que la sustituye |

**Guardar una memoria.** Necesitas `write`, y la captura activada en el proyecto. Pulsa **+ Nueva memoria**, comprueba el proyecto elegido, escribe un título descriptivo y el contenido, con el caso en el que sirve, y pulsa **Guardar memoria**. No hace falta nada más. Si tienes una categoría elegida en la barra lateral, la memoria se guarda con ella; puedes cambiarla en **Avanzado**.

El resto está en **Avanzado**, ya relleno, por si quieres precisar:

- El tipo. Un aprendizaje y una corrección necesitan además el problema y la corrección.
- La sesión de origen (si no pones otra, la tuya de hoy, como `portal-ana-2026-12-25`) y el agente o autor (tú).
- La evidencia, una referencia por línea. El estado **Validado** la exige, y también el permiso `validate`.
- La categoría, las etiquetas (una por línea) y la referencia de origen.
- **Memoria que corrige.** Escribe algo de la memoria anterior, pulsa **Buscar memoria** y elígela. La nueva la sustituye. Necesitas `read`; si la anterior está validada, también `validate`.

Un buen ejemplo. Título: «Comprobar el resultado de una entrega antes de reintentar». Problema: «La conexión expiró después de enviar». Corrección: «Consultar el recibo antes de repetir». Evidencia: «Prueba de conciliación». Es más fácil de reutilizar que una conversación entera.

No escribas contraseñas, claves ni datos personales. El servidor oculta los secretos que reconoce y los fragmentos `<private>…</private>`, pero no los reconoce todos.

Si se pierde la respuesta, pulsa **Reintentar el mismo envío**: no crea una copia.

**Validar, corregir y retirar.** Los botones están en la ficha. Necesitan `write`; para validar, o para cambiar una memoria validada, también `validate`. Con la captura desactivada solo puedes retirar, y [archivar](#revisión).

- **Validar** pide evidencia solo si la memoria no tiene ninguna.
- **Corregir** guarda la versión siguiente. Si alguien cambió la memoria mientras tanto, ves la versión nueva y conservas lo que escribiste.
- **Retirar** la quita de las listas y de las búsquedas, pero no borra su texto. Quien lee el proyecto sigue viendo sus versiones en el historial de cambios, y quien escribe puede recuperarla desde la [papelera](#papelera). Para borrarla de forma definitiva, pídelo a un administrador ([`erase-text`](operations-erase.es.md)).

Si Kairos extrajo otras memorias de esta, el portal te avisa antes de retirarlas también. Cuando llegas desde **Revisar una a una**, tras cada decisión se abre la siguiente, y la ficha dice cuántas quedan.

### Reglas

Guías del proyecto que los agentes deberían seguir, por ejemplo «Toda migración es aditiva». Una regla es una memoria con la etiqueta `kairos:rule`, con la misma ficha y los mismos botones. **+ Nueva regla** crea una. El servidor no ejecuta su contenido.

**Trae las reglas que ya tienes.** Con `write` y la captura activada, pulsa **Importar reglas**:

1. Elige un fichero Markdown o de texto, como `CLAUDE.md`, o pega el texto. Hasta 256 KiB.
2. Pulsa **Ver las reglas**. Cada punto de una lista es una regla; un apartado sin lista también es una. Hasta 100.
3. Desmarca las que no quieras. Las que ya están guardadas no se repiten.
4. Pulsa **Guardar**. Quedan **Sin validar**: revísalas antes de fiarte.

### Documentos

Los documentos publicados vigentes, por título. Son fuentes aprobadas, aparte de las notas de las sesiones.

**Publicar documento** necesita `publish` y `validate`. Indica el título, el contenido, dónde está el original y la evidencia de su aprobación. No publiques borradores como si estuvieran aprobados. Si se pierde la respuesta, **Reintentar la misma publicación** no crea una copia.

Para quitar uno, ábrelo y pulsa **Retirar este documento**. Un documento retirado no va a la papelera: para que vuelva, publícalo otra vez. Para automatizar la publicación, lee [integración](integration.es.md).

### Papelera

Lo que alguien retiró de un proyecto, desde el portal, un agente o `kairos-mem`. La pestaña sale si puedes escribir y leer (`write` y `read`) en algún proyecto. Con varios proyectos, elige uno en **Proyecto**.

| Qué haces | Qué pasa | Cómo vuelve |
|---|---|---|
| **Archivar** (lo que ya no hace falta) | Deja de salir en las búsquedas, el contexto y las listas | Quien puede validar la desarchiva en [Revisión](#revisión) o desde su ficha |
| **Retirar** (lo que no debe usarse) | Deja de salir en las listas y en las búsquedas. Su texto no se borra | Quien puede escribir la recupera desde la papelera |
| **Borrar para siempre** ([`erase-text`](operations-erase.es.md), solo un administrador) | Se quita el texto | No vuelve, y no aparece en la papelera |

Lo retirado se guarda sin plazo. Cada fila dice el título, cuándo se retiró, su estado de validación y, si Kairos la sacó de otra memoria, **extraída**. La lista no enseña el texto.

**Recuperar** pide confirmación y dice qué vuelve. La memoria vuelve como versión nueva, con el texto que tenía al retirarla; su ficha dice de qué versión se recuperó. Lo que Kairos extrajo de ella vuelve con ella. Si no puede volver, sale la casilla **Volver a extraer**: se le pide a Kairos que extraiga otra vez, si el servidor tiene la extracción encendida.

| Lo que dice la fila | Qué hacer |
|---|---|
| Recuperada | Con **Abrir su ficha** la lees. Si estaba archivada, sigue archivada |
| Falta permiso para validar | Estaba validada, o lo está algo que se extrajo de ella: que la recupere alguien que valide |
| La captura está desactivada | Actívala en [Captura](#captura) |
| Ha cambiado mientras la mirabas | La lista se vuelve a leer: compruébala y repite si quieres |
| La memoria de la que se extrajo no está | Si sigue en la papelera, recupérala antes. Si no, esta no se puede recuperar |
| La memoria de la que se extrajo ha cambiado desde entonces | Esta ya no puede volver |
| El filtro de secretos encuentra algo | No puede volver. Guarda lo que necesites en una memoria nueva, sin ese dato, y pide que borren esta |
| Ya no está en la papelera | No se dice por qué |
| No se ha podido confirmar | Se perdió la respuesta: puede que sí se haya recuperado. Repetir la misma recuperación no crea otra copia |

Ninguna recuperación se repite sola.

**Los equipos con `kairos-mem`.** Hasta `kairos-mem` 1.11, una memoria recuperada sigue oculta en los equipos donde ya se había visto retirada; desde la 1.12.0 vuelve sola. Lo que alguien olvidó allí con `memory forget` no vuelve a ese equipo en ninguna versión.

## Revisión

Lo que lleva tiempo sin usarse, y lo que ya está archivado. La entrada del menú sale si puedes validar y leer (`validate` y `read`) en algún proyecto; para decidir, archivar y desarchivar basta `validate`. Con varios proyectos, elige uno en **Proyecto**.

**Archivar no borra.** La memoria deja de salir en las búsquedas, el contexto, las listas, el mapa y los recuentos, y conserva su texto, sus versiones y sus relaciones. La desarchivas cuando quieras. Se archiva desde su ficha, con **Archivar**, o aceptando una propuesta.

### Propuestas

Una vez al día Kairos busca memorias que nadie citó ni abrió en el plazo de la instalación (180 días si nadie lo ha cambiado). Nunca archiva por su cuenta. Cada una dice por qué está ahí:

| Botón | Qué pasa |
|---|---|
| **Archivar** | Se archiva |
| **Sigue valiendo** | Sale en las memorias validadas: se queda como está, no se archiva y no se vuelve a proponer en el doble del plazo |
| **Posponer 30 días** | Vuelve pasado ese tiempo, si nadie la ha usado |
| **No archivar** | No se toca y no se vuelve a proponer en el doble del plazo |

Para leerla antes de decidir, pulsa **Leer la memoria**. Cómo ha ido cada decisión se dice en su tarjeta o arriba de la lista. Si ya se había decidido, o la memoria se ha validado o citado desde que se propuso, el portal lo dice y no repite tu decisión. Haz lo mismo si se pierde la respuesta: mira la lista antes de repetir.

**Con las propuestas apagadas** (plazo 0) no se ofrece **Posponer**, porque nada devolvería lo pospuesto. Lo que se pospuso antes de apagarlas no vuelve a la lista hasta que se enciendan otra vez; mientras tanto puedes archivarlo desde su ficha.

Si la lista está vacía, la página dice desde cuándo se mide el uso y el plazo de este servidor. Con las propuestas apagadas lo dice, se puede seguir archivando a mano y lo ya propuesto se sigue decidiendo. Un proyecto solo recibe propuestas cuando sus agentes llevan enviando lo que reciben y citan más que el plazo, en 30 días distintos de él y en los últimos 30. Hasta entonces dice **Este proyecto aún no se mide** o **No hay nada que decidir**.

### Archivadas

Todo lo archivado del proyecto. **Desarchivar** lo devuelve a las búsquedas y al contexto con el mismo texto y las mismas versiones, y no se propone archivarlo en un tiempo.

Una aplicación conectada con Google con el nivel `write` tiene `validate`: **un agente conectado así puede archivar**. Cada decisión queda en la auditoría con su autor. La API está en [integración](integration.es.md#archivar-lo-que-nadie-usa).

## Trabajo

Las listas de tareas que guardan los agentes, para seguir otro día o en otro equipo. Necesitas `read`. Las listas no dicen qué agentes están conectados.

Busca por proyecto, lista, descripción o responsable, y elige un estado: Por empezar, En curso, Necesita tu atención, Finalizado o Archivadas. **Actualizar trabajo** vuelve a consultar el servidor. **Ver tareas y detalles** abre una lista.

Con `write` y la captura activada puedes:

- Terminar una tarea con **Completar**. Si se pierde la respuesta, pulsa **Reintentar confirmación** antes que nada.
- Añadir una tarea en **Guardar una tarea**: la lista, la tarea y, si quieres, una descripción y un responsable. Si la lista no existe, se crea.

**Archivar una lista.** Cuando ya no la necesites, pulsa **Archivar**. Sale de la página y de las lecturas de los agentes, y no se borra nada. Está en **Archivadas**, con **Recuperar**. Una tarea nueva también la recupera. Necesitas `write`; funciona con la captura desactivada.

### Equipo

Las listas que ve cualquiera con `read` en el proyecto. **Última edición** dice quién cambió la lista por última vez y con qué: el portal, una aplicación, un token o una clave. El nombre de esa aplicación, token o clave solo lo ven su dueño y quien administra el proyecto. Si dos personas cambian la misma versión, se avisa a la segunda y no se pisa nada.

### Mías

Tus listas privadas: solo las ves tú, y los agentes que entran con tu cuenta. Cómo guardan los agentes unas y otras está en [observaciones y trabajo en equipo](extended-workflows.es.md).

## Sesiones

Qué hizo cada agente en cada sesión y qué dejó guardado. Necesitas `read`. Una sesión se reconoce por su título, su iniciativa, su agente y sus fechas. Es un registro de lo que pasó, no una señal de que un agente esté conectado, y no quiere decir que se guardara la conversación.

- **Ver resumen** enseña sus memorias, tareas, herramientas y los documentos que cita.
- **Ver memoria de esta sesión** abre todas sus memorias vigentes.
- **Ver entregas** enseña qué se recibió y cuándo.

El cuadro de texto busca entre las sesiones cargadas. Para ver todas las de un agente, usa **Ver sesiones** en Inicio; **Ver todas las sesiones** vuelve atrás.

## Proyecto

Solo ves las páginas que te sirven. Con un proyecto elegido en la barra lateral, tratan siempre de ese.

### Captura

**Crea un proyecto** en **Crear proyecto**. El identificador lleva minúsculas, números, guiones y guiones bajos, y no cambia. Es único en todo el servidor, no solo entre tus proyectos: si alguien ya lo usa, Kairos te pide otro. **No pongas en él nada confidencial**, como el nombre de un cliente. El servidor puede limitar cuántos proyectos tiene cada persona. Elige ahí mismo qué se guarda, con las opciones de la tabla. Si dejas la captura **Desactivada**, los agentes no pueden guardar nada en el proyecto hasta que la actives. Si la conexión falla a mitad, el portal te dice cómo ha quedado, también si ya estás en otra página.

**Decide qué se guarda.** Quien tiene `admin` lo elige en **Política de captura** y pulsa **Guardar política**:

| Opción | Qué guarda |
|---|---|
| Desactivada (`off`) | Ninguna memoria ni tarea nueva, tampoco las que escriba una persona. Los documentos se pueden publicar igual |
| Resúmenes y aprendizajes (`summary`) | Resúmenes, decisiones y aprendizajes. Es la recomendada |
| Contenido completo (`full`) | También el contenido entero. Pide tu consentimiento explícito, y cada cliente tiene que aceptarlo también |

**Conservar hechos y relaciones de los nuevos eventos** los dibuja en el mapa. Si el servidor no extrae hechos por su cuenta, la página lo dice. Si algo se quedó sin extraer, **Extraer ahora** lo hace.

**Uso de la memoria** resume los últimos 30 días del proyecto elegido: qué porcentaje suponen las citas sobre las entregas, y cuántas memorias distintas citaron o abrieron los agentes. El porcentaje es un mínimo, no una nota de calidad. No sale si no consta ninguna entrega o si hay más citas que entregas: un agente también cita lo que encuentra buscando. Si dice **Aún sin medir**, ningún programa ha enviado entregas ni citas.

Cambiar la política no borra nada ni instala nada en los agentes. Si no administras el proyecto, ves qué se guarda, tu propio acceso y **Salir del proyecto**.

### Compartir

Para quien tiene `admin` en el proyecto y para quien recibe una oferta. **Quién puede entrar** enseña las personas y qué puede hacer cada una.

**Dar acceso.** La persona tiene que haber entrado una vez en Kairos. Si no, pide una [invitación](#usuarios) al administrador global.

1. En **Dar acceso a una persona** escribe su correo o su usuario exactos.
2. Elige el nivel: **Lectura**, **Escritura** o **Lectura y escritura**. Escribir incluye publicar y validar. Ningún nivel incluye `admin`.
3. Pulsa **Dar acceso**.

**Cambiarlo o quitarlo.** Usa **Cambiar nivel** o **Quitar acceso**. Antes de confirmar, la página dice qué pierde la persona. Sus agentes también lo pierden, en la petición siguiente.

**Salir de un proyecto.** Cualquiera que no sea el propietario puede pulsar **Salir del proyecto**. Para volver, alguien tiene que darte acceso otra vez.

**Pasar el proyecto a otra persona.** Solo pueden hacerlo el propietario o el administrador global. Un proyecto personal no se puede pasar.

1. En **Pasar el proyecto a otra persona** elige a alguien que ya tenga acceso y pulsa **Ofrecer el proyecto**.
2. No cambia nada hasta que acepte. **Retirar la oferta** la anula, y quitarle el acceso también.
3. La otra persona ve la oferta en Inicio y aquí, y pulsa **Aceptar el proyecto** o **Rechazar**. Desde entonces es la propietaria. El proyecto cuenta en su límite.

### Claves

Lo que entra en el proyecto elegido: aplicaciones, tokens y claves, con sus permisos, su caducidad y su último uso. Ves lo tuyo; el administrador global, lo de todos. **Ver los de todos los proyectos** amplía la lista.

Un agente no necesita clave: usa [Conectar agente](#conectar-agente). Un **token** es para una automatización, como un proceso de CI. Necesitas `admin` en sus proyectos:

1. Abre **Crear un token para una automatización** y ponle nombre.
2. Elige solo los proyectos y el nivel que necesita, y 90, 180 o 365 días.
3. Pulsa **Crear token**. Se muestra **una sola vez**: cópialo con **Copiar token** y guárdalo en el almacén de secretos del programa.

**Cámbialo antes de que caduque.** Ajusta **Segundos que sigue valiendo la actual** y pulsa **Cambiar por un token nuevo**. Por defecto el anterior vale 24 horas más; el máximo son 7 días, y con 0 se corta al instante. **Caducidad del token nuevo** dice cuánto dura el nuevo. Las claves `mp_` de versiones anteriores se cambian igual, salvo las que pueden administrar proyectos: crea un token nuevo y revoca la clave. Una aplicación no: vuelve a conectarla.

**Corta el acceso** con **Revocar**. Vale desde la petición siguiente y no borra lo guardado.

### Conectar agente

Las órdenes para copiar, con la dirección de tu Kairos y sin clave.

1. Elige el programa: Claude Code, Codex, OpenCode 2, OpenCode 1 o Cursor.
2. Si ese equipo no tiene navegador, como un servidor, marca **Ese equipo no tiene navegador**. El programa enseña un código de 8 letras, y tú lo escribes en **Escribir el código** desde otro equipo. Aprueba solo un código que acabes de pedir tú.
3. Elige qué quieres:
   - **Que el agente consulte Kairos**: el agente usa sus herramientas cuando se lo pides.
   - **Memoria automática con kairos-mem**: además guarda las decisiones de cada sesión y se las da al agente en la siguiente. Necesita git y Node.js 20.12 o posterior.

   No todos los programas tienen las dos:

   | Programa | Consultar Kairos | Memoria automática |
   |---|---|---|
   | Claude Code, Codex | Sí | Sí |
   | OpenCode 2 | Sí, como un paso de la memoria automática | Sí |
   | OpenCode 1 | Sí | No en esta página: [`kairos-mem` 1.13.1](install.es.md#memoria-automática-con-kairos-mem) |
   | Cursor | No en esta página; antes tiene que [permitirlo](configuration.es.md#aplicaciones-oauth) quien administra el servidor | Sí |

   Sin navegador solo hay memoria automática, y nada para OpenCode 1.
4. Copia las órdenes en una terminal de ese equipo. Cuando se abra el navegador, comprueba qué programa lo pide, elige los proyectos, el nivel y durante cuánto tiempo, y pulsa **Permitir acceso**. Si usas varios proyectos con kairos-mem, márcalos todos: cada `kairos-mem login` sustituye al anterior.

Si la captura está desactivada, la página te avisa: Kairos no guardará lo que envíe el agente. Las órdenes de Cursor siguen su documentación y no están probadas en uno real. Para otro programa, copia la dirección en **Otro programa, o una automatización**. Hay más casos en [conectar un cliente](install.es.md#conectar-iniciando-sesión-sin-clave).

## Diagnóstico

Solo para el administrador global. Quien no lo es no lo ve, y encuentra en Inicio los trabajos fallidos de sus proyectos.

Cada fila de Operaciones, Entregas y Eventos lleva el **título de su memoria**, como está hoy. Púlsalo para abrir la ficha; al cerrarla sigues donde estabas. La fila dice si la memoria está **Archivada** o **Sustituida** por otra, y si la fila es de una versión anterior. De una memoria retirada o borrada solo dice **Memoria retirada o borrada**. Un documento enseña su título y va marcado como **Documento**. Los identificadores están en **Datos técnicos**, cada uno con su botón **Copiar**.

### Operaciones

Cada cosa que se guarda deja trabajos que el servidor hace después: indexarla, extraer lo que enseña. **Recibido no significa terminado.** La memoria está guardada aunque su trabajo falle.

Elige en **Estado de las operaciones**. El filtro mira todas, no solo las cargadas.

| Estado | Qué hacer |
|---|---|
| Pendiente | Esperar. Si no avanza, mira [Salud](#salud) |
| En curso | Esperar |
| Verificado | Nada: está hecho |
| Fallido | Leer la causa, corregirla y pulsar **Reintentar** |
| Por conciliar | Pulsar **Conciliar resultado**. El destino puede haberlo recibido |

**Fallidos por reintentar** deja fuera los de versiones ya sustituidas. Cada error dice su causa y, entre paréntesis, su código. Qué hacer con cada uno está en [trabajos fallidos](operations-troubleshooting.es.md#trabajos-fallidos).

### Entregas

Qué envió cada agente y cuándo, sin su contenido. Sirve para comprobar si un agente llega a Kairos.

### Eventos

Cada cambio de una memoria, en orden de tiempo. **Ver contenido** enseña lo que trajo ese evento. También en una memoria retirada o en una versión anterior, con un aviso de que es el texto que llegó entonces. De lo que un administrador borró con [`erase-text`](operations-erase.es.md) no queda texto: solo el aviso del borrado. Para el historial de una sola memoria es más cómoda su ficha.

### Usuarios

Se entra solo por invitación y con Google.

**Invitar.** En **Invitar a una persona** escribe su correo de Google, o déjalo en blanco para que el enlace valga para quien lo tenga. Elige los proyectos y qué puede hacer en cada uno, y pulsa **Crear invitación**. El enlace se muestra una vez: envíalo tú, porque Kairos no manda correos. **Invitaciones** enseña el estado de cada una y revoca las pendientes.

**Gestionar.** En **Usuarios de la instancia**:

- **Editar permisos** enseña los permisos en cada proyecto. **Guardar permisos** los sustituye todos.
- **Cerrar sesiones** obliga a la persona a entrar otra vez en todos los navegadores. **Ver sesiones** las enseña antes.
- **Deshabilitar** cierra las sesiones y corta el acceso, también el de sus agentes. **Rehabilitar** lo devuelve. No puedes deshabilitarte a ti ni al último administrador que puede entrar.

Los proyectos de una persona que se va siguen siendo suyos: [pásalos a otra](identity.es.md#transferir-la-propiedad-de-un-proyecto).

### Salud

**Cola de trabajos** dice qué espera, desde cuándo, qué ha fallado y quién está trabajando. **Comprobar ahora** vuelve a preguntar. Un proceso sin trabajo no sale en la lista; eso no quiere decir que esté parado. Debajo, **Copias y sonda** dice cómo acabaron la última copia programada y la última [sonda](operations-monitoring.es.md#sonda-de-ida-y-vuelta-y-cola), si alguna va con retraso, o que esta instalación no las tiene.

**Generación de texto** enseña en **En uso** el modelo de lenguaje que extrae aprendizajes y redacta respuestas. Buscar y guardar memoria funcionan sin él. Para cambiarlo:

1. Pulsa **Cambiar** y elige el proveedor, el modelo y para qué se usa. No hay campo para la clave: no la escribas nunca en el portal.
2. Pulsa **Pedir el cambio**. Queda **Pendiente**.
3. Copia la orden con **Copiar orden** y ejecútala en el servidor. Muestra el cambio, pide que lo confirmes y, si hace falta, pide allí la clave.
4. Kairos se reinicia solo y deja de responder alrededor de un minuto. Pulsa entonces **Actualizar**.

**Retirar el cambio** lo anula antes de aplicarlo. Los pasos del servidor están en la [guía del paquete](../packaging/standalone/README.es.md#cambiarla-después-del-alta). En el despliegue avanzado este panel es de solo lectura.

## Mi cuenta

Cualquier persona que entre al portal tiene **Mi cuenta** arriba, incluso sin proyectos. Solo ves lo tuyo.

- **Identidades vinculadas**: las cuentas de Google con las que entras.
- **Sesiones del portal**: dónde está abierta tu cuenta. **Cerrar las demás sesiones** deja solo esta.
- **Aplicaciones conectadas**: los programas que entran con tu cuenta, sus proyectos y su último uso. **Revocar** corta el acceso en la petición siguiente; lo guardado se queda. Si el nombre dice «sin verificar», lo eligió la propia aplicación.

## Rutina recomendada para agentes y personas

Antes de empezar, elige el proyecto, busca decisiones previas y abre su evidencia. Durante el trabajo, conserva referencias a las pruebas o incidencias que importan. Al terminar, guarda un resumen breve, un aprendizaje aplicable o una corrección concreta.

No envíes cada mensaje como una nota. De vez en cuando, revisa lo que está sin validar, los trabajos fallidos y las fuentes sustituidas. Publica como documentos solo lo que el proyecto haya aprobado.

## Preguntas y problemas frecuentes

| Síntoma | Qué comprobar |
|---|---|
| No aparece un proyecto | Tu acceso y el filtro de la barra lateral. Pídelo a quien lo administre |
| No aparece una categoría | Ningún elemento vigente la tiene, o hay que actualizar la lista |
| No aparece Diagnóstico | Es solo para el administrador global |
| Falta un botón | Tus permisos en ese proyecto, y si la captura está activada |
| La búsqueda no encuentra lo guardado | Proyecto, capas, categoría y etiquetas. Si se acaba de guardar, puede que su trabajo no haya terminado |
| La captura se rechaza | La política en **Proyecto → Captura** y el permiso `write` |
| Una publicación se rechaza | La evidencia, y los permisos `publish` y `validate` |
| Hubo un timeout después de enviar | Usa el botón de reintentar del formulario. No lo escribas otra vez |
| El mapa tarda o no se dibuja | Acótalo por proyecto o categoría, o usa la vista de lista |
| Preguntar no responde | El administrador tiene que activar las respuestas en **Diagnóstico → Salud** |
| No puedes entrar con Google | Usa la cuenta vinculada y una sola pestaña; ver la [guía de identidad](identity.es.md) |
| Un agente deja de entrar | Su acceso caducó o se revocó: vuelve a conectarlo, o cambia su token |

Para soporte, indica la fecha, el proyecto, la acción, el código de error y los identificadores del elemento o del trabajo. No incluyas claves, cookies ni contenido sensible. Los procedimientos técnicos están en [operación](operations.es.md).

## Límites que debes conocer

- Conectar un agente para que consulte Kairos no activa la memoria automática: esa opción se elige aparte, en **Conectar agente**.
- Con **Resúmenes y aprendizajes**, Kairos conserva metadatos técnicos y resúmenes explícitos. No lee conversaciones para inventarlos.
- El contexto, las listas y el mapa enseñan una parte. Ninguno es una exportación completa.
- Un modelo de lenguaje puede fallar o equivocarse. Lo que genera se guarda sin validar.
- Que el servidor esté sano no prueba que todo funcione. Para dar por buena una instalación, guarda algo, búscalo y ábrelo, con datos de prueba.

## Fuentes de este manual

El menú sale de [portal-routes.ts](../web/src/portal-routes.ts), y una prueba comprueba que cada entrada tiene aquí su sección. Las páginas salen de [memory-portal.ts](../web/src/memory-portal.ts) y de los paneles de [web/src](../web/src/); los estados y los límites, de [models.py](../server/memory_platform/models.py).

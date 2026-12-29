**English** · [Español](manual.es.md)

# Kairos user manual

For people who work with the portal: to look up, save and review memory, and to manage projects and keys. You do not need to know the server. To install it, read [Install the server](server-install.md); for questions about accounts and permissions, the [identity guide](identity.md).

The portal is in Spanish. This manual writes its labels as they appear, with a translation the first time. There is one section for each entry of the menu, in the same order.

## Your first session

1. If you have just installed the server, open the portal and complete [the assistant](server-install.md). If your team already uses Kairos, enter with your Google account.
2. In **Proyecto → Captura** (Project → Capture), fill in **Crear proyecto** (Create a project) with a test project. In **Memoria que se puede capturar** (Memory that can be captured) choose **Resúmenes y aprendizajes** (Summaries and learnings), because it starts off, and press **Crear proyecto**.
3. In **Proyecto → Conectar agente** (Project → Connect an agent) choose your program and copy its commands. You do not need a key.
4. Ask the agent to save a sample decision with its reason. Open another session and ask it to recover the decision with its source.
5. Look at the result in **Memoria → Memorias** (Memory → Memories).

Search works without a language model. Generated answers are optional: see [answers over a corpus](corpus-generated-answers.md).

## What it is for

Kairos keeps useful context between tasks and agents. You can find the decisions of a project, learn from specific mistakes, publish approved sources and check where each result comes from.

To learn means to keep an experience that can be recovered later. It does not mean that the weights of the model changed. A note can be wrong, wait for a review or have been replaced. Check its version, evidence and validation before you apply it.

The usual flow is: look up before you act, work on the project, save a small summary of what you learnt and check that it was processed. Whole conversations and whole repositories are not the recommended unit of capture.

## First access

Open the address that the administrator gives you. On the server itself it is `http://127.0.0.1:5173/`; `127.0.0.1` always means your own computer. The private panel is at `/app/` and the published documentation at `/docs/`.

Press **Entrar con Google** (Sign in with Google) and choose the account linked to your user. Kairos has no passwords. If the account is not linked, the portal answers «No se pudo entrar con esa cuenta de Google» (Could not sign in with that Google account): ask the administrator for access.

If you received an invitation, open the link and press **Aceptar con Google** (Accept with Google). The first time it creates your user and a personal project. The link works only once and it expires; if the portal says that it is no longer valid, ask for another one.

An agent key connects a program. It does not open the portal.

## Find your way

| Entry | What to use it for | Its pages |
|---|---|---|
| **Inicio** (Home) | See what waits for you and what has happened | — |
| **Buscar** (Search) | Find knowledge before a task | Buscar, Contexto, Preguntar, Ver como mapa |
| **Memoria** (Memory) | Review, save, correct and recover what was withdrawn | Memorias, Reglas, Documentos, and Papelera (Trash) if you can write and read |
| **Revisión** (Review) | Decide what to archive and take out what is archived. Only if you can validate and read | Propuestas, Archivadas |
| **Trabajo** (Work) | Follow the task lists of the agents | Equipo, Mías |
| **Sesiones** (Sessions) | See what each agent did | — |
| **Proyecto** (Project) | Decide what is saved, who enters and how agents connect | Captura, Compartir, Claves, Conectar agente |
| **Diagnóstico** (Diagnostics) | Look after the server. Only for the global administrator | Operaciones, Entregas, Eventos, Usuarios, Salud |

**Mi cuenta** (My account) and **Salir** (Sign out) are at the top. On a small screen, **Menú** (Menu) opens the side bar.

The addresses you saved from the earlier menu still work: each one opens the page that replaces it, with its project and its category.

### Choose the project and the category

Each project is a memory space with its own permissions. Choose one in the side bar, or **Todos los proyectos autorizados** (All the authorised projects). **Filtrar proyectos** (Filter projects) shortens the list of names; it does not look inside the content.

Open a project to see its categories, for example `backend` or `deployment`. They come from the content itself: one appears when you save a memory or publish a document with it. Write them always in the same way, because `Backend` and `backend` are different. **Todo el proyecto** (The whole project) removes the category. The categories are loaded the first time you unfold a project or the **Categoría y etiquetas** (Category and tags) filter, or when you press **Ver categorías** (See the categories). If you have more than 100 projects, the side bar shows the first 100 and says how many there are in all. Tags are another thing: an item has one category and several tags.

| Control | What it covers |
|---|---|
| Project of the side bar | What every page asks for |
| Category of the side bar | Searches, map, lists, work and new selections of memories. Inicio sums up the whole project |
| Text filter of a list | Only the items already loaded. **Cargar más** (Load more) brings the next ones |

The lists and the work accept up to 20 projects at once. If you have more, choose one. **Buscar** (Search), **Contexto** (Context) and the map also look in 20 at most, and let you [choose which ones](#buscar-search-1).

With one project chosen, a bar follows its activity. **Hay actividad nueva** (There is new activity) comes with **Actualizar vista** (Refresh the view). What you do yourself on that page is not shown as new. **Puede haber actividad nueva** (There may be new activity) means that the bar took a while to connect. If the connection drops, press **Reconectar actividad** (Reconnect the activity). A tab you stop looking at gives its activity back after 10 seconds, so that the ones you use have it, and when you come back it goes on from where it was.

If you make too many requests in a row, the server asks you to wait. The lists, the search, the map, the cards and Inicio count down the time that is left and try again by themselves once; if that fails, you decide. What you save is never sent again by itself.

**Back** and **Forward** of the browser close the window you have open and change the page. If something you wrote or chose in it is not saved, you stay: save it, or close the window to discard it. When you leave the portal, the browser asks you if a window still has something not saved, or if something you sent, also from a form of the page, is on its way or not confirmed. What you only wrote in a form of the page, such as **Crear proyecto** (Create a project), is lost without a warning when you change the page or leave.

### What you can do depends on your permissions

You only see the buttons that you can use in that project. If one is missing, ask whoever administers the project for that permission. Do not work around it with the key of an administrator.

| Permission | What it allows |
|---|---|
| `read` | Look up the project and its sources |
| `write` | Save, correct and retire memories, save tasks, retry jobs |
| `publish` | Publish and retire documents. Publishing also needs `validate` |
| `validate` | Validate memories, and correct or retire validated ones (with `write`). Archive and take out, and decide in [Revisión](#revisión-review) |
| `admin` | Decide the capture, share the project and create tokens |

The global administrator has every permission in every project, and also Diagnóstico: users, invitations, operations and the state of the server.

You can use the portal with the keyboard: Tab and Shift + Tab to move, the space bar for check boxes, Enter for a button and Esc to leave a dialog without confirming.

## Inicio (Home)

The portal opens here. It sums up the chosen project, or all of yours. You need `read`; without it, the page says so.

- **¿Qué necesitas saber?** (What do you need to know?) searches straight away.
- **Avisos** (Notices) come with their button. They tell you about failed jobs, results without confirmation, a project with capture off, facts that are kept but not drawn, a token that expires in less than 7 days and a token unused for 45 days.
- **Pendiente de ti** (Waiting for you) shows the tasks that need an answer and, if you can validate, the memories nobody has validated. **Revisar una a una** (Review one by one) opens them in a row.
- **Desde tu última visita** (Since your last visit) says what each agent left since you were here. You can also see the last **24 h** or **7 d**. Coming back after more than half an hour is another visit; loading the page again is not. The date is kept in your browser, for each account: in another browser, or if it blocks the data of the sites, it starts with 24 h. **Ver sesiones** (See sessions) opens the ones that agent worked in.
- **Trabajo en curso** (Work in progress) shows the tasks somebody has started.
- **Accesos rápidos** (Shortcuts) takes you to prepare context, review the work, see the sessions or connect an agent, and to [Revisión](#revisión-review) if you can review.

If the project is empty, **Primeros pasos** (First steps) tells you where to start. If somebody offers you a project, **Ver la oferta** (See the offer) takes you to it.

**Failed jobs.** With `write` you can press **Ver la causa** (See the cause), correct it and press **Reintentar** (Retry). The global administrator reviews them in Diagnóstico. If a job has no result, press **Conciliar resultado** (Reconcile the result): it checks the destination before it sends anything again. Each press handles up to 50 jobs; if it says **Quedan más: vuelve a pulsar para seguir** (There are more: press again to go on), press again.

## Buscar (Search)

You need `read`. What you write in **Buscar** goes with you to **Contexto**.

### Buscar (Search)

1. Write a specific question in **¿Qué necesitas resolver?** (What do you need to solve?). For example: "What must we check before we deploy the backend?".
2. Choose the layers: **Memoria** (Memory), **Documentos** (Documents) and **Hechos y relaciones** (Facts and relations).
3. If you want, narrow it in **Categoría y etiquetas** (Category and tags). You choose the category from the ones your projects have. **Limpiar filtros** (Clear the filters) removes them.
4. If you look for something of a certain time, set **Desde** (From) and **Hasta** (To). Both days are included whole, in your time. The documents have no date, so they do not come out with this filter.
5. Press **Buscar**. You get up to 20 results, each with the part where what you look for appears, marked, and its date. Open a title to see the whole record.
6. **Ver más** (See more) adds others below, up to 100 in all. The ones you already saw do not move.

**If you have more than 20 projects** and none chosen in the side bar, it looks in 20: the ones with the newest activity. Open **Buscas en 20 de…** (You search in 20 of…) to choose others. Your choice is also used by **Contexto** and the map, until you reload the page.

What you can expect from the search:

- **Spanish and English, with or without accents.** `configuración` and `configuracion`, or a plural, find the same. You do not have to write in the language of the document.
- **Typing errors.** If there are few exact results, the server adds similar titles after them: `ERR4471` finds `ERR-4471`. Check those before you trust them.
- **Long texts.** The whole text is indexed in fragments, and the result shows the one that matches. If no word is marked, it came out by its meaning, because its title looks like what you wrote, or because it matches in another field, such as the correction. A document just published is found by its first part until its job ends.
- **Partial results.** «Resultados parciales» (Partial results) means that one layer did not answer. The rest is valid; try again later if you need that layer.
- **Order is not truth.** Validated content is slightly preferred, but a better match that is not validated can come first.

An empty result does not prove that the knowledge does not exist. Review the project, the layers and the filters, and try words that appear in the source.

### Contexto (Context)

**Preparar contexto para la tarea** (Prepare context for the task) returns one text of up to 12,000 characters, with the origin of each part, ready to give to an agent: **Copiar** (Copy) takes it to the clipboard. If the browser does not allow it, as in an address without HTTPS, the text is left selected for you to copy. Read its warnings: they say whether a layer did not answer or something did not fit. It is a selection, not a guarantee that everything relevant is there.

**Cuánto puede ocupar** (How much it may take) sets a limit: 1000 (the one we suggest), 2000, 4000 or 8000 tokens. Instead of whole texts you get a short list, with one line for each memory, of what is **reciente** (recent), **validado** (validated) and **relevante** (relevant) to your task. The agent opens in Kairos what it needs. The page says how many tokens the whole answer takes, with the warnings that an agent receives; how many the text you copy takes, which is less, and how they are shared out; and whether something did not fit. They are estimates.

### Preguntar (Ask)

A language model answers with citations, only from the memories you select. The server needs the answers turned on ([Salud](#salud-health)), and you need `write`.

1. Choose one single project in the side bar.
2. Open **Crear una selección de memorias** (Create a selection of memories), give it a name and, if you want, search words and tags. **Crear selección** (Create the selection) takes up to 500 current memories. The category of the side bar narrows it. Each person has their own selections.
3. Press **Preparar corpus** (Prepare the corpus). It fixes which versions are used, and does not call the model.
4. Write the question and press **Enviar al modelo** (Send to the model). This does call it, and it may have a cost.
5. Review the answer and its citations. It is always **Sin validar** (Not validated): that a citation exists does not mean that it was well understood.

If the answer is lost, press **Comprobar consulta pendiente** (Check the pending question) instead of sending it again. **Nueva conversación** (New conversation) starts from zero. If a source changes or is retired, press **Actualizar selección de fuentes** (Refresh the selection of sources) and prepare the corpus again. If more than half of the sources would go, the portal refuses it: create another corpus, or ask an agent to use `rebuild_corpus` with `force`. If there is not enough evidence, the answer says so. The limits are in [answers over a corpus](corpus-generated-answers.md).

### Ver como mapa (See as a map)

The map draws memories, documents and entities with their relations, starting from up to 100 items. Write in **Buscar en el mapa** (Search in the map) and press **Aplicar al mapa** (Apply to the map) for another selection. In the same form, **Contenido del mapa** (Content of the map) chooses the kinds of data and **Etiquetas del mapa** (Tags of the map) keeps only some tags. **Actualizar mapa** (Refresh the map) loads it again and **Centrar mapa** (Centre the map) adjusts the frame. Drag the background to turn it, use the wheel to zoom and the right button to move it. Point at an item to highlight its relations. **Usar vista de lista** (Use the list view) shows the same without 3D: it is better with the keyboard, on small screens or on slow computers.

The lines come from the data saved with each memory, without a language model:

| Relation | What it joins | Where it comes from |
|---|---|---|
| Sustituye a (Replaces) | A memory and the earlier one it corrects | The correction |
| Se apoya en un documento (Rests on a document) | A memory and a published document | The `documental:` references of its evidence |
| Menciona (Mentions) | A memory and the entities of its facts | The facts of the memory |
| Trabajo (Work) | Two entities, with a predicate of the [closed list](integration.md#structural-predicates-version-1) (`toca`, `tiene_tarea`…) | The facts of the memory |
| Hechos (Facts) | Two entities, with any other predicate | The facts of the memory |
| Sesión (Session) | A memory and the session it was saved in | The session |
| Iniciativa (Initiative) and Artefacto (Artifact) | A memory and what its tags name | The tags `iniciativa:` and `artefacto:` |

**Relaciones que se muestran** (Relations shown) hides each kind or brings it back. **Menciona**, **Trabajo** and **Hechos** only appear in projects that [keep facts and relations](#captura-capture). Press a memory or a document to open its record; an entity has none, so open the evidence of one of its relations.

The numbers of the map count what is drawn, not the whole project. The colours only tell the categories apart. Two items that look close are not related unless a line joins them.

## Memoria (Memory)

What the project keeps. A search in these lists only looks at the loaded items; to look in everything, use Buscar.

### Memorias (Memories)

Notes, learnings, corrections and session summaries that are current. **Validación** (Validation) filters them in the server: Todas (all), Sin validar (not validated), Observadas (observed) or Validadas (validated). "8 elementos visibles · 50 cargados · hay más páginas" means 8 that match your text, out of 50 loaded, and that there are more to load.

**The card of a memory** is the same from every page:

- Its state, type, version, category and tags, and its content and evidence.
- **Origen** (Origin): the agent, the session, the dates and the source. The source is text, never a link: copy it if you trust it.
- **Historial** (History): its earlier versions, what it replaces and what replaces it.
- **Uso** (Use): how much it helps the agents, so that you can decide whether to keep it or correct it.

| Use | What it counts |
|---|---|
| Entregada (Delivered) | Times an agent received it in its context |
| Citada (Cited) | Times the agent named it in its answer. It is a minimum: an agent can use it without naming it |
| Abierta (Opened) | Times an agent asked for the whole text. What you open in the portal does not count |

The program of the agent sends what was delivered and cited. Of what was opened, Kairos counts the times it is asked for it, one for each credential and day; the program of the agent can add its own. **Aún sin medir** (Not measured yet) means that no program has sent deliveries or citations of that memory, not that nobody uses it.

| State | How to read it |
|---|---|
| Sin validar (`unverified`) | Nobody has checked it yet |
| Observado (Observed, `observed`) | Something that happened; it is not an approved rule |
| Validado (Validated, `validated`) | A person validated it, with evidence |
| Sustituido (Replaced, `superseded`) | Look at the version or the correction that replaces it |

**Save a memory.** You need `write`, and capture on in the project. Press **+ Nueva memoria** (New memory), check the project that is chosen, write a descriptive title and the content, with the case in which it is useful, and press **Guardar memoria** (Save the memory). Nothing else is needed. If a category is chosen in the side bar, the memory is saved with it; you can change it in **Avanzado** (Advanced).

The rest is in **Avanzado** (Advanced), already filled in, in case you want to be precise:

- The type. A learning and a correction also need the problem and the correction.
- The session it comes from (unless you write another one, yours of today, such as `portal-ana-2026-12-25`) and the agent or author (you).
- The evidence, one reference per line. The state **Validado** requires it, and the `validate` permission.
- The category, the tags (one per line) and the reference of origin.
- **Memoria que corrige** (Memory it corrects). Write something of the earlier memory, press **Buscar memoria** (Find a memory) and choose it. The new one replaces it. You need `read`; if the earlier one is validated, also `validate`.

A good example. Title: "Check the result of a delivery before you retry". Problem: "The connection expired after sending". Correction: "Look up the receipt before you repeat". Evidence: "Reconciliation test". It is easier to reuse than a whole conversation.

Do not write passwords, keys or personal data. The server hides the secrets that it recognises and the `<private>…</private>` fragments, but it does not recognise them all.

If the answer is lost, press **Reintentar el mismo envío** (Retry the same submission): it does not create a copy.

**Validate, correct and retire.** The buttons are on the card. They need `write`; to validate, or to change a validated memory, also `validate`. With capture off you can only retire, and [archive](#revisión-review).

- **Validar** (Validate) asks for evidence only if the memory has none.
- **Corregir** (Correct) saves the next version. If somebody changed the memory in the meantime, you see the new version and keep what you wrote.
- **Retirar** (Retire) takes it out of the lists and the searches, but deletes no text. Whoever reads the project still sees its versions in the change history, and whoever writes can recover it from the [trash](#papelera-trash). To erase it for good, ask an administrator ([`erase-text`](operations-erase.md)).

If Kairos extracted other memories from this one, the portal tells you before it retires them too. When you arrive from **Revisar una a una**, the next memory opens after each decision, and the card says how many are left.

### Reglas (Rules)

Guides of the project that agents should follow, for example "Every migration is additive". A rule is a memory with the tag `kairos:rule`, with the same card and the same buttons. **+ Nueva regla** (New rule) creates one. The server does not run its content.

**Bring the rules you already have.** With `write` and capture on, press **Importar reglas** (Import rules):

1. Choose a Markdown or text file, such as `CLAUDE.md`, or paste the text. Up to 256 KiB.
2. Press **Ver las reglas** (See the rules). Each point of a list is one rule; a section without a list is one too. Up to 100.
3. Clear the ones you do not want. The ones that are already saved are not repeated.
4. Press **Guardar** (Save). They are stored as **Sin validar**: review them before you trust them.

### Documentos (Documents)

The published documents in force, by title. They are approved sources, separate from the notes of the sessions.

**Publicar documento** (Publish a document) needs `publish` and `validate`. Give the title, the content, where the original is and the evidence of its approval. Do not publish drafts as if they were approved. If the answer is lost, **Reintentar la misma publicación** (Retry the same publication) does not create a copy.

To take one out, open it and press **Retirar este documento** (Retire this document). A withdrawn document does not go to the trash: to bring it back, publish it again. To automate the publication, read [integration](integration.md).

### Papelera (Trash)

What somebody withdrew from a project, from the portal, an agent or `kairos-mem`. The tab shows if you can write and read (`write` and `read`) in some project. With several projects, choose one in **Proyecto**.

| What you do | What happens | How it comes back |
|---|---|---|
| **Archivar** (Archive: what is no longer needed) | It stops showing in the searches, the context and the lists | Whoever can validate takes it out in [Revisión](#revisión-review) or from its card |
| **Retirar** (Retire: what must not be used) | It stops showing in the lists and the searches. Its text is not deleted | Whoever can write recovers it from the trash |
| **Erase for good** ([`erase-text`](operations-erase.md), only an administrator) | The text is removed | It does not come back, and it does not show in the trash |

What is withdrawn is kept with no time limit. Each row gives the title, when it was withdrawn, its validation state and, if Kairos took it from another memory, **extraída** (extracted). The list does not show the text.

**Recuperar** (Recover) asks you to confirm and says what comes back. The memory comes back as a new version, with the text it had when it was withdrawn; its card says which version it was recovered from. What Kairos extracted from it comes back with it. If that cannot come back, the box **Volver a extraer** (Extract again) shows: Kairos is asked to extract again, if the server has extraction on.

| What the row says | What to do |
|---|---|
| Recuperada (recovered) | **Abrir su ficha** opens its card. If it was archived, it stays archived |
| Permission to validate is missing | It was validated, or something extracted from it was: somebody who validates has to recover it |
| Capture is off | Turn it on in [Captura](#captura-capture) |
| It changed while you were looking | The list is read again: check it and repeat if you want |
| The memory it was extracted from is not there | If it is still in the trash, recover it first. If it is not, this one cannot be recovered |
| The memory it was extracted from has changed since | This one can no longer come back |
| The secret filter finds something | It cannot come back. Save what you need in a new memory, without that data, and ask for this one to be erased |
| Ya no está en la papelera (no longer there) | It does not say why |
| It could not be confirmed | The answer was lost: it may have been recovered. Repeating the same recovery creates no other copy |

No recovery is repeated by itself.

**Machines with `kairos-mem`.** Up to `kairos-mem` 1.11, a recovered memory stays hidden on the machines where it had already been seen as withdrawn; from 1.12.0 it comes back by itself. What somebody forgot there with `memory forget` does not come back to that machine in any version.

## Revisión (Review)

What has not been used for a long time, and what is already archived. The entry of the menu is there if you can validate and read (`validate` and `read`) in some project; to decide, archive and take out, `validate` is enough. With several projects, choose one in **Proyecto**.

**To archive is not to delete.** The memory stays out of the searches, the context, the lists, the map and the counts, and keeps its text, its versions and its relations. You can take it out at any time. You archive it from its card, with **Archivar** (Archive), or by accepting a proposal.

### Propuestas (Proposals)

Once a day Kairos looks for memories that nobody cited or opened within the term of the installation (180 days if nobody changed it). It never archives by itself. Each one says why it is there:

| Button | What happens |
|---|---|
| **Archivar** (Archive) | It is archived |
| **Sigue valiendo** (It is still good) | Shown on validated memories: it stays as it is, is not archived, and is not proposed again for twice the term |
| **Posponer 30 días** (Snooze for 30 days) | It comes back after that time, if nobody has used it |
| **No archivar** (Do not archive) | It is not touched and is not proposed again for twice the term |

To read it before you decide, press **Leer la memoria** (Read the memory). How each decision went is said in its card or above the list. If it was already decided, or the memory was validated or cited since it was proposed, the portal says so and does not repeat your decision. Do the same if the answer is lost: look at the list before you repeat.

**With the proposals off** (term 0), **Posponer** is not offered, because nothing would bring back what was snoozed. What was snoozed before they were turned off does not come back to the list until they are turned on again; meanwhile you can archive it from its card.

When the list is empty, the page says since when the use is measured and the term of this server. With the proposals off it says so; you can still archive by hand, and decide what was already proposed. A project gets proposals only when its agents have been sending what they receive and cite for longer than the term, on 30 different days of it and in the last 30. Until then it says **Este proyecto aún no se mide** (This project is not measured yet) or **No hay nada que decidir** (There is nothing to decide).

### Archivadas (Archived)

All that is archived in the project. **Desarchivar** (Take out of the archive) brings it back to the searches and the context with the same text and versions, and it is not proposed again for a while.

An application connected with Google with the level `write` has `validate`: **an agent connected like that can archive**. Every decision stays in the audit with its author. The API is in [integration](integration.md#archive-what-nobody-uses).

## Trabajo (Work)

The task lists that the agents save, to go on another day or on another machine. You need `read`. The lists do not say which agents are connected.

Search by project, list, description or person responsible, and choose a state: Por empezar (to start), En curso (in progress), Necesita tu atención (needs your attention), Finalizado (finished) or Archivadas (archived). **Actualizar trabajo** (Refresh the work) asks the server again. **Ver tareas y detalles** (See tasks and details) opens a list.

With `write` and capture on you can:

- Finish a task with **Completar** (Complete). If the answer is lost, press **Reintentar confirmación** (Retry the confirmation) before anything else.
- Add a task in **Guardar una tarea** (Save a task): the list, the task and, if you want, a description and a person responsible. If the list does not exist, it is created.

**Archive a list.** When you no longer need it, press **Archivar** (Archive). It leaves the page and the reads of the agents, and nothing is deleted. It is in **Archivadas**, with **Recuperar** (Bring back). A new task also brings it back. You need `write`; it works with capture off.

### Equipo (Team)

The lists that everybody with `read` on the project can see. **Última edición** (Last edit) says who changed the list last and with what: the portal, an application, a token or a key. The name of that application, token or key is only for its owner and for whoever administers the project. If two people change the same version, the second one is told and nothing is overwritten.

### Mías (Mine)

Your private lists: only you, and the agents that enter with your account, can see them. How agents save both kinds is in [observations and team work](extended-workflows.md).

## Sesiones (Sessions)

What each agent did in each session and what it left saved. You need `read`. You recognise a session by its title, its initiative, its agent and its dates. It is a record of the past, not a sign that an agent is connected, and it does not mean that the conversation was saved.

- **Ver resumen** (See the summary) shows its memories, tasks, tools and the documents it cites.
- **Ver memoria de esta sesión** (See the memory of this session) opens all its current memories.
- **Ver entregas** (See the deliveries) shows what was received and when.

The text box looks among the loaded sessions. To see all the sessions of one agent, use **Ver sesiones** in Inicio; **Ver todas las sesiones** (See all the sessions) goes back.

## Proyecto (Project)

You only see the pages that are useful to you. With a project chosen in the side bar, they are always about that one.

### Captura (Capture)

**Create a project** in **Crear proyecto** (Create a project). The identifier has lower-case letters, digits, hyphens and underscores, and does not change. It is unique in the whole server, not only among your projects: if somebody already uses it, Kairos asks you for another one. **Do not put anything confidential in it**, such as the name of a client. The server may limit how many projects each person owns. Choose what is saved right there, with the options of the table. If you leave the capture **Desactivada** (Off), the agents cannot save anything in the project until you turn it on. If the connection fails halfway, the portal tells you how it ended, also when you are already on another page.

**Decide what is saved.** Whoever has `admin` chooses it in **Política de captura** (Capture policy) and presses **Guardar política**:

| Option | What it saves |
|---|---|
| Desactivada (Off, `off`) | No new memories or tasks, not even the ones a person writes. Documents can still be published |
| Resúmenes y aprendizajes (`summary`) | Summaries, decisions and learnings. Recommended |
| Contenido completo (Full content, `full`) | Also the whole content. It asks for your explicit consent, and each client has to accept it too |

**Conservar hechos y relaciones de los nuevos eventos** (Keep the facts and relations of new events) draws them on the map. If the server does not extract facts by itself, the page says so. If something was left without extracting, **Extraer ahora** (Extract now) does it.

**Uso de la memoria** (Use of the memory) sums up the last 30 days of the chosen project: the citations as a percentage of the deliveries, and how many different memories the agents cited or opened. The percentage is a minimum, not a mark of quality. It is not shown if there is no record of a delivery or if there are more citations than deliveries: an agent also cites what it finds by searching. If it says **Aún sin medir** (Not measured yet), no program has sent deliveries or citations.

Changing the policy does not delete anything and does not install anything in the agents. If you do not administer the project, you see what is saved, your own access and **Salir del proyecto** (Leave the project).

### Compartir (Share)

For whoever has `admin` on the project, and for whoever receives an offer. **Quién puede entrar** (Who may enter) lists the people and what each one can do.

**Give access.** The person must have entered Kairos once. If they have not, ask the global administrator for an [invitation](#usuarios-users).

1. In **Dar acceso a una persona** (Give access to a person) write their exact email or username.
2. Choose the level: **Lectura** (Read), **Escritura** (Write) or **Lectura y escritura** (Read and write). Writing includes publishing and validating. No level includes `admin`.
3. Press **Dar acceso** (Give access).

**Change it or take it away.** Use **Cambiar nivel** (Change the level) or **Quitar acceso** (Remove the access). Before you confirm, the page says what the person loses. Their agents lose it too, on the next request.

**Leave a project.** Anybody who is not the owner can press **Salir del proyecto**. To come back, somebody has to give you access again.

**Hand the project on.** Only the owner or the global administrator can do it. A personal project cannot be handed on.

1. In **Pasar el proyecto a otra persona** (Hand the project to another person) choose somebody who already has access and press **Ofrecer el proyecto** (Offer the project).
2. Nothing changes until they accept. **Retirar la oferta** (Withdraw the offer) cancels it, and so does taking their access away.
3. The other person sees the offer in Inicio and here, and presses **Aceptar el proyecto** (Accept the project) or **Rechazar** (Refuse). From then on they are the owner. The project counts in their limit.

### Claves (Keys)

What enters the chosen project: applications, tokens and keys, with their permissions, their expiry and their last use. You see yours; the global administrator, everybody's. **Ver los de todos los proyectos** (See those of all the projects) widens the list.

An agent does not need a key: use [Conectar agente](#conectar-agente-connect-an-agent). A **token** is for an automation, such as a CI job. You need `admin` on its projects:

1. Open **Crear un token para una automatización** (Create a token for an automation) and give it a name.
2. Choose only the projects and the level it needs, and 90, 180 or 365 days.
3. Press **Crear token** (Create the token). It is shown **only once**: copy it with **Copiar token** (Copy the token) and keep it in the secret store of the program.

**Change it before it expires.** Set **Segundos que sigue valiendo la actual** (Seconds the current one still works) and press **Cambiar por un token nuevo** (Change it for a new token). By default the old one works for 24 more hours; the maximum is 7 days, and with 0 it stops at once. **Caducidad del token nuevo** (Expiry of the new token) says how long the new one lasts. The `mp_` keys of earlier versions are changed in the same way, except the ones that can administer projects: create a new token and revoke the key. An application is not: connect it again.

**Cut the access** with **Revocar** (Revoke). It works from the next request on, and does not delete what was saved.

### Conectar agente (Connect an agent)

The commands to copy, with the address of your Kairos and without a key.

1. Choose the program: Claude Code, Codex, OpenCode 2, OpenCode 1 or Cursor.
2. If that computer has no browser, such as a server, mark **Ese equipo no tiene navegador** (That computer has no browser). The program shows a code of 8 letters, and you write it in **Escribir el código** (Write the code) from another computer. Approve only a code that you have just asked for.
3. Choose what you want:
   - **Que el agente consulte Kairos** (Let the agent look up Kairos): the agent uses its tools when you ask it to.
   - **Memoria automática con kairos-mem** (Automatic memory with kairos-mem): it also saves the decisions of each session, and gives them to the agent in the next one. It needs git and Node.js 20.12 or later.

   Not every program has both:

   | Program | Look up Kairos | Automatic memory |
   |---|---|---|
   | Claude Code, Codex | Yes | Yes |
   | OpenCode 2 | Yes, as a step of the automatic memory | Yes |
   | OpenCode 1 | Yes | Not on this page: [`kairos-mem` 1.13.1](install.md#automatic-memory-with-kairos-mem) |
   | Cursor | Not on this page; the administrator of the server must [allow it](configuration.md#oauth-applications) first | Yes |

   Without a browser there is only automatic memory, and nothing for OpenCode 1.
4. Copy the commands into a terminal of that computer. When the browser opens, check which program asks, choose the projects, the level and for how long, and press **Permitir acceso** (Allow access). If you use several projects with kairos-mem, mark them all: each `kairos-mem login` replaces the one before.

If capture is off, the page warns you: Kairos will not save what the agent sends. The commands for Cursor follow its documentation and are not tested in a real one. For another program, copy the address in **Otro programa, o una automatización** (Another program, or an automation). More cases in [connect a client](install.md#connect-by-signing-in-without-a-key).

## Diagnóstico (Diagnostics)

Only for the global administrator. Whoever is not one does not see it, and finds in Inicio the failed jobs of their projects.

Each row of Operaciones, Entregas and Eventos carries the **title of its memory**, as it is today. Press it to open the card of the memory; when you close it you are where you were. The row says when the memory is **Archivada** (Archived) or **Sustituida** (Replaced by another one), and when the row is of an earlier version. Of a memory that was withdrawn or erased it only says **Memoria retirada o borrada** (Memory withdrawn or erased). A document shows its title and is marked **Documento**. The identifiers are in **Datos técnicos** (Technical data), each with its **Copiar** (Copy) button.

### Operaciones (Operations)

Each thing that is saved leaves jobs that the server does later: index it, extract what it teaches. **Received does not mean finished.** The memory is stored even if its job fails.

Choose in **Estado de las operaciones** (State of the operations). The filter looks at all of them, not only at the loaded ones.

| State | What to do |
|---|---|
| Pendiente (Pending) | Wait. If it does not move, look at [Salud](#salud-health) |
| En curso (Running) | Wait |
| Verificado (Verified) | Nothing: it is done |
| Fallido (Failed) | Read the cause, correct it and press **Reintentar** (Retry) |
| Por conciliar (To be reconciled) | Press **Conciliar resultado**. The destination may have received it |

**Fallidos por reintentar** (Failed, to retry) leaves out the ones of versions already replaced. Each error says its cause and, in brackets, its code. What to do with each one is in [failed jobs](operations-troubleshooting.md#failed-jobs).

### Entregas (Deliveries)

What each agent sent and when, without its content. It helps you check whether an agent is reaching Kairos.

### Eventos (Events)

Each change of a memory, in order of time. **Ver contenido** (See the content) shows what that event brought. Also for a memory that was withdrawn or for an earlier version, with a note that it is the text that arrived then. Of what an administrator erased with [`erase-text`](operations-erase.md) no text is left: only the notice of the erasure. For the history of one memory, its card is easier.

### Usuarios (Users)

People only enter by invitation and with Google.

**Invite.** In **Invitar a una persona** (Invite a person) write their Google address, or leave it blank so that the link works for whoever has it. Choose the projects and what the person can do in each one, and press **Crear invitación** (Create the invitation). The link is shown once: send it yourself, because Kairos sends no e-mail. **Invitaciones** (Invitations) shows the state of each one and revokes the pending ones.

**Manage.** In **Usuarios de la instancia** (Users of the instance):

- **Editar permisos** (Edit permissions) shows the permissions on each project. **Guardar permisos** (Save the permissions) replaces them all.
- **Cerrar sesiones** (Close the sessions) makes the person sign in again in every browser. **Ver sesiones** shows them first.
- **Deshabilitar** (Disable) closes the sessions and stops the access, also of their agents. **Rehabilitar** (Enable again) gives it back. You cannot disable yourself or the last administrator who can enter.

The projects of a person who leaves are still theirs: [hand them on](identity.md#transfer-the-ownership-of-a-project).

### Salud (Health)

**Cola de trabajos** (Queue of jobs) says what waits, since when, what has failed and who is working. **Comprobar ahora** (Check now) asks again. A process without work is not in the list; that does not mean it is stopped. Below, **Copias y sonda** (Copies and probe) says how the last scheduled copy and the last [probe](operations-monitoring.md#round-trip-probe-and-queue) ended, if one is late, or that this installation does not have them.

**Generación de texto** (Text generation) shows in **En uso** (In use) the language model that extracts learnings and writes answers. Search and memory work without one. To change it:

1. Press **Cambiar** (Change) and choose the provider, the model and what it is for. There is no field for the key: never write it in the portal.
2. Press **Pedir el cambio** (Ask for the change). It stays **Pendiente**.
3. Copy the command with **Copiar orden** (Copy the command) and run it on the server. It shows the change, asks you to confirm it and, if needed, asks for the key there.
4. Kairos restarts by itself and stops answering for about a minute. Then press **Actualizar** (Refresh).

**Retirar el cambio** (Withdraw the change) cancels it before it is applied. The steps for the server are in the [package guide](../packaging/standalone/README.md#change-it-after-the-setup). In the advanced deployment this panel is read only.

## My account

Anyone who enters the portal has **Mi cuenta** at the top, even without projects. You only see what is yours.

- **Identidades vinculadas** (Linked identities): the Google accounts you sign in with.
- **Sesiones del portal** (Portal sessions): where your account is open. **Cerrar las demás sesiones** (Close the other sessions) leaves only this one.
- **Aplicaciones conectadas** (Connected applications): the programs that enter with your account, their projects and their last use. **Revocar** cuts the access at the next request; what was saved stays. When the name says «sin verificar» (not verified), the application itself chose it.

## Recommended routine for agents and people

Before you start, choose the project, look for earlier decisions and open their evidence. While you work, keep references to the tests or incidents that matter. When you finish, save a short summary, a learning that can be applied or a specific correction.

Do not send every message as a note. From time to time, review what is not validated, the failed jobs and the replaced sources. Publish as documents only what the project has approved.

## Frequent questions and problems

| Symptom | What to check |
|---|---|
| A project does not appear | Your access and the filter of the side bar. Ask whoever administers it |
| A category does not appear | No current item has it, or the list needs refreshing |
| Diagnóstico does not appear | It is only for the global administrator |
| A button is missing | Your permissions on that project, and whether capture is on |
| The search does not find what was saved | Project, layers, category and tags. If it was just saved, its job may not have ended |
| Capture is refused | The policy in **Proyecto → Captura** and the `write` permission |
| A publication is refused | The evidence, and the `publish` and `validate` permissions |
| There was a timeout after sending | Use the retry button of the form. Do not write it again |
| The map is slow or is not drawn | Narrow it by project or category, or use the list view |
| Preguntar does not answer | The administrator has to turn on the answers in **Diagnóstico → Salud** |
| You cannot sign in with Google | Use the linked account and one single tab; see the [identity guide](identity.md) |
| An agent stops entering | Its access expired or was revoked: connect it again, or change its token |

For support, give the date, the project, the action, the error code and the identifiers of the item or job. Do not include keys, cookies or sensitive content. The technical procedures are in [operations](operations.md).

## Limits you should know

- Connecting an agent so that it looks up Kairos does not turn on automatic memory: you choose that option apart, in **Conectar agente**.
- With **Resúmenes y aprendizajes**, Kairos keeps technical metadata and explicit summaries. It does not read conversations to make them up.
- The context, the lists and the map show a part. None of them is a complete export.
- A language model can fail or make mistakes. What it generates is stored as not validated.
- That the server is healthy does not prove that everything works. To accept an installation, save something, search for it and open it, with test data.

## Sources of this manual

The menu comes from [portal-routes.ts](../web/src/portal-routes.ts), and a test checks that each entry has its section here. The pages come from [memory-portal.ts](../web/src/memory-portal.ts) and the panels of [web/src](../web/src/); the states and limits, from [models.py](../server/memory_platform/models.py).

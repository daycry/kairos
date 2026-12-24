**English** · [Español](manual.es.md)

# Kairos user manual

For people who work with the portal: to look up, save and review memory, and to manage projects and keys. You do not need to know the server. To install it, read [Install the server](server-install.md); for questions about accounts and permissions, the [identity guide](identity.md).

The portal is in Spanish. This manual writes its labels as they appear, with a translation the first time.

## Your first session

1. If you have just imported the package, open the portal and complete [the wizard](server-install.md). If your team already uses Kairos, enter with your Google account.
2. In **Configuración** (Settings) create a test project. Capture starts off. Review the policy before you turn it on.
3. In **Tokens y claves** (Tokens and keys) create a token limited to that project. Follow the [guide to install it in the agents](install.md) to connect the first one.
4. Save a sample decision with its reason. Open another session and ask the agent to recover the decision with its source. Compare the result in **Memoria y aprendizajes** (Memory and learnings).

Search works without turning on generated answers. To compare fragments with an answer that has citations, see [the corpus flow](corpus-generated-answers.md).

The images in this manual come from the interface tests, with made-up data. Your panel shows your own projects, and some control may have moved.

## What it is for

Kairos keeps useful context between tasks and agents. You can find the decisions of a project, learn from specific mistakes, publish approved sources and check where each result comes from. The central server avoids a folder shared by every client.

To learn means to keep an experience that can be recovered later. It does not mean that the weights of the model changed. A note can be wrong, wait for a review or have been replaced. Check its version, evidence and validation before you apply it.

The usual flow is: look up before you act, work on the project, save a small summary of what you learnt and check that it was processed. Whole conversations and whole repositories are not the recommended unit of capture.

## First access

Open `http://127.0.0.1:5173/` for the public site. The private panel is at `/app/` and the published documentation at `/docs/`. In a remote installation use the HTTPS address that its administrator gives you; `127.0.0.1` always means your own computer.

Press **Entrar con Google** (Sign in with Google) and choose the account that the administrator linked to your user. Kairos has no passwords. If the account is not linked, the portal answers "No se pudo entrar con esa cuenta de Google" (Could not sign in with that Google account): ask the administrator for access.

If you received an invitation, open the link and press **Aceptar con Google** (Accept with Google). The first time it creates your user and a personal project. The link works only once and it expires; if the portal says that it is no longer valid, ask for another one.

After you enter, Kairos loads the projects you are allowed to see. If a project is missing, your account may lack the permission, or nobody has created it yet. An agent key connects a client; it does not open the portal.

## Find your way in the panel

| Section | What to use it for |
|---|---|
| Mi trabajo (My work) | Review the lists and tasks that the agents saved; complete a task you are allowed to |
| Memoria y aprendizajes (Memory and learnings) | Review the notes and learnings received; create memory and new versions |
| Observaciones (Observations) | Recover current records with their session, author, version and evidence |
| Reglas del proyecto (Project rules) | Review explicit guides, create versions and tell validated from pending |
| Actividad (Activity) | Check the deliveries recorded, without the private inputs or outputs of tools |
| Consultar corpus (Ask a corpus) | Create a selection of memories and get generated answers with citations |
| Buscar y contexto (Search and context) | Recover results by content and prepare a bounded context |
| Sesiones y agentes (Sessions and agents) | Find sessions and look at their memory |
| Historia (History) | Review the events in order of time |
| Mapa (Map) | Explore documents, memories and relations visually |
| Operaciones (Operations) | Check the processing and the failures that are pending |
| Configuración (Settings) | Manage projects, policies, users and keys, if you have the permission |

Some actions do not appear if your account lacks the permission. Do not work around it with an administrator key in every agent; ask for the smallest permission your task needs.

## My account

Anyone who enters the portal can open **Mi cuenta** (My account) next to **Salir** (Sign out), even without projects. **Identidades vinculadas** (Linked identities) shows the Google accounts you sign in with: email, date of the link and last access. You only see your own.

**Aplicaciones conectadas** (Connected applications) shows the programs and automations that enter Kairos with your account, which projects and permissions they have and when they were last used. **Revocar** (Revoke) asks for confirmation and cuts the access at the next request; the memory already saved is not deleted. When the name says «sin verificar» (not verified), the application itself chose it.

**Sesiones del portal** (Portal sessions) lists the IP, the start and the expiry of each active session. **Sesión actual** (Current session) marks this browser. To close the others, press **Cerrar las demás sesiones** (Close the other sessions) and **Confirmar** (Confirm). **Actualizar lista** (Refresh the list) lets you check the change.

You can move through the controls with Tab and go back with Shift + Tab. Use the space bar for check boxes, Enter for a button, and Esc or **Cerrar** (Close) to leave a dialog without confirming.

## Review My work

Open **Mi trabajo** from the menu. The cards show the task lists saved in the selected projects. They do not show connected agents. The date is that of the last saved update, and the version allows concurrent changes to be detected.

Search by the name of the project or the list, the description, or data of the tasks such as the person responsible. You can write "reunion" to find "reunión". The search tells ñ from n, and it opens the details of the lists that match. Combine it with the state selector. Both filters work on the lists already loaded, without a call to the model. **Actualizar trabajo** (Refresh work) asks the server again. If one project fails, the failure is shown apart, and the lists of the other projects stay available.

Open **Ver tareas y detalles** (See tasks and details) to review the items. The bar shows the finished tasks out of the total of that list. A `done` or `dropped` task counts as finished; that says nothing about approved knowledge or the quality of the result. **Necesita tu atención** (Needs your attention) comes from the explicit field `needs_input`, not from a guess about your activity.

With the write permission and capture on, you can create a task in **Guardar una tarea** (Save a task) and finish it with **Completar** (Complete). A new list starts at version 1; to add to an existing one, give its current version.

If the answer is lost, **Reintentar confirmación** (Retry the confirmation) keeps exactly the original operation and its identifier. Do not close the view while a confirmation is uncertain: check the state before you make another change. A concurrent change can force you to refresh the list and review its new version.

The selector **Mi trabajo privado / Trabajo del equipo** (My private work / Team work) changes the scope of the lists. Only you see the private ones. Readers of the project see the team ones, and changing them needs the write permission and capture on. Each shared edit keeps the author, the version and the hash; two edits over the same version do not overwrite each other silently. Agents use `work_state_write` for private lists and `team_work_write` for shared ones. The details of a task can include a description, a person responsible, evidence and a category, as text fields. See [observations and team](extended-workflows.md).

The counter shows the visible lists out of the loaded ones, and the tasks of the visible ones. It does not show connected agents, hours worked or validated learning. If you select a category, a list appears only if it declares that category in its fields or in one of its tasks.

## Observations and rules

![Activity view with the deliveries recorded in each project](assets/screenshots/actividad.jpg)

**Observaciones** shows the current memory of the project. When you retire or replace an item, it no longer appears as current. **Historia** keeps the path of the deliveries; do not confuse it with the latest version. Titles, tags and sources are shown as text; a tag that contains commas is still one tag.

**Reglas del proyecto** uses the exact tag `kairos:rule`. Press **Nueva regla** (New rule), give the title, the content, the session and the author, and add where it comes from. The category stays available to organise the rules, for example `backend` or `deployment`. Saving a rule does not approve it: the validated state needs the validation permission and references to evidence. The server does not run its content. Agents must treat it as recovered information and compare it with the authorised instructions of their task. To stop using a rule, retire it; to correct it, create its next version.

**Actividad** lists the events actually received, with their date and reference. A received event does not prove that the extraction or the embeddings have finished; check that in **Operaciones**. With a project selected, the activity bar can announce new deliveries and refresh memory, observations, rules or activity. If the connection drops, **Reconectar actividad** (Reconnect the activity) appears.

## Ask a corpus

![Generated answer over a corpus, with a citation and a reference to the source](assets/screenshots/corpus.jpg)

1. Select one single project and open **Consultar corpus**. Each user keeps their own selections.
2. Open **Crear una selección de memorias** (Create a selection of memories). Write a name and, if you want, search words and exact tags, one per line. The category of the side bar narrows the selection. **Crear selección** (Create the selection) takes up to 500 current memories; it does not upload files or add external documents by itself.
3. Press **Preparar corpus** (Prepare the corpus) to fix IDs, versions and hashes. Preparing does not call the model.
4. Write a question and press **Enviar al modelo** (Send to the model). This action does use the configured model and spends admission budget. The next questions keep a bounded context of that conversation.
5. Review the answer, its literal citations, references, generation and model. It shows **Sin validar** (Not validated): checking that a citation exists does not guarantee that the interpretation is right.
6. If the answer is lost, keep the identifier shown and press **Comprobar consulta pendiente** (Check the pending question). Do not send the same question with another identifier: the server may have processed it. A state of `unknown` keeps its reservation and is not sent again by itself.
7. **Nueva conversación** (New conversation) clears the continuity of that selection; it neither resets the budget already spent nor deletes sources. If a source changes or is retired, press **Actualizar selección de fuentes** (Refresh the selection of sources) and prepare the corpus again before you ask. If the selection loses more than half of its memories, the server requires an explicit review; the agent can use `rebuild_corpus` with `force` after that review.

The view does not call the model when you open it. If there is not enough evidence, no answer is made up. Reservations are counted in token admission units, not in euros or in billed cost. The exact limits and states are in [answers over a corpus](corpus-generated-answers.md).

## Projects and categories

Each project is a memory space with its own identity and permissions. For example, `customer-portal` and `billing` can have different agents, sources and policies. A category organises content inside the project: `deployment`, `backend` or `decisions`.

In the side bar you can search projects by name. That search reduces the list you see; it does not look inside the documents. Open the project to see its categories. **Todo el proyecto** (The whole project) removes the category and keeps the project. **Todos los proyectos autorizados** (All the authorised projects) widens the scope to every project you can access.

Categories come from the metadata of the content: they appear when you save a memory or publish a source with its category (`category` in the API). Use a consistent convention: `Backend` and `backend` can end up as different categories. Tags are another dimension, with several values per item; keep their values complete, commas and accents included.

| Control | What it really covers |
|---|---|
| Project of the side bar | Decides which projects the view asks for |
| Category of the side bar | Filters the searches, the map, the lists (memory, sessions, history, operations…), the work and the new corpus selections |
| ¿Qué necesitas resolver? (What do you need to solve?, in Buscar y contexto) | Sent to the search engine with the selected layers and filters |
| Buscar en el mapa (Search in the map) | Applied when you request the snapshot of the map |
| Filtrar elementos cargados (Filter the loaded items) | Searches the items of the list already loaded |
| Filtrar sesiones cargadas por sesión o agente (Filter the loaded sessions by session or agent) | Searches the sessions already loaded |

To find an item that is not loaded, use **Cargar más** (Load more), change the project or look for it in **Buscar y contexto**. The lists and the map accept up to 20 projects at once: if you have more, select one.

## What the counters mean

The numbers answer different questions. They do not have to match between screens.

| Where it appears | What it counts | What it does not mean |
|---|---|---|
| Cards of Buscar y contexto | Totals of memories, managed documents, sessions and operations of the selected projects | Matches of the text, or the total after the category |
| Heading of the results | Results received in that search | All the existing content, or every page |
| List: visible / loaded | Matches of the local filter, and rows downloaded | The global total of the database |
| Map: memories, documents, entities, relations | Items of the current snapshot and their valid connections. The sessions, initiatives and artifacts that link memories are drawn, but have no counter | A complete inventory of every project |

For example, "8 elementos visibles · 50 cargados · hay más páginas" (8 visible items, 50 loaded, there are more pages) means that the browser downloaded 50 rows, the local filter shows eight, and it can still ask for more. "20 resultados recibidos" (20 results received) is the most a portal search returns. It is normal for the map to have more balls than documents: it also draws memories and entities.

## Search for information and prepare context

![Search and preparation of context, with a choice of layers](assets/screenshots/buscar-contexto.jpg)

Select the project and write a specific question, for example: "What must we check before we deploy the backend?". Choose the layers: **Memoria** (Memory), **Documentos** (Documents) or **Hechos y relaciones** (Facts and relations). In **Categoría y etiquetas** (Category and tags) you can narrow the result. Press **Buscar** (Search).

A card shows the title, project, layer, validation state, version, extract and, when there is one, the source with its hash. Open the title to see the whole record. If the decision matters, do not copy an extract without opening its evidence.

The search combines the matches of words with the search by meaning, if the server has it on. An empty result does not prove that the knowledge does not exist: review the project, the layers, the filters and the pending operations. Try words that appear in the source too.

What you can expect from the search:

- **Spanish and English, with or without accents.** `configuración` and `configuracion`, or a conjugated or plural form, find the same. You do not have to write the search in the language of the document.
- **Typing errors and identifiers.** If the exact search returns few results, the server adds similar titles (for example, `ERR4471` finds `ERR-4471`). Those hits come **after** the exact ones, and the client can tell them apart (`lexical_match: "trigram"`); check them before you trust them.
- **Long documents and notes.** A detail at the end of a long document can be found by meaning: the server indexes the whole text in fragments, and the extract shows the fragment that matches. A document just published, or old content that is not split yet, is found by its first part until the worker finishes; look at **Operaciones** if it takes long.
- **If only the semantic part fails,** the answer by words is still valid: the portal warns with "Resultados parciales" (Partial results) or shows the state of that layer, and it is not a mistake in your search. Try later if you need the search by meaning.
- **A more reliable search does not mean truth.** Validated content is slightly preferred, but a much better placed result that is not validated can come first: always review the validation state and the evidence.

**Preparar contexto para la tarea** (Prepare context for the task) returns a bounded selection with its origin and warnings. Its aim is to help the next piece of work of the agent. It is still a selection, not a guarantee that all the relevant knowledge is there. If a warning of partial results appears, check which layer did not answer before you take it as complete.

## Read a record and judge how reliable it is

![List of memory with state, tags, agent, session, version and source](assets/screenshots/memoria.jpg)

The record shows the content, the problem, the correction and the evidence available. It shows the version and warns you if it was replaced. The source can be a URL or an identifier; paths and identifiers that are not a URL are shown as text and are never run.

| State | How to read it |
|---|---|
| Sin validar (`unverified`) | Record not checked yet |
| Observado (Observed, `observed`) | Experience observed; it is not an approved rule |
| Validado (Validated, `validated`) | There is a recorded validation, with who did it and the evidence |
| Sustituido (Replaced, `superseded`) | Look at the correction or the current version |
| Desconocido (Unknown, `unknown`) | The information available does not allow a state |

If the detail is cut, do not take the end you see as the end of the document. If the source is no longer available, search again: its version may have changed, or it was retired. The score or the order of the search does not replace the validation.

## Save a useful memory

You need the write permission and a policy that admits that kind of capture. In **Nueva memoria** (New memory) fill in:

1. The project, the type and a descriptive title.
2. The content, with the context in which the learning is useful.
3. The session it comes from, and the agent or author.
4. The problem observed and the correction, when they apply.
5. The evidence: one reference per line.
6. The category, the tags and the reference of origin, if you know them.
7. A validation state that matches what was really checked.

An example of a learning. Title: "Check the result of a delivery before you retry". Problem: "The connection expired after sending". Correction: "Look up the receipt by its stable identity before you repeat". Evidence: "Internal incident and reconciliation test". It is easier to reuse than a copy of a whole conversation.

Write one tag per line. `note:one,two` is one tag, not two. You can use quotes, accents and emoji as text. Do not include passwords, keys or personal data you do not need. `<private>…</private>` fragments and the detection of the server help to hide content, but they do not recognise every sensitive value: review the text before you send it.

Saving returns a receipt. It means that the request was recorded, not that every derived representation is ready. Check **Operaciones**. The form keeps the identity of the submission, so you can retry the same request if the answer is lost. Do not close it and create an identical memory just because it is slow.

If you ask for learnings to be generated from authorised content, check the extraction job too. Generation produces candidates that are not validated; a model must not approve its own result as final knowledge.

## Correct and retire memory

Use **Crear siguiente versión** (Create the next version) to correct an existing item. It keeps its identity and the version goes up. Say what changed, and add new evidence when it applies. For a correction related to another learning, give the identifier it replaces.

**Retirar memoria** (Retire memory) records a new version that retires the item. It does not delete the history as if the item had never existed. Before you confirm, check the project, the title and the identity. Then review the operations and look again, to confirm that it no longer appears as current memory.

Do not publish a copy with a new UUID to fix the previous one: it creates duplicates and hides which version is current. If the agent lost its local state, look at the receipts and manifests before you send again.

## Publish approved documents

Publishing documents is separate from session notes. It needs the publish and validate permissions. The document must have a title, content, a reference of origin and evidence of its approval. Add a category and tags to make it easier to find.

Press **Publicar documento** (Publish a document). The form calculates the SHA-256 of the content it sends. The identity and the version of the document allow safe retries. Do not publish pending candidates as if they were approved. A reference to the original explains why a source is in the platform and where to review it.

After you send it, check its jobs in **Operaciones** and search for it by a typical phrase. Open the record to review the title, category, tags, source and version. In an automated integration, check `document_status` and the manifest too; the detailed procedure is in [integration](integration.md).

**Retirar este documento** (Retire this document) creates the next version, which retires it. Check it in the same way as the publication. Do not reuse the retired ID to bring the source back; a new publication needs an explicit decision about its identity.

## Sessions, history and updates

A session groups activity by its identifier and by the agents that sent it. It does not mean that a transcript was saved. Clients send the events that the policy allows.

**Ver memoria de esta sesión** (See the memory of this session) shows the current notes of that session, found among all those of the project. If the list is long, ask for more with **Cargar más de esta sesión** (Load more of this session).

The lists can be refreshed and have pages. If loading more fails, the items already received stay: retry that load. The live activity tells you whether it is connected, reconnecting or stopped. When the connection comes back, use **Actualizar** (Refresh) if you need the final state of an operation.

## Explore the map

![Map with the list of items and relations, which you can use with the keyboard](assets/screenshots/mapa.jpg)

The map draws memories, documents and entities, with the relations that the server keeps. Select projects and categories; use the search field and **Aplicar al mapa** (Apply to the map) to ask for another snapshot. **Actualizar mapa** (Refresh the map) repeats the load, and **Centrar mapa** (Centre the map) adjusts the frame.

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

In **Relaciones que se muestran** (Relations shown) you can hide each kind and bring it back without loading the map again. **Menciona**, **Trabajo** and **Hechos** only appear in projects that have the projection of facts on; without it the facts are saved but not drawn. If the map says that there are more relations than fit, narrow it by project, category or text.

The categories of each project get calculated colours that tell the groups apart. The colour helps you find your way; it does not show quality, risk or validation. Look at the name of the project and category in the label or the record: do not depend on the colour alone. With many categories, some colours can be close.

When you move over a ball you see its name and type. When you press a memory or a document that has a reference, its source record opens. Some entities have no record of their own: open the evidence of a relation instead. A relation can be missing because of the filter, the limit of the snapshot, pending processing, or because no memory carries evidence for it.

**Usar vista de lista** (Use the list view) shows the same data without the 3D map. It is useful with the keyboard, on small screens or on computers without enough graphics acceleration. The map pauses its animation when the page is hidden, and frees the renderer when you leave the view.

Do not confuse things that look close with things that are related. The positions come from the layout of the graph. Check the line, its label and the source before you deduce a dependency.

## Operations: received does not mean finished

![Failed operation with its error and the action to retry](assets/screenshots/operaciones.jpg)

In **Estado de las operaciones** (State of the operations) choose **Fallidas o por conciliar** (Failed or to reconcile) to see what needs attention. You can also show only the pending or running ones, or the verified ones. The text filter searches by destination, type, state, project reference, identifier of the job or of the item, version, attempts or error code. The filters apply to the pages loaded, and they stay when you press **Cargar más**.

The cards show the destination, type, version, attempts and identifier. The state tells pending work from a real failure.

| Usual state | What to do |
|---|---|
| `pending` | Wait for the worker and refresh; check the queue if it does not move |
| `running` | Let it finish and check again |
| `succeeded` | Confirm the recovered content too, for a complete acceptance |
| `failed` | Read the error code and fix its cause before you retry |
| `unknown` | Reconcile: the destination may have received the request |

Users with the write permission can ask to retry the states that allow it. **Conciliar resultado** (Reconcile the result) checks an uncertain result before it is sent again. Do not press the button many times to speed up a queue. If the error goes on, keep the identity of the operation and tell the operator.

## Set up capture and access

In **Configuración → Proyectos y políticas** (Projects and policies), an administrator creates the identifier and the name of the project. The identifier accepts lower-case letters, digits, hyphens and underscores; it must be stable. Capture starts off.

| Policy | Use |
|---|---|
| Desactivada (Off, `off`) | Admits no new episodic capture |
| Resúmenes y aprendizajes (Summaries and learnings, `summary`) | Bounded capture, under the policy of the server |
| Contenido completo (Full content, `full`) | Needs an additional explicit consent of the client |

Turning on the policy allows events to be received; it does not install anything in the clients. The option to keep facts and relations applies to new events, and it does not prove that all the earlier ones were rebuilt. Changing the policy does not approve notes or delete the earlier content.

<a id="agent-keys"></a>
### Tokens and keys

People who administer some project see **Configuración → Tokens y claves** (Settings → Tokens and keys). People who no longer do, but still have some credential, see **Configuración → Mis tokens y claves** (My tokens and keys), where they can look at them and revoke them.

In **Conectar un agente** (Connect an agent), **Copiar dirección** (Copy the address) copies the origin of the platform, for example `https://kairos.example.com`. Use `/mcp/` for the MCP client and `/v1` for the HTTP API, both at the root of that origin. A program with a browser needs nothing else: when it connects, you choose which projects it reaches.

**Crear un token para una automatización** (Create a token for an automation) is for a CI job or a server without a browser. Choose only the projects it needs, the permissions (**Lectura**, **Escritura** or **Lectura y escritura**: read, write, or both) and the expiry (90, 180 or 365 days). When you press **Crear token** (Create token), the token is shown only once: use **Copiar token** (Copy the token) and save it in the secret store of the program before you press **Cerrar** (Close). The list shows the prefix, the expiry and the last use of each credential.

The `mp_` keys of earlier versions still work, but no new ones are created. To replace one, or a token that is about to expire, give **Segundos que sigue valiendo la actual** (Seconds the current one still works) and **Caducidad del token nuevo** (Expiry of the new token), and press **Cambiar por un token nuevo** (Change it for a new token). The initial value is 86400 seconds (24 hours) and the maximum is 604800 (7 days). The old one keeps working during that time, at most until its own expiry: update the program within it. With zero seconds, **Confirmar** (Confirm) cuts the old access at once. **Revocar** (Revoke) also asks for confirmation, and keeps the memory already sent.

### Users

People only enter by invitation and with Google. **Configuración → Usuarios** (Users) appears only for the general administrator. **Invitar a una persona** (Invite a person) creates a single-use link, which is shown once and which you send yourself. **Invitaciones** (Invitations) shows the state of each one and lets you revoke (**Revocar**) the pending ones. Below is the list **Usuarios de la instancia** (Users of the instance) with the state of each account:

- **Editar permisos** (Edit permissions) shows the check boxes of each project. **Guardar permisos** (Save permissions) replaces the whole assignment of the user. Clearing every box of a project removes the access. **Cerrar** discards the pending changes.
- **Ver sesiones** (See sessions) shows the active sessions. **Cerrar sesiones** (Close sessions) and **Confirmar** force a new sign-in in every browser, the current one too if you select your own account.
- **Deshabilitar** (Disable) and **Confirmar** close the sessions and block the access. You cannot disable your own account or the last active administrator that can enter. **Rehabilitar** (Enable again) lets the person enter again.

| Permission | What it allows |
|---|---|
| `read` | Look up the granted projects and their sources |
| `write` | Capture admitted memory and manage its authorised operations |
| `publish` | Publish or retire document sources |
| `validate` | Record a validation; needed to publish validated sources |
| `admin` | Manage projects, policies and access |

## Recommended routine for agents and people

Before you start, select the project, look for earlier decisions and open their evidence. Prepare context only with what helps the task. While you work, keep references to the tests or incidents that matter. When you close, save a short summary of the result, a learning that can be applied or a specific correction.

Do not send every message as a note. Merge repeated experiences, and version the corrections. From time to time, review the items that are not validated, the processing errors and the replaced sources. Publish in the documents layer only the knowledge that passed the approval of the project.

## Frequent questions and problems

| Symptom | What to check |
|---|---|
| A project does not appear | Account and permissions, list loaded, project filter; ask the administrator for access |
| A category does not appear | Metadata of the items of the project, and refresh the list |
| The search does not find a document that was received | Jobs, project, layers, text, category, retirement or current version. A very long text takes time to be indexed in fragments: look at its job in **Operaciones** |
| A counter does not match the map | They are different totals; read the section about counters |
| A ball opens no content | Check whether it is an entity without a reference; use the evidence or the list view |
| The capture is refused | Policy of the project, type of event and write permission |
| Publication refused | Validation, evidence, hash, version and the `publish`/`validate` permissions |
| There is a timeout after sending | Look up the receipt by ID before you repeat |
| The map is slow or does not draw | Retry the load, reduce the scope, use the list and check the operation or the API |
| The session has expired | Sign in with Google again; do not paste cookies or tokens in an incident |
| You cannot sign in with Google | Use the linked account and one single tab; see the [identity guide](identity.md) |
| A key no longer works | Revocation or expiry, path of the file, permissions and configured address |

For support, give the date, the project, the action, the error code and the identifiers of the item, receipt or job. Do not include keys, cookies or sensitive content. The technical procedures are in [operations](operations.md).

## Limits you should know

Connecting an agent through MCP gives it memory tools, but does not turn on automatic capture: you choose that option apart, in [the installation of the client](install.md). `summary` keeps technical metadata and explicit summaries, and does not read conversations to make them up. The `full` policy needs separate consent in the client and in the server.

The context and the lists are bounded. A map is a snapshot, not a complete export. Generation can fail or make mistakes, and its uncertainty stays. A health check does not prove generation, persistence or recovery. To accept an installation, do the whole round with authorised test data.

## Sources of this manual

The interface described comes from [memory-portal.ts](../web/src/memory-portal.ts), the sections of [work](../web/src/work-board.ts), [corpus](../web/src/corpus-panel.ts), [account](../web/src/account-panel.ts), [access](../web/src/access-panel.ts) and [invitations](../web/src/invitations-panel.ts), its requests in [memory-api.ts](../web/src/memory-api.ts), the map in [memory-map.ts](../web/src/memory-map.ts), the states and limits in [models.py](../server/memory_platform/models.py) and the tools in [mcp.py](../server/memory_platform/mcp.py).

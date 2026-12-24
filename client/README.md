**English** · [Español](README.es.md)

# The client has moved to kairos-mem

The `@daycry/kairos` client, with its `kairos` command, was in this folder. It is retired: its last version is 0.4.2. [`kairos-mem`](https://github.com/daycry/kairos-mem) replaces it, and has its own repository and versions.

## If you still use it

Nothing stops working today. The server accepts it as before, with its `mp_` key. It gets no more fixes, so change when you can.

## Change to kairos-mem

You need Node.js 20.12 or later. To sync with the server you need Kairos 0.7.0 or later. The full steps are in [upgrade from 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.md). In short:

1. **Send what is waiting.** In each project, run `node .kairos/runtime/0.4.2/bin/kairos.mjs sync --root .`, with your version in the path. Repeat it with `status` until nothing is pending. After the next step you can no longer send it.
2. **Disconnect the earlier client.** Remove its `kairos` entry and its hooks from the files of your agent. Do not delete the key or `.kairos/runtime/` yet: with them you can go back.
3. **Install `kairos-mem`** in [your agent](https://github.com/daycry/kairos-mem#quick-start).
4. **Link the project:** `kairos-mem setup --url https://kairos.example.com --project my-project --yes`.
5. **Sign in:** `kairos-mem login`. It needs no key.
6. **Check it:** `kairos-mem doctor --online`.
7. **Clean up.** When it works, delete what is left of the earlier client and revoke its key in **Proyecto → Claves** (Project → Keys).

## What has no replacement

- **The local code tools** (`--code-analysis on`). `kairos-mem` does not read the code of your project. Your agent has its own search.
- **The stdio bridge.** Agents now connect to Kairos over HTTP, [signing in or with a key](../docs/install.md). A program that only speaks stdio cannot connect directly.

## Where the code is

It stays in the history of this repository. The last published commit that has it is `af6db51e7ffcecdf33ab5efb0d92e1116afbf871`, version 0.8.0:

- [the code](https://github.com/daycry/kairos/tree/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client);
- [its guide](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client/README.md) and [the installation guide of then](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/docs/install.md).

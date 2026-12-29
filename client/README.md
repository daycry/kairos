**English** · [Español](README.es.md)

# The client has moved to kairos-mem

The `@daycry/kairos` client, with its `kairos` command, was in this folder. It is retired: its last version is 0.4.2. [`kairos-mem`](https://github.com/daycry/kairos-mem) replaces it, and has its own repository and versions.

## If you still use it

Nothing stops working today. The server accepts it as before, with its `mp_` key. It gets no more fixes, so change when you can.

## Change to kairos-mem

You need Node.js 20.12 or later. To sync with the server you need Kairos 0.7.0 or later. The full steps are in [upgrade from 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.md). In short:

1. **Send what is waiting.** After the next step you can no longer send it. In each project, with your version in the path:

   ```sh
   node .kairos/runtime/0.4.2/bin/kairos.mjs sync --root .
   node .kairos/runtime/0.4.2/bin/kairos.mjs status --root .
   ```

   Repeat them until `admission_pending`, `pending`, `unknown` and `failed`, inside `phases`, are 0, and also the `admission_pending` outside `phases`. Those captures are only in the memory of a process: if you turn off the computer before, they are lost. [If they do not get to 0](#if-something-does-not-go-out).
2. **Disconnect the earlier client.** Keep a copy of the files of your agent, and remove its `kairos` entry and its hooks from them. Do not delete the key or `.kairos/runtime/` yet: with them you can go back. **Do steps 1 and 2 in all your projects before you go on.** The plugin of step 3 works in all of them, so in one that still has the earlier client each session would reach Kairos twice. And with the new entry of step 6 in `~/.codex/config.toml` and the earlier one still in a project, Codex does not start there (`url is not supported for stdio`). To go back after step 6, remove the new entry too.
3. **Install `kairos-mem`** in [your agent](https://github.com/daycry/kairos-mem#quick-start). The plugins of Claude Code and Codex do not put its command in your terminal, and the next steps use it. Install it too. **With OpenCode 1, use 1.13.1** (change the version in both parts of the address): later ones need OpenCode 2.

   ```sh
   npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v1.14.1/daycry-kairos-mem-1.14.1.tgz
   ```

4. **Link the project:** `kairos-mem setup --url https://kairos.example.com --project my-project --yes`.
5. **Sign in:** `kairos-mem login`. It needs no key. In the browser, tick **all** the projects that you use with this Kairos: each sign-in replaces the one before. The captures of a project that you do not tick wait on your computer.
6. **Register the tools of Kairos in your agent.** Step 2 removed the earlier `kairos` entry, and the plugin does not add the new one. [The commands for each agent](../docs/install.md#connect-by-signing-in-without-a-key).
7. **Check it** with `kairos-mem doctor --online`. For the tools, ask your agent to list the projects of Kairos.
8. **Clean up**, when everything works:
   - In each project, delete `.kairos/runtime/`, `.kairos/installation.json`, `.kairos/backups/` and `.kairos/.gitignore`. **Do not delete the whole `.kairos/` folder:** `.kairos/project.json` now belongs to `kairos-mem`.
   - When no project uses the earlier client with that key, delete the file of the key, and revoke the key in **Proyecto → Claves** (Project → Keys). Without the key, a project that you have not changed yet cannot send what is waiting.
   - When no project uses the earlier client, delete its queue. It can keep text that it captured. It is in `%LOCALAPPDATA%\Kairos\memory` on Windows and in `~/.local/state/Kairos/memory` on other systems, or in the folder that you gave to `--state-dir`. Do not delete the `kairos-mem` folder, next to `Kairos`: it is the new memory.

### If something does not go out

- **`failed` is not 0.** Those captures used up their attempts, and `sync` does not send them again. `status` lists them in `attention`, 20 at most. For each `event_id`, try again and repeat `sync` and `status`:

  ```sh
  node .kairos/runtime/0.4.2/bin/kairos.mjs queue-retry --event-id <event_id> --root . --yes
  ```

  If you do not need one, or it comes back to `failed`, discard it with `queue-retire` and the same options. One with `capture_processing_failed` is already in Kairos: you lose nothing. The others will not reach it.
- **`automation_not_enabled`.** The automatic capture is off in that project. If it was always off, there is nothing to send: go to the next step. If you turned it off with captures still waiting, they are still in the queue: turn it on again and go back to step 1.
- **`dispatcher_start_timeout` or `dispatcher_not_running`.** The process that sends took too long to start, or it is not running. Run `sync` again.

## What has no replacement

- **The local code tools** (`--code-analysis on`). `kairos-mem` does not read the code of your project. Your agent has its own search.
- **The stdio bridge.** Agents now connect to Kairos over HTTP, [signing in or with a key](../docs/install.md). A program that only speaks stdio cannot connect directly.

## Where the code is

It stays in the history of this repository. The last published commit that has it is `af6db51e7ffcecdf33ab5efb0d92e1116afbf871`, version 0.8.0:

- [the code](https://github.com/daycry/kairos/tree/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client);
- [its guide](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/client/README.md) and [the installation guide of then](https://github.com/daycry/kairos/blob/af6db51e7ffcecdf33ab5efb0d92e1116afbf871/docs/install.md).

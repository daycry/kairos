**English** · [Español](install.es.md)

# Connect a client through MCP

If you use the [Docker or Portainer package](server-install.md), finish the setup first. The temporary code of the assistant is not a key: it expires when the installation ends.

| You want | Do this |
|---|---|
| An agent that reads and saves memories in Kairos | [Sign in, without a key](#connect-by-signing-in-without-a-key) |
| A memory that saves each session on its own | [Install `kairos-mem`](#automatic-memory-with-kairos-mem) |
| CI, or a program that cannot sign in | [Connect with a key](#connect-with-a-key) |
| Leave the earlier client, `@daycry/kairos` | [Change to `kairos-mem`](#leave-the-earlier-client) |

In the portal, **Proyecto → Conectar agente** (Project → Connect an agent) gives you the commands with the address of your server, ready to copy.

## Connect by signing in, without a key

Claude Code, Codex and OpenCode can enter Kairos from 0.7.0 with your account. You need the address of your Kairos followed by `/mcp`, and access to a project.

| Client | Commands |
|---|---|
| Claude Code | `claude mcp add --transport http kairos https://kairos.example.com/mcp`, then `claude mcp login kairos` |
| Codex | `codex mcp add kairos --url https://kairos.example.com/mcp`, then `codex mcp login kairos` |
| OpenCode | Add the server to `opencode.json`, then `opencode mcp auth kairos` |

For OpenCode, the entry is:

```json
{"mcp": {"kairos": {"type": "remote", "url": "https://kairos.example.com/mcp"}}}
```

1. The browser opens Kairos. If you have no session, sign in with Google.
2. Check which application asks. Choose the projects, reading or writing, and 90, 180 or 365 days. Press **Permitir acceso** (Allow access).
3. Go back to the client. `claude mcp list`, `codex mcp list` or `opencode mcp list` shows the connection.

**When the time ends**, or if you revoke the access, the client gets a 401: sign in again. OpenCode asks first whether to do it: answer **Yes**. To revoke it, open **Mi cuenta** (My account). Signing out of Codex or OpenCode only forgets the token on that computer: revoke it in the portal too.

**Other cases:**

- To show the agent only the eight usual tools, use the [short list](integration.md#short-list-of-tools-for-agents).
- For CI, or a program that cannot sign in, [connect with a key](#connect-with-a-key).
- Which applications may register, and Cursor: [OAuth applications](configuration.md#oauth-applications).

## Automatic memory with kairos-mem

[`kairos-mem`](https://github.com/daycry/kairos-mem) is the recommended plugin for Claude Code, Codex, OpenCode 2 and Cursor. It saves the decisions and pending items of each session on your computer and gives them to the agent in the next one. It needs no account. From Kairos 0.7.0 it can also sync that memory with your server.

**With OpenCode 1, stay in `kairos-mem` 1.13.1**, which still works with this server: the later ones need OpenCode 2.

1. [Install it](https://github.com/daycry/kairos-mem#quick-start) in Claude Code or Codex. You need Node.js 20.12 or later, and git. **In Codex, write `/hooks` and approve the ones of kairos-mem**: until then it saves nothing. In OpenCode 2 and Cursor, begin with step 2.
2. Install its command too. The plugins of Claude Code and Codex do not put it in your terminal:

   ```sh
   npm i -g https://github.com/daycry/kairos-mem/releases/download/kairos-mem--v1.14.1/daycry-kairos-mem-1.14.1.tgz
   ```

   Without it, ask your agent to connect the project with Kairos: the plugin has a skill that says how to run each step.
3. In your repository, link the project of Kairos:

   ```sh
   kairos-mem setup --url https://kairos.example.com --project my-project --yes
   ```

   In OpenCode 2 and Cursor, activate it in the same folder, and restart the program:

   ```sh
   kairos-mem setup --client opencode --yes
   ```

   For Cursor, write `cursor` in place of `opencode`.
4. Sign in with `kairos-mem login`. Without a browser on that computer, use `kairos-mem login --device`: it gives a code that you write from another one. In the browser, tick **all** the projects that you use with this Kairos: each sign-in replaces the one before.
5. Check it with `kairos-mem doctor --online`. If it says that the capture of the project is off, whoever manages the project turns it on in **Proyecto → Captura** (Project → Capture).

The plugin does not register the tools of Kairos in your agent. If you also want them, [connect the agent](#connect-by-signing-in-without-a-key).

The address is the one of the portal, without `/app/`, `/v1` or `/mcp/`. The rest is in its own guides: [sync with Kairos](https://github.com/daycry/kairos-mem/blob/main/docs/sync.md) and [troubleshooting](https://github.com/daycry/kairos-mem/blob/main/docs/troubleshooting.md).

## Connect with a key

For CI, and for programs that cannot sign in. The program must support MCP over HTTP.

1. In **Proyecto → Claves** (Project → Keys), create a token for the project with the permissions that the program needs.
2. Save its value in a private file outside the repository. Only the user of the program should be able to read it. Do not paste it into a command line.
3. Register the address of your Kairos followed by `/mcp/`, with the header `Authorization: Bearer` and the token. [Examples for Claude Code, Codex and OpenCode](integration.md#short-list-of-tools-for-agents).
4. Check that the program lists the tools of Kairos, and ask it for the memories of the project.

Use HTTPS for a remote server. A token ends after 90, 180 or 365 days: [rotate it](operations-access.md#rotate-a-key) before that. `kairos-mem` in CI takes the token from a variable: [steps](https://github.com/daycry/kairos-mem/blob/main/docs/sync.md#in-ci).

## Leave the earlier client

The `@daycry/kairos` client (the `kairos install` command) is no longer in this repository. `kairos-mem` replaces it. An installation that you already have goes on working with its `mp_` key, but it gets no more fixes.

- To change, follow [upgrade from 0.4.x](https://github.com/daycry/kairos-mem/blob/main/docs/upgrade-from-0.4.md). Send first what the earlier client still has in its queue, also what failed: [how to do it](../client/README.md#change-to-kairos-mem).
- With Codex, remove the earlier client from all your projects before you register the address of Kairos. If one still has it, Codex does not start there (`url is not supported for stdio`).
- What has no replacement, and where the code and the guides of the earlier client are: [the client has moved](../client/README.md).
- Do not use both in the same project: the agent would have the tools twice, and both would capture.

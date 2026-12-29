**English** · [Español](operations.es.md)

# Operate Kairos

This is the entry to the operations guide: what to look at, what to do and where each procedure is. To install a new server, go to [install the server](server-install.md).

## I want to…

| I want to… | Page |
|---|---|
| <a id="desplegar"></a><a id="si-el-despliegue-se-detiene-en-start"></a><a id="un-despliegue-a-la-vez-deployment_locked---break-lock"></a><a id="imagen-postgresql"></a>Update Kairos | [Update and go back](operations-upgrade.md#update) |
| <a id="retroceso-de-un-despliegue---rollback"></a><a id="etiquetas-locales-de-las-imágenes"></a><a id="retroceso-de-pgvector"></a>Go back to the previous version | [`--rollback`](operations-upgrade.md#go-back-to-the-previous-version---rollback) |
| <a id="compatibilidad-de-la-migración-14"></a>Know what a migration blocks | [Migrations](operations-upgrade.md#what-each-migration-blocks) |
| <a id="ensayar-un-despliegue-en-una-instancia-aislada"></a>Try a change without touching my installation | [Rehearse a deployment](operations-upgrade.md#rehearse-a-deployment) |
| <a id="retirada-del-mcp-interno"></a>Stop using the internal MCP | [Retire the internal MCP](operations-upgrade.md#retire-the-internal-mcp) |
| <a id="inspección-y-copia-de-base"></a><a id="copia-externa-programada-backup-cycle"></a>Make a backup | [Manual copy](operations-backup.md#make-a-copy-now) or [daily external copy](operations-backup.md#scheduled-external-copy) |
| <a id="restaurar-desde-la-copia-externa"></a><a id="probar-una-restauración-sin-sobrescribir-producción"></a>Recover a copy | [With one order](operations-backup.md#restore-and-put-into-service-with-one-order), or [by hand](operations-backup.md#restore-from-the-external-copy) |
| <a id="observabilidad-logs-y-métricas"></a><a id="observabilidad-logs-y-metricas"></a><a id="healthchecks-de-los-servicios"></a><a id="monitorización-y-rendimiento"></a>Know whether Kairos is well and get alerts | [Monitoring and alerts](operations-monitoring.md#what-to-watch) |
| <a id="sonda-de-ida-y-vuelta-admin-probe"></a>Check that it really remembers | [Round-trip probe](operations-monitoring.md#round-trip-probe-and-queue) |
| <a id="claves-y-acceso"></a><a id="salida-oidc-de-memory-egress"></a>Create, rotate or cut off keys | [Keys and access](operations-access.md) |
| <a id="cuota-durante-la-rotación"></a><a id="vías-de-emergencia-y-límites-por-sesión"></a>Raise the limit of a key | [Its own limits](operations-access.md#give-a-key-its-own-limits) |
| <a id="pool-de-conexiones-y-plazos-de-la-base"></a><a id="poda-de-tablas-prune-tables"></a><a id="búsqueda-léxica-por-idioma-y-trigramas"></a><a id="busqueda-lexica-por-idioma-y-trigramas"></a><a id="troceado-de-documentos-y-notas-largas"></a>Improve the performance or delete old data | [Limits, performance and tuning](operations-tuning.md) |
| <a id="rotación-de-logs-y-hostdockerinternal-en-linux"></a><a id="servidor-sin-modelo-de-lenguaje-y-proxy-de-ollama"></a>Connect to my Ollama | [Connect to Ollama](operations-tuning.md#connect-to-ollama) |
| <a id="medir-la-calidad-de-recuperación-retrieval-eval"></a>Measure the quality of the search | [`retrieval-eval`](operations-tuning.md#measure-retrieval-quality-retrieval-eval) |
| <a id="diagnosticar-los-429-de-trabajo"></a><a id="el-worker-sin-base-de-datos-y-los-trabajos-agotados"></a><a id="recuperar-operaciones-de-memoria"></a>Understand an error or a warning | [Troubleshooting](operations-troubleshooting.md) |
| Erase a secret or somebody's data that was stored by mistake | [Erase a text for good](operations-erase.md) |
| <a id="redacción-en-rutas-de-escritura"></a>Know which text is stored and which is hidden | [Redaction](operations-troubleshooting.md#redaction-on-write-routes) |
| Change the model that writes text | Quick package: [change it after the setup](../packaging/standalone/README.md#change-it-after-the-setup). Advanced: [server without a language model](configuration.md#server-without-a-language-model) |
| Set up Google, the public address or the way out to Google | [Google setup](configuration.md#google-setup-in-memory-api) and [way out](operations-access.md#way-out-to-google) |
| Put Cloudflare in front | [Rule that agents need](server-install.md#cloudflare-in-front-of-the-server) |
| Know all the variables | [Configuration](configuration.md) |

## Which installation you have

| | Quick package | Advanced deployment |
|---|---|---|
| What it is | `kairos-compose.yaml` or the ZIP, with Docker or Portainer | The repository and `scripts/deploy-memory.py` |
| Compose project | `kairos` | `knowledge-graphs` |
| Embeddings | Included | Your Ollama server |
| Ports on `127.0.0.1` | 5173 | 5173 (web) and 8790 (API) |
| Backups | [Copy of the volumes](operations-backup.md#copy-the-quick-package) | Commands and a scheduled copy |
| `memory-admin` console | Its account and key commands, [inside `memory-api`](operations-access.md#console-commands) | Yes |

Do not mix them: each installation has its own volumes. Unless it says otherwise, this guide describes the advanced deployment, and its commands run from the root of the repository with the `.env` prepared.

## Operate the quick package

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

If you only downloaded the Compose file, add `-f kairos-compose.yaml` after `docker compose -p kairos`.

```sh
docker compose -p kairos ps -a
docker compose -p kairos logs --tail 100 memory-api
docker compose -p kairos stop
docker compose -p kairos start
```

`prepare`, `memory-migrate` and, after the setup, `seal` appear as finished with code 0: this is normal. The others must be running.

| Symptom | What to do |
|---|---|
| The assistant refuses the code | Read the one of the current `memory-api` container: it changes each time it restarts before the setup is finished |
| The portal refuses the origin | Check the public address of the setup, and that your proxy keeps `Host`, port and origin |
| The setup stops while saving | Check the free space, restart the API and open the portal again |
| After a restart the assistant appears again | **Do not finish the setup.** Check the project name and that the original volumes are attached |
| `prepare` says that `installed.json` is missing | Do not create new volumes. Restore the [original set](operations-backup.md#copy-the-quick-package) |

Its volumes hold keys and passwords. Keep them together and protect the copies.

### Change the text generation

An administrator asks for the change in **Diagnóstico → Salud** (Diagnostics → Health). Apply it on the server:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure
```

It shows the change, asks you to confirm it and, if needed, asks for the key. The API and the worker then restart by themselves; the API stops answering for between 30 and 65 seconds, measured on a busy computer. [All the steps](../packaging/standalone/README.md#change-it-after-the-setup).

From the console you can see what is in use, leave a change or withdraw it. No option takes a key:

```sh
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-status
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-request --provider openai --model model-id --extraction
docker compose -p kairos exec memory-api python -m memory_platform.admin generation-cancel
```

| Symptom | What to do |
|---|---|
| The panel still says **Pendiente** (Pending) | Nobody has run `reconfigure`, or it was cut before the end. Run it again: it usually says whether the earlier attempt was finished or discarded. If it says nothing, look at [what to do](../packaging/standalone/README.md#change-it-after-the-setup) |
| The change is applied but the earlier model is still in use | Restart `memory-api` and `memory-worker` with `docker compose -p kairos restart memory-api memory-worker` |
| `reconfigure` says that the settings are not sealed | Run `docker compose -p kairos up -d`, wait for `seal` to end and repeat |

The audit keeps who asked for each change and when it was applied (`generation.requested`, `generation.cancelled` and `generation.applied`), without the key. In the advanced deployment the panel is read only: [change it in `.env`](configuration.md#server-without-a-language-model).

## Services of the advanced deployment

| Service | What it does |
|---|---|
| `memory-postgres` | Stores the data. It publishes no port |
| `memory-api` | API of the server, at `127.0.0.1:8790` |
| `memory-worker` | Indexes what is stored |
| `memory-mcp` | Serves the agents at `/mcp/` |
| `memory-web` | Portal and single entry, at `127.0.0.1:5173` |
| `memory-egress` | The only way out to the Internet: Google, the hosts of `MEMORY_OAUTH_CIMD_HOSTS` and the webhook of the alerts |
| `ollama` | Proxy to your Ollama server |
| `memory-migrate`, `memory-bootstrap`, `memory-files` | Prepare the schema, the first user and the folder of the copies, and end |
| `memory-admin` | Console of the operator. It runs command by command |
| `memory-backup`, `memory-probe`, `memory-alerts` | Optional: external copy, probe and alerts |

The ports only listen on the host itself. To enter from outside, put an HTTPS proxy in front of `5173`, set `MEMORY_PUBLIC_URL`, `MEMORY_ALLOWED_ORIGINS` and `MEMORY_COOKIE_SECURE=1`, and register the new return address in your Google client ([remote server](server-install.md#install-on-a-remote-server)). Do not publish `8790`.

## Regular review

**Every day**, or better with alerts:

- `docker compose ps`: nothing `unhealthy` or restarting.
- The last external copy went well.
- The probe gives `probe_ok` and the queue does not grow.

**Every month:**

- Free disk space.
- Keys and sessions that nobody uses, and people who are no longer there.
- [`prune-tables --dry-run`](operations-tuning.md#delete-old-data-prune-tables).
- An old copy, verified in the destination.

**Every quarter**, and when you change the destination or the key: really [restore a copy](operations-backup.md#restore-from-the-external-copy).

## Check an installation

After you install, update or go back:

1. `docker compose ps`: all the services healthy.
2. Enter the portal with Google and see that your projects are there.
3. Search for something that you know exists and open its detail.
4. In a test project with capture on, store a memory. Wait until **Diagnóstico → Operaciones** (Diagnostics → Operations) shows it as "Verificado" (Verified) and find it with other words.
5. From a machine with an agent, run `kairos-mem doctor --online`. Without the plugin, ask the agent to search in Kairos.
6. Look in **Diagnóstico → Operaciones** for failed jobs.

`admin probe` makes the [path of step 4](operations-monitoring.md#round-trip-probe-and-queue) automatically. An answer from `/health/ready` is not enough: it checks neither the worker nor the model.

## What you must never do

- **`docker compose down -v`**, or delete the volumes of your installation. You lose all the data.
- Change the name of the project or of the volumes: an empty database would start.
- Restore a copy over the database in use.
- Keep the copies only on the same server, or their private key on it.
- Use `--fresh` in an installation that already has data.
- Commit `.env`, `.private/`, keys or `rclone.conf` to the repository.
- Delete the queue of a client because "it is stuck": it holds captures that are not in the server yet.

## What to include in an incident

- Date, time and time zone.
- Version of the server and of the client, and whether you use the quick package or the advanced one.
- Service, error code and `request_id` (header `X-Request-ID`).
- Identifier of the job, event or document, and its version.
- What you did just before: an update, a copy, a configuration change.

Remove keys, cookies, e-mail addresses, network addresses and private content before you share logs. If you think it is a security problem, do not publish the details: contact the maintainer of the project in private.

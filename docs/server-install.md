**English** · [Español](server-install.es.md)

# Install the server from scratch

This guide installs a new instance. To update a quick install that already has data, go to [update from 0.14.0](#update-from-0140), [from 0.13.0](#update-from-0130), [from 0.12.1](#update-from-0121), [from 0.12.0](#update-from-0120), [from 0.11.0](#update-from-0110), [from 0.10.0](#update-from-0100), [from 0.9.0](#update-from-090), [from 0.8.0](#update-from-080), [from 0.7.0](#update-from-070), [from 0.6.0](#update-from-060) or [from 0.5.0](#update-from-050); for an advanced deployment, use [operations and recovery](operations-upgrade.md#update). To connect an agent to a server that already works, use [client installation](install.md).

| Kind | For whom | Embeddings |
|---|---|---|
| [Quick install package](#quick-install-package) | One host with Docker or Portainer | E5 Small included, on CPU |
| [Advanced deployment](#advanced-deployment-from-the-repository) | Those who run the server with the operator scripts | Your Ollama server |

## Quick install package

For a new instance, use Docker Engine 28+ and Compose 2.33.1+ on Linux x86-64, or Docker Desktop with Linux x86-64 containers. The package works on CPU, without Ollama. People sign in to the portal with Google, so you need a Google account that can create a client in [Google Cloud](https://console.cloud.google.com/auth/clients), which is free. Agents use API keys and do not need Google.

[**Download kairos-compose.yaml**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Latest release](https://github.com/daycry/kairos/releases/latest)

Choose **one** way for a new installation. Docker and Portainer can download the five images from `ghcr.io/daycry/kairos`. If the host has no connection, or the Compose file is not yet listed under **Assets**, use the offline ZIP.

### Docker Compose

Save [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) in an empty folder and open a terminal there. On Linux you can also download it with `curl -fLO https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml`.

Since 0.5.0, the file pins every image by its digest (`ghcr.io/daycry/kairos:<version>-<role>@sha256:…`): Docker downloads exactly the published content even if a tag changes. To check the file, save `kairos-compose.yaml.sha256` of the same release next to it and run `sha256sum -c kairos-compose.yaml.sha256`; it must answer `OK`.

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

If the API is still starting, wait a few seconds and repeat only the second command. In Git Bash on Windows, put `MSYS_NO_PATHCONV=1` before that command, or use PowerShell.

### Portainer Standalone

1. Open **Stacks → Add stack**, name it `kairos` and choose **Upload**.
2. Upload [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) and press **Deploy the stack**. The host needs access to `ghcr.io`. On a local machine you can leave the default variables.
3. In **Containers**, open the console of `memory-api`, choose `/bin/sh` and run `cat /tmp/kairos-setup-code`.

### First access

Open [the portal on the Docker host](http://127.0.0.1:5173/). On a remote server, first prepare an HTTPS proxy with a domain name that keeps the Host header and the origin of the browser: Google accepts neither IP addresses nor HTTP outside the machine itself. The initial configuration publishes the port only on the host itself.

1. Type the temporary code.
2. In a new Google Cloud project, Google first asks for the consent screen: application name, contact e-mail and audience. If you leave the application in testing mode, add to its test users the e-mail of everyone who will sign in.
3. The assistant shows the return address, for example `http://127.0.0.1:5173/oauth/google/callback`, with a button to copy it. In [Google Cloud, Clients](https://console.cloud.google.com/auth/clients), create a client of type **Web application** and add that address, exactly as it is, under **Authorized redirect URIs**.
4. Copy the ID and the secret of the client into the assistant, and type your Google e-mail.
5. In **Memoria** (Memory), leave generation off or select the functions and the provider. Review the address and press **Instalar Kairos** (Install Kairos).

When the portal comes back, press **Entrar con Google** (Sign in with Google) with that e-mail: you will be the user `admin`. You have 72 hours for that first sign-in. Then open **Proyecto → Captura** (Project → Capture) to create your first project. The code disappears after the setup. If the portal does not come back, see [operations](operations.md).

If the 72 hours run out, or you typed the wrong e-mail, prepare another link with the right one. With the ZIP, leave out `-f kairos-compose.yaml`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username admin --email admin@example.com
```

## Offline installation with the ZIP

[**Download Kairos 0.14.1 · Linux x86-64 · 420 MB ZIP**](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Latest release](https://github.com/daycry/kairos/releases/latest)

In [GitHub Releases](https://github.com/daycry/kairos/releases/latest), open **Assets** and choose the ZIP that ends in `-linux-amd64.zip`. The **Source code** files contain only the source. Download also the `.sha256` file of the same version if you want to verify the ZIP before you extract it.

On Linux, save both files together and run this command from the download folder.

```sh
sha256sum -c kairos-0.14.1-linux-amd64.zip.sha256
```

In PowerShell, compare the result of `Get-FileHash .\kairos-0.14.1-linux-amd64.zip -Algorithm SHA256` with the value in the `.sha256` file. If they differ, download both files again.

Extract the ZIP into a new folder and choose one of the two ways below. For local use you do not need to set variables or install Python, Ollama or another model.

### Docker Compose without a connection

From the extracted folder, run these commands. To change the port or the network, read the [configuration](configuration.md) first.

```sh
docker image load -i images.tar
docker compose -p kairos up -d
docker compose -p kairos exec memory-api cat /tmp/kairos-setup-code
```

If the API is still starting, wait a few seconds and repeat the last command.

### Portainer without a connection

1. In **Images → Import**, load `images.tar` and check the five images of `images.json`. If the proxy limits the upload, run `docker image load -i images.tar` on the target host.
2. In **Stacks → Add stack → Upload**, create the stack `kairos` with `compose.yaml`. Use the local images. You can load `variables.env` before you press **Deploy the stack**.
3. In **Containers**, open the console of `memory-api` with `/bin/sh` and run `cat /tmp/kairos-setup-code`.

### Finish the setup

Follow the steps of the [first access](#first-access). Search and agents work without a connection. To sign in to the portal, the server and the browser must reach Google.

## Update from 0.14.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.14.0.yaml`. The database stays at version 24 of the schema, there is nothing to change in your `.env`, and nobody has to sign in again.

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.14.0.yaml up -d
```

You lose nothing: both versions keep the data in the same way. The [package guide](../packaging/standalone/README.md#update-from-0140) has the details, also for the ZIP and Portainer.

## Update from 0.13.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.13.0.yaml`. The database stays at version 24 of the schema, there is nothing to change in your `.env`, and nobody has to sign in again. From the first day, the worker deletes by itself [the vectors that nobody uses any more](operations-tuning.md#the-vectors-that-nobody-uses-any-more); no text is lost.

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.13.0.yaml up -d
```

You lose nothing: both versions keep the data in the same way. The [package guide](../packaging/standalone/README.md#update-from-0130) has the details, also for the ZIP and Portainer.

## Update from 0.12.1

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.12.1.yaml`. The database stays at version 24 of the schema, and there is nothing to change in your `.env`. The worker now does [two jobs at a time](operations-tuning.md#one-lane-or-two): if the same Ollama does the extraction and the embeddings, read first when one suits you better.

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.12.1.yaml up -d
```

You lose nothing: both versions keep the data in the same way. The [package guide](../packaging/standalone/README.md#update-from-0121) has the details, also for the ZIP and Portainer.

## Update from 0.12.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.12.0.yaml`. The database stays at version 24 of the schema, and there is nothing to change in your `.env`. If you use `kairos-mem`, [update it to 1.12.0 too](install.md#automatic-memory-with-kairos-mem).

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.12.0.yaml up -d
```

You lose nothing: both versions keep the data in the same way. The [package guide](../packaging/standalone/README.md#update-from-0120) has the details, also for the ZIP and Portainer.

## Update from 0.11.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060): they stop the services before the database goes to version 24 of the schema, and they have to be stopped. Rename your earlier file to `kairos-compose-0.11.0.yaml`. There is nothing to change in your `.env`. If you ever erased a text with `erase-text --version`, look after the update for [the titles that it may have left](operations-upgrade.md#titles-that-an-earlier-erasure-left).

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.11.0.yaml up -d
```

You lose no data. **The archived memories are seen again and the trash is gone** until you update again: see [what changes when you go back](operations-upgrade.md#go-back-to-0110). If you erased a text for good, read first [what happens to it when you go back](operations-erase.md#with-an-earlier-version-of-kairos). The [package guide](../packaging/standalone/README.md#update-from-0110) has the details, also for the ZIP and Portainer.

## Update from 0.10.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060): they stop the services before the database goes to version 24 of the schema, and they have to be stopped. Rename your earlier file to `kairos-compose-0.10.0.yaml`. There is nothing to change in your `.env`. If you ever erased a text with `erase-text --version`, look after the update for [the titles that it may have left](operations-upgrade.md#titles-that-an-earlier-erasure-left).

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.10.0.yaml up -d
```

You lose no data. The usage counts stay in the database: 0.10.0 neither shows them nor adds to them, and they are used again when you update again. The archived memories are seen again and the trash is gone: see [what changes when you go back](operations-upgrade.md#go-back-to-0110). If you erased a text for good, read first [what happens to it when you go back](operations-erase.md#with-an-earlier-version-of-kairos). The [package guide](../packaging/standalone/README.md#update-from-0100) has the details, also for the ZIP and Portainer.

## Update from 0.9.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.9.0.yaml`. There is nothing to change in your `.env`.

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.9.0.yaml up -d
```

You lose no data. If you erased a text for good, read first [what an earlier version does with it](operations-erase.md#with-an-earlier-version-of-kairos). The [package guide](../packaging/standalone/README.md#update-from-090) has the details, also for the ZIP and Portainer.

## Update from 0.8.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Check your `.env` first: some variables did nothing in 0.8.0 and now count. If you use HTTPS, everybody signs in to the portal again once. Then follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.8.0.yaml`.

To go back, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.8.0.yaml up -d
```

You lose no data. The [package guide](../packaging/standalone/README.md#update-from-080) has the details, also for the ZIP and Portainer.

## Update from 0.7.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.7.0.yaml`.

### Go back to 0.7.0

If you ran `reconfigure` to change the language model and it was cut halfway, **run it again before you go back**, or start the new Compose file again with `up -d`. Version 0.7.0 cannot finish that change, and the extraction of learnings would fail. Then, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose-0.7.0.yaml up -d
```

The [package guide](../packaging/standalone/README.md#go-back-to-070) has the details, also for the ZIP and Portainer.

## Update from 0.6.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Data, accounts, keys, settings and the Google client are kept. **Do not run `configure-google`**: it is only for installations without a Google client, or to change it.

1. If a program of yours creates or rotates keys with `POST /v1/keys`, [change it first](../CHANGELOG.md).
2. Rename your `kairos-compose.yaml` to `kairos-compose-0.6.0.yaml`, which you need to go back, and save the one of the new version in its place. Download its images, without stopping anything:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml pull
   ```

3. Stop the stack and copy its six volumes with [`kairos-backup`](operations-backup.md#copy-the-quick-package), giving it the Compose file of the earlier version. The copy leaves the stack stopped. Agents and the portal stop until step 4 ends. On Linux or macOS:

   ```sh
   docker compose -p kairos stop
   sh kairos-backup.sh copy --compose kairos-compose-0.6.0.yaml
   ```

   On Windows, the second line is `powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy -Compose kairos-compose-0.6.0.yaml`.
4. From the same folder and with the same `.env`, run:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

The portal can take two or three minutes to come back. People and agents enter as before.

With the ZIP, extract it into another folder and copy your `.env` there. In step 2 run `docker image load -i images.tar` in it, in step 3 leave out `--compose` and its file, and in step 4 leave out `-f kairos-compose.yaml`. Do not delete the earlier folder: you need it to go back. With Portainer, update the stack with the new Compose file.

**To go back**, first revoke the `mpo_` tokens you have created, because [0.6.0 does not treat them well](operations-upgrade.md#go-back-to-060). Then run the same command with `kairos-compose-0.6.0.yaml`. The [package guide](../packaging/standalone/README.md#go-back-to-060) has the details.

## Update from 0.5.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Release 0.5.0 used a password. From this version on, people sign in only with Google. Data, keys, permissions and settings are kept. First stop the stack and copy all its volumes [by hand](operations-backup.md#by-hand-without-the-script). Then rename your `kairos-compose.yaml` to `kairos-compose-0.5.0.yaml`, which you need to go back, save the one of the new version in its place and run, from the same folder and with the same `.env`:

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml run --rm configure-google
docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-mcp memory-web
```

The second command shows the exact address to register in Google and asks for the client ID, the secret and your Google e-mail. If it is interrupted, repeat it. Agents and the portal stop from the copy until the first command ends: what the copy and the download of the images take. The database only gains one index. From then on agents work with their keys, and until you finish the portal says that Google is not configured. The portal can take a minute to come back after the third command. Then press **Entrar con Google** (Sign in with Google) within 72 hours.

With the ZIP, run `docker image load -i images.tar` first and leave out `-f kairos-compose.yaml`. With Portainer, update the stack and run the second command in a terminal of the host. The [package guide](../packaging/standalone/README.md#update-from-050) has the details, the other accounts and how to change the client later.

## Build the package

### Build the ZIP from the source code

To build it from the repository, open a terminal at its root and use Python 3.11+ with Docker running, on a Linux x86-64 host or on Docker Desktop with Linux x86-64 containers. The first build downloads dependencies and verifies the weights of E5.

```sh
python -m pip install PyYAML==6.0.3
python packaging/standalone/bundle.py
```

The ZIP and its extracted folder are left in `.cache/`. Use `SHA256SUMS` to check the files. The [package guide](../packaging/standalone/README.md) also travels inside the ZIP.

### Publish the registry file of a release

Run the **Publish Kairos images** workflow with the SHA-256 of the ZIP of the release. It tests the images of that ZIP first: it starts Kairos with a stand-in for the embeddings and runs the integration test, and it starts the `inference` image on its own, without network, and asks it for one embedding. If something fails, it uploads no tag. Then it publishes those same images and compares what the registry holds with what was tested. It never replaces a tag that exists. When it ends, its `kairos-compose` artifact holds five files: `kairos-compose.yaml`, made from the published digests, the two backup scripts, which are the ones of that ZIP, and their hashes, `kairos-compose.yaml.sha256` and `kairos-backup.sha256`. Attach **all five** to the release:

```sh
gh run download <run> --name kairos-compose --dir kairos-compose
cd kairos-compose
sha256sum -c kairos-compose.yaml.sha256 kairos-backup.sha256
gh release upload v<version> kairos-compose.yaml kairos-compose.yaml.sha256 kairos-backup.sh kairos-backup.ps1 kairos-backup.sha256 --repo daycry/kairos
```

To make them by hand, save the five `image@sha256:…` lines of the workflow summary in `digests.txt` and run `python packaging/standalone/bundle.py registry --digests digests.txt`. The five files are left in `.cache/kairos-<version>-linux-amd64/`. Without `--digests`, the bundler refuses to generate them.

### Change the recommended version of kairos-mem

The portal gives the command that installs `kairos-mem` with a fixed version. After **each** release of `kairos-mem`, change `recommendedKairosMem` in `web/src/agent-panel.ts` and the same command in `docs/install.md`, `client/README.md` and their Spanish versions. A test compares them. Check first that the package of that version is already attached to its release, because the command downloads it. The change reaches people with the next version of Kairos.

## Advanced deployment from the repository

The rest of the guide describes the installation with the Compose file of the repository and an external Ollama server. Choose it if you need to manage the deployment with the operator scripts.

## Requirements

- Docker Desktop running on Windows, or Docker Engine 28 or later and Compose 2.33.1 or later on Linux. The Compose file uses `gw_priority` for the ingress gateway and `volume.subpath` to mount subdirectories of volumes.
- Python 3.11 or later for the operator scripts. The backend and its dependencies are built inside Docker.
- Git.
- Network access to download the images and dependencies during the first build.
- A reachable Ollama server with the configured models available and, for cloud models, its authorized session. The `ollama` service of the Compose file is a proxy to that server; it does not install or download models itself.

Local access uses `5173` for the web and `8790` for the API. Check that both ports are free. PostgreSQL does not publish its port. The volumes have stable names, to keep existing installations: do not start another copy of the repository expecting an independent instance.

## Download and prepare the configuration

From a working folder:

```powershell
git clone https://github.com/daycry/kairos.git
cd kairos
git checkout $(git describe --tags --abbrev=0 --match "v*")
Copy-Item -LiteralPath .env.example -Destination .env
```

The third command moves to the last published version: `main` can be ahead of it. On Linux and macOS, use `cp .env.example .env` instead of `Copy-Item …`.

The root of the repository holds `docker-compose.yml`, `.env.example` and the folders `server`, `mcp`, `web`, `ollama-proxy`, `packaging`, `scripts` and `docs`.

Edit `.env` with the [configuration reference](configuration.md). On Windows, the example uses `C:/docker-secrets/knowledge-memory` for the secrets, outside the repository. Keep the embeddings model and the Ollama target if you already have them ready. The default embeddings model of this distribution is `nomic-embed-text`; `MEMORY_LLM_MODEL` has no default and is only needed if you enable extraction or generated answers. A new installation must check that its provider allows it to use them.

On Linux, choose a private path that the operator and Docker can reach, such as `/srv/kairos/secrets`, and set that same path in `MEMORY_SECRETS_DIR`. The target `host.docker.internal` of the example is meant for Docker Desktop: elsewhere, set an Ollama target that the container can really reach.

Set `MEMORY_SECRETS_DIR` before you use Compose. Its directory must be outside the repository and outside synchronized folders. The deployment checks both the lexical and the resolved paths, and ends with `secrets_dir_unsafe` if the location is unsafe. It checks OneDrive, Dropbox, GoogleDrive and Google Drive (including names with those prefixes), My Drive, Mi unidad, Shared drives, Unidades compartidas, iCloud Drive, iCloudDrive, Mobile Documents and Library/CloudStorage. It also checks the paths set by OneDrive, OneDriveCommercial and OneDriveConsumer, and the Dropbox accounts in `Dropbox/info.json` under `LOCALAPPDATA` and `APPDATA` on Windows.

Do not copy credentials into `.env.example`, the README or the repository. Git ignores `.env` and `.private`.

Kairos has no passwords: people sign in to the portal with Google, and without a Google client nobody can get in. Configure it before you install, with the variables of [Google setup](configuration.md#google-setup-in-memory-api). Create the directory of `MEMORY_SECRETS_DIR` yourself (on Linux, `install -d -m 700 /srv/kairos/secrets`) and save the secret of the client, on one line, in its file `google_client_secret`: the installer keeps it.

## First installation

Go to the root of the repository. First show the plan, without starting services or creating secrets:

```powershell
python scripts/deploy-memory.py
```

Only on a new Windows installation, apply it:

```powershell
python scripts/deploy-memory.py --apply --fresh --secret-dir C:/docker-secrets/knowledge-memory --google-email admin@example.com
```

On Linux, use the path you set in `.env`:

```sh
python3 scripts/deploy-memory.py --apply --fresh --secret-dir /srv/kairos/secrets --google-email admin@example.com
```

Change `admin@example.com` to the address of your Google account: it will be the first administrator.

The script checks Docker, prepares the missing private files, builds the images, starts the database, applies the migrations and prepares the initial user. It does not replace existing secrets. If it finds an existing installation, it keeps the data and makes a copy before migrating. Do not use `--fresh` to work around a problem with a volume or with credentials.

The deployment has ended well when it prints `Kairos deployment verified`. On a first installation that line goes on with `; /mcp not checked: …`, which is normal: there is no key yet. If a warning after it says that nobody can sign in, it names what is missing. If a phase fails, the next ones do not run. Inspect the state before you repeat. A correct build or an HTTP 200 does not replace the final check of the MCP tools and the document manifests.

## First access and first project

Open `http://127.0.0.1:5173/app/` and press **Entrar con Google** (Sign in with Google) with the account you gave in `--google-email`. The first time, it is linked to the user `admin`. You have 72 hours (`MEMORY_INVITE_TTL`). If the time runs out, the address was wrong or you installed without that option, prepare another link:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin@example.com
```

On Windows, restrict the NTFS permissions of the private folder to the operator and to the access Docker Desktop needs. The [identity guide](identity.md) explains how to invite other people.

In **Proyecto → Captura** (Project → Capture), create the project and choose its capture policy. In **Proyecto → Compartir** (Project → Share), give access to other people. The installation does not import repositories, conversations or pending candidates. Capture starts off in new projects. To connect Claude Code, Codex, OpenCode or Cursor, copy the commands of **Proyecto → Conectar agente** (Project → Connect an agent): you do not need a key. [Client installation](install.md) has the other cases.

Try a synthetic memory, check its receipt and its processing, and find it by its project and origin. The [user manual](manual.md) explains the views, filters, rules, work and queries.

## Install on a remote server

Use a DNS name and an HTTPS proxy. The example [Caddyfile.example](../server/memory_platform/Caddyfile.example) forwards to the local web. If the VPS uses HestiaCP, its nginx acts as the proxy: follow [Install the server on a VPS with HestiaCP](server-install-hestia.md), which includes the templates, the precautions to share the server and the use of Portainer. Keep `5173` and `8790` bound to loopback; do not expose PostgreSQL.

Before you recreate the services, set `MEMORY_PUBLIC_URL` and `MEMORY_ALLOWED_ORIGINS` to the exact HTTPS origin, set `MEMORY_COOKIE_SECURE=1`, and register `<origin>/oauth/google/callback` as a redirect URI of your Google client. An origin is the scheme and the domain, without paths or a final slash. For the clients, the base URL is the HTTPS address of the server, and MCP is at `/mcp/`; they need no access to remote folders.

On the VPS, check the chain Caddy → `portal-edge` → nginx → API. The deployment script opens no session, so it does not check that the IP of the client arrives: follow the manual check in [Keys and access](operations-access.md#login-limits-and-the-client-address).

### Cloudflare in front of the server

If the domain goes through Cloudflare, its **Browser Integrity Check** rejects the requests of MCP clients (Claude Code, Codex, OpenCode, `kairos-mcp`) because they lack the signature of a browser. The symptom is a **403 with error 1010** (`browser_signature_banned`; it can also be another 1xxx, such as 1020) at `/mcp`, even with a valid credential and a healthy server.

Create **one configuration rule** (Rules → Configuration Rules) that turns Browser Integrity Check off for these paths of the public hostname (here, `kairos.example.com`):

| Paths | What for |
|---|---|
| `/mcp` (and `/mcp/`) | the MCP endpoint |
| `/.well-known/` | the OAuth metadata that clients read before they sign in |
| `/oauth/` | the return from Google (`/oauth/google/callback`) and the sign-in of the OAuth applications |

Example expression: `(http.host eq "kairos.example.com") and (starts_with(http.request.uri.path, "/mcp") or starts_with(http.request.uri.path, "/.well-known/") or starts_with(http.request.uri.path, "/oauth/"))`, with **Browser Integrity Check: Off**. If you have WAF or "Bot Fight Mode" rules that also act on those paths, give them an equivalent exception. Do not turn the check off for the rest of the domain: the portal stays protected.

**How to recognise it.** `memory-admin probe` (and the `memory-probe` service) calls **`blocked_by_proxy`** a 403 that carries the `cf-ray` header **and** a Cloudflare 1xxx error in the body (`error_code` between 1000 and 1999, or the text `error code: 1xxx`). It tells it apart from `unauthorized`, which is a credential the server rejected. With `blocked_by_proxy`, do not revoke or rotate the key: fix the rule. A 403 with `cf-ray` but no 1xxx error, or a 1010 without `cf-ray`, is still whatever the server says. The probe does not print what the proxy said, only the code.

## Update, check and recover

On an existing installation, get the code of the new version as in [Update Kairos](operations-upgrade.md#update) and run the command below. From 0.5.0, first [set up the sign-in with Google](operations-upgrade.md#from-050-sign-in-with-google): without it nobody can enter the portal.

```powershell
python scripts/deploy-memory.py --apply
```

The procedure keeps configuration, secrets, models and volumes; it does not change the capture policy or send sources again. To go from 0.4.x to 0.14.1, add `--stop-services-before-migrate` and plan a maintenance window. `--rollback` returns to the previous images ([rollback](operations-upgrade.md#go-back-to-the-previous-version---rollback)). To diagnose without changing services:

```powershell
python scripts/diagnose-deployment.py
```

The deployment records its private result in `.private/deployment-status.json`. To check the tools and the documents too, use `--verify-key-file` with an existing key that can read the necessary projects. Copies, isolated restores, recovery of jobs and connection problems are covered in [operations](operations.md).

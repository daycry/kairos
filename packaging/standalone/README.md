**English** · [Español](README.es.md)

# Kairos · Quick install on Docker or Portainer

A package for one Linux x86-64 host with Docker Engine 28+, or Docker Desktop with Linux containers. It needs Compose 2.33.1+ for the priority of the networks. In Portainer, use Docker Standalone with a compatible Compose engine. It is not prepared for Swarm. The distribution ZIP includes the models and the images.

People sign in to Kairos with a Google account. There are no passwords. Agents use API keys and do not need Google.

The portal and the setup assistant are in Spanish. This guide gives the label you see on screen, with its translation.

## Before you start

1. **Decide the final address.** On the machine itself, `http://127.0.0.1:5173` or `http://localhost:5173` will do: always use the same one. On a remote server, first prepare an HTTPS proxy with a domain name that keeps the Host header and the origin of the request. Google accepts neither IP addresses nor HTTP outside the machine itself.
2. **Have a Google account at hand** that can create a client in [Google Cloud, Clients](https://console.cloud.google.com/auth/clients). It is free. The assistant shows you the exact address to register.

## Installation from the registry

[**Download kairos-compose.yaml**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Latest release](https://github.com/daycry/kairos/releases/latest)

Choose **one** way for a new installation. Docker and Portainer download the five images from `ghcr.io/daycry/kairos`. If the host has no connection, or the Compose file is not yet listed under **Assets**, use the offline ZIP.

### Docker Compose

Save [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) in an empty folder and open a terminal there. On Linux you can also download it with `curl -fLO https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml`. To check that the file is the published one, save `kairos-compose.yaml.sha256` of the same version next to it and run `sha256sum -c kairos-compose.yaml.sha256`; it must answer `OK`. Release 0.4.2 does not have it. Since 0.5.0, every image is pinned by its digest: Docker downloads exactly the published content even if a tag changes.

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

Open [the portal on the Docker host](http://127.0.0.1:5173/) or the final HTTPS address, and follow the assistant:

1. **Código** (Code). Type the temporary code. It changes if you restart the API before you finish.
2. **Google.** In a new Google Cloud project, Google first asks for the consent screen: application name, contact e-mail and audience. If you leave the application in testing mode, add to its test users the e-mail of everyone who will sign in. The assistant shows the return address, for example `http://127.0.0.1:5173/oauth/google/callback`, with a button to copy it. In Google, create a client of type **Web application** and add that address under **Authorized redirect URIs**. Copy the ID and the secret of the client into the assistant, and type your Google e-mail.
3. **Memoria** (Memory). Leave text generation off, or choose a provider and the functions.
4. **Confirmación** (Confirmation). Review the address and press **Instalar Kairos** (Install Kairos).

When the portal comes back, press **Entrar con Google** (Sign in with Google) with that e-mail: you will be the user `admin`. You have 72 hours for that first sign-in. Then open **Proyecto → Captura** (Project → Capture) and create your first project.

If the 72 hours run out, or you typed the wrong e-mail, prepare another link with the right one. With the ZIP, leave out `-f kairos-compose.yaml`; with Portainer, run in the console of `memory-api` the part that starts with `python`:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username admin --email admin@example.com
```

## Offline installation with the ZIP

[**Download Kairos 0.14.1 · Linux x86-64 · 420 MB ZIP**](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Latest release](https://github.com/daycry/kairos/releases/latest)

In [GitHub Releases](https://github.com/daycry/kairos/releases/latest), open **Assets** and choose the ZIP that ends in `-linux-amd64.zip`. The **Source code** files contain only the source. Download also the `.sha256` file of the same version to verify the ZIP before you extract it.

On Linux, save both files together and run this command from the download folder.

```sh
sha256sum -c kairos-0.14.1-linux-amd64.zip.sha256
```

In PowerShell, compare the result of `Get-FileHash .\kairos-0.14.1-linux-amd64.zip -Algorithm SHA256` with the value in the `.sha256` file. If they differ, download both files again.

Extract the ZIP into a new folder and choose one of the two ways below. For local use you do not need to set variables or install Python, Ollama or another model. Search and agents work without a connection; to sign in to the portal, the server and the browser must reach Google.

### Docker Compose without a connection

Open a terminal in the folder that holds `compose.yaml`.

```sh
docker image load -i images.tar
docker compose -p kairos up -d
docker compose -p kairos exec memory-api cat /tmp/kairos-setup-code
```

Wait for the API to start before you ask for the code, and follow the steps of the [first access](#first-access).

### Portainer without a connection

1. In the target environment, open **Images → Import** and load `images.tar`. If the proxy limits the size of the uploads, run `docker image load -i images.tar` on that host. Check that the five `kairos-local/*` images described in `images.json` are loaded.
2. Open **Stacks → Add stack → Upload**, use the name `kairos` and upload `compose.yaml`. Use the local images, without forcing new downloads. You can load `variables.env`, or give only the values you want to change.
3. Press **Deploy the stack**. The jobs `prepare` and `memory-migrate` end with code 0. It is normal that the other services wait for the assistant. The `seal` job waits for it too, and ends with code 0 when the setup finishes.
4. In **Containers**, open the console of `memory-api`, choose `/bin/sh` and run `cat /tmp/kairos-setup-code`. Follow the steps of the [first access](#first-access).

## Update from 0.14.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.14.0.yaml`. The database stays at version 24 of the schema, there is nothing to change in your `.env`, and nobody has to sign in again.

### Go back to 0.14.0

Start the Compose file of 0.14.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.14.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.14.0.yaml up -d
```

With the ZIP, run it in the folder of 0.14.0 without `-f kairos-compose-0.14.0.yaml`. With Portainer, put the 0.14.0 file back in the stack. You lose nothing: both versions keep the data in the same way.

## Update from 0.13.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.13.0.yaml`. The database stays at version 24 of the schema, there is nothing to change in your `.env`, and nobody has to sign in again. From the first day, the worker deletes by itself [the vectors that nobody uses any more](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.md#the-vectors-that-nobody-uses-any-more); no text is lost.

### Go back to 0.13.0

Start the Compose file of 0.13.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.13.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.13.0.yaml up -d
```

With the ZIP, run it in the folder of 0.13.0 without `-f kairos-compose-0.13.0.yaml`. With Portainer, put the 0.13.0 file back in the stack. You lose nothing: both versions keep the data in the same way.

## Update from 0.12.1

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.12.1.yaml`. The database stays at version 24 of the schema. There is nothing to change in your `.env`, and nobody has to sign in again. The worker now does [two jobs at a time](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.md#one-lane-or-two): if the same Ollama does the extraction and the embeddings, read first when one suits you better.

### Go back to 0.12.1

Start the Compose file of 0.12.1, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.12.1/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.12.1.yaml up -d
```

With the ZIP, run it in the folder of 0.12.1 without `-f kairos-compose-0.12.1.yaml`. With Portainer, put the 0.12.1 file back in the stack. You lose nothing: both versions keep the data in the same way.

## Update from 0.12.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.12.0.yaml`. The database stays at version 24 of the schema. There is nothing to change in your `.env`, and nobody has to sign in again. If you use `kairos-mem`, update it to 1.12.0 too: [why](https://github.com/daycry/kairos/blob/main/CHANGELOG.md).

### Go back to 0.12.0

Start the Compose file of 0.12.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.12.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.12.0.yaml up -d
```

With the ZIP, run it in the folder of 0.12.0 without `-f kairos-compose-0.12.0.yaml`. With Portainer, put the 0.12.0 file back in the stack. You lose nothing: both versions keep the data in the same way.

## Update from 0.11.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060): they stop the services before the database goes to version 24 of the schema, and they have to be stopped. Rename your earlier file to `kairos-compose-0.11.0.yaml`. There is nothing to change in your `.env`, and nobody has to sign in again. If you ever erased a text with `erase-text --version`, look after the update for [the titles that it may have left](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.md#titles-that-an-earlier-erasure-left).

### Go back to 0.11.0

Start the Compose file of 0.11.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.11.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.11.0.yaml up -d
```

With the ZIP, run it in the folder of 0.11.0 without `-f kairos-compose-0.11.0.yaml`. With Portainer, put the 0.11.0 file back in the stack. You lose no data. **The archived memories are seen again and the trash is gone** until you update again: see [what changes when you go back](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.md#go-back-to-0110). **If you erased a text for good**, read first [what happens to it when you go back](https://github.com/daycry/kairos/blob/main/docs/operations-erase.md#with-an-earlier-version-of-kairos).

## Update from 0.10.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060): they stop the services before the database goes to version 24 of the schema, and they have to be stopped. Rename your earlier file to `kairos-compose-0.10.0.yaml`. There is nothing to change in your `.env`, and nobody has to sign in again. If you ever erased a text with `erase-text --version`, look after the update for [the titles that it may have left](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.md#titles-that-an-earlier-erasure-left).

### Go back to 0.10.0

Start the Compose file of 0.10.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.10.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.10.0.yaml up -d
```

With the ZIP, run it in the folder of 0.10.0 without `-f kairos-compose-0.10.0.yaml`. With Portainer, put the 0.10.0 file back in the stack. You lose no data. The usage counts stay in the database: 0.10.0 neither shows them nor adds to them, and they are used again when you update again. The archived memories are seen again and the trash is gone: see [what changes when you go back](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.md#go-back-to-0110). **If you erased a text for good**, read first [what happens to it when you go back](https://github.com/daycry/kairos/blob/main/docs/operations-erase.md#with-an-earlier-version-of-kairos).

## Update from 0.9.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.9.0.yaml`. There is nothing to change in your `.env`, and nobody has to sign in again.

### Go back to 0.9.0

Start the Compose file of 0.9.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.9.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.9.0.yaml up -d
```

With the ZIP, run it in the folder of 0.9.0 without `-f kairos-compose-0.9.0.yaml`. With Portainer, put the 0.9.0 file back in the stack. You lose nothing. **If you erased a text for good**, read first [what an earlier version does with it](https://github.com/daycry/kairos/blob/main/docs/operations-erase.md#with-an-earlier-version-of-kairos).

## Update from 0.8.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

1. **Check your `.env` first.** Some of the [optional variables](#optional-variables) did nothing in 0.8.0 and now count. If you never wrote one, there is nothing to do.
2. Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.8.0.yaml`. The programs that you connected with OAuth stay connected.

### Go back to 0.8.0

Start the Compose file of 0.8.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.8.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.8.0.yaml up -d
```

With the ZIP, run it in the folder of 0.8.0 without `-f kairos-compose-0.8.0.yaml`. With Portainer, put the 0.8.0 file back in the stack. You lose nothing: both versions keep the data in the same way.

## Update from 0.7.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Follow the steps of [Update from 0.6.0](#update-from-060) and rename your earlier file to `kairos-compose-0.7.0.yaml`. The programs that you connected with OAuth stay connected.

### Go back to 0.7.0

**If you ran `reconfigure` and it was cut halfway, finish it first.** Version 0.7.0 cannot finish that change: it could use the new model with the earlier provider, and the extraction of learnings would fail. With the new version still in place, do one of these two things:

- Run [`reconfigure`](#change-it-after-the-setup) again.
- Or start the new Compose file again, which finishes the change by itself: `docker compose -p kairos -f kairos-compose.yaml up -d`.

Then start the Compose file of 0.7.0, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.7.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.7.0.yaml up -d
```

With the ZIP, run it in the folder of 0.7.0 without `-f kairos-compose-0.7.0.yaml`. With Portainer, put the 0.7.0 file back in the stack.

Data, keys, connected programs and the model in use stay. Version 0.7.0 does not know the archived work lists, so it shows them again with the others. When you update again, they go back to the archived ones, also those you edited in 0.7.0: look for them in **Trabajo** (Work), with the state **Archivadas** (Archived). If extraction already fails there, go back to the new version, run `reconfigure` and repeat.

## Update from 0.6.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Data, accounts, keys, permissions, settings and the Google client are kept. **Do not run `configure-google`**: it is only for installations without a Google client, or to [change it](#change-the-client-the-e-mail-or-the-address).

If a program of yours creates or rotates keys with `POST /v1/keys`, [change it before you update](https://github.com/daycry/kairos/blob/main/CHANGELOG.md).

1. Rename your `kairos-compose.yaml` to `kairos-compose-0.6.0.yaml`, which you need to go back, and save the one of the new version in its place. Download its images, without stopping anything:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml pull
   ```

2. Stop the stack and make a [copy of its six volumes](#backups), with the Compose file of the earlier version. Agents and the portal stop from here until step 3 ends. On Linux or macOS:

   ```sh
   docker compose -p kairos stop
   sh kairos-backup.sh copy --compose kairos-compose-0.6.0.yaml
   ```

   On Windows, the second line is `powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy -Compose kairos-compose-0.6.0.yaml`.
3. From the same folder and with the same `.env`, update:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

The portal can take two or three minutes to come back. People and agents enter as before.

- **With the offline ZIP**, extract the new version into another folder and copy your `.env` there. In step 1 run `docker image load -i images.tar` in it, in step 2 leave out `--compose` and its file, and in step 3 use the same command without `-f kairos-compose.yaml`. Do not delete the earlier folder: you need it to go back.
- **With Portainer**, after the copy and **before you update the stack**, stop `memory-web`, `memory-mcp`, `memory-api` and `memory-worker` in **Containers**, and leave `memory-postgres` running. If they go on, the migration waits for their requests and can fail. Then update the stack with the new Compose file: it starts them again.

### Go back to 0.6.0

First revoke the `mpo_` tokens you have created (connected applications and CI). Version 0.6.0 [lets them in until they expire, without its protections](https://github.com/daycry/kairos/blob/main/docs/operations-upgrade.md#go-back-to-060). Do it in **Proyecto → Claves** (Project → Keys), or revoke everything of a person, **including their `mp_` keys**:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin revoke-keys --username lucia@example.com
```

Then start the Compose file of 0.6.0 again, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.6.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.6.0.yaml up -d
```

With the ZIP, run it in the folder of 0.6.0 without `-f kairos-compose-0.6.0.yaml`. With Portainer, put the 0.6.0 file back in the stack.

The data, the other keys and the sign-in with Google stay. What was written after the update is kept too.

## Update from 0.5.0

> **Look first at the name of your project** with `docker compose ls`. If it is not `kairos`, as after a [restore](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#restore-the-quick-package), write yours after every `-p`, and give it to `kairos-backup` with `--project` (`-Project` on Windows). With the wrong name, the commands act on another installation.

Release 0.5.0 used a password. From this version on, people sign in only with Google, and an existing installation gets its client with the `configure-google` job. Data, keys, permissions and settings are kept.

Before you update, stop the stack and copy all its volumes [by hand](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#by-hand-without-the-script): the script needs the six volumes of 0.6.0. Agents and the portal stop from there until the `up -d` of step 1 ends: what the copy and the download of the images take. The database only gains one index. Then, from the same folder and with the same `.env`:

1. Rename your `kairos-compose.yaml` to `kairos-compose-0.5.0.yaml`, which you need to go back, save the one of the new version in its place and update:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml up -d
   ```

   Agents work again with the keys they had. The portal answers «El acceso con Google no está configurado en este servidor» (Google access is not configured on this server) until you finish.

2. Configure Google. The command shows the exact address to register, and asks for the client ID, the secret (hidden as you type) and your Google e-mail:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml run --rm configure-google
   ```

3. Apply the change:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml restart memory-api memory-mcp memory-web
   ```

The portal can take two or three minutes to come back. Open it and press **Entrar con Google** (Sign in with Google) within 72 hours. Then link the other accounts, as described in [accounts](#accounts).

- **With the offline ZIP**, extract the new version into another folder, copy your `.env`, run `docker image load -i images.tar` first and use the same commands without `-f kairos-compose.yaml`.
- **With Portainer**, update the stack with the new Compose file. Portainer cannot ask the questions of step 2: run it in a terminal of the host, with the same file and the name of your stack in `-p`. Then restart `memory-api`, `memory-mcp` and, last, `memory-web` from **Containers**.

### If something is interrupted

Repeat the command. `configure-google` checks every answer before it writes, and changes the configuration in a single step: if it is cut, either the old one or the new one stays, whole, and the API starts with either. If it is cut before it prepares your sign-in, repeating it does. If you were changing the address, repeat it before you restart: MCP reads the address from a second file.

### Go back to 0.5.0

Start the Compose file of 0.5.0 again, with the same `.env`. Use the one you renamed, or save [the published one](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-compose.yaml) with that name:

```sh
docker compose -p kairos -f kairos-compose-0.5.0.yaml up -d --remove-orphans
```

With the ZIP, run it in the folder of 0.5.0 without `-f kairos-compose-0.5.0.yaml`. With Portainer, put the 0.5.0 file back in the stack.

The data and the keys stay, and people enter with the password they had. Accounts created with Google have no password and cannot enter. If you update again later, the Google client is still configured.

### Change the client, the e-mail or the address

`configure-google` is also useful later. Enter keeps the current value. Restart the three services as soon as it ends, as in step 3 of the update: until then nobody can sign in with Google. Agents are not affected. If you change the address that opens Kairos, the origin that the portal and MCP accept changes with it; register the new return address in Google first. A new e-mail is added to the one already linked; `unlink-identity` takes the old one away. With `--username name`, the Google account is linked to another administrator.

The command needs permission to use Docker on the host. No service and no page of the portal can run it.

To automate it, give it a JSON object on the standard input, with `client_id`, `client_secret`, `email` and, if it changes, `public_url`. Keep that file readable only by your account and delete it when you finish:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm -T configure-google < google.json
```

In PowerShell:

```powershell
Get-Content -Raw google.json | docker compose -p kairos -f kairos-compose.yaml run --rm -T configure-google
```

## Accounts

Invite other people from **Diagnóstico → Usuarios** (Diagnostics → Users). For a user that already existed in 0.5.0, prepare the link from the console. It lasts 72 hours:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin link-identity --username lucia --email lucia@example.com
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin list-identities
```

The first command also recovers an administrator who lost their Google account. The [identity guide](https://github.com/daycry/kairos/blob/main/docs/identity.md) explains the rest: where it writes `docker compose --profile memory-admin run --rm --no-deps memory-admin`, use `docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin`.

## Optional variables

None is required for local use. With Docker Compose, copy `variables.env` to `.env` before you start the stack if you want to change these values.

| Variable | Default | What it is for |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | IP of the host that receives the connections to the portal |
| `KAIROS_PORT` | `5173` | Port of the portal, and of the API and MCP through the portal |
| `KAIROS_NET` | `10.245.238` | First three octets of a free private network. The subnets .0/29 and .8/29 are used |
| `KAIROS_EMBED_THREADS` | `2` | CPU threads of the semantic engine, from 1 to 32 |
| `KAIROS_TRUSTED_PROXIES` | `<KAIROS_NET>.2/32,<KAIROS_NET>.9/32` | Proxies whose `X-Forwarded-For` header the API accepts to know the IP of the client. The value replaces the whole list: if you add an HTTPS proxy on another machine, keep the two default addresses and add only the exact IP of that proxy. Without it, all its clients share the IP of the proxy and its login lockout. Use addresses, or networks of at least /24 (IPv4) or /64 (IPv6), and never the ones of the clients |
| `MEMORY_OAUTH_DCR` | `1` | `0` stops new OAuth applications from registering themselves. The ones already registered stay |
| `MEMORY_OAUTH_REDIRECT_HOSTS` | Empty | Hosts, besides the computer of the user, that an application may send the browser back to. Exact names, separated by commas |
| `MEMORY_OAUTH_CIMD_HOSTS` | Empty | Hosts whose application documents (CIMD) the server may download. Exact names, separated by commas |
| `MEMORY_SESSION_TTL` | `43200` | Seconds that a session of the portal lasts |
| `MEMORY_LOGIN_IPV6_PREFIX` | `64` | IPv6 addresses that share these bits share the block for failed sign-ins |
| `MEMORY_REQUEST_TIMEOUT`, `MEMORY_EMBED_QUERY_TIMEOUT` | `30`, `10` | Seconds of a search, and of its part by meaning. On a slow CPU, raise the second one |
| `MEMORY_EMBED_QUERY_CACHE_SECONDS` | `300` | Seconds during which an equal search of the same account does not compute its meaning again. `0` always does |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` | Seconds to index a short text |
| `MEMORY_PROVIDER_TIMEOUT` | `180` | Seconds of a generated text. The engine of the package waits 165 at most |
| `MEMORY_MAX_ATTEMPTS`, `MEMORY_LEASE_SECONDS`, `MEMORY_WORKER_DB_BACKOFF_MAX`, `MEMORY_WORKER_WRITE_RETRY_SECONDS` | `3`, `240`, `60`, that of `MEMORY_LEASE_SECONDS` | Attempts and waits of the jobs |
| `MEMORY_WORKER_LANES` | `2` | Jobs at once: an extraction and an indexing. `1` does one at a time |
| `MEMORY_POOL_MIN`, `MEMORY_POOL_MAX`, `MEMORY_POOL_TIMEOUT`, `MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS` | `1`, `10`, `5`, `3`, `15000` in the API and `30000` in the worker | Connections with the database and their deadlines |
| `MEMORY_TCP_KEEPALIVES_IDLE`, `MEMORY_TCP_KEEPALIVES_INTERVAL`, `MEMORY_TCP_KEEPALIVES_COUNT`, `MEMORY_TCP_USER_TIMEOUT_MS` | `30`, `10`, `3`, `30000` | When a connection that stopped answering is dropped |
| `MEMORY_ARCHIVE_AFTER_DAYS` | `180` | Days without use after which a memory is proposed for the archive, from 90 to 365; `0` proposes nothing |
| `MEMORY_PRUNE_VECTORS_DAYS` | `7` | Days after which the vector of something no longer current is deleted; no text is lost. `0` deletes none |

The defaults of the last twelve rows suit almost everyone. Before you change one, read [Limits, performance and tuning](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.md). Up to 0.8.0 they did nothing here, `MEMORY_ARCHIVE_AFTER_DAYS` does nothing up to 0.11.0, `MEMORY_WORKER_LANES` does nothing up to 0.12.1, and `MEMORY_PRUNE_VECTORS_DAYS` and `MEMORY_EMBED_QUERY_CACHE_SECONDS`, up to 0.13.0. A value out of its [range](https://github.com/daycry/kairos/blob/main/docs/configuration.md#process-options) stops the service, and its log names the variable.

The three `MEMORY_OAUTH_*` are explained in [OAuth applications](https://github.com/daycry/kairos/blob/main/docs/configuration.md#oauth-applications). For example, for Cursor add this line to `.env`:

```sh
MEMORY_OAUTH_REDIRECT_HOSTS=www.cursor.com
```

After any change in `.env`, run `docker compose -p kairos -f kairos-compose.yaml up -d` again (with the ZIP, without `-f kairos-compose.yaml`). In Portainer, change the variables of the stack and update it.

If the HTTPS proxy is on the host itself, it can point to `127.0.0.1:5173`. If it is on another machine, choose in `KAIROS_BIND` a private IP that only the proxy reaches. The portal records the exact origin of the browser, port included, and uses secure cookies over HTTPS. Do not expose the HTTP port to the Internet.

## Artificial intelligence

The package includes [Multilingual E5 Small on CPU](EMBEDDINGS.md). Local search and the MCP lookup tools work without an external account, Ollama or a GPU. Text generation is **off by default**. During the setup you can choose an OpenAI-compatible server that supports Chat Completions and JSON schemas, OpenAI, Anthropic or OpenCode Cloud. Select only the functions you need. Extraction sends the provider the capture to process, and answers send the question and the selected sources. They may have a cost.

### OpenCode Cloud

In **Memoria** (Memory) choose **OpenCode Cloud**, and type an API key of OpenCode Console and the model ID without a prefix. The assistant suggests some models of the [Chat Completions catalogue](https://opencode.ai/docs/console/models/). Check that the model supports `response_format` with `json_schema`. The assistant saves the configuration without making paid calls. The [OpenCode API](https://opencode.ai/docs/console/api/inference/) needs a model available to external clients. The free chat models are restricted to OpenCode. Kairos does not simulate sessions of coding agents and does not guarantee the coverage of [Go](https://opencode.ai/docs/console/go/). Review the billing of your workspace.

### Other servers

For a compatible server on the host, give the base URL, for example `http://host.docker.internal:8080/v1`. Use HTTPS if it needs a key. The model name must exist at the provider. The credentials of desktop applications are not used.

Kairos refuses the addresses that point to itself: `localhost`, its own services and the metadata address of a cloud. It does not check what a public name resolves to: use only servers you trust.

Never type a key in the model or in the address. Kairos refuses what looks like one, but it cannot recognise every key: a short one without a known prefix would stay in the audit and be seen in the panel. If that happens, revoke it at the provider.

### Change it after the setup

You can turn text generation on or off, or change the provider, the model or the key, at any time. An administrator prepares the change in the portal, and whoever has Docker on the server applies it:

1. In the portal, open **Diagnóstico → Salud** (Diagnostics → Health), fill in the change and press **Pedir el cambio** (Request the change). It stays as **Pendiente** (Pending): nothing has changed yet.
2. On the server, run the command that the panel shows. With the ZIP, leave out `-f kairos-compose.yaml`:

   ```sh
   docker compose -p kairos -f kairos-compose.yaml run --rm reconfigure
   ```

3. The command shows the change. Check the address and answer `s` (yes). If it needs a key, type it there: it is not shown.
4. `memory-api` and `memory-worker` restart by themselves. The API stops answering for between 30 and 65 seconds, measured on a busy computer, because it first ends the connections that are open. During that time the portal and the agents do not work. If a long job is running, the worker ends it first.

The key never goes through the portal: it is not in the database, the audit, the command or the variables. The panel only says whether there is one. If the provider or the address changes, the command asks for a key again: the earlier one is never sent to another place.

Without the portal, the same command asks for everything. Use `--manual` to skip a pending change: once you apply another one, the pending one is discarded. To automate it, give it a JSON object on the standard input, and delete that file when you finish:

```sh
docker compose -p kairos -f kairos-compose.yaml run --rm -T reconfigure < generation.json
```

In PowerShell:

```powershell
Get-Content -Raw generation.json | docker compose -p kairos -f kairos-compose.yaml run --rm -T reconfigure
```

```json
{"provider": "openai", "model": "model-id", "extraction": true, "answers": false, "key": "your-key"}
```

`provider` is `off`, `local`, `openai`, `anthropic` or `opencode`; `local` also needs `endpoint`. Without `key`, the one in use is kept if the destination is the same.

To remove the key of your own `https://` server, type `-` when the command asks for it, or send `"key": ""` in the JSON.

**If it is cut halfway, repeat it.** Either the earlier configuration or the new one stays, whole. The command usually says whether the earlier attempt was finished or discarded. If it says nothing, it was cut at the very beginning or at the very end: look at **En uso** (In use) in **Diagnóstico → Salud** to see which one you have. If it is the new one, leave the command with Ctrl+C: it changes nothing until you confirm.

Portainer cannot ask the questions: run the command in a terminal of the host, with the same file and the name of your stack in `-p`.

## Where the secrets are kept

The secret of the Google client and the key of the AI provider are kept in files of two private volumes, `identity` and `provider`, outside the YAML, the environment variables and `docker inspect`. The inference engine does not mount the one of Google. Kairos does not encrypt these volumes: protect the access to the host and the backups.

Only the assistant and two commands of the server write them: `configure-google` and `reconfigure`. As soon as the setup ends, the `seal` job gives root those two volumes and the one with the settings (`settings`), which holds the options of the setup, and leaves them read-only. The API does not start serving until the three are sealed.

- **Before it seals**, it checks that each volume holds only the regular files that the assistant writes. If it finds a link, a folder or any other entry, it stops without replacing any file, with the volumes already closed to the API, which does not start until you review them.
- **When it seals**, root does not change the owner and the mode of each file in place: it writes a copy in a new file and renames it over the original. A write descriptor that the API had opened before no longer reaches what is sealed.
- **When it ends**, it leaves the mark `sealed`. The API accepts the seal only with that mark and with every file owned by root and read-only.
- **At every start**, the API and the worker apply only the options that the assistant and the two commands write, and ignore any other variable of the file, with a warning in the log.

`configure-google` and `reconfigure` write the files as root, already sealed, and never hand the volumes back to the API. No container has the Docker socket: a page of the portal can only ask for a change. If `seal` fails, the API does not start; read its log with `docker compose -p kairos logs seal`.

## Operation

Use `docker compose -p kairos ps -a` to check the services, with `-f kairos-compose.yaml` if you installed from the registry. The portal exposes `/health/ready` once it is configured. To stop and start the stack, keep the project name and all its volumes. Do not use the `-v` option of `down`. Changing the embeddings model requires indexing the content again.

The PostgreSQL credentials are generated at the first start. The assistant does not run again: every start uses the sealed configuration. If `installed.json` is missing from volumes that were already installed, `prepare` stops with an error and does not open them again; restore the original set. Do not point this package at the database of another deployment. The advanced profiles of the repository for external backups, probe and operator are managed separately.

### Clean up old data

Kairos deletes by itself, every day, the [vectors that nobody uses any more](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.md#the-vectors-that-nobody-uses-any-more), which are not text. The other data that only grows, such as the audit or the sign-in attempts, is for you to delete when you want. First see how much it would delete:

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin prune-tables --dry-run
```

Without `--dry-run` it deletes, and it cannot be undone: make a copy first. [What it deletes, and after how long](https://github.com/daycry/kairos/blob/main/docs/operations-tuning.md#delete-old-data-prune-tables). With the ZIP, write the command without `-f kairos-compose.yaml`. Here the days of that command are not changed in `.env`, except `MEMORY_PRUNE_VECTORS_DAYS`: add `-e` to `exec`, for example `exec -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-api`.

### Backups

One command stops Kairos, copies its six volumes **together**, compares the copy with them and starts Kairos again. The ZIP has the script. If you installed with `kairos-compose.yaml`, download [kairos-backup.ps1](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.ps1) (Windows) or [kairos-backup.sh](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sh) (Linux and macOS) into the same folder. It needs only Docker.

On Windows, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 restore kairos-copy-20270115-090000
```

On Linux or macOS:

```sh
sh kairos-backup.sh copy
sh kairos-backup.sh restore kairos-copy-20270115-090000
```

`copy` makes the folder `kairos-copy-<date>`. The copy is good only if it ends with `The copy is valid`. `restore` never touches the volumes you have: it restores next to them, as the project `kairos2`, starts nothing, and shows the commands to change from one to the other and back. A text that you [erased for good](https://github.com/daycry/kairos/blob/main/docs/operations-erase.md) after the copy comes back with it: erase it again.

The copy holds passwords and keys. Only your user can open the folder, but it is not encrypted: store it encrypted, on another machine, and do not make it in a folder that syncs with the cloud. The guide [Copy the quick package](https://github.com/daycry/kairos/blob/main/docs/operations-backup.md#copy-the-quick-package) has the other options, Portainer and how to do it by hand, which a 0.5.0 installation needs.

Portainer guides to [import images](https://docs.portainer.io/user/docker/images/import) and [create stacks](https://docs.portainer.io/user/docker/stacks/add).

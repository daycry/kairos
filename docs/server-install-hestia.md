**English** · [Español](server-install-hestia.es.md)

# Install the server on a VPS with HestiaCP

This variant uses the advanced deployment from the repository. To import the images from Portainer into a new installation, follow the [quick install](server-install.md). In both cases, keep the public origin and the Host header when you configure the HTTPS proxy.

This guide is a variant of [Install the server from scratch](server-install.md) for a VPS managed with HestiaCP. On that server, the nginx of Hestia already holds ports 80 and 443 and issues the Let's Encrypt certificates, so it acts as the HTTPS proxy instead of Caddy. Kairos is installed as in the general guide, with Docker and `scripts/deploy-memory.py`. What changes is the front end, some precautions to share the server and, if the VPS has it, the use of Portainer.

> **Restricted access.** Kairos limits the rate and the write quota of each credential and blocks repeated failed logins ([values](configuration.md)). Even so, if you can, publish the domain only to your clients: a list of allowed IPs in Hestia, a VPN or Tailscale.

## Requirements

- **System and panel.** HestiaCP on Debian or Ubuntu, with nginx as the web server (only nginx with PHP-FPM, or nginx in front of Apache). You need administrator access over SSH.
- **Docker.** Docker Engine 28 or later and the Compose plugin 2.33.1 or later, installed from the official Docker repository. The `docker.io` package of the distribution usually lags behind. If the VPS has Portainer, the version that counts is the one of the system, not the one of Portainer.
- **Python.** Python 3.11 or later, for the operator scripts.
- **Memory.** About 8 GB of RAM. A full Hestia already takes a good part: mail, ClamAV, SpamAssassin, database and PHP-FPM; ClamAV alone takes about 1 GB. Kairos adds PostgreSQL, the API and the Ollama server. If the VPS does not need mail, install Hestia without it, without ClamAV and without SpamAssassin. With 4 GB, set also [the limits of a small VPS](configuration.md#memory-and-cpu-limits-of-the-services).
- **Ollama.** An Ollama server with the configured models, on this VPS or on another machine; see [Ollama on the host](#2-ollama-on-the-host).
- **DNS.** A DNS name that points to the VPS, for example `kairos.example.com`.

## 1. Previous checks

Run them as root before you install:

```sh
docker version --format '{{.Server.Version}}'        # 28 or later
docker compose version --short                       # 2.33.1 or later
ss -ltnp | grep -E ':(5173|8790)\b' || echo free     # ports of Kairos not in use
docker network inspect $(docker network ls -q) \
  --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'
docker ps -q | xargs -r docker inspect \
  --format '{{.Name}} {{.HostConfig.NetworkMode}}' | grep ' host$' || echo none
```

- **Subnets.** No Docker network, and no network of the VPS provider, may overlap `10.245.237.0/29` (between the web proxy and the API) or `10.245.237.8/29` (the ingress gateway). If one overlaps the second, set `MEMORY_PORTAL_EDGE_SUBNET` and `MEMORY_PORTAL_EDGE_GATEWAY` in `.env` to another free /29 subnet; `MEMORY_TRUSTED_PROXIES` then takes the new gateway. If it overlaps the first, change `MEMORY_PORTAL_SUBNET`, `MEMORY_PORTAL_GATEWAY`, `MEMORY_PORTAL_WEB_IP` and `MEMORY_PORTAL_API_IP` together.
- **Containers on the host network.** No container should use `network_mode: host`. Such a container, like any process of the VPS, reaches `127.0.0.1:5173`. Step 5 limits that access.

## 2. Ollama on the host

The `ollama` service of Kairos is a proxy that forwards to `OLLAMA_UPSTREAM`. By default it is `host.docker.internal:11434`, which on Linux points to the host. On Linux, Ollama listens by default only on `127.0.0.1`, and containers cannot reach it there.

1. Make Ollama listen only on the Docker gateway: `OLLAMA_HOST=172.17.0.1:11434` in its systemd service (`systemctl edit ollama`), started after Docker. Check the address with `docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'`. Do not listen on every interface: [why](operations-tuning.md#ollama-on-a-linux-host).
2. Download the embeddings model. Kairos does not do it, and the check of the deployment does not notice that it is missing:

   ```sh
   OLLAMA_HOST=172.17.0.1:11434 ollama pull nomic-embed-text
   ```

The Hestia firewall refuses everything that is not in its list, **also what comes from the containers**. Step 3 opens the way to Kairos, and to nobody else.

If Ollama is on another machine, skip this and point `OLLAMA_UPSTREAM` to it, over private access.

## 3. Install Kairos

Install it **outside** the web tree of Hestia (`/home/<user>/web/...`), for example in `/opt/kairos`, with the secrets in a directory of their own:

```sh
git clone https://github.com/daycry/kairos.git /opt/kairos
cd /opt/kairos
git checkout $(git describe --tags --abbrev=0 --match "v*")
cp .env.example .env
```

The third command moves to the last published version: `main` can be ahead of it.

Create a Google client of type **Web application** with the redirect URI `https://kairos.example.com/oauth/google/callback`: people sign in to the portal only with Google. Then, in `.env`:

- `MEMORY_SECRETS_DIR=/srv/kairos/secrets`: an absolute path outside the checkout and outside synchronized folders. The script validates it and rejects unsafe paths.
- `MEMORY_PUBLIC_URL=https://kairos.example.com`: the address Google returns to. The example file has the local one: change it.
- `MEMORY_OIDC_GOOGLE_CLIENT_ID=123-abc.apps.googleusercontent.com`: the ID of your client.
- `MEMORY_ALLOWED_ORIGINS=https://kairos.example.com`: the same address, without a final slash.
- `MEMORY_COOKIE_SECURE=1`.

Create the directory of the secrets:

```sh
install -d -m 700 /srv/kairos/secrets
```

With an editor, save the secret of the client, on one line, in `/srv/kairos/secrets/google_client_secret`. The details are in [Google setup](configuration.md#google-setup-in-memory-api).

**Open the way to Ollama**, if it is on this VPS. These commands, from `/opt/kairos`, create the network that Kairos uses to go out and let it through the Hestia firewall. Without them `ollama` stays `unhealthy` and the deployment stops in `start`:

```sh
docker compose create ollama
SUBNET=$(docker network inspect knowledge-graphs_egress --format '{{(index .IPAM.Config 0).Subnet}}')
v-add-firewall-rule ACCEPT "$SUBNET" 11434 TCP
```

Hestia keeps this rule when it regenerates the others. If you ever delete the network (`docker compose down`), it can come back with another subnet: change the rule in the panel.

Deploy as in the general guide:

```sh
python3 scripts/deploy-memory.py
python3 scripts/deploy-memory.py --apply --fresh --secret-dir /srv/kairos/secrets --google-email admin@example.com
```

The deployment has ended well when it prints `Kairos deployment verified`. On a first installation that line goes on with `; /mcp not checked: …`, which is normal: there is no key yet. If a warning after it says that nobody can sign in, it names what is missing. Ports `5173` (web) and `8790` (API) stay bound to `127.0.0.1`. Do not publish them on another interface, and do not open PostgreSQL.

## 4. Domain, template and certificate in Hestia

The repository includes two nginx templates for Hestia:

- [`kairos.tpl`](../server/memory_platform/hestia/kairos.tpl) for HTTP;
- [`kairos.stpl`](../server/memory_platform/hestia/kairos.stpl) for HTTPS.

Both send everything to `127.0.0.1:5173` and set these conditions:

- **No static files and no cache.** The default Hestia templates serve `.js`, `.css` and images from `public_html`, which breaks the portal. The `caching` template enables `proxy_cache`.
- **Incremental answers.** `proxy_buffering off` and a read timeout of 90 s, because MCP (`/mcp/`) and the activity streams answer in parts.
- **Header with the IP of the client.** `X-Forwarded-For` carries only the IP that the Hestia nginx sees: it overwrites the header, it does not append to it. If Cloudflare or another CDN sits in front, first configure `real_ip` in Hestia with its ranges. Otherwise every session is stored with the IP of the CDN.
- **`/metrics` closed.** `/metrics` and `/memory-api/metrics` return 404, as in `Caddyfile.example`.

Steps:

1. Create the web domain in the panel, with the Hestia user you prefer.
2. Copy the templates according to how the web server is installed:

   ```sh
   # Only nginx (PHP-FPM): they are web templates.
   cp server/memory_platform/hestia/kairos.tpl  /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.tpl
   cp server/memory_platform/hestia/kairos.stpl /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.stpl
   sed -i 's/%proxy_port%/%web_port%/; s/%proxy_ssl_port%/%web_ssl_port%/' /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.*tpl
   v-change-web-domain-tpl <user> kairos.example.com kairos yes

   # nginx in front of Apache: they are proxy templates.
   cp server/memory_platform/hestia/kairos.tpl  /usr/local/hestia/data/templates/web/nginx/kairos.tpl
   cp server/memory_platform/hestia/kairos.stpl /usr/local/hestia/data/templates/web/nginx/kairos.stpl
   v-change-web-domain-proxy-tpl <user> kairos.example.com kairos '' yes
   ```

   The `sed` line is needed without Apache: there Hestia has no proxy ports, and nginx would refuse the configuration. You can also choose the `kairos` template in the panel, when you edit the domain. Use copies with a name of their own: Hestia overwrites its default templates when it updates.
3. In the domain, enable SSL with Let's Encrypt, "Force SSL" and HSTS.
4. If you change a template that is already applied, regenerate the configuration with `v-rebuild-web-domain <user> kairos.example.com`.

## 5. Limit who reaches the local port

The API trusts the Docker ingress gateway (`10.245.237.9`, or the one you set). Everything that connects to `127.0.0.1:5173` enters through that gateway, so any process of the VPS could send a false `X-Forwarded-For`, choose the recorded IP and dodge the login limit per IP. If the VPS has other Hestia users, other sites or Portainer containers, restrict the local ports to the nginx user and to root (the deployment verifier runs as root):

```sh
NGINX_USER=$(ps -o user= -C nginx | grep -v '^root$' | sort -u | head -n1)
for port in 5173 8790; do
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -j REJECT
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -m owner --uid-owner root -j ACCEPT
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -m owner --uid-owner "$NGINX_USER" -j ACCEPT
done
```

These rules assume the Docker `userland-proxy`, which is on by default. To keep them after a restart, put them in a script started by a systemd unit with `After=docker.service`.

Hestia regenerates its iptables rules every time you change the firewall or fail2ban from the panel. After such a change:

1. Apply these rules again.
2. Restart Docker (`systemctl restart docker`): the regeneration can delete the chains Docker needs, and the containers lose their network.
3. Run `python3 scripts/deploy-memory.py --apply`: on an existing installation it keeps the data and ends with the check (`Kairos deployment verified`).

Check the restriction:

```sh
sudo -u nobody curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5173/   # 000: rejected
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5173/                    # 200
```

## 6. Verify

```sh
curl -sI https://kairos.example.com/ | head -n1                                      # HTTP/2 200
curl -s -o /dev/null -w '%{http_code}\n' https://kairos.example.com/metrics          # 404
python3 scripts/deploy-memory.py --apply                                              # "Kairos deployment verified", with no warning after it
```

Open `https://kairos.example.com/app/` with the Google account of the administrator (`--google-email` in the installation, or `memory-admin link-identity`, as in [First access](server-install.md#first-access-and-first-project)). Then check that the session stores **your** IP, and not `127.0.0.1` or the Docker gateway, as described in [Keys and access](operations-access.md#login-limits-and-the-client-address). This check replaces the one of the chain Caddy → `portal-edge` → nginx → API in the general guide: here the chain is Hestia nginx → `portal-edge` → nginx → API.

## If the VPS has Portainer

You can use Portainer to look at Kairos: containers, logs and state. Kairos appears as an external stack ("limited").

- **Install and update only over SSH**, with `deploy-memory.py`. Do not create Kairos as a stack from the Portainer web. The script does more than start containers: it validates the secrets directory, generates the keys and the initial user, combines `.env` with `.private/memory-platform.env` and the overrides, builds the images and ends with the check. Besides, the Compose engine of Portainer may not understand `gw_priority` or `volume.subpath`.
- **Do not use** "Recreate", "Duplicate/Edit" or the image update on the Kairos containers. Those actions recreate the container without the override files or the private variables. To update, use `python3 scripts/deploy-memory.py --apply`, and for any other operation, [operations and recovery](operations.md).
- **Protect Portainer.** Whoever enters Portainer controls all of Docker: they can read the Kairos volumes (database and secrets) and run commands inside its containers. Do not expose its ports (9443, 9000 and 8000) to the Internet. If you publish it through the Hestia nginx, limit the access by IP and keep few administrators.
- The containers of other stacks do not reach `127.0.0.1:5173` unless they use the host network. Review the check of step 1.

## Backups and updates

- Hestia backups do not include Docker volumes. Use the encrypted copies of Kairos and test the isolated restore, as described in [operations and recovery](operations-backup.md).
- Updating Hestia changes nothing in Kairos, because templates with a name of their own are kept. To update Kairos, follow [Update Kairos](operations-upgrade.md#update) and verify again. From 0.5.0, first [set up the sign-in with Google](operations-upgrade.md#from-050-sign-in-with-google): without it nobody can enter the portal.

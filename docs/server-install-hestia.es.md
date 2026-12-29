[English](server-install-hestia.md) · **Español**

# Instalar el servidor en un VPS con HestiaCP

Esta variante utiliza el despliegue avanzado del repositorio. Si quieres importar las imágenes desde Portainer en una instalación nueva, sigue la [ruta del paquete rápido](server-install.es.md). En ambos casos conserva el origen público y la cabecera Host al configurar el proxy HTTPS.

Esta guía es una variante de [Instalar el servidor desde cero](server-install.es.md) para un VPS administrado con HestiaCP. En ese servidor, el nginx de Hestia ya ocupa los puertos 80 y 443 y emite los certificados de Let's Encrypt, así que hace de proxy HTTPS en lugar de Caddy. Kairos se instala igual que en la guía general, con Docker y `scripts/deploy-memory.py`. Lo que cambia es el frontal, unas cuantas precauciones de convivencia y, si el VPS lo tiene instalado, el uso de Portainer.

> **Acceso restringido.** Kairos limita el ritmo y la cuota de escritura de cada credencial y bloquea los inicios de sesión fallidos repetidos ([valores](configuration.es.md)). Aun así, si puedes, publica el dominio solo para tus clientes: lista de IP permitidas en Hestia, VPN o Tailscale.

## Requisitos

- **Sistema y panel.** HestiaCP sobre Debian o Ubuntu, con nginx como servidor web (solo nginx con PHP-FPM, o nginx delante de Apache). Necesitas acceso de administrador por SSH.
- **Docker.** Docker Engine 28 o posterior y el plugin Compose 2.33.1 o posterior, instalados desde el repositorio oficial de Docker. El paquete `docker.io` de la distribución suele quedarse atrás. Si el VPS tiene Portainer, la versión que cuenta es la del sistema, no la de Portainer.
- **Python.** Python 3.11 o posterior, para los scripts del operador.
- **Memoria.** Unos 8 GB de RAM. Hestia completo ya consume una parte importante: correo, ClamAV, SpamAssassin, base de datos y PHP-FPM; solo ClamAV ronda 1 GB. Kairos suma PostgreSQL, la API y el servidor Ollama. Si el VPS no necesita correo, instala Hestia sin él, sin ClamAV y sin SpamAssassin. Con 4 GB, pon además [los límites de un VPS pequeño](configuration.es.md#límites-de-memoria-y-cpu-de-los-servicios).
- **Ollama.** Un servidor Ollama con los modelos configurados. En este VPS o en otra máquina; consulta [Ollama en el anfitrión](#2-ollama-en-el-anfitrión).
- **DNS.** Un nombre DNS que apunte al VPS, por ejemplo `kairos.example.com`.

## 1. Comprobaciones previas

Ejecútalas como root antes de instalar:

```sh
docker version --format '{{.Server.Version}}'        # 28 o posterior
docker compose version --short                       # 2.33.1 o posterior
ss -ltnp | grep -E ':(5173|8790)\b' || echo libres   # puertos de Kairos sin usar
docker network inspect $(docker network ls -q) \
  --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'
docker ps -q | xargs -r docker inspect \
  --format '{{.Name}} {{.HostConfig.NetworkMode}}' | grep ' host$' || echo ninguno
```

- **Subredes.** Ninguna red de Docker, ni del proveedor del VPS, debe solaparse con `10.245.237.0/29` (entre el proxy web y la API) ni con `10.245.237.8/29` (la pasarela de entrada). Si alguna se solapa con la segunda, define en `.env` `MEMORY_PORTAL_EDGE_SUBNET` y `MEMORY_PORTAL_EDGE_GATEWAY` con otra subred /29 libre; `MEMORY_TRUSTED_PROXIES` toma entonces la nueva pasarela. Si se solapa con la primera, cambia juntas `MEMORY_PORTAL_SUBNET`, `MEMORY_PORTAL_GATEWAY`, `MEMORY_PORTAL_WEB_IP` y `MEMORY_PORTAL_API_IP`.
- **Contenedores en la red del anfitrión.** Ningún contenedor debería usar `network_mode: host`. Un contenedor así, igual que cualquier proceso del VPS, alcanza `127.0.0.1:5173`. El paso 5 limita ese acceso.

## 2. Ollama en el anfitrión

El servicio `ollama` de Kairos es un proxy que reenvía a `OLLAMA_UPSTREAM`. Por defecto es `host.docker.internal:11434`, que en Linux apunta al anfitrión. En Linux, Ollama escucha por defecto solo en `127.0.0.1`, y desde los contenedores no se le alcanza en esa dirección.

1. Haz que Ollama escuche solo en la pasarela de Docker: `OLLAMA_HOST=172.17.0.1:11434` en su servicio de systemd (`systemctl edit ollama`), arrancado después de Docker. Comprueba la dirección con `docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'`. No escuches en todas las interfaces: [por qué](operations-tuning.es.md#ollama-en-un-equipo-linux).
2. Descarga el modelo de embeddings. Kairos no lo hace, y la comprobación del despliegue no nota que falta:

   ```sh
   OLLAMA_HOST=172.17.0.1:11434 ollama pull nomic-embed-text
   ```

El cortafuegos de Hestia rechaza todo lo que no está en su lista, **también lo que viene de los contenedores**. El paso 3 abre el camino a Kairos, y a nadie más.

Si Ollama está en otra máquina, sáltate esto y apunta `OLLAMA_UPSTREAM` a ella, con acceso privado.

## 3. Instalar Kairos

Instálalo **fuera** del árbol web de Hestia (`/home/<usuario>/web/...`), por ejemplo en `/opt/kairos`, con los secretos en un directorio propio:

```sh
git clone https://github.com/daycry/kairos.git /opt/kairos
cd /opt/kairos
git checkout $(git describe --tags --abbrev=0 --match "v*")
cp .env.example .env
```

La tercera orden te sitúa en la última versión publicada: `main` puede ir por delante.

Crea un cliente de Google de tipo **Aplicación web** con la URI de redirección `https://kairos.example.com/oauth/google/callback`: las personas entran en el portal solo con Google. Después, en `.env`:

- `MEMORY_SECRETS_DIR=/srv/kairos/secrets`: una ruta absoluta fuera del checkout y fuera de carpetas sincronizadas. El script la valida y rechaza las rutas inseguras.
- `MEMORY_PUBLIC_URL=https://kairos.example.com`: la dirección a la que vuelve Google. El fichero de ejemplo trae la local: cámbiala.
- `MEMORY_OIDC_GOOGLE_CLIENT_ID=123-abc.apps.googleusercontent.com`: el ID de tu cliente.
- `MEMORY_ALLOWED_ORIGINS=https://kairos.example.com`: la misma dirección, sin barra final.
- `MEMORY_COOKIE_SECURE=1`.

Crea el directorio de los secretos:

```sh
install -d -m 700 /srv/kairos/secrets
```

Con un editor, guarda el secreto del cliente, en una línea, en `/srv/kairos/secrets/google_client_secret`. Los detalles están en [Configuración de Google](configuration.es.md#configuración-de-google-en-memory-api).

**Abre el camino a Ollama**, si está en este VPS. Estas órdenes, desde `/opt/kairos`, crean la red por la que sale Kairos y la dejan pasar por el cortafuegos de Hestia. Sin ellas `ollama` se queda `unhealthy` y el despliegue se detiene en `start`:

```sh
docker compose create ollama
SUBNET=$(docker network inspect knowledge-graphs_egress --format '{{(index .IPAM.Config 0).Subnet}}')
v-add-firewall-rule ACCEPT "$SUBNET" 11434 TCP
```

Hestia conserva esta regla cuando regenera las demás. Si algún día borras la red (`docker compose down`), puede volver con otra subred: cambia la regla en el panel.

Despliega igual que en la guía general:

```sh
python3 scripts/deploy-memory.py
python3 scripts/deploy-memory.py --apply --fresh --secret-dir /srv/kairos/secrets --google-email admin@example.com
```

El despliegue ha terminado bien cuando escribe `Kairos deployment verified`. En una primera instalación esa línea sigue con `; /mcp not checked: …`, y es normal: todavía no hay ninguna clave. Si detrás sale un aviso de que nadie puede entrar (`nobody can sign in`), dice qué falta. Los puertos `5173` (web) y `8790` (API) quedan enlazados a `127.0.0.1`. No los publiques en otra interfaz ni abras PostgreSQL.

## 4. Dominio, plantilla y certificado en Hestia

El repositorio incluye dos plantillas de nginx para Hestia:

- [`kairos.tpl`](../server/memory_platform/hestia/kairos.tpl) para HTTP;
- [`kairos.stpl`](../server/memory_platform/hestia/kairos.stpl) para HTTPS.

Las dos envían todo a `127.0.0.1:5173` y fijan estas condiciones:

- **Sin servir estáticos ni usar caché.** Las plantillas de Hestia por defecto sirven desde `public_html` los `.js`, `.css` e imágenes, y eso rompe el portal. La plantilla `caching` activa `proxy_cache`.
- **Respuestas incrementales.** `proxy_buffering off` y un plazo de lectura de 90 s, porque MCP (`/mcp/`) y los flujos de actividad responden por partes.
- **Cabecera de la IP del cliente.** `X-Forwarded-For` lleva solo la IP que ve el nginx de Hestia: la sobrescribe, no la añade. Si delante hay Cloudflare u otro CDN, configura antes en Hestia `real_ip` con sus rangos. Si no, todas las sesiones quedarán con la IP del CDN.
- **`/metrics` cerrado.** `/metrics` y `/memory-api/metrics` devuelven 404, igual que en el `Caddyfile.example`.

Pasos:

1. Crea el dominio web en el panel, con el usuario de Hestia que prefieras.
2. Copia las plantillas según cómo esté instalado el servidor web:

   ```sh
   # Solo nginx (PHP-FPM): son plantillas web.
   cp server/memory_platform/hestia/kairos.tpl  /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.tpl
   cp server/memory_platform/hestia/kairos.stpl /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.stpl
   sed -i 's/%proxy_port%/%web_port%/; s/%proxy_ssl_port%/%web_ssl_port%/' /usr/local/hestia/data/templates/web/nginx/php-fpm/kairos.*tpl
   v-change-web-domain-tpl <usuario> kairos.example.com kairos yes

   # nginx delante de Apache: son plantillas de proxy.
   cp server/memory_platform/hestia/kairos.tpl  /usr/local/hestia/data/templates/web/nginx/kairos.tpl
   cp server/memory_platform/hestia/kairos.stpl /usr/local/hestia/data/templates/web/nginx/kairos.stpl
   v-change-web-domain-proxy-tpl <usuario> kairos.example.com kairos '' yes
   ```

   La línea de `sed` hace falta sin Apache: allí Hestia no tiene puertos de proxy, y nginx rechazaría la configuración. También puedes elegir la plantilla `kairos` en el panel, al editar el dominio. Usa copias con nombre propio: Hestia sobrescribe sus plantillas por defecto al actualizarse.
3. Activa en el dominio SSL con Let's Encrypt, «Force SSL» y HSTS.
4. Si cambias una plantilla ya aplicada, regenera la configuración con `v-rebuild-web-domain <usuario> kairos.example.com`.

## 5. Limitar quién llega al puerto local

La API confía en la pasarela de entrada de Docker (`10.245.237.9`, o la que hayas definido). Todo lo que conecta a `127.0.0.1:5173` entra por esa pasarela, así que cualquier proceso del VPS podría enviar un `X-Forwarded-For` falso, elegir la IP registrada y esquivar el tope de inicios de sesión por IP. Si el VPS tiene otros usuarios de Hestia, otras webs o contenedores de Portainer, restringe los puertos locales al usuario de nginx y a root (el verificador de despliegue se ejecuta como root):

```sh
NGINX_USER=$(ps -o user= -C nginx | grep -v '^root$' | sort -u | head -n1)
for port in 5173 8790; do
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -j REJECT
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -m owner --uid-owner root -j ACCEPT
  iptables -I OUTPUT -o lo -p tcp --dport "$port" -m owner --uid-owner "$NGINX_USER" -j ACCEPT
done
```

Estas reglas dan por hecho el `userland-proxy` de Docker, que viene activado por defecto. Para que sobrevivan a un reinicio, ponlas en un script lanzado por una unidad de systemd con `After=docker.service`.

Hestia regenera sus reglas de iptables cada vez que cambias el cortafuegos o fail2ban desde el panel. Después de un cambio así:

1. Vuelve a aplicar estas reglas.
2. Reinicia Docker (`systemctl restart docker`): la regeneración puede borrar las cadenas que Docker necesita, y los contenedores se quedan sin red.
3. Ejecuta `python3 scripts/deploy-memory.py --apply`: en una instalación existente conserva los datos y termina con la verificación (`Kairos deployment verified`).

Comprueba la restricción:

```sh
sudo -u nobody curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5173/   # 000: rechazado
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5173/                    # 200
```

## 6. Verificar

```sh
curl -sI https://kairos.example.com/ | head -n1                                      # HTTP/2 200
curl -s -o /dev/null -w '%{http_code}\n' https://kairos.example.com/metrics          # 404
python3 scripts/deploy-memory.py --apply                                              # «Kairos deployment verified», sin ningún aviso detrás
```

Entra en `https://kairos.example.com/app/` con la cuenta de Google del administrador (`--google-email` en la instalación, o `memory-admin link-identity`, como explica [Acceso inicial](server-install.es.md#acceso-inicial-y-primer-proyecto)). Después comprueba que la sesión guarda **tu** IP, y no `127.0.0.1` ni la pasarela de Docker, siguiendo [Claves y acceso](operations-access.es.md#límites-de-acceso-y-ip-del-cliente). Esta comprobación sustituye a la de la cadena Caddy → `portal-edge` → nginx → API de la guía general: aquí la cadena es nginx de Hestia → `portal-edge` → nginx → API.

## Si el VPS tiene Portainer

Puedes usar Portainer para consultar Kairos: contenedores, logs y estado. Kairos aparecerá como *stack* externo («limited»).

- **Instala y actualiza solo por SSH**, con `deploy-memory.py`. No crees Kairos como *stack* desde la web de Portainer. El script hace más que levantar contenedores: valida el directorio de secretos, genera las claves y el usuario inicial, combina `.env` con `.private/memory-platform.env` y los overrides, construye las imágenes y termina con la verificación. El motor de Compose de Portainer puede, además, no entender `gw_priority` ni `volume.subpath`.
- **No uses** «Recreate», «Duplicate/Edit» ni la actualización de imagen sobre los contenedores de Kairos. Esas acciones recrean el contenedor sin los ficheros de override ni las variables privadas. Para actualizar, usa `python3 scripts/deploy-memory.py --apply`, y para cualquier otra operación, [operación y recuperación](operations.es.md).
- **Protege Portainer.** Quien entra en Portainer controla Docker entero: puede leer los volúmenes de Kairos (base de datos y secretos) y ejecutar comandos dentro de sus contenedores. No expongas sus puertos (9443, 9000 y 8000) a internet. Si lo publicas a través del nginx de Hestia, limita el acceso por IP y mantén pocos usuarios administradores.
- Los contenedores de otros *stacks* no alcanzan `127.0.0.1:5173` salvo que usen la red del anfitrión. Revisa la comprobación del paso 1.

## Copias de seguridad y actualizaciones

- Las copias de seguridad de Hestia no incluyen los volúmenes de Docker. Usa las copias cifradas de Kairos y prueba la restauración aislada, como se describe en [operación y recuperación](operations-backup.es.md).
- Al actualizar Hestia no cambia nada en Kairos, porque las plantillas con nombre propio se conservan. Para actualizar Kairos, sigue [Actualizar Kairos](operations-upgrade.es.md#actualizar) y vuelve a verificar. Desde la 0.5.0, [configura antes la entrada con Google](operations-upgrade.es.md#desde-la-050-entrar-con-google): sin ella nadie puede entrar en el portal.

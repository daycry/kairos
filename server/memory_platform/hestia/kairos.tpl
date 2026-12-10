#=========================================================================#
# Kairos: HestiaCP nginx template for HTTP (port %proxy_port%).           #
# Copy to /usr/local/hestia/data/templates/web/nginx/kairos.tpl            #
# (nginx + Apache: proxy template) or .../web/nginx/php-fpm/kairos.tpl     #
# (nginx only: web template). See docs/server-install-hestia.md.          #
# Kairos must keep 127.0.0.1:5173 bound to loopback.                      #
#=========================================================================#

server {
	listen      %ip%:%proxy_port%;
	server_name %domain_idn% %alias_idn%;
	error_log   /var/log/%web_system%/domains/%domain%.error.log error;

	# Hestia's "Force SSL" redirect and Let's Encrypt challenges.
	include %home%/%user%/conf/web/%domain%/nginx.forcessl.conf*;

	location ~ /\.(?!well-known\/) {
		deny all;
		return 404;
	}

	# /metrics is internal (MEMORY_METRICS=internal): never serve it publicly.
	location ~ ^/(memory-api/)?metrics(/|$) {
		return 404;
	}

	location / {
		proxy_pass http://127.0.0.1:5173;
		proxy_http_version 1.1;
		proxy_set_header Connection "";
		proxy_set_header Host $host;
		# Overwrite, do not append: Kairos trusts this hop and must see only
		# the address nginx itself observed.
		proxy_set_header X-Forwarded-For $remote_addr;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_buffering off;
		proxy_request_buffering off;
		proxy_read_timeout 90s;
		client_max_body_size 1m;
	}

	include %home%/%user%/conf/web/%domain%/nginx.conf_*;
}

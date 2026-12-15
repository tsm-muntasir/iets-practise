#!/bin/sh
# Runs as 18-select-config.sh, before the stock 20-envsubst-on-templates.sh renders templates. Chooses the HTTP-only or the HTTPS server
# template from NGINX_TLS, so the same image works before a certificate exists (first deploy,
# when certbot still has to prove control of the domain) and after.
set -eu

: "${SERVER_NAME:?SERVER_NAME must be set (the public host name)}"
mode="${NGINX_TLS:-on}"
src=/etc/nginx/templates-src

case "$mode" in
  on)  cp "$src/site-https.conf.template" /etc/nginx/templates/default.conf.template ;;
  off) cp "$src/site-http.conf.template"  /etc/nginx/templates/default.conf.template ;;
  *)   echo "NGINX_TLS must be 'on' or 'off', got '$mode'" >&2; exit 1 ;;
esac
echo "nginx: using $mode configuration for $SERVER_NAME"

#!/bin/sh
# Obtain and renew a Let's Encrypt certificate, then publish it to the shared
# volume that nginx reads. Used by docker-compose.letsencrypt.yml.
#
# Required environment:
#   CERTBOT_DOMAIN  public DNS name (for example venturex.example.com)
#   CERTBOT_EMAIL   contact email for renewal notices
# Optional:
#   CERTBOT_STAGING=true  use the Let's Encrypt staging CA (for tests)
set -eu

: "${CERTBOT_DOMAIN:?Set CERTBOT_DOMAIN to the public domain name}"
: "${CERTBOT_EMAIL:?Set CERTBOT_EMAIL to the certificate contact email}"

STAGING_FLAG=""
if [ "${CERTBOT_STAGING:-false}" = "true" ]; then
  STAGING_FLAG="--staging"
fi

publish_certs() {
  src="/etc/letsencrypt/live/venturex"
  if [ -f "$src/fullchain.pem" ] && [ -f "$src/privkey.pem" ]; then
    cp "$src/fullchain.pem" /shared/fullchain.pem
    cp "$src/privkey.pem" /shared/privkey.pem
    chmod 644 /shared/fullchain.pem /shared/privkey.pem
    echo "[certbot] published certificate for $CERTBOT_DOMAIN"
  fi
}

# Wait for the nginx webroot volume to be ready.
i=0
while [ ! -d /var/www/certbot ] && [ "$i" -lt 30 ]; do
  i=$((i + 1))
  sleep 2
done

if [ ! -f /etc/letsencrypt/live/venturex/fullchain.pem ]; then
  echo "[certbot] requesting first certificate for $CERTBOT_DOMAIN"
  certbot certonly --webroot -w /var/www/certbot \
    -d "$CERTBOT_DOMAIN" --cert-name venturex \
    --email "$CERTBOT_EMAIL" --agree-tos --no-eff-email --non-interactive \
    $STAGING_FLAG || echo "[certbot] initial request failed; will retry on the renewal loop"
fi
publish_certs

# Renew twice a day. nginx reloads every 10 minutes and picks up new files.
while true; do
  sleep 43200 &
  wait $!
  echo "[certbot] checking renewal"
  certbot renew --webroot -w /var/www/certbot --non-interactive --quiet $STAGING_FLAG \
    || echo "[certbot] renewal check failed; will retry later"
  publish_certs
done

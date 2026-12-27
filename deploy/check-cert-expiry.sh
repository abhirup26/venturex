#!/bin/sh
# Check a TLS certificate for upcoming expiry.
#
# Usage:
#   deploy/check-cert-expiry.sh /path/to/fullchain.pem [warn_days]
#
# Exit codes:
#   0  certificate is valid for more than warn_days (default 14)
#   1  certificate expires within warn_days, is expired, or cannot be read
#
# Example cron entry (daily at 08:00):
#   0 8 * * * /opt/venturex/deploy/check-cert-expiry.sh \
#     /opt/venturex/certs/fullchain.pem 14 >> /var/log/venturex-cert.log 2>&1
set -eu

CERT_PATH="${1:-/etc/nginx/certs/fullchain.pem}"
WARN_DAYS="${2:-14}"

if [ ! -r "$CERT_PATH" ]; then
  echo "[cert-expiry] ERROR: cannot read certificate: $CERT_PATH"
  exit 1
fi

if ! command -v openssl >/dev/null 2>&1; then
  echo "[cert-expiry] ERROR: openssl is required"
  exit 1
fi

END_DATE="$(openssl x509 -in "$CERT_PATH" -noout -enddate 2>/dev/null | cut -d= -f2- || true)"
SUBJECT="$(openssl x509 -in "$CERT_PATH" -noout -subject 2>/dev/null || true)"
if [ -z "$END_DATE" ]; then
  echo "[cert-expiry] ERROR: not a readable PEM certificate: $CERT_PATH"
  exit 1
fi

SECONDS_LEFT="$(( WARN_DAYS * 86400 ))"
if openssl x509 -in "$CERT_PATH" -noout -checkend "$SECONDS_LEFT" >/dev/null 2>&1; then
  echo "[cert-expiry] OK: $SUBJECT expires $END_DATE (more than $WARN_DAYS days left)"
  exit 0
fi

echo "[cert-expiry] WARNING: $SUBJECT expires $END_DATE (less than $WARN_DAYS days left or expired)"
exit 1

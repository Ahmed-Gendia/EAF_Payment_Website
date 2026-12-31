#!/bin/bash
set -eu
for host in "$PUBLIC_HOST" "$STAFF_HOST"; do
    curl --fail --silent --max-time 10 --output /dev/null "https://$host/"
done
pg_isready -q
systemctl is-active --quiet eaf.service
test -n "$(find /var/backups/eaf -name '*.dump.age' -size +0c -mmin -1560 -print -quit)"

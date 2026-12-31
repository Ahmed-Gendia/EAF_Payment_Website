#!/bin/bash
set -euo pipefail
umask 077
cd /var/backups/eaf
name="eaf-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
pg_dump -Fc --no-owner | age -R /etc/eaf/recipients.txt -o "$name.part"
mv -- "$name.part" "$name"
sha256sum "$name" > "$name.sha256"

#!/bin/sh
# Çalışma alanının günlük yedeği; 14 günden eskiler silinir.
# Docker: docker compose -f deploy/docker-compose.yml exec -T vep sh -c 'tar czf - -C /data .' > yedek.tgz
# cron:   0 3 * * *  /opt/vep/deploy/backup.sh /yol/workspace /yol/yedekler
set -eu
SRC="${1:?çalışma alanı klasörü}"
DST="${2:?yedek klasörü}"
mkdir -p "$DST"
tar czf "$DST/vep-$(date +%Y%m%d-%H%M).tgz" -C "$SRC" .
find "$DST" -name 'vep-*.tgz' -mtime +14 -delete

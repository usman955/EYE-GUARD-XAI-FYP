#!/usr/bin/env bash
# Daily backup of EyeGuard data: a consistent copy of the database plus the scan images and keys.
#   sudo bash /opt/eyeguard/deploy/backup.sh            (or schedule it, see DEPLOY.md)
# Keeps the last 14 backups in /var/backups/eyeguard (root only).
set -euo pipefail
DATA="${EYEGUARD_DATA:-/var/lib/eyeguard}"
DEST="${EYEGUARD_BACKUP_DIR:-/var/backups/eyeguard}"
KEEP="${EYEGUARD_BACKUP_KEEP:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
install -d -m 700 "$DEST"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

if [[ -f "$DATA/eyeguard.db" ]]; then      # SQLite online backup: safe while the server is running
  python3 - "$DATA/eyeguard.db" "$TMP/eyeguard.db" <<'PY'
import sqlite3, sys
src, dst = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
src.backup(dst); dst.close(); src.close()
PY
fi
tar -C "$DATA" -czf "$TMP/files.tgz" --exclude='./eyeguard.db*' .
tar -C "$TMP" -czf "$DEST/eyeguard-$STAMP.tgz" .
chmod 600 "$DEST/eyeguard-$STAMP.tgz"
ls -1t "$DEST"/eyeguard-*.tgz | tail -n +"$((KEEP + 1))" | xargs -r rm -f
echo "Backup written: $DEST/eyeguard-$STAMP.tgz"

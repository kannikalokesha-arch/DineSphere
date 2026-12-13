#!/usr/bin/env bash
BACKUP_DIR="/var/backups/dinesphere"
mkdir -p "$BACKUP_DIR"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
sqlite3 /var/www/dinesphere/restaurant.db ".backup '$BACKUP_DIR/dinesphere_$TIMESTAMP.db'"
find "$BACKUP_DIR" -type f -name "*.db" -mtime +14 -delete

#!/bin/bash
set -e
TIMESTAMP=$(date +%Y%m%d_%H%M)
BACKUP_DIR="/backups"
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/files"
echo "Backing up database..."
docker compose exec -T postgres pg_dump -U arechs arechs > "$BACKUP_DIR/db/arechs_${TIMESTAMP}.sql"
echo "Backing up uploads..."
docker compose cp backend:/app/uploads - | gzip > "$BACKUP_DIR/files/uploads_${TIMESTAMP}.tar.gz"
echo "Cleaning old backups (>30 days)..."
find "$BACKUP_DIR/db" -name "arechs_*.sql" -mtime +30 -delete 2>/dev/null || true
find "$BACKUP_DIR/files" -name "uploads_*.tar.gz" -mtime +30 -delete 2>/dev/null || true
echo "Backup complete: $TIMESTAMP"

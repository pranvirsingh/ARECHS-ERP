#!/bin/bash
# Restore 6 new .bak files into SQL Server container with _new2 suffix.
set -e
CONTAINER=$(docker ps --format "{{.Names}}" | grep -i "sql\|mssql" | head -1)
if [ -z "$CONTAINER" ]; then
  echo "No SQL Server container running"
  exit 1
fi
echo "Using container: $CONTAINER"

BAK_DIR="/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/DataDump_NewERP_Server"
docker exec "$CONTAINER" mkdir -p /var/opt/mssql/backup-new

# Copy files into container
for f in ERP.bak ERPNew.bak rmcpl.bak RMCPLNew.bak scpl.bak ScplProject.bak; do
  docker cp "$BAK_DIR/$f" "$CONTAINER:/var/opt/mssql/backup-new/$f"
  echo "Copied $f"
done

# Map .bak -> new database name
declare -a MAP=(
  "ERP.bak:ERP_new2"
  "ERPNew.bak:ERPNew_new2"
  "rmcpl.bak:rmcpl_new2"
  "RMCPLNew.bak:RMCPLNew_new2"
  "scpl.bak:scpl_new2"
  "ScplProject.bak:ScplProject_new2"
)

for entry in "${MAP[@]}"; do
  BAK="${entry%:*}"
  DB="${entry#*:}"
  echo ""
  echo "=== Restoring $BAK -> $DB ==="

  # Get logical filenames from the backup
  FILELIST=$(docker exec "$CONTAINER" /opt/mssql-tools18/bin/sqlcmd \
    -S localhost -U sa -P 'Rmcpl@2020' -C -N -h -1 -W \
    -Q "SET NOCOUNT ON; RESTORE FILELISTONLY FROM DISK = '/var/opt/mssql/backup-new/$BAK'" 2>&1)

  DATA_LOGICAL=$(echo "$FILELIST" | awk 'NR==1 {print $1}')
  LOG_LOGICAL=$(echo "$FILELIST" | awk 'NR==2 {print $1}')

  echo "  Data logical: $DATA_LOGICAL"
  echo "  Log  logical: $LOG_LOGICAL"

  docker exec "$CONTAINER" /opt/mssql-tools18/bin/sqlcmd \
    -S localhost -U sa -P 'Rmcpl@2020' -C -N \
    -Q "RESTORE DATABASE [$DB] FROM DISK = '/var/opt/mssql/backup-new/$BAK' WITH \
        MOVE '$DATA_LOGICAL' TO '/var/opt/mssql/data/${DB}.mdf', \
        MOVE '$LOG_LOGICAL' TO '/var/opt/mssql/data/${DB}_log.ldf', \
        REPLACE, RECOVERY"

  echo "  Restored $DB"
done

echo ""
echo "=== All backups restored ==="

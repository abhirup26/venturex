# VentureX Backup and Disaster Recovery

This procedure covers automatic backups, integrity checks, restore validation, maintenance isolation, rollback and off-host copies.

## 1. Backup schedule and retention

The backend background loop runs automatic backups when `VENTUREX_BACKUP_SCHEDULE_ENABLED=true` (enabled by `docker-compose.yml`). Defaults:

- Interval: every 24 hours (`VENTUREX_BACKUP_INTERVAL_HOURS=24`).
- Retention: keep the newest 14 backups (`VENTUREX_BACKUP_RETENTION_COUNT=14`).
- Stale threshold: 26 hours (`VENTUREX_BACKUP_STALE_AFTER_HOURS=26`).
- State file: `/data/reports/backups/.auto_backup_state.json` with last attempt, last success, next due time, size and error.

Each PostgreSQL backup uses `pg_dump --format=custom` (`.dump`) and gets a `.metadata.json` sidecar with format, table count, size, creation time, tool version and SHA-256.

Backups are stored inside the `backend_data` volume. **A volume is not a backup.** Copy backups to a separate host or object store on a schedule. Example cron entry on the Docker host:

```
0 3 * * * docker cp venturex-backend-1:/data/reports/backups/. /mnt/offsite/venturex/ && \
  find /mnt/offsite/venturex -name '*.dump' -mtime +30 -delete
```

Align the off-site retention with business and compliance rules. Encrypt the off-site copy and restrict access to operators.

## 2. Verify a backup

- UI: Backup Management shows each file, size, metadata and verification result.
- API: `GET /api/admin/backups/verify?name=<backup-file>` checks the file SHA-256 against its metadata sidecar. Admin permission `backup.manage` is required.
- The name check rejects path traversal (`Path(name).name == name`, no leading dot).
- Manual check:

```
docker compose exec backend python scripts/verify_pg_backup.py /data/reports/backups/<file>.dump
```

Test restoring a backup at least once a quarter and after major releases on a disposable stack.

## 3. Restore through the API or UI

Only an admin with `backup.manage` can start a restore. The restore flow:

1. Acquires the shared maintenance lock (atomic file lock under `/data/reports/runtime/`).
2. Stops new requests with `503 maintenance_mode` and drains in-flight requests for up to 15 seconds. If requests do not drain, it returns `503 database_busy` and the service stays available.
3. Validates the archive in a temporary database (`pg_restore --list`, required table check, restore to temporary DB, table and active super-admin check) so a bad file never touches production.
4. Writes a safety backup (`pre_restore_<timestamp>.dump`) before changing the database.
5. Restores the live database in one `pg_restore --single-transaction --exit-on-error` transaction. If it fails, PostgreSQL rolls back and the previous database stays intact.
6. Writes the outcome to `/data/reports/backups/.restore_status.json`; metrics and System Status show it.

The temporary verification database is always dropped.

## 4. Maintenance lock, crash recovery and concurrency

- State files live in `/data/reports/runtime/`: `maintenance.json` and `maintenance.lock`.
- Lock acquisition uses an OS file lock (`fcntl.flock`) plus an atomic JSON state file with owner PID, token and expiry.
- Only one restore can run. A second restore or process gets `409 maintenance_busy`.
- If the backend process crashes during a restore, the lock is released when the process exits and the state expires after `VENTUREX_MAINTENANCE_LOCK_TIMEOUT_SECONDS` (default 900). Stale state is cleaned up on the next request.
- The production deployment runs one backend worker. Single-worker mode is enforced in production configuration and documented in `DEPLOYMENT.md`. Do not raise `--workers` above 1.

## 5. Manual restore from the command line

If the API is not available:

```
docker compose stop frontend
docker compose exec backend sh -c 'pg_restore --clean --if-exists --no-owner --no-privileges \
  --single-transaction --exit-on-error \
  --dbname "$VENTUREX_DATABASE_URL" /data/reports/backups/<backup>.dump'
docker compose start frontend
```

Keep clients out during a manual restore. Restart the backend afterwards to clear cached state.

## 6. SQLite fallback

For the local SQLite configuration, backups are consistent copies made through the SQLite backup API, and a restore keeps a safety copy. The maintenance lock is still respected. Do not use SQLite for multi-user production.

## 7. Recovery targets

- Logical backups run every 24 hours by default. Expected data loss (RPO) after a host failure is up to the backup interval; run more often (`VENTUREX_BACKUP_INTERVAL_HOURS`) if needed.
- Restore time (RTO) for the demo dataset is a few seconds. It grows with database size; measure on a disposable stack with production-sized data.
- The database has no write-ahead-log archiving or streaming replica configured by default. Point-in-time recovery and a hot standby require external PostgreSQL configuration, which is outside this Compose stack.

## 8. Verification evidence

On a disposable Compose project, `backend/scripts/verify_api_restore.py`:

1. logs in and captures table, row-count, index, constraint and sequence snapshots,
2. creates a native backup,
3. adds a marker record,
4. restores through `POST /api/admin/restore` while observing blocked requests during maintenance,
5. checks that tables, core rows, indexes, constraints, sequences and active super admin match the snapshot and that the marker record is gone.

Run it only on a disposable stack:

```
VENTUREX_RESTORE_TEST_CONFIRM=1 python scripts/verify_api_restore.py --base-url http://127.0.0.1:8000
```

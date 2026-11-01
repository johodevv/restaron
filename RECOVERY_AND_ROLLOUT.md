# Recovery and rollout

All improvement commits are on `codex/audit-improvements-20261101`. Updating Git
does not replace an already running backend or publish a new frontend build.

Before activating the new version, inspect the outstanding printer queue with
the kitchen/cashier. Unknown deliveries require paper inspection. The new FIFO
queue stops behind uncertain/paused work; never mass-mark old tickets printed or
retry them without checking. Use the existing administrator resolution dialog.

## Backups

The private stage-1 bundle and its isolated restored copy are indexed by
`backups/audit_stage1/latest.json`. They contain credentials and customer data;
never commit or upload them to GitHub. Recovery manifests verify all file hashes
and every database table. `restore-isolated` refuses an existing directory.

After backend activation, maintenance runs hourly. It removes only expired
session/idempotency records and completed print jobs, and makes a SQLite backup.
Once per day it also snapshots uploads, receipt PDFs and available private
configuration files into a verified `full_*` bundle. Verified daily bundles
expire after 14 days; incomplete bundles are retained for inspection.

Set `BACKUP_EXTRA_DIR` to an approved external disk/network directory to keep an
independent copy. Missing/unavailable external storage is reported as a backup
failure; an interrupted full copy is retried. A local backup does not protect
against losing the computer's drive. PostgreSQL deployments require a separately
configured pg_dump/restore schedule; this SQLite backup worker reports that
requirement instead of claiming a PostgreSQL backup succeeded.

## Supervision and health

Use supervisor `serve` mode for crash and hang recovery. It checks `/health/live`
after a 60-second startup grace period, and restarts its owned child after three
consecutive failed checks. Offline printers do not trigger backend restart.
Backend logs rotate at 2 MiB with three previous files.

`/health` separately reports database/disk readiness, unresolved printer counts,
oldest queued work and the current process's last scheduled-backup result.
`ready: true` with a printer warning means the application is available but
printer delivery needs action. Startup/update tools recognize that distinction.

## Activation

Use the project's existing Windows update/startup workflow after queue review;
it backs up data, rebuilds the frontend and scopes process control to this
checkout. Check readiness, payment totals, a new kitchen order, one additional
item and one cancellation with the actual printers. Preserve the pre-update
backup and verify an external recovery copy before retiring old backups.

Generated scratch directories and prior build backups from earlier work were
not mass-deleted: their ownership and recovery value must be checked individually.

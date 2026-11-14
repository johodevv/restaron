# RestAron improvements — 2026-11-01

Work branch: `codex/audit-improvements-20261101`.

Private recovery bundles belong under ignored `backups/`; never upload their
database, settings, manifests, print inventory or media to GitHub.

## Stage 1 — recovery baseline

`backend/tools/recovery_bundle.py` creates a read-only SQLite/WAL snapshot with
media and private settings, SHA-256 checksums, per-table record digests and a
pending printer inventory. `verify` checks it; `restore-isolated` refuses an
existing destination and verifies every restored file and table. It never starts
the application or its physical printer worker.

Operator verification is still required for physical delivery of old receipts.
No pending or uncertain print job is marked printed or retried by this tool.

Validation results are recorded after running each stage's checks.

Stage 1 passed: 17 recovery/backup tests. A private live snapshot containing 25
tables and 162 files was restored into a separate directory. Every table digest
and file checksum matched. The restored API health and restaurant menu reads
passed without starting printer workers; table contents remained unchanged.
The snapshot includes 52 outstanding printer jobs, which still require physical
operator reconciliation. Private snapshot paths are recorded only under
`backups/audit_stage1/latest.json`.

## Stage 2 — upload boundaries

Image reads stop at 5 MiB plus one byte; compression runs outside the event loop.
Misleading filename extensions cannot create HTML uploads. Cleanup accepts only
application UUID image paths inside the upload root. Replacing an image retains
its previous file for shared/history references and database rollback safety.

Validation: 18 upload, customer-security and hygiene tests passed. The first run
exposed an incorrect test import (router instead of module); the import was fixed
and the complete selected suite rerun successfully.

## Stage 3 — printer delivery

Queues now preserve FIFO across LAN aliases, retries and unresolved jobs. Five
known failures pause a printer's head job persistently; an authorized operator
can resume it from the banner. Unknown delivery still requires paper inspection.
Bar orders and cancellation slips honor the configured bar printer. Checkout
responses separate successful payment from queued/disabled/failed printing and
show a persistent cashier notification when printing could not be queued.

Validation: 38 printer/reliability/regression tests and all 56 frontend tests
passed; production frontend compilation passed. Existing queue tests were updated
to require explicit operator resumption after the new pause threshold.

## Stage 4 — confirmation and financial definitions

Dashboard paid sales and revenue charts use the payment closing day (Tashkent),
excluding unpaid accounts. Open balances and daily net cash movements are
separate fields. Final takeaway/delivery creation can atomically enqueue kitchen
tickets; incremental POS saves remain drafts until the waiter confirms them.
The takeaway confirmation action now queues a ticket instead of only changing
the status. Retry keys preserve one order and one initial ticket.

Validation: 44 financial/date/concurrency/audit tests passed, then all three new
financial/confirmation scenarios were rerun after adding atomic create-and-print.
Production frontend compilation passed after the final changes.

## Stage 5 — live updates and order discovery

Admin business events use one coalesced refresh (tables, active orders, dashboard
and calls), eliminating the second nine-request reload. In-flight changes cause
one follow-up refresh. Payment events and reconnects refresh affected lists.
Kitchen refreshes ignore unrelated calls and printer-status events. Takeaway and
delivery default to active accounts, with server-side literal search and 50-row
pages; late responses cannot replace a newer filter/page request. List summaries
also carry the order version.

Validation: search/pagination and permission tests passed (5 tests), the final
pagination regression was rerun successfully after summary version changes,
58 frontend tests passed, and final production compilation passed.

## Stage 6 — query and event-loop efficiency

Ownership validation batches distinct foreign IDs rather than querying for every
order line, with the same restaurant criteria and bounded parameter lists.
Password hashing for staff creation/reset runs in a thread. Receipt archives
have a restaurant/date/id index in both fresh schemas and startup migrations.
The SQLite write gate and single-process safety guard remain in place.

Validation: 41 query-efficiency, staff, permission and audit tests passed. A
100-line order requires fewer than ten ownership-ID SELECTs; receipt-list EXPLAIN
uses the composite index without a temporary sort. Hardware speed claims are
deferred to the final workload measurements.

## Stage 7 — supervision, maintenance and deployment storage

The supervisor probes event-loop liveness and rotates backend output. Readiness
remains separate from printer/backup warnings. Hourly maintenance backs up SQLite
and expires only technical records; daily full bundles include media and private
settings. An interrupted external copy is resumed and verified. Completed daily
bundles expire after 14 days; unresolved jobs and business history are preserved.
Docker build contexts exclude credentials/runtime data, and PDF/backup storage
has explicit volumes. See RECOVERY_AND_ROLLOUT.md for activation and limitations.

Validation: 16 maintenance/backup/performance tests and 46 Windows/supervision
tests passed; all three maintenance tests were rerun after adding interrupted
external-copy recovery. A new private live full bundle (25 tables, 162 files)
was verified and restored separately. The user subsequently selected storage
inside RestAron; no external backup location is configured.

## Stage 8 — acceptance and portable installation

Full backend validation: 287 passed. Windows/update/supervision/portability:
48 passed. Frontend: 58 passed and final production compilation passed.
857 local ASGI workload requests completed without errors. See
FINAL_VALIDATION_2026-11-01.md for the latency table and practical limits.

Final fixes normalize Windows printer case/LAN port aliases and rebuild unusable
copied Python environments while preserving old environments and business data.
Backup inventories stream rows and remain compatible with the original bundles;
all 12 affected recovery/maintenance scenarios passed after these changes.
The first installer check passed on the real checkout without installation.

Software changes and automated checks are complete. Activation is not automatic:
outstanding real receipts require paper inspection before the new FIFO worker is
started. Actual second-computer/printer acceptance is still required after
installation using the documented two-step workflow.

## Transfer follow-up

The user confirmed the original 52 outstanding print jobs were disconnected-
printer tests. The exact snapshot IDs/content were validated, a verified backup
was taken, and all 52 were cancelled with audit entries. All other table digests
were unchanged. The cleanup tool's three isolated tests passed after correcting
its test backup-directory isolation.

The Windows installer now creates a zero-delay boot trigger, a per-logon website
launcher that waits for local readiness, and a Private/LocalSubnet port-8000
firewall rule. PowerShell tests construct the task in memory, write a shortcut
only in Temp and mock browser/firewall actions; no live task or firewall changed.
A private transfer-package tool uses a fresh committed Git checkout and a
verified recovery bundle. It excludes old Python environments and process files
and checks every ZIP member's checksum. The transfer-package regression passed.
The update task also preserves the zero-delay boot behavior. Focused validation:
12 backend cleanup/recovery tests, 37 Windows/update/package tests and two
environment portability tests passed. Three PowerShell sections passed without
registering a task, launching a browser or changing firewall rules.

Building against the real snapshot exposed WAL/SHM sidecars absent from the
initial package fixture. Recovery creation now finalizes only its isolated copy
in DELETE journal mode before hashing. A WAL-source regression verifies the
committed rows remain intact, the live journal mode stays WAL and the bundle
contains no sidecars. Both WAL and DELETE source packaging are exercised.

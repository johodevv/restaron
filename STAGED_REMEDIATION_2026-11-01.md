# RestAron staged remediation

Work is authorized: implement each stage, verify it, push that stage to GitHub, then proceed. Do not mark hardware or long-duration checks complete without evidence.

Branch: `codex/audit-improvements-20261101` in `johodevv/restaron`.

The pre-change source and private recovery bundle are stored outside Git in `backups/staged_audit/20261101T114331097701Z`. The bundle passed checksum, database inventory and isolated restore checks. Existing user changes were preserved.

| Stage | Status | Evidence / remaining work |
|---|---|---|
| 0. Recovery baseline | Verified locally | Source snapshot and live SQLite backup restored into an isolated directory. |
| 1. Printer reprints and warnings | Verified locally; ready to push | Original reproductions failed as expected. Final full backend suite: 341 passed; frontend: 71 passed; production build passed. Browser test confirmed the waiter sees two uncertain printers and cannot resolve them. Snapshot copies, 20 parallel reprint retries, raw/archive bypass guards, ownership and tenant boundaries passed. |
| 2. Security | Pending | Compatible dependency updates, multipart bounds, table-scoped guest tokens, aggregate login budget. |
| 3. Live updates | Pending | Bound scheduler delay, cashier events, reconnection verification. |
| 4. Dates | Pending | Tashkent calendar dates for reports and KPI. |
| 5. Measurements | Pending | Real server-process telemetry, SQL/gate/pool timings and transport diagnosis. |
| 6. Performance | Pending | Paginated report details, measured query and transaction improvements. |
| 7. Backups and retention | Pending | External destination requested; safe build/backup retention and rollback checks. |
| 8. Acceptance | Pending | Full regression, concurrent workflows, failure recovery, scheduled maintenance and sustained load. |
| 9. Real devices / rollout | In progress (device connected) | User authorized Samsung SM-A165F over USB debugging. Physical printer is installed as POSPrinter POS80 on USB002. Device and paper-output checks remain. |

No application deployment, real order mutation or physical printing has been performed as part of the remediation so far. Test database and printer transport remain isolated. The user authorized using the connected phone for acceptance tests.

User constraints: target peak load is 30 waiters. The server will move to another Windows computer; paths, automatic directory creation, fresh dependencies and transfer/restore must work on the destination. No independent external backup destination has been supplied; do not mislabel a same-disk automatic backup as off-device protection.

Stage 1 evidence: `scratch/stage1_backend_tests_verified.txt`, `scratch/stage1_frontend_tests.txt`, `scratch/stage1_build.txt`, `scratch/stage1_waiter_printer_warning.png` (local-only). Backend first full run caught an outdated role expectation; it was updated to assert that cashier and developer also receive printer alerts, and the entire suite was rerun successfully.

Earlier audit correction: admin/cashier POS already has PrinterStatusBanner; the missing visibility was on the waiter screen. Do not report the admin panel as absent.

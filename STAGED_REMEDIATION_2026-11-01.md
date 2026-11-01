# RestAron staged remediation

Work is authorized: implement each stage, verify it, push that stage to GitHub, then proceed. Do not mark hardware or long-duration checks complete without evidence.

Branch: `codex/audit-improvements-20261101` in `johodevv/restaron`.

The pre-change source and private recovery bundle are stored outside Git in `backups/staged_audit/20261101T114331097701Z`. The bundle passed checksum, database inventory and isolated restore checks. Existing user changes were preserved.

| Stage | Status | Evidence / remaining work |
|---|---|---|
| 0. Recovery baseline | Verified locally | Source snapshot and live SQLite backup restored into an isolated directory. |
| 1. Printer reprints and warnings | Pushed: 59449c5 | Full backend: 341 passed; frontend: 71 passed; build passed. Browser verified waiter warnings and restricted resolution. Snapshot copies, 20 parallel retries, raw/archive bypass guards and ownership/tenant boundaries passed. GitHub commit and remote branch SHA verified. |
| 2. Security | Pushed: b71a6d9 | Full backend: 349 passed without warnings; frontend: 71 passed; portability/supervision: 50 passed; build passed. OSV checked 55 installed packages with no advisory matches. Old HS256 token format and commit-before-response behavior passed. Remote branch SHA verified. |
| 3. Live updates | Pushed: 7f8f368 | Continuous-event starvation reproduced and fixed; cashier/developer creation, kitchen and delivery routing corrected. Ready events reach the assigned waiter once and also reach cashier/chef. Full backend: 351 passed; targeted backend: 33 passed; frontend: 72 passed including connection recovery/fallback; build passed. Remote SHA verified. |
| 4. Dates | Verified locally; ready to push | Shared Tashkent calendar presets; invalid dates/ranges rejected; errors visible without stale/zero financial results; obsolete responses ignored. Unpaid served orders excluded from paid KPI; two staff reports constrained to the authenticated restaurant. Full backend: 364 passed; targeted backend: 20 passed; frontend: 73 passed; build passed; browser verified presets, error and recovery. |
| 5. Measurements | Pending | Real server-process telemetry, SQL/gate/pool timings and transport diagnosis. |
| 6. Performance | Pending | Paginated report details, measured query and transaction improvements. |
| 7. Backups and retention | Pending | External destination requested; safe build/backup retention and rollback checks. |
| 8. Acceptance | Pending | Full regression, concurrent workflows, failure recovery, scheduled maintenance and sustained load. |
| 9. Real devices / rollout | In progress (device connected) | User authorized Samsung SM-A165F over USB debugging. Physical printer is installed as POSPrinter POS80 on USB002. Device and paper-output checks remain. |

No application deployment, real order mutation or physical printing has been performed as part of the remediation so far. Test database and printer transport remain isolated. The user authorized using the connected phone for acceptance tests.

User constraints: target peak load is 30 waiters. The server will move to another Windows computer; paths, automatic directory creation, fresh dependencies and transfer/restore must work on the destination. No independent external backup destination has been supplied; do not mislabel a same-disk automatic backup as off-device protection.

Stage 1 evidence: `scratch/stage1_backend_tests_verified.txt`, `scratch/stage1_frontend_tests.txt`, `scratch/stage1_build.txt`, `scratch/stage1_waiter_printer_warning.png` (local-only). Backend first full run caught an outdated role expectation; it was updated to assert that cashier and developer also receive printer alerts, and the entire suite was rerun successfully.

Earlier audit correction: admin/cashier POS already has PrinterStatusBanner; the missing visibility was on the waiter screen. Do not report the admin panel as absent.

Stage 2 evidence: `scratch/stage2_backend_tests.txt`, `scratch/stage2_frontend_tests.txt`, `scratch/stage2_portability_tests.txt`, `scratch/stage2_build.txt`, `scratch/stage2_osv_scan.json` (local-only). Six security reproductions failed on the old implementation. Dependencies were installed into `scratch/stage2_venv`; the live environment was not replaced. Existing waiter browser session continued working after the isolated test server switched to the new environment. The user confirmed the phone test URL opened after USB forwarding was re-established.

FastAPI upgrade compatibility: DB dependencies explicitly use function scope so transactions commit/rollback before response headers and slow clients do not retain SQLite writer ownership. See https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/ .

Stage 3 evidence: `scratch/stage3_backend_full.txt`, `scratch/stage3_backend_tests.txt`, `scratch/stage3_frontend_tests.txt`, `scratch/stage3_build.txt`. The original continuous 100ms event stream produced zero refreshes; the corrected scheduler refreshes during the stream while allowing only one in-flight load. Routing tests verify the local cashier and exclude a foreign restaurant connection. Socket lifecycle tests cover phone resume, stale/failed sockets, bounded retries, disposal, authentication denial and HTTP event fallback. Physical phone sleep/reconnect acceptance remains in stage 9.

Stage 4 evidence: `scratch/stage4_before_backend.txt` (8 reproductions failed), `scratch/stage4_additional_before.txt` (unpaid KPI and two foreign-staff disclosures reproduced), `scratch/stage4_backend_tests.txt`, `scratch/stage4_backend_verified.txt`, `scratch/stage4_frontend_tests.txt`, `scratch/stage4_build.txt`, `scratch/stage4_report_validation.png`. Frontend dates tested under UTC, Tashkent, Los Angeles and Kiritimati device zones, including midnight, 04:59/05:00, leap day and month/year rollover. UTC database storage and shift accounting remain unchanged. The first full run passed 361 tests before the additional three KPI/ownership regressions; the final full run passed all 364 tests on the completed changes.

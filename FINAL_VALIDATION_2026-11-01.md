# RestAron — final validation, 2026-11-01

Branch: `codex/audit-improvements-20261101` (base `2be6709`).

| Check | Result |
|---|---|
| Full backend suite | 287 passed; no failures |
| Final recovery/maintenance regressions | 12 passed after streaming inventory and legacy compatibility changes |
| Windows, update, supervision and portability suite | 48 passed |
| Frontend unit suite | 58 passed |
| Final frontend production compilation | Passed in an isolated temporary output directory |
| Windows first-install `--check` | Passed without installs or service changes |
| Live SQLite reconciliation | Integrity OK; no FK, account-total, duplicate-open-account or debt-link inconsistencies |
| Full recovery rehearsal | 25 tables and 162 files restored and verified in separate directories |

The final printer regression also covers case aliases for Windows printer names
and equivalent LAN port spellings. Recovery inventories now stream ordered rows
instead of retaining every row digest in Python memory. Previously created
bundles remain verifiable/restorable. Hourly backup checks do not rehash every
daily bundle; expired bundles are verified before retention removes them.

## Local ASGI workload

| Virtual waiters | Requests | Failures | Create p95 | Add-items p95 | Kitchen-send p95 |
|---:|---:|---:|---:|---:|---:|
| 1 | 100 | 0 | 83 ms | 47 ms | 51 ms |
| 10 | 277 | 0 | 567 ms | 532 ms | 461 ms |
| 30 | 480 | 0 | 1,535 ms | 1,724 ms | 1,187 ms |

857 requests completed without failures. These sequential runs used a growing
temporary SQLite database on the current computer; Windows checks also ran on
the same host. They bypass Wi-Fi and physical printing and are not an isolated
hardware-capacity benchmark. Checkout correctness/concurrency was exercised by
the backend suite; it is not included in this workload's latency table.

The 30-waiter add-items p95 remains about 1.72 seconds. No blanket speed-up or
hardware-independent availability guarantee is claimed. Structural improvements
include batched ownership checks, indexed archive ordering and coalesced
business refreshes instead of duplicated nine-request reloads.

## Transfer and remaining physical checks

The user selected backups inside RestAron. No external backup folder is set.
Current database/media/backup configuration uses project-local defaults. A real
temporary Python environment was rebuilt under a different folder containing
spaces; the old environment, database and settings were preserved. The first
installer now automates this recovery for an unusable copied environment.

On another Windows computer install Python 3.12 64-bit and Node.js, run
`1_BIRINCHI_ORNATISH.bat`, then run `2_SERVERNI_ORNATISH.bat` with administrator
rights. The second step registers automatic startup for the new path. Copying
the folder or downloading code from GitHub alone does not register that task or
transfer the private restaurant database. See RECOVERY_AND_ROLLOUT.md.

The live printer inventory remains unchanged: 48 pending, 1 printing, 3 uncertain
at final reconciliation (plus historical done/cancelled records). Paper delivery
must be checked by an operator before resolving these jobs or activating the new
strict FIFO queue. No real receipt was marked printed, deleted or reprinted.

The already-running backend and served frontend build were not restarted or
replaced. Activation and actual-printer acceptance remain operational steps;
the source changes and automated validation are available on the GitHub branch.

## Subsequent user confirmation

The user then confirmed the 52 outstanding jobs were tests with disconnected
printers. They were cancelled by exact snapshot identity, after a verified
backup, with 52 audit entries. Other tables remained unchanged. The new transfer
package includes the cancelled state so those test receipts cannot auto-print
on the destination PC. See BOSHQA_KOMPYUTERGA_KOCHIRISH.md for the updated
zero-delay boot, browser-at-logon and local-network installation workflow.

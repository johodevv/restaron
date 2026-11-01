# Performance verification

Target workload: 30 concurrent waiters. Supplementary stress levels: 10, 50 and 100. Test results are loopback measurements on this computer; they do not certify the destination computer or the restaurant Wi-Fi.

`tools/acceptance_load.py` starts its own isolated SQLite server with the real application lifespan, queue worker and maintenance task enabled. Only printer transport is simulated. Scheduled maintenance is enabled but its hourly cycle is not claimed to have run during a short benchmark. Each waiter has a distinct identity and authenticated WebSocket. The tool refuses existing state and paths outside project `scratch`; it never accepts a production database URL. Test records are verified against explicit expected portions, money, jobs, archives and foreign keys.

The actual server PID is reported by the isolated server and sampled with psutil. The Windows virtual-environment launcher is not used as a substitute for the server. Server CPU seconds are differences of process counters; RSS and thread counts are sampled every 100ms. Short peaks between samples can be missed. Profiler runs are diagnostic runs and must not be presented as normal benchmark timings.

| Measurement | Meaning |
|---|---|
| Client `ms` | Full HTTP request and response, including loopback transport, queuing and JSON transfer. |
| `elapsed_ms` | ASGI middleware entry to response headers, including dependency teardown; excludes later streamed body transfer. |
| `gate_ms` | Time acquiring this process's SQLite writer gate. |
| `connection_ms` | Pool connection acquisition, including queue wait, creation and any pre-ping; it is not labelled pure pool wait. |
| `sql_count`, `sql_ms` | Cursor executions and cursor time, including failed executions. SQL text and parameters are never retained. |
| `transaction_ms` | Engine begin to commit/rollback event; the commit event runs before the driver's final commit I/O. |
| `session_ms` | Complete DB dependency session lifetime, including commits and closing, after writer-gate acquisition. |
| `commit_ms` | Session commit attempt, including flush and actual driver commit; an unsuccessful attempt ends at rollback. |
| `tenant_lock_ms` | PostgreSQL advisory-lock call duration when applicable; SQLite uses the writer gate. |

These timings overlap. They must not be added together as independent components of request time. Detailed response headers are opt-in (`PERF_HEADERS=false` by default). Request IDs are generated locally. The in-memory diagnostic window holds at most 512 samples, grouped by route template, method and status, with no request URL, token, SQL or payload. Aggregate diagnostics require developer access.

The original audit had ten transport errors in one 100-user keep-alive screen burst (seven ReadError and three RemoteProtocolError). A later original run with keep-alive disabled had none. That comparison alone did not establish a cause. Updated keep-alive-on and keep-alive-off runs must be reported separately; lack of reproduction is not proof of the original root cause.

Measurements and comparison will be recorded after the isolated runs complete.

The first complete current-source run used one shared client pool, keep-alive, and ran every count three times. These are preliminary client-generator measurements, not isolated server latency: subsequent profiling identified generator overhead. Every response in this run had the expected HTTP status, without an automatic retry. Persisted totals: 570 paid orders, 2,280 portions, 34,485,000 cash/revenue, 2,280 completed simulated print jobs and 2,280 archives. Integrity check returned `ok`, with zero foreign-key violations. Evidence: local `scratch/acceptance_test_stage5_keepalive/results.json` and `requests.json`.

| Waiters | Create p95, seconds (range across 3 runs) | Send p95 | Checkout p95 | Screen-read p95 | Highest sampled server RSS |
|---|---:|---:|---:|---:|---:|
| 10 | 0.93–1.05 | 0.79–0.93 | 0.92–1.49 | 0.74–1.18 | 133.7 MiB |
| 30 | 3.06–3.59 | 1.50–2.31 | 3.00–3.38 | 4.79–5.15 | 137.8 MiB |
| 50 | 3.92–5.95 | 2.96–4.22 | 5.18–7.90 | 5.34–9.13 | 139.8 MiB |
| 100 | 16.71–18.45 | 10.16–13.91 | 8.83–13.47 | 18.49–24.91 | 158.4 MiB |

The 30-waiter <=2s p95 objective is not met. At 100 waiters some requests exceed the frontend's 15-second timeout even though this test client waits longer (120 seconds) and the operations eventually succeed. This workload is not certified as fast. RSS samples alone cannot establish absence of a memory leak.

At 30 waiters, creating an order executes 33 cursor operations and the writer gate is a material delay. Screen reads show a large gap between ASGI header timing and full client timing; it is not justified to attribute that entire difference to SQL. Connection/transport and profiling diagnostics remain necessary before changing the application.

The comparison run disabled keep-alive and repeated 30 and 100 waiters three times each. All expected responses succeeded, with no automatic retries; 390 paid orders, 1,560 portions, 23,595,000 cash/revenue, 1,560 completed simulated jobs and 1,560 archives matched. Integrity and foreign keys passed. Evidence: local `scratch/acceptance_test_stage5_no_keepalive/results.json` and `requests.json`. Application SHA256 manifests are retained beside both runs.

| Waiters, keep-alive off | Create p95 seconds | Send p95 | Checkout p95 | Screen-read p95 |
|---|---:|---:|---:|---:|
| 30 | 2.90–4.20 | 2.76–5.51 | 2.86–5.68 | 2.57–4.73 |
| 100 | 13.53–18.26 | 10.98–13.17 | 15.38–17.10 | 13.63–15.19 |

Neither connection mode meets the target consistently. Runs are sequential and host conditions vary, so the ranges do not establish a causal keep-alive speed improvement. The original transport errors were not reproduced in either current run; their historical cause remains unconfirmed.

Further diagnostics reproduced two RemoteProtocolError and one ReadError in a shared-pool run (`scratch/acceptance_test_stage5_corrected`), during the third ten-user screen burst. The generator stopped and preserved the failures without retrying. Traces show reused HTTP connections failed before receiving response headers; no server exception was logged. A later 20-round ten-user protocol-trace run passed 200 orders without reproducing the error. The specific closure cause is not established: a separate controlled idle/blocked-client experiment also did not reproduce it. A keep-alive timeout race must not be presented as proven.

The client profile (`scratch/stage5_client_profile.pstats`) recorded 2,996 failed optional `sniffio` imports originating in httpcore's async-library detector, consuming 10.68 cumulative seconds in that diagnostic run. `sniffio==1.3.1` was added to development requirements (PyPI version and OSV checked). Windows process probes were moved off the client event loop. New normal runs use one bounded six-connection HTTP pool per simulated device, rather than one monolithic pool for every phone, and a two-second client idle expiry below Uvicorn's five-second server idle timeout. The retained shared-pool mode allows the old scenario to be investigated. These changes improve the measurement design; they do not prove a fix to an unidentified server defect.

Client and server profiles are diagnostic artifacts, not normal benchmark values. Tracing follows the official [HTTPX trace extension](https://www.python-httpx.org/advanced/extensions/); only event names/times and synthetic loopback connection identifiers are recorded, never authentication headers.

Frontend transport regressions additionally reproduced two actual application issues: the request deadline ended at response headers, and body-read failures bypassed safe retries. `executeFetch` now receives the body within the same abort deadline. GET and idempotent payment retries preserve their safety rules and the original operation key; unprotected mutations still never retry automatically. All 78 frontend tests and the production build passed after the fix.

The first full per-device-pool diagnostic (`scratch/acceptance_test_stage5_devices`) completed 570 paid orders without HTTP errors. Its 30-second queue-drain deadline ended with 30 jobs not yet recorded as done; this was retained as a failed harness result. A separate read-only verification after graceful shutdown confirmed all 2,280 jobs done and all money/portions/archives exact (`post_shutdown_verification.json`). The tool now measures queue-drain duration and allows up to 180 seconds. This is not a claim that a real printer drains as fast as the simulated transport. A frontend build overlapped the end of the 50-user and beginning of the 100-user diagnostic, so those timings are excluded from clean performance comparisons.

Earlier diagnostics used generated compatibility-format bearer tokens without JTI claims; they exercised role/ownership checks but underrepresented a normal session's revocation lookup. The final benchmark tool obtains tokens through the real `/auth/login` endpoint, reuses each staff session, records login latency separately, and never persists tokens. Final clean acceptance measurements must use these real sessions and no simultaneous build or regression suite.

The final clean stage-5 baseline (`scratch/acceptance_test_stage5_final`) used actual login sessions, per-device pools, tracing without profiling, real application/worker lifespan and no simultaneous build or test suite. All 31 logins succeeded (30 waiters plus admin), login p95 2.75s. All workflow responses succeeded without retry. Persisted results: 90 paid orders, 360 portions, 5,445,000 cash/revenue, 360 completed simulated print jobs and 360 archives; integrity and FKs passed. Final queue drain: 10.40 seconds. Highest sampled server RSS: 151.9 MiB.

| Final target 30, run | Create p95 seconds | Add p95 | Send p95 | Checkout p95 | Screen reads p95 |
|---|---:|---:|---:|---:|---:|
| 1 | 4.00 | 2.48 | 3.09 | 3.38 | 2.78 |
| 2 | 3.49 | 2.33 | 2.75 | 3.91 | 3.01 |
| 3 | 4.29 | 2.63 | 3.04 | 4.55 | 3.33 |

Creating an order executes 34 cursor operations. Its writer-gate p95 ranges from 3.30 to 4.02 seconds, while commit p95 is 6.17–7.00 milliseconds. For read bursts, connection acquisition p95 is 1.80–2.39 seconds. These observations justify reducing repeated queries, writer work and simultaneous screen requests. Weakening durability or simply increasing worker count is not justified by these measurements. The <=2s objective remains unmet.

Verification: all 370 backend tests passed in the combined run; after one updater unit test was made independent of the host disk, all 53 root/Windows/portability tests passed. A real low-disk/no-service-stop regression was added; the production 2GiB disk guard is unchanged. The commit-timing refinement passed 18 focused backend tests. All 78 frontend tests and the build passed. Diagnostic sources were ZIP archived and SHA256 verified, but automatic approval review rejected removing their original directories (generic policy block without detailed reason); both archive and originals remain.

Instrumentation follows the documented SQLAlchemy [cursor-event timing approach](https://docs.sqlalchemy.org/en/20/faq/performance.html#query-profiling). The timing pool overrides the public `connect()` entry point, leaving queue implementation, capacity, timeout and transaction safety unchanged. SQLAlchemy [async event documentation](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-events-with-the-asyncio-extension) explains sync-engine event listeners in async applications.

# Measured performance work (in progress)

Each row is an isolated 30-user, three-repeat TCP run with real login, WS,
request transactions, printer worker and maintenance enabled. Physical printer
transport is simulated with a nominal asyncio sleep; measured transport times
are recorded rather than assumed to equal that nominal delay. No physical-paper
claim is made. Runs are sequential, with no simultaneous build or large tests.

Numbers below are p95 milliseconds for repeats 1 / 2 / 3. Queue is p95 monotonic
enqueue-commit to transport-start across all 360 jobs in that run.

| Candidate | Create | POS state | Checkout | Queue |
|---|---|---|---|---|
| Instrumented baseline | 2258 / 2053 / 1733 | 1836 / 2227 / 2165 | 3236 / 2506 / 3273 | 25780 |
| Bounded printer claim batches | 2364 / 2016 / 2096 | 2163 / 1793 / 2226 | 2472 / 3089 / 2142 | 19816 |
| Reuse transaction-local table proof; omit redundant SQLite savepoint | 1850 / 1326 / 1592 | 2161 / 2095 / 1910 | 2340 / 2050 / 2462 | 15592 |

Every run preserved exact totals, portions, jobs, receipt archives and FK/integrity
checks, with no unexpected HTTP, timeout or client callback errors. All 360 job
lifecycles were observed; no telemetry events were discarded. Resource evidence
includes actual server PID, CPU time, RSS/thread peaks, available host RAM and
free disk. Host free RAM varied, so one repeat is not treated as decisive proof.

The API requirement remains **every main phase in each 30-user repeat p95 <=2s**.
Current POS/checkout repeats still fail it; provisional queue p95 <=10s also fails.
Stage 6 is not complete. The accounting verdict in the raw runner does not imply
a speed pass; `tools/summarize_acceptance.py` calculates separate gates.

Claims are committed before transport, one physical printer remains FIFO across
aliases and uncertain heads, and completion still commits per ticket. Payment,
audit, debt, receipt, idempotency and print enqueue remain one business commit.
SQLite FULL/FK settings and all permission checks remain enabled.

Private raw evidence: `scratch/remediation_20261102/stage6_*_test/`, including
application hashes, request timing traces, lifecycle events and resource results.
The profiling run is diagnostic only and excluded from timing comparisons.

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

## Additional candidates and final selection

- Reusing a complete graph only within the original serialized SQLite transaction
  reduced repeated reads. Single-order GET now uses the existing full joined
  loader, replacing several select-in relationship round trips. Paid events carry
  their committed response snapshot, avoiding another ownership read per event.
- Pool sizes 2/0 and 30/0 were tested. 2/0 worsened latency; 30/0 improved POS reads
  in some runs but did not meet every API/queue gate. The shipped pool defaults
  remain 10/10; optional settings are bounded and the runner records their values.
- FIFO with the joined loader and 30/0 pool: create 1100/1515/1666, POS
  1910/1177/1048, checkout 2806/1300/1606, queue 16161. Two repeats passed API
  speed; the first checkout and the aggregate print queue still failed.
- Request/background weighted scheduling, serial PDF rendering, PDF warmup and
  grouped successful completion commits did not establish a repeatable benefit.
  Those experiments are removed from shipped code. Their raw evidence/source is
  retained privately. Grouped completions passed crash-before/after-commit tests,
  but correctness alone did not justify keeping extra scheduling complexity.
- The acceptance runner now also waits for background PDF tasks and requires one
  PDF per paid order. A speed result cannot hide missing background archives.
- The host was not idle: a direct two-second process sample showed three Chrome
  processes consuming 22.3%, 52.3% and 77.7% of one core, with about 798 MiB free
  RAM. Other samples varied. Disk free space also changed from about 5.4 GB to
  1.6 GB during work. No user processes/files were terminated or deleted.

These are local-host observations. They do not diagnose the older production
computer or justify migrating its database. Stage 6 remains open until the speed
requirements pass under controlled resources, and physical-paper performance is
still unverified.

## Rerun after the user's Chrome-closure reply

Source: `ce45a036a31113ae55feca1a967534cb4f940102`; no application changes between
the following runs. The user offered to close Chrome. Nine background chrome.exe
processes were still observed before both runs, so window closure was not treated
as proof of an idle host. No user processes were closed by the agent.

| Pool size/overflow | Create p95 ms (1/2/3) | POS p95 ms (1/2/3) | Checkout p95 ms (1/2/3) | Queue p95 ms |
|---|---|---|---|---|
| 10/10 (shipped defaults) | 2818 / 2724 / 2726 | 2659 / 2854 / 1674 | 4033 / 3494 / 2707 | 28038 |
| 30/0 (comparison only) | 3172 / 1764 / 1706 | 1515 / 1538 / 1541 | 2334 / 2064 / 2419 | 18906 |

Both runs passed accounting/transport checks: 90 paid orders, 360 completed mock
print jobs, 360 receipt archives, 90 PDFs, cash/revenue 5,445,000 on synthetic data,
zero HTTP/timeout/callback errors, no lost FK/integrity checks. Neither run passed
the every-phase/every-repeat 2-second API gate or provisional 10-second queue gate.

Host CPU baseline means were 50.6% and 48.9%; during-run means were 78.7% and
49.4%, with a 100% peak in both. These percentages cover all six logical CPUs.
A separate process sample also showed ChatGPT and screen-capture services using
CPU; it does not establish that any single process caused the latency. Resource
conditions differ, so the table is not a clean causal comparison of pool sizes.
The 30/0 variant is not selected and shipped defaults remain 10/10.

Private raw runs: `stage6_user_closed_chrome_test` and
`stage6_after_chrome_pool30_test`, plus their host-resource JSON and console logs
under `scratch/remediation_20261102/`. A repeat on an otherwise idle test host is
still required before choosing further tuning or a database migration. The older
domain host has not been modified. These mock printer timings do not prove paper
delivery performance.

# OS Scheduling Lab

An event-driven CPU scheduling simulator for comparing scheduling policies in operating-systems labs and reproducible experiments.

## Features

- FCFS, non-preemptive SJF and priority scheduling, SRTF, and round robin.
- Arrival times, idle CPU intervals, deterministic tie-breaking, and configurable quantum.
- Gantt-style timeline, per-process completion/turnaround/waiting/response, CPU utilization, throughput, and mean metrics.
- CSV workloads, JSON result export, and eight built-in unit tests.
- Pure Python; no external dependencies or credentials.

## Quick start

Requires Python 3.10+.

```sh
python scheduler.py
python scheduler.py --policy rr --quantum 3
python scheduler.py --self-test
```

## Custom workload

Create `workload.csv`:

```csv
name,arrival,burst,priority
P1,0,7,2
P2,2,4,1
P3,4,1,3
P4,5,4,2
```

```sh
python scheduler.py --csv workload.csv --policy all --json results.json
```

Priority is optional (default 0); smaller values mean higher priority. Arrival times and burst lengths use arbitrary integer time units.

## Design

The engine sorts arrivals once, maintains a ready queue and advances to the next completion, arrival (for SRTF), or quantum boundary. Non-preemptive policies dispatch a job until completion. For round robin, arrivals at a quantum boundary enter the queue before the expired job. Consecutive execution intervals of the same process are merged for readability.

| Metric | Definition |
|---|---|
| Turnaround | Finish − arrival |
| Waiting | Turnaround − burst |
| Response | First dispatch − arrival |
| Utilization | Total busy time / makespan |
| Throughput | Jobs completed / makespan |

## Scope and limitations

This is an educational single-CPU simulator, not a kernel scheduler. It assumes known CPU burst lengths, no I/O blocking, and zero context-switch cost. Results should be interpreted within that model. The implementation is AI-assisted; validate outputs before using them in research.

## Validation

The self-test suite checks known FCFS, SJF, SRTF, round-robin and priority behavior, idle intervals, invalid workload rejection, and timing invariants for every algorithm.

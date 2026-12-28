"""Deterministic CPU scheduling simulator for teaching and experiments.

Python 3.10+; no third-party dependencies. Run --help or --self-test.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import unittest
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Job:
    name: str
    arrival: int
    burst: int
    priority: int = 0


@dataclass(frozen=True)
class Slice:
    job: str
    start: int
    end: int


@dataclass(frozen=True)
class Metrics:
    job: str
    finish: int
    turnaround: int
    waiting: int
    response: int


POLICIES = ("fcfs", "sjf", "srtf", "priority", "rr")
DEMO = [Job("P1", 0, 7, 2), Job("P2", 2, 4, 1), Job("P3", 4, 1, 3),
        Job("P4", 5, 4, 2)]


def simulate(jobs: list[Job], policy: str, quantum: int = 2) -> dict:
    """Simulate one CPU with zero context-switch overhead.

    Smaller priority values indicate higher priority. Ties use arrival time
    then input order. RR enqueues arrivals at a quantum boundary before the
    expired job. Consecutive slices for a job are merged in the timeline.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy: {policy}")
    if not isinstance(quantum, int) or quantum < 1:
        raise ValueError("quantum must be a positive integer")
    if not jobs:
        raise ValueError("at least one job is required")
    if len({j.name for j in jobs}) != len(jobs):
        raise ValueError("job names must be unique")
    if any(not j.name or j.name == "IDLE" or
           not isinstance(j.arrival, int) or j.arrival < 0 or
           not isinstance(j.burst, int) or j.burst < 1 or
           not isinstance(j.priority, int) for j in jobs):
        raise ValueError("invalid job: use a nonempty name, arrival >= 0, burst >= 1")
    order = {j.name: i for i, j in enumerate(jobs)}
    pending = sorted(jobs, key=lambda j: (j.arrival, order[j.name]))
    remaining = {j.name: j.burst for j in jobs}
    ready = deque()
    first, finish = {}, {}
    timeline: list[Slice] = []
    cursor = now = 0

    def admit():
        nonlocal cursor
        while cursor < len(pending) and pending[cursor].arrival <= now:
            ready.append(pending[cursor])
            cursor += 1

    def record(name, start, end):
        if timeline and timeline[-1].job == name and timeline[-1].end == start:
            timeline[-1] = Slice(name, timeline[-1].start, end)
        else:
            timeline.append(Slice(name, start, end))

    while len(finish) < len(jobs):
        admit()
        if not ready:
            next_time = pending[cursor].arrival
            record("IDLE", now, next_time)
            now = next_time
            continue
        if policy in ("fcfs", "rr"):
            current = ready.popleft()
        else:
            def key(j):
                primary = (j.burst if policy == "sjf" else
                           remaining[j.name] if policy == "srtf" else j.priority)
                return primary, j.arrival, order[j.name]
            current = min(ready, key=key)
            ready.remove(current)
        first.setdefault(current.name, now)
        duration = remaining[current.name]
        if policy == "rr":
            duration = min(duration, quantum)
        elif policy == "srtf" and cursor < len(pending):
            duration = min(duration, pending[cursor].arrival - now)
        end = now + duration
        record(current.name, now, end)
        remaining[current.name] -= duration
        now = end
        admit()
        if remaining[current.name]:
            ready.append(current)
        else:
            finish[current.name] = now

    metrics = [Metrics(j.name, finish[j.name], finish[j.name] - j.arrival,
                       finish[j.name] - j.arrival - j.burst,
                       first[j.name] - j.arrival) for j in jobs]
    n = len(jobs)
    return {
        "policy": policy,
        "quantum": quantum if policy == "rr" else None,
        "timeline": [asdict(s) for s in timeline],
        "processes": [asdict(m) for m in metrics],
        "summary": {
            "makespan": now,
            "cpu_utilization": sum(j.burst for j in jobs) / now,
            "throughput": n / now,
            "mean_waiting": sum(m.waiting for m in metrics) / n,
            "mean_turnaround": sum(m.turnaround for m in metrics) / n,
            "mean_response": sum(m.response for m in metrics) / n,
        },
    }


def load_csv(path: Path) -> list[Job]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not {"name", "arrival", "burst"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV requires name,arrival,burst columns; priority is optional")
        return [Job(row["name"].strip(), int(row["arrival"]), int(row["burst"]),
                    int(row.get("priority") or 0)) for row in reader]


def report(result: dict) -> str:
    summary = result["summary"]
    timeline = " | ".join(f'{s["job"]}({s["start"]}-{s["end"]})'
                          for s in result["timeline"])
    lines = [f'== {result["policy"].upper()} ==', timeline,
             f'{"Job":<12} {"Finish":>7} {"TAT":>7} {"Wait":>7} {"Resp":>7}']
    for m in result["processes"]:
        lines.append(f'{m["job"]:<12} {m["finish"]:>7} {m["turnaround"]:>7} '
                     f'{m["waiting"]:>7} {m["response"]:>7}')
    lines += [f'Mean wait: {summary["mean_waiting"]:.2f} | '
              f'Mean turnaround: {summary["mean_turnaround"]:.2f} | '
              f'Mean response: {summary["mean_response"]:.2f}',
              f'CPU utilization: {summary["cpu_utilization"]:.1%} | '
              f'Throughput: {summary["throughput"]:.3f} jobs/unit']
    return "\n".join(lines)


class SchedulerTests(unittest.TestCase):
    def test_known_fcfs(self):
        r = simulate([Job("a", 0, 4), Job("b", 1, 2)], "fcfs")
        self.assertEqual([m["waiting"] for m in r["processes"]], [0, 3])

    def test_preemption(self):
        r = simulate([Job("a", 0, 8), Job("b", 2, 1)], "srtf")
        self.assertEqual(r["timeline"], [
            {"job": "a", "start": 0, "end": 2},
            {"job": "b", "start": 2, "end": 3},
            {"job": "a", "start": 3, "end": 9}])

    def test_rr_boundary(self):
        r = simulate([Job("a", 0, 4), Job("b", 2, 1)], "rr", 2)
        self.assertEqual([s["job"] for s in r["timeline"]], ["a", "b", "a"])

    def test_priority(self):
        r = simulate([Job("a", 0, 2, 9), Job("b", 0, 3, 1)], "priority")
        self.assertEqual(r["timeline"][0]["job"], "b")

    def test_idle(self):
        r = simulate([Job("a", 3, 2)], "fcfs")
        self.assertEqual(r["timeline"][0], {"job": "IDLE", "start": 0, "end": 3})
        self.assertAlmostEqual(r["summary"]["cpu_utilization"], .4)

    def test_conservation_and_metrics(self):
        for policy in POLICIES:
            with self.subTest(policy=policy):
                r = simulate(DEMO, policy)
                for j in DEMO:
                    allocated = sum(s["end"] - s["start"] for s in r["timeline"]
                                    if s["job"] == j.name)
                    self.assertEqual(allocated, j.burst)
                for m in r["processes"]:
                    self.assertGreaterEqual(m["waiting"], 0)
                    self.assertGreaterEqual(m["response"], 0)
                    self.assertLessEqual(m["response"], m["waiting"])
                for a, b in zip(r["timeline"], r["timeline"][1:]):
                    self.assertEqual(a["end"], b["start"])

    def test_invalid(self):
        for jobs in ([], [Job("x", -1, 2)], [Job("x", 0, 0)],
                     [Job("x", 0, 1), Job("x", 0, 1)]):
            with self.assertRaises(ValueError):
                simulate(jobs, "fcfs")

    def test_sjf(self):
        r = simulate([Job("a", 0, 5), Job("b", 0, 2)], "sjf")
        self.assertEqual(r["timeline"][0]["job"], "b")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="input CSV; built-in demo otherwise")
    parser.add_argument("--policy", choices=(*POLICIES, "all"), default="all")
    parser.add_argument("--quantum", type=int, default=2)
    parser.add_argument("--json", type=Path, help="write machine-readable results")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(SchedulerTests)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    try:
        jobs = load_csv(args.csv) if args.csv else DEMO
        policies = POLICIES if args.policy == "all" else (args.policy,)
        results = [simulate(jobs, policy, args.quantum) for policy in policies]
        print("\n\n".join(report(r) for r in results))
        if args.json:
            args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, TypeError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

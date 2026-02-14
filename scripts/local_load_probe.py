"""Lightweight local load probe for HTTP endpoints.

Usage:
    python scripts/local_load_probe.py --url http://localhost:8000/health --requests 300 --concurrency 25
"""

from __future__ import annotations

import argparse
import concurrent.futures
import statistics
import time
import urllib.error
import urllib.request


def _one_request(url: str, timeout: float) -> tuple[bool, float]:
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # nosec B310 - local test utility
            ok = 200 <= response.status < 400
    except (urllib.error.URLError, TimeoutError):
        ok = False
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return ok, elapsed_ms


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, int((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a quick local load probe against an HTTP endpoint.")
    parser.add_argument("--url", default="http://localhost:8000/health", help="Target URL")
    parser.add_argument("--requests", type=int, default=200, help="Total number of requests")
    parser.add_argument("--concurrency", type=int, default=20, help="Concurrent workers")
    parser.add_argument("--timeout", type=float, default=2.0, help="Per-request timeout (seconds)")
    args = parser.parse_args()

    total = max(1, args.requests)
    workers = max(1, args.concurrency)

    started = time.perf_counter()
    latencies: list[float] = []
    successes = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one_request, args.url, args.timeout) for _ in range(total)]
        for future in concurrent.futures.as_completed(futures):
            ok, latency_ms = future.result()
            latencies.append(latency_ms)
            if ok:
                successes += 1

    elapsed = time.perf_counter() - started
    failures = total - successes
    rps = total / elapsed if elapsed > 0 else 0.0

    print(f"Target: {args.url}")
    print(f"Requests: {total} | Concurrency: {workers}")
    print(f"Success: {successes} | Failures: {failures} | Success rate: {(successes / total) * 100:.2f}%")
    print(f"Throughput: {rps:.2f} req/s")
    print(
        "Latency (ms): "
        f"avg={statistics.mean(latencies):.2f}, "
        f"p50={_percentile(latencies, 50):.2f}, "
        f"p95={_percentile(latencies, 95):.2f}, "
        f"max={max(latencies):.2f}"
    )

    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

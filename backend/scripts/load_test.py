"""Read-only load, ramp and soak test for the VentureX API.

Examples:
    VX_ADMIN_USERNAME=admin VX_ADMIN_PASSWORD=... \
        python scripts/load_test.py --base-url http://localhost:5173 \
        --users 8 --requests 40

    # Time-based soak (each virtual user loops until --duration seconds pass)
    python scripts/load_test.py --users 10 --duration 180

    # Add heavier analytics and ML endpoints for saturation testing
    python scripts/load_test.py --users 40 --duration 30 --heavy

Each virtual user sends API requests from the shared endpoint list. The script
reports latency percentiles per run and per endpoint, request throughput and
error counts. It is read-only. On the default 600 requests/minute rate limit,
keep the total below 600 requests unless the stack under test raises the limit
(disposable performance stacks do).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import threading
import time
from typing import Any, Dict, List

import httpx

ENDPOINTS = [
    "/api/overview/kpis",
    "/api/overview/revenue-trend",
    "/api/overview/city-performance",
    "/api/revenue/summary",
    "/api/revenue/monthly",
    "/api/customers/summary",
    "/api/customers/segments",
    "/api/customers/top?limit=10",
    "/api/products/summary",
    "/api/products/top?limit=20",
    "/api/finance/summary",
    "/api/finance/insights",
]

HEAVY_ENDPOINTS = [
    "/api/business-intelligence/insights",
    "/api/business-intelligence/clv",
    "/api/business-intelligence/comparisons",
    "/api/decision-intelligence/opportunities",
    "/api/enterprise/command-center",
    "/api/enterprise/decisions",
    "/api/marketing/customer-segments",
    "/api/ml/sales-forecast",
    "/api/ml/churn",
    "/api/ml/demand",
]


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((pct / 100) * (len(ordered) - 1)))))
    return round(ordered[index], 2)


def summarize(latencies: List[float]) -> Dict[str, Any]:
    if not latencies:
        return {"min": None, "mean": None, "median": None, "p50": None, "p95": None, "p99": None, "max": None}
    return {
        "min": round(min(latencies), 2),
        "mean": round(statistics.mean(latencies), 2),
        "median": round(statistics.median(latencies), 2),
        "p50": percentile(latencies, 50),
        "p95": percentile(latencies, 95),
        "p99": percentile(latencies, 99),
        "max": round(max(latencies), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:5173")
    parser.add_argument("--username", default=os.environ.get("VX_ADMIN_USERNAME", "admin"))
    parser.add_argument("--password", default=os.environ.get("VX_ADMIN_PASSWORD", ""))
    parser.add_argument("--users", type=int, default=6, help="Concurrent virtual users.")
    parser.add_argument("--requests", type=int, default=30, help="Requests per virtual user (fixed-count mode).")
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="When > 0, each user loops for this many seconds instead of --requests.",
    )
    parser.add_argument("--heavy", action="store_true", help="Add analytics and ML endpoints for saturation runs.")
    parser.add_argument("--label", default="", help="Optional label echoed in the JSON output.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Per-request HTTP timeout in seconds.")
    args = parser.parse_args()
    if not args.password:
        raise SystemExit("Set VX_ADMIN_PASSWORD or pass --password.")
    if args.users < 1:
        raise SystemExit("--users must be at least 1.")
    base = args.base_url.rstrip("/")
    endpoints = ENDPOINTS + (HEAVY_ENDPOINTS if args.heavy else [])

    # One login keeps the auth rate limit (20 per 15 minutes) untouched.
    with httpx.Client(base_url=base, timeout=30.0) as login_client:
        response = login_client.post(
            "/api/auth/login", json={"username": args.username, "password": args.password}
        )
        if response.status_code != 200:
            raise SystemExit(f"Login failed: {response.status_code} {response.text[:200]}")
        cookie_header = "; ".join(
            f"{cookie.name}={cookie.value}" for cookie in login_client.cookies.jar
        )

    latencies: List[float] = []
    errors: List[Dict[str, Any]] = []
    per_endpoint: Dict[str, List[float]] = {}
    endpoint_errors: Dict[str, int] = {}
    lock = threading.Lock()
    start_barrier = threading.Barrier(args.users)
    overall_start = time.perf_counter()
    deadline = overall_start + args.duration if args.duration > 0 else None

    def worker(index: int) -> None:
        local_latencies: List[float] = []
        local_errors: List[Dict[str, Any]] = []
        local_per_endpoint: Dict[str, List[float]] = {}
        local_endpoint_errors: Dict[str, int] = {}
        with httpx.Client(
            base_url=base, timeout=args.timeout, headers={"Cookie": cookie_header}
        ) as client:
            start_barrier.wait()
            count = 0
            while deadline is None or time.perf_counter() < deadline:
                if deadline is None and count >= args.requests:
                    break
                path = endpoints[(index * max(args.requests, 1) + count) % len(endpoints)]
                started = time.perf_counter()
                try:
                    result = client.get(path)
                    elapsed = (time.perf_counter() - started) * 1000
                    local_latencies.append(elapsed)
                    local_per_endpoint.setdefault(path, []).append(elapsed)
                    if result.status_code != 200:
                        local_errors.append({"path": path, "status": result.status_code})
                        local_endpoint_errors[path] = local_endpoint_errors.get(path, 0) + 1
                except Exception as exc:
                    elapsed = (time.perf_counter() - started) * 1000
                    local_latencies.append(elapsed)
                    local_per_endpoint.setdefault(path, []).append(elapsed)
                    local_errors.append({"path": path, "error": exc.__class__.__name__})
                    local_endpoint_errors[path] = local_endpoint_errors.get(path, 0) + 1
                count += 1
        with lock:
            latencies.extend(local_latencies)
            errors.extend(local_errors)
            for path, values in local_per_endpoint.items():
                per_endpoint.setdefault(path, []).extend(values)
            for path, count_value in local_endpoint_errors.items():
                endpoint_errors[path] = endpoint_errors.get(path, 0) + count_value

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(args.users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    duration = time.perf_counter() - overall_start
    total = len(latencies) + len(errors)

    report = {
        "label": args.label or None,
        "base_url": base,
        "mode": "soak" if args.duration > 0 else "fixed",
        "users": args.users,
        "requests_per_user": None if args.duration > 0 else args.requests,
        "duration_requested_seconds": args.duration or None,
        "total_requests": total,
        "duration_seconds": round(duration, 2),
        "requests_per_second": round(total / duration, 2) if duration > 0 else None,
        "error_count": len(errors),
        "error_rate_percent": round((len(errors) / total) * 100, 2) if total else 0.0,
        "errors_sample": errors[:5],
        "latency_ms": summarize(latencies),
        "endpoints": {
            path: {
                "requests": len(values),
                "errors": endpoint_errors.get(path, 0),
                "mean_ms": round(statistics.mean(values), 2) if values else None,
                "p95_ms": percentile(values, 95),
                "max_ms": round(max(values), 2) if values else None,
            }
            for path, values in sorted(per_endpoint.items())
        },
    }
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

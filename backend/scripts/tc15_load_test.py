"""TC-15: prompt analysis response time under normal load.

Testing Task 98. Starts a real API server (uvicorn) with the real model on a
throwaway database, then measures POST /api/analyze-prompt over HTTP:

  1. one warm-up request, excluded -- the first call of a process loads the
     268 MB checkpoint (~2.4 s), which is start-up cost, not response time
  2. sequential: N requests, one after another
  3. normal load: U simulated users sending R requests each, concurrently

Targets (SRS 4.1): core detection < 200 ms; end-to-end < 1 s.

Run from backend/:
    .venv\\Scripts\\python.exe scripts\\tc15_load_test.py --model ..\\ml\\models\\run01_ck28371

Prints a summary and writes it as JSON (--out) for docs/TEST_RESULTS.md.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "tc05_tc07_prompts.json"
PASSWORD = "a-strong-password"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(p / 100 * (len(ordered) - 1))))
    return ordered[index]


def summarise(times_ms: list[float]) -> dict:
    return {
        "requests": len(times_ms),
        "median_ms": round(statistics.median(times_ms), 1),
        "p95_ms": round(percentile(times_ms, 95), 1),
        "max_ms": round(max(times_ms), 1),
        "mean_ms": round(statistics.fmean(times_ms), 1),
    }


def start_server(model: Path, db_path: Path, port: int) -> subprocess.Popen:
    env = {
        **os.environ,
        "PROMPTSHIELD_SKIP_DOTENV": "1",
        "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
        "PROMPTSHIELD_MODEL_PATH": str(model),
        "JWT_SECRET_KEY": "tc15-load-test-secret-not-for-production",
    }
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND, env=env, check=True, capture_output=True,
    )
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def wait_until_up(base: str, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{base}/health", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("server did not start")


def sign_in(base: str, email: str) -> dict:
    httpx.post(f"{base}/api/register", json={"name": "Load Test", "email": email, "password": PASSWORD}, timeout=30)
    token = httpx.post(f"{base}/api/login", json={"email": email, "password": PASSWORD}, timeout=30).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def timed_analyse(client: httpx.Client, base: str, headers: dict, prompt: str) -> float:
    started = time.perf_counter()
    response = client.post(f"{base}/api/analyze-prompt", json={"prompt": prompt}, headers=headers, timeout=30)
    elapsed = (time.perf_counter() - started) * 1000
    response.raise_for_status()
    return elapsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--sequential", type=int, default=50)
    parser.add_argument("--users", type=int, default=5)
    parser.add_argument("--per-user", type=int, default=10)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if not (args.model / "config.json").is_file():
        print(f"no model checkpoint at {args.model}")
        return 2

    prompts = [case["text"] for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]]
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    tmp = Path(tempfile.mkdtemp())
    db_path = tmp / "tc15.db"
    server = start_server(args.model.resolve(), db_path, port)
    try:
        wait_until_up(base)
        headers = sign_in(base, "load0@example.com")

        with httpx.Client() as client:
            warmup_ms = timed_analyse(client, base, headers, prompts[0])
            sequential = [
                timed_analyse(client, base, headers, prompts[i % len(prompts)]) for i in range(args.sequential)
            ]

        user_headers = [sign_in(base, f"load{u + 1}@example.com") for u in range(args.users)]

        def one_user(u: int) -> list[float]:
            with httpx.Client() as client:
                return [
                    timed_analyse(client, base, user_headers[u], prompts[(u + i) % len(prompts)])
                    for i in range(args.per_user)
                ]

        wall_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.users) as pool:
            concurrent = [t for times in pool.map(one_user, range(args.users)) for t in times]
        wall_s = time.perf_counter() - wall_start
    finally:
        server.terminate()
        server.wait(timeout=10)

    # Model-only time, as the server measured it (warm calls only).
    with sqlite3.connect(db_path) as db:
        model_ms = [row[0] for row in db.execute("SELECT latency_ms FROM analysis_results WHERE latency_ms IS NOT NULL")]

    result = {
        "warmup_ms_excluded": round(warmup_ms, 1),
        "sequential_end_to_end": summarise(sequential),
        "normal_load_end_to_end": {
            **summarise(concurrent),
            "users": args.users,
            "requests_per_user": args.per_user,
            "throughput_rps": round(len(concurrent) / wall_s, 1),
        },
        "model_time": summarise(model_ms),
        "targets": {"core_detection_ms": 200, "end_to_end_ms": 1000},
    }
    result["pass"] = (
        result["model_time"]["p95_ms"] < 200
        and result["sequential_end_to_end"]["p95_ms"] < 1000
        and result["normal_load_end_to_end"]["p95_ms"] < 1000
    )

    print(json.dumps(result, indent=2))
    if args.out:
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

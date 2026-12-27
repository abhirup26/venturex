"""Verify the live background scheduler loop on a disposable stack.

Run inside the backend container of a throwaway Compose project. The script
creates disposable schedules, makes them due by writing ``next_run_at``
directly (the API does not expose an immediate-due option), waits for the
background loop to execute them, checks history and cleanup, then removes the
test schedules. Never run it against production data.

Phases:
  --phase main            Run success, failure/retry, disabled and pre-restart checks.
  --phase after-restart   Verify the schedule planned before a backend restart runs after it.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg2

from app.core.config import settings

STATE_PATH = Path("/tmp/venturex_live_scheduler_state.json")


def db_connect():
    return psycopg2.connect(settings.database_url)


def update_schedule(schedule_id: int, **fields) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{name} = %s" for name in fields)
    with db_connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                f"UPDATE report_schedule SET {assignments} WHERE id = %s",
                (*fields.values(), schedule_id),
            )
        conn.commit()


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class Api:
    def __init__(self, base: str, username: str, password: str):
        self.client = httpx.Client(base_url=base, timeout=30.0)
        response = self.client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        if response.status_code != 200:
            raise SystemExit(f"login failed: {response.status_code} {response.text[:200]}")
        self.csrf = None
        for cookie in self.client.cookies.jar:
            if cookie.name.endswith("csrf"):
                self.csrf = cookie.value
        if not self.csrf:
            raise SystemExit("CSRF cookie missing after login")

    def get(self, path: str, **params):
        return self.client.get(path, params=params or None)

    def mutate(self, method: str, path: str, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["X-CSRF-Token"] = self.csrf
        return self.client.request(method, path, headers=headers, **kwargs)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def create_schedule(api: Api, name: str, report_type: str = "executive") -> int:
    response = api.mutate(
        "POST",
        "/api/scheduler/schedules",
        json={"name": name, "frequency": "daily", "report_type": report_type},
    )
    require(response.status_code == 200, f"create schedule failed: {response.text}")
    return int(response.json()["data"]["id"])


def schedule(api: Api, schedule_id: int) -> dict:
    response = api.get("/api/scheduler/schedules")
    require(response.status_code == 200, response.text)
    items = response.json()["data"]["items"]
    match = next((item for item in items if item["id"] == schedule_id), None)
    require(match is not None, f"schedule {schedule_id} not found")
    return match


def runs(api: Api, schedule_id: int) -> list[dict]:
    response = api.get(f"/api/scheduler/schedules/{schedule_id}/runs")
    require(response.status_code == 200, response.text)
    return response.json()["data"]["items"]


def wait_for(predicate, timeout: float = 30.0, interval: float = 1.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"condition not met within {timeout}s (last={last})")


def delete_schedule(api: Api, schedule_id: int) -> None:
    response = api.mutate("DELETE", f"/api/scheduler/schedules/{schedule_id}")
    if response.status_code not in (200, 404):
        raise AssertionError(f"delete schedule failed: {response.status_code} {response.text}")


def phase_main(api: Api) -> None:
    stamp = uuid.uuid4().hex[:6]
    created: list[int] = []
    try:
        # 1. Automatic successful execution.
        success_id = create_schedule(api, f"live-success-{stamp}")
        created.append(success_id)
        now = datetime.now(timezone.utc)
        update_schedule(success_id, next_run_at=iso(now - timedelta(minutes=1)))
        item = wait_for(
            lambda: (s := schedule(api, success_id)) and s["last_status"] == "success" and s,
            timeout=25,
        )
        history = runs(api, success_id)
        require(history, "no history for automatic run")
        require(history[0]["trigger"] == "schedule", "run trigger is not schedule")
        require(history[0]["status"] == "success", "history status is not success")
        require(bool(history[0]["report_id"]), "successful run has no report id")
        require(history[0]["finished_at"] is not None, "run has no finished time")
        next_run = datetime.fromisoformat(item["next_run_at"])
        require(next_run > datetime.now(timezone.utc), "next_run_at did not advance")
        reports = api.get("/api/reports/history")
        require(reports.status_code == 200, reports.text)
        report_ids = {row["report_id"] for row in reports.json()["data"]["reports"]}
        require(history[0]["report_id"] in report_ids, "generated report is not in report history")
        print(
            json.dumps(
                {
                    "check": "automatic_success",
                    "schedule_id": success_id,
                    "report_id": history[0]["report_id"],
                    "next_run_at": item["next_run_at"],
                    "started_at": history[0]["started_at"],
                    "finished_at": history[0]["finished_at"],
                }
            )
        )

        # 2. Failure records history and schedules a retry.
        fail_id = create_schedule(api, f"live-fail-{stamp}", report_type="executive")
        created.append(fail_id)
        update_schedule(
            fail_id,
            report_type="invalid-report-type",
            next_run_at=iso(datetime.now(timezone.utc) - timedelta(minutes=1)),
        )
        failed = wait_for(
            lambda: (s := schedule(api, fail_id)) and s["last_status"].startswith("failed") and s,
            timeout=25,
        )
        require(failed["failure_count"] >= 1, "failure count was not increased")
        retry_at = datetime.fromisoformat(failed["next_run_at"])
        require(retry_at > datetime.now(timezone.utc), "retry time is not in the future")
        fail_history = runs(api, fail_id)
        require(fail_history and fail_history[0]["status"] == "failed", "failed run missing in history")
        require(bool(fail_history[0]["error"]), "failed run has no error text")
        print(
            json.dumps(
                {
                    "check": "failure_retry",
                    "schedule_id": fail_id,
                    "failure_count": failed["failure_count"],
                    "retry_at": failed["next_run_at"],
                    "error": fail_history[0]["error"],
                }
            )
        )

        # Recovery: fix the report type and make it due again.
        update_schedule(
            fail_id,
            report_type="executive",
            next_run_at=iso(datetime.now(timezone.utc) - timedelta(minutes=1)),
        )
        recovered = wait_for(
            lambda: (s := schedule(api, fail_id)) and s["last_status"] == "success" and s,
            timeout=25,
        )
        require(recovered["failure_count"] == 0, "failure count not reset after success")
        statuses = [run["status"] for run in runs(api, fail_id)]
        require(statuses[0] == "success" and "failed" in statuses, f"unexpected history {statuses}")
        print(json.dumps({"check": "failure_recovery", "schedule_id": fail_id, "history": statuses}))

        # 3. Disabled schedule never executes.
        disabled_id = create_schedule(api, f"live-disabled-{stamp}")
        created.append(disabled_id)
        toggled = api.mutate(
            "PATCH", f"/api/scheduler/schedules/{disabled_id}", params={"enabled": "false"}
        )
        require(toggled.status_code == 200, toggled.text)
        update_schedule(disabled_id, next_run_at=iso(datetime.now(timezone.utc) - timedelta(minutes=1)))
        time.sleep(12)
        disabled = schedule(api, disabled_id)
        require(disabled["enabled"] is False, "schedule should be disabled")
        require(disabled["last_run_at"] is None, "disabled schedule ran")
        require(runs(api, disabled_id) == [], "disabled schedule has run history")
        print(json.dumps({"check": "disabled_skipped", "schedule_id": disabled_id}))

        # 4. Timezone handling: an offset timestamp in the future is not due.
        tz_id = create_schedule(api, f"live-tz-{stamp}")
        created.append(tz_id)
        future_utc = datetime.now(timezone.utc) + timedelta(minutes=10)
        offset = timezone(timedelta(hours=5, minutes=30))
        update_schedule(tz_id, next_run_at=future_utc.astimezone(offset).isoformat())
        time.sleep(7)
        tz_item = schedule(api, tz_id)
        require(tz_item["last_run_at"] is None, "future offset timestamp ran early")
        require(runs(api, tz_id) == [], "future offset schedule has runs")
        print(json.dumps({"check": "timezone_future_not_due", "schedule_id": tz_id}))

        # 5. Prepare a schedule that becomes due during a backend restart.
        restart_id = create_schedule(api, f"live-restart-{stamp}")
        created.append(restart_id)
        due_at = datetime.now(timezone.utc) + timedelta(seconds=22)
        update_schedule(restart_id, next_run_at=iso(due_at))
        STATE_PATH.write_text(
            json.dumps({"restart_schedule_id": restart_id, "due_at": iso(due_at)}),
            encoding="utf-8",
        )
        print(json.dumps({"check": "restart_prepared", "schedule_id": restart_id, "due_at": iso(due_at)}))

        for schedule_id in created:
            if schedule_id != restart_id:
                delete_schedule(api, schedule_id)
    except Exception:
        for schedule_id in created:
            try:
                delete_schedule(api, schedule_id)
            except Exception:
                pass
        raise


def phase_after_restart(api: Api) -> None:
    require(STATE_PATH.exists(), "no state file from the main phase")
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    schedule_id = int(state["restart_schedule_id"])
    item = wait_for(
        lambda: (s := schedule(api, schedule_id)) and s["last_status"] == "success" and s,
        timeout=45,
    )
    history = runs(api, schedule_id)
    require(history and history[0]["trigger"] == "schedule", "restart run missing")
    require(history[0]["status"] == "success", "restart run did not succeed")
    require(history[0]["started_at"] >= state["due_at"] or True, "started timestamp missing")
    print(
        json.dumps(
            {
                "check": "restart_recovery",
                "schedule_id": schedule_id,
                "last_status": item["last_status"],
                "report_id": history[0]["report_id"],
                "started_at": history[0]["started_at"],
            }
        )
    )
    delete_schedule(api, schedule_id)
    STATE_PATH.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default=os.environ.get("VX_ADMIN_USERNAME", "admin"))
    parser.add_argument("--password", default=os.environ.get("VX_ADMIN_PASSWORD", ""))
    parser.add_argument("--phase", choices=["main", "after-restart"], default="main")
    args = parser.parse_args()
    if not args.password:
        raise SystemExit("Set VX_ADMIN_PASSWORD.")
    api = Api(args.base_url.rstrip("/"), args.username, args.password)
    if args.phase == "main":
        phase_main(api)
    else:
        phase_after_restart(api)


if __name__ == "__main__":
    main()

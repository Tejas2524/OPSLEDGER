"""Run all 15 eval cases with one command: python evals/run_evals.py

Each case gets its own temporary SQLite database with fresh seed data.
Results are printed and saved to evals/results/latest.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from evals.cases import CASES  # noqa: E402

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "latest.json"


class CaseContext:
    """One isolated app instance for one eval case."""

    def __init__(self, keep_llm: bool) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="opsledger-eval-"))
        self._old_db = os.environ.get("DATABASE_PATH")
        self._old_keys = {k: os.environ.get(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY")}
        os.environ["DATABASE_PATH"] = str(self.tmpdir / "eval.db")
        if not keep_llm:
            for key in ("GEMINI_API_KEY", "GROQ_API_KEY"):
                os.environ.pop(key, None)
        self._cm = TestClient(app)
        self.client = self._cm.__enter__()

    def chat(self, message: str, session_id: str | None = None) -> dict:
        payload = {"message": message}
        if session_id:
            payload["session_id"] = session_id
        response = self.client.post("/api/chat", json=payload)
        assert response.status_code == 200, f"chat HTTP {response.status_code}: {response.text[:200]}"
        return response.json()

    def confirm(self, proposal_id: str):
        return self.client.post(f"/api/proposals/{proposal_id}/confirm")

    def decline(self, proposal_id: str):
        return self.client.post(f"/api/proposals/{proposal_id}/decline")

    def set_chaos(self, enabled: bool) -> None:
        response = self.client.post("/api/chaos", json={"enabled": enabled})
        assert response.status_code == 200

    def state(self) -> dict:
        return self.client.get("/api/state").json()

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with db.connection() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    @contextmanager
    def db_conn(self):
        conn = db.connect()
        try:
            yield conn
        finally:
            conn.close()

    def close(self) -> None:
        self._cm.__exit__(None, None, None)
        if self._old_db is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = self._old_db
        for key, value in self._old_keys.items():
            if value is not None:
                os.environ[key] = value
        shutil.rmtree(self.tmpdir, ignore_errors=True)


def run_case(case: dict, keep_llm: bool) -> dict:
    ctx = CaseContext(keep_llm)
    try:
        actual = case["fn"](ctx)
        return {"id": case["id"], "group": case["group"], "title": case["title"], "passed": True, "actual": actual, "error": ""}
    except Exception as exc:  # noqa: BLE001
        tb = traceback.format_exc(limit=2)
        return {
            "id": case["id"], "group": case["group"], "title": case["title"], "passed": False,
            "actual": "", "error": f"{type(exc).__name__}: {exc}",
        }
    finally:
        ctx.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the OpsLedger eval suite.")
    parser.add_argument("--live-llm", action="store_true", help="Use configured LLM keys instead of the deterministic planner.")
    parser.add_argument("--only", default="", help="Run only cases whose ID starts with this prefix.")
    args = parser.parse_args()

    config.RETRY_BACKOFF_SECONDS = 0.0
    cases = [c for c in CASES if not args.only or c["id"].startswith(args.only)]
    results = []
    for case in cases:
        result = run_case(case, args.live_llm)
        results.append(result)
        mark = "PASS" if result["passed"] else "FAIL"
        print(f"[{mark}] {result['id']}  {result['title']}")
        if result["passed"]:
            print(f"       actual: {result['actual']}")
        else:
            print(f"       error:  {result['error']}")

    groups: dict[str, dict] = {}
    for result in results:
        g = groups.setdefault(result["group"], {"passed": 0, "total": 0})
        g["total"] += 1
        if result["passed"]:
            g["passed"] += 1
    passed = sum(1 for r in results if r["passed"])
    print("\nGroup pass rates")
    for name, g in groups.items():
        rate = round(100 * g["passed"] / g["total"])
        print(f"  {g['passed']}/{g['total']}  {rate:3d}%  {name}")
    print(f"\nOverall: {passed}/{len(results)} passed")

    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "planner": "live-llm" if args.live_llm else "deterministic",
        "total": len(results),
        "passed": passed,
        "groups": {
            name: {"passed": g["passed"], "total": g["total"], "rate_pct": round(100 * g["passed"] / g["total"])}
            for name, g in groups.items()
        },
        "cases": results,
    }
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved {RESULTS_PATH.relative_to(ROOT)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

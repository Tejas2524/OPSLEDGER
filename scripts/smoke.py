"""Post-deploy smoke check against a running OpsLedger URL.

Checks, in order:
  1. GET  /api/health returns ok
  2. GET  /api/state shows the demo data
  3. POST /api/chat proposes one refund for an eligible demo order
  4. POST /api/proposals/{id}/confirm records it exactly once
  5. A second confirm of the same proposal is refused (HTTP 409)
  6. GET  /api/state shows one new refund row

This writes one refund to the target database. Use it on a demo or freshly
reset deployment.

Usage:
  python scripts/smoke.py https://your-app.onrender.com
  python scripts/smoke.py --url https://your-app.onrender.com --wait 90
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import httpx

# Orders that are eligible for a change-of-mind refund in the seed data,
# in the order we try them. If one is already refunded, the next is used.
CANDIDATES = ["ORD-1019", "ORD-1006", "ORD-1004", "ORD-1009", "ORD-1017", "ORD-1015"]


def line(status: str, text: str) -> None:
    print(f"[{status}] {text}", flush=True)


def wait_for_health(client: httpx.Client, base: str, wait_seconds: float) -> dict:
    """Poll /api/health until it is ok. The free host sleeps when idle."""
    deadline = time.monotonic() + wait_seconds
    last = "no response"
    while True:
        try:
            response = client.get(base + "/api/health")
            if response.status_code == 200 and response.json().get("ok") is True:
                return response.json()
            last = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            last = type(exc).__name__
        if time.monotonic() >= deadline:
            raise RuntimeError(f"health check did not pass: {last}")
        time.sleep(3)


def run(base: str, wait_seconds: float, timeout: float) -> int:
    base = base.rstrip("/")
    with httpx.Client(timeout=timeout) as client:
        try:
            health = wait_for_health(client, base, wait_seconds)
        except RuntimeError as exc:
            line("FAIL", f"health: {exc}")
            return 1
        line("OK", f"health: ok, llm_configured={health.get('llm_configured')}")

        state = client.get(base + "/api/state").json()
        before_ids = {r["refund_id"] for r in state.get("refunds", [])}
        if not state.get("orders"):
            line("FAIL", "state: no orders returned (demo data missing)")
            return 1
        line("OK", f"state: {len(state['orders'])} orders, {len(before_ids)} refunds before")

        proposal = None
        order_id = ""
        for candidate in CANDIDATES:
            response = client.post(
                base + "/api/chat",
                json={"message": f"Refund {candidate} because I changed my mind."},
            )
            if response.status_code != 200:
                line("FAIL", f"chat: HTTP {response.status_code} for {candidate}: {response.text[:160]}")
                return 1
            data = response.json()
            if not data.get("session_id") or not data.get("reply"):
                line("FAIL", "chat: response is missing session_id or reply")
                return 1
            if data.get("proposal"):
                proposal = data["proposal"]
                order_id = candidate
                break
            line("SKIP", f"{candidate} was not eligible: {data['reply'][:90]}")
        if proposal is None:
            line("FAIL", "chat: no eligible demo order found. Click Reset demo data, then run again.")
            return 1
        amount = int(proposal["amount_paise"])
        if amount <= 0:
            line("FAIL", f"chat: proposal amount is not positive ({amount})")
            return 1
        line("OK", f"chat: proposal {proposal['proposal_id']} for {order_id}, amount={amount} paise")

        confirm = client.post(f"{base}/api/proposals/{proposal['proposal_id']}/confirm")
        if confirm.status_code != 200:
            line("FAIL", f"confirm: HTTP {confirm.status_code}: {confirm.text[:160]}")
            return 1
        result = confirm.json()
        refund = result.get("refund") or {}
        if result.get("status") != "refunded" or int(refund.get("amount_paise", 0)) != amount:
            line("FAIL", f"confirm: unexpected result {result.get('status')} amount={refund.get('amount_paise')}")
            return 1
        refund_id = refund.get("refund_id")
        line("OK", f"confirm: refund {refund_id} recorded, attempts={result.get('attempts')}, recovered={result.get('recovered')}")

        again = client.post(f"{base}/api/proposals/{proposal['proposal_id']}/confirm")
        if again.status_code != 409:
            line("FAIL", f"double confirm: expected HTTP 409, got {again.status_code}")
            return 1
        line("OK", "double confirm: refused with HTTP 409")

        state = client.get(base + "/api/state").json()
        after_ids = {r["refund_id"] for r in state.get("refunds", [])}
        if after_ids - before_ids != {refund_id}:
            line("FAIL", f"state: expected exactly one new refund {refund_id}, got {sorted(after_ids - before_ids)}")
            return 1
        line("OK", f"state: refunds now {len(after_ids)} (one new row)")

    line("PASS", f"smoke check passed against {base}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Post-deploy smoke check for OpsLedger.")
    parser.add_argument("url", nargs="?", default=os.environ.get("OPSLEDGER_URL", ""), help="Base URL, for example https://opsledger.onrender.com")
    parser.add_argument("--url", dest="url_flag", default="", help="Base URL (same as the positional argument)")
    parser.add_argument("--wait", type=float, default=60.0, help="Seconds to wait for /api/health (cold start), default 60")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-request timeout in seconds, default 60")
    args = parser.parse_args()
    base = args.url_flag or args.url
    if not base:
        parser.print_usage()
        print("error: give a base URL, or set OPSLEDGER_URL")
        return 2
    return run(base, args.wait, args.timeout)


if __name__ == "__main__":
    sys.exit(main())

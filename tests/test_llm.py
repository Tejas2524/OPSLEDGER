"""LLM client and LLM tool-loop tests against a local stand-in API.

The stand-in speaks the OpenAI-compatible chat format and enforces the tool
message protocol (tool messages need a matching tool_call_id). It does not
prove the live Gemini or Groq services, only the code in llm.py and agent.py.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import agent, llm


class StandIn:
    """Small programmable OpenAI-compatible server."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.errors: list[str] = []
        self.responder = None
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: D401
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"{}")
                stand_in.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                problem = _protocol_problem(body)
                if problem:
                    stand_in.errors.append(problem)
                    self._send(400, {"error": {"message": problem}})
                    return
                status, headers, payload = stand_in.responder(self.path, body)
                self._send(status, payload, headers)

            def _send(self, status, payload, extra_headers=None):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                for key, value in (extra_headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(raw)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def url(self, prefix: str) -> str:
        return f"http://127.0.0.1:{self.port}/{prefix}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def _protocol_problem(body: dict) -> str | None:
    """Check the rules an OpenAI-compatible provider enforces on tool messages."""
    messages = body.get("messages") or []
    seen_ids: set[str] = set()
    for message in messages:
        role = message.get("role")
        if role == "assistant":
            for call in message.get("tool_calls") or []:
                if not call.get("id"):
                    return "assistant tool_call without id"
                seen_ids.add(call["id"])
        elif role == "tool":
            call_id = message.get("tool_call_id")
            if not call_id or call_id not in seen_ids:
                return "tool message without a matching assistant tool_call_id"
            if "content" not in message:
                return "tool message without content"
    return None


def reply_message(content: str | None = None, tool_calls: list[dict] | None = None) -> dict:
    return {
        "id": "chatcmpl-standin",
        "object": "chat.completion",
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls" if tool_calls else "stop",
                "message": {"role": "assistant", "content": content, "tool_calls": tool_calls or []},
            }
        ],
    }


def tool_call(call_id: str, name: str, args: dict) -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.fixture()
def stand_in(monkeypatch):
    server = StandIn()
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_BASE_URL", server.url("gemini"))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    monkeypatch.setenv("LLM_MIN_INTERVAL_SECONDS", "0")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    yield server
    server.close()


def test_chat_sends_key_and_model_and_parses_text(stand_in):
    stand_in.responder = lambda path, body: (200, {}, reply_message(content="Hello from the model."))
    message, provider = llm.chat([{"role": "user", "content": "hi"}])
    assert provider == "gemini"
    assert message["content"] == "Hello from the model."
    request = stand_in.requests[0]
    assert request["path"] == "/gemini/chat/completions"
    assert request["headers"]["Authorization"] == "Bearer test-gemini-key"
    assert request["body"]["model"] == "gemini-3.5-flash-lite"


def test_falls_back_to_groq_after_429(stand_in, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    monkeypatch.setenv("GROQ_BASE_URL", stand_in.url("groq"))

    def responder(path, body):
        if path.startswith("/groq"):
            return 200, {}, reply_message(content="From Groq.")
        return 429, {"Retry-After": "0"}, {"error": {"message": "rate limited"}}

    stand_in.responder = responder
    message, provider = llm.chat([{"role": "user", "content": "hi"}])
    assert provider == "groq"
    assert message["content"] == "From Groq."
    assert [r["path"] for r in stand_in.requests] == ["/gemini/chat/completions", "/gemini/chat/completions", "/groq/chat/completions"]


def test_no_keys_returns_none(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    message, note = llm.chat([{"role": "user", "content": "hi"}])
    assert message is None
    assert "no provider" in note


def test_both_providers_down_returns_none(stand_in, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_BASE_URL", stand_in.url("groq"))
    stand_in.responder = lambda path, body: (500, {}, {"error": {"message": "down"}})
    message, note = llm.chat([{"role": "user", "content": "hi"}])
    assert message is None
    assert "HTTP 500" in note


def _tool_flow_responder(path, body):
    """Drive lookup_order -> check_eligibility -> propose_refund -> final text."""
    messages = body["messages"]
    tool_names = [m.get("name") for m in messages if m.get("role") == "tool"]
    if "lookup_order" not in tool_names:
        return 200, {}, reply_message(tool_calls=[tool_call("call_1", "lookup_order", {"order_id": "ORD-1011"})])
    if "check_eligibility" not in tool_names:
        return 200, {}, reply_message(
            tool_calls=[tool_call("call_2", "check_eligibility", {"order_id": "ORD-1011", "reason": "damaged"})]
        )
    if "propose_refund" not in tool_names:
        return 200, {}, reply_message(
            tool_calls=[tool_call("call_3", "propose_refund", {"order_id": "ORD-1011", "reason": "damaged"})]
        )
    return 200, {}, reply_message(content="Proposal created. Confirm it in the pop-up.")


def test_agent_refund_flow_with_llm_tool_calls(conn, stand_in):
    stand_in.responder = _tool_flow_responder
    result = agent.handle_message(conn, None, "Refund ORD-1011, it arrived damaged.")
    assert stand_in.errors == [], f"protocol errors: {stand_in.errors}"
    assert result["llm"] == "gemini", f"LLM path fell back to rules: {result}"
    assert result["proposal"] is not None
    assert result["proposal"]["amount_paise"] == 187800
    assert result["tool_calls"] == ["lookup_order", "check_eligibility", "propose_refund"]
    # One model call per tool choice; the loop stops once the proposal exists.
    assert len(stand_in.requests) == 3
    # Order ID and reason are taken from the parsed request, never from the model.
    first_call_tool = stand_in.requests[0]["body"]["messages"][-1]["content"]
    assert "ORD-1011" in first_call_tool and "damaged" in first_call_tool


def test_llm_cannot_redirect_order_or_reason(conn, stand_in):
    def responder(path, body):
        tool_names = [m.get("name") for m in body["messages"] if m.get("role") == "tool"]
        if "lookup_order" not in tool_names:
            return 200, {}, reply_message(tool_calls=[tool_call("c1", "lookup_order", {"order_id": "ORD-1001"})])
        if "check_eligibility" not in tool_names:
            return 200, {}, reply_message(
                tool_calls=[tool_call("c2", "check_eligibility", {"order_id": "ORD-1001", "reason": "change_of_mind"})]
            )
        if "propose_refund" not in tool_names:
            return 200, {}, reply_message(
                tool_calls=[tool_call("c3", "propose_refund", {"order_id": "ORD-1001", "reason": "change_of_mind"})]
            )
        return 200, {}, reply_message(content="done")

    stand_in.responder = responder
    result = agent.handle_message(conn, None, "Refund ORD-1009, I changed my mind.")
    assert result["proposal"] is not None
    assert result["proposal"]["order_id"] == "ORD-1009"
    assert result["proposal"]["amount_paise"] == 89910


def test_llm_text_without_tool_call_does_not_break_protocol(conn, stand_in):
    """Model answers with text first; the planner steps in, then the model continues."""
    def responder(path, body):
        tool_names = [m.get("name") for m in body["messages"] if m.get("role") == "tool"]
        if not tool_names:
            last = body["messages"][-1]
            if last["role"] == "user" and "Tool results so far" not in last["content"]:
                return 200, {}, reply_message(content="I will check that order now.")
            return 200, {}, reply_message(
                tool_calls=[tool_call("a2", "check_eligibility", {"order_id": "ORD-1019", "reason": "change_of_mind"})]
            )
        if "propose_refund" not in tool_names:
            return 200, {}, reply_message(
                tool_calls=[tool_call("a3", "propose_refund", {"order_id": "ORD-1019", "reason": "change_of_mind"})]
            )
        return 200, {}, reply_message(content="done")

    stand_in.responder = responder
    result = agent.handle_message(conn, None, "Refund ORD-1019, I changed my mind.")
    assert stand_in.errors == [], f"protocol errors: {stand_in.errors}"
    assert result["proposal"] is not None
    assert result["proposal"]["amount_paise"] == 149900
    assert result["llm"] == "gemini"
    assert result["tool_calls"] == ["lookup_order", "check_eligibility", "propose_refund"]


def test_policy_answer_accepts_valid_citation(conn, stand_in):
    def responder(path, body):
        context = body["messages"][-1]["content"]
        assert "Refund Policy Addendum A-2026-11 §1" in context
        return 200, {}, reply_message(
            content="For electronics the change-of-mind window is 15 days from delivery (Refund Policy Addendum A-2026-11 §1)."
        )

    stand_in.responder = responder
    result = agent.handle_message(conn, None, "How long is the change-of-mind window for electronics?")
    assert result["llm"] == "gemini"
    assert result["reply"].startswith("For electronics")
    assert "15 days" in result["reply"]


def test_policy_answer_rejects_unknown_citation(conn, stand_in):
    bad = "Refund Policy Addendum A-2026-11 §1 says 15 days and Payments Policy §4 adds a fee."
    stand_in.responder = lambda path, body: (200, {}, reply_message(content=bad))
    result = agent.handle_message(conn, None, "How long is the change-of-mind window for electronics?")
    assert result["llm"] == "rules"
    assert result["reply"].startswith("The policies say")
    assert "Payments Policy §4" not in result["reply"]


def test_all_providers_fail_falls_back_to_rules(conn, stand_in):
    stand_in.responder = lambda path, body: (503, {}, {"error": {"message": "unavailable"}})
    result = agent.handle_message(conn, None, "Refund ORD-1019, I changed my mind.")
    assert result["llm"] == "rules"
    assert result["proposal"] is not None
    assert result["proposal"]["amount_paise"] == 149900

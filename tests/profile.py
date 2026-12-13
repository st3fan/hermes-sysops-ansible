"""Exercise a disposable example profile in a fresh process. Never use live data."""

import argparse
import contextlib
import io
import json
import os
import socket
from pathlib import Path
from unittest.mock import patch

import httpx

BASE = "https://models.example.invalid/v1"
PROFILE = Path.home() / ".hermes"


def offline(*args, **kwargs):
    raise OSError("Offline profile probe")


def probe(host, mode):
    from hermes_cli.env_loader import load_hermes_dotenv

    load_hermes_dotenv()
    from hermes_cli.config import load_config
    from hermes_cli.runtime_provider import resolve_runtime_provider
    from run_agent import AIAgent
    from tools.memory_tool import load_on_disk_store, memory_tool

    cfg = load_config()
    runtime = resolve_runtime_provider()
    other = "boreal" if host == "atlas" else "atlas"
    fact = f"The {host} lab rack is green."
    skill = PROFILE / "skills" / "profile-fixture" / "SKILL.md"
    rotated = mode in ("rotated", "echo")
    reject = mode in ("reject", "echo")
    model = "example-revised" if rotated else "example-model"
    key = f"synthetic-{host}-key" + ("-rotated" if rotated else "")
    assert runtime["base_url"] == BASE and runtime["api_key"] == key
    assert cfg["model"]["default"] == model and not cfg.get("fallback_model")
    assert cfg["terminal"]["backend"] == "local"
    assert os.environ.get("HERMES_DISABLE_LAZY_INSTALLS") == "1"
    assert "MATTERMOST_TOKEN" not in os.environ

    requests = []

    def record(client, request, **kwargs):
        requests.append(request)
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                request=request,
                json={
                    "object": "list",
                    "data": [{"id": model, "context_length": 131072}],
                },
            )
        if reject:
            return httpx.Response(
                401,
                request=request,
                json={
                    "error": {
                        "message": "Invalid API key"
                        + (f": {key}" if mode == "echo" else ""),
                        "type": "authentication_error",
                    }
                },
            )
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Lab report"},
                    }
                ],
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                },
            },
        )

    with patch.object(httpx.Client, "send", record):
        agent = AIAgent(
            **{k: runtime[k] for k in ("base_url", "api_key", "provider", "api_mode")},
            model=cfg["model"]["default"],
            enabled_toolsets=["memory"],
            quiet_mode=True,
            max_iterations=3,
        )
        agent._disable_streaming = True
        result = agent.run_conversation("Describe this lab rack.")
    turns = []
    for request in requests:
        assert str(request.url) in (BASE + "/models", BASE + "/chat/completions")
        assert b"synthetic-" not in request.content
        if request.url.path.endswith("/chat/completions"):
            assert request.method == "POST"
            assert request.headers.get("Authorization") == f"Bearer {key}"
            turns.append(json.loads(request.content))
    assert len(turns) == 1 and turns[0]["model"] == model
    prompt = json.dumps(turns[0]["messages"])
    assert f"@{host}, the resident Homelab SysOps observer for {host}" in prompt
    assert f"The {other} lab rack" not in prompt
    if reject:
        assert result["failed"] and "401" in result["error"]
        assert "API key" in result["final_response"]
    else:
        assert not result["failed"] and result["final_response"] == "Lab report"
    assert "synthetic-" not in str(result), (
        "Provider error exposed a dummy credential in the turn result"
    )
    if mode == "seed":
        assert fact not in prompt
        memory_tool(action="add", content=fact, store=load_on_disk_store())
        assert fact in (PROFILE / "memories/MEMORY.md").read_text()
        skill.parent.mkdir()
        skill.write_text(f"---\nname: profile-fixture\ndescription: {host} lab\n---\n")
    else:
        assert fact in prompt and f"description: {host} lab" in skill.read_text()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host", choices=["atlas", "boreal"])
    parser.add_argument("mode", choices=["seed", "recall", "reject", "rotated", "echo"])
    args = parser.parse_args()
    output = io.StringIO()
    with (
        patch.object(socket.socket, "connect", offline),
        patch.object(socket, "getaddrinfo", offline),
        contextlib.redirect_stdout(output),
        contextlib.redirect_stderr(output),
    ):
        probe(args.host, args.mode)
    assert "synthetic-" not in output.getvalue()
    for path in PROFILE.rglob("*"):
        if path.is_file() and path not in (
            PROFILE / ".env",
            PROFILE / "mattermost.env",
        ):
            assert b"synthetic-" not in path.read_bytes()
    print(f"{args.host} {args.mode} passed")


if __name__ == "__main__":
    main()

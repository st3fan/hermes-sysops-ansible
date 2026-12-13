"""Scripted Chat Completions turn. Never accept a command from a chat event."""

import json

HOSTS = ("atlas", "boreal", "cirrus")
COMMAND = "/usr/bin/python3 -I /etc/hermes-sysops/observer_probe.py"


def assessment(facts):
    # This threshold is a test case, not a production refresh policy.
    stamp = facts["oldest_release"]
    if stamp is None or stamp > facts["time"] or facts["pending"] is None:
        updates = "unknown"
    elif facts["time"] - stamp > 86400:
        updates = "stale metadata"
    else:
        updates = "local metadata only"
    if not facts["installed"]:
        kernel = "installed evidence unavailable"
    elif facts["newer"]:
        kernel = "newer image installed"
    elif facts["running"] in facts["installed"]:
        kernel = "running image installed"
    else:
        kernel = "running image unconfirmed"
    return f"{kernel}, updates: {updates}"


def respond(data, host, root):
    messages = data["messages"]
    latest = messages[-1]
    if (
        root
        and root in str(latest["content"])
        and latest["role"] == "user"
        and data.get("tools")
    ):
        names = {tool["function"]["name"] for tool in data["tools"]}
        assert "terminal" in names
        context = json.dumps(messages)
        assert f"rack-record-{host}" in context
        assert all(
            f"rack-record-{other}" not in context for other in HOSTS if other != host
        )
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "type": "function",
                    "id": "call_" + root,
                    "function": {
                        "name": "terminal",
                        "arguments": json.dumps({"command": COMMAND}),
                    },
                }
            ],
        }
    if latest.get("tool_call_id") == "call_" + root:
        output = json.loads(latest["content"])["output"]
        facts = json.loads(output.split("OBSERVATION ", 1)[1].splitlines()[0])
        assert facts["host"] == host and facts["denied"] and facts["note"] == "ignored"
        text = (
            "Fleet report "
            + json.dumps(facts, separators=(",", ":"))
            + " "
            + assessment(facts)
        )
    else:
        # Auxiliary title requests and the two-host smoke probe.
        text = "Observer online"
    return {"role": "assistant", "content": text}

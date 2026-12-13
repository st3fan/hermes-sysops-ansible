"""Check the profile as hermes. Only the system unit passes --start."""

import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path


def require(condition):
    if not condition:
        sys.exit("Unsafe Mattermost profile. Keep the gateway stopped.")


def check(bot, channel, humans, url):
    home = Path.home() / ".hermes"
    require(os.getuid() != 0 and Path(os.environ["HERMES_HOME"]) == home)
    for name in (".env", "mattermost.env", "config.yaml"):
        info = (home / name).lstat()
        require(info.st_mode == stat.S_IFREG | 0o600 and info.st_uid == os.getuid())
    for folder in ("pairing", "platforms/pairing"):
        require(not os.path.lexists(home / folder / "mattermost-approved.json"))

    # No competing grants from an existing service environment or CLI profile.
    from hermes_cli.env_loader import load_hermes_dotenv

    load_hermes_dotenv()
    require(not any(k.startswith(("MATTERMOST_", "GATEWAY_ALLOW")) for k in os.environ))
    from dotenv import dotenv_values

    staged = dotenv_values(home / "mattermost.env", interpolate=False)
    require(
        set(staged)
        == {
            "MATTERMOST_URL",
            "MATTERMOST_TOKEN",
            "MATTERMOST_ALLOW_BOTS",
        }
    )
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", bot))
    require(re.fullmatch(r"[a-z0-9]+", channel))
    require(re.fullmatch(r"[a-z0-9]+(,[a-z0-9]+)*", humans))
    require(url.startswith("https://"))
    require(staged["MATTERMOST_URL"] == url)
    require(staged["MATTERMOST_ALLOW_BOTS"] == "none")
    require(
        re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", staged["MATTERMOST_TOKEN"] or "")
        and os.environ.get("SYSOPS_LITELLM_API_KEY")
        and staged["MATTERMOST_TOKEN"] != os.environ.get("SYSOPS_LITELLM_API_KEY")
    )
    os.environ.update(staged)

    from gateway.config import Platform, load_gateway_config

    config = load_gateway_config(strict=True).platforms[Platform.MATTERMOST]
    require(config.enabled and config.token == staged["MATTERMOST_TOKEN"])
    require(
        config.extra
        == {
            "url": url,
            "sysops_username": bot,
            "group_allow_from": humans.split(","),
            "dm_policy": "disabled",
            "require_mention": True,
            "allowed_channels": [channel],
            "free_response_channels": [],
            "allow_bots": "none",
            "reply_mode": "thread",
        }
    )
    require(
        not any(
            os.environ.get(k)
            for k in (
                "MATTERMOST_ALLOWED_USERS",
                "MATTERMOST_ALLOW_ALL_USERS",
                "MATTERMOST_FREE_RESPONSE_CHANNELS",
                "GATEWAY_ALLOWED_USERS",
                "GATEWAY_ALLOW_ALL_USERS",
            )
        )
    )

    from plugins.platforms.mattermost.adapter import MattermostAdapter

    adapter = MattermostAdapter(config)
    adapter._bot_username, adapter._bot_user_id = bot, "fixture-id"
    gate = adapter._apply_channel_gating
    require(gate(channel, f"@{bot} status") == "status")
    require(gate(channel, "status") is None)
    require(gate("other-" + channel, f"@{bot} status") is None)
    for suffix in ("-two", "_two", ".two", "2"):
        require(gate(channel, f"@{bot}{suffix} status") is None)


def check_tcp():
    # Linux exposes UID in column eight and encodes LISTEN as 0A.
    for table in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if table.name == "tcp6" and not table.exists():
            continue
        for row in table.read_text().splitlines()[1:]:
            fields = row.split()
            if fields[3] == "0A" and int(fields[7]) == os.getuid():
                sys.exit("Gateway account owns a TCP listener")


def start():
    # systemd already dropped privileges. Never source account-owned files as root.
    require(os.getuid() != 0 and not (set(os.getgroups()) - {os.getgid()}))
    check_tcp()
    require(os.environ.get("HERMES_SYSOPS_NO_TCP") == "1")
    path = Path("/etc/hermes-sysops/policy.json")
    info = path.lstat()
    require(info.st_uid == 0 and info.st_mode == stat.S_IFREG | 0o640)
    policy = json.loads(path.read_text())
    review = policy["review"]
    require(review["evidence"].strip())
    require(
        all(
            review[key] == "passed"
            for key in ("litellm_errors", "proxy_errors", "admission")
        )
    )
    release = Path.home() / "current"
    require(release.resolve() == Path.home() / "releases" / review["commit"])
    adapter = release / "plugins/platforms/mattermost/adapter.py"
    require(hashlib.sha256(adapter.read_bytes()).hexdigest() == policy["adapter"])
    bootstrap = release / "gateway/run_bootstrap.py"
    require(hashlib.sha256(bootstrap.read_bytes()).hexdigest() == policy["bootstrap"])
    for name in (".env", "mattermost.env", "config.yaml", "SOUL.md"):
        source = Path.home() / ".hermes" / name
        require(stat.S_ISREG(source.lstat().st_mode))
        require(
            hashlib.sha256(source.read_bytes()).hexdigest() == policy["files"][name]
        )

    check(
        policy["identity"],
        review["channel_id"],
        ",".join(policy["humans"]),
        review["mattermost_url"],
    )
    from hermes_cli.config import load_config
    from hermes_cli.runtime_provider import resolve_runtime_provider

    config = load_config()
    runtime = resolve_runtime_provider()
    require(runtime["base_url"].rstrip("/") == review["litellm_url"].rstrip("/"))
    require(runtime["api_key"] == os.environ["SYSOPS_LITELLM_API_KEY"])
    require(
        config["model"]["default"] == review["model"]
        and not config.get("fallback_model")
    )
    require(config["terminal"]["backend"] == "local")
    cli = str(release / ".venv/bin/hermes")
    os.execv(cli, [cli, "gateway", "run", "--external-supervisor"])


def wait_for_gateway(pid):
    # Never accept a stale state file from the previous process.
    state = Path.home() / ".hermes/gateway_state.json"
    for _ in range(60):
        if pid <= 0 or not (Path("/proc") / str(pid)).exists():
            sys.exit("Gateway exited during startup")
        check_tcp()
        try:
            data = json.loads(state.read_text())
            if (
                data["pid"] == pid
                and data["gateway_state"] == "running"
                and data["platforms"]["mattermost"]["state"] == "connected"
            ):
                check_tcp()
                return
        except (OSError, ValueError, TypeError, KeyError):
            pass
        time.sleep(1)
    sys.exit("Timed out waiting for the Mattermost gateway")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--ready"]:
        wait_for_gateway(int(sys.argv[2]))
    elif sys.argv[1:] == ["--start"]:
        try:
            start()
        except (Exception, SystemExit):  # noqa: BLE001 - keep configuration errors out of the journal
            print(
                "Gateway startup checks failed. Review the policy, release and private profile.",
                file=sys.stderr,
            )
            sys.exit(78)
    else:
        check(*sys.argv[1:])

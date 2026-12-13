"""Validate a staged profile offline as hermes. Never start an adapter or log secrets."""

import os
import re
import stat
import sys
from pathlib import Path


def require(condition):
    if not condition:
        sys.exit("Unsafe Mattermost profile. Keep the gateway stopped.")


def check():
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
    phase, bot, channel, humans, url = sys.argv[1:]
    require(phase in ("stage", "verify"))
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

    if phase == "verify":
        from plugins.platforms.mattermost.adapter import MattermostAdapter

        adapter = MattermostAdapter(config)
        adapter._bot_username, adapter._bot_user_id = bot, "fixture-id"
        gate = adapter._apply_channel_gating
        require(gate(channel, f"@{bot} status") == "status")
        require(gate(channel, "status") is None)
        require(gate("other-" + channel, f"@{bot} status") is None)
        for suffix in ("-two", "_two", ".two", "2"):
            require(gate(channel, f"@{bot}{suffix} status") is None)


if __name__ == "__main__":
    check()

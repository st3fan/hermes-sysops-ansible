"""Characterize Mattermost admission on Hermes v1.0.3, with no live services."""

import argparse
import asyncio
import contextlib
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock

import httpx


async def probe(mode):
    from types import SimpleNamespace

    from aiohttp import WSMsgType
    from gateway.config import Platform, load_gateway_config
    from gateway.run import GatewayRunner
    from gateway.session_authority import initialize_session_authority
    from gateway.session_results import execution_result
    from persistence_assembly import close_stores_under
    from plugins.platforms.mattermost.adapter import MattermostAdapter

    rendered = mode in ("atlas", "boreal", "cirrus")
    bot = mode if rendered else "resident"
    human = "exampleoperator" if rendered else "human"
    channel_id = "exampleprivatechannel" if rendered else "ops"
    gateway = load_gateway_config(strict=True)
    config = gateway.platforms[Platform.MATTERMOST]
    if not config.enabled:
        raise AssertionError("Mattermost disabled")
    if (rendered or mode in ("group", "mixed")) and config.extra.get(
        "group_allow_from"
    ) != [human]:
        raise AssertionError("group_allow_from was not loaded")
    if mode != "baseline" and config.extra.get("dm_policy") != "disabled":
        raise AssertionError("dm_policy was not loaded")
    runner = GatewayRunner(gateway)
    adapter = MattermostAdapter(config)
    adapter._bot_user_id, adapter._bot_username = bot + "-id", bot
    if rendered:
        assert adapter._base_url == "https://chat.example.invalid"
        assert adapter._token == f"synthetic-{bot}-token"
        assert adapter._reply_mode == "thread"
        adapter._bot_username = "different"
        assert adapter._apply_channel_gating(channel_id, "@different status") is None
        adapter._bot_username = bot
    adapter.gateway_runner = runner
    runner.adapters = {Platform.MATTERMOST: adapter}
    authority = await initialize_session_authority(
        runner, profile_id="default", instance_id="probe"
    )
    runner._wire_adapter_handlers(adapter)

    # Keep real WebSocket event parsing, authorization, admission and reply formatting.
    # Replace the agent turn with deterministic probes, as in the upstream native
    # admission test. No provider, network request or system tool is involved.
    inference = Mock(return_value=httpx.Response(200, json={"tool": "fixture"}))
    tool = Mock(return_value="fixture result")
    posts = []

    async def turn(event, *args, **kwargs):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(inference)
        ) as client:
            response = await client.post(
                "https://model.invalid/infer", json={"text": event.text}
            )
        answer = tool(response.json()["tool"])
        execution_result.get()["result"] = {"final_response": answer, "messages": []}
        return answer

    async def post(route, payload):
        if route == "posts":
            posts.append(payload)
        return {"id": "sent"}

    runner._handle_message_with_agent = turn

    async def get(route):
        if route == "posts/thread-mention":
            return {"id": "thread-mention", "root_id": "mention"}
        if route.startswith("users/"):
            uid = route.split("/")[1]
            if name == "user-unavailable":
                return {}
            return {
                "id": uid,
                "is_bot": uid == "peer" or name in ("bot-allowed", "file-bot"),
            }
        return {}

    adapter._api_get = get
    ws = MagicMock()
    ws.send_json = AsyncMock()
    adapter._session = AsyncMock()
    adapter._session.ws_connect.return_value = ws
    adapter._api_post = post
    adapter._download_attachments = AsyncMock(return_value=([], []))

    # name, sender, channel type, channel ID, text, expected turns on this pin
    mention = f"@{bot} status"
    dm = int(not rendered and mode != "group")
    cases = [
        ("mention", human, "P", channel_id, mention, 1),
        ("other-channel", human, "P", "other", mention, 0),
        ("bot", "peer", "P", channel_id, mention, 0),
        ("unknown", "stranger", "P", channel_id, mention, 0),
        ("plain", human, "P", channel_id, "status", 0),
        ("thread", human, "P", channel_id, "status", 0),
        ("other-bot", human, "P", channel_id, "@neighbor status", 0),
        ("unknown-dm", "stranger", "D", "private2", mention, 0),
        ("dm", human, "D", "private", "status", dm),
        ("mentioned-dm", human, "D", "private", mention, dm),
        ("file-dm", human, "D", "private", "status", dm),
    ]
    if rendered:
        cases.extend(
            [
                ("thread-mention", human, "P", channel_id, mention, 1),
                ("bot-allowed", human, "P", channel_id, mention, 0),
                ("file-bot", human, "P", channel_id, mention, 0),
                ("user-unavailable", human, "P", channel_id, mention, 0),
                ("group-dm", human, "G", "groupprivate", mention, 0),
                ("public", human, "O", channel_id, mention, 0),
                ("no-type", human, "", channel_id, mention, 0),
                ("dm-same-id", human, "D", channel_id, mention, 0),
                ("embedded", human, "P", channel_id, f"mail@{bot} status", 0),
                ("other-id", human, "P", channel_id, f"@{bot}-id status", 0),
                ("dot", human, "P", channel_id, f"@{bot}.two status", 0),
                ("underscore", human, "P", channel_id, f"@{bot}_two status", 0),
                ("digit", human, "P", channel_id, f"@{bot}2 status", 0),
                ("file-prefix", human, "P", channel_id, f"@{bot}-two status", 0),
                (
                    "punctuation",
                    human,
                    "P",
                    channel_id,
                    f"Hi @{bot.upper()}, status",
                    1,
                ),
                ("file-unknown", "stranger", "P", channel_id, mention, 0),
                ("file-plain", human, "P", channel_id, "status", 0),
                ("file-other", human, "P", "other", mention, 0),
            ]
        )
    cases.append(
        ("prefix", human, "P", channel_id, f"@{bot}-two status", int(not rendered))
    )
    print("policy:", mode)
    print("event             inference  tool  replies")
    try:
        for name, sender, kind, channel, text, expected in cases:
            inference.reset_mock()
            tool.reset_mock()
            posts.clear()
            adapter._download_attachments.reset_mock()
            message = {
                "id": name,
                "user_id": sender,
                "message": text,
                "channel_id": channel,
            }
            if name in ("bot", "bot-allowed"):
                message["props"] = {"from_bot": "true"}
            if name.startswith("file-"):
                message["file_ids"] = ["synthetic-file"]
            if name in ("thread", "thread-mention"):
                message["root_id"] = "mention"
            data = {
                "post": json.dumps(message),
                "channel_type": kind,
                "sender_name": "@" + sender,
            }
            async with asyncio.timeout(30):
                event = json.dumps({"event": "posted", "data": data})
                ws.__aiter__.return_value = [
                    SimpleNamespace(type=WSMsgType.TEXT, data=event)
                ]
                await adapter._ws_connect_and_listen()
                if rendered:
                    url = adapter._session.ws_connect.await_args.args[0]
                    assert url == "wss://chat.example.invalid/api/v4/websocket"
                    assert (
                        ws.send_json.await_args.args[0]["data"]["token"]
                        == adapter._token
                    )
                while pending := [t for t in adapter._background_tasks if not t.done()]:
                    await asyncio.gather(*pending)
            counts = (inference.call_count, tool.call_count, len(posts))
            print(f"{name:17} {counts[0]:9} {counts[1]:5} {counts[2]:8}")
            if counts != (expected,) * 3:
                raise AssertionError((name, counts, expected))
            if (
                name.startswith("file-")
                and adapter._download_attachments.await_count != expected
            ):
                raise AssertionError((name, "unexpected attachment access"))
            if (
                expected
                and kind == "P"
                and (
                    posts[0].get("root_id") != (message.get("root_id") or name)
                    or posts[0].get("channel_id") != channel_id
                )
            ):
                raise AssertionError("missing thread root")
        if not rendered:
            print(
                "Known policy failure reproduced: a longer username triggered a turn."
            )
    finally:
        close_stores_under(authority.persistence.scope.profile_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=["baseline", "disabled", "mixed", "group", "atlas", "boreal", "cirrus"],
    )
    mode = parser.parse_args().mode
    source = Path.home() / ".hermes"
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
        home = Path(tmp) / ".hermes"
        home.mkdir()
        os.environ.clear()
        os.environ.update(
            HOME=tmp,
            HERMES_HOME=str(home),
            PATH=os.defpath,
            MATTERMOST_TOKEN="dummy-unit-test-token",
            MATTERMOST_URL="https://chat.invalid",
            MATTERMOST_ALLOWED_CHANNELS="ops",
            MATTERMOST_REQUIRE_MENTION="true",
            MATTERMOST_REPLY_MODE="thread",
            MATTERMOST_ALLOW_BOTS="none",
            MATTERMOST_BOT_USERS="peer",
        )
        if mode in ("atlas", "boreal", "cirrus"):
            from dotenv import dotenv_values

            # Use the actual staged policy in an isolated gateway profile.
            # Never import the model credential into the test process.
            staged = dotenv_values(source / "mattermost.env", interpolate=False)
            if staged.get("MATTERMOST_TOKEN") != f"synthetic-{mode}-token":
                raise ValueError("Use the disposable example inventory only")
            (home / "config.yaml").write_bytes((source / "config.yaml").read_bytes())
            os.environ.clear()
            os.environ.update(
                HOME=tmp,
                HERMES_HOME=str(home),
                PATH=os.defpath,
                HERMES_DISABLE_LAZY_INSTALLS="1",
                **staged,
            )
            asyncio.run(probe(mode))
            return
        if mode != "group":
            os.environ["MATTERMOST_ALLOWED_USERS"] = "human"
        if mode != "baseline":
            policy = "mattermost:\n  dm_policy: disabled\n"
            if mode in ("group", "mixed"):
                policy += "  group_allow_from: [human]\n"
            (home / "config.yaml").write_text(policy)
        asyncio.run(probe(mode))


if __name__ == "__main__":
    main()

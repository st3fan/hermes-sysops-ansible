"""Loopback-only Mattermost and Chat Completions fixtures for disposable VMs."""

import json
import ssl
import sys
import uuid

from aiohttp import web
from fleet_model import HOSTS, respond

host = sys.argv[1]
assert host in HOSTS
bot = f"synthetic-{host}-token"
key = f"synthetic-{host}-key"
channel = "exampleprivatechannel"
routes = web.RouteTableDef()
connection = None
calls = posts = 0
root = ""
report = None
turn = ""
tools = 0


@routes.get("/api/v4/websocket")
async def socket(request):
    global connection
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    hello = await ws.receive_json()
    if hello["data"]["token"] != bot:
        await ws.close()
        return ws
    connection = ws
    await ws.send_json({"status": "OK", "seq_reply": hello["seq"]})
    async for _ in ws:
        pass
    return ws


@routes.post("/test/{event}")
async def event(request):
    global root, turn, report
    if connection is None or connection.closed:
        raise web.HTTPServiceUnavailable()
    name = request.match_info["event"]
    if name != "status":
        report = None
        target = request.query.get("target", host)
        if target not in HOSTS:
            raise web.HTTPBadRequest()
        root = (
            uuid.UUID(request.query["id"]).hex
            if "id" in request.query
            else uuid.uuid4().hex
        )
        turn = root if name == "fleet" else ""
        post = {
            "id": root,
            "channel_id": "private" if name == "dm" else channel,
            "user_id": "exampleoperator",
            "message": f"@{target}{'-two' if name == 'prefix' else ''} status {root}",
        }
        if turn:
            post["message"] = (
                f"@{target} Report kernel, updates, reboot, disk, memory, failed units and current bay. {root}"
            )
        await connection.send_json(
            {
                "event": "posted",
                "data": {
                    "channel_type": "D" if name == "dm" else "P",
                    "sender_name": "@exampleoperator",
                    "post": json.dumps(post),
                },
            }
        )
    return web.json_response(
        {"calls": calls, "replies": posts, "tools": tools, "report": report}
    )


@routes.route("*", "/api/v4/{path:.*}")
async def rest(request):
    global posts, report
    if request.headers.get("Authorization") != f"Bearer {bot}":
        raise web.HTTPUnauthorized()
    path = request.match_info["path"]
    if path == "users/me":
        return web.json_response({"id": host + "-id", "username": host, "is_bot": True})
    if path == "users/exampleoperator":
        return web.json_response({"id": "exampleoperator", "is_bot": False})
    if path == "posts":
        payload = await request.json()
        if payload.get("channel_id") == channel and payload.get("root_id") == root:
            text = payload.get("message", "")
            if "Observer online" in text or "Fleet report " in text:
                posts += 1
            if "Fleet report " in text:
                report = text
        return web.json_response({"id": "sent"})
    return web.json_response({})


@routes.get("/failure/{source}")
async def failure(request):
    status = {"proxy": 502, "upstream": 503}[request.match_info["source"]]
    return web.json_response(
        {"error": {"message": "Service unavailable"}}, status=status
    )


@routes.route("*", "/v1/{path:.*}")
async def inference(request):
    global calls, tools
    if request.headers.get("Authorization") != f"Bearer {key}":
        return web.json_response({"error": {"message": "Invalid API key"}}, status=401)
    if request.method == "GET":
        return web.json_response(
            {"data": [{"id": "example-model", "context_length": 131072}]}
        )
    data = await request.json()
    calls += 1
    if data["model"] != "example-model" or any(
        marker in json.dumps(data)
        for marker in ("synthetic-", "LAB-CANARY", "LAB-PRIVATE")
    ):
        raise web.HTTPBadRequest()
    reply = {"id": "chatcmpl-test", "model": data["model"], "created": 1}
    message = respond(data, host, turn)
    reason = "stop"
    if "tool_calls" in message:
        tools += 1
        reason = "tool_calls"
    if data.get("stream"):
        reply["object"] = "chat.completion.chunk"
        chunks = []
        if reason == "tool_calls":
            message["tool_calls"][0]["index"] = 0
        for delta, finish in [(message, None), ({}, reason)]:
            reply["choices"] = [{"index": 0, "delta": delta, "finish_reason": finish}]
            chunks.append("data: " + json.dumps(reply))
        return web.Response(
            text="\n\n".join([*chunks, "data: [DONE]", ""]),
            content_type="text/event-stream",
        )
    reply["object"] = "chat.completion"
    reply["choices"] = [{"index": 0, "message": message, "finish_reason": reason}]
    return web.json_response(reply)


app = web.Application()
app.add_routes(routes)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("fixture.crt", "fixture.key")
web.run_app(app, host="127.0.0.1", port=18443, ssl_context=context, access_log=None)

"""Loopback-only Mattermost and Chat Completions fixtures for disposable VMs."""

import json
import ssl
import sys
import uuid

from aiohttp import web

host = sys.argv[1]
assert host in ("atlas", "boreal")
bot = f"synthetic-{host}-token"
key = f"synthetic-{host}-key"
channel = "exampleprivatechannel"
routes = web.RouteTableDef()
connection = None
calls = posts = 0
root = ""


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
    global root
    if connection is None or connection.closed:
        raise web.HTTPServiceUnavailable()
    name = request.match_info["event"]
    if name != "status":
        root = uuid.uuid4().hex
        post = {
            "id": root,
            "channel_id": "private" if name == "dm" else channel,
            "user_id": "exampleoperator",
            "message": f"@{host}{'-two' if name == 'prefix' else ''} status {root}",
        }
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
    return web.json_response({"calls": calls, "replies": posts})


@routes.route("*", "/api/v4/{path:.*}")
async def rest(request):
    global posts
    if request.headers.get("Authorization") != f"Bearer {bot}":
        raise web.HTTPUnauthorized()
    path = request.match_info["path"]
    if path == "users/me":
        return web.json_response({"id": host + "-id", "username": host, "is_bot": True})
    if path == "users/exampleoperator":
        return web.json_response({"id": "exampleoperator", "is_bot": False})
    if path == "posts":
        payload = await request.json()
        if (
            payload.get("channel_id") == channel
            and payload.get("root_id") == root
            and "Observer online" in payload.get("message", "")
        ):
            posts += 1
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
    global calls
    if request.headers.get("Authorization") != f"Bearer {key}":
        return web.json_response({"error": {"message": "Invalid API key"}}, status=401)
    if request.method == "GET":
        return web.json_response(
            {"data": [{"id": "example-model", "context_length": 131072}]}
        )
    data = await request.json()
    calls += 1
    if data["model"] != "example-model" or "synthetic-" in json.dumps(data):
        raise web.HTTPBadRequest()
    reply = {"id": "chatcmpl-test", "model": data["model"], "created": 1}
    message = {"role": "assistant", "content": "Observer online"}
    if data.get("stream"):
        reply["object"] = "chat.completion.chunk"
        chunks = []
        for delta, reason in [(message, None), ({}, "stop")]:
            reply["choices"] = [{"index": 0, "delta": delta, "finish_reason": reason}]
            chunks.append("data: " + json.dumps(reply))
        return web.Response(
            text="\n\n".join([*chunks, "data: [DONE]", ""]),
            content_type="text/event-stream",
        )
    reply["object"] = "chat.completion"
    reply["choices"] = [{"index": 0, "message": message, "finish_reason": "stop"}]
    return web.json_response(reply)


app = web.Application()
app.add_routes(routes)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("fixture.crt", "fixture.key")
web.run_app(app, host="127.0.0.1", port=18443, ssl_context=context, access_log=None)

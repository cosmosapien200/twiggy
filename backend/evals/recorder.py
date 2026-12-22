"""Our app, with every MCP tool call written to a file.

opencode keeps one connection and one token for a whole run. So this replaces the token in each
request with the one for the conversation in progress, which run.py writes to state.json.
"""

import json
import os
from pathlib import Path

from app.main import api

FOLDER = Path(os.environ["EVAL_FOLDER"])


async def app(scope, receive, send):
    if scope["type"] != "http" or scope["path"] != "/mcp":
        await api(scope, receive, send)
        return
    state = json.loads((FOLDER / "state.json").read_text())
    request = await _read(receive)
    message = json.loads(request) if request else {}
    params = message.get("params") or {}
    # `opencode run` says it can show popups, but then waits forever for someone to answer one.
    capabilities = (params.get("_meta") or {}).get("io.modelcontextprotocol/clientCapabilities")
    for declared in (capabilities, params.get("capabilities")):
        if declared and declared.pop("elicitation", None) is not None:
            request = json.dumps(message).encode()

    replaced = (b"authorization", b"content-length")
    headers = [header for header in scope["headers"] if header[0] not in replaced]
    headers.append((b"authorization", f"Bearer {state['token']}".encode()))
    headers.append((b"content-length", str(len(request)).encode()))
    is_call = message.get("method") == "tools/call"
    response = b""
    delivered = False

    async def receive_again():
        nonlocal delivered
        if delivered:
            return await receive()
        delivered = True
        return {"type": "http.request", "body": request, "more_body": False}

    async def send_and_keep(event):
        nonlocal response
        if is_call and event["type"] == "http.response.body":
            response += event.get("body", b"")
        await send(event)

    await api({**scope, "headers": headers}, receive_again, send_and_keep)
    if is_call:
        result = json.loads(response).get("result") or {}
        call = {
            "turn": state["turn"],
            "tool": params.get("name"),
            "arguments": params.get("arguments") or {},
            "error": result["content"][0]["text"] if result.get("isError") else None,
            "result": result.get("structuredContent"),
        }
        with (FOLDER / "calls.jsonl").open("a") as file:
            file.write(json.dumps(call, ensure_ascii=False) + "\n")


async def _read(receive) -> bytes:
    body = b""
    while True:
        event = await receive()
        body += event.get("body", b"")
        if not event.get("more_body"):
            return body

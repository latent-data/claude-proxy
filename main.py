"""
Normalising proxy for vLLM.

Fixes Claude Code >= 2.1.154 sending non-standard roles ('ctx', 'msg', 'system'
in the messages array) that vLLM's strict Literal validation rejects with 422.

Usage:
    python main.py [--host HOST] [--port PORT] [--upstream URL]
"""

import argparse
import json
import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

# Roles that vLLM accepts for the Anthropic messages API
STANDARD_ROLES = {"user", "assistant", "system", "tool"}
# Best-effort mapping for known non-standard Claude Code roles
ROLE_MAP = {"ctx": "user", "msg": "user"}

app = FastAPI()
client: httpx.AsyncClient  # initialised in main() before serving


def normalise_messages(body: dict) -> dict:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return body

    changed = False
    normalised = []
    system_parts = []

    for msg in messages:
        if not isinstance(msg, dict):
            normalised.append(msg)
            continue

        role = msg.get("role", "")

        # vLLM /v1/messages only allows user/assistant in the messages array;
        # system must be a top-level field.
        if role == "system":
            content = msg.get("content", "")
            if isinstance(content, list):
                text = "\n".join(
                    b.get("text", "") for b in content
                    if isinstance(b, dict) and b.get("type") == "text"
                )
            else:
                text = content
            if text:
                system_parts.append(text)
            changed = True
            continue

        if role not in STANDARD_ROLES:
            msg = {**msg, "role": ROLE_MAP.get(role, "user")}
            changed = True

        normalised.append(msg)

    if not changed:
        return body

    body = {**body, "messages": normalised}

    if system_parts:
        existing = body.get("system", "")
        if isinstance(existing, list):
            existing = "\n".join(
                b.get("text", "") for b in existing
                if isinstance(b, dict) and b.get("type") == "text"
            )
        body = {**body, "system": "\n".join(filter(None, [existing, *system_parts]))}

    return body


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
async def proxy(request: Request, path: str):
    content_type = request.headers.get("content-type", "")
    raw_body = await request.body()

    if "application/json" in content_type and raw_body:
        try:
            body = json.loads(raw_body)
            body = normalise_messages(body)
            raw_body = json.dumps(body).encode()
        except (json.JSONDecodeError, ValueError):
            pass

    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in ("host", "content-length", "transfer-encoding")
    }
    if raw_body:
        headers["content-length"] = str(len(raw_body))

    upstream_req = client.build_request(
        method=request.method,
        url=f"/{path}",
        headers=headers,
        params=request.query_params,
        content=raw_body,
    )

    upstream_resp = await client.send(upstream_req, stream=True)

    return StreamingResponse(
        upstream_resp.aiter_raw(),
        status_code=upstream_resp.status_code,
        headers=dict(upstream_resp.headers),
        media_type=upstream_resp.headers.get("content-type"),
    )


def main():
    parser = argparse.ArgumentParser(description="Normalising proxy for vLLM")
    parser.add_argument("--host", default="0.0.0.0", help="Listen host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8001, help="Listen port (default: 8001)")
    parser.add_argument("--upstream", default="http://localhost:8000", help="Upstream vLLM base URL (default: http://localhost:8000)")
    args = parser.parse_args()

    global client
    client = httpx.AsyncClient(base_url=args.upstream, timeout=300)

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

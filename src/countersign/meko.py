"""Meko MCP client used by every Countersign pipeline (vendored from the feasibility probes).

Target selection:
  MEKO_TARGET=local  -> http://127.0.0.1:7777/mcp, token from `meko token` (MEKO_BIN must point at the binary)
  MEKO_TARGET=cloud  -> https://mcp.mekodata.ai/mcp, key from $MEKO_API_KEY or ~/.config/meko/key (never printed)
Every call is appended to runs/logs/<target>-calls.jsonl (tool, latency, ok, response size, no bodies) so quota use
can be counted client-side.
"""

import json
import os
import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

LOG_DIR = Path(os.environ.get("COUNTERSIGN_LOG_DIR", Path(__file__).resolve().parents[2] / "runs" / "logs"))
USER_AGENT = "meko-mcp-installer/1.0"  # docs: requests without User-Agent are rejected


def _target_config() -> tuple[str, str, str]:
    target = os.environ.get("MEKO_TARGET", "local")
    if target == "cloud":
        key = os.environ.get("MEKO_API_KEY") or (Path.home() / ".config/meko/key").read_text().strip()
        return target, "https://mcp.mekodata.ai/mcp", key
    meko_bin = os.environ["MEKO_BIN"]
    token = subprocess.run([meko_bin, "token"], capture_output=True, text=True, check=True).stdout.strip()
    return target, "http://127.0.0.1:7777/mcp", token


def _decode(result) -> object:
    texts = [c.text for c in result.content if getattr(c, "text", None) is not None]
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except (json.JSONDecodeError, TypeError):
        return joined


class Meko:
    def __init__(self, session: ClientSession, target: str, run_tag: str):
        self.session = session
        self.target = target
        self.run_tag = run_tag
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.log_path = LOG_DIR / f"{target}-calls.jsonl"

    async def call(self, tool: str, **args) -> dict:
        # Cloud validates metadata as a JSON string; local accepts an object.
        if self.target == "cloud" and isinstance(args.get("metadata"), dict):
            args["metadata"] = json.dumps(args["metadata"])
        start = time.perf_counter()
        result = await self.session.call_tool(tool, args)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        body = _decode(result)
        # Meko can return an error object with is_error=false (seen for datapack_create).
        body_error = body.get("error") if isinstance(body, dict) else None
        ok = not result.is_error and not body_error
        record = {
            "run": self.run_tag, "tool": tool, "ms": elapsed_ms, "ok": ok,
            # error class only: messages and bodies can carry memory text or identities
            "error": (body_error if isinstance(body_error, str) and body_error.isidentifier() else
                      ("tool_error" if result.is_error or body_error else None)),
            "bytes": len(json.dumps(body, default=str)),
        }
        with self.log_path.open("a") as fh:
            fh.write(json.dumps(record) + "\n")
        return {"ok": ok, "ms": elapsed_ms, "body": body}


@asynccontextmanager
async def connect(run_tag: str):
    target, url, secret = _target_config()
    headers = {"Authorization": f"Bearer {secret}", "User-Agent": USER_AGENT}
    async with create_mcp_http_client(headers=headers) as http, \
            streamable_http_client(url, http_client=http) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield Meko(session, target, run_tag)

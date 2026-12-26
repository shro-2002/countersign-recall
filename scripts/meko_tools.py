"""List the tools this Meko account really offers, with their parameters. Calls tools/list only: no tool runs, no quota is used.

Usage: MEKO_TARGET=cloud uv run python scripts/meko_tools.py OUT.json
"""

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from countersign.meko import connect


async def listed() -> dict:
    async with connect("tools-list") as meko:
        tools, cursor = [], None
        while True:
            page = await meko.session.list_tools(cursor=cursor) if cursor else await meko.session.list_tools()
            tools += page.tools
            cursor = getattr(page, "next_cursor", None) or getattr(page, "nextCursor", None)
            if not cursor:
                break
    schema = {t.name: (getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}) for t in tools}
    return {"at": datetime.now(UTC).isoformat(timespec="seconds"), "tools": len(tools),
            "parameters": {name: {"all": sorted(s.get("properties", {})), "required": s.get("required", [])} for name, s in sorted(schema.items())}}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    found = asyncio.run(listed())
    Path(sys.argv[1]).write_text(json.dumps(found, indent=1) + "\n")
    print(found["tools"], "tools; amp:", [n for n in found["parameters"] if n.startswith("amp")])

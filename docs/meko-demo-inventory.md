# What Countersign keeps on Meko Cloud

Two datapacks: `meko_default_datapack`, described here, and `countersign-live`, made in the web page on 2026-12-26 for the second run of the real advisory (`runs/live-recall-2.json`). That one is
evidence: 122 sections, one correction, one promoted entry, the traces, the report and the checkpoints stay until judging closes. Creating a datapack over MCP failed (#589).

## Cleaned up on 2026-12-24

With the owner's approval, everything from the earlier runs was deleted and checked by listing and by search:
180 memories in 8 Countersign agents and 3 correction documents (`runs/meko-cleanup-v1.json`). Nothing in the datapack belonged to
anyone else before or after (`runs/meko-inventory-after-cleanup.json`).

## There now

| Item | Origin | Until |
|---|---|---|
| Memories and two correction documents of agents `cs6-…` | Cloud v3, the published run | Judging closes, then delete within 7 days |
| Conversations with native decision traces | Cloud v3 and the trace check `651659de6ef84e1d8ba9670d261982f6` | No delete path over MCP |
| Recall certificates (artifacts) | Cloud v2, SEC scenario, Cloud v3 | Kept: audit evidence |
| One promoted item, `csp21798058716` | An early probe of `memory_promote` | **Only the owner can delete it**: Meko Cloud, Learnings tab. MCP refuses (one-way per the Meko documentation) |

The public console and every offline check use committed files, so cleaning up Meko breaks nothing.

## Clean up after judging

```bash
MEKO_TARGET=cloud uv run python scripts/meko_inventory.py
```

This lists owners and counts and changes nothing. Then add the `cs6-…` agent ids and the two
document ids to `AGENTS` and `DOCUMENTS` in `scripts/meko_cleanup.py`; without `--run` it only lists what it would delete.

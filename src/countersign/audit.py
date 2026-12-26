"""Hash-chained audit certificates and the Meko read boundary.

Certificates are canonical JSON addressed by sha256(bytes), which equals the Meko artifact content_hash
(measured on Cloud and local). The trusted checkpoint {head, length} lives outside Meko
(Postgres audit_checkpoint, gate_writer-only, plus the committed run log).

verify_chain() detects rewrite, truncation, rollback and deletion against the checkpoint.
admit() enforces invariant I16: Meko content is only a pointer; decisions act on certificate contents, and
only for patterns whose certificate is verified and whose ledger status is ACTIVE.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass


def canonical(obj: Mapping) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_cert(seq: int, prev: str | None, event: Mapping) -> bytes:
    return canonical({"v": 1, "seq": seq, "prev": prev, "event": event})


@dataclass(frozen=True)
class Checkpoint:
    head: str
    length: int


class ChainError(Exception):
    """The chain disagrees with the trusted checkpoint."""


def check_head(presented_head: str, checkpoint: Checkpoint) -> None:
    if presented_head != checkpoint.head:
        raise ChainError("presented head does not equal trusted checkpoint head (rewrite or rollback)")


def verify_chain(checkpoint: Checkpoint, fetch: Callable[[str], bytes | None]) -> list[dict]:
    """Walk from the checkpoint head to genesis; return certificates oldest-first or raise ChainError."""
    certs: list[dict] = []
    addr: str | None = checkpoint.head
    expected_seq = checkpoint.length - 1
    while addr is not None:
        data = fetch(addr)
        if data is None:
            raise ChainError(f"missing certificate {addr[:12]} (deleted or unavailable)")
        if sha256(data) != addr:
            raise ChainError(f"content of {addr[:12]} does not match its address (rewritten)")
        cert = json.loads(data)
        if cert["seq"] != expected_seq:
            raise ChainError(f"seq {cert['seq']} where {expected_seq} expected (truncated or reordered)")
        certs.append(cert)
        addr, expected_seq = cert["prev"], expected_seq - 1
    if expected_seq != -1:
        raise ChainError(f"chain ended early: {expected_seq + 1} certificate(s) missing (truncated)")
    return list(reversed(certs))


def admit(hit_metadata: Mapping | None, verified_certs: Mapping[str, dict],
          ledger: Mapping[str, tuple[str, str]]) -> dict | None:
    """Return the certified pattern event to act on, or None. Never returns content taken from Meko text.

    `ledger` maps "pattern@version" to (status, cert_hash of its ACTIVATED certificate). The memory's
    certificate must be that exact ACTIVATED certificate, so an older or VERIFIED-only certificate cannot be
    replayed to authorise a decision.
    """
    meta = hit_metadata or {}
    cert_hash = meta.get("cert_hash")
    cert = verified_certs.get(cert_hash) if cert_hash else None
    if cert is None:
        return None
    event = cert["event"]
    if event.get("type") != "ACTIVATED" or meta.get("pattern_id") != event.get("pattern_id"):
        return None
    status, ledger_cert = ledger.get(f"{event['pattern_id']}@{event['version']}", (None, None))
    if status != "ACTIVE" or ledger_cert != cert_hash:
        return None
    return event

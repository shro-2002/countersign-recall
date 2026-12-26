"""Audit chain tamper detection (item 5) and the I16 read boundary (item 6). Offline, no Meko needed."""

import json

import pytest

from countersign.audit import ChainError, Checkpoint, admit, check_head, make_cert, sha256, verify_chain

EVENTS = [
    {"type": "VERIFIED", "pattern_id": "P-17", "version": 1, "indicators": {"device_fp": "DFP-SYN-17"}},
    {"type": "ACTIVATED", "pattern_id": "P-17", "version": 1, "indicators": {"device_fp": "DFP-SYN-17"}},
    {"type": "VERIFIED", "pattern_id": "P-22", "version": 1, "indicators": {"device_fp": "DFP-SYN-22"}},
]


@pytest.fixture
def chain() -> tuple[dict[str, bytes], list[str], Checkpoint]:
    store, addrs, prev = {}, [], None
    for seq, event in enumerate(EVENTS):
        data = make_cert(seq, prev, event)
        prev = sha256(data)
        store[prev] = data
        addrs.append(prev)
    return store, addrs, Checkpoint(head=addrs[-1], length=len(addrs))


def test_reconstructs_full_history_oldest_first(chain):
    store, _, checkpoint = chain
    certs = verify_chain(checkpoint, store.get)
    assert [(c["seq"], c["event"]["type"]) for c in certs] == [(0, "VERIFIED"), (1, "ACTIVATED"), (2, "VERIFIED")]


def test_rejects_rewritten_and_relinked_head(chain):
    _, addrs, checkpoint = chain
    forged_mid = make_cert(1, addrs[0], {**EVENTS[1], "indicators": {"device_fp": "DFP-ATTACKER"}})
    forged_head = make_cert(2, sha256(forged_mid), EVENTS[2])
    with pytest.raises(ChainError, match="checkpoint head"):
        check_head(sha256(forged_head), checkpoint)


def test_rejects_altered_bytes_at_real_address(chain):
    store, addrs, checkpoint = chain
    tampered = {**store, addrs[1]: make_cert(1, addrs[0], {**EVENTS[1], "indicators": {}})}
    with pytest.raises(ChainError, match="does not match its address"):
        verify_chain(checkpoint, tampered.get)


def test_rejects_truncated_chain(chain):
    store, addrs, _ = chain
    with pytest.raises(ChainError, match="expected"):
        verify_chain(Checkpoint(head=addrs[1], length=3), store.get)


def test_rejects_deleted_certificate(chain):
    store, addrs, checkpoint = chain
    without_mid = {k: v for k, v in store.items() if k != addrs[1]}
    with pytest.raises(ChainError, match="missing certificate"):
        verify_chain(checkpoint, without_mid.get)


@pytest.mark.parametrize(
    "pattern_id, cert_index, expected",
    [
        ("P-17", 1, {"device_fp": "DFP-SYN-17"}),
        ("P-17", None, None),
        ("P-99", 1, None),
        ("P-22", 2, None),
    ],
    ids=["certified", "fake-cert", "pattern-mismatch", "retracted"],
)
def test_boundary_acts_only_on_certified_active_patterns(chain, pattern_id, cert_index, expected):
    store, addrs, checkpoint = chain
    verified = {sha256(store[a]): json.loads(store[a]) for a in addrs}
    verify_chain(checkpoint, store.get)
    cert_hash = addrs[cert_index] if cert_index is not None else "0" * 64
    ledger = {"P-17@1": ("ACTIVE", addrs[1]), "P-22@1": ("RETRACTED", addrs[2])}
    event = admit({"pattern_id": pattern_id, "cert_hash": cert_hash}, verified, ledger)
    assert (event["indicators"] if event else None) == expected


def test_boundary_rejects_untagged_extracted_memory(chain):
    store, addrs, _ = chain
    verified = {a: json.loads(store[a]) for a in addrs}
    ledger = {"P-17@1": ("ACTIVE", addrs[1])}
    assert admit(None, verified, ledger) is None
    assert admit({"meko_datapack_id": "dp"}, verified, ledger) is None


def test_boundary_rejects_replayed_verified_only_certificate(chain):
    store, addrs, _ = chain
    verified = {a: json.loads(store[a]) for a in addrs}
    ledger = {"P-17@1": ("ACTIVE", addrs[1])}
    assert admit({"pattern_id": "P-17", "cert_hash": addrs[0]}, verified, ledger) is None

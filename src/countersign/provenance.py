"""What a text is, and whether it may be written where Meko can turn it into shared memory.

Meko extracts memories from conversation turns, so a message that merely mentions a withdrawn belief can come back as a
note asserting it. Only an approved correction may name the claim's entity; everything else refers to the claim by id.
"""

import re
from enum import StrEnum

from countersign.hunt import ClaimSpec, entity_hunt, obfuscated_hunt
from countersign.world import Memory


class Provenance(StrEnum):
    ALLEGATION = "allegation"  # an incident report or withdrawn claim: untrusted
    EVIDENCE = "evidence"      # authoritative, but kept in the incident record until a correction is approved
    HYPOTHESIS = "hypothesis"  # anything an agent concluded, including its verdicts
    CORRECTION = "correction"  # a notice the independent verifier approved


# Ordinary typography in model replies; anything else outside ASCII is treated as possible obfuscation
TYPOGRAPHY = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2018": "'",
                            "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u00a0": " ", "\u202f": " "})


class UnverifiedAssertion(ValueError):
    """A text that is not an approved correction names the claim's entity; it must not reach shared memory."""


def names_entity(text: str, claim: ClaimSpec) -> bool:
    note = [Memory("text", "", text, "", False)]
    return bool(entity_hunt(note, claim) or obfuscated_hunt(note))


def _loosely(identifier: str) -> str:
    """The identifier with any short separator run between its parts (NPS 4471, nps_4471, ...)."""
    return r"[\W_]{0,3}".join(re.escape(part) for part in re.findall(r"[^\W_]+", identifier))


def shareable_reason(reason: str, claim: ClaimSpec) -> str:
    """An agent's stated reason may repeat the belief: mask the entity, or withhold the reason if masking fails.
    The full reason stays in the incident record. Whether Meko extracts memories from `reasoning` is unverified."""
    reason = reason.translate(TYPOGRAPHY)
    if not names_entity(reason, claim):
        return reason
    masked = re.sub("|".join(map(_loosely, claim.identifiers)), f"[entity of claim {claim.id}]", reason, flags=re.IGNORECASE)
    if not names_entity(masked, claim):
        return masked
    return f"withheld, because it names the entity of claim {claim.id}; see the incident record."


def require_shareable(text: str, claim: ClaimSpec, kind: Provenance) -> None:
    if kind is not Provenance.CORRECTION and names_entity(text, claim):
        raise UnverifiedAssertion(f"{kind} text names the entity of claim {claim.id}: refer to the claim by id instead")

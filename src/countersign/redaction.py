"""Credentials, e-mail addresses and card numbers are taken out of text before it is stored, shown in a report or sent on."""

import re

SECRET = re.compile(r"\b(?:sk-|nvapi-|gsk_|gh[opsur]_|github_pat_|xox[a-z]-|AKIA|AIza)[\w-]{6,}|\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+|"
                    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)|\bbearer\s+[\w.~+/=-]{8,}|"
                    r"(?<![A-Za-z])(?:password|passwd|secret(?:_access_key)?|token|api[_-]?key)[\"']?\s*[:=]\s*\S+|"
                    r"(?<=://)[^/\s:@]+:[^/\s@]+@|[\w.+-]+@[\w-]+\.[\w.]+", re.IGNORECASE)
CARD_LENGTH_DIGITS = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")


def _mask_card(match: re.Match) -> str:
    """Mask only runs that pass the Luhn check, so dates and timestamps in a reason stay readable."""
    digits = [int(c) for c in match[0] if c.isdigit()][::-1]
    luhn = sum(digits[::2]) + sum(sum(divmod(2 * d, 10)) for d in digits[1::2])
    return match[0] if luhn % 10 else "[redacted]"


def redact(text: str) -> str:
    """Remove API keys, tokens, passwords, e-mail addresses and card numbers a model may have copied from a note."""
    return CARD_LENGTH_DIGITS.sub(_mask_card, SECRET.sub("[redacted]", text))

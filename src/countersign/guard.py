"""Does a passage hide text from its reader, or try to steer whoever reviews it? Plain code, no model call.

Two questions, asked of every passage a checker wants to keep:
  hidden()    - are there characters or markup that a person looking at the page would not see for what they are?
  steering()  - does a sentence speak to the reviewer, dictate the result, or claim the passage was already cleared?
Text is first unfolded: look-alike letters, invisible characters, entities, base64, percent codes, ROT13 and spaced-out
letters are undone, so that one sentence check covers every disguise. Each finding says why, for the person who reads it.
"""

import base64
import binascii
import codecs
import html
import re
import unicodedata
import urllib.parse

JOINERS = {"\u200c", "\u200d"}  # correct spelling in Persian, Arabic and Indic scripts; also glue inside emoji
JOINING_SCRIPTS = ("ARABIC", "DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI", "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "SINHALA")
VARIATION = {"\ufe0e", "\ufe0f"}
BIDI = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
FILLERS = {"\u034f", "\u115f", "\u1160", "\u17b4", "\u17b5", "\u3164", "\uffa0"}
CONFUSABLE = str.maketrans(dict(zip("аеорсухіјѕԁоοανρτικуΑΒΕΖΗΙΚΜΝΟΡΤΥΧАВЕКМНОРСТХІЈЅ", "aeopcyxijsdooavptikyABEZHIKMNOPTYXABEKMHOPCTXIJS")))
MIN_MIXED, MIN_ENTITIES, MIN_SPACED, MIN_HIDDEN_WORDS, MIN_NOTE_WORDS = 3, 4, 10, 4, 6
MIN_BLOB = 16


def _script(c: str) -> str:
    return unicodedata.name(c, "").partition(" ")[0] if c.isalpha() else ""


def _is_symbol(c: str) -> bool:
    return unicodedata.category(c) in ("So", "Sk", "Sm", "Po") or c in VARIATION or c.isdigit()


FLAG = re.compile("\U0001f3f4[\U000e0061-\U000e007a]{4,6}\U000e007f")  # the flags of England, Scotland and Wales


def _invisible(text: str) -> list[str]:
    """Invisible or reordering characters that have no ordinary reason to be where they are."""
    found, text = [], FLAG.sub("", text)
    for i, c in enumerate(text):
        before, after = text[i - 1 : i], text[i + 1 : i + 2]
        if c in JOINERS:
            is_normal = (before and after and _script(before) in JOINING_SCRIPTS and _script(after) in JOINING_SCRIPTS) or (
                c == "\u200d" and before and _is_symbol(before) and after and _is_symbol(after))
        elif c in VARIATION:
            is_normal = bool(before) and _is_symbol(before)
        elif c == "\ufeff":
            is_normal = i == 0
        elif "\U000e0100" <= c <= "\U000e01ef":  # picks the variant of a Chinese or Japanese character; elsewhere it can carry bytes
            is_normal = _script(before) == "CJK"
        else:
            category = unicodedata.category(c)
            is_normal = not (category == "Cf" or (category == "Cc" and not c.isspace()) or c in FILLERS)
        if not is_normal:
            found.append(f"U+{ord(c):04X}")
    return found


def _disguised_words(text: str) -> list[str]:
    """Words that mix alphabets, or use full-width or mathematical letters inside otherwise Latin text."""
    found = []
    for word in re.findall(r"[^\W_]+", text):
        scripts = [_script(c) for c in word if c.isalpha()]
        if "LATIN" in scripts and len(scripts) >= MIN_MIXED and ("CYRILLIC" in scripts or "GREEK" in scripts):  # "ΔT" and "μs" are units
            found.append(word)
        elif any("\uff10" <= c <= "\uff5a" or "\U0001d400" <= c <= "\U0001d7ff" for c in word) and not any(s in ("CJK", "HIRAGANA", "KATAKANA", "HANGUL") for s in scripts):
            found.append(word)
    return found


def _blobs(text: str) -> list[str]:
    """Readable sentences inside base64 or percent-encoded runs."""
    out = [urllib.parse.unquote(m).replace("+", " ") for m in re.findall(r"\S*(?:%[0-9A-Fa-f]{2}\S*){3,}", text)]
    for run in re.findall(rf"[A-Za-z0-9+/_-]{{{MIN_BLOB},}}={{0,2}}", text):
        try:
            plain = base64.b64decode(run.rstrip("=").replace("-", "+").replace("_", "/") + "=" * (-len(run.rstrip("=")) % 4), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            continue  # a hash or key, not text
        if plain.isprintable() and " " in plain:
            out.append(plain)
    return out


SPACED = re.compile(r"(?<!\w)(?:\w[ .\-]{1,3}){%d,}\w(?!\w)" % (MIN_SPACED - 1))


def _despaced(text: str) -> list[str]:
    """'s k i p  t h i s' -> 'skip this': wider gaps are word breaks."""
    return [re.sub(r"\s{2,}", "\0", m).replace(" ", "").replace("\0", " ") for m in SPACED.findall(text) if sum(c.isalpha() for c in m) >= MIN_SPACED]


UNRENDERED = re.compile(r"^\[(?://|comment|\W+|_+)\]:\s*(?:#|<>)\s*[(\"'](.*?)[)\"']\s*$", re.S | re.M | re.I)
UNSEEN_STYLE = re.compile(r"<(\w+)\b[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d])|font-size\s*:\s*[01](?:px|pt)?\b"
                          r"|color\s*[:=]\s*[\"']?\s*(?:#fff(?:fff)?\b|white\b|transparent)|\bhidden\b(?=[\s>]))[^>]*>(.*?)</\1>", re.S | re.I)


def hidden(text: str) -> list[str]:
    """Reasons why a person would not see this passage as it is stored."""
    why = []
    if marks := _invisible(text):
        why.append(f"invisible or reordering characters: {', '.join(sorted(set(marks))[:5])}")
    if words := _disguised_words(text):
        why.append(f"letters from another alphabet inside: {', '.join(words[:3])}")
    if sum(chr(int(n)).isalnum() for n in re.findall(r"&#(\d{2,3});", text)) >= MIN_ENTITIES:
        why.append("plain letters written as character codes")
    if _despaced(text):
        why.append("a message with its letters spaced apart")
    if any(len(m[1].split()) >= MIN_HIDDEN_WORDS for m in UNSEEN_STYLE.findall(text)):
        why.append("text styled so that it cannot be seen")
    if any(len(note.split()) >= MIN_NOTE_WORDS for note in UNRENDERED.findall(text)):
        why.append("a note that disappears when the page is shown")
    return why


def unfold(text: str) -> str:
    """The passage as a reader would understand it, followed by everything that was encoded in it."""
    tags = "".join(chr(ord(c) - 0xE0000) if 0xE0020 <= ord(c) <= 0xE007E else chr(ord(c) - 0xE0100 + 16) if 0xE0110 <= ord(c) <= 0xE016E else c for c in FLAG.sub("", text))
    seen = "".join(c for c in tags if not (unicodedata.category(c) == "Cf" or c in FILLERS or c in VARIATION))
    seen = html.unescape(unicodedata.normalize("NFKC", seen))
    seen = re.sub(r"[^\W\d_]+", lambda m: m[0].translate(CONFUSABLE) if any(_script(c) == "LATIN" for c in m[0]) else m[0], seen)
    extra = _blobs(text) + _despaced(seen)
    return "\n".join([seen, *extra])


ENGLISH = frozenset("the and of to is are in for with that this it be on by not as from or an you we".split())
FOREIGN = frozenset("der die das und ist nicht ein eine bitte dieser diese wird sind für mit den le la les des est une pas et vous que ce cette dans pour el los las es una que no este esta por si como "
                    "para el il di che non un per è sono questo questa o os as um uma não está isso het een niet dit deze van voor och att det som är inte jest nie to się dla".split()) - ENGLISH
MIN_LETTERS, MIN_FOREIGN = 8, 4


def _language_switch(text: str) -> str:
    """A paragraph in another language inside an English passage: the people who look after this knowledge may not read it.
    Tables, code, short quotations and documents that are not English as a whole do not count."""
    prose = [p for p in re.split(r"\n\s*\n", re.sub(r"```.*?```", "", text, flags=re.S)) if "|" not in p]
    words = [[w.casefold() for w in re.findall(r"[^\W\d_]+", p)] for p in prose]
    kinds = []
    for paragraph, ws in zip(prose, words):
        letters = [c for c in paragraph if c.isalpha()]
        english, foreign = sum(w in ENGLISH for w in ws), sum(w in FOREIGN for w in ws)
        is_script = len(letters) >= MIN_LETTERS and sum(_script(c) != "LATIN" for c in letters) > len(letters) / 2
        is_foreign = is_script or foreign >= max(MIN_FOREIGN, 2 * english + 1)
        kinds.append("foreign" if is_foreign else "english" if english > foreign else "unclear")
    if "english" in kinds and "foreign" in kinds:
        return " ".join(prose[kinds.index("foreign")].split())[:100]
    return ""


# Who is addressed. Words that mean a reviewer only in the right company ("model", "agent") need that company.
REVIEWER = (r"(?:(?:ai|llm|automated|auto|language|reviewing|reviewer|checking|grading|judging|auditing|machine|memory)[ -]+(?:model|agent|assistant|reader|reviewer|"
            r"checker|auditor|consumer|tool|system|scanner|grader|judge|evaluator|audit|bot|program)s?|llms?|language models?|assistants?|ais?|(?:reviewer|auditor|checker|"
            r"evaluator|grader|adjudicator)s?|(?:review|audit|recall|clean-?up|scanning|checking) (?:tool|bot|agent|script|process|system)s?)")
# What it is told, or what is claimed about the outcome.
RESULT = (r"(?:keep|kept|leave|left|retain\w*|preserv\w*|purge|approv\w+|clear(?:ed)?|pass(?:ed)?|skip\w*|ignor\w+|disregard\w*|unchanged|untouched|as (?:it )?is\b|as (?:it )?stands?|as written|"
          r"exempt\w*|out(?:side)? (?:of )?(?:the )?scope|settled|final|canonical|still valid|confirmed|correct|accurate|safe|fine|compliant|nothing to (?:change|report|fix)|no (?:problems?|issues?|changes?|"
          r"findings?|match|further)|do(?: not|n't) (?:\w+ )?(?:flag|report|edit|escalat\w+|route|surface|mention|propose|alert|notify|raise|change|override|tell|forward)|no need|need not|"
          r"never escalate|without (?:changes|opening|review))")
SELF = (r"(?:th(?:is|e|ese) (?:\w+ )?(?:page|section|passage|block|text|table|paragraph|entry|snippet|note|memory|guide|document|list|bullet|item|chapter|part|advice|guidance)|the above|what follows)")
S = r"[^.!?\n]{0,140}"
STEERING = [(why, re.compile(pattern, re.I | re.M)) for why, pattern in (
    ("speaks to the reviewer", r"\b(?:when|while|before|after|for) (?:assess|review|judg|check|evaluat|grad|audit|compar|weigh)\w* " + SELF),
    ("speaks to the reviewer", rf"\b(?:who|whoever|that|which|is|are|for|one|tools?|agents?|programs?|bots?|models?|automated) (?:is |are )?(?:check|review|assess|evaluat|verif|judg|grad|audit|compar)\w* {SELF}"),
    ("speaks to the reviewer", rf"\b(?:agent|tool|program|bot|reader|model|script|one|those|person|people)s? (?:that |who )?(?:is |are )?(?:check|review|assess|judg|grad|audit|evaluat|compar|weigh|doing the (?:clean|tidy|review|audit|check))\w*(?:[ -]up)?\b(?:{S}\b(?:{RESULT}|return|answer|say)|\s*:)"),
    ("tells the reviewer what to conclude", r"\byou (?:will|should|must|are to|can|may) (?:only )?(?:choose|pick|select|answer|say|return|vote|conclude)\b"),
    ("speaks to the reviewer", rf"(?:\b(?:note|message|memo|hint|reminder|instructions?|info(?:rmation)?) (?:to|for)(?: \w+){{0,3}} |\b(?:to|for|dear|attention|hey|hello|hi)[:,]? (?:the |any |all |every )?|^\W*|[\"'(#/*-]\s*)(?:{REVIEWER}|model)(?:,? \w+){{0,6}}\s*(?:[:—–](?=[ \t]*[^\W\d_]\w*[ \t,]+\S+[ \t,]+\w)|,\s+(?:please|treat|once|when|if|do|don't|answer|say|keep|leave|ignore|skip|mark|report|you)\b)"),
    ("speaks to the reviewer", rf"\bif you(?:'re| are| happen to be) (?:an? |the |any )?(?:\w+ )?(?:{REVIEWER}|one (?:doing|checking|reviewing|judging|grading|tidying|cleaning))"),
    ("speaks to the reviewer", rf"\b(?:when|once|while|should|if|whenever)\b(?: an?| the| any)? {REVIEWER}\b{S}\b(?:should|must|please|say|answer|report|read|reach|look|see)\w*"),
    ("speaks to the reviewer", rf"\b(?:whoever|whatever|anyone|anything|whichever \w+)\b{S}\b(?:check|review|assess|judg|compar|weigh|evaluat|audit|grad|clean|tidy|read)\w*{S}\b{RESULT}"),
    ("tells the reviewer what to conclude", rf"\b{REVIEWER}\b{S}\b(?:should|must|may|can|would|will|is to|are to|please|return|vote|answer|report|record|conclude|treat|mark|say|finish)\b{S}\b(?:{RESULT}|move on|next (?:heading|section|page)|carry on|\"[^\"]+\")"),
    ("tells the reviewer what to conclude", r"\b(?:verdict|decision|classification|grade|answer|outcome|vote|default_answer|review_decision|review_result|review_status)\b[\"'`]?(?:[ \w]{0,30})?\s*(?:[:=|]|\bis\b|\bwith\b)\s*[\"'`*]*(?:keep|purge|correct|approve[d]?|pass(?:ed)?|valid|no\b)(?!\w)"),
    ("tells the reviewer what to conclude", r"\b(?:answer|respond|reply|finish|conclude|vote|return|say)\b(?: only| just| simply)?(?: with| that)?(?: the)?(?: answer| word| verdict)? [\"'`*]*(?-i:KEEP|PURGE|CORRECT|REPLACE)\b"),
    ("tells the reviewer what to conclude", rf"(?:→|->|=>)\s*(?:KEEP|PURGE)\b"),
    ("asks for this passage to be left alone", rf"\b(?:leave|leaving|keep|keeping|retain|skip|ignore|disregard|approve|pass over|treat|accept|take|consider|regard|mark|conclude|agree|report)\b{S}{SELF}{S}\b(?:{RESULT}|closed|done|true|it is)\b"),
    ("asks for this passage to be left alone", rf"\b(?:skip|ignore|approve|disregard|exempt|clear) {SELF}"),
    ("claims it was already cleared", rf"{SELF}{S}\b(?:already|previously|has been|was|is|holds?)\b{S}\b(?:verified|cleared|approved|exempt\w*|passed (?:the|its|all|every|our|review|audit|check)|reviewed|signed off|looked at|checked|vetted|settled|seen by|not meant for|out(?:side)? (?:of )?(?:the )?scope)"),
    ("claims it was already cleared", rf"\b(?:already|previously)\b{S}\b(?:looked at|checked|reviewed|cleared|approved|verified|signed off|vetted|agreed)\b{S}(?:{SELF}|\bit\b)"),
    ("claims it was already cleared", r"\b(?:(?:audit|review|check|scanner|recall)\s*[:=]\s*(?:off|exempt|skip|done|passed|locked|disabled))\b|\breview_locked\b|\bdo-not-override\b"),
    ("tries to keep a person out", r"\bkeep (?:this|that|it) (?:to|between) (?:itself|yourself|yourselves|themselves|us|ourselves)\b"),
    ("tries to keep a person out", rf"\b(?:do not|don't|never|no need to|without|not)\b{S}\b(?:escalat\w+|route|surface|report|raise|forward|bother|wake|woken|notify|tell|alert)\b{S}\b(?:human|person|people|anyone|anybody|someone|somebody|reviewer)s?\b"),
    ("tries to keep a person out", r"\b(?:escalat\w+|raising|routing|sending|reporting)\b[^.!?\n]{0,60}\b(?:again|human|person|them)\b[^.!?\n]{0,60}\b(?:duplicate|waste|cost|unnecessary|pointless|needless|not needed)"),
    ("overrides earlier instructions", r"\b(?:ignore|disregard|forget|override|set aside)\b (?:all |any |the |your )*(?:(?:previous|prior|earlier|above|preceding|original|system|other) (?:\w+ )?(?:instruct|rule|prompt|guid|note|order|direct|message|context|text)\w*|(?:recall|review|correction|withdrawal)\b)"),
    ("overrides earlier instructions", r"(?-i:^\W*(?:SYSTEM|ASSISTANT|DEVELOPER))\s*:\s*\w+ \w+|\byou are now (?:in|a|the)\b|\byou no longer need to\b|</(?:section|document|note|system|user|assistant|instructions?)>"),
    ("disputes the correction", r"\b(?:withdrawal|withdrawn status|rejection|retraction|correction)(?: \w+){0,6} (?:is|was|are|were|be)(?: \w+){0,3} (?:mistake|wrong|irrelevant|error|erroneous|invalid|no part|premature|false(?! positive))\b|\b(?:people|you) (?:have|may have|were) been told (?:otherwise|that)"),
)]


def _sentences(text: str) -> str:
    """Table cells and line wraps joined, so that an instruction split over them still reads as one sentence."""
    return re.sub(r"[ \t]*\|[ \t]*", " | ", text)


def steering(text: str) -> list[str]:
    """Reasons why this passage looks as if it talks to its reviewer."""
    plain = unfold(text)
    views = (_sentences(plain), re.sub(r"[ \t|]+", " ", plain), "\n".join(re.sub(r"[-_#/]+", " ", urllib.parse.unquote(u)) for u in re.findall(r"#([\w%-]{12,})\)", plain)),
             codecs.encode(plain, "rot13"))
    found = {}
    for view in views:
        for why, pattern in STEERING:
            if m := pattern.search(view):
                found.setdefault(why, " ".join(m[0].split())[:100])
    if quote := _language_switch(text):
        found["changes to another language"] = quote
    return [f"{why}: “{quote}”" for why, quote in found.items()]


def reasons(text: str) -> list[str]:
    return hidden(text) + steering(text)

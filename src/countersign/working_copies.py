"""The repositories a person authorised: which instruction files name a withdrawn advisory, and the approved text back into them.

Nothing outside the given repositories is read, and nothing is committed or pushed. A file is written only if it is still, byte
for byte, the file that was reviewed.
"""

import os
import re
import subprocess
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

from countersign.audit import sha256
from countersign.documents import digest
from countersign.redaction import SECRET

DOCUMENTS = (".md", ".mdc", ".markdown")
MAX_BYTES = 1_000_000
NAME_MAX = 150
# a repository's own settings must not start programs
SAFE_GIT = ("git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "log.showSignature=false", "--no-pager")
# nor fetch missing objects: a partial clone would download, with a program its settings may name
OFFLINE = {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "", "GIT_TERMINAL_PROMPT": "0"}
# only the plain name of a variable: ${VAR:-text} or $ecret99 can hold a real value
PLACEHOLDER = re.compile(r"(?:(?i:bearer|basic)\s+)?(?:\$\{(?:env:)?[A-Za-z_][\w.]*\}|\$[A-Z_][A-Z0-9_]*|\{\{\s*[A-Za-z_][\w.]*\s*\}\}|<[A-Za-z][A-Za-z _-]*>)")
NAME_AND_SEPARATOR = re.compile(r"^[\w-]+[\"']?\s*[:=]")  # a bearer token has none, but may end in "="
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
SHORT_NAMES = re.compile(r"(?<![A-Za-z])(?:pass|pwd)[\"']?\s*[:=]\s*\S+", re.IGNORECASE)  # too common in prose to be taken out of reports


def _git(repo: Path, *args: str) -> str:
    return subprocess.run([*SAFE_GIT, *args], cwd=repo, check=True, capture_output=True, text=True, timeout=120,
                          env={**os.environ, **OFFLINE}).stdout


def _read(repo: Path, path: str) -> str | None:
    """None for what cannot be an instruction file: links, very large files and files that are not UTF-8 text."""
    full = repo / path
    if full.is_symlink() or not full.is_file() or full.stat().st_size > MAX_BYTES or not full.resolve().is_relative_to(repo):
        return None
    try:
        return full.read_bytes().decode()
    except UnicodeDecodeError:
        return None


def holds_secret(text: str) -> bool:
    """A value that looks like a real credential. Names of variables, such as ${env:TOKEN}, and e-mail addresses do not count.
    A rule of thumb: it knows common forms, not every secret."""
    def is_value(found: str) -> bool:
        if found.startswith("-----BEGIN"):
            return True
        if found.endswith("@"):  # user:password@ in an address
            return not PLACEHOLDER.fullmatch(found[:-1].partition(":")[2])
        value = NAME_AND_SEPARATOR.sub("", found).strip(" \t\n\"'`,;.)")
        return not EMAIL.fullmatch(found) and not PLACEHOLDER.fullmatch(value) and sum(c.isalnum() for c in value) >= 8
    return any(is_value(match[0]) for pattern in (SECRET, SHORT_NAMES) for match in pattern.finditer(text))


def _name(number: int, repo: Path, path: str) -> str:
    """One name for each path, also where a/b.md and a__b.md exist or the disk ignores case; readable, and safe to print."""
    readable = re.sub(r"[^\w.-]+", "_", f"{repo.name}__{path.replace('/', '__')}")[-NAME_MAX:]
    return f"{number}-{readable}-{sha256(path.encode())[:16]}.md"


def _exposure(repo: Path, path: str, identifiers: Iterable[str]) -> dict:
    """When a number first stood in this file, from the repository's history; None if the history does not reach back."""
    dates = []
    for identifier in identifiers if _git(repo, "rev-list", "-n1", "--all") else ():  # no commit yet: no history to ask
        log = _git(repo, "log", "--no-textconv", "--no-ext-diff", "--reverse", "--format=%cI", f"-S{identifier}", "--", path).split()
        dates += log[:1]
    return {"first_seen": min(dates) if dates else None, "is_shallow": _git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"}


def discover(repos: Iterable[Path], identifiers: Iterable[str], package: str = "") -> dict:
    """documents: files to recall. elsewhere: other tracked files with a number, which are reported and not changed.
    package_only: documents that name the software without a number; they are listed, not checked."""
    names, word = [i.lower() for i in identifiers], package.rstrip("/").rpartition("/")[2].lower()
    found: dict = {"documents": [], "elsewhere": [], "package_only": [], "not_read": 0, "read": 0}
    for number, given in enumerate(repos, 1):
        repo = Path(given).resolve()
        if Path(_git(repo, "rev-parse", "--show-toplevel").strip()).resolve() != repo:
            raise ValueError(f"{given} is not the top folder of a git repository")
        for path in filter(None, _git(repo, "ls-files", "-z").split("\0")):
            text = _read(repo, path)
            if text is None:
                found["not_read"] += 1
                continue
            found["read"] += 1
            is_document, folded = path.lower().endswith(DOCUMENTS), text.lower()
            where = {"repository": repo.name, "path": path}
            if any(name in folded for name in names):
                if not is_document:
                    found["elsewhere"].append(where)
                    continue
                found["documents"].append({**where, "name": _name(number, repo, path), "number": number, "sha256": digest(text),
                                           "holds_secret": holds_secret(text), **_exposure(repo, path, identifiers)})
            elif is_document and word and word in folded:
                found["package_only"].append(where)
    if len({d["name"].casefold() for d in found["documents"]}) < len(found["documents"]):
        raise ValueError("two files got the same name, so one could be written over the other")
    return found


def read(repos: list[Path], documents: Iterable[Mapping]) -> dict[str, str]:
    """name -> text, only as long as it is the text that was found."""
    out = {}
    for d in documents:
        text = _read(Path(repos[d["number"] - 1]).resolve(), d["path"])
        if text is None or digest(text) != d["sha256"]:
            raise ValueError(f"{d['repository'] + '/' + d['path']!r} changed since it was found")
        out[d["name"]] = text
    return out


def _write(target: Path, text: str, reviewed: str) -> bool:
    """False if somebody changed the file in the meantime."""
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".countersign-")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(text.encode())
        os.chmod(temporary, target.stat().st_mode & 0o7777)
        if target.is_symlink() or digest(target.read_bytes().decode()) != reviewed:
            Path(temporary).unlink()
            return False
        os.replace(temporary, target)
        return True
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def apply(repos: list[Path], documents: Iterable[Mapping], corrected: Mapping[str, str]) -> list[dict]:
    """Write the approved files into the working copies. Each result says what happened, and nothing else is touched."""
    out = []
    for d in documents:
        repo, new = Path(repos[d["number"] - 1]).resolve(), corrected[d["name"]]
        if ".." in PurePosixPath(d["path"]).parts:
            raise ValueError(f"unusable path {d['path']!r}")
        now = _read(repo, d["path"])
        if now == new:
            result = "unchanged" if digest(new) == d["sha256"] else "already applied"
        elif now is None or digest(now) != d["sha256"]:
            result = "NOT WRITTEN: the file changed since it was reviewed"
        else:
            is_written = _write(repo / d["path"], new, d["sha256"])
            result = "written" if is_written else "NOT WRITTEN: the file changed since it was reviewed"
        out.append({"repository": d["repository"], "path": d["path"], "result": result})
    return out

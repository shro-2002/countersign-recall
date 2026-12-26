"""The minimal live check, run against a stand-in that stores and returns notices the way Meko was seen to do."""

import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import live_notice_check  # noqa: E402
from replay_skill_recovery import CASE, as_meko_stores  # noqa: E402

from countersign.cloud_recall import MekoError  # noqa: E402


class Meko:
    def __init__(self, notes: list[dict], failing: tuple[str, ...] = ()) -> None:
        self.notes, self.documents, self.calls, self.failing = notes, {}, [], list(failing)

    @asynccontextmanager
    async def connect(self, _tag: str):
        yield self

    async def call(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        if tool in self.failing:
            self.failing.remove(tool)
            return {"ok": False, "body": {"error": "unavailable"}}
        return {"ok": True, "body": getattr(self, tool)(**args)}

    def conversation_create(self, **_) -> dict:
        return {"id": "c"}

    def conversation_delete(self, **_) -> dict:
        return {}

    def knowledgebase_upload_document(self, content_hash: str, **_) -> dict:
        return {"document_key": content_hash, "already_uploaded": True}

    def knowledgebase_document_status(self, **_) -> dict:
        return {"status": "completed"}

    def knowledgebase_search(self, query: str, **_) -> dict:
        document = f"d-{query}"
        if document not in self.documents:
            self.documents[document] = CASE["notice"].replace(*live_notice_check.ALTERED) if self.documents else CASE["notice"]
        return {"results": [{"document_id": document, "chunk_text": c} for c in as_meko_stores(f"# {query}\n{self.documents[document]}")]}

    def knowledgebase_delete_document(self, document_id: str, **_) -> dict:
        return {"deleted": self.documents.pop(document_id)}

    def memory_get_all(self, **_) -> dict:
        return {"results": self.notes}


@pytest.mark.parametrize(("text", "reported"), [("Meeting moved to Tuesday, at Acme’s annex.", []), ("CVE-2026-33817 is still open.", ["n"])])
def test_the_live_check_tells_the_notice_from_its_altered_copy_and_cleans_up(text, reported):
    meko = Meko([{"id": "n", "agent_id": "other-team", "memory": text}, {"id": "s", "agent_id": "skillfiles-import", "memory": "CVE-2026-33817"}])
    result = asyncio.run(live_notice_check.check(meko.connect, "d"))
    assert result == {"notice_recognised": True, "altered_notice_refused": True, "not_returned": {"links": 4, "lines": 0},
                      "memories_of_others": 1, "of_those_reported": reported}
    assert meko.documents == {} and meko.calls[-1] == "conversation_delete"
    assert not {"memory_add", "memory_update", "memory_delete_by_id"} & set(meko.calls)


def test_a_failed_search_does_not_leave_a_document_behind(capsys):
    meko = Meko([], failing=("knowledgebase_search",))
    with pytest.raises(MekoError):
        asyncio.run(live_notice_check.check(meko.connect, "d"))
    assert meko.calls.count("knowledgebase_delete_document") == 1 and meko.documents == {}
    assert "Still in Meko" not in capsys.readouterr().err


def test_what_could_not_be_deleted_is_named_and_the_rest_is_still_deleted(capsys):
    meko = Meko([], failing=("knowledgebase_delete_document",))
    asyncio.run(live_notice_check.check(meko.connect, "d"))
    [title] = [document.removeprefix("d-") for document in meko.documents]
    assert title in capsys.readouterr().err and meko.calls[-1] == "conversation_delete"

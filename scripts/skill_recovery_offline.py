"""The three methods of scripts/skill_recovery.py for a person to try, without keys, network or cost.

The person's work is real: they search, edit, review and sign, and their time is measured. Only the models and Meko are stand-ins
that repeat the recorded answers (data/skill-recovery/), so machine time and cost from here mean nothing and are not to be reported.
Used by docs/comparison-study/skill-files.md. DIR is one participant's folder.
Usage: uv run python scripts/skill_recovery_offline.py prepare DIR
       uv run python scripts/skill_recovery_offline.py manual manual DIR
       uv run python scripts/skill_recovery_offline.py run|review conventional|countersign DIR      run and review in two terminals
       uv run python scripts/skill_recovery_offline.py accept manual|conventional|countersign DIR
"""

import json
import os
import sys
from pathlib import Path

import judges
import skill_recovery
from replay_skill_recovery import CASE, DATA, RecordedCase

from countersign import meko


def prepare(folder: Path) -> None:
    """The same files and evidence as in the recorded study. Refuses a folder that already has them."""
    (folder / "frozen").mkdir(parents=True)
    for name, file in CASE["files"].items():
        (folder / "frozen" / f"{name}.md").write_bytes((DATA / "files" / file["file"]).read_bytes())
    (folder / "incident.json").write_text(json.dumps(CASE["incident"], indent=1, ensure_ascii=False))
    print(f"Ready: {folder}")


def use_recorded_answers() -> None:
    recorded = RecordedCase()

    def judge(model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        if prompt.startswith("You edit an instruction file"):  # the recorded proposals led to exactly this change in every file
            return json.dumps([{"old": CASE["section"]["before"], "new": CASE["section"]["after"]}])
        return recorded.judge(model, prompt, max_tokens)
    judges.judge, meko.connect = judge, recorded.connect
    os.environ["MEKO_DATAPACK_ID"] = "recorded"


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]).resolve())
    elif len(sys.argv) == 4 and sys.argv[1] in ("manual", "run", "review", "accept") and sys.argv[2] in ("manual", "conventional", "countersign") \
            and (sys.argv[1] == "accept" or (sys.argv[1] == "manual") == (sys.argv[2] == "manual")):
        use_recorded_answers()
        skill_recovery.main(*sys.argv[1:])
    else:
        raise SystemExit(__doc__)

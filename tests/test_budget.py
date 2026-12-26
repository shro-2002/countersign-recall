"""The spending limit holds for calls that are under way, not only for those already booked (offline, a stand-in for the API)."""

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import judges  # noqa: E402

MODEL = "claude-sonnet-5-6"
ROOM = 2000  # what judge() adds for the model's reasoning
WORST = judges.most_it_can_cost(MODEL, "question", 1000 + ROOM)


class Api:
    """Every call costs all the output it may use. Counts how many ran at once."""

    def __init__(self, error: Exception | None = None) -> None:
        self.calls, self.running, self.at_once, self.error, self.lock = 0, 0, 0, error, threading.Lock()
        self.messages = self

    def create(self, max_tokens: int, **_) -> SimpleNamespace:
        with self.lock:
            self.calls, self.running = self.calls + 1, self.running + 1
            self.at_once = max(self.at_once, self.running)
        time.sleep(0.02)
        with self.lock:
            self.running -= 1
        if self.error:
            raise self.error
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=8, output_tokens=max_tokens), stop_reason="end_turn", content=[])


@pytest.fixture
def limit(tmp_path, monkeypatch):
    def use(api: Api, budget: float) -> Api:
        (tmp_path / "spend.json").write_text('{"spent_usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "by_model": {}}')
        for name, value in {"LEDGER": tmp_path / "spend.json", "BUDGET_USD": budget, "CHECKPOINT_USD": budget, "_client": api}.items():
            monkeypatch.setattr(judges, name, value)
        return api
    return use


def ask(_=None) -> str:
    try:
        return judges.judge(MODEL, "question", 1000)
    except RuntimeError as e:
        return str(e)


def test_eight_calls_at_once_cannot_pass_the_limit(limit):
    api = limit(Api(), WORST * 3.5)
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(ask, range(8)))
    assert api.calls == 3 and judges.spent() <= WORST * 3.5
    assert sum("budget" in a for a in answers) == 5


def test_calls_still_run_side_by_side_when_the_limit_allows_it(limit):
    api = limit(Api(), WORST * 100)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(ask, range(8)))
    assert api.calls == 8 and api.at_once > 1


def test_a_call_whose_answer_was_lost_is_booked_with_the_most_it_can_have_cost(limit):
    limit(Api(anthropic.APIConnectionError(request=SimpleNamespace())), 1.0)
    with pytest.raises(anthropic.APIConnectionError):
        judges.judge(MODEL, "question", 1000)
    assert judges.spent() == pytest.approx(WORST, abs=1e-6)

"""Content blocks share one response's usage but may each carry tools."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from cc_usagemonitor import paths
from cc_usagemonitor.aggregator import Aggregator
from cc_usagemonitor.parser import parse_session_line
from cc_usagemonitor.pricing import PricingTable


def _block(request: str | None, session: str = "s", tool: str = "Read") -> str:
    line = {
        "type": "assistant",
        "sessionId": session,
        "message": {
            "model": "claude-opus-4-7",
            "content": [{"type": "tool_use", "name": tool}],
            "usage": {
                "input_tokens": 10,
                "output_tokens": 4,
                "cache_read_input_tokens": 20,
            },
        },
    }
    if request is not None:
        line["requestId"] = request
    return json.dumps(line)


def test_ingest_repeated_blocks_counts_one_response_per_session() -> None:
    agg = Aggregator(PricingTable())
    for request in ("a", "b", "a"):
        agg.ingest(parse_session_line(_block(request), "project"))
    agg.ingest(parse_session_line(_block("a", session="other"), "project"))

    session = agg.sessions["s"]
    assert session.sums_main.turns == 2
    assert session.by_model["claude-opus-4-7"].total_tokens == 68
    assert agg.sessions["other"].sums.turns == 1
    assert agg.total_sums().total_tokens == 102
    assert agg.sums_in_window(timedelta(hours=1)).turns == 3
    assert len(agg.recent_usage) == 3


def test_session_split_blocks_keep_tools_but_charge_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "PROJECTS_DIR", tmp_path)
    agg = Aggregator(PricingTable())
    path = tmp_path / "project" / "s.jsonl"
    path.parent.mkdir()
    for tool in ("Read", "Write"):
        block = _block("a", tool=tool)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(block + "\n")
        agg.ingest(parse_session_line(block, "project"))
        assert agg.count_tools_in_session("s")[tool] == 1

    turns = agg.load_full_session_turns("s")
    assert len(turns) == 1
    assert agg.total_sums().cost_usd == turns[0][2] > 0


def test_ingest_legacy_records_and_snapshot_restore_preserve_counts() -> None:
    agg = Aggregator(PricingTable())
    for request in (None, None, "", "", "a"):
        agg.ingest(parse_session_line(_block(request), "project"))
    restored = Aggregator(PricingTable())
    restored.restore(agg.snapshot())
    restored.ingest(parse_session_line(_block("a"), "project"))
    assert restored.total_sums().turns == 5
    restored.reset_state()
    restored.ingest(parse_session_line(_block("a"), "project"))
    assert restored.total_sums().turns == 1

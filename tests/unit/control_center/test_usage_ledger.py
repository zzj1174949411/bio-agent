from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from bioagent.control_center.usage import PriceInput, UsageStore, normalize_usage


def model():
    return dict(
        profile_id=str(uuid4()),
        provider="deepseek",
        model="test",
        base_url="https://api.test",
        revision=1,
    )


def test_cached_input_is_subset_and_reasoning_is_not_added_twice():
    result = normalize_usage(
        {
            "input_tokens": 100,
            "output_tokens": 20,
            "total_tokens": 120,
            "input_token_details": {"cache_read": 40},
            "output_token_details": {"reasoning": 10},
        }
    )
    assert result == {
        "input_tokens": 100,
        "output_tokens": 20,
        "total_tokens": 120,
        "cached_input_tokens": 40,
    }
    assert normalize_usage({"input_tokens": True, "output_tokens": 3})["total_tokens"] is None
    assert (
        normalize_usage({"input_tokens": 5, "output_tokens": 3, "total_tokens": 9})["total_tokens"]
        is None
    )


def test_price_version_is_locked_at_start_and_end_is_idempotent(tmp_path):
    with UsageStore(tmp_path / "usage.sqlite") as store:
        snapshot = model()
        p1 = store.add_price(
            PriceInput(
                **snapshot,
                input_per_million="10",
                output_per_million="20",
                cached_per_million="1",
                currency="CNY",
            )
        )
        identity = str(uuid4())
        store.start(identity, snapshot, source="rag_ask", task_id=str(uuid4()))
        store.add_price(
            PriceInput(
                **snapshot, input_per_million="100", output_per_million="200", currency="USD"
            )
        )
        store.finish(
            identity,
            status="SUCCEEDED",
            usage={
                "input_tokens": 100,
                "output_tokens": 20,
                "total_tokens": 120,
                "input_token_details": {"cache_read": 40},
            },
        )
        store.finish(identity, status="FAILED", usage=None)
        page = store.query()
        row = page["items"][0]
        assert row["price_id"] == p1["id"] and row["cost"] == "0.00104"
        assert row["currency"] == "CNY" and row["status"] == "SUCCEEDED"
        assert page["summary"]["total_tokens"] == 120
        assert page["summary"]["costs"] == {"CNY": "0.00104"}
        assert page["summary"]["unknown_usage"] == 0


def test_unknown_usage_cost_and_recovery_are_not_zero(tmp_path):
    path = tmp_path / "usage.sqlite"
    snapshot = model()
    with UsageStore(path) as store:
        first, second = str(uuid4()), str(uuid4())
        store.start(first, snapshot, source="agent_chat")
        store.finish(first, status="FAILED", usage=None)
        store.start(second, snapshot, source="wiki")
    with UsageStore(path) as store:
        page = store.query()
        assert {r["status"] for r in page["items"]} == {"FAILED", "INTERRUPTED"}
        assert all(r["cost"] is None for r in page["items"])
        assert page["summary"]["total_tokens"] is None
        assert page["summary"]["unknown_usage"] == 2
        assert page["summary"]["unknown_cost"] == 2
        assert page["summary"]["costs"] == {}


def test_filters_summary_and_pages_share_denominator(tmp_path):
    with UsageStore(tmp_path / "u.sqlite") as store:
        snapshot = model()
        for source in ("agent_chat", "rag_ask", "rag_ask"):
            identity = str(uuid4())
            store.start(identity, snapshot, source=source)
            store.finish(
                identity,
                status="SUCCEEDED",
                usage={"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
            )
        page = store.query(source="rag_ask", limit=1)
        assert page["total"] == 2 and len(page["items"]) == 1
        assert page["summary"]["total_tokens"] == 10
        assert store.query(source="wiki")["total"] == 0
        assert store.query(since=datetime.now(UTC) + timedelta(days=1))["total"] == 0


def test_prices_reject_nonfinite_negative_extra_fields():
    for value in ("NaN", "Infinity", "-1"):
        with pytest.raises(ValueError):
            PriceInput(**model(), input_per_million=value, output_per_million="1", currency="CNY")


def test_unknown_cache_breakdown_never_assumes_discount_and_zero_is_explicit(tmp_path):
    with UsageStore(tmp_path / "u.sqlite") as store:
        snapshot = model()
        store.add_price(
            PriceInput(
                **snapshot,
                currency="CNY",
                input_per_million="2",
                output_per_million="3",
                cached_per_million="0",
            )
        )
        unknown, known = str(uuid4()), str(uuid4())
        store.start(unknown, snapshot, source="wiki")
        store.finish(
            unknown,
            status="SUCCEEDED",
            usage={"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
        )
        assert store.query()["items"][0]["cost"] is None
        store.start(known, snapshot, source="wiki")
        store.finish(
            known,
            status="SUCCEEDED",
            usage={
                "input_tokens": 10,
                "output_tokens": 2,
                "total_tokens": 12,
                "input_token_details": {"cache_read": 5},
            },
        )
        assert store.query()["items"][0]["cost"] == "0.000016"

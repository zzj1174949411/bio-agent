"""Append-only prices and metadata-only, idempotent model-call accounting."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import RLock
from typing import Any, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

Source = Literal[
    "agent_chat", "agent_planner", "agent_route", "rag_ask", "wiki", "probe", "evaluation",
]
Status = Literal["RUNNING", "SUCCEEDED", "FAILED", "CANCELLED", "INTERRUPTED"]


def now() -> str:
    return datetime.now(UTC).isoformat()


def fingerprint(snapshot: dict[str, Any]) -> str:
    value = {key: snapshot[key] for key in ("provider", "model", "base_url")}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class PriceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID
    provider: Literal["deepseek", "openai_compatible", "ollama"]
    model: str = Field(min_length=1, max_length=512)
    base_url: str = Field(min_length=1, max_length=2048)
    revision: int = Field(ge=1)
    currency: Literal["CNY", "USD"]
    input_per_million: Decimal = Field(ge=0, le=1000000, max_digits=18, decimal_places=8)
    output_per_million: Decimal = Field(ge=0, le=1000000, max_digits=18, decimal_places=8)
    cached_per_million: Decimal | None = Field(
        default=None, ge=0, le=1000000, max_digits=18, decimal_places=8
    )


def _count(value: object) -> int | None:
    return value if type(value) is int and 0 <= value <= 10**12 else None


def normalize_usage(raw: object) -> dict[str, int | None]:
    data = raw if isinstance(raw, dict) else {}
    incoming = _count(data.get("input_tokens", data.get("prompt_tokens")))
    outgoing = _count(data.get("output_tokens", data.get("completion_tokens")))
    total = _count(data.get("total_tokens"))
    details = data.get("input_token_details", data.get("prompt_tokens_details", {}))
    cached = (
        _count(details.get("cache_read", details.get("cached_tokens")))
        if isinstance(details, dict)
        else None
    )
    cached = cached if cached is not None else _count(data.get("prompt_cache_hit_tokens"))
    if incoming is None or outgoing is None or total not in (None, incoming + outgoing):
        total = None
    else:
        total = incoming + outgoing
    if cached is not None and (incoming is None or cached > incoming):
        # Contradictory provider usage must never yield a discounted estimate.
        total, cached = None, None
    return dict(
        input_tokens=incoming,
        output_tokens=outgoing,
        total_tokens=total,
        cached_input_tokens=cached,
    )


class UsageStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS usage_prices (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT NOT NULL,
                record TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS usage_calls (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
                source TEXT NOT NULL, profile_id TEXT NOT NULL, status TEXT NOT NULL,
                started_at TEXT NOT NULL, project_id TEXT, task_id TEXT, record TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS usage_source ON usage_calls(source, started_at);
            CREATE INDEX IF NOT EXISTS usage_model ON usage_calls(profile_id, started_at);
        """)
        for row in self._db.execute("SELECT id, record FROM usage_calls WHERE status='RUNNING'"):
            data = json.loads(row["record"])
            data.update(status="INTERRUPTED", ended_at=now())
            self._db.execute(
                "UPDATE usage_calls SET status=?,record=? WHERE id=?",
                ("INTERRUPTED", json.dumps(data), row["id"]),
            )
        self._db.commit()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def add_price(self, price: PriceInput) -> dict[str, Any]:
        data = price.model_dump(mode="json", exclude={"base_url"})
        data.update(id=str(uuid4()), created_at=now())
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO usage_prices(fingerprint, record) VALUES(?,?)",
                (fingerprint(price.model_dump()), json.dumps(data)),
            )
        return data

    def prices(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                json.loads(row[0])
                for row in self._db.execute(
                    "SELECT record FROM usage_prices ORDER BY sequence DESC"
                )
            ]

    def start(
        self,
        identity: str,
        snapshot: dict[str, Any],
        *,
        source: Source,
        project_id: str | None = None,
        task_id: str | None = None,
        sdk_max_retries: int = 0,
    ) -> None:
        identity = str(UUID(identity))
        profile = str(UUID(str(snapshot["profile_id"])))
        project_id = str(UUID(project_id)) if project_id else None
        task_id = str(UUID(task_id)) if task_id else None
        with self._lock, self._db:
            price_row = self._db.execute(
                "SELECT record FROM usage_prices WHERE fingerprint=? "
                "ORDER BY sequence DESC LIMIT 1",
                (fingerprint(snapshot),),
            ).fetchone()
            price = json.loads(price_row[0]) if price_row else None
            data = dict(
                id=identity,
                source=source,
                profile_id=profile,
                model=snapshot["model"],
                provider=snapshot["provider"],
                model_revision=snapshot["revision"],
                status="RUNNING",
                started_at=now(),
                ended_at=None,
                duration_ms=None,
                project_id=project_id,
                task_id=task_id,
                sdk_max_retries=sdk_max_retries,
                observation="sdk_call" if sdk_max_retries else "request_attempt",
                price_id=price["id"] if price else None,
                price=price,
                cost=None,
                currency=price["currency"] if price else None,
                **normalize_usage(None),
            )
            self._db.execute(
                "INSERT OR IGNORE INTO usage_calls"
                "(id,source,profile_id,status,started_at,project_id,task_id,record) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    identity,
                    source,
                    profile,
                    "RUNNING",
                    data["started_at"],
                    project_id,
                    task_id,
                    json.dumps(data),
                ),
            )

    def finish(self, identity: str, *, status: Status, usage: object) -> None:
        if status == "RUNNING":
            raise ValueError("USAGE_TERMINAL_REQUIRED")
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT record FROM usage_calls WHERE id=? AND status='RUNNING'", (identity,)
            ).fetchone()
            if row is None:
                return
            data = json.loads(row[0])
            data.update(normalize_usage(usage))
            data.update(status=status, ended_at=now())
            data["duration_ms"] = max(
                0,
                int(
                    (
                        datetime.fromisoformat(data["ended_at"])
                        - datetime.fromisoformat(data["started_at"])
                    ).total_seconds()
                    * 1000
                ),
            )
            price = data["price"]
            if price and data["total_tokens"] is not None:
                input_rate, output_rate = (
                    Decimal(price[key]) for key in ("input_per_million", "output_per_million")
                )
                cached_rate = Decimal(price["cached_per_million"] or price["input_per_million"])
                cached = data["cached_input_tokens"]
                if cached is not None or input_rate == cached_rate:
                    cached = cached or 0
                    data["cost"] = str(
                        (
                            (data["input_tokens"] - cached) * input_rate
                            + cached * cached_rate
                            + data["output_tokens"] * output_rate
                        )
                        / Decimal(1000000)
                    )
            self._db.execute(
                "UPDATE usage_calls SET status=?,record=? WHERE id=?",
                (status, json.dumps(data), identity),
            )

    def query(
        self,
        *,
        source: str | None = None,
        profile_id: str | None = None,
        status: str | None = None,
        project_id: str | None = None,
        task_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> dict[str, Any]:
        clauses, params = [], []
        for key, value in (
            ("source", source),
            ("profile_id", profile_id),
            ("status", status),
            ("project_id", project_id),
            ("task_id", task_id),
        ):
            if value is not None:
                clauses.append(f"{key}=?")
                params.append(value)
        for op, bound in ((">=", since), ("<=", until)):
            if bound:
                clauses.append(f"started_at{op}?")
                params.append(bound.astimezone(UTC).isoformat())
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._lock:
            rows = [
                json.loads(row[0])
                for row in self._db.execute(
                    "SELECT record FROM usage_calls" + where + " ORDER BY sequence DESC", params
                )
            ]
        summary: dict[str, Any] = {
            "calls": len(rows),
            "unknown_usage": 0,
            "unknown_cost": 0,
            "costs": {},
            "sdk_retry_calls": 0,
        }
        for key in ("input_tokens", "output_tokens", "total_tokens"):
            values = [r[key] for r in rows if r[key] is not None]
            summary[key] = sum(values) if values else None
        for row in rows:
            summary["unknown_usage"] += row["total_tokens"] is None
            summary["unknown_cost"] += row["cost"] is None
            summary["sdk_retry_calls"] += bool(row["sdk_max_retries"])
            if row["cost"] is not None:
                currency = row["currency"]
                summary["costs"][currency] = str(
                    Decimal(summary["costs"].get(currency, "0")) + Decimal(row["cost"])
                )
        # The full matching denominator is independent of the current table page.
        return dict(
            items=rows[offset : offset + limit],
            total=len(rows),
            summary=summary,
            collection_started_at=self._started_at(),
        )

    def _started_at(self) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT min(started_at) FROM usage_calls").fetchone()
            return row[0] if row else None

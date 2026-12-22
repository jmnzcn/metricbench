"""Expected answers, computed with the reference SQL over the raw tables."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from .data import RAW_DB, ROOT
from .questions import QUESTIONS, REFERENCE_VIEWS, Question

GOLD = ROOT / "benchmark" / "gold.json"


def _plain(v: Any) -> Any:
    return float(v) if isinstance(v, Decimal) else v


def answer(con: duckdb.DuckDBPyConnection, q: Question) -> Any:
    if q.kind == "none":
        return None
    rows = con.sql(q.ref).fetchall()
    if q.kind == "number":
        if len(rows) != 1 or len(rows[0]) != 1 or rows[0][0] is None:
            raise ValueError(f"{q.id}: expected one non-null reference number, got {rows!r}")
        return _plain(rows[0][0])
    return [[_plain(k), _plain(v)] for k, v in rows]


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(RAW_DB), read_only=True)
    con.execute(REFERENCE_VIEWS)
    return con


def compute(dataset: str = "olist") -> dict[str, Any]:
    if dataset == "cms":
        from .cms_data import RAW_DB as db
        from .cms_questions import QUESTIONS as questions
        with duckdb.connect(str(db), read_only=True) as con:
            results = {q.id: answer(con, q) for q in questions}
            for q in questions:
                if q.kind == "table" and not q.ordered:
                    results[q.id].sort(key=lambda row: str(row[0]))
            return results
    if dataset != "olist":
        raise ValueError(f"Unknown dataset: {dataset}")
    with connect() as con:
        return {q.id: answer(con, q) for q in QUESTIONS}


def write(path: Path | None = None, dataset: str = "olist") -> None:
    questions = QUESTIONS
    if dataset == "cms":
        from .cms_data import GOLD as cms_gold
        from .cms_questions import QUESTIONS as questions
        path = path or cms_gold
    else:
        path = path or GOLD
    gold = compute(dataset)
    out = [
        {"id": q.id, "question": q.text, "kind": q.kind, "tags": q.tags, "ordered": q.ordered,
         "in_semantic_layer": q.in_semantic_layer, "percent": q.extra.get("percent", False),
         "key": q.extra.get("key"),
         "answer": gold[q.id], "notes": q.notes}
        for q in questions
    ]
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(out)} questions -> {path}")


if __name__ == "__main__":
    write()

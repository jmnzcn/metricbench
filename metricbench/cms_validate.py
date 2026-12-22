"""Reproduce CMS data/metric checks and quantify real semantic traps without an LLM."""
from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb

from .cms_data import GOLD, MANIFEST, RAW_DB
from .cms_questions import QUESTIONS
from .reference import compute
from .semantic import SemanticLayer


def validate() -> dict:
    raw = compute("cms")
    gold = {q["id"]: q["answer"] for q in json.loads(GOLD.read_text())}
    if raw != gold:
        raise ValueError("Reference SQL disagrees with the pinned gold answers")
    layer = SemanticLayer("cms")
    covered = 0
    for q in QUESTIONS:
        if q.sem is None:
            continue
        actual, expected = q.sem(layer), gold[q.id]
        if q.kind == "number":
            equal = math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9)
        else:
            if not q.ordered:
                actual, expected = sorted(actual), sorted(expected)
            equal = len(actual) == len(expected) and all(
                a[0] == b[0] and math.isclose(float(a[1]), float(b[1]), rel_tol=1e-9, abs_tol=1e-9)
                for a, b in zip(actual, expected))
        if not equal:
            raise ValueError(f"{q.id}: MetricFlow {actual!r} != independent SQL {expected!r}")
        covered += 1
    queries = {
        "provider_summary_claims": "select sum(Tot_Clms) from provider",
        "published_detail_claims": "select sum(Tot_Clms) from provider_drug",
        "provider_summary_cost_usd": "select sum(Tot_Drug_Cst) from provider",
        "incorrect_fanout_cost_usd": "select sum(p.Tot_Drug_Cst) from provider p join provider_drug d using(Prscrbr_NPI)",
        "published_national_cost_usd": "select sum(Tot_Drug_Cst) from geography_drug where Prscrbr_Geo_Lvl='National'",
        "incorrect_mixed_geography_cost_usd": "select sum(Tot_Drug_Cst) from geography_drug",
        "weighted_cost_per_claim_usd": "select sum(Tot_Drug_Cst)/sum(Tot_Clms) from provider",
        "incorrect_unweighted_cost_per_claim_usd": "select avg(Tot_Drug_Cst/Tot_Clms) from provider",
        "detail_rows_with_suppressed_beneficiary_count": "select count(*) from provider_drug where Tot_Benes is null",
    }
    with duckdb.connect(str(RAW_DB), read_only=True) as c:
        traps = {k: float(c.sql(sql).fetchone()[0]) for k, sql in queries.items()}
    return {"dataset": "cms", "snapshot": json.loads(MANIFEST.read_text()),
            "questions": len(QUESTIONS), "answerable": sum(q.kind != "none" for q in QUESTIONS),
            "unanswerable": sum(q.kind == "none" for q in QUESTIONS),
            "semantic_layer_covered_and_matched": covered, "metrics": len(layer.list_metrics()),
            "model_calls_during_validation": 0, "diagnostics": traps}


def main(path: str | None = None) -> None:
    result = validate()
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if path:
        Path(path).write_text(text, encoding="utf-8")

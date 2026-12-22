"""CMS dataset integrity, reference answers, and the same three agent arms."""
import json
import math

import duckdb
import pytest

from metricbench import cms_data, cli
from metricbench.agent import Tools, ask
from metricbench.cms_questions import QUESTIONS
from metricbench.reference import compute
from metricbench.semantic import SemanticLayer
from metricbench.score import grade
from test_agent import Scripted

built = pytest.mark.skipif(not (cms_data.RAW_DB.exists() and cms_data.SEMANTIC_DB.exists()),
                           reason="run metricbench build --dataset cms first")


def test_question_bank():
    ids = [q.id for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 99
    assert sum(q.kind == "none" for q in QUESTIONS) == 10
    assert sum(q.in_semantic_layer for q in QUESTIONS) == 85
    assert all(q.ref is not None for q in QUESTIONS if q.kind != "none")
    assert all(q.sem is None for q in QUESTIONS if not q.in_semantic_layer)


def test_repeated_pagination_key_is_rejected(monkeypatch):
    row = {c: "VT" if c == "Prscrbr_State_Abrvtn" else "1" for c in cms_data.COLUMNS["provider"]}
    monkeypatch.setattr(cms_data, "request", lambda _: json.dumps([row]).encode())
    with pytest.raises(ValueError, match="Repeated CMS key"):
        cms_data.state_rows("provider", "VT")


def test_duplicate_projected_key(tmp_path):
    row = {c: "1" for c in cms_data.COLUMNS["provider"]}
    with pytest.raises(ValueError, match="Duplicate grain"):
        cms_data.write_projected("provider", [row, row.copy()], tmp_path / "provider.csv")


@built
def test_snapshot_and_grains():
    m = json.loads(cms_data.MANIFEST.read_text())
    with duckdb.connect(str(cms_data.RAW_DB), read_only=True) as c:
        for t, meta in m["tables"].items():
            assert cms_data.sha256(cms_data.RAW_DIR / (t + ".csv")) == meta["sha256"]
            assert c.sql(f"select count(*) from {t}").fetchone()[0] == meta["rows"]
            names = [x[0] for x in c.sql(f"describe {t}").fetchall()]
            assert not any("First_Name" in x or "Last_Org_Name" in x for x in names)
        assert c.sql("select distinct Prscrbr_State_Abrvtn from provider order by 1").fetchall() == [
            ("DE",), ("VT",), ("WY",)]
        assert c.sql("select distinct Prscrbr_Geo_Lvl from geography_drug order by 1").fetchall() == [
            ("National",), ("State",)]
        # Real suppression gap: published detail is not all claims.
        detail = c.sql("select sum(Tot_Clms) from provider_drug").fetchone()[0]
        summary = c.sql("select sum(Tot_Clms) from provider").fetchone()[0]
        assert 0 < detail < summary
        assert c.sql("select count(*) from provider_drug where Tot_Benes is null").fetchone()[0] > 0


@built
def test_every_reference_matches_gold_and_all_covered_match_metricflow():
    expected = {q["id"]: q["answer"] for q in json.loads(cms_data.GOLD.read_text())}
    raw = compute("cms")
    assert raw == expected
    sem = SemanticLayer("cms")
    assert len(sem.list_metrics()) == 22
    def same(a, b):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    for q in QUESTIONS:
        if not q.in_semantic_layer:
            continue
        actual, exp = q.sem(sem), raw[q.id]
        if q.kind == "number":
            assert same(actual, exp), q.id
        else:
            if not q.ordered:
                actual, exp = sorted(actual), sorted(exp)
            assert len(actual) == len(exp), q.id
            assert all(a[0] == b[0] and same(a[1], b[1]) for a, b in zip(actual, exp)), q.id


@built
def test_agent_domain_and_external_io_blocked():
    raw = Tools("sql", dataset="cms")
    try:
        assert "CMS Medicare Part D" in raw.system_prompt() and "Brazilian" not in raw.system_prompt()
        assert "National rows" not in raw.system_prompt()
        assert raw.call("run_sql", {"query": "select count(*) from provider"})[1] is False
        assert raw.call("run_sql", {"query": "select * from read_csv_auto('/etc/passwd')"})[1] is True
        assert raw.call("run_sql", {"query": "select 1; select 2"})[1] is True
    finally:
        raw.con.close()
    gl = Tools("sql+glossary", dataset="cms")
    try:
        assert "Never sum both levels" in gl.system_prompt()
    finally:
        gl.con.close()
    sem = Tools("semantic", dataset="cms")
    assert "run_sql" not in {spec["name"] for spec in sem.specs}
    assert "All metrics are annual" in sem.system_prompt()
    with pytest.raises(ValueError, match="annual"):
        sem.semantic.query(["national_cost"], group_by=["metric_time__month"])
    with pytest.raises(ValueError, match="annual"):
        sem.semantic.query(["national_cost"], where=["{{ TimeDimension('metric_time', 'month') }} = '2024-01-01'"])


@built
def test_three_arms_end_to_end_and_scoring(monkeypatch, tmp_path):
    gold = json.loads(cms_data.GOLD.read_text())
    q = gold[0]
    question = QUESTIONS[0]
    submit = ("submit_answer", {"answer_type": "number", "number": q["answer"],
                                "table": [], "explanation": "scripted validation"})
    for arm in ("sql", "sql+glossary"):
        backend = Scripted([[("run_sql", {"query": question.ref})], [submit]])
        episode = ask(q, arm, backend, dataset="cms").to_dict()
        assert grade(q, episode["answer"]) == "correct"
        assert not episode["calls"][0]["is_error"]
    sem = SemanticLayer("cms")
    backend = Scripted([[("list_metrics", {})], [submit]])
    assert grade(q, ask(q, "semantic", backend, semantic=sem, dataset="cms").answer) == "correct"
    monkeypatch.setattr(cli, "DATASET", "cms")
    monkeypatch.setattr(cli, "RUNS", tmp_path / "runs" / "cms")
    assert cli.load_gold()[0]["id"].startswith("cms_")
    assert cli.run_file("scripted", "sql").parent.name == "cms"

"""Benchmark definitions, evaluation, runner, endpoint, and CLI. Groq is never contacted."""

from __future__ import annotations

import json
import math

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.quantum.examples import BELL_SPEC
from app.research.benchmarks.__main__ import main as cli_main
from app.research.benchmarks.definitions import load_suite
from app.research.benchmarks.evaluate import evaluate_case
from app.research.metrics import ideal_distribution, total_variation_distance
from app.schemas.circuit import normalize_spec
from tests.conftest import FakeLLM, make_settings

RUN = "/api/research/benchmarks/run"


def _spec(payload):
    return normalize_spec(payload, max_qubits=8, max_gates=128)


def _case(case_id):
    return load_suite().by_id()[case_id]


def _evaluate(case_id, payload):
    spec = _spec(payload)
    return evaluate_case(
        _case(case_id),
        spec=spec,
        circuit_json=spec.public_dict(),
        counts=None,
        tolerance=load_suite().tolerance,
    )


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.services.generation.asyncio.sleep", no_sleep)


def test_suite_has_the_four_cases_and_reference_ideals_are_exact():
    suite = load_suite()
    assert [case.id for case in suite.cases] == ["superposition", "bit-flip", "bell", "ghz-3"]
    assert suite.tolerance == 1e-6
    for case in suite.cases:
        exact = ideal_distribution(_spec(case.reference_spec))
        assert total_variation_distance(exact, case.ideal_distribution) < 1e-12
        assert math.isclose(sum(case.ideal_distribution.values()), 1.0)


def test_reference_run_verifies_all_four(client):
    response = client.post(RUN, json={"mode": "reference", "seed": 1234, "shots": 2000})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "reference"
    assert "self-check" in body["label"]
    assert "does not measure LLM performance" in body["label"]
    assert body["seed"] == 1234
    assert body["stored"] is True
    assert len(body["cases"]) == 4
    for case in body["cases"]:
        assert case["status"] == "succeeded"
        assert case["state"] == "functionally_verified"
        assert case["generated"] and case["validated"]
        assert case["structurally_matching"] is True
        assert case["functionally_verified"] is True
        assert case["exact_tvd"] <= 1e-6
        assert case["sampled_n"] == 2000
        assert 0 <= case["sampled_tvd"] < 0.1
    totals = body["summary"]["totals"]
    assert totals["n"] == 4
    assert totals["functionally_verified"] == {"count": 4, "n": 4, "rate": 1.0}

    listed = client.get("/api/research/experiments", params={"run_id": body["run_id"]}).json()
    assert listed["total"] == 4
    assert {item["source"] for item in listed["items"]} == {"benchmark"}
    assert {item["benchmark_mode"] for item in listed["items"]} == {"reference"}
    detail = client.get(f"/api/research/experiments/{body['cases'][0]['experiment_id']}").json()
    assert detail["run_id"] == body["run_id"]
    assert detail["seed"] == 1234
    assert detail["generation_status"] == "not_applicable"
    assert detail["llm_model"] is None
    assert detail["evaluation"]["functionally_verified"] is True

    catalog = client.get("/api/research/benchmarks").json()
    assert len(catalog["cases"]) == 4
    assert catalog["recent_runs"][0]["run_id"] == body["run_id"]
    assert catalog["recent_runs"][0]["summary"]["totals"]["n"] == 4


def test_seeded_runs_are_reproducible(client):
    first = client.post(RUN, json={"mode": "reference", "seed": 7, "benchmark_ids": ["bell"]}).json()
    second = client.post(RUN, json={"mode": "reference", "seed": 7, "benchmark_ids": ["bell"]}).json()
    assert first["cases"][0]["counts"] == second["cases"][0]["counts"]
    assert first["run_id"] != second["run_id"]


def test_repeats_use_consecutive_seeds(client):
    body = client.post(
        RUN, json={"mode": "reference", "seed": 10, "repeats": 2, "benchmark_ids": ["bell"]}
    ).json()
    assert [case["seed"] for case in body["cases"]] == [10, 11]
    assert body["summary"]["per_benchmark"]["bell"]["n"] == 2


def test_wrong_but_valid_circuit_is_not_functionally_verified():
    # Same gate multiset and measured qubits as Bell, but H on qubit 1: the CX
    # control stays |0>, so the outcomes are 00 and 10, not 00 and 11.
    wrong = {**BELL_SPEC, "gates": [{"gate": "h", "qubits": [1]}, {"gate": "cx", "qubits": [0, 1]}]}
    result = _evaluate("bell", wrong)
    assert result["validated"] is True
    assert result["structurally_matching"] is True
    assert result["functionally_verified"] is False
    assert result["state"] == "structurally_matching"
    assert result["exact_tvd"] == pytest.approx(0.5)


def test_wrong_gate_is_neither_structural_nor_functional():
    wrong = {
        "circuit_name": "Not a bit flip",
        "num_qubits": 1,
        "num_clbits": 1,
        "gates": [{"gate": "h", "qubits": [0]}],
        "measurements": [{"qubit": 0, "clbit": 0}],
    }
    result = _evaluate("bit-flip", wrong)
    assert result["validated"] is True
    assert result["structurally_matching"] is False
    assert result["structural_checks"]["gate_multiset"] is False
    assert result["functionally_verified"] is False
    assert result["state"] == "validated"


@pytest.mark.parametrize(
    "case_id, gates",
    [
        ("superposition", [{"gate": "ry", "qubits": [0], "parameter": math.pi / 2}]),
        ("bit-flip", [{"gate": "y", "qubits": [0]}]),
        ("bit-flip", [{"gate": "h", "qubits": [0]}, {"gate": "z", "qubits": [0]}, {"gate": "h", "qubits": [0]}]),
    ],
)
def test_different_gates_but_equivalent_is_functionally_verified(case_id, gates):
    spec = {
        "circuit_name": "Equivalent",
        "num_qubits": 1,
        "num_clbits": 1,
        "gates": gates,
        "measurements": [{"qubit": 0, "clbit": 0}],
    }
    result = _evaluate(case_id, spec)
    assert result["functionally_verified"] is True
    assert result["structurally_matching"] is False
    assert result["state"] == "functionally_verified"
    assert result["exact_tvd"] <= 1e-6


def test_ghz_with_swapped_measurement_wiring_still_verifies():
    spec = {
        "circuit_name": "GHZ via chain",
        "num_qubits": 3,
        "num_clbits": 3,
        "gates": [
            {"gate": "h", "qubits": [0]},
            {"gate": "cx", "qubits": [0, 1]},
            {"gate": "cx", "qubits": [1, 2]},
        ],
        "measurements": [{"qubit": 0, "clbit": 2}, {"qubit": 1, "clbit": 1}, {"qubit": 2, "clbit": 0}],
    }
    result = _evaluate("ghz-3", spec)
    assert result["structurally_matching"] is True
    assert result["functionally_verified"] is True


def _llm_app(tmp_path, responses):
    application = create_app(make_settings(tmp_path, llm_max_retries=1))
    application.state.llm = FakeLLM(responses)
    return application


def test_llm_mode_with_mocked_provider(tmp_path):
    suite = load_suite()
    by_id = suite.by_id()
    wrong_bell = {**BELL_SPEC, "gates": [{"gate": "h", "qubits": [1]}, {"gate": "cx", "qubits": [0, 1]}]}
    responses = [
        json.dumps(by_id["superposition"].reference_spec),
        json.dumps({"circuit_name": "flip", "num_qubits": 1, "num_clbits": 1,
                    "gates": [{"gate": "y", "qubits": [0]}],
                    "measurements": [{"qubit": 0, "clbit": 0}]}),
        json.dumps(wrong_bell),
        "not json",
    ]
    with TestClient(_llm_app(tmp_path, responses)) as client:
        response = client.post(RUN, json={"mode": "llm", "seed": 99, "shots": 500})
        assert response.status_code == 200, response.text
        body = response.json()
        records = client.get("/api/research/experiments", params={"run_id": body["run_id"]}).json()
        summary = client.get("/api/research/summary").json()

    assert body["mode"] == "llm"
    assert body["llm_provider"] == "fake"
    assert body["llm_model"] == "openai/gpt-oss-20b"
    cases = {case["benchmark_id"]: case for case in body["cases"]}
    assert cases["superposition"]["state"] == "functionally_verified"
    assert cases["superposition"]["structurally_matching"] is True
    assert cases["bit-flip"]["functionally_verified"] is True
    assert cases["bit-flip"]["structurally_matching"] is False
    assert cases["bell"]["structurally_matching"] is True
    assert cases["bell"]["functionally_verified"] is False
    assert cases["ghz-3"]["status"] == "failed"
    assert cases["ghz-3"]["error_code"] == "llm_malformed_json"
    assert cases["ghz-3"]["generated"] is False
    assert cases["ghz-3"]["state"] is None
    totals = body["summary"]["totals"]
    assert totals["functionally_verified"] == {"count": 2, "n": 4, "rate": 0.5}

    assert records["total"] == 4
    assert {item["llm_provider"] for item in records["items"]} == {"fake"}
    groups = summary["groups"]
    assert groups["benchmark_llm"]["n"] == 4
    assert groups["benchmark_llm"]["benchmark"]["functionally_verified"]["count"] == 2
    assert groups["benchmark_reference"]["n"] == 0
    assert groups["live_llm"]["n"] == 0


def test_llm_mode_without_key_returns_the_same_503(client):
    response = client.post(RUN, json={"mode": "llm"})
    generate = client.post("/api/circuits/generate", json={"prompt": "bell"})
    assert response.status_code == 503
    assert response.json() == generate.json()
    runs = client.get("/api/research/benchmarks").json()["recent_runs"]
    assert runs[0]["status"] == "failed"
    assert runs[0]["error_code"] == "configuration_error"
    assert client.get("/api/research/experiments", params={"source": "benchmark"}).json()["total"] == 0


def test_benchmark_request_errors(client):
    unknown = client.post(RUN, json={"mode": "reference", "benchmark_ids": ["teleport"]})
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "benchmark_not_found"
    assert client.post(RUN, json={"mode": "quantum"}).status_code == 422
    assert client.post(RUN, json={"mode": "reference", "repeats": 11}).status_code == 422
    too_many = client.post(RUN, json={"mode": "reference", "shots": 10_001})
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "invalid_shots"


def test_cli_reference_run_writes_report_and_records(tmp_path, monkeypatch, capsys):
    db_path = tmp_path / "cli" / "research.db"
    monkeypatch.setenv("RESEARCH_DB_PATH", str(db_path))
    monkeypatch.setenv("GROQ_API_KEY", "")
    code = cli_main(
        ["run", "--mode", "reference", "--seed", "1234", "--shots", "256",
         "--output", "runs/benchmark-<ts>.json"]
    )
    assert code == 0
    reports = list((db_path.parent / "runs").glob("benchmark-*.json"))
    assert len(reports) == 1
    assert "<ts>" not in reports[0].name
    report = json.loads(reports[0].read_text())
    assert report["seed"] == 1234
    assert all(case["functionally_verified"] for case in report["cases"])
    assert report["summary"]["totals"]["functionally_verified"]["count"] == 4
    assert "functionally verified: 4/4" in capsys.readouterr().out

    from app.research.repository import ExperimentFilter, SqlAlchemyExperimentRepository

    repository = SqlAlchemyExperimentRepository(str(db_path))
    _items, total = repository.list(ExperimentFilter(run_id=report["run_id"]), limit=10, offset=0)
    assert total == 4
    repository.engine.dispose()


def test_cli_llm_mode_without_key_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RESEARCH_DB_PATH", str(tmp_path / "research.db"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert cli_main(["run", "--mode", "llm"]) == 2
    assert "configuration_error" in capsys.readouterr().err

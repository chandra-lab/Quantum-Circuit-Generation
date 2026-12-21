"""Experiment tracking on the circuit endpoints. Groq is never contacted."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.core.errors import LLMProviderError, SimulationError
from app.main import create_app
from app.quantum.examples import BELL_SPEC, SUPERPOSITION_SPEC
from app.research.repository import (
    NullExperimentRepository,
    SqlAlchemyExperimentRepository,
)
from tests.conftest import FakeLLM, bell_json, make_settings
from tests.pdf_fixtures import text_pdf

SECRET = "gsk_test_SECRET_value_123"


def _app(tmp_path, provider=None, **overrides):
    application = create_app(make_settings(tmp_path, **overrides))
    if provider is not None:
        application.state.llm = provider
    return application


def _records(client: TestClient):
    items, _total = client.app.state.research.repository.list(
        _no_filter(), limit=200, offset=0
    )
    return items


def _no_filter():
    from app.research.repository import ExperimentFilter

    return ExperimentFilter()


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.services.generation.asyncio.sleep", no_sleep)


def test_reference_simulation_creates_one_record(client):
    response = client.post("/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 200})
    assert response.status_code == 200
    experiment_id = response.headers["x-experiment-id"]
    records = _records(client)
    assert len(records) == 1
    record = client.app.state.research.repository.get(experiment_id)
    assert record is not None
    assert record.source == "reference_example"
    assert record.reference_id == "bell"
    assert record.status == "succeeded"
    assert record.http_status == 200
    assert record.generation_status == "not_applicable"
    assert record.llm_provider is None and record.llm_model is None
    assert record.validation_status == "passed"
    assert record.simulation_status == "succeeded"
    assert record.num_qubits == 2
    assert record.gate_count == 2
    assert record.gate_counts == {"cx": 1, "h": 1}
    assert record.depth == 3
    assert record.shots == 200
    assert record.counts == response.json()["counts"]
    assert record.probabilities == response.json()["probabilities"]
    assert record.simulation_latency_ms is not None and record.simulation_latency_ms > 0
    assert record.created_at.tzinfo is not None
    assert record.app_version


def test_custom_spec_is_direct_simulate(client):
    spec = {**SUPERPOSITION_SPEC, "circuit_name": "My superposition"}
    assert client.post("/api/circuits/simulate", json={"spec": spec, "shots": 10}).status_code == 200
    (record,) = _records(client)
    assert record.source == "direct_simulate"
    assert record.reference_id is None


def test_generate_and_simulate_success_is_logged(tmp_path):
    application = _app(tmp_path, FakeLLM([bell_json()]))
    with TestClient(application) as client:
        response = client.post(
            "/api/circuits/generate-and-simulate",
            json={"prompt": "Make a Bell pair", "shots": 300},
        )
        assert response.status_code == 200
        (record,) = _records(client)
    assert record.id == response.headers["x-experiment-id"]
    assert record.source == "live_llm"
    assert record.endpoint == "/api/circuits/generate-and-simulate"
    assert record.prompt == "Make a Bell pair"
    assert record.llm_provider == "fake"
    assert record.llm_model == "openai/gpt-oss-20b"
    assert record.llm_vision_model is None
    assert record.llm_attempts == 1
    assert record.generation_status == "succeeded"
    assert record.generation_latency_ms is not None
    assert record.circuit_spec == response.json()["spec"]
    assert record.validation_status == "passed"
    assert record.simulation_status == "succeeded"
    assert sum(record.counts.values()) == 300
    assert record.error_stage is None


def test_generate_only_marks_simulation_not_requested(tmp_path):
    with TestClient(_app(tmp_path, FakeLLM([bell_json()]))) as client:
        assert client.post("/api/circuits/generate", json={"prompt": "bell"}).status_code == 200
        (record,) = _records(client)
    assert record.status == "succeeded"
    assert record.simulation_status == "not_requested"
    assert record.counts is None


def test_llm_validation_failure_is_logged(tmp_path):
    invalid = json.dumps({**BELL_SPEC, "gates": [{"gate": "toffoli", "qubits": [0]}]})
    with TestClient(_app(tmp_path, FakeLLM([invalid]), llm_max_retries=1)) as client:
        response = client.post("/api/circuits/generate-and-simulate", json={"prompt": "bell"})
        assert response.status_code == 422
        (record,) = _records(client)
    assert record.status == "failed"
    assert record.http_status == 422
    assert record.error_stage == "validation"
    assert record.error_code == "validation_error"
    assert record.generation_status == "succeeded"
    assert record.validation_status == "failed"
    assert record.validation_errors
    assert record.circuit_spec["gates"][0]["gate"] == "toffoli"
    assert record.simulation_status == "not_reached"
    assert record.num_qubits is None


def test_direct_simulate_validation_failure_is_logged(client):
    spec = {**SUPERPOSITION_SPEC, "gates": [{"gate": "h", "qubits": [5]}]}
    response = client.post("/api/circuits/simulate", json={"spec": spec})
    assert response.status_code == 422
    (record,) = _records(client)
    assert record.source == "direct_simulate"
    assert record.error_stage == "validation"
    assert record.circuit_spec == spec
    assert record.validation_status == "failed"
    assert record.simulation_status == "not_reached"


def test_llm_provider_error_is_logged(tmp_path):
    with TestClient(_app(tmp_path, FakeLLM([LLMProviderError()]), llm_max_retries=1)) as client:
        response = client.post("/api/circuits/generate-and-simulate", json={"prompt": "bell"})
        assert response.status_code == 502
        (record,) = _records(client)
    assert record.error_stage == "generation"
    assert record.error_code == "llm_error"
    assert record.generation_status == "failed"
    assert record.generation_latency_ms is not None
    assert record.validation_status == "not_reached"
    assert record.simulation_status == "not_reached"


def test_missing_key_503_is_logged(client):
    response = client.post("/api/circuits/generate", json={"prompt": "bell"})
    assert response.status_code == 503
    (record,) = _records(client)
    assert record.source == "live_llm"
    assert record.status == "failed"
    assert record.http_status == 503
    assert record.error_stage == "configuration"
    assert record.error_code == "configuration_error"
    assert record.llm_provider == "groq"
    assert record.llm_model == "openai/gpt-oss-20b"
    assert record.generation_status == "not_reached"
    assert record.prompt == "bell"


def test_simulation_error_is_logged(tmp_path, monkeypatch):
    def broken(*_args, **_kwargs):
        raise SimulationError()

    monkeypatch.setattr("app.services.workflow.simulate_spec", broken)
    with TestClient(_app(tmp_path, FakeLLM([bell_json()]))) as client:
        response = client.post("/api/circuits/generate-and-simulate", json={"prompt": "bell"})
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "simulation_error"
        (record,) = _records(client)
    assert record.error_stage == "simulation"
    assert record.simulation_status == "failed"
    assert record.generation_status == "succeeded"
    assert record.validation_status == "passed"
    assert record.circuit_spec["circuit_name"] == "Bell State"
    assert record.simulation_latency_ms is not None


def test_measurements_required_is_a_simulation_failure(client):
    spec = {**SUPERPOSITION_SPEC, "measurements": []}
    response = client.post("/api/circuits/simulate", json={"spec": spec})
    assert response.status_code == 400
    (record,) = _records(client)
    assert record.error_stage == "simulation"
    assert record.error_code == "measurements_required"
    assert record.validation_status == "passed"


def test_bad_request_before_generation_is_logged(client):
    response = client.post("/api/circuits/generate", json={"prompt": "   "})
    assert response.status_code == 400
    (record,) = _records(client)
    assert record.error_stage == "request"
    assert record.error_code == "invalid_prompt"


def test_file_prompt_records_text_type_and_size_but_not_filename(tmp_path):
    pdf = text_pdf(["Generate a Bell State using two qubits and measure both."])
    with TestClient(_app(tmp_path, FakeLLM([bell_json()]))) as client:
        response = client.post(
            "/api/circuits/generate-from-file",
            files={"file": ("private-exam-alice.pdf", pdf, "application/pdf")},
            data={"shots": "100"},
        )
        assert response.status_code == 200
        (record,) = _records(client)
    assert record.source == "file_prompt"
    assert "Bell State" in (record.prompt or "")
    assert record.input_meta["media_type"] == "application/pdf"
    assert record.input_meta["size_bytes"] == len(pdf)
    assert record.input_meta["extraction_method"] == "pdf_text"
    assert record.llm_vision_model is None
    stored = json.dumps(record.to_dict())
    assert "private-exam-alice" not in stored
    assert "%PDF" not in stored


def test_image_prompt_records_vision_model(tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    fake = FakeLLM([bell_json()], transcriptions=["Prepare a Bell pair on two qubits."])
    with TestClient(_app(tmp_path, fake)) as client:
        response = client.post(
            "/api/circuits/generate-from-file",
            files={"file": ("q.png", png, "image/png")},
        )
        assert response.status_code == 200
        (record,) = _records(client)
    assert record.llm_vision_model == "qwen/qwen3.8-27b"
    assert record.input_meta["extraction_method"] == "image_vision"
    assert record.prompt == "Prepare a Bell pair on two qubits."


def test_no_secrets_headers_or_ips_in_stored_records(tmp_path):
    db_path = tmp_path / "research.db"
    fake = FakeLLM([bell_json(), LLMProviderError(f"upstream echoed {SECRET}")])
    application = _app(tmp_path, fake, groq_api_key=SECRET, llm_max_retries=1)
    headers = {"Authorization": f"Bearer {SECRET}", "X-Api-Key": SECRET, "X-Forwarded-For": "203.0.113.9"}
    with TestClient(application) as client:
        assert client.post(
            "/api/circuits/generate-and-simulate", json={"prompt": "bell"}, headers=headers
        ).status_code == 200
        assert client.post(
            "/api/circuits/generate", json={"prompt": "bell"}, headers=headers
        ).status_code == 502
        assert client.post(
            "/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 10}, headers=headers
        ).status_code == 200
        export = client.get("/api/research/export/jsonl").text
    assert len(export.strip().splitlines()) == 3
    raw = db_path.read_bytes()
    with sqlite3.connect(db_path) as connection:
        dump = "\n".join(connection.iterdump())
    for text in (export, dump, raw.decode("latin-1")):
        assert SECRET not in text
        assert "203.0.113.9" not in text
        assert "testclient" not in text
        assert "Bearer" not in text
        assert "authorization" not in text.lower()


def test_logging_failure_never_fails_the_request(tmp_path):
    application = _app(tmp_path)

    def explode(_record):
        raise RuntimeError("disk full")

    application.state.research.repository.add = explode
    with TestClient(application) as client:
        response = client.post("/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 10})
        failing = client.post("/api/circuits/generate", json={"prompt": "bell"})
    assert response.status_code == 200
    assert sum(response.json()["counts"].values()) == 10
    assert failing.status_code == 503


def test_unwritable_database_disables_tracking_without_breaking_requests(tmp_path):
    application = _app(tmp_path, research_db_path="/proc/does-not-exist/research.db")
    assert isinstance(application.state.research.repository, NullExperimentRepository)
    with TestClient(application) as client:
        response = client.post("/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 10})
        assert response.status_code == 200
        assert "x-experiment-id" not in response.headers
        assert client.get("/api/health").json()["research"] == {"tracking_enabled": False}
        disabled = client.get("/api/research/experiments")
    assert disabled.status_code == 503
    assert disabled.json()["error"]["code"] == "research_tracking_disabled"


def test_tracking_flag_off(tmp_path):
    application = _app(tmp_path, research_tracking_enabled=False)
    with TestClient(application) as client:
        assert client.post(
            "/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 10}
        ).status_code == 200
    assert not (tmp_path / "research.db").exists()


def test_records_persist_across_new_repository_and_app(tmp_path):
    db_path = tmp_path / "persist.db"
    with TestClient(_app(tmp_path, research_db_path=str(db_path))) as client:
        experiment_id = client.post(
            "/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 50}
        ).headers["x-experiment-id"]
        client.app.state.research.repository.engine.dispose()

    reopened = SqlAlchemyExperimentRepository(str(db_path))
    record = reopened.get(experiment_id)
    assert record is not None
    assert record.counts and sum(record.counts.values()) == 50
    assert record.circuit_spec["circuit_name"] == "Bell State"
    reopened.engine.dispose()

    with TestClient(_app(tmp_path, research_db_path=str(db_path))) as client:
        body = client.get(f"/api/research/experiments/{experiment_id}").json()
    assert body["id"] == experiment_id
    assert body["source"] == "reference_example"


# Response keys as they were before tracking existed. Tracking must add none.
SIMULATE_KEYS = {
    "spec",
    "validation",
    "shots",
    "counts",
    "probabilities",
    "metadata",
    "visualization",
    "learner_explanation",
}
GENERATE_KEYS = {"prompt", "source", "spec", "validation", "metadata"}
METADATA_KEYS = {"num_qubits", "num_clbits", "gates_applied", "simulator", "shots"}
LLM_METADATA_KEYS = METADATA_KEYS | {"provider", "model", "attempts"}
HEALTH_KEYS = {"status", "service", "api", "quantum_simulator", "pytorch", "llm", "uploads"}


def test_existing_response_shapes_are_unchanged(tmp_path):
    pdf = text_pdf(["Generate a Bell State using two qubits and measure both."])
    fake = FakeLLM([bell_json(), bell_json(), bell_json()])
    with TestClient(_app(tmp_path, fake)) as client:
        simulate = client.post("/api/circuits/simulate", json={"spec": BELL_SPEC, "shots": 10})
        generate = client.post("/api/circuits/generate", json={"prompt": "bell"})
        both = client.post("/api/circuits/generate-and-simulate", json={"prompt": "bell"})
        upload = client.post(
            "/api/circuits/generate-from-file",
            files={"file": ("q.pdf", pdf, "application/pdf")},
        )
        health = client.get("/api/health").json()
        examples = client.get("/api/circuits/examples").json()
        validate = client.post("/api/circuits/validate", json={"spec": BELL_SPEC}).json()

    assert set(simulate.json()) == SIMULATE_KEYS
    assert set(simulate.json()["metadata"]) == METADATA_KEYS
    assert set(generate.json()) == GENERATE_KEYS
    assert set(generate.json()["metadata"]) == {
        "provider", "model", "attempts", "num_qubits", "num_clbits", "gates_applied"
    }
    assert set(both.json()) == SIMULATE_KEYS | {"prompt", "source"}
    assert set(both.json()["metadata"]) == LLM_METADATA_KEYS
    assert set(upload.json()) == SIMULATE_KEYS | {"prompt", "source", "extraction"}
    assert HEALTH_KEYS <= set(health)
    assert set(health) - HEALTH_KEYS == {"research"}
    assert set(examples) == {"examples"}
    assert set(validate) == {"valid", "errors", "spec"}


def test_error_bodies_are_unchanged(client):
    response = client.post("/api/circuits/generate", json={"prompt": "bell"})
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message", "details"}

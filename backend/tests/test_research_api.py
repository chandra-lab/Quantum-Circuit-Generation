"""Research read endpoints, summary math, and JSONL export."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.research.evaluation import summarize_records
from app.research.records import ExperimentRecord

BASE = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def make_record(minutes: int = 0, **fields) -> ExperimentRecord:
    values = {
        "id": str(uuid.uuid4()),
        "created_at": BASE + timedelta(minutes=minutes),
        "source": "live_llm",
        "status": "succeeded",
    }
    values.update(fields)
    return ExperimentRecord(**values)


def ok_llm(minutes: int, generation_ms: float, simulation_ms: float, gates: dict[str, int],
           qubits: int, depth: int, **fields) -> ExperimentRecord:
    return make_record(
        minutes,
        generation_status="succeeded",
        generation_latency_ms=generation_ms,
        validation_status="passed",
        simulation_status="succeeded",
        simulation_latency_ms=simulation_ms,
        gate_counts=gates,
        gate_count=sum(gates.values()),
        num_qubits=qubits,
        depth=depth,
        **fields,
    )


@pytest.fixture
def seeded(client):
    repository = client.app.state.research.repository
    records = [
        ok_llm(0, 100.0, 10.0, {"h": 1, "cx": 1}, 2, 3),
        ok_llm(1, 200.0, 20.0, {"h": 1}, 1, 2),
        ok_llm(2, 600.0, 30.0, {"h": 1, "cx": 2}, 3, 4, source="file_prompt"),
        make_record(3, status="failed", generation_status="succeeded", generation_latency_ms=900.0,
                    validation_status="failed", validation_errors=["bad gate"],
                    simulation_status="not_reached", error_stage="validation",
                    error_code="validation_error"),
        make_record(4, status="failed", generation_status="failed", generation_latency_ms=50.0,
                    simulation_status="not_reached", error_stage="generation", error_code="llm_error"),
        make_record(5, status="failed", generation_status="not_reached",
                    simulation_status="not_reached", error_stage="configuration",
                    error_code="configuration_error"),
        make_record(6, source="benchmark", benchmark_mode="reference", run_id="run-1",
                    generation_status="not_applicable", validation_status="passed",
                    simulation_status="succeeded", simulation_latency_ms=5.0,
                    gate_counts={"x": 1}, num_qubits=1, depth=2,
                    evaluation={"structurally_matching": True, "functionally_verified": True}),
        make_record(7, source="direct_simulate", status="failed", generation_status="not_applicable",
                    validation_status="passed", simulation_status="failed", error_stage="simulation",
                    gate_counts={"h": 1}, num_qubits=1, depth=1),
    ]
    for record in records:
        repository.add(record)
    return records


def test_summary_math_with_sample_sizes(client, seeded):
    body = client.get("/api/research/summary").json()
    assert body["total_records"] == 8
    live = body["groups"]["live_llm"]
    assert live["n"] == 6
    assert live["succeeded"] == 3
    assert live["failed"] == 3
    assert live["stages"]["generation"] == {"attempted": 5, "succeeded": 4, "failed": 1}
    assert live["stages"]["validation"] == {"attempted": 4, "succeeded": 3, "failed": 1}
    assert live["stages"]["simulation"] == {"attempted": 3, "succeeded": 3, "failed": 0}
    assert live["failures_by_stage"] == {"configuration": 1, "generation": 1, "validation": 1}
    assert live["validation_success_rate"] == {"value": 0.75, "count": 3, "n": 4}
    assert live["simulation_success_rate"] == {"value": 1.0, "count": 3, "n": 3}
    # Latency averages use successful stages only: 100, 200, 600, 900.
    assert live["generation_latency_ms"]["n"] == 4
    assert live["generation_latency_ms"]["mean"] == pytest.approx(450.0)
    assert live["generation_latency_ms"]["median"] == pytest.approx(400.0)
    assert live["simulation_latency_ms"] == {"mean": 20.0, "median": 20.0, "max": 30.0, "n": 3}
    assert live["gates"] == {"frequency": {"cx": 3, "h": 3}, "n_circuits": 3}
    assert live["qubits"]["mean"] == pytest.approx(2.0)
    assert live["qubits"]["max"] == 3
    assert live["qubits"]["n"] == 3
    assert live["qubits"]["distribution"] == {"1": 1, "2": 1, "3": 1}
    assert live["depth"]["max"] == 4
    assert live["depth"]["distribution"] == {"2": 1, "3": 1, "4": 1}
    assert "benchmark" not in live

    bench = body["groups"]["benchmark_reference"]
    assert bench["n"] == 1
    assert bench["benchmark"]["functionally_verified"] == {"value": 1.0, "count": 1, "n": 1}
    assert body["groups"]["benchmark_llm"]["n"] == 0
    assert body["groups"]["benchmark_llm"]["validation_success_rate"] == {"value": None, "count": 0, "n": 0}

    direct = body["groups"]["direct_simulation"]
    assert direct["n"] == 1
    assert direct["simulation_success_rate"] == {"value": 0.0, "count": 0, "n": 1}

    by_source = body["by_source"]
    assert by_source["live_llm"]["n"] == 5
    assert by_source["file_prompt"]["n"] == 1
    assert by_source["benchmark"]["n"] == 1
    assert by_source["reference_example"]["n"] == 0


def test_summary_filters_by_source_and_time(client, seeded):
    by_source = client.get("/api/research/summary", params={"source": "file_prompt"}).json()
    assert by_source["total_records"] == 1
    assert by_source["groups"]["live_llm"]["n"] == 1
    window = client.get(
        "/api/research/summary",
        params={"since": (BASE + timedelta(minutes=1)).isoformat(),
                "until": (BASE + timedelta(minutes=3)).isoformat()},
    ).json()
    assert window["total_records"] == 3
    bad = client.get(
        "/api/research/summary",
        params={"since": (BASE + timedelta(days=1)).isoformat(), "until": BASE.isoformat()},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_time_range"


def test_summary_of_nothing_reports_n_zero():
    block = summarize_records([])
    assert block["n"] == 0
    assert block["generation_latency_ms"] == {"mean": None, "median": None, "max": None, "n": 0}
    assert block["validation_success_rate"]["value"] is None


def test_list_pagination_filters_and_order(client, seeded):
    first = client.get("/api/research/experiments", params={"limit": 3}).json()
    assert first["total"] == 8
    assert first["limit"] == 3 and first["offset"] == 0
    assert [item["id"] for item in first["items"]] == [r.id for r in reversed(seeded)][:3]
    second = client.get("/api/research/experiments", params={"limit": 3, "offset": 3}).json()
    assert [item["id"] for item in second["items"]] == [r.id for r in reversed(seeded)][3:6]
    assert "counts" not in first["items"][0]

    failed = client.get("/api/research/experiments", params={"status": "failed"}).json()
    assert failed["total"] == 4
    llm_failed = client.get(
        "/api/research/experiments", params={"status": "failed", "source": "live_llm"}
    ).json()
    assert llm_failed["total"] == 3
    by_run = client.get("/api/research/experiments", params={"run_id": "run-1"}).json()
    assert [item["id"] for item in by_run["items"]] == [seeded[6].id]


def test_list_rejects_bad_parameters(client):
    for params in ({"limit": 201}, {"limit": 0}, {"offset": -1}, {"source": "magic"}, {"status": "ok"}):
        response = client.get("/api/research/experiments", params=params)
        assert response.status_code == 422, params
        assert response.json()["error"]["code"] == "validation_error"


def test_detail_and_404(client, seeded):
    detail = client.get(f"/api/research/experiments/{seeded[3].id}").json()
    assert detail["validation_errors"] == ["bad gate"]
    assert detail["error_stage"] == "validation"
    missing = client.get(f"/api/research/experiments/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "experiment_not_found"


def test_jsonl_export_format_and_filters(client, seeded):
    response = client.get("/api/research/export/jsonl")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert "attachment" in response.headers["content-disposition"]
    lines = response.text.splitlines()
    assert len(lines) == 8
    assert response.text.endswith("\n")
    rows = [json.loads(line) for line in lines]
    assert [row["id"] for row in rows] == [record.id for record in seeded]
    assert set(rows[0]) == set(seeded[0].to_dict())
    assert rows[0]["created_at"].startswith("2026-01-01T12:00:00")

    failed = client.get("/api/research/export/jsonl", params={"status": "failed"}).text.splitlines()
    assert len(failed) == 4
    assert all(json.loads(line)["status"] == "failed" for line in failed)
    bench = client.get(
        "/api/research/export/jsonl", params={"source": "benchmark", "run_id": "run-1"}
    ).text.splitlines()
    assert [json.loads(line)["id"] for line in bench] == [seeded[6].id]
    empty = client.get("/api/research/export/jsonl", params={"run_id": "nope"})
    assert empty.status_code == 200 and empty.text == ""


def test_jsonl_export_streams_in_batches(client):
    repository = client.app.state.research.repository
    for index in range(1203):
        repository.add(make_record(index, source="direct_simulate"))
    lines = client.get("/api/research/export/jsonl").text.splitlines()
    assert len(lines) == 1203
    assert len({json.loads(line)["id"] for line in lines}) == 1203


def test_benchmark_catalog_lists_definitions(client):
    body = client.get("/api/research/benchmarks").json()
    assert body["tracking_enabled"] is True
    assert body["tolerance"] == 1e-6
    assert set(body["modes"]) == {"reference", "llm"}
    ids = [case["id"] for case in body["cases"]]
    assert ids == ["superposition", "bit-flip", "bell", "ghz-3"]
    bell = body["cases"][2]
    assert bell["expected"]["gate_multisets"] == [{"h": 1, "cx": 1}]
    assert bell["ideal_distribution"] == {"00": 0.5, "11": 0.5}
    assert bell["reference_spec"]["circuit_name"] == "Bell State"
    assert body["recent_runs"] == []

# LLM-Based Quantum Circuit Generation

A research framework that turns a natural-language description of a quantum problem into an executable circuit. A language model (Groq) returns a structured JSON circuit specification. The backend validates it with Pydantic, builds a Qiskit circuit through a restricted gate map, simulates it with Qiskit Aer, and returns an SVG diagram, counts, and probabilities. A React UI shows each of those artifacts, and every attempt can be recorded as a research experiment.

This repository is an MVP of that path. It does not report circuit-generation accuracy, and it does not claim that a language model has been evaluated, fine-tuned, or compared against a baseline. The only measured numbers in the repository come from the offline PyTorch classifier on synthetic data, documented in [`research/ml/README.md`](research/ml/README.md).

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Stack](#stack)
- [Quick start with Docker Compose](#quick-start-with-docker-compose)
- [GitHub Codespaces](#github-codespaces)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
  - [Learner and Pro modes](#learner-and-pro-modes)
  - [Image and PDF prompts](#image-and-pdf-prompts)
  - [Example prompts and reference circuits](#example-prompts-and-reference-circuits)
- [Circuit specification](#circuit-specification)
- [API](#api)
- [Research experiment tracking](#research-experiment-tracking)
- [PyTorch circuit classifier (research/ml)](#pytorch-circuit-classifier-researchml)
- [MATLAB validation workflow](#matlab-validation-workflow)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Security notes](#security-notes)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)

## What it does

1. **Prompt.** You type a question, or attach an image or PDF that contains one.
2. **Spec generation.** The backend asks the configured Groq model for a JSON circuit spec. It uses strict JSON schema mode and falls back to JSON object mode once if the model rejects schema mode. Malformed replies are retried up to `LLM_MAX_RETRIES` attempts with backoff. The model never writes Python.
3. **Validation.** Pydantic checks the spec against the [circuit schema](#circuit-specification) and the configured limits (`MAX_QUBITS`, `MAX_GATES`).
4. **Build.** `backend/app/quantum/builder.py` maps each gate name through a fixed `GATE_MAP` allowlist to a Qiskit call. User-supplied names never reach `getattr`, `eval`, or `exec`.
5. **Simulate.** Qiskit Aer runs the circuit for `shots` shots (default `SHOTS`, capped by `MAX_SHOTS`).
6. **Present.** The response carries the validated spec, an SVG of the circuit that was actually built, counts, probabilities (`count / shots`), and a rule-based plain-language explanation. The UI shows a diagram, a histogram, probability bars, and the raw spec.
7. **Record.** If research tracking is on, the attempt is stored in SQLite with its outcome at each stage, and the response carries an `X-Experiment-Id` header.

Four predefined reference circuits (Bell, superposition, bit flip, GHZ) simulate without a Groq key. The UI labels them as reference circuits, not model output. A missing key is a configuration error: the service never substitutes a template circuit for a model answer.

## Architecture

```mermaid
flowchart LR
  user[Researcher]
  ui[React UI]
  nginx[nginx /api proxy]
  api[FastAPI]
  extract[File extraction: pypdf / vision model]
  groq[Groq JSON output]
  validate[Pydantic validation]
  gates[Restricted gate map]
  qiskit[Qiskit QuantumCircuit]
  aer[Qiskit Aer]
  svg[Circuit SVG]
  research[(Research SQLite: experiments, benchmark_runs)]
  history[(Optional run history SQLite)]

  user --> ui
  ui -->|relative /api| nginx
  nginx --> api
  api --> extract
  extract --> groq
  api --> groq
  api --> validate
  validate --> gates
  gates --> qiskit
  qiskit --> aer
  qiskit --> svg
  api -.-> research
  api -.-> history
```

The browser talks only to the frontend origin. nginx proxies `/api` to the backend, so the UI uses relative URLs. Swagger is served on the published backend port at `/docs`.

Neither database is on the critical path. If SQLite cannot be opened or a write fails, the failure is logged and the request still returns its circuit result.

## Stack

| Layer | Choice |
| --- | --- |
| UI | React 18, Vite, TypeScript, Tailwind CSS, served by nginx |
| API | Python 3.11, FastAPI, Pydantic v2 |
| Language model | Groq via `GROQ_API_KEY`, `GROQ_MODEL` for specs, `GROQ_VISION_MODEL` for images and scanned PDFs |
| File prompts | `pypdf` for PDF text, `pypdfium2` and Pillow to render scanned pages |
| Quantum | Qiskit and Qiskit Aer, Matplotlib for the SVG |
| Research tracking | SQLite through SQLAlchemy 2.x, behind a repository interface |
| Machine learning | CPU PyTorch 2.6.0 installed in the backend image and reported by `/api/health`. The offline `research/ml` classifier has its own image |
| Runtime | Docker Compose. The host needs Docker only, not Python or Node |

## Quick start with Docker Compose

Install Docker ([Docker Desktop](https://docs.docker.com/desktop/) with the WSL 2 backend on Windows). From the repository root:

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# Optional: set GROQ_API_KEY in .env. Reference circuits work without it.
docker compose up --build
```

Then open:

- Frontend: http://localhost:8080
- Swagger: http://localhost:8000/docs

Stop with `docker compose down`. Research records live on the named volume `research-data` and survive `down`; `docker compose down -v` deletes them.

The first build downloads CPU PyTorch, Qiskit, and Aer. It is large and can take several minutes. The frontend container starts only after the backend health check passes (Aer must import). If port 8080 or 8000 is taken, change the host side of the `ports` entries in `docker-compose.yml`.

Check the Compose file without building: `docker compose config`.

For UI development without the frontend container, `npm run dev` in `frontend/` serves Vite on port 5173 and proxies `/api` to `http://localhost:8000`.

## GitHub Codespaces

The Codespace terminal runs inside the dev container, so the commands are the same as above but run from `/workspace`.

1. Open the repository in a Codespace. If the Codespace was created before the Docker-in-Docker feature was added, run **Codespaces: Rebuild Container** from the Command Palette, or create a new Codespace. Reloading the window keeps the old image and mount.
2. From `/workspace`, run `docker compose up --build`.
3. Open forwarded port **8080** (labelled Frontend) for the UI and port **8000** with `/docs` for Swagger.

How it fits together:

- `.devcontainer/devcontainer.json` attaches VS Code to the `workspace` service in `.devcontainer/compose.workspace.yml`. That service is only the attach target; it bind-mounts the repository root at `/workspace` and does not run the app.
- The `ghcr.io/devcontainers/features/docker-in-docker` feature installs Docker, Compose v2, and a daemon inside that container (which is why it is `privileged`). The app containers are started against that daemon, so their ports listen in the dev container and Codespaces forwards 8080 and 8000.
- Both forwarded ports are set to `"visibility": "public"` so a preview link can be shared. See [Security notes](#security-notes).
- `.env.example` is copied to `.env` when `.env` is absent. Set a Codespaces secret named `GROQ_API_KEY`, or edit `.env`.
- The `research-data` volume lives in the docker-in-docker daemon's storage. It survives stopping and restarting the Codespace; rebuilding the dev container can discard it.
- After changing the dev container definition, run **Codespaces: Rebuild Container** again.

MATLAB is not available in the Docker images, the dev container, or Codespaces.

## Configuration

Copy `.env.example` to `.env`. Compose substitutes these into the backend container (`MAX_UPLOAD_MB` also goes to the frontend's nginx). Restart the containers after editing `.env`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Groq API key. Empty means only reference circuits and user-supplied specs can run |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model for JSON circuit specs |
| `GROQ_VISION_MODEL` | `qwen/qwen3.8-27b` | Groq model with image input, used only for images and scanned PDF pages |
| `GROQ_TIMEOUT_SECONDS` | `45` | Timeout for one Groq response |
| `MAX_QUBITS` | `8` | Cap on qubits and classical bits in a spec (at most 16) |
| `MAX_SHOTS` | `10000` | Upper bound for `shots` |
| `SHOTS` | `1000` | Shots when a request omits `shots`. Cannot exceed `MAX_SHOTS` |
| `LLM_MAX_RETRIES` | `3` | Attempts to get a valid JSON spec, including the first (1 to 6) |
| `CORS_ORIGINS` | `http://localhost:8080,http://localhost:5173` | Origins allowed to call the backend directly |
| `MAX_REQUEST_BYTES` | `65536` | Body size limit for JSON endpoints |
| `MAX_UPLOAD_MB` | `10` | Largest image or PDF for file prompts (1 to 14). Enforced by the browser, nginx, and the backend |
| `MAX_PDF_PAGES` | `10` | PDF pages read for text |
| `PDF_VISION_PAGES` | `3` | Pages of a scanned PDF rendered for the vision model (1 to 3) |
| `MAX_EXTRACTED_CHARS` | `6000` | Characters of extracted file text passed to spec generation |
| `MAX_PROMPT_CHARS` | `4000` | Maximum prompt length |
| `MAX_GATES` | `128` | Maximum gates in one spec |
| `HISTORY_ENABLED` | `true` | Optional write-only run log in SQLite |
| `HISTORY_DATABASE_PATH` | `/tmp/qcg-history.db` in Compose | Run log location. In Compose it is inside the container and not persisted |
| `RESEARCH_TRACKING_ENABLED` | `true` | Record one experiment per circuit attempt. `false` stops recording and the research read endpoints return 503 |
| `RESEARCH_DB_PATH` | `/data/research.db` in Compose, `data/research.db` locally | SQLite file path or a full SQLAlchemy URL |
| `GIT_SHA` | empty | Optional, stored on each experiment record |

Two more variables are read by `docker-compose.yml` only for the `research` profile: `RESEARCH_UID` and `RESEARCH_GID` (default `1000`), the user the ML container writes as.

## Using the app

### Learner and Pro modes

A **Learner / Pro** toggle sits in the page header. It is a keyboard-accessible radio group, and the choice is stored in `localStorage` under `qcg.viewMode`.

- **Pro** (default) is the full technical view: stats, gate list, circuit diagram, counts, probabilities, and the raw spec JSON.
- **Learner** explains the same result in plain language: what the circuit is for, what each gate does in order, what the measurements store and how to read Qiskit bitstrings (the rightmost character is classical bit 0), the outcome percentages and why they vary with shot noise, a "Key idea" for recognised patterns (superposition, Bell, GHZ, bit flip), and the validation status. The diagram and histogram stay visible; the technical details move behind **Show technical details**.

Explanations come from fixed rules in `backend/app/services/explanation.py` applied to the validated spec and the simulator counts. No language model is called. Successful simulate responses carry a `learner_explanation` object, and `validation_error` (422) and `measurements_required` (400) error bodies carry one that explains each validation detail.

### Image and PDF prompts

Attach one PNG, JPEG, WebP, or PDF with **Attach image or PDF**, by drag and drop, or by pasting an image. Typed text is optional; when given, it is passed as extra instructions. The file goes to `POST /api/circuits/generate-from-file`, which extracts the question and then runs the same generation, validation, build, and simulation as a typed prompt. The UI shows the extracted text under **Extracted from your file**, and **Edit and regenerate** moves it into the prompt box.

| Input | How it is read |
| --- | --- |
| PDF with a text layer | `pypdf` extracts text from the first `MAX_PDF_PAGES` pages. No model is involved |
| Scanned PDF (fewer than 20 letters and digits in those pages) | The first `PDF_VISION_PAGES` pages are rendered to JPEG in memory with `pypdfium2` and sent to `GROQ_VISION_MODEL` |
| Image | `GROQ_VISION_MODEL` transcribes the question, including any drawn circuit. Text in the image is treated as content, and the model replies `NO_QUANTUM_CONTENT` when there is no quantum question |

Extracted text is capped at `MAX_EXTRACTED_CHARS` and fed to the normal spec prompt, so the vision model's output only ever becomes text that goes back through the validator.

Limits and checks:

- One file per request, at most `MAX_UPLOAD_MB` (14 at most, so the base64 image stays under Groq's 20 MB request limit). nginx applies that limit on this route only; the JSON endpoints keep `MAX_REQUEST_BYTES`.
- The declared MIME type must be one of the four allowed types, and the file's magic bytes must match it.
- Uploads are read into memory and not saved. nginx streams them without buffering to disk.
- Without `GROQ_API_KEY`, an image or scanned PDF returns 503 `configuration_error`. A text PDF is still extracted, and the 503 body includes `extraction`.

| Status | Code | When |
| --- | --- | --- |
| 413 | `file_too_large` | File exceeds `MAX_UPLOAD_MB` |
| 415 | `unsupported_media_type` | Not PNG, JPEG, WebP, or PDF, or the bytes do not match the declared type |
| 422 | `extraction_empty` | No question could be read, including a `NO_QUANTUM_CONTENT` reply |
| 422 | `unreadable_file` | The PDF is damaged or password protected |
| 422 | `validation_error` | The `file` field is missing, or the generated spec failed validation |

### Example prompts and reference circuits

The UI offers these prompts (from `backend/app/quantum/examples.py`):

1. Generate a Bell State using two qubits.
2. Create a quantum superposition using a Hadamard gate.
3. Create a quantum circuit with three qubits that prepares a GHZ state: Hadamard on qubit 0, CNOT from 0 to 1, CNOT from 0 to 2, and measure all three qubits.
4. Apply X, H, and CNOT gates to a quantum circuit.
5. Create a quantum measurement circuit.
6. Quantum bit flip: prepare one qubit in the zero state, apply a single X gate, and measure that qubit.

Prompts 1, 2, 3, and 6 have predefined reference circuits that run without a key. Prompts 4 and 5 are open-ended and only run through the language model. On an ideal simulator the reference circuits should give, up to shot noise: Bell about half `00` and half `11`; superposition about half `0` and half `1`; bit flip all `1`; GHZ about half `000` and half `111`.

## Circuit specification

```json
{
  "circuit_name": "Bell State",
  "num_qubits": 2,
  "num_clbits": 2,
  "gates": [
    {"gate": "h", "qubits": [0]},
    {"gate": "cx", "qubits": [0, 1]}
  ],
  "measurements": [
    {"qubit": 0, "clbit": 0},
    {"qubit": 1, "clbit": 1}
  ],
  "description": "Creates an entangled Bell state."
}
```

- Supported gates (`backend/app/quantum/gates.py`): `i`, `x`, `y`, `z`, `h`, `s`, `t`, `rx`, `ry`, `rz`, `cx`, `cz`, `swap`. Names are accepted in any case and stored in lowercase.
- `rx`, `ry`, and `rz` require a finite numeric `parameter` in radians. Other gates must not have one.
- `cx` and `cz` qubits are `[control, target]` and must differ. `swap` qubits must differ.
- Measurement clbits cannot collide. `num_qubits` and `num_clbits` must cover every index and stay within `MAX_QUBITS`.
- Simulation requires at least one measurement. Bitstrings follow Qiskit order: the rightmost bit is classical bit 0.

## API

All JSON errors share one shape:

```json
{"error": {"code": "validation_error", "message": "Human-readable summary.", "details": ["field level messages"]}}
```

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Status, Aer availability, PyTorch availability and version, Groq configured flag and model names, upload limits, `research.tracking_enabled` |
| `GET` | `/api/circuits/examples` | Example prompts and the predefined reference specs |
| `POST` | `/api/circuits/validate` | Body is a spec or `{"spec": {...}}`. Returns `valid`, `errors`, and the normalized spec |
| `POST` | `/api/circuits/simulate` | `{"spec": {...}, "shots": 1000}`. Counts, probabilities, SVG, `learner_explanation`. No key required |
| `POST` | `/api/circuits/generate` | `{"prompt": "..."}`. Spec, validation status, model metadata |
| `POST` | `/api/circuits/generate-and-simulate` | `{"prompt": "...", "shots": 1000}`. Generation plus simulation |
| `POST` | `/api/circuits/generate-from-file` | Multipart `file`, optional `prompt`, optional `shots`. Generate-and-simulate response plus `extraction` |
| `GET` | `/api/research/experiments` | Records, newest first. Query `source`, `status`, `run_id`, `since`, `until`, `limit` (1 to 200, default 50), `offset` |
| `GET` | `/api/research/experiments/{experiment_id}` | One full record, or 404 `experiment_not_found` |
| `GET` | `/api/research/summary` | Evaluation summary per group and source. Query `source`, `since`, `until` |
| `GET` | `/api/research/benchmarks` | Benchmark definitions, validation criteria, modes, and the 10 most recent runs |
| `POST` | `/api/research/benchmarks/run` | `{"mode": "reference" \| "llm", "benchmark_ids"?, "shots"?, "seed"?, "repeats"?}` (repeats 1 to 10) |
| `GET` | `/api/research/export/jsonl` | Records as `application/x-ndjson`, oldest first, with the list filters |

The four tracked circuit endpoints (`simulate`, `generate`, `generate-and-simulate`, `generate-from-file`) return an `X-Experiment-Id` header when tracking is on; their JSON bodies are unchanged.

Status codes: 400 `invalid_prompt` or `invalid_shots`, 413 `payload_too_large` or `file_too_large`, 422 `validation_error`, 429 `rate_limit` from Groq, 502 `llm_malformed_json` or `llm_error`, 503 `configuration_error` (no key) or `research_tracking_disabled`, 504 `llm_timeout`.

## Research experiment tracking

The code is in `backend/app/research/`. It is separate from the offline PyTorch classifier in `research/ml`.

### How it hooks in

Each tracked circuit route has a FastAPI dependency (`track_experiment` in `dependencies.py`) that opens one attempt before the handler runs and saves it afterwards, so every attempt produces exactly one record, including failures. The workflow functions report progress through small calls in `probe.py` (prompt, spec, validation, simulation, timings) that do nothing when no attempt is open. Exceptions pass through unchanged, so status codes and bodies are unaffected. If a write fails, it is logged and the request continues. If the database cannot be opened at startup, tracking turns itself off and the research read endpoints return 503 `research_tracking_disabled`.

Requests rejected before a handler runs (413 from the size limit, 422 for a malformed body) are not recorded.

### What is recorded

| Field | Meaning |
| --- | --- |
| `id`, `created_at`, `endpoint` | UUID, UTC timestamp, request path |
| `source` | `live_llm`, `file_prompt`, `direct_simulate`, `reference_example` (a `/simulate` spec identical to a reference spec), or `benchmark` |
| `prompt`, `input_meta` | Typed prompt, or for files the extracted text, media type, size, extraction method, page counts, and instructions |
| `llm_provider`, `llm_model`, `llm_vision_model`, `llm_attempts` | Provider and configured models |
| `generation_status`, `generation_latency_ms` | `succeeded`, `failed`, `not_reached`, or `not_applicable`. Latency includes retries |
| `circuit_spec`, `validation_status`, `validation_errors` | The spec is kept even when it fails validation |
| `num_qubits`, `num_clbits`, `gate_count`, `gate_counts`, `depth` | Set once the circuit validates. Depth is Qiskit's, measurements included |
| `simulation_status`, `shots`, `seed`, `counts`, `probabilities`, `simulation_latency_ms` | `simulation_status` is `succeeded`, `failed`, `not_reached`, or `not_requested` |
| `status`, `http_status`, `error_stage`, `error_code`, `error_message` | Stage is `request`, `configuration`, `extraction`, `generation`, `validation`, or `simulation` |
| `run_id`, `benchmark_id`, `benchmark_mode`, `evaluation` | Benchmark records only |
| `app_version`, `git_sha` | `git_sha` from `GIT_SHA` |

Never recorded: API keys, request headers, client IPs, uploaded file bytes, and filenames. Any occurrence of `GROQ_API_KEY` in a record is replaced with `[REDACTED]` before writing.

### Storage

Two tables, `experiments` and `benchmark_runs`, created at startup. Code talks to an `ExperimentRepository` interface (`repository.py`). `RESEARCH_DB_PATH` accepts a SQLAlchemy URL, so another database needs only a driver package and a URL. In Compose the backend mounts the named volume `research-data` at `/data`. To back up: `docker compose cp backend:/data/research.db ./research.db`.

### Evaluation levels

- **Generated**: the model (or the reference) produced circuit JSON.
- **Validated**: the JSON passed the schema and limits. Validation is never treated as correctness.
- **Structurally matching** (benchmarks): same qubit and clbit counts, a gate-name multiset equal to one of the allowed ones, and the same measured qubits. Gate order and operands are not compared.
- **Functionally verified** (benchmarks): the exact outcome distribution from the circuit's Qiskit `Statevector`, with the spec's measurement wiring, is within total variation distance (TVD) `1e-6` of the ideal distribution.

Structural and functional results are separate booleans; each benchmark case reports a `state`, the furthest level it reached. A sampled TVD between Aer counts and the ideal distribution is reported with its `n` for information only.

`GET /api/research/summary` reports totals, per-stage success and failure counts, failures by stage, validation and simulation success rates, mean and median latencies, gate frequency, and qubit and depth distributions. Every rate and average carries its sample size `n`. Records are grouped as `live_llm` (typed and file prompts), `direct_simulation`, `benchmark_reference`, and `benchmark_llm`; no number mixes benchmark and live traffic.

### Benchmarks

Four cases in `backend/app/research/benchmarks/cases.json`: single-qubit superposition, bit flip, Bell state, and three-qubit GHZ. Each has a prompt, a reference spec from the reference examples, expected properties, and an ideal distribution.

- **`reference` mode** runs the reference specs through validation and Aer. It needs no key. It is a pipeline self-check and says nothing about LLM accuracy.
- **`llm` mode** sends each prompt through the normal generate-and-simulate workflow. Without a key it returns 503 `configuration_error` and the run is stored as failed.

Each run gets a `run_id`, and each case becomes an experiment record. Aer is seeded with `seed + repeat`; when no seed is given, one is chosen and returned.

```bash
# API, through the frontend proxy
curl -X POST http://localhost:8080/api/research/benchmarks/run \
  -H 'Content-Type: application/json' \
  -d '{"mode": "reference", "seed": 1234, "shots": 1000}'

# CLI inside the backend container
docker compose exec backend python -m app.research.benchmarks list
docker compose exec backend python -m app.research.benchmarks run --mode reference --seed 1234
docker compose exec backend python -m app.research.benchmarks run --mode llm --seed 1234 --repeats 3
docker compose cp backend:/data/runs ./benchmark-runs
```

CLI options: `--mode reference|llm` (default `reference`), `--ids <id> ...`, `--shots N`, `--seed N`, `--repeats 1..10`, `--output PATH` (default `runs/benchmark-<ts>.json`; `<ts>` becomes a UTC timestamp, and a relative path is placed next to the database, so in Compose it lands in `/data/runs/` on the volume). Records also go to the research database. The CLI exits with code 2 on a configuration error.

### JSONL export

```bash
curl -o experiments.jsonl "http://localhost:8080/api/research/export/jsonl?source=benchmark&status=succeeded"
```

One full record per line, oldest first, streamed from the database in batches.

### Research page

The **Research Experiments** link in the top navigation (`#/research`) opens summary cards per group, gate-frequency and qubit/depth charts, a paginated history table with source and status filters, a detail drawer with the full record, the benchmark runner, and an **Export JSONL** button. LLM mode is disabled with a note when `/api/health` reports no Groq key, or after a 503. Everything shown comes from stored records.

## PyTorch circuit classifier (research/ml)

`research/ml/` is a small offline PyTorch experiment that **classifies synthetic, rule-labelled circuit specs** into seven structural categories with an MLP. **It does not generate circuits**, the web app does not call it, and it makes no claim that PyTorch improves circuit generation. Its results come from a small synthetic dataset and say nothing about real-world performance.

It has its own requirements (CPU torch and numpy) and its own image. The `research` Compose service is behind a profile, so `docker compose up` neither builds nor starts it:

```bash
docker compose --profile research build research
docker compose --profile research run --rm research generate-dataset
docker compose --profile research run --rm research train
docker compose --profile research run --rm research train --config configs/extended.json
docker compose --profile research run --rm research evaluate --run-dir runs/<run-name>
docker compose --profile research run --rm research features --set extended
docker compose --profile research run --rm --entrypoint pytest research
```

The service bind-mounts `research/ml/runs` and `research/ml/data` (both git-ignored apart from their READMEs) and `research/ml/configs` read-only. On Linux with a uid other than 1000, set `RESEARCH_UID=$(id -u) RESEARCH_GID=$(id -g)`.

The `qcg_ml` package never imports the backend, and the API never imports `qcg_ml`. A backend test checks that creating the FastAPI app does not import torch, and an ML test checks the same for the dataset and feature code. Features, dataset, model, outputs, reproducibility, the measured single-run results, and limitations are documented in [`research/ml/README.md`](research/ml/README.md).

## MATLAB validation workflow

`matlab/` is an optional offline cross-check that rebuilds the reference circuits with the MATLAB Support Package for Quantum Computing and compares them with Qiskit. **MATLAB is not installed in the Docker images, the dev container, or Codespaces**, and the app and the Python tests do not need it. It requires a licensed MATLAB R2023a or later plus that support package.

1. **Export** Qiskit results with the backend CLI `app.tools.export_for_matlab` (exact `Statevector` probabilities, seeded Aer counts, defaults 4096 shots and seed 1234). A generated copy is committed in `matlab/data/qiskit_results/`. To regenerate it from the repository root:

   ```bash
   docker compose run --rm --no-deps --user "$(id -u):$(id -g)" \
     -v "$(pwd)/matlab/data/qiskit_results:/export" \
     backend python -m app.tools.export_for_matlab --output-dir /export
   ```

   Without Docker, run `python -m app.tools.export_for_matlab` from `backend/`.

2. **Run in MATLAB** from `matlab/`: `run_validation` (simulate, compare, write reports and plots to `matlab/results/`) and `run_tests` (`matlab.unittest` suite).

The MATLAB code has been syntax-checked but not executed in this repository's environment, and no MATLAB results are committed. Prerequisites, the export format, gate mapping, bit-order handling, comparison methodology, and the Python twin `matlab/tools/compare.py` are documented in [`matlab/README.md`](matlab/README.md).

## Testing

None of the test suites call Groq. They use deterministic specs, fake providers, in-memory PDFs, and temporary SQLite files.

Backend (pytest), from `backend/`:

```bash
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest
```

This covers the API, validation, simulation, explanations, file prompts, research tracking, benchmarks, the research API, the MATLAB export, and a check that creating the app does not import torch. `requirements.txt` does not install PyTorch, so `/api/health` reports it unavailable in a local venv.

Frontend (Vitest), from `frontend/`:

```bash
npm ci
npm test
npm run typecheck
npm run build
```

`ResultsPanel.pro.test.tsx` snapshots the Pro view markup, and `ResearchPage.test.tsx` covers the Research page with a mocked `fetch`.

research/ml (pytest), in Docker or from `research/ml/` after `pip install -r requirements.txt`:

```bash
docker compose --profile research run --rm --entrypoint pytest research
```

MATLAB Python twin, from the repository root (standard library and pytest only):

```bash
python -m pytest matlab/tools
```

## Project structure

```
backend/app/api            circuit and health routes
backend/app/core           settings and error types
backend/app/schemas        circuit spec (Pydantic)
backend/app/services       workflows, file extraction, explanations, run history, Groq provider (llm/)
backend/app/quantum        gate allowlist, builder, Aer simulator, SVG, reference specs
backend/app/research       experiment tracking, repository, evaluation, benchmarks, /api/research routes
backend/app/tools          export_for_matlab CLI
backend/app/utils          secret redaction and shot limits
backend/tests              pytest
frontend/src/pages         workbench page and Research Experiments page
frontend/src/components    UI components (research/ holds the Research page pieces)
frontend/src/hooks         workbench, research, view mode, and hash routing state
frontend/src/services      API clients
frontend/src/types         shared response types
frontend/nginx.conf.template  nginx config with the /api proxy and upload limit
research/ml                offline PyTorch classifier, own image (see research/ml/README.md)
matlab                     optional MATLAB cross-check (see matlab/README.md)
.devcontainer              Codespaces dev container
docker-compose.yml         backend, frontend, and the profiled research service
```

Another language-model provider can implement `CircuitLLM` in `backend/app/services/llm/base.py` (`complete` for specs, `transcribe_images` for file prompts). Only the Groq adapter exists.

## Security notes

- `GROQ_API_KEY` is read only by the backend. It is not sent to the browser or included in `/api/health`, it is redacted from log lines, and it is replaced with `[REDACTED]` if it would appear in an experiment record. Do not commit `.env`.
- The model returns data, not code. Gates are applied only through the `GATE_MAP` allowlist; there is no `eval`, `exec`, or `getattr` on model output.
- Request bodies are capped (`MAX_REQUEST_BYTES`, `MAX_UPLOAD_MB`), as are prompt length, qubits, gates, shots, and LLM attempts.
- Uploads must match an allowed MIME type and its magic bytes, are kept in memory, and are not stored.
- Experiment records exclude headers, client IPs, file bytes, and filenames.
- The backend container runs as a non-root user (uid 10001).
- **There is no authentication.** Anyone who can reach the app can generate circuits (spending your Groq quota), run LLM benchmarks, and read or export every experiment record, including prompts. The Codespaces ports are marked public in `devcontainer.json`; change that to private if you do not want a shareable URL. Do not expose the stack on an untrusted network as is.
- `CORS_ORIGINS` limits direct browser calls to port 8000. The Compose UI does not need it because nginx makes `/api` same-origin.

## Troubleshooting

- **503 `configuration_error`.** `GROQ_API_KEY` is empty. Reference circuits still simulate. Restart the backend after editing `.env`.
- **503 `research_tracking_disabled`.** `RESEARCH_TRACKING_ENABLED` is `false` or the database at `RESEARCH_DB_PATH` could not be opened. Circuit endpoints keep working.
- **429 `rate_limit`.** Groq asked the client to slow down. The service already backs off; wait and retry.
- **502 `llm_malformed_json` or `llm_error`.** The reply was not a usable spec, or the HTTP call failed. Rephrase, confirm the key, and confirm `GROQ_MODEL` supports JSON output.
- **422 `validation_error`.** Unknown gate, index outside the register, bad angle, or too many qubits. `details` names the problem.
- **400 `invalid_shots`.** `shots` is below 1 or above `MAX_SHOTS`.
- **413 `payload_too_large` / `file_too_large`.** The body exceeded `MAX_REQUEST_BYTES` or `MAX_UPLOAD_MB`. nginx's limit covers the whole multipart body, so a file just under the limit can still be stopped. Restart both containers after changing `MAX_UPLOAD_MB`.
- **415 `unsupported_media_type`.** Use PNG, JPEG, WebP, or PDF; renamed files are rejected.
- **422 `extraction_empty`.** Nothing readable was found. Crop or retake the photo, or type the question.
- **Frontend cannot reach the API.** Use http://localhost:8080 so the browser stays on the nginx origin.
- **`docker: command not found` in a Codespace, or an empty `workspace` folder.** Run **Codespaces: Rebuild Container** (or create a new Codespace); reloading the window does not install the Docker feature or remount the folder.
- **Codespace preview is blank.** The frontend starts only after the backend health check passes; ports 8080 and 8000 appear once the containers listen.
- **Port already allocated.** Change the host port in `docker-compose.yml`, and add the new frontend origin to `CORS_ORIGINS` if the browser calls the API directly.

## Known limitations

- No language-model evaluation results are reported. The benchmark harness exists, but no LLM benchmark results are committed, and `reference` mode only checks the pipeline.
- The benchmark suite has four small cases (at most three qubits).
- No fine-tuning. The only trained model is the offline synthetic-data classifier in `research/ml`, which is not used by the app and does not generate circuits.
- One live LLM adapter (Groq).
- No circuit optimizer or transpilation beyond what Aer runs directly. Noiseless simulation only: no noise models or hardware backends.
- `MAX_QUBITS` defaults to 8 and cannot exceed 16.
- Validation checks structure, not intent; a valid spec can still be the wrong circuit.
- File prompts take one file at a time. Scan detection is per document, so a PDF mixing text and scanned pages is read from its text layer only. Vision transcription of drawn circuits and text extraction from multi-column or equation-heavy PDFs can be wrong; check the extracted text.
- The optional run history (`HISTORY_*`) is a write-only log with no API, and in Compose its default path is not persisted. Research tracking is the persistent record.
- No authentication or multi-user separation.
- The MATLAB workflow has not been executed in this repository's environment.

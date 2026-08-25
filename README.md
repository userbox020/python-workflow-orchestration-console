# Python Workflow Lifecycle Console

A compact, local REST API that stores workflows and their transition history in relational SQL.
It demonstrates Python service boundaries, explicit state-machine rules, API validation, atomic
SQLite updates, tests, and CI. It is a portfolio demonstration, not a claim of commercial use.
It tracks lifecycle state only: it is not a scheduler, DAG engine, worker, or automatic retry
executor.

## Capabilities

- Create, retrieve, filter, and page through workflows.
- Move workflows through guarded states: `pending`, `running`, `completed`, `failed`, and
  `cancelled`.
- Record every accepted transition as an immutable event related to its workflow.
- Reject missing records, invalid transitions, stale concurrent updates, and malformed input with
  structured errors.
- Persist locally using parameterized SQLite queries and foreign-key constraints.
- Serve generated OpenAPI documentation at `/docs` and `/redoc`.

## Quickstart

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
uvicorn workflow_console.api:app --reload
```

The default database is `data/workflows.db`. Override it locally with
`WORKFLOW_DATABASE_PATH`; no credentials or external services are required.

```bash
curl -X POST http://127.0.0.1:8000/workflows \
  -H "Content-Type: application/json" \
  -d '{"name":"Prepare release notes","payload":{"version":"1.2.0"}}'
```

See [`docs/api.md`](docs/api.md) for the endpoint contract and
[`docs/architecture.md`](docs/architecture.md) for design decisions.

## State Machine

```text
pending --start--> running --complete--> completed
   |                  |  \
   |                  |   +--fail--> failed --retry--> running
   |                  |
   +----cancel--------+-----------------------------> cancelled
```

Clients request a target state rather than an action name. Terminal states (`completed`,
`cancelled`) cannot transition. An update and its event are committed in one SQL transaction.

## Verification

Run the same checks as CI:

```bash
ruff check src tests
python -m compileall -q src tests
pytest
pip-audit
```

The CI audit is a bounded advisory scan of the installed Python dependencies. It is one publish-time
check and does not replace broader security review.

## Repository Layout

```text
src/workflow_console/   API, contracts, state machine, service, and SQLite repository
tests/                  unit and API/integration tests
docs/                   API and architecture notes
.github/workflows/      continuous integration
```

## Scope

SQLite and synchronous request handling keep the demo inspectable and easy to run. Production
evolution could use PostgreSQL, migrations, authenticated actors, background workers, idempotency
keys, and distributed tracing. Those capabilities are intentionally not implied here.

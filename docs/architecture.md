# Lightweight System-Design Notes

This is a small lifecycle state API, not a scheduler, DAG engine, task runner, or automatic retry
executor.

## Lightweight System-Design Diagram

```text
HTTP / OpenAPI (FastAPI)
          |
          v
WorkflowService -----> StateMachine (pure transition rules)
          |
          v
SQLiteWorkflowRepository -----> workflows
                         `-----> workflow_events (foreign key)
```

- **API contracts** validate transport input and translate domain failures to stable HTTP errors.
- **Service** coordinates state rules and persistence without depending on FastAPI.
- **State machine** is a pure mapping, making lifecycle behavior explicit and unit-testable.
- **Repository** owns SQL, row mapping, transactions, and optimistic version checks.

## Relational Model

`workflows` is the current projection. `workflow_events` is an append-only history with a foreign key
to `workflows.id`; deleting a workflow would cascade to its events. Status checks constrain both
tables to known values. An index supports status-filtered listings, and another supports ordered event
reads.

Creation inserts the workflow and initial event in one transaction. Transition uses
`UPDATE ... WHERE id = ? AND version = ?`, then inserts its event before commit. Parameter binding is
used for values; selectable SQL fragments are fixed in code.

## Error And Concurrency Model

Validation fails before service execution. Missing records map to 404. Illegal lifecycle changes map
to 409. If two requests read the same version, only one conditional update succeeds; the loser gets a
409 and can re-read. SQLite write locking supplies transaction serialization for this single-process
demo.

## Tradeoffs

- Synchronous SQLite is simple and durable locally, but unsuitable for high write concurrency.
- JSON payloads permit varied workflow inputs, while normalized workflow/event metadata remains SQL
  queryable. Payload-specific querying would require a stronger schema or projections.
- Event rows explain accepted changes but are not a complete event-sourcing system.
- Schema creation is intentionally embedded for a fresh demo database; deployed systems should use
  reviewed migrations.
- Authentication, authorization, queues, retries, and external side effects are outside this demo's
  scope.

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from workflow_console.domain import (
    ConcurrentUpdateError,
    Workflow,
    WorkflowEvent,
    WorkflowStatus,
)

STATUSES = "'pending', 'running', 'completed', 'failed', 'cancelled'"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 120),
    status TEXT NOT NULL CHECK(status IN ({STATUSES})),
    payload TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    from_status TEXT CHECK(from_status IS NULL OR from_status IN ({STATUSES})),
    to_status TEXT NOT NULL CHECK(to_status IN ({STATUSES})),
    note TEXT CHECK(note IS NULL OR length(note) <= 500),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_workflows_status_created
    ON workflows(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_workflow_id_id
    ON workflow_events(workflow_id, id);
"""


class SQLiteWorkflowRepository:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def ping(self) -> None:
        with self._connect() as connection:
            connection.execute("SELECT 1").fetchone()

    def create(self, name: str, payload: dict[str, Any]) -> Workflow:
        workflow_id = str(uuid4())
        now = datetime.now(UTC)
        timestamp = now.isoformat()
        serialized_payload = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO workflows
                    (id, name, status, payload, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    workflow_id,
                    name,
                    WorkflowStatus.PENDING.value,
                    serialized_payload,
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT INTO workflow_events
                    (workflow_id, from_status, to_status, note, created_at)
                VALUES (?, NULL, ?, ?, ?)
                """,
                (workflow_id, WorkflowStatus.PENDING.value, "Workflow created", timestamp),
            )
        return Workflow(
            id=workflow_id,
            name=name,
            status=WorkflowStatus.PENDING,
            payload=payload,
            version=1,
            created_at=now,
            updated_at=now,
        )

    def get(self, workflow_id: str) -> Workflow | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
        return self._to_workflow(row) if row else None

    def list(
        self,
        *,
        status: WorkflowStatus | None,
        limit: int,
        offset: int,
    ) -> list[Workflow]:
        query = "SELECT * FROM workflows"
        parameters: list[Any] = []
        if status is not None:
            query += " WHERE status = ?"
            parameters.append(status.value)
        query += " ORDER BY created_at DESC, id ASC LIMIT ? OFFSET ?"
        parameters.extend((limit, offset))
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._to_workflow(row) for row in rows]

    def transition(
        self,
        workflow: Workflow,
        target: WorkflowStatus,
        note: str | None,
    ) -> Workflow:
        now = datetime.now(UTC)
        timestamp = now.isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE workflows
                SET status = ?, version = version + 1, updated_at = ?
                WHERE id = ? AND version = ?
                """,
                (target.value, timestamp, workflow.id, workflow.version),
            )
            if cursor.rowcount != 1:
                raise ConcurrentUpdateError(workflow.id)
            connection.execute(
                """
                INSERT INTO workflow_events
                    (workflow_id, from_status, to_status, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (workflow.id, workflow.status.value, target.value, note, timestamp),
            )
        return Workflow(
            id=workflow.id,
            name=workflow.name,
            status=target,
            payload=workflow.payload,
            version=workflow.version + 1,
            created_at=workflow.created_at,
            updated_at=now,
        )

    def events(self, workflow_id: str) -> list[WorkflowEvent]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM workflow_events WHERE workflow_id = ? ORDER BY id",
                (workflow_id,),
            ).fetchall()
        return [self._to_event(row) for row in rows]

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _to_workflow(row: sqlite3.Row) -> Workflow:
        return Workflow(
            id=row["id"],
            name=row["name"],
            status=WorkflowStatus(row["status"]),
            payload=json.loads(row["payload"]),
            version=row["version"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    @staticmethod
    def _to_event(row: sqlite3.Row) -> WorkflowEvent:
        return WorkflowEvent(
            id=row["id"],
            workflow_id=row["workflow_id"],
            from_status=WorkflowStatus(row["from_status"]) if row["from_status"] else None,
            to_status=WorkflowStatus(row["to_status"]),
            note=row["note"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

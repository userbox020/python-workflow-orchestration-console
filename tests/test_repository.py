import sqlite3
from pathlib import Path

import pytest

from workflow_console.domain import ConcurrentUpdateError, WorkflowStatus
from workflow_console.repository import SQLiteWorkflowRepository


@pytest.fixture
def repository(tmp_path: Path) -> SQLiteWorkflowRepository:
    result = SQLiteWorkflowRepository(tmp_path / "repository.db")
    result.initialize()
    return result


def test_persists_workflow_and_related_events(repository: SQLiteWorkflowRepository) -> None:
    created = repository.create("Build report", {"rows": 25})
    running = repository.transition(created, WorkflowStatus.RUNNING, "Accepted")

    restored = repository.get(created.id)
    events = repository.events(created.id)

    assert restored == running
    assert [event.to_status for event in events] == [
        WorkflowStatus.PENDING,
        WorkflowStatus.RUNNING,
    ]
    assert events[1].from_status is WorkflowStatus.PENDING
    assert events[1].note == "Accepted"


def test_parameterizes_untrusted_values(repository: SQLiteWorkflowRepository) -> None:
    suspicious_name = "workflow'); DROP TABLE workflows; --"
    created = repository.create(suspicious_name, {"sql": "' OR 1=1 --"})

    assert repository.get(created.id).name == suspicious_name  # type: ignore[union-attr]
    assert len(repository.list(status=None, limit=10, offset=0)) == 1


def test_rejects_stale_version_without_extra_event(repository: SQLiteWorkflowRepository) -> None:
    created = repository.create("Race example", {})
    repository.transition(created, WorkflowStatus.RUNNING, None)

    with pytest.raises(ConcurrentUpdateError):
        repository.transition(created, WorkflowStatus.CANCELLED, None)

    assert len(repository.events(created.id)) == 2


def test_foreign_key_prevents_orphan_event(repository: SQLiteWorkflowRepository) -> None:
    with repository._connect() as connection:  # Repository-level invariant test.
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO workflow_events
                    (workflow_id, from_status, to_status, note, created_at)
                VALUES (?, NULL, ?, NULL, ?)
                """,
                ("missing", "pending", "2026-01-01T00:00:00+00:00"),
            )

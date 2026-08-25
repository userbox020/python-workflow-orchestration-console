from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class WorkflowStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Workflow:
    id: str
    name: str
    status: WorkflowStatus
    payload: dict[str, Any]
    version: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class WorkflowEvent:
    id: int
    workflow_id: str
    from_status: WorkflowStatus | None
    to_status: WorkflowStatus
    note: str | None
    created_at: datetime


class WorkflowNotFoundError(Exception):
    def __init__(self, workflow_id: str) -> None:
        super().__init__(f"Workflow '{workflow_id}' was not found")


class InvalidTransitionError(Exception):
    def __init__(self, current: WorkflowStatus, target: WorkflowStatus) -> None:
        super().__init__(f"Cannot transition workflow from '{current}' to '{target}'")


class ConcurrentUpdateError(Exception):
    def __init__(self, workflow_id: str) -> None:
        super().__init__(f"Workflow '{workflow_id}' changed; retrieve it and retry")

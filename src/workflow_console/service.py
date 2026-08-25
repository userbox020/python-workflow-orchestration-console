from __future__ import annotations

from typing import Any

from workflow_console.domain import Workflow, WorkflowEvent, WorkflowNotFoundError, WorkflowStatus
from workflow_console.repository import SQLiteWorkflowRepository
from workflow_console.state_machine import ensure_transition_allowed


class WorkflowService:
    def __init__(self, repository: SQLiteWorkflowRepository) -> None:
        self.repository = repository

    def create(self, name: str, payload: dict[str, Any]) -> Workflow:
        return self.repository.create(name, payload)

    def get(self, workflow_id: str) -> Workflow:
        workflow = self.repository.get(workflow_id)
        if workflow is None:
            raise WorkflowNotFoundError(workflow_id)
        return workflow

    def list(
        self, *, status: WorkflowStatus | None, limit: int, offset: int
    ) -> list[Workflow]:
        return self.repository.list(status=status, limit=limit, offset=offset)

    def transition(
        self, workflow_id: str, target: WorkflowStatus, note: str | None
    ) -> Workflow:
        workflow = self.get(workflow_id)
        ensure_transition_allowed(workflow.status, target)
        return self.repository.transition(workflow, target, note)

    def events(self, workflow_id: str) -> list[WorkflowEvent]:
        self.get(workflow_id)
        return self.repository.events(workflow_id)

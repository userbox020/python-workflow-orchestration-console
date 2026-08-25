import pytest

from workflow_console.domain import InvalidTransitionError, WorkflowStatus
from workflow_console.state_machine import ensure_transition_allowed


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (WorkflowStatus.PENDING, WorkflowStatus.RUNNING),
        (WorkflowStatus.PENDING, WorkflowStatus.CANCELLED),
        (WorkflowStatus.RUNNING, WorkflowStatus.COMPLETED),
        (WorkflowStatus.RUNNING, WorkflowStatus.FAILED),
        (WorkflowStatus.FAILED, WorkflowStatus.RUNNING),
    ],
)
def test_accepts_supported_transitions(current: WorkflowStatus, target: WorkflowStatus) -> None:
    ensure_transition_allowed(current, target)


@pytest.mark.parametrize("terminal", [WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED])
def test_rejects_transition_from_terminal_state(terminal: WorkflowStatus) -> None:
    with pytest.raises(InvalidTransitionError):
        ensure_transition_allowed(terminal, WorkflowStatus.RUNNING)


def test_rejects_transition_to_same_state() -> None:
    with pytest.raises(InvalidTransitionError):
        ensure_transition_allowed(WorkflowStatus.PENDING, WorkflowStatus.PENDING)

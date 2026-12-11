"""Explicit execution states, pipeline stages, and transition rules for ZENITH AI."""
from enum import Enum
from typing import Dict, Set


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    PLANNING = "PLANNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class StepStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


class VerificationStatus(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class PipelineStage(str, Enum):
    USER_REQUEST = "USER_REQUEST"
    INPUT_UNDERSTANDING = "INPUT_UNDERSTANDING"
    CONTEXT_RETRIEVAL = "CONTEXT_RETRIEVAL"
    INTENT_CLASSIFICATION = "INTENT_CLASSIFICATION"
    TASK_PLANNING = "TASK_PLANNING"
    TOOL_SELECTION = "TOOL_SELECTION"
    PERMISSION_CHECK = "PERMISSION_CHECK"
    TOOL_EXECUTION = "TOOL_EXECUTION"
    RESULT_OBSERVATION = "RESULT_OBSERVATION"
    VERIFICATION = "VERIFICATION"
    FINAL_RESPONSE = "FINAL_RESPONSE"


TERMINAL_TASK_STATUSES: Set[TaskStatus] = {
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
}

VALID_TASK_TRANSITIONS: Dict[TaskStatus, Set[TaskStatus]] = {
    TaskStatus.PENDING: {
        TaskStatus.PLANNING,
        TaskStatus.RUNNING,
        TaskStatus.AWAITING_APPROVAL,
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
    },
    TaskStatus.PLANNING: {
        TaskStatus.AWAITING_APPROVAL,
        TaskStatus.RUNNING,
        TaskStatus.VERIFYING,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.AWAITING_APPROVAL: {
        TaskStatus.RUNNING,
        TaskStatus.VERIFYING,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.RUNNING: {
        TaskStatus.AWAITING_APPROVAL,
        TaskStatus.VERIFYING,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.VERIFYING: {
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: set(),
    TaskStatus.CANCELLED: set(),
}


def can_transition_task(current: str, target: TaskStatus) -> bool:
    try:
        curr_enum = TaskStatus(current)
    except ValueError:
        return False
    return target in VALID_TASK_TRANSITIONS.get(curr_enum, set())

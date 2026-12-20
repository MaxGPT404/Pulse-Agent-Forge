"""Доменные типы и правила жизненного цикла задач."""

from dataclasses import dataclass
from enum import StrEnum


class TaskStatus(StrEnum):
    DRAFT = "DRAFT"
    READY = "READY"
    QUEUED = "QUEUED"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    REVIEW = "REVIEW"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    BLOCKED = "BLOCKED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.DRAFT: {TaskStatus.READY, TaskStatus.CANCELLED},
    TaskStatus.READY: {TaskStatus.QUEUED, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.QUEUED: {TaskStatus.ASSIGNED, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.ASSIGNED: {TaskStatus.RUNNING, TaskStatus.QUEUED, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.RUNNING: {TaskStatus.REVIEW, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
    TaskStatus.REVIEW: {TaskStatus.ACCEPTED, TaskStatus.CHANGES_REQUESTED, TaskStatus.REJECTED, TaskStatus.BLOCKED},
    TaskStatus.CHANGES_REQUESTED: {TaskStatus.QUEUED, TaskStatus.ASSIGNED, TaskStatus.CANCELLED},
    TaskStatus.BLOCKED: {TaskStatus.READY, TaskStatus.QUEUED, TaskStatus.CANCELLED},
    TaskStatus.ACCEPTED: set(),
    TaskStatus.REJECTED: set(),
    TaskStatus.CANCELLED: set(),
}


class DomainError(ValueError):
    """Нарушение доменного правила."""


@dataclass(frozen=True)
class NewTask:
    title: str
    objective: str
    acceptance_criteria: tuple[str, ...]
    risk_level: RiskLevel = RiskLevel.MEDIUM

    def validate(self) -> None:
        if not self.title.strip():
            raise DomainError("Название задачи не может быть пустым.")
        if not self.objective.strip():
            raise DomainError("Цель задачи не может быть пустой.")
        if not self.acceptance_criteria or any(not item.strip() for item in self.acceptance_criteria):
            raise DomainError("Нужен хотя бы один непустой критерий приёмки.")


def validate_transition(current: TaskStatus, target: TaskStatus) -> None:
    if target not in TRANSITIONS[current]:
        raise DomainError(f"Переход {current.value} → {target.value} запрещён.")

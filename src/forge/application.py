"""Сценарии использования Forge."""

import json

from forge.domain import NewTask, TaskStatus
from forge.ports import TaskRepository


class TaskService:
    """Координирует сценарии задач, не зная деталей SQLite и CLI."""

    def __init__(self, tasks: TaskRepository):
        self.tasks = tasks

    def create(self, task: NewTask) -> str:
        return self.tasks.create_task(task)

    def list(self, status: TaskStatus | None = None) -> list[dict]:
        return self.tasks.list_tasks(status)

    def details(self, task_id: str) -> dict | None:
        task = self.tasks.get_task(task_id)
        if task is None:
            return None
        return {"task": task, "events": self.tasks.list_events(task_id)}

    def transition(self, task_id: str, target: TaskStatus, actor: str = "user") -> None:
        self.tasks.transition(task_id, target, actor)

    def report(self, task_id: str, output_format: str = "markdown") -> str | None:
        details = self.details(task_id)
        if details is None:
            return None
        if output_format == "json":
            return json.dumps(details, ensure_ascii=False, indent=2)
        task = details["task"]
        lines = [
            f"# {task['title']}",
            "",
            f"- ID: {task['id']}",
            f"- Статус: **{task['status']}**",
            f"- Риск: {task['risk_level']}",
            "",
            "## Цель",
            "",
            task["objective"],
            "",
            "## Критерии приёмки",
        ]
        lines.extend(f"- [ ] {item}" for item in task["acceptance_criteria"])
        lines.extend(["", "## История"])
        lines.extend(
            f"- {event['created_at']}: {event['action']} — {event['payload']}"
            for event in details["events"]
        )
        return "\n".join(lines) + "\n"

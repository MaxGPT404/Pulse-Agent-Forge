"""Командный интерфейс Forge."""

import argparse
import json
import os
import sys

from forge.application import TaskService
from forge.domain import DomainError, NewTask, RiskLevel, TaskStatus
from forge.storage import TaskStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="forge", description="Локальный диспетчер Pulse Agent Forge")
    parser.add_argument("--db", default=os.environ.get("FORGE_DB", ".data/forge.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="инициализировать базу данных")
    task = commands.add_parser("task", help="операции с задачами")
    task_commands = task.add_subparsers(dest="task_command", required=True)

    create = task_commands.add_parser("create", help="создать задачу")
    create.add_argument("--title", required=True)
    create.add_argument("--objective", required=True)
    create.add_argument("--criterion", action="append", required=True)
    create.add_argument("--risk", choices=[item.value for item in RiskLevel], default="MEDIUM")

    listing = task_commands.add_parser("list", help="показать задачи")
    listing.add_argument("--status", choices=[item.value for item in TaskStatus])
    show = task_commands.add_parser("show", help="показать задачу и историю")
    show.add_argument("task_id")
    transition = task_commands.add_parser("transition", help="изменить статус задачи")
    transition.add_argument("task_id")
    transition.add_argument("status", choices=[item.value for item in TaskStatus])

    report = commands.add_parser("report", help="экспортировать отчёт задачи")
    report.add_argument("task_id")
    report.add_argument("--format", choices=["json", "markdown"], default="markdown")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    service = TaskService(TaskStore(args.db))
    service.tasks.initialize()
    try:
        if args.command == "init":
            print(f"База Forge инициализирована: {args.db}")
            return 0
        if args.command == "task" and args.task_command == "create":
            task = NewTask(args.title, args.objective, tuple(args.criterion), RiskLevel(args.risk))
            print(service.create(task))
            return 0
        if args.command == "task" and args.task_command == "list":
            status = TaskStatus(args.status) if args.status else None
            for item in service.list(status):
                print(f"{item['id']}  {item['status']:<18} {item['risk_level']:<8} {item['title']}")
            return 0
        if args.command == "task" and args.task_command == "show":
            details = service.details(args.task_id)
            task = details["task"] if details else None
            if task is None:
                print("Задача не найдена.", file=sys.stderr)
                return 2
            print(json.dumps({"task": task, "events": details["events"]},
                             ensure_ascii=False, indent=2))
            return 0
        if args.command == "task" and args.task_command == "transition":
            service.transition(args.task_id, TaskStatus(args.status))
            print(f"Статус задачи изменён на {args.status}.")
            return 0
        if args.command == "report":
            task = store.get_task(args.task_id)
            if task is None:
                print("Задача не найдена.", file=sys.stderr)
                return 2
            events = store.list_events(args.task_id)
            if args.format == "json":
                print(json.dumps({"task": task, "events": events}, ensure_ascii=False, indent=2))
            else:
                print(f"# {task['title']}\n\n- ID: {task['id']}")
                print(f"- Статус: **{task['status']}**\n- Риск: {task['risk_level']}")
                print(f"\n## Цель\n\n{task['objective']}\n\n## Критерии приёмки")
                for criterion in task["acceptance_criteria"]:
                    print(f"- [ ] {criterion}")
                print("\n## История")
                for event in events:
                    print(f"- {event['created_at']}: {event['action']} — {event['payload']}")
            return 0
    except (DomainError, KeyError, OSError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

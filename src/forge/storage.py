"""Минимальное SQLite-хранилище с атомарным аудитом."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from forge.domain import NewTask, TaskStatus, validate_transition


CURRENT_SCHEMA_VERSION = 1


class StorageError(RuntimeError):
    """Ошибка или несовместимость схемы хранилища."""


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    objective TEXT NOT NULL,
    acceptance_criteria_json TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_status_created ON tasks(status, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_task_sequence ON audit_events(task_id, sequence);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class TaskStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        path = Path(self.database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > CURRENT_SCHEMA_VERSION:
                raise StorageError(
                    f"Версия БД {version} новее поддерживаемой {CURRENT_SCHEMA_VERSION}."
                )
            connection.executescript(SCHEMA)
            if version == 0:
                connection.execute(f"PRAGMA user_version = {CURRENT_SCHEMA_VERSION}")

    def create_task(self, task: NewTask) -> str:
        task.validate()
        task_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO tasks
                (id, title, objective, acceptance_criteria_json, risk_level, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (task_id, task.title.strip(), task.objective.strip(),
                 json.dumps(task.acceptance_criteria, ensure_ascii=False),
                 task.risk_level.value, TaskStatus.DRAFT.value, now, now),
            )
            self._audit(connection, task_id, "user", "TASK_CREATED", {"status": "DRAFT"}, now)
        return task_id

    def get_task(self, task_id: str) -> dict | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["acceptance_criteria"] = json.loads(result.pop("acceptance_criteria_json"))
        return result

    def list_tasks(self, status: TaskStatus | None = None) -> list[dict]:
        query = "SELECT id, title, status, risk_level, created_at FROM tasks"
        params: tuple = ()
        if status is not None:
            query += " WHERE status = ?"
            params = (status.value,)
        query += " ORDER BY created_at DESC"
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(query, params).fetchall()]

    def transition(self, task_id: str, target: TaskStatus, actor: str = "user") -> None:
        now = utc_now()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"Задача {task_id} не найдена.")
            current = TaskStatus(row["status"])
            validate_transition(current, target)
            connection.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (target.value, now, task_id),
            )
            self._audit(connection, task_id, actor, "TASK_STATUS_CHANGED",
                        {"from": current.value, "to": target.value}, now)

    def list_events(self, task_id: str) -> list[dict]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT actor, action, payload_json, created_at FROM audit_events "
                "WHERE task_id = ? ORDER BY sequence", (task_id,),
            ).fetchall()
        return [{"actor": row["actor"], "action": row["action"],
                 "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]}
                for row in rows]

    @staticmethod
    def _audit(connection, task_id, actor, action, payload, timestamp) -> None:
        connection.execute(
            """INSERT INTO audit_events
            (id, task_id, actor, action, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), task_id, actor, action,
             json.dumps(payload, ensure_ascii=False, sort_keys=True), timestamp),
        )

"""SQLite-хранилище с атомарным аудитом и последовательными миграциями."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from forge.domain import NewTask, TaskStatus, validate_transition

CURRENT_SCHEMA_VERSION = 2
class StorageError(RuntimeError):
    """Ошибка или несовместимость схемы хранилища."""

MIGRATIONS = {
1: """
CREATE TABLE tasks (id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL,
 acceptance_criteria_json TEXT NOT NULL, risk_level TEXT NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE audit_events (sequence INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
 task_id TEXT NOT NULL REFERENCES tasks(id), actor TEXT NOT NULL, action TEXT NOT NULL,
 payload_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX idx_tasks_status_created ON tasks(status, created_at);
CREATE INDEX idx_audit_task_sequence ON audit_events(task_id, sequence);
""",
2: """
CREATE TABLE agent_profiles (
 profile_id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version > 0), name TEXT NOT NULL,
 role TEXT NOT NULL, profile_json TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
 created_at TEXT NOT NULL, PRIMARY KEY(profile_id, version));
CREATE INDEX idx_agent_profiles_enabled ON agent_profiles(enabled, profile_id);
CREATE TABLE runs (
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), profile_id TEXT,
 profile_version INTEGER, status TEXT NOT NULL, input_json TEXT NOT NULL, result_json TEXT,
 started_at TEXT NOT NULL, finished_at TEXT,
 FOREIGN KEY(profile_id, profile_version) REFERENCES agent_profiles(profile_id, version),
 CHECK((profile_id IS NULL) = (profile_version IS NULL)));
CREATE INDEX idx_runs_task_started ON runs(task_id, started_at);
CREATE INDEX idx_runs_status_started ON runs(status, started_at);
CREATE TABLE artifacts (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, logical_path TEXT NOT NULL, content_sha256 TEXT NOT NULL,
 size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0), metadata_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX idx_artifacts_run ON artifacts(run_id, created_at);
CREATE TABLE check_results (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
 name TEXT NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL DEFAULT '',
 started_at TEXT NOT NULL, finished_at TEXT);
CREATE INDEX idx_check_results_run ON check_results(run_id, started_at);
"""
}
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
                raise StorageError(f"Версия БД {version} новее поддерживаемой {CURRENT_SCHEMA_VERSION}.")
            for target in range(version + 1, CURRENT_SCHEMA_VERSION + 1):
                migration = MIGRATIONS.get(target)
                if migration is None:
                    raise StorageError(f"Отсутствует миграция версии {target}.")
                try:
                    connection.executescript("BEGIN IMMEDIATE;\n" + migration +
                                             f"\nPRAGMA user_version = {target};\nCOMMIT;")
                except sqlite3.Error as error:
                    if connection.in_transaction:
                        connection.rollback()
                    raise StorageError(f"Миграция БД до версии {target} не выполнена: {error}") from error
    def create_task(self, task: NewTask) -> str:
        task.validate()
        task_id, now = str(uuid.uuid4()), utc_now()
        with self.connect() as connection:
            connection.execute("""INSERT INTO tasks
            (id,title,objective,acceptance_criteria_json,risk_level,status,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (task_id, task.title.strip(), task.objective.strip(),
             json.dumps(task.acceptance_criteria, ensure_ascii=False), task.risk_level.value,
             TaskStatus.DRAFT.value, now, now))
            self._audit(connection, task_id, "user", "TASK_CREATED", {"status":"DRAFT"}, now)
        return task_id
    def get_task(self, task_id: str) -> dict | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None: return None
        result = dict(row)
        result["acceptance_criteria"] = json.loads(result.pop("acceptance_criteria_json"))
        return result
    def list_tasks(self, status: TaskStatus | None = None) -> list[dict]:
        query, params = "SELECT id,title,status,risk_level,created_at FROM tasks", ()
        if status is not None:
            query += " WHERE status=?"
            params = (status.value,)
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(query+" ORDER BY created_at DESC", params)]
    def transition(self, task_id: str, target: TaskStatus, actor: str = "user") -> None:
        now = utc_now()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row is None: raise KeyError(f"Задача {task_id} не найдена.")
            current = TaskStatus(row["status"])
            validate_transition(current, target)
            connection.execute("UPDATE tasks SET status=?,updated_at=? WHERE id=?",
                               (target.value, now, task_id))
            self._audit(connection, task_id, actor, "TASK_STATUS_CHANGED",
                         {"from":current.value,"to":target.value}, now)
    def list_events(self, task_id: str) -> list[dict]:
        with self.connect() as connection:
            rows = connection.execute("SELECT actor,action,payload_json,created_at FROM audit_events "
                                      "WHERE task_id=? ORDER BY sequence", (task_id,)).fetchall()
        return [{"actor":r["actor"],"action":r["action"],"payload":json.loads(r["payload_json"]),
                 "created_at":r["created_at"]} for r in rows]
    @staticmethod
    def _audit(connection, task_id, actor, action, payload, timestamp) -> None:
        connection.execute("""INSERT INTO audit_events
        (id,task_id,actor,action,payload_json,created_at) VALUES (?,?,?,?,?,?)""",
        (str(uuid.uuid4()),task_id,actor,action,
         json.dumps(payload,ensure_ascii=False,sort_keys=True),timestamp))

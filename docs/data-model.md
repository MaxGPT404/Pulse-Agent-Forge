# Модель данных и схема SQLite

**Назначение:** минимальная схема для локального диспетчера. Это исходная версия, не окончательная миграция.

## 1. Сущности

- **Task** — единица работы и её критерии приёмки.
- **AgentProfile** — описание роли, доступных инструментов и ограничений.
- **Run** — конкретная попытка исполнения задачи профилем.
- **Artifact** — файл, diff, отчёт или иной результат запуска.
- **CheckResult** — результат автоматической или ручной проверки.
- **Review** — независимая оценка результата.
- **AuditEvent** — неизменяемая запись о значимом действии.

## 2. Связи

- одна задача имеет много запусков;
- один профиль может использоваться во многих запусках;
- запуск может создать много артефактов и результатов проверок;
- задача может иметь несколько ревью;
- задача и связанные сущности имеют последовательность событий аудита.

## 3. Начальная SQL-схема

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE tasks (
    id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL DEFAULT 1,
    title TEXT NOT NULL,
    objective TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT '',
    scope_json TEXT NOT NULL DEFAULT '[]',
    out_of_scope_json TEXT NOT NULL DEFAULT '[]',
    acceptance_criteria_json TEXT NOT NULL,
    constraints_json TEXT NOT NULL DEFAULT '[]',
    dependencies_json TEXT NOT NULL DEFAULT '[]',
    requested_role TEXT,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    status TEXT NOT NULL CHECK (status IN (
        'DRAFT','READY','QUEUED','ASSIGNED','RUNNING','REVIEW',
        'CHANGES_REQUESTED','BLOCKED','ACCEPTED','REJECTED','CANCELLED'
    )),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE agent_profiles (
    id TEXT PRIMARY KEY,
    version INTEGER NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    instructions TEXT NOT NULL,
    permissions_json TEXT NOT NULL DEFAULT '[]',
    tools_json TEXT NOT NULL DEFAULT '[]',
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
    created_at TEXT NOT NULL,
    UNIQUE (id, version)
);

CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    profile_id TEXT NOT NULL,
    profile_version INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CREATED','RUNNING','SUCCEEDED','FAILED','INTERRUPTED','CANCELLED')),
    started_at TEXT,
    finished_at TEXT,
    input_ref TEXT,
    output_summary TEXT,
    FOREIGN KEY (profile_id, profile_version)
        REFERENCES agent_profiles(id, version)
);

CREATE TABLE artifacts (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    run_id TEXT REFERENCES runs(id),
    kind TEXT NOT NULL,
    uri TEXT NOT NULL,
    sha256 TEXT,
    created_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE check_results (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    run_id TEXT REFERENCES runs(id),
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PASS','FAIL','SKIPPED','ERROR')),
    command TEXT,
    summary TEXT NOT NULL DEFAULT '',
    log_artifact_id TEXT REFERENCES artifacts(id),
    created_at TEXT NOT NULL
);

CREATE TABLE reviews (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    run_id TEXT REFERENCES runs(id),
    reviewer_profile_id TEXT,
    verdict TEXT NOT NULL CHECK (verdict IN ('APPROVE','REQUEST_CHANGES','REJECT','ABSTAIN')),
    summary TEXT NOT NULL,
    findings_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE audit_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    task_id TEXT REFERENCES tasks(id),
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX idx_tasks_status_created ON tasks(status, created_at);
CREATE INDEX idx_runs_task ON runs(task_id, started_at);
CREATE INDEX idx_artifacts_task ON artifacts(task_id, created_at);
CREATE INDEX idx_audit_task_sequence ON audit_events(task_id, sequence);
```

## 4. Правила хранения

- Время хранится в UTC в ISO 8601 с суффиксом `Z`.
- JSON-поля валидируются до записи; произвольные Python-объекты не сериализуются.
- Большие файлы хранятся на диске, в БД — относительный URI, размер, хеш и метаданные.
- Секреты не помещаются ни в JSON-поля, ни в артефакты аудита.
- Удаление задач и событий аудита в обычном пользовательском потоке не предусмотрено.
- Изменение статуса и запись соответствующего события аудита выполняются одной транзакцией.
- Версия схемы БД хранится отдельно через `PRAGMA user_version` и меняется миграциями.

## 5. Открытые вопросы

До реализации нужно решить стратегию резервного копирования, политику хранения логов и поведение при обнаружении отсутствующего файла артефакта. Эти вопросы не должны блокировать первый тестовый вертикальный срез.

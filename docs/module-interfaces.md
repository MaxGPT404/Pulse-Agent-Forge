# Интерфейсы модулей первого прототипа

Документ описывает границы модулей, а не привязывает реализацию к конкретной библиотеке.

## 1. Сценарии приложения

Первый набор use cases:

- `CreateTask`: проверяет входные данные, создаёт задачу в состоянии DRAFT и событие аудита.
- `ValidateTask`: проверяет обязательные поля и критерии приёмки; при успехе допускает переход DRAFT → READY.
- `ListTasks`: возвращает фильтрованный список без изменения состояния.
- `GetTaskDetails`: возвращает задачу, запуски, проверки, ревью и историю.
- `TransitionTask`: проверяет таблицу переходов и атомарно сохраняет новый статус вместе с событием.
- `RegisterProfile`: сохраняет новую версию профиля.
- `ExportTaskReport`: формирует Markdown или JSON-представление.

## 2. Порты

Псевдоконтракты Python:

```python
from typing import Protocol

class TaskRepository(Protocol):
    def add(self, task: "Task") -> None: ...
    def get(self, task_id: str) -> "Task | None": ...
    def list(self, *, status: str | None = None) -> list["Task"]: ...
    def save_transition(
        self, task: "Task", event: "AuditEvent"
    ) -> None: ...

class ProfileRepository(Protocol):
    def add_version(self, profile: "AgentProfile") -> None: ...
    def get(self, profile_id: str, version: int | None = None): ...

class AuditRepository(Protocol):
    def append(self, event: "AuditEvent") -> None: ...
    def list_for_task(self, task_id: str) -> list["AuditEvent"]: ...

class Clock(Protocol):
    def now_utc(self) -> str: ...

class IdGenerator(Protocol):
    def new_id(self) -> str: ...
```

Метод `save_transition` обязан быть транзакционным: либо сохраняются и задача, и событие, либо не сохраняется ничего.

## 3. Доменная модель

Домен содержит типы и правила:
- Task и его критерии;
- AgentProfile и версию;
- Run и состояния запуска;
- Artifact, CheckResult, Review;
- AuditEvent;
- перечисления статусов и риска;
- функцию проверки допустимого перехода.

Домен не выполняет SQL, не читает переменные окружения и не вызывает модельные API.

## 4. Адаптеры

- `SQLiteTaskRepository` реализует TaskRepository.
- `SQLiteProfileRepository` реализует ProfileRepository.
- `SQLiteAuditRepository` реализует AuditRepository.
- `SystemClock` предоставляет UTC-время.
- `UUIDGenerator` выдаёт уникальные идентификаторы.

Адаптеры не должны содержать бизнес-правила переходов. Они отвечают за сохранение и извлечение данных.

## 5. Ошибки

Минимальные типы ошибок приложения:
- `ValidationError` — некорректный ввод;
- `NotFoundError` — сущность не найдена;
- `InvalidTransitionError` — переход запрещён;
- `ConflictError` — состояние изменилось с момента чтения;
- `PersistenceError` — ошибка хранилища.

CLI переводит эти ошибки в понятные сообщения и ненулевой код завершения. Стек вызовов показывается только в режиме отладки.

## 6. Правила зависимостей

CLI зависит от сценариев приложения. Сценарии зависят от домена и портов. Реализации портов подключаются на границе приложения. Домен не импортирует ни один внешний слой.

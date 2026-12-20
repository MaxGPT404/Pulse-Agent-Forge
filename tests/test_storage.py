import tempfile
import unittest
from pathlib import Path
from forge.domain import DomainError, NewTask, TaskStatus
from forge.storage import CURRENT_SCHEMA_VERSION, StorageError, TaskStore

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.temp.name) / "forge.sqlite3")
        self.store.initialize()
    def tearDown(self):
        self.temp.cleanup()
    def make_task(self):
        return self.store.create_task(NewTask("Проверить диспетчер", "Проверить сохранение задачи",
                                              ("Задача сохраняется",)))
    def test_task_survives_reopen(self):
        task_id = self.make_task()
        self.assertEqual(TaskStore(self.store.database_path).get_task(task_id)["status"], "DRAFT")
    def test_transition_and_audit_are_both_saved(self):
        task_id = self.make_task()
        self.store.transition(task_id, TaskStatus.READY)
        self.assertEqual(self.store.get_task(task_id)["status"], "READY")
        events = self.store.list_events(task_id)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[-1]["payload"], {"from":"DRAFT","to":"READY"})
    def test_invalid_transition_does_not_change_task(self):
        task_id = self.make_task()
        with self.assertRaises(DomainError): self.store.transition(task_id, TaskStatus.ACCEPTED)
        self.assertEqual(self.store.get_task(task_id)["status"], "DRAFT")
        self.assertEqual(len(self.store.list_events(task_id)), 1)
    def test_missing_task_raises_key_error(self):
        with self.assertRaises(KeyError): self.store.transition("missing", TaskStatus.READY)
    def test_newer_database_schema_is_not_downgraded(self):
        with self.store.connect() as connection: connection.execute("PRAGMA user_version=999")
        with self.assertRaises(StorageError): self.store.initialize()
        with self.store.connect() as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 999)
    def test_schema_migration_creates_runtime_tables(self):
        with self.store.connect() as connection:
            for table in ("check_results","artifacts","runs","agent_profiles"):
                connection.execute(f"DROP TABLE {table}")
            connection.execute("PRAGMA user_version=1")
        self.store.initialize()
        with self.store.connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {r["name"] for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(version, CURRENT_SCHEMA_VERSION)
        self.assertTrue({"agent_profiles","runs","artifacts","check_results"} <= tables)
    def test_migration_is_idempotent(self):
        self.store.initialize()
        self.store.initialize()
        with self.store.connect() as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0],
                             CURRENT_SCHEMA_VERSION)

if __name__ == "__main__": unittest.main()

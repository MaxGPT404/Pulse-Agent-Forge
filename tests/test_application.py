import tempfile
import unittest
from pathlib import Path

from forge.application import TaskService
from forge.domain import NewTask, TaskStatus
from forge.storage import TaskStore


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = TaskService(TaskStore(Path(self.temp.name) / "forge.sqlite3"))
        self.service.tasks.initialize()

    def tearDown(self):
        self.temp.cleanup()

    def test_create_details_and_report(self):
        task_id = self.service.create(
            NewTask("Тест сервиса", "Проверить сценарий", ("Есть результат",))
        )
        details = self.service.details(task_id)
        self.assertEqual(details["task"]["status"], "DRAFT")
        self.assertIn("Тест сервиса", self.service.report(task_id))
        self.assertIn('"events"', self.service.report(task_id, "json"))

    def test_missing_task_report_is_none(self):
        self.assertIsNone(self.service.report("missing"))


if __name__ == "__main__":
    unittest.main()

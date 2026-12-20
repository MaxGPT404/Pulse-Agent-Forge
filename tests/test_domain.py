import unittest

from forge.domain import DomainError, NewTask, RiskLevel, TaskStatus, validate_transition


class DomainTests(unittest.TestCase):
    def test_valid_transition(self):
        validate_transition(TaskStatus.DRAFT, TaskStatus.READY)

    def test_terminal_task_cannot_restart(self):
        with self.assertRaises(DomainError):
            validate_transition(TaskStatus.ACCEPTED, TaskStatus.RUNNING)

    def test_task_requires_acceptance_criteria(self):
        task = NewTask("Задача", "Цель", (), RiskLevel.LOW)
        with self.assertRaises(DomainError):
            task.validate()


if __name__ == "__main__":
    unittest.main()

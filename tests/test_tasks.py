import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tasks import TaskError, TaskStore


class TaskStoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = TaskStore(os.path.join(self.dir.name, "t.db"))

    def tearDown(self):
        self.dir.cleanup()

    def test_new_task_defaults(self):
        task = self.store.add("  Buy milk ")
        self.assertEqual(task["title"], "Buy milk")
        self.assertEqual(task["priority"], "medium")
        self.assertIsNone(task["due_date"])
        self.assertFalse(task["done"])

    def test_title_is_required(self):
        with self.assertRaises(TaskError):
            self.store.add("   ")

    def test_priority_must_be_low_medium_or_high(self):
        with self.assertRaises(TaskError):
            self.store.add("x", priority="urgent")

    def test_add_and_update_due_time(self):
        task = self.store.add("Study", due_date="2026-12-05", due_time="18:30")
        self.assertEqual(task["due_time"], "18:30")
        updated = self.store.update(task["id"], due_time="09:15")
        self.assertEqual(updated["due_time"], "09:15")
        self.assertIsNone(self.store.update(task["id"], due_time="")["due_time"])

    def test_due_time_must_be_valid_24_hour_time(self):
        for value in ("25:00", "12:60", "9:30", "evening"):
            with self.subTest(value=value), self.assertRaises(TaskError):
                self.store.add("Study", due_time=value)

    def test_due_date_must_be_a_real_date(self):
        with self.assertRaises(TaskError):
            self.store.add("x", due_date="2026-02-30")
        with self.assertRaises(TaskError):
            self.store.add("x", due_date="tomorrow")

    def test_finishing_and_reopening(self):
        task = self.store.add("x")
        done = self.store.update(task["id"], done=True)
        self.assertTrue(done["done"])
        self.assertIsNotNone(done["completed_at"])
        reopened = self.store.update(task["id"], done=False)
        self.assertFalse(reopened["done"])
        self.assertIsNone(reopened["completed_at"])

    def test_empty_due_date_clears_it(self):
        task = self.store.add("x", due_date="2026-12-05")
        self.assertIsNone(self.store.update(task["id"], due_date="")["due_date"])

    def test_order_is_open_first_then_due_date_then_priority(self):
        self.store.add("no date low", priority="low")
        self.store.add("later", due_date="2026-12-10")
        finished = self.store.add("finished", due_date="2026-12-01")
        self.store.update(finished["id"], done=True)
        self.store.add("soon medium", due_date="2026-12-04")
        self.store.add("soon high", due_date="2026-12-04", priority="high")
        self.assertEqual(
            [t["title"] for t in self.store.list()],
            ["soon high", "soon medium", "later", "no date low", "finished"],
        )

    def test_steps_sit_under_their_task(self):
        big = self.store.add("Plan trip", due_date="2026-12-20")
        self.store.add("Other", due_date="2026-12-04")
        self.store.add("Book flights", parent_id=big["id"])
        self.assertEqual(
            [t["title"] for t in self.store.list()], ["Other", "Plan trip", "Book flights"]
        )

    def test_a_step_cannot_have_steps(self):
        big = self.store.add("Plan trip")
        step = self.store.add("Book flights", parent_id=big["id"])
        with self.assertRaises(TaskError):
            self.store.add("Compare prices", parent_id=step["id"])

    def test_deleting_a_task_deletes_its_steps(self):
        big = self.store.add("Plan trip")
        self.store.add("Book flights", parent_id=big["id"])
        self.store.delete(big["id"])
        self.assertEqual(self.store.list(), [])

    def test_delete_removes_task(self):
        task = self.store.add("x")
        self.store.delete(task["id"])
        self.assertEqual(self.store.list(), [])
        with self.assertRaises(TaskError):
            self.store.delete(task["id"])


if __name__ == "__main__":
    unittest.main()

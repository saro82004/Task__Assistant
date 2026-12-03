"""Task storage in a local SQLite file."""
import sqlite3
from datetime import date, datetime
import re

PRIORITIES = ("low", "medium", "high")
_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


class TaskError(ValueError):
    """A task could not be saved; the message is safe to show to the user."""


def _clean_title(title) -> str:
    title = (title or "").strip() if isinstance(title, str) else ""
    if not title:
        raise TaskError("A task needs a title.")
    if len(title) > 200:
        raise TaskError("Task titles can be at most 200 characters.")
    return title


def _clean_due(due_date):
    if due_date is None or due_date == "":
        return None
    try:
        if not isinstance(due_date, str) or len(due_date) != 10:
            raise ValueError
        return date.fromisoformat(due_date).isoformat()
    except ValueError:
        raise TaskError("Due date must look like YYYY-MM-DD.") from None


def _clean_time(due_time):
    if due_time is None or due_time == "":
        return None
    if not isinstance(due_time, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", due_time):
        raise TaskError("Task time must be in 24-hour HH:MM format.")
    return due_time


def _clean_priority(priority) -> str:
    if priority not in PRIORITIES:
        raise TaskError("Priority must be low, medium or high.")
    return priority


class TaskStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    due_date TEXT,
                    due_time TEXT,
                    priority TEXT NOT NULL DEFAULT 'medium',
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    parent_id INTEGER
                )"""
            )
            # Upgrade databases created by earlier Daybook versions without losing tasks.
            columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
            if "due_time" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN due_time TEXT")

    def _connect(self):
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _row(row) -> dict:
        task = dict(row)
        task["done"] = bool(task["done"])
        return task

    def list(self, status: str = "all") -> list:
        with self._connect() as db:
            rows = [self._row(r) for r in db.execute("SELECT * FROM tasks")]
        if status == "open":
            rows = [t for t in rows if not t["done"]]
        elif status == "done":
            rows = [t for t in rows if t["done"]]
        # Open first, then earliest due date, then highest priority.
        rows.sort(
            key=lambda t: (
                t["done"],
                t["due_date"] or "9999-12-31",
                _PRIORITY_RANK[t["priority"]],
                t["id"],
            )
        )
        # Steps sit directly under the task they belong to.
        ids = {t["id"] for t in rows}
        ordered = []
        for task in rows:
            if task["parent_id"] in ids:
                continue
            ordered.append(task)
            ordered.extend(t for t in rows if t["parent_id"] == task["id"])
        return ordered

    def get(self, task_id: int) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise TaskError(f"There is no task with id {task_id}.")
        return self._row(row)

    def add(self, title, notes="", due_date=None, due_time=None, priority="medium", parent_id=None) -> dict:
        if parent_id is not None:
            if self.get(int(parent_id))["parent_id"] is not None:
                raise TaskError("A step cannot have steps of its own.")
            parent_id = int(parent_id)
        values = (
            _clean_title(title),
            (notes or "").strip(),
            _clean_due(due_date),
            _clean_time(due_time),
            _clean_priority(priority or "medium"),
            datetime.now().isoformat(timespec="seconds"),
            parent_id,
        )
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO tasks (title, notes, due_date, due_time, priority, created_at, parent_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                values,
            )
            task_id = cursor.lastrowid
        return self.get(task_id)

    def update(self, task_id: int, **changes) -> dict:
        self.get(task_id)  # raises if missing
        fields = {}
        if "title" in changes:
            fields["title"] = _clean_title(changes["title"])
        if "notes" in changes:
            fields["notes"] = (changes["notes"] or "").strip()
        if "due_date" in changes:
            fields["due_date"] = _clean_due(changes["due_date"])
        if "due_time" in changes:
            fields["due_time"] = _clean_time(changes["due_time"])
        if "priority" in changes:
            fields["priority"] = _clean_priority(changes["priority"])
        if "done" in changes:
            done = bool(changes["done"])
            fields["done"] = int(done)
            fields["completed_at"] = (
                datetime.now().isoformat(timespec="seconds") if done else None
            )
        if fields:
            assignments = ", ".join(f"{name} = ?" for name in fields)
            with self._connect() as db:
                db.execute(
                    f"UPDATE tasks SET {assignments} WHERE id = ?",
                    (*fields.values(), task_id),
                )
        return self.get(task_id)

    def delete(self, task_id: int) -> dict:
        task = self.get(task_id)
        with self._connect() as db:
            # Deleting a task also deletes its steps.
            db.execute("DELETE FROM tasks WHERE id = ? OR parent_id = ?", (task_id, task_id))
        return task

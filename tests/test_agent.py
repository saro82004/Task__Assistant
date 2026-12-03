import json
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import MAX_STEPS, run_agent
from tasks import TaskStore


def call(name, args, call_id="c1"):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}],
    }


class ScriptedLLM:
    """Plays back a fixed list of assistant messages and records what it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def __call__(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        return self.replies.pop(0)


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = TaskStore(os.path.join(self.dir.name, "t.db"))

    def tearDown(self):
        self.dir.cleanup()

    def test_agent_adds_a_task_with_due_date_and_priority(self):
        llm = ScriptedLLM([
            call("add_task", {"title": "Pay rent", "due_date": "2026-12-05", "priority": "high"}),
            {"role": "assistant", "content": "Added Pay rent."},
        ])
        reply, changed = run_agent(self.store, llm, "add pay rent for saturday, high priority")
        self.assertEqual(reply, "Added Pay rent.")
        self.assertTrue(changed)
        task = self.store.list()[0]
        self.assertEqual((task["title"], task["due_date"], task["priority"]), ("Pay rent", "2026-12-05", "high"))

    def test_agent_finishes_a_task(self):
        task = self.store.add("Call mom")
        llm = ScriptedLLM([
            call("list_tasks", {"status": "open"}),
            call("update_task", {"id": task["id"], "done": True}, "c2"),
            {"role": "assistant", "content": "Marked it done."},
        ])
        run_agent(self.store, llm, "I called mom")
        self.assertTrue(self.store.get(task["id"])["done"])
        # The model was shown the real task list as a tool result.
        tool_result = json.loads(llm.seen[1][-1]["content"])
        self.assertEqual(tool_result["tasks"][0]["title"], "Call mom")

    def test_agent_breaks_a_task_into_steps(self):
        big = self.store.add("Plan trip")
        llm = ScriptedLLM([
            call("list_tasks", {}),
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "a", "type": "function", "function": {"name": "add_task", "arguments": json.dumps({"title": "Book flights", "parent_id": big["id"]})}},
                {"id": "b", "type": "function", "function": {"name": "add_task", "arguments": json.dumps({"title": "Book hotel", "parent_id": big["id"]})}},
            ]},
            {"role": "assistant", "content": "Split into 2 steps."},
        ])
        run_agent(self.store, llm, "break plan trip into steps")
        steps = [t for t in self.store.list() if t["parent_id"] == big["id"]]
        self.assertEqual([t["title"] for t in steps], ["Book flights", "Book hotel"])

    def test_bad_tool_input_is_reported_back_not_crashed(self):
        llm = ScriptedLLM([
            call("update_task", {"id": 999, "done": True}),
            {"role": "assistant", "content": "I could not find that task."},
        ])
        reply, changed = run_agent(self.store, llm, "finish task 999")
        self.assertFalse(changed)
        self.assertIn("error", json.loads(llm.seen[1][-1]["content"]))
        self.assertEqual(reply, "I could not find that task.")

    def test_planning_only_reads_tasks(self):
        self.store.add("Write report", due_date="2026-12-03")
        llm = ScriptedLLM([
            call("list_tasks", {"status": "open"}),
            {"role": "assistant", "content": "1. Write report"},
        ])
        _, changed = run_agent(self.store, llm, "plan my day")
        self.assertFalse(changed)

    def test_model_is_told_todays_date(self):
        llm = ScriptedLLM([{"role": "assistant", "content": "hi"}])
        run_agent(self.store, llm, "hello", today=date(2026, 12, 3))
        self.assertIn("Thursday, 2026-12-03", llm.seen[0][0]["content"])

    def test_agent_stops_after_the_step_limit(self):
        llm = ScriptedLLM([call("list_tasks", {})] * (MAX_STEPS + 5))
        reply, _ = run_agent(self.store, llm, "loop forever")
        self.assertEqual(len(llm.seen), MAX_STEPS)
        self.assertIn("too many steps", reply)


if __name__ == "__main__":
    unittest.main()

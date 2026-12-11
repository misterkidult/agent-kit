import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import agent


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.db_patch = mock.patch.object(agent, "DB", root / "state.db")
        self.mem_patch = mock.patch.object(agent, "MEM", root / "memory")
        self.db_patch.start()
        self.mem_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.mem_patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_event_id_deduplicates(self):
        agent.add_event("user", "http", "第一則", "same-id")
        agent.add_event("user", "http", "第二則", "same-id")
        with agent.db() as c:
            rows = c.execute("select body from events").fetchall()
        self.assertEqual([r["body"] for r in rows], ["第一則"])

    def test_due_timer_creates_one_event(self):
        with agent.db() as c:
            c.execute("insert into timers(thread, body, due) values(?,?,?)", ("user", "提醒", time.time() - 1))
        agent.scheduler_pass()
        agent.scheduler_pass()
        with agent.db() as c:
            events = c.execute("select body from events").fetchall()
            timer = c.execute("select status from timers").fetchone()
        self.assertEqual([r["body"] for r in events], ["提醒"])
        self.assertEqual(timer["status"], "done")

    def test_user_reply_marks_question_answered(self):
        with agent.db() as c:
            c.execute("insert into outbox(thread, body, created, kind) values(?,?,?,?)", ("user", "要做嗎？", time.time(), "ask"))
        agent.add_event("user", "user", "做", None)
        with agent.db() as c:
            answered = c.execute("select answered from outbox").fetchone()["answered"]
        self.assertIsNotNone(answered)

    def test_public_prompt_has_no_private_integrations(self):
        prompt = agent.system_prompt()
        self.assertIn("單一使用者", prompt)
        self.assertNotIn("Herdr", prompt)
        self.assertNotIn("/Users/", prompt)


if __name__ == "__main__":
    unittest.main()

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

    def test_runtime_root_defaults_outside_code_repo(self):
        self.assertNotEqual(agent.ROOT.resolve(), agent.CODE_ROOT.resolve())

    def test_aom_data_root_env_separates_runtime_files(self):
        import json, os, subprocess, sys
        with tempfile.TemporaryDirectory() as data_dir:
            env = {**os.environ, "AOM_DATA_ROOT": data_dir, "PYTHONDONTWRITEBYTECODE": "1"}
            code = "import agent, json; print(json.dumps({'root': str(agent.ROOT), 'db': str(agent.DB), 'mem': str(agent.MEM), 'code': str(agent.CODE_ROOT)}))"
            res = subprocess.run([sys.executable, "-c", code], cwd=agent.CODE_ROOT, env=env,
                                 capture_output=True, text=True, check=True)
            info = json.loads(res.stdout)
            self.assertEqual(Path(info["root"]).resolve(), Path(data_dir).resolve())
            self.assertEqual(Path(info["db"]).resolve(), (Path(data_dir) / "state.db").resolve())
            self.assertEqual(Path(info["mem"]).resolve(), (Path(data_dir) / "memory").resolve())
            self.assertNotEqual(Path(info["root"]).resolve(), Path(info["code"]).resolve())


if __name__ == "__main__":
    unittest.main()

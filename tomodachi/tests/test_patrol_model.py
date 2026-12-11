"""巡查 run（事件全是計時器）帶 --model haiku；作業與使用者事件照 AOM_MODEL（不設就不帶）。

跑法：uv run python -m unittest discover -s tests
"""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent  # noqa: E402


class PatrolModelTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "memory").mkdir()
        (tmp / "memory" / "tasks.md").write_text("- [ ] 寫稿\n")
        self.patches = [mock.patch.object(agent, "DB", tmp / "state.db"),
                        mock.patch.object(agent, "MEM", tmp / "memory"),
                        mock.patch.object(agent, "MODEL", None),
                        mock.patch.object(agent, "MODEL_PATROL", "haiku"),
                        mock.patch.object(agent, "log")]
        for p in self.patches:
            p.start()
        self.cmds = []
        out = json.dumps({"result": "ok", "session_id": "s1", "total_cost_usd": 0.01})
        fake = lambda cmd, **kw: self.cmds.append(cmd) or subprocess.CompletedProcess(cmd, 0, out, "")
        self.patches.append(mock.patch.object(agent.subprocess, "run", side_effect=fake))
        self.patches[-1].start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def model_of(self, cmd):
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else None

    def run_events(self, *sources):
        with agent.db() as c:
            for s in sources:
                c.execute("insert into events(thread, source, body, created) values('t', ?, '看一下', ?)", (s, time.time()))
            evs = c.execute("select * from events").fetchall()
        agent.event_job(1, "t", evs, None)
        return self.cmds[-1]

    def test_timer_run_uses_patrol_model(self):
        cmd = self.run_events("timer")
        self.assertEqual(self.model_of(cmd), "haiku")
        self.assertIn("agent.py task", cmd[cmd.index("-p") + 1])

    def test_mixed_with_user_uses_default(self):
        cmd = self.run_events("timer", "user")
        self.assertIsNone(self.model_of(cmd))
        self.assertNotIn("例行巡查", cmd[cmd.index("-p") + 1])

    def test_http_uses_default(self):
        self.assertIsNone(self.model_of(self.run_events("http")))

    def test_task_run_has_no_model(self):
        agent.task_job(1, "task:x", "寫稿")
        self.assertIsNone(self.model_of(self.cmds[-1]))

    def test_task_run_follows_aom_model(self):
        with mock.patch.object(agent, "MODEL", "sonnet"):
            agent.task_job(1, "task:x", "寫稿")
        self.assertEqual(self.model_of(self.cmds[-1]), "sonnet")

    def test_log_has_model_and_cost(self):
        self.run_events("timer")
        agent.log.assert_any_call("  [t] 模型 haiku，成本 $0.0100")

    def test_patrol_can_add_task(self):
        self.assertIn("Bash(uv run agent.py task:*)", agent.ALLOWED_TOOLS)


if __name__ == "__main__":
    unittest.main()

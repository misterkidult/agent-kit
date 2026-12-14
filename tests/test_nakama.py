import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from nakama import main, validate


class WorkOrderTests(unittest.TestCase):
    def order(self, **changes):
        order = json.loads(Path("examples/work-orders.json").read_text(encoding="utf-8"))[0]
        order.update(changes)
        return order

    def test_example_runs(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["examples/work-orders.json"]), 0)
        self.assertIn("1 張工作單，格式驗證通過", output.getvalue())

    def test_missing_owner_is_rejected(self):
        order = self.order()
        del order["owner"]
        with self.assertRaisesRegex(ValueError, "owner"):
            validate([order])

    def test_completion_requires_evidence(self):
        for status in ("待驗收", "完成"):
            with self.subTest(status=status):
                with self.assertRaisesRegex(ValueError, "result"):
                    validate([self.order(status=status)])
                self.assertEqual(len(validate([self.order(status=status, result="README.md")])), 1)

    def test_malformed_shapes_are_rejected(self):
        for payload in ({}, [], [None], [self.order(owner=7)], [self.order(result=None)]):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    validate(payload)

    def test_unknown_status_or_decision_is_rejected(self):
        for changes in ({"status": "unknown"}, {"door": "unknown"}, {"seat": "boss"}, {"seat": 1}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    validate([self.order(**changes)])

    def test_valid_seats_are_accepted(self):
        for seat in ("", "manager", "crew"):
            with self.subTest(seat=seat):
                self.assertEqual(len(validate([self.order(seat=seat)])), 1)

    def test_file_failures_exit_cleanly(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "orders.json"
            for content in (None, "{broken", "[]", "null"):
                with self.subTest(content=content):
                    if content is not None:
                        path.write_text(content, encoding="utf-8")
                    output, error = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                        self.assertEqual(main([str(path)]), 1)
                    self.assertEqual(output.getvalue(), "")
                    self.assertTrue(error.getvalue().startswith("Nakama："))


if __name__ == "__main__":
    unittest.main()

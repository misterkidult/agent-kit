"""HTTP integration checks; every test owns temporary storage and an OS-assigned port."""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from serve import MeetingStore, ROOT, make_handler, read_meeting
from http.server import ThreadingHTTPServer


class MeetingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.meeting = read_meeting(ROOT / "examples" / "meeting.json")
        self.start()

    def start(self):
        self.store = MeetingStore(self.meeting, self.directory)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.store))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def tearDown(self):
        self.stop()
        self.temp.cleanup()

    def request(self, path="/api/state", payload=None, extra=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"Origin": self.origin, "Content-Type": "application/json"}
        headers.update(extra or {})
        connection.request("GET" if payload is None else "POST", path,
                           None if payload is None else json.dumps(payload), headers)
        response = connection.getresponse()
        body = response.read()
        status = response.status
        connection.close()
        return status, body

    def answer(self, choice="a", note="範例補充"):
        return self.request("/api/answer", {"item": "demo-format", "choice": choice, "note": note})

    def test_answer_survives_restart(self):
        self.assertEqual(self.answer()[0], 200)
        self.stop()
        self.start()
        status, raw = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["answers"]["demo-format"]["note"], "範例補充")

    def test_close_freezes_answers_and_is_idempotent(self):
        self.answer()
        status, first = self.request("/api/close", {})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(first)["closed_at"])
        self.assertEqual(self.answer("b")[0], 409)
        self.assertEqual(self.request("/api/close", {})[1], first)
        self.stop()
        self.start()
        self.assertEqual(self.request()[1], first)
        self.assertEqual(self.answer()[0], 409)
        self.assertEqual(json.loads((self.directory / "meeting-state.json").read_text()), json.loads(first))

    def test_close_preserves_unanswered_items(self):
        status, raw = self.request("/api/close", {})
        result = json.loads(raw)
        self.assertEqual(status, 200)
        self.assertEqual(result["answers"], {})
        self.assertEqual(len(result["meeting"]["items"]), 2)

    def test_deferred_choice_is_saved(self):
        self.assertEqual(self.answer("z", "請補比較資料")[0], 200)
        self.assertEqual(json.loads(self.request()[1])["answers"]["demo-format"]["choice"], "z")

    def test_bad_choice_item_note_and_shape_are_rejected(self):
        self.assertEqual(self.answer("unknown")[0], 400)
        self.assertEqual(self.answer(note="x" * 1001)[0], 400)
        self.assertEqual(self.request("/api/answer", {"item": "missing", "choice": "a"})[0], 400)
        self.assertEqual(self.request("/api/answer", ["bad"])[0], 400)
        self.assertEqual(json.loads(self.request()[1])["answers"], {})

    def test_cross_origin_and_wrong_host_are_rejected(self):
        self.assertEqual(self.request("/api/close", {}, {"Origin": "http://example.invalid"})[0], 403)
        self.assertEqual(self.request(extra={"Host": "example.invalid"})[0], 403)
        self.assertFalse(json.loads(self.request()[1])["closed_at"])

    def test_private_files_and_unknown_routes_are_not_served(self):
        for route in ("/serve.py", "/.git/config", "/../LICENSE", "/meeting-state.json", "/unknown"):
            with self.subTest(route=route):
                self.assertEqual(self.request(route)[0], 404)
        for route in ("/", "/style.css", "/app.js"):
            self.assertEqual(self.request(route)[0], 200)

    def test_different_meeting_and_corrupt_state_are_rejected(self):
        changed = copy.deepcopy(self.meeting)
        changed["title"] = "另一場"
        with self.assertRaises(ValueError):
            MeetingStore(changed, self.directory)
        self.store.path.write_text("broken", encoding="utf-8")
        with self.assertRaises(ValueError):
            MeetingStore(self.meeting, self.directory)
        self.assertEqual(self.store.path.read_text(), "broken")

    def test_duplicate_question_ids_are_rejected(self):
        changed = copy.deepcopy(self.meeting)
        changed["items"][1]["id"] = changed["items"][0]["id"]
        path = self.directory / "input.json"
        path.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_meeting(path)


if __name__ == "__main__":
    unittest.main()

"""Run the local core without a model account or notifications."""
import json
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


def main():
    with tempfile.TemporaryDirectory(prefix="tomodachi-example-") as directory:
        agent.ROOT = Path(directory)
        agent.DB = agent.ROOT / "state.db"
        agent.MEM = agent.ROOT / "memory"
        server = ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            payload = json.dumps({"id": "example-1", "thread": "example", "text": "Hello"}).encode()
            for _ in range(2):
                with urlopen(Request(url + "/event", payload,
                                     {"Content-Type": "application/json"}), timeout=5) as response:
                    assert response.status == 202
            print("HTTP event accepted: 202")
            with agent.db() as connection:
                count = connection.execute("select count(*) from events").fetchone()[0]
                assert count == 1
                print("Duplicate event ignored: 1 event")
                connection.execute("insert into timers(thread, body, due) values(?,?,?)",
                                   ("example", "Check progress", time.time() - 1))
                connection.execute("insert into outbox(thread, body, created) values(?,?,?)",
                                   ("example", "Ready", time.time()))
            agent.scheduler_pass()
            agent.scheduler_pass()
            with agent.db() as connection:
                assert connection.execute("select count(*) from events").fetchone()[0] == 2
            print("Due timer queued: 1 event")
            print("Outbox queued: 1 message")
            with urlopen(url + "/status", timeout=5) as response:
                status = json.load(response)
            assert status["timers"] == []
            assert status["held_notifications"] == 1
            assert status["sent"][0]["body"] == "Ready"
            print("Status: 2 events, 0 active timers, 1 held message")
            print("MVP example: PASS")
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)


if __name__ == "__main__":
    main()

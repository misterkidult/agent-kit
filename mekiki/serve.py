#!/usr/bin/env python3
"""Mekiki: a local meeting page with durable answers and frozen minutes."""
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8")}
BODY_LIMIT = 16384


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_meeting(path):
    meeting = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(meeting, dict):
        raise ValueError("meeting must be an object")
    if not isinstance(meeting.get("no"), str) or not meeting["no"]:
        raise ValueError("meeting.no must be a nonempty string")
    if not isinstance(meeting.get("title"), str) or not meeting["title"]:
        raise ValueError("meeting.title must be a nonempty string")
    for field in ("open", "close"):
        if not isinstance(meeting.get(field, []), list) or not all(isinstance(s, str) for s in meeting.get(field, [])):
            raise ValueError(f"meeting.{field} must be an array of strings")
    items = meeting.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("meeting.items must be a nonempty array")
    ids = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("each item must be an object")
        for field in ("id", "task", "title"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"item.{field} must be a nonempty string")
        if item["id"] in ids:
            raise ValueError("item ids must be unique")
        ids.add(item["id"])
        for field in ("body", "detail", "situation"):
            if not isinstance(item.get(field, ""), str):
                raise ValueError(f"item.{field} must be a string")
        options = item.get("options")
        if not isinstance(options, list) or not 2 <= len(options) <= 6:
            raise ValueError("each item needs 2 to 6 options")
        choices = set()
        for option in options:
            if (not isinstance(option, list) or len(option) != 2 or
                    not all(isinstance(s, str) and s.strip() for s in option) or option[0] in choices):
                raise ValueError("options must be unique [id, label] pairs")
            choices.add(option[0])
    return meeting


class MeetingStore:
    def __init__(self, meeting, directory):
        self.meeting = meeting
        self.path = directory.resolve() / "meeting-state.json"
        self.lock = threading.Lock()
        fingerprint = hashlib.sha256(json.dumps(meeting, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        self.state = {"fingerprint": fingerprint, "meeting": meeting, "answers": {}, "closed_at": None}
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(saved, dict) or saved.get("fingerprint") != fingerprint or
                    saved.get("meeting") != meeting or not isinstance(saved.get("answers"), dict)):
                raise ValueError("saved state differs from meeting; use a new --data-dir")
            if saved.get("closed_at") is not None and not isinstance(saved["closed_at"], str):
                raise ValueError("invalid saved close time")
            for item_id, answer in saved["answers"].items():
                self.validate_answer(item_id, answer)
            self.state = saved
        else:
            self.persist(self.state)

    def validate_answer(self, item_id, answer):
        item = next((i for i in self.meeting["items"] if i["id"] == item_id), None)
        if (not item or not isinstance(answer, dict) or
                answer.get("choice") not in [o[0] for o in item["options"]] or
                not isinstance(answer.get("note"), str) or len(answer["note"]) > 1000):
            raise ValueError("unknown item, invalid choice, or note over 1000 characters")

    def persist(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix=".meeting-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(state, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def update(self, route, payload):
        with self.lock:
            if route == "/api/close" and self.state["closed_at"]:
                return self.state
            if self.state["closed_at"]:
                raise PermissionError("meeting is closed; answers are frozen")
            state = {**self.state, "answers": dict(self.state["answers"])}
            if route == "/api/answer":
                item_id = payload.get("item")
                answer = {"choice": payload.get("choice"), "note": payload.get("note", "")}
                self.validate_answer(item_id, answer)
                state["answers"][item_id] = {**answer, "saved_at": timestamp()}
            else:
                state["closed_at"] = timestamp()
            self.persist(state)
            self.state = state
            return state


def make_handler(store):
    class Handler(http.server.BaseHTTPRequestHandler):
        def reply(self, status, data, content_type="application/json; charset=utf-8"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.valid_host():
                self.reply(403, {"error": "forbidden host"})
            elif self.path == "/favicon.ico":
                self.reply(204, b"")
            elif self.path == "/api/state":
                with store.lock:
                    self.reply(200, store.state)
            elif self.path in ASSETS:
                filename, content_type = ASSETS[self.path]
                self.reply(200, (ROOT / "web" / filename).read_bytes(), content_type)
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if not self.valid_host() or self.headers.get("Origin") != origin:
                self.reply(403, {"error": "forbidden origin"})
                return
            if self.path not in ("/api/answer", "/api/close"):
                self.reply(404, {"error": "not found"})
                return
            lengths = self.headers.get_all("Content-Length", [])
            if (self.headers.get("Transfer-Encoding") or len(lengths) != 1 or
                    not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 5 or
                    not 0 < int(lengths[0]) <= BODY_LIMIT or
                    self.headers.get_content_type() != "application/json"):
                self.reply(400, {"error": "invalid request"})
                return
            try:
                self.connection.settimeout(5)
                raw = self.rfile.read(int(lengths[0]))
                if len(raw) != int(lengths[0]):
                    raise ValueError("incomplete request")
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    raise ValueError("request must be an object")
                self.reply(200, store.update(self.path, payload))
            except PermissionError as error:
                self.reply(409, {"error": str(error)})
            except (ValueError, UnicodeError) as error:
                self.reply(400, {"error": str(error)})
            except OSError:
                self.reply(500, {"error": "could not save; try again"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meeting", type=Path, default=ROOT / "examples" / "meeting.json")
    parser.add_argument("--data-dir", type=Path, default=Path(".mekiki-data"))
    parser.add_argument("--port", type=int, default=8871)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or args.port == 8790:
        parser.error("choose port 0 (automatic), or 1..65535 except reserved port 8790")
    try:
        store = MeetingStore(read_meeting(args.meeting), args.data_dir)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Mekiki: {error}\n")
    print(f"Mekiki ready: http://127.0.0.1:{server.server_port}/", flush=True)
    print("Storage: meeting-state.json in the selected data directory", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

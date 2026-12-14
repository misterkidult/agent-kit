# /// script
# requires-python = ">=3.11"
# ///
"""Tomodachi：單一使用者的常駐 agent 核心。

    事件收件匣 inbox ─┐                   ┌─▶ claude -p（位子 1）
    計時器 timers ────┼─▶ 派工（每 5 秒）─┼─▶ claude -p（位子 2）   同時最多 settings.json 的 slots 個
    作業單 tasks.md ──┘                   └─▶ claude -p（位子 3）   做完程式打勾；你的話與計時器優先
                              ▼
                       outbox ─▶ dispatcher（macOS 通知，或 AOM_NOTIFY_CMD）

指令：
    uv run agent.py serve                      常駐（HTTP 收件＋scheduler＋worker＋dispatcher）
    uv run agent.py say "幫我…" [--thread x]   以使用者身分丟一則事件
    uv run agent.py status                     看收件匣、計時器、outbox
    uv run agent.py task "要做的事"             加一張作業單（寫進 memory/tasks.md）
    uv run agent.py today                      看今天做了什麼
  給 agent 用的工具（它透過 Bash 呼叫）：
    uv run agent.py send "訊息"
    uv run agent.py timer "要做什麼" --in 30m | --at 2026-11-23T09:00 [--every 1d]
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parent
# Runtime 資料目錄預設與程式碼分離（可用 AOM_DATA_ROOT 覆寫，避免 state.db / memory / work 混進 git repo）
ROOT = Path(os.environ.get("AOM_DATA_ROOT", str(Path.home() / ".local/share/tomodachi"))).expanduser()
DB = ROOT / "state.db"
MEM = ROOT / "memory"
PORT = int(os.environ.get("AOM_PORT", "8787"))
ENGINE = os.environ.get("AOM_ENGINE", "claude").lower()
if ENGINE not in ("claude", "codex"):
    raise ValueError("AOM_ENGINE 只接受 claude 或 codex")
MODEL = os.environ.get("AOM_MODEL")  # 不設就用所選引擎的預設模型
MODEL_PATROL = os.environ.get("AOM_MODEL_PATROL", "haiku" if ENGINE == "claude" else "")
NOTIFY_CMD = os.environ.get("AOM_NOTIFY_CMD")  # 例：'curl -d @- https://ntfy.sh/xxx'，訊息從 stdin 進
RUN_TIMEOUT = 15 * 60
MAX_ATTEMPTS = 3

# 權限：預設全擋，只放這幾樣。-p 模式下沒列的工具一律拒絕，不會停下來問。
ALLOWED_TOOLS = [
    "Read", "Glob", "Grep", "WebSearch", "WebFetch",
    "Write(./memory/**)", "Edit(./memory/**)", "Write(./work/**)", "Edit(./work/**)",
    "Bash(uv run agent.py send:*)", "Bash(uv run agent.py timer:*)", "Bash(uv run agent.py task:*)",
    'Bash(uv run "$AOM_CODE_ROOT"/agent.py send:*)',
    'Bash(uv run "$AOM_CODE_ROOT"/agent.py timer:*)',
    'Bash(uv run "$AOM_CODE_ROOT"/agent.py task:*)',
]

SCHEMA = """
create table if not exists events(
  id integer primary key, ext_id text unique, thread text, source text, body text,
  fresh integer default 0, status text default 'pending', attempts integer default 0, created real);
create table if not exists timers(
  id integer primary key, thread text, body text, due real, every_sec integer, status text default 'active');
create table if not exists sessions(thread text primary key, session_id text, updated real);
create table if not exists outbox(
  id integer primary key, thread text, body text, created real, delivered real,
  kind text default 'msg', answered real);
create table if not exists kv(k text primary key, v text);
create table if not exists runs(
  id integer primary key, kind text, thread text, task text, what text,
  started real, finished real, ok integer, result text);
"""

wake = threading.Event()


@contextlib.contextmanager
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("pragma table_info(outbox)")}
            if "kind" not in cols:
                c.execute("alter table outbox add column kind text default 'msg'")
                c.execute("alter table outbox add column answered real")
            yield c
    finally:
        c.close()


def add_event(thread, source, body, ext_id=None, fresh=False):
    with db() as c:
        c.execute("insert or ignore into events(ext_id, thread, source, body, fresh, created) values(?,?,?,?,?,?)",
                  (ext_id, thread, source, body, int(fresh), time.time()))
        if source in ("user", "http"):  # 使用者在這串講話＝這串的問題算回了
            c.execute("update outbox set answered=? where thread=? and kind='ask' and answered is null", (time.time(), thread))
    wake.set()


def kv_get(c, k):
    r = c.execute("select v from kv where k=?", (k,)).fetchone()
    return json.loads(r["v"]) if r else None


def kv_set(c, k, v):
    c.execute("insert or replace into kv values(?,?)", (k, json.dumps(v)))


def parse_dur(s):
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return int(float(s[:-1]) * units[s[-1]]) if s and s[-1] in units else int(s)


# ── scheduler：計時器到期只丟事件進收件匣，不直接開 run ──
def scheduler_pass():
    now = time.time()
    with db() as c:
        for t in c.execute("select * from timers where status='active' and due<=?", (now,)).fetchall():
            if t["every_sec"]:
                n = int((now - t["due"]) // t["every_sec"]) + 1
                c.execute("update timers set due=? where id=?", (t["due"] + n * t["every_sec"], t["id"]))
            else:
                c.execute("update timers set status='done' where id=?", (t["id"],))
            # 排程（every）每次開新 session；follow-up 接回原本那段對話
            c.execute("insert or ignore into events(ext_id, thread, source, body, fresh, created) values(?,?,?,?,?,?)",
                      (f"timer:{t['id']}:{t['due']}", t["thread"], "timer", t["body"],
                       int(bool(t["every_sec"])), now))
            wake.set()


log_lock = threading.Lock()
tasks_lock = threading.Lock()


def append_log(head, result):
    path = MEM / "log" / f"{datetime.now():%Y-%m-%d}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    with log_lock, path.open("a") as f:
        f.write(f"## {datetime.now():%H:%M} {head}\n{result.strip()}\n\n")


def check_off(text):
    """作業做完由程式打勾，agent 不碰 tasks.md（好幾個同時改會互相蓋掉）。"""
    p = MEM / "tasks.md"
    with tasks_lock:
        lines = p.read_text().splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("- [ ] ") and line[6:].strip() == text:
                lines[i] = "- [x] " + line[6:]
                break
        p.write_text("".join(lines))


def settings():
    try:
        return json.loads((ROOT / "settings.json").read_text())
    except Exception:
        return {}


def slots():
    return max(1, int(settings().get("slots", 3)))


# ── run 本身：一次 run＝一個 CLI 工作，做完就結束 ──
def session_key(thread):
    return thread if ENGINE == "claude" else f"codex:{thread}"


def load(name):
    p = MEM / name
    return p.read_text() if p.exists() else ""


def system_prompt():
    return f"""你是單一使用者的背景 agent。有事件、計時器或作業才醒來執行一次。

完成時有三種做法：有結果就呼叫 `uv run "$AOM_CODE_ROOT"/agent.py send "訊息"`；沒有需要回報的事就結束；需要使用者決定時呼叫 `uv run "$AOM_CODE_ROOT"/agent.py send --ask "問題"`，等使用者回覆後再續做。

要稍後繼續，用 `uv run "$AOM_CODE_ROOT"/agent.py timer "要做什麼" --in 30m`。持續資料放在 ./memory/，產出放 ./work/。`tasks.md` 由程式勾選，請勿自行改勾。

## 使用者規則
{load('instructions.md')}

## 記憶索引
{load('index.md')}
"""


def reported():
    with db() as c:
        sent = c.execute("select created, body from outbox order by id desc limit 10").fetchall()
    return "\n".join(f"- {datetime.fromtimestamp(r['created']):%m-%d %H:%M} {r['body']}" for r in reversed(sent)) or "（還沒送過）"


def event_prompt(evs):
    lines = "\n".join(f"- [{e['source']} {datetime.fromtimestamp(e['created']):%m-%d %H:%M}] {e['body']}" for e in evs)
    return f"現在時間 {datetime.now():%Y-%m-%d %H:%M}。\n\n最近已告訴使用者的（別重複）：\n{reported()}\n\n這次醒來的事件：\n{lines}"


PATROL_NOTE = ("\n\n這次是例行巡查，用的是便宜的小模型。看狀態、記一筆、該提醒就送，這些自己做；"
               "要深做（寫稿、改程式、需要判斷取捨）就不自己做，"
               '用 `uv run "$AOM_CODE_ROOT"/agent.py task "一句話：要做什麼、原件在哪、做完的標準"` 開一張作業交給預設模型，然後結束。')


def task_prompt(text):
    return (f"現在時間 {datetime.now():%Y-%m-%d %H:%M}。\n\n最近已告訴使用者的（別重複）：\n{reported()}\n\n"
            f"這次的作業（作業單上的一行）：{text}\n\n"
            f"做完就結束，程式會在作業單上打勾。做不完的把進度寫進 memory/progress/。"
            f"最後一則回覆寫 1–3 行「這件做了什麼」，會記進今天的日誌。")


def run_claude(prompt, session_id, thread, model, timeout=RUN_TIMEOUT):
    # 只吃這個資料夾的設定：不載入使用者層的 hooks、CLAUDE.md、自動記憶
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--setting-sources", "project",
           "--append-system-prompt", system_prompt(), "--allowedTools", *ALLOWED_TOOLS]
    if session_id:
        cmd += ["--resume", session_id]
    if model:
        cmd += ["--model", model]
    env = {**os.environ, "AOM_THREAD": thread,
           "AOM_CODE_ROOT": str(CODE_ROOT), "AOM_DATA_ROOT": str(ROOT),
           "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    try:
        p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, None, "時間到，還沒做完（進度看 memory/progress/）"
    out = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
    cost = out.get("total_cost_usd")
    log(f"  [{thread}] 模型 {model or '預設'}，成本 " + (f"${cost:.4f}" if cost is not None else "不明"))
    return p.returncode == 0 and not out.get("is_error"), out.get("session_id"), out.get("result") or p.stderr[-500:]


def run_codex(prompt, session_id, thread, model, timeout=RUN_TIMEOUT):
    cmd = ["codex", "exec", "--json", "--sandbox", "workspace-write",
           "-c", "project_doc_max_bytes=65536", "-C", str(ROOT)]
    if session_id:
        cmd += ["resume", session_id]
    if model:
        cmd += ["--model", model]
    cmd.append(system_prompt() + "\n\n" + prompt)
    env = {**os.environ, "AOM_THREAD": thread,
           "AOM_CODE_ROOT": str(CODE_ROOT), "AOM_DATA_ROOT": str(ROOT)}
    try:
        p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, None, "時間到，還沒做完（進度看 memory/progress/）"
    except OSError as e:
        return False, None, f"Codex 無法啟動：{e}"
    sid = session_id
    result = ""
    completed = False
    failed = False
    for line in p.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "thread.started":
            sid = event.get("thread_id") or sid
        elif event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message":
            result = event["item"].get("text", result)
        elif event.get("type") == "item.completed" and event.get("item", {}).get("type") == "error":
            failed = True
            result = event["item"].get("message", result)
        elif event.get("type") == "turn.completed":
            completed = True
        elif event.get("type") == "turn.failed":
            failed = True
            result = event.get("error", {}).get("message", result)
    log(f"  [{thread}] 引擎 codex，模型 {model or '預設'}，成本不明")
    ok = p.returncode == 0 and completed and not failed and bool(sid)
    return ok, sid if ok else None, result or p.stderr[-500:] or "Codex 未完成工作"


def run_agent(prompt, session_id, thread, model, timeout=RUN_TIMEOUT):
    runner = run_codex if ENGINE == "codex" else run_claude
    return runner(prompt, session_id, thread, model, timeout)


def waiting_on_user(c, thread):
    return c.execute("select 1 from outbox where thread=? and kind='ask' and answered is null", (thread,)).fetchone()


def finish_run(run_id, thread, ok, sid, result, task=None):
    with db() as c:
        c.execute("update runs set finished=?, ok=?, result=? where id=?", (time.time(), int(ok), (result or "")[:2000], run_id))
        if sid:
            c.execute("insert or replace into sessions values(?,?,?)", (session_key(thread), sid, time.time()))
        if task is None and thread.startswith("task:"):  # 回覆接回作業的對話：找出是哪張作業
            r = c.execute("select task from runs where thread=? and task is not null order by id desc limit 1", (thread,)).fetchone()
            task = r["task"] if r else None
        done = ok and task and not waiting_on_user(c, thread)
    if task:
        append_log(f"〔{task[:40]}〕", result or "（沒有回報）")
    if done:
        check_off(task)
    log(f"  [{thread}] {'ok' if ok else 'FAIL'}: {(result or '').strip()[:200]}")


def event_job(run_id, thread, evs, session_id):
    patrol = all(e["source"] == "timer" for e in evs)  # 只有計時器叫醒＝巡查；有你的話或 http 事件就用預設模型
    prompt = event_prompt(evs) + (PATROL_NOTE if patrol else "")
    ok, sid, result = run_agent(prompt, session_id, thread, (MODEL_PATROL or MODEL) if patrol else MODEL)
    ids = [e["id"] for e in evs]
    marks = ",".join("?" * len(ids))
    with db() as c:
        if ok:
            c.execute(f"update events set status='done' where id in ({marks})", ids)
        else:
            c.execute(f"update events set status=case when attempts>=? then 'failed' else 'pending' end where id in ({marks})",
                      [MAX_ATTEMPTS, *ids])
    finish_run(run_id, thread, ok, sid, result)
    wake.set()


def task_job(run_id, thread, text):
    ok, sid, result = run_agent(task_prompt(text), None, thread, MODEL)
    finish_run(run_id, thread, ok, sid, result, task=text)
    wake.set()


# ── 派工：每 5 秒（或被叫醒）看一次，有空位就派；你的話與計時器優先，再來是作業單 ──
def dispatch_pass():
    jobs = []
    with db() as c:
        running = c.execute("select thread from runs where finished is null").fetchall()
        busy = {r["thread"] for r in running}
        free = slots() - len(running)
        for r in c.execute("select thread from events where status='pending' order by id").fetchall():
            th = r["thread"]
            if free <= 0 or th in busy:
                continue
            evs = c.execute("select * from events where status='pending' and thread=? order by id", (th,)).fetchall()
            ids = [e["id"] for e in evs]
            c.execute(f"update events set status='running', attempts=attempts+1 where id in ({','.join('?' * len(ids))})", ids)
            sess = c.execute("select session_id from sessions where thread=?", (session_key(th),)).fetchone()
            sid = None if any(e["fresh"] for e in evs) or not sess else sess["session_id"]
            cur = c.execute("insert into runs(kind, thread, what, started) values(?,?,?,?)",
                            ("event", th, evs[-1]["body"][:80], time.time()))
            jobs.append((event_job, (cur.lastrowid, th, evs, sid)))
            busy.add(th)
            free -= 1
        if free > 0:
            for item in read_tasks():
                if free <= 0:
                    break
                text = item["text"]
                th = "task:" + hashlib.sha1(text.encode()).hexdigest()[:8]
                fails = c.execute("select count(*) from runs where task=? and ok=0", (text,)).fetchone()[0]
                if item["done"] or th in busy or fails >= MAX_ATTEMPTS or waiting_on_user(c, th):
                    continue
                cur = c.execute("insert into runs(kind, thread, task, what, started) values(?,?,?,?,?)",
                                ("task", th, text, text[:80], time.time()))
                jobs.append((task_job, (cur.lastrowid, th, text)))
                busy.add(th)
                free -= 1
    for fn, args in jobs:  # 認領寫進資料庫之後才開工，同一張不會被拿兩次
        log(f"run [{args[1]}] {fn.__name__}")
        threading.Thread(target=fn, args=args, daemon=True).start()


# ── dispatcher：把 outbox 送出去 ──
def deliver(body):
    if NOTIFY_CMD:
        subprocess.run(NOTIFY_CMD, shell=True, input=body, text=True)
    else:
        subprocess.run(["osascript", "-e", "on run argv", "-e", "display notification (item 1 of argv) with title \"Tomodachi\"",
                        "-e", "end run", body])  # 內文走參數，不拼進腳本：中文、引號、換行都不用跳脫


def dispatcher_pass():
    with db() as c:
        for m in c.execute("select * from outbox where delivered is null order by id").fetchall():
            deliver(m["body"])
            c.execute("update outbox set delivered=? where id=?", (time.time(), m["id"]))
            log(f"  → 送出：{m['body'][:120]}")


# ── HTTP 收件：只負責快速收下，不做判斷 ──
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        if self.path == "/event":
            add_event(d.get("thread", "user"), d.get("source", "http"), d["text"], d.get("id"))
        else:
            return self.send_error(404)
        self.send_response(202)
        self.end_headers()

    def do_GET(self):
        if self.path == "/outbox":
            with db() as c:
                data = [dict(r) for r in c.execute("select * from outbox order by id desc limit 20")]
        elif self.path == "/status":
            data = status_json()
        else:
            return self.send_error(404)
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def read_tasks():
    p = MEM / "tasks.md"
    items = []
    for line in (p.read_text().splitlines() if p.exists() else []):
        if line.startswith(("- [ ] ", "- [x] ", "- [X] ")):
            items.append({"done": line[3] in "xX", "text": line[6:].strip()})
    return items


def status_json():
    """本機狀態 API：工作、問題、作業、通知與計時器。"""
    now = time.time()
    with db() as c:
        runs = [{"kind": r["kind"], "thread": r["thread"], "what": r["what"], "since": r["started"]}
                for r in c.execute("select * from runs where finished is null order by id")]
        asks = [dict(r) for r in c.execute(
            "select id, thread, body, created from outbox where kind='ask' and answered is null order by id")]
        sent = [dict(r) for r in c.execute(
            "select id, body, created, delivered, kind from outbox order by id desc limit 10")]
        timers = [dict(r) for r in c.execute(
            "select id, body, due, every_sec from timers where status='active' order by due")]
        held = c.execute("select count(*) from outbox where delivered is null").fetchone()[0]
    wakes = [x["due"] for x in timers]
    tasks = read_tasks()
    logp = MEM / "log" / f"{datetime.now():%Y-%m-%d}.md"
    today = []
    if logp.exists():
        for block in logp.read_text().split("## ")[1:]:
            head, _, body = block.partition("\n")
            today.append({"time": head.strip(), "text": body.strip()})
    return {
        "running": True, "now": now, "rhythm": None,
        "current": runs[0] if runs else None,  # None＝睡著
        "runs": runs, "slots": slots(),
        "next_wake": min(wakes) if wakes else None,
        "held_notifications": held,
        "asks": asks,
        "tasks": {"done": sum(x["done"] for x in tasks), "total": len(tasks), "items": tasks},
        "today": today, "sent": sent, "timers": timers,
        "paths": {"root": str(ROOT), "instructions": str(MEM / "instructions.md"), "tasks": str(MEM / "tasks.md")},
    }


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def serve():
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = open(ROOT / "state.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # 一個收件匣只准一個 serve
    except BlockingIOError:
        sys.exit("已經有一個 serve 在跑")
    MEM.mkdir(parents=True, exist_ok=True)
    with db() as c:  # 上次當掉時跑到一半的，重新排回去
        c.execute("update events set status='pending' where status='running'")
        c.execute("update runs set finished=?, ok=0, result='服務重啟，中斷' where finished is null", (time.time(),))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log(f"serve：http://127.0.0.1:{PORT}/event 收件，同時最多 {slots()} 個，資料在 {DB}")
    while True:  # 這個迴圈不會被 run 卡住：run 在各自的執行緒裡跑
        scheduler_pass()
        dispatch_pass()
        dispatcher_pass()
        wake.wait(5)
        wake.clear()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    sub.add_parser("status")
    s = sub.add_parser("say"); s.add_argument("text"); s.add_argument("--thread")
    s = sub.add_parser("send"); s.add_argument("text"); s.add_argument("--ask", action="store_true")
    s = sub.add_parser("timer"); s.add_argument("text")
    s.add_argument("--in", dest="in_"); s.add_argument("--at"); s.add_argument("--every")
    s.add_argument("--thread")
    s = sub.add_parser("task"); s.add_argument("text")
    sub.add_parser("today")
    a = ap.parse_args()
    thread = os.environ.get("AOM_THREAD", "user")

    if a.cmd == "serve":
        serve()
    elif a.cmd == "say":
        if not a.thread:  # 沒指定就接回最近一則通知的那段對話，回覆才對得上它問的問題
            with db() as c:
                last = c.execute("select thread from outbox order by id desc limit 1").fetchone()
            a.thread = last["thread"] if last else "user"
        add_event(a.thread, "user", a.text)
        print("已收下")
    elif a.cmd == "send":
        with db() as c:
            c.execute("insert into outbox(thread, body, created, kind) values(?,?,?,?)",
                      (thread, a.text, time.time(), "ask" if a.ask else "msg"))
        print("已排入 outbox")
    elif a.cmd == "timer":
        due = datetime.fromisoformat(a.at).timestamp() if a.at else time.time() + parse_dur(a.in_ or "0s")
        every = parse_dur(a.every) if a.every else None
        with db() as c:
            c.execute("insert into timers(thread, body, due, every_sec) values(?,?,?,?)",
                      (a.thread or thread, a.text, due, every))
        print(f"計時器設在 {datetime.fromtimestamp(due):%m-%d %H:%M}" + (f"，每 {a.every} 一次" if every else ""))
    elif a.cmd == "task":
        MEM.mkdir(exist_ok=True)
        p = MEM / "tasks.md"
        with p.open("a") as f:
            f.write(f"- [ ] {a.text}\n")
        print(f"已加進 {p}")
    elif a.cmd == "today":
        p = MEM / "log" / f"{datetime.now():%Y-%m-%d}.md"
        print(p.read_text() if p.exists() else "今天還沒有紀錄")
    elif a.cmd == "status":
        with db() as c:
            for name, q in [("事件", "select id, thread, source, status, substr(body,1,60) b from events order by id desc limit 10"),
                            ("計時器", "select id, thread, datetime(due,'unixepoch','localtime') due, every_sec, status, substr(body,1,60) b from timers where status='active'"),
                            ("outbox", "select id, datetime(created,'unixepoch','localtime') t, delivered is not null sent, substr(body,1,80) b from outbox order by id desc limit 10")]:
                print(f"── {name}")
                for r in c.execute(q):
                    print("  ", " | ".join(str(v) for v in dict(r).values()))


if __name__ == "__main__":
    main()

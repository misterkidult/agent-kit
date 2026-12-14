# Tomodachi

Tomodachi is a local background agent for a single user. An event inbox, timers, and Markdown work orders wake work, and results enter an outbox. Requires macOS and Python 3.11+; the minimal example uses only the standard library and needs no model account or paid services.

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit/tomodachi
python3 examples/minimal.py
```

一套只服務一位使用者的本機背景 agent：事件收件匣、計時器與 Markdown 作業單喚醒工作，結果進入送出佇列。HTTP 服務只監聽 `127.0.0.1`，沒有登入或多人權限。

## 安裝

需要 macOS 與 Python 3.11 以上。核心與最小範例只用 Python 標準函式庫，不需要安裝 Python 套件。

```bash
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit/tomodachi
mkdir -p ~/.local/share/tomodachi
cp settings.example.json ~/.local/share/tomodachi/settings.json
```

## 跑最小範例

```bash
python3 examples/minimal.py
```

範例在暫存目錄實際啟動本機 HTTP 收件服務，驗證事件去重、到期計時器與送出佇列，完成後關閉服務並清除範例資料。不呼叫模型、不使用帳號、不發通知，沒有模型費用。

預期輸出：

```text
HTTP event accepted: 202
Duplicate event ignored: 1 event
Due timer queued: 1 event
Outbox queued: 1 message
Status: 2 events, 0 active timers, 1 held message
MVP example: PASS
```

## 啟動背景工作

這一步才需要 `uv`，以及已安裝、登入的 Claude Code 或 Codex CLI；模型使用可能計費。Claude 執行的成本會寫到標準輸出；Codex 成本目前無法取得，需由該服務的用量頁確認。

```bash
uv run agent.py serve
```

另開終端機，在同一個資料夾執行：

```bash
uv run agent.py say "整理今天的待辦"
uv run agent.py task "整理會議筆記"
uv run agent.py timer "檢查進度" --in 30m
uv run agent.py status
```

按 `Ctrl-C` 停止服務。Runtime 資料（`memory/`、`work/`、`state.db`、`state.lock`、`settings.json`）預設與程式碼物理分離，存在 `~/.local/share/tomodachi/`（可用環境變數 `AOM_DATA_ROOT` 指定其他可寫目錄），不進 Git repo。個人規則放 `$AOM_DATA_ROOT/memory/instructions.md`；首次啟動會自動建立目錄。

## 設定與界線

- `AOM_ENGINE=codex` 切換到 Codex，預設使用 Claude；`AOM_MODEL` 指定工作模型。
- `AOM_MODEL_PATROL` 指定計時器巡查模型，Claude 預設為 `haiku`。
- `settings.json` 的 `slots` 控制同時工作的數量，預設為 3。
- Claude 工具允許清單見 `agent.py` 的 `ALLOWED_TOOLS`；Codex 使用 `workspace-write`，可改動整個程式庫。
- 預設使用 macOS 本機通知。`AOM_NOTIFY_CMD` 可指定其他送出指令，內文從 stdin 傳入；這是本機 shell 指令，請自行確認內容。
- `AOM_PORT` 可改服務埠，預設為 8787。API：`POST /event`（JSON 含 `text`，可選 `thread`、`source`、`id`）、`GET /status`、`GET /outbox`。
- 單一使用者、本機使用，沒有認證。不要將服務直接暴露到公網。
- 不含選單列 App、會議頁、互動分頁或跨機通知；此版沒有驗證真實模型工作與通知送達。

## 測試

```bash
python3 -m unittest discover -s tests -v
```

測試使用隔離資料與模擬模型回應，不會呼叫付費模型。

## 授權

MIT，見 [LICENSE](LICENSE)。

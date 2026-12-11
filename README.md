# agent-kit

同時用很多個 AI agent 時，常卡在三件事：交代完它不會自己動、好幾個 agent 互相改到同一份東西、每個都停下來等你決定。agent-kit 是三個各管一件的小工具：**Tomodachi** 讓 agent 被事件和計時器叫醒、自己往下做；**Nakama** 用管理者／船員的工作單分工，誰做、做完交回給誰寫清楚；**Mekiki** 把卡在你身上的決定收成一場短會議，一題一頁點完。

> 這是公開的精簡版，和作者每天在用的不是同一份程式。作者自用版另有選單列 App、手機會議頁、多台電腦派工等，不公開。

## English summary

agent-kit bundles three small, standalone tools for running many AI agents at once:

- **Tomodachi** — a local background agent for one user: an event inbox, timers, and Markdown work orders wake work up, and results go to an outbox.
- **Nakama** — a text protocol for splitting work between a manager and crew, with a Claude Code skill and an offline JSON work-order checker.
- **Mekiki** — a local meeting page for decisions that need human judgment: one question per page, then close to freeze the record.

Each tool runs on its own with Python's standard library — no extra packages, paid services, or accounts.

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit
python3 tomodachi/examples/minimal.py
```

## 安裝

需要 Python 3.10 以上（Tomodachi 需要 macOS 與 Python 3.11 以上）。三個工具都只用標準函式庫，下載後進各自資料夾就能跑：

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit
```

## Tomodachi：讓 agent 自己動

一套只服務一位使用者的本機背景 agent：事件收件匣、計時器與 Markdown 作業單喚醒工作，結果進入送出佇列。

```sh
cd tomodachi
python3 examples/minimal.py
```

說明與設定見 [tomodachi/](tomodachi/)。

## Nakama：分工不互相改到

讓 AI 助理以「管理者／船員」分工的文字協定，搭配離線工作單檢查工具。管理者定義完成條件與交還對象；船員執行、回報產出，再交回驗收。

```sh
cd nakama
python3 nakama.py examples/work-orders.json
```

說明與 Claude Code skill 見 [nakama/](nakama/)。

## Mekiki：把等你決定的事收成一場會

把需要人判斷的決定整理成一場短會議：總覽 → 一題一頁 → 總結 → 散會，散會後答案與題目一起凍結成記錄。

```sh
cd mekiki
python3 serve.py --port 8871
```

再開 http://127.0.0.1:8871/ 。說明見 [mekiki/](mekiki/)。

## 授權

MIT，見 [LICENSE](LICENSE)。三個子資料夾各自保留原本的 LICENSE。

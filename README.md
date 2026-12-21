# agent-kit

**給 agent 讀的入口：請從 [AGENTS.md](AGENTS.md) 開始。**

這個 repo 放兩件事。一、讓 agent 讀懂需求和運作道理後，自己為你搭工作環境：`AGENTS.md` 與 `principles/` 寫的是你要達成什麼、為什麼這樣設計、怎麼證明搭對了，沒有一鍵安裝，也沒有要它照貼的腳本；它依你手上的工具和習慣提方案，你同意才動手。二、三個參考實作：Tomodachi、Nakama、Mekiki，是作者把這些道理做成小工具的樣子。

不必安裝參考實作。讀它們是為了看懂道理怎麼落地，你的 agent 會依你的環境自己搭；想直接試跑也可以，見下方各段。

## 鬧鐘、小組、會議

自動化的意思是：agent 自己接事、自己做、自己交，你只看結果、只做判斷。每次開口叫它做一件事，是手動；事情一進來它就照約好的規則處理，才是自動化。

- **鬧鐘**：到點自己叫醒它去做事。被叫醒的是 PM（盯一個任務的 agent），PM 醒來讀任務、決定下一步、派工作者做事。
- **小組**：一位管事的、一位做事的，先講好怎樣算做完。分三種位子：Super PM 提醒各個 PM 推進、只管進度不動手；PM 盯一個任務、派工、核收；工作者做事，交回附證據。
- **會議**：它把要你定的事收成一場，你一題一頁點完。它用簡報說明工作進度和為什麼這樣做，再請你決定。

三者怎麼接：鬧鐘叫醒 PM → PM 帶小組（Super PM 提醒、工作者做事）→ 會議用簡報向你報告進度與原因，並請你決定。

| 名稱 | 一句話 | 需求與道理 | 參考實作 |
|---|---|---|---|
| 鬧鐘：讓它一直在 | 事情有一個固定入口，到點叫醒 PM 處理 | [principles/alarm.md](principles/alarm.md) | [tomodachi/](tomodachi/) |
| 小組：畫好邊界，讓它自己提案、自己做完 | 先講好範圍和怎樣算做完 | [principles/team.md](principles/team.md) | [nakama/](nakama/) |
| 會議：用簡報說明進度和為什麼這樣做 | 先一句結果，進度與原因各一頁，要決定的事集中一次問 | [principles/meeting.md](principles/meeting.md) | [mekiki/](mekiki/) |

## 四件事永遠由你決定

對外送出（寄信、發文、交給客戶）｜花錢｜刪了回不來的東西｜品味判斷（選哪一版）。agent 碰到這四件一律停下來問你，這是小組邊界的一部分。道理見 [principles/four-stops.md](principles/four-stops.md)。

## 怎麼用

從你信任的來源取得這個 repo，更新時先看改了什麼。

1. 把網址交給你的 agent（Claude Code、Codex 等），跟它說：「讀 AGENTS.md 和 principles/，盤點我的〈資料夾〉，告訴我你打算怎麼搭、為什麼。先不要改任何東西。」
2. 它會先交一張現況表，再交最多三個搭建方案。你挑一個，回「好」。
3. 它寫好完成條件給你看，搭完自己驗、演一次給你看。

## 目錄

```
AGENTS.md            給 agent 的入口：怎麼讀、工作順序、每天怎麼跑、四件事
CLAUDE.md            Claude Code 會自動讀，指向 AGENTS.md
principles/          鬧鐘、小組、會議＋四件事，各分需求、道理、驗收
skills/              agent 自己做事的步驟：盤點、提方案、完成條件、報告
examples/designer/   設計師情境示意（虛構，不要照抄）
tomodachi/           參考實作：讓 agent 自己動
nakama/              參考實作：分工不互相改到
mekiki/              參考實作：把等你決定的事收成一場會
```

## 三個參考實作

同時用很多個 AI agent 時，常卡在三件事：交代完它不會自己動、好幾個 agent 互相改到同一份東西、每個都停下來等你決定。這三個參考實作各管一件：**Tomodachi** 讓 agent 被事件和計時器叫醒、自己往下做；**Nakama** 用管理者／船員的工作單分工，誰做、做完交回給誰寫清楚；**Mekiki** 把卡在你身上的決定收成一場短會議，一題一頁點完。

> 這是公開的精簡版，和作者每天在用的不是同一份程式。作者自用版另有選單列 App、手機會議頁、多台電腦派工等，不公開。

## English summary

Start with [AGENTS.md](AGENTS.md). It and `principles/` describe the needs, the reasoning, and the acceptance checks behind agent automation, so an agent can understand them and build a setup that fits its user's own tools. The principles come in three parts that work in sequence: the Alarm wakes a PM agent on schedule; the PM leads the Team (a Super PM that only tracks progress and nudges PMs, PMs that own one task each, and workers that hand back work with evidence); and the Meeting reports progress and reasons as a short briefing, then collects the user's decisions in one session. There is no installer to copy; the three tools below are reference implementations to read.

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

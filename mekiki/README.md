# Mekiki

Mekiki is a local meeting page for decisions that need human judgment: overview, one question per page, summary, and close. Choose options, add notes, and close the meeting to freeze its questions and answers into a record. Requires Python 3.10+ and a browser; no extra packages, paid services, or accounts are needed. After starting the server, open http://127.0.0.1:8871/ in your browser.

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit/mekiki
python3 serve.py --port 8871
```

把需要人判斷的決定整理成一場短會議：總覽 → 一題一頁 → 總結 → 散會。每題可以選選項、補充文字，散會後答案與題目一起凍結成記錄。這是可獨立執行的最小版本。

## 安裝

需要 Python 3.10 以上與瀏覽器。沒有第三方套件、付費服務或帳號設定。

下載 agent-kit 並進入 `mekiki/` 資料夾，不需要安裝 Python 套件：

```sh
git clone https://github.com/misterkidult/agent-kit.git && cd agent-kit/mekiki
```

## 跑最小範例

在 `mekiki/` 資料夾執行：

```sh
python3 serve.py --port 8871
```

終端機顯示：

```text
Mekiki ready: http://127.0.0.1:8871/
Storage: meeting-state.json in the selected data directory
```

手動開啟 http://127.0.0.1:8871/ 。按「下一頁」進入第一題，選一個選項、填補充，再按「下一頁」會保存答案；也可以按「儲存答案」留在原頁。總結會列出所有答案與未答題，按「散會，凍結會議記錄」完成。

答案會保存在 `.mekiki-data/meeting-state.json`。散會後可按「下載會議記錄」取得相同內容；未答題及選擇待補資料的題目都會保留。按 `Ctrl+C` 停止服務，再用相同指令啟動，答案和散會狀態仍在。

每次跑一場全新的範例，可使用另一個資料夾：

```sh
DEMO_DIR="$(mktemp -d)"
python3 serve.py --port 8872 --data-dir "$DEMO_DIR"
```

`--port 0` 會自動選空閒埠，以終端機顯示的網址為準。埠 `8790` 保留不用。

## 換自己的題目

複製 `examples/meeting.json` 並編輯副本：

```sh
cp examples/meeting.json meeting.json
python3 serve.py --meeting meeting.json --data-dir .another-meeting --port 8872
```

- 會議必填：`no`、`title`、非空的 `items`。
- 每題必填：唯一的 `id`、`task`、`title`，以及 2–6 個 `options`。
- 每個選項為 `["選項代號", "顯示文字"]`，同題代號不重複。
- 選填：會議的 `open`、`close` 是文字陣列；題目的 `situation`、`body`、`detail` 是文字。`body` 用全形「｜」分行。
- `other`、`z` 是範例慣例，後端會原樣保存代號；不會自動派工。

同一份資料夾綁定同一版題目。改了題目請換新的 `--data-dir`，程式會拒絕把舊答案混進不同題目。所有持久資料都在指定資料夾，複製該資料夾即可備份。主持流程見 [SKILL.md](SKILL.md)。

## 驗證

```sh
python3 -m unittest discover -s tests -v
```

測試使用臨時資料夾與自動分配的本機埠，涵蓋回答保存、重啟恢復、未答題散會、散會凍結、重複散會、輸入驗證與來源限制。

## 範圍與限制

這是單人、本機使用的 MVP。服務只綁定 `127.0.0.1`，網址請使用終端機顯示的完整位址；同一資料夾同時只啟動一個服務。它沒有登入、多人同步、遠端連線、附件上傳、討論串、通知、排程或自動派工。答案以檔案儲存，散會後不提供修改或重開功能；下一場請選另一個資料夾。

頁面以系統字型顯示；裝置有 Noto Sans TC 時優先使用，頁面不連第三方字型或服務。

## 檔案

```text
serve.py               本機 HTTP 服務、驗證、儲存
web/                   會議頁、互動、樣式
examples/meeting.json  虛構題目
SKILL.md               泛用主持流程
README.md              安裝與最小範例
LICENSE                MIT
tests/                 隔離 HTTP 整合測試
```

## 演進路線

本 repo 維持程式碼與 Runtime 資料物理分離（`--data-dir` 獨立於程式目錄）：

1. **階段 1（MVP）**：零外部依賴、`127.0.0.1` 綁定、Host／Origin 防護、散會 409 凍結與自動化測試 CI。
2. **階段 2（選配只讀擴充）**：預計以 `--media-dir`（唯讀靜態目錄，嚴格路徑邊界檢查）與 `--tasks-file`（選配進度表）支援本機附件檢視，核心仍保持無狀態與零外部套件。
3. **階段 3（獨立替換）**：可作為單一本機會議引擎接入外部排程或代理系統，不耦合資料庫與派工邏輯。

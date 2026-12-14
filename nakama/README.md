# Nakama

Nakama is a text protocol for dividing AI assistant work between a manager and crew, with a Claude Code skill and an offline JSON work-order checker. The checker validates fields and lists statuses; a person or separately assigned reviewer evaluates the work itself. Requires Python 3.10+ and Git; the minimal example needs no extra packages or Claude Code.

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit/nakama
python3 nakama.py examples/work-orders.json
```

Nakama 是一套讓 AI 助理以「管理者／船員」分工的文字協定，搭配離線工作單檢查工具。管理者定義完成條件與交還對象；船員執行、回報產出，再交回驗收。

這個 MVP 包含 Claude Code skill、JSON 工作單範例與 Python 檢查工具。檢查工具只驗證欄位與列出狀態；工作成果仍由人或另外安排的驗收者判斷。

## 安裝

需要 Python 3.10 以上與 Git，不需要額外 Python 套件。

```sh
git clone https://github.com/misterkidult/agent-kit.git
cd agent-kit/nakama
python3 nakama.py --help
```

## 跑最小範例

在 `nakama/` 資料夾執行：

```sh
python3 nakama.py examples/work-orders.json
```

預期輸出：

```text
Nakama：1 張工作單，格式驗證通過。
待做：1
- 整理範例文件｜執行者：crew｜交還：manager
```

範例只使用虛構角色，不會啟動 agent、存取網路或改寫工作單。成功時結束碼為 0；檔案讀取、JSON 格式或欄位驗證失敗時，錯誤寫到 stderr，結束碼為 1。

## 在 Claude Code 載入 skill

已安裝 Claude Code 時，在 `nakama/` 資料夾啟動：

```sh
claude --plugin-dir .
```

接著輸入 `/nakama:nakama`，或要求「用 Nakama 分工」。也可直接閱讀 [分工流程](skills/nakama/SKILL.md)，把工作單欄位帶入既有工具。離線範例不需要 Claude Code；使用 Claude Code 的費用依自己的方案計算。

## 工作單格式

JSON 檔的最外層是非空陣列；每個元素代表一張工作單。必填的非空文字欄位為 `title`、`owner`、`done_when`、`status`、`next_step`、`return_to`。

- `status`：待指派、待做、在做、待驗收、等人、完成。
- `result`：產出位置或證據；待驗收與完成時必填，其餘狀態可留空或省略。
- `door`：需要人決定時填對外、不可逆、花錢、缺資訊；也可留空或省略。
- `seat`：選填，支援 `manager`、`crew` 或留空（照預設）。

`owner` 在待指派時填目前負責派件的人；這樣每張單都有能接下一步的人。額外欄位可保留給自己的工具使用。skill 的 YAML 範本與 JSON 範例表達同一組欄位，檢查工具目前只讀 JSON。

## 開發驗證

```sh
python3 -m unittest discover -s tests -v
```

## MVP 限制

- 不負責啟動或分派 agent、排程、通知、持久化狀態或跨機同步。
- 只檢查欄位，不驗證產出是否存在、內容是否正確，也不判定權限是否充足。
- 不會自動做獨立驗收；由使用者在自己的工作環境安排。
- Claude Code skill 需由支援外掛的環境載入；本機 CLI 與 skill 可分開使用。

## 授權

[MIT](LICENSE)。

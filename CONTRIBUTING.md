# 貢獻指南

這個 repo 的目標是用可重現的方式驗證 NOOA `CodeActStrategy` 的迴圈行為。貢獻有四種，依需要程度排序。

## 1. 回報本機模型的執行結果（最需要）

1. 照 [README](README.md) 安裝，確認 NOOA 是 `requirements.txt` 固定的 commit。
2. 用你的模型執行：
   ```bash
   python verify_codeact.py --model <LiteLLM 模型字串> --api-base <端點> \
       --task all --repeat 5 --wall-clock 600 --json run.jsonl | tee run.log
   python summarize_results.py run.jsonl
   ```
   用 llama.cpp 的話可以改用 `run_llamacpp.sh`，它會啟動伺服器並跑完整批，範例見 [results/models/README.md](results/models/README.md)。
3. 開一個 issue，選「本機模型結果回報」範本，填入：
   - 模型名稱、量化方式（例如 Q4_K_M）、參數量；
   - 推論後端與版本（Ollama、LM Studio、llama.cpp、vLLM）；
   - 硬體（GPU 型號與 VRAM，或 CPU）；
   - `summarize_results.py` 的輸出，以及 `run.log` 的完整內容（太長就附檔）。

請貼完整輸出，不要只貼 summary。我們要看的是模型走了哪些分支。

貼之前請檢查 log 裡沒有 API 金鑰、內部主機名稱或私人路徑。

## 2. 新增腳本化情境

腳本化情境用來穩定地觸發迴圈的某個分支，不依賴真實模型。

1. 在 `fake_llm_server.py` 新增一個函式，簽名是 `(n: int) -> tuple[dict, str]`：`n` 是第幾次請求（從 0 開始），回傳 assistant 訊息和 `finish_reason`。
2. 把它登記到 `SCENARIOS`，鍵是 `fake-<名稱>`。
3. 在 `verify_codeact.py` 的 `SCENARIO_CONFIGS` 加上對應的 `CodeActConfig`（`--scenario` 的選項會自動包含它）。需要 HTTP 錯誤時，情境函式回傳狀態碼整數即可。
4. 執行並把輸出存到 `results/baseline/<名稱>.log`。情境是為 `summarize` 任務寫的（只有 `solve` 可以搭配 `--task`）。情境可能讓行程卡住時，加上 `--watchdog 10`。
5. 在 PR 說明寫清楚：這個情境要驗證哪個分支、對應 NOOA 原始碼的哪個位置（`檔案:行號`）、預期與實際結果。

尚未涵蓋的分支列在 [docs/verification-plan.md](docs/verification-plan.md) 的涵蓋表。

## 3. 新增任務

目前有五個任務。agent 的方法和回傳型別在 `shop.py`，呼叫參數和正確答案在 `verify_codeact.py` 的 `TASKS`。新增任務時：

- 在 `fake_llm_server.py` 的 `_SOLUTIONS` 加上一個正確解法，用 `--scenario solve --task <名稱>` 確認它會被判定為正確。
- 正確答案不要放進 `shop.py`：模型產生的程式碼看得到那個模組的所有名稱。

- 回傳型別要是 Pydantic model，而且有唯一的正確答案，這樣才能自動判斷對錯。
- 任務用到的型別要定義在模組層級，否則模型產生的程式碼看不到。
- docstring 只寫指令，不要用 `{參數}` 插入參數值（NOOA 會自動把參數呈現給模型）。

## 4. 修正文件

文件裡的每個行為描述都應該能對應到原始碼位置或一份執行紀錄。如果發現描述和實際行為不符，請開 issue 並附上重現方式。

## 開發慣例

- **分支**：從 `main` 開分支，名稱用 `<類型>/<簡述>`，例如 `scenario/api-error`、`docs/fix-install`。
- **Commit 與 PR 標題**：用 [Conventional Commits](https://www.conventionalcommits.org/)，例如 `feat(scenario): add api-error scenario`。
- **PR**：一個 PR 做一件事。說明裡寫你實際執行了什麼、結果是什麼。沒有執行過的東西請明說。
- **程式風格**：只用標準函式庫加上 NOOA，不要增加相依套件。`fake_llm_server.py` 必須維持只用標準函式庫。
- **結果紀錄**：`results/` 裡的 log 必須是實際執行的輸出，不要手動編輯。

## 區分「已驗證」和「推論」

這個 repo 的價值在於結論可信。寫文件或回報結果時請區分：

- **已驗證**：有執行紀錄可以對照。
- **讀碼推論**：從原始碼讀出來，但還沒有執行過。請標明原始碼位置。
- **未知**：還沒看、也還沒跑。

## 升級 NOOA 版本

腳本 patch 了 NOOA 的內部類別。升級 `requirements.txt` 的 commit 時，請重跑所有基準情境，並比對 `results/baseline/` 的輸出。行為有變就在 PR 裡列出差異。

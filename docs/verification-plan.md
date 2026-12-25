# 驗證計劃

## 1. 目的

確認 NOOA `CodeActStrategy` 的執行迴圈是否符合讀碼分析的結論，並了解真實本機模型在這個 harness 下的表現，作為是否採用 NOOA 的依據。

驗證對象：NOOA commit `158b835`，`src/nooa/strategies/codeact.py`。

## 2. 要回答的問題

| 編號 | 問題 | 決定什麼 |
|---|---|---|
| Q1 | 迴圈的每個分支，行為是否和讀碼分析一致？ | 分析能不能當作設定依據 |
| Q2 | 哪些設定能保證迴圈一定會停？ | 上線時的必要設定 |
| Q3 | 本機模型能不能完成任務？需要幾個回合？ | 哪些模型可用 |
| Q4 | 本機模型最常觸發哪些修復分支？ | harness 的補救機制有沒有實際作用 |
| Q5 | 在同一行程內執行模型產生的程式碼，需要什麼隔離？ | 部署方式 |

## 3. 範圍

**在範圍內**
- `CodeActStrategy` 的主迴圈、工具呼叫處理、cell 執行、`return_result` 驗證、純文字處理、loop guard。
- 透過 Ollama 或 OpenAI 相容端點連接的本機模型。

**不在範圍內**
- `PredictStrategy`、`ReflexionStrategy` 等其他 strategy。
- 多 agent 協作、`nooa-atom`、長期記憶。
- 重現論文的 SWE-bench Verified 或 Terminal-Bench 2.0 數字。
- 雲端商用模型的比較。

## 4. 方法

分兩層，先確定迴圈本身的行為，再看模型。

### 第一層：腳本化情境（確定性）

用 `fake_llm_server.py` 送出固定的回覆，觸發指定的分支，檢查事件和計數器。同樣的輸入一定得到同樣的結果，所以可以當作回歸測試。

### 第二層：真實本機模型（統計性）

用真實模型重複執行同一組任務，記錄完成率、回合數、觸發了哪些分支。模型輸出不固定，所以每個「模型 × 任務」至少跑 5 次，報告比例，不報告單次結果。

## 5. 分支涵蓋表

狀態說明：**已驗證** 表示有執行紀錄；**讀碼推論** 表示只從原始碼讀出，尚未執行。

| # | 分支 | 預期行為 | 原始碼位置 | 狀態 |
|---|---|---|---|---|
| B1 | cell 丟出例外 | 當成輸出回饋，不計入 `error_count` | `codeact.py:2209` | 已驗證（`branches`、`nonstop`） |
| B2 | 工具呼叫被截斷（`finish_reason=length`） | 不執行，`error_count+1`，提示重寫 | `codeact.py:1289` | 已驗證（`branches`） |
| B3 | 純文字回覆 | `text_only+1`，要求用工具 | `codeact.py:1374` | 已驗證（`branches`） |
| B4 | 未知工具 | `error_count+1`，列出可用工具 | `codeact.py:2051` | 已驗證（`branches`） |
| B5 | 成功執行 cell 後錯誤歸零 | `error_count=0` | `codeact.py:2209` | 已驗證（`branches`） |
| B6 | `return_result` 驗證失敗 | 獨立預算 `result_errors+1` | `codeact.py:2524` | 已驗證（`branches`） |
| B7 | `return_result` 傳變數名稱字串 | 從 session 解析出變數 | `codeact.py:2524` | 已驗證（`branches`） |
| B8 | 相同的失敗 cell 重複 | 擋下，再重複就停止 | `loop_guard.py` | 已驗證（`loopguard`） |
| B9 | 達到 `max_iterations` | 丟 `IterationLimitExceeded` | `codeact.py:552` | 已驗證（`nonstop`） |
| B10 | 連續 3 次純文字 | 丟 `TextOnlyLimitExceeded` | `codeact.py:1458` | 已驗證（`textonly`） |
| B11 | 連續 harness 錯誤達 `max_retries` | 丟 `RetryLimitExceeded` | `codeact.py:595` | 已驗證（`retrylimit`） |
| B12 | `return_result` 驗證失敗超過預算 | 丟 `ResultValidationLimitExceeded` | `codeact.py:2524` | 已驗證（`badresult`） |
| B13 | 連續截斷 3 次 | 丟 `OutputTokensExhausted` | `codeact.py:1289` | 已驗證（`truncated`） |
| B14 | LLM API 連續錯誤 | 獨立計數，達上限丟 `GenerationError` | `codeact.py:1256` | 已驗證（`apierror`） |
| B15 | 一次回覆多個工具呼叫，前面失敗 | 後面的補上 `Not executed` 結果 | `codeact.py:1660` | 讀碼推論 |
| B16 | cell 內呼叫 `return_result()` | 立刻停止執行並完成 | `codeact.py:485` | 讀碼推論 |
| B17 | cell 內寫明確的 `return` | 型別符合就自動完成 | `codeact.py:2209` | 讀碼推論 |
| B18 | 相同的成功 cell 重複 | 先警告，再重複就停止 | `loop_guard.py` | 讀碼推論 |
| B19 | cell 執行逾時（`cell_timeout`） | 中斷並回報 | `codeact.py:3519` | 讀碼推論 |
| B20 | 程式碼包在 markdown 圍欄裡 | 自動去掉圍欄後執行 | `codeact.py:2209` | 讀碼推論 |
| B21 | AST 檢查不通過 | 當成 cell 錯誤回饋，不丟例外 | `codeact.py:3519` | 讀碼推論 |
| B22 | 空回應 | `error_count+1`，提醒用工具 | `codeact.py:1468` | 讀碼推論 |
| B23 | 預設設定下沒有終止條件 | 失敗 cell 不會耗盡任何預算 | `strategy_config.py:65` | 部分驗證（`nonstop` 證實 `error_count` 不增加；「不會停」本身無法用有限次執行證明） |

### 驗證過程中的觀察

以下都來自 `results/baseline/` 的執行紀錄，設定是預設值（`max_retries=3`、`max_consecutive_text_only=3`）。

| 分支 | 觀察 |
|---|---|
| B10 | 第 3 次純文字就結束。純文字不會增加 `error_count`，只增加 `text_only` |
| B11 | 第 3 個 harness 錯誤後迴圈條件不成立而結束。最後會多送一個 `AfterTurn`，它的 `exception_type` 是 `GenerationError`，實際丟出的是子類別 `RetryLimitExceeded` |
| B12 | 第 3 個無效的結果丟出例外（允許 2 次重試）。`error_count` 全程是 0，證實這是獨立的預算 |
| B13 | 第 3 次截斷結束。這時兩個上限同時到達：`length_recoveries` 已經是 2，`error_count` 也到 3/3。用預設值無法分辨是哪一個先生效 |
| B14 | 連續 3 次 HTTP 500 後結束。`iteration` 全程是 0，API 錯誤不算回合，只受 `api_errors` 限制。錯誤訊息寫「after 3 retries」，實際是 3 次嘗試 |
| B12、B8 | `ResultValidationLimitExceeded` 和 `LoopDetectedError` 結束時，最後一個 `AfterTurn` 的 `is_final` 是 `False`。依賴 `is_final` 判斷生成是否結束的監聽程式會漏掉這兩種情況 |

B14 的情境關掉了端點層的重試（`RetryConfig(max_retries=0)`），讓每次失敗都直接到達迴圈。NOOA 預設的 `RetryConfig` 會在每個回合內先重試 3 次並退避，這部分是讀碼得知，沒有執行。

## 6. 真實模型的量測項目

每次執行記錄：

| 項目 | 來源 |
|---|---|
| 是否完成、答案是否正確 | `summary` 的 outcome |
| LLM 回合數 | `BeforeTurn` 事件數 |
| 執行的 cell 數 | `PythonOutput` 事件數 |
| 觸發的分支 | 事件類型與計數器變化 |
| 結束原因 | 回傳，或例外的類型 |
| 耗時 | 腳本的時間戳 |

每個模型另外記錄：模型名稱、量化方式、後端與版本、硬體。

## 7. 通過條件

| 問題 | 通過條件 |
|---|---|
| Q1 | 涵蓋表 B1 到 B22 全部有執行紀錄，且和預期一致。不一致的項目要有說明和對應的 issue |
| Q2 | 提出一組建議設定，並用腳本化情境證明：在該設定下，每一種「永不回傳」的模型行為都會在有限回合內結束 |
| Q3 | 至少 3 個不同的本機模型、每個任務至少 5 次，有完成率和回合數 |
| Q4 | 有各修復分支的觸發次數統計 |
| Q5 | 有書面的隔離建議，並在容器內實際跑過一次 |

## 8. 風險與限制

- **腳本 patch 了 NOOA 內部類別**。NOOA 升級後可能失效，所以版本固定在一個 commit。
- **假伺服器的回覆格式是我們自己寫的**，不保證和每個真實後端完全相同。第二層驗證用來補這一點。
- **本機模型的輸出不固定**，單次結果不能當結論。
- **論文沒有讀到**。分析只根據原始碼和 repo 內的文件，論文（arXiv 2607.20709）的內容未納入。
- **執行模型產生的程式碼有風險**。真實模型的執行一律在容器或 VM 內進行。

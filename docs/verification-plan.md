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
| B15 | 一次回覆多個工具呼叫 | 遇到失敗或完成就停，後面的補上 `Not executed` 結果 | `codeact.py:1660` | 已驗證（`multicall`） |
| B16 | cell 內呼叫 `return_result()` | 立刻停止執行並完成 | `codeact.py:485` | 已驗證（`inlinereturn`） |
| B17 | cell 內寫明確的 `return` | 型別符合就自動完成；裸運算式不會完成 | `codeact.py:2209` | 已驗證（`explicitreturn`） |
| B18 | 相同的成功 cell 重複 | 先警告，再重複就停止 | `loop_guard.py` | 已驗證（`repeatok`） |
| B19 | cell 在 `await` 處等待超過 `cell_timeout` | 中斷並回報 `TimeoutError` | `codeact.py:3519` | 已驗證（`celltimeout`） |
| B20 | 程式碼包在 markdown 圍欄裡 | 自動去掉圍欄後執行 | `codeact.py:2209` | 已驗證（`fenced`） |
| B21 | AST 檢查不通過 | 當成 cell 錯誤回饋，不丟例外，不計入 `error_count` | `codeact.py:3519` | 已驗證（`astcheck`） |
| B22 | 空回應 | 依 `finish_reason` 走不同分支（見下方觀察） | `codeact.py:1374`、`codeact.py:1468` | 已驗證（`empty`），和原本的預期不同 |
| B23 | 預設設定下沒有終止條件 | 失敗 cell 不會耗盡任何預算 | `strategy_config.py:65` | 部分驗證（`nonstop` 證實 `error_count` 不增加；「不會停」本身無法用有限次執行證明） |
| B24 | 不讓出控制權的 cell 超過 `cell_timeout` | 驗證前未預期 | `cell_deadline.py` | 已驗證（`celltimeout`）：**不會被中斷** |
| B25 | `while True` 且沒有出口的 cell | 驗證前預期會被 AST 檢查（E303）擋下 | `code_validator.py:1495` | 已驗證（`infiniteloop`）：**沒有被擋下，行程卡死** |
| B26 | 模型伺服器長時間不回應 | 預期 `read_timeout` 會切斷 | `http_config.py` | 已驗證（`slowserver`）：**`read_timeout` 沒有切斷，`request_timeout` 有** |
| B27 | 阻塞呼叫（`time.sleep`）的檢查 | 預期一律擋下 | `code_validator.py:1320` | 已驗證（`astcheck`）：**和 `import` 寫在同一個 cell 時沒有被擋下** |
| B28 | cell 呼叫正在生成的方法自己（`self.summarize()`） | 執行前擋下（E004），當成 cell 錯誤回饋 | `code_validator.py:407`、`actor.py:1658` | 已驗證（`nested`） |
| B29 | cell 呼叫 agent 的另一個生成方法（`self.lookup()`） | 驗證前未列入：在 cell 裡開始第二個 CodeAct session（巢狀呼叫），它的回傳值成為 cell 裡的值 | `codeact.py:1096` | 已驗證（`nested`） |
| B30 | 巢狀呼叫一直不回傳 | 外層 cell 的 `cell_timeout` 到時，巢狀呼叫一起被取消 | `codeact.py:3519` | 已驗證（`nestedslow`） |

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

### 第二、三批與之後的觀察（B15 到 B30）

| 分支 | 觀察 |
|---|---|
| B15 | 第一個 cell 失敗後，後兩個得到 `Not executed: an earlier call in this response (execute_python call 1) failed`。另一種情況：`return_result` 成功後，它後面的 cell 得到 `Not executed: an earlier call in this response already finished the turn` |
| B16 | `return_result()` 之前的 `print` 有輸出，之後的沒有。一個回合就完成 |
| B17 | 裸運算式 `Report(...)` 只顯示成 cell 的值，不會完成。`return 'sixty'`（型別不符）也不會完成，而且**模型不會收到任何錯誤訊息**，cell 狀態是 `COMPLETE` |
| B18 | 設定 `repeat_threshold=3`：第 3 次執行後收到警告，第 4 次**照樣執行**，執行完才丟 `LoopDetectedError`。和失敗重複（B8）不同，成功重複的 cell 不會被擋下 |
| B19 | `await asyncio.sleep(30)` 在 1.0 秒時被中斷，回報 `TimeoutError`。逾時是 cell 的輸出，不計入 `error_count` |
| B20 | 圍欄被去掉，程式碼正常執行 |
| B21 | 被擋下的有：重新綁定 `return_result`、`eval()`、`import subprocess`、存取 `__subclasses__`、`raise SystemExit`，以及 `time` 已經在 session 裡時的 `time.sleep()`。八個 cell 之後 `error_count` 仍是 0 |
| B27 | `import time` 和 `time.sleep(1)` 寫在同一個 cell 時沒有被擋下，睡了 1 秒；下一個 cell 的 `time.sleep(1)` 才被擋下。檢查是拿名稱去 session 裡找模組，而檢查發生在 `import` 執行之前。先前的紀錄顯示同一個 cell 會被擋下，是因為當時 agent 所在的模組本來就匯入了 `time` |
| B21 | **定義 class 沒有被擋下**（`class Helper: pass` 正常執行）。原始碼註解寫 REPL 規則包含「no classes」，但實際沒有這項檢查 |
| B22 | 空回應且 `finish_reason=stop`：走純文字分支，`text_only+1`，`error_count` 不變。空回應且 `finish_reason=tool_calls`（但沒有工具呼叫）：才走空回應分支，`error_count+1`，而且 `iteration` 不增加 |
| B28 | `report = await self.summarize(items)` 得到 `RestrictedCodeError: calling self.summarize() is forbidden - this would cause infinite recursion`，沒有執行。只有「正在生成的那個方法」被禁止，其他生成方法不受限 |
| B29 | `await self.lookup('pear')` 在 cell 裡開始一個新的 session（有自己的 prefill cell 和回合），一個回合後回傳 `Price`，外層 cell 拿到這個值繼續執行。巢狀呼叫用自己的回合計數，不佔用外層的 `max_iterations`（外層結束時 `iteration=3`，整次執行共 4 個回合） |
| B30 | 設定 `cell_timeout=1.0`，巢狀呼叫裡的 cell 等待 30 秒。1.0 秒時外層 cell 回報 `TimeoutError`，巢狀 session 的 cell 狀態是 `CANCELLED`，外層下一回合正常繼續 |

### 兩個會讓行程卡住的情況（B24、B25）

這兩項是驗證過程中才發現的，都和問題 Q2（迴圈能不能保證終止）直接相關。

B28 到 B30 是跑真實模型時才發現的：qwen2.5 3B 在 `summarize` 任務裡，會用 `await self.lookup(item)` 去問另一個生成方法，而不是直接呼叫 `self.price()`（25 次執行裡有 2 次，共 8 次呼叫；qwen2.5 7B 在 `order` 任務也出現 1 次，同樣是 8 次呼叫）。每一次都是一個新的 LLM session，數字見 [results/models/](../results/models/README.md)。除了巢狀 session 自己的回合上限，外層 cell 的 `cell_timeout` 是它唯一的時間限制；`cell_timeout` 沒有設定時（預設值），外層會一直等到巢狀呼叫自己結束。

**B24：`cell_timeout` 只能中斷會 `await` 的程式碼。** `celltimeout` 情境設定 `cell_timeout=1.0`，第二個 cell 是一個不含 `await` 的 4 秒忙碌迴圈。它跑滿 4 秒，狀態是 `COMPLETE`，沒有逾時錯誤。原因是 cell 在事件迴圈所在的執行緒內執行，逾時用 `asyncio.timeout` 實作，只有在 `await` 處才能取消。

**B25：`while True: pass` 會讓整個行程永久卡住。** `infiniteloop` 情境設定了 `cell_timeout=1.0`，cell 內容是 `while True:` 加 `pass`。AST 檢查沒有擋下它，`cell_timeout` 也沒有作用，行程一直卡到驗證腳本的 watchdog 在 10 秒後強制結束它。

NOOA 裡有偵測這種迴圈的檢查（`REPLPolicyValidator`，錯誤碼 E303），但 `UnifiedCodeValidator` 預設 `include_repl_policy=False`，而且在這個 commit 的 `src/` 裡沒有任何地方把它設成 `True`。CodeAct 另外用的 `GeneratedCodeValidator` 只檢查「async 方法忘了 await」。這一段是讀碼得知；「沒有被擋下、行程卡死」是執行結果。

這代表迴圈層的任何設定（`max_iterations`、`loop_guard`、`cell_timeout`）都擋不住這種 cell。要保證終止，必須在行程外面加上限制，例如用子行程加上牆鐘時間上限。這是 [#5](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/5) 要處理的。

B14 的情境關掉了端點層的重試（`RetryConfig(max_retries=0)`），讓每次失敗都直接到達迴圈。NOOA 預設的 `RetryConfig` 會在每個回合內先重試 3 次並退避，這部分是讀碼得知，沒有執行。

Q2 的完整答案（建議設定、每種行為的結束紀錄、B26 的細節）在 [termination.md](termination.md)。

## 6. 真實模型的量測項目

每次執行記錄：

| 項目 | 來源 |
|---|---|
| 是否完成、答案是否正確 | `completed`、`correct` |
| LLM 回合數 | `llm_turns`（`BeforeTurn` 事件數，包含巢狀呼叫的回合） |
| 巢狀呼叫 | `nested_calls`、`nested_turns`（cell 呼叫另一個生成方法的次數，以及這些呼叫用掉的回合數） |
| 執行的 cell 數 | `model_cells`（第一個回合開始後的 `PythonOutput` 事件數） |
| 觸發的分支 | `branches`（從事件內容分類）和 `harness`（NOOA 自己的計數器） |
| 結束原因 | `ended_by`：`return`，或例外的類型 |
| 耗時 | `seconds` |

「來源」欄是 `--json` 紀錄的欄位名稱。任務有五個（`lookup`、`summarize`、`inventory`、`order`、`tolerant`），各有唯一的正確答案，內容見 README。

紀錄功能本身用腳本化情境檢查過：13 個情境的 JSON 紀錄和各自的 log 逐項比對（回合數、cell 數、計數器、結束方式、純文字次數、cell 錯誤數），全部一致。這只證明紀錄和 log 一致；`branches` 的分類規則是比對事件文字，遇到沒見過的訊息會漏算。

每個模型另外記錄：模型名稱、量化方式、後端與版本、硬體。

## 7. 通過條件

| 問題 | 通過條件 |
|---|---|
| Q1 | 涵蓋表 B1 到 B30 全部有執行紀錄，且和預期一致。不一致的項目要有說明和對應的 issue |
| Q2 | 提出一組建議設定，並用腳本化情境證明：在該設定下，每一種「永不回傳」的模型行為都會在有限回合內結束 |
| Q3 | 至少 3 個不同的本機模型、每個任務至少 5 次，有完成率和回合數 |
| Q4 | 有各修復分支的觸發次數統計 |
| Q5 | 有書面的隔離建議，並在容器內實際跑過一次 |

## 8. 風險與限制

- **會卡死行程的 cell**。`infiniteloop` 情境一定要搭配 `--watchdog` 執行（預設 300 秒，建議設 10）。用真實模型執行時 watchdog 也是開著的。
- **腳本 patch 了 NOOA 內部類別**。NOOA 升級後可能失效，所以版本固定在一個 commit。
- **腳本的輸出不能讓模型看到**。NOOA 在 cell 執行期間會把 `sys.stdout` 的內容收集起來回饋給模型。巢狀呼叫的事件發生在 cell 裡，早期版本的腳本用 `print` 輸出，結果這些事件紀錄混進了模型看到的 cell 輸出。現在改成直接寫到行程原本的 stdout。受影響的那一批真實模型紀錄已經捨棄重跑。
- **假伺服器的回覆格式是我們自己寫的**，不保證和每個真實後端完全相同。第二層驗證用來補這一點。
- **本機模型的輸出不固定**，單次結果不能當結論。
- **論文沒有讀到**。分析只根據原始碼和 repo 內的文件，論文（arXiv 2607.20709）的內容未納入。
- **執行模型產生的程式碼有風險**。真實模型的執行一律在容器或 VM 內進行。

# 保證 CodeAct 迴圈終止的設定

這份文件回答驗證計劃的 Q2：**哪些設定能保證一次 CodeAct 生成一定會結束？**

對象是 NOOA commit `158b835`。所有結論都來自腳本化假伺服器的執行紀錄（[results/termination/](../results/termination/)）。真實模型的執行結果另外放在 [results/models/](../results/models/README.md)。

## 結論

需要三層限制，缺一不可。

| 層 | 設定 | 限制的是什麼 | 擋不住什麼 |
|---|---|---|---|
| 1. 回合數 | `CodeActConfig(max_iterations=N)` | 模型可以回覆幾次 | 單一回合花多久 |
| 2. 每回合的等待時間 | `CodeActConfig(cell_timeout=T)`，加上 LLM 用戶端的 `request_timeout`（預設 600 秒） | cell 在 `await` 處等多久、一次模型請求等多久 | 不讓出控制權的 cell |
| 3. 行程的牆鐘時間 | 在子行程執行，逾時就殺掉（[guard.py](../guard.py)） | 其餘所有情況 | 子行程自己啟動的其他行程 |

`loop_guard` 不在這三層裡。它能讓完全重複的行為提早結束，節省回合，但不提供保證：模型只要每次改一點程式碼就能繞過。

NOOA 的預設值只有第 2 層的一半（`request_timeout=600`）。`max_iterations`、`cell_timeout`、`loop_guard` 預設都是關閉的。

### 建議的設定

```python
from nooa import CodeActStrategy, strategy
from nooa.config import CodeActConfig
from nooa.config.strategy_config import LoopGuardConfig

SAFE = CodeActConfig(
    max_iterations=30,             # 依任務調整；BenchAgent 用 30
    cell_timeout=120.0,            # 依任務調整
    loop_guard=LoopGuardConfig(),  # 預設值：15 次呼叫內重複 7 次
)

class MyAgent(Agent):
    @strategy(CodeActStrategy(config=SAFE))
    async def solve(self, task: str) -> Result:
        """..."""
        ...
```

數值要依任務決定，這份驗證只證明「有設定就會停」，沒有證明哪個數值最好。

最外層再包一個行程層的限制：

```python
from guard import WallClockExceeded, run_with_wall_clock

def job(task: str) -> dict:            # 必須是模組層級的函式
    return asyncio.run(run_agent(task))

try:
    result = run_with_wall_clock(job, task, limit=1800)
except WallClockExceeded:
    ...                                 # 子行程已經被殺掉
```

## 證據

每個情境都讓假伺服器重複同一種「永不回傳」的行為，設定是 `max_iterations=12`、`cell_timeout=2.0`、`loop_guard=LoopGuardConfig()`（`verify_codeact.py --profile recommended`）。數值刻意取小，讓執行時間短。

| 模型的行為 | 情境 | 結束方式 | 回合數 | 耗時 | 起作用的限制 |
|---|---|---|---|---|---|
| 每次都是不同的失敗 cell | `nonstop` | `IterationLimitExceeded` | 12 | 0.8 秒 | `max_iterations` |
| 每次都是不同的成功 cell，不回傳 | `busywork` | `IterationLimitExceeded` | 12 | 0.6 秒 | `max_iterations` |
| harness 錯誤和成功 cell 交替 | `alternating` | `IterationLimitExceeded` | 12 | 0.6 秒 | `max_iterations` |
| 每次都是不同的、會等 30 秒的 cell | `slowcell` | `IterationLimitExceeded` | 12 | 24.7 秒 | `cell_timeout`（每個 cell 2 秒）加 `max_iterations` |
| 相同的失敗 cell | `loopguard` | `LoopDetectedError` | 8 | 0.5 秒 | `loop_guard` |
| 相同的成功 cell | `repeatok` | `LoopDetectedError` | 8 | 0.5 秒 | `loop_guard` |
| 只回純文字 | `textonly` | `TextOnlyLimitExceeded` | 3 | 0.4 秒 | `max_consecutive_text_only`（預設 3） |
| 呼叫不存在的工具 | `retrylimit` | `RetryLimitExceeded` | 3 | 0.4 秒 | `max_retries`（預設 3） |
| 空的工具呼叫回覆 | `emptyforever` | `RetryLimitExceeded` | 3 | 0.4 秒 | `max_retries` |
| `return_result` 永遠型別錯誤 | `badresult` | `ResultValidationLimitExceeded` | 3 | 0.4 秒 | `max_result_retries`（預設 2 次重試） |
| 輸出永遠被截斷 | `truncated` | `OutputTokensExhausted` | 3 | 0.4 秒 | 截斷修復上限與 `max_retries` |
| 伺服器回 HTTP 500 | `apierror` | `GenerationError` | 3 | 0.4 秒 | API 錯誤的連續計數 |
| 伺服器 15 秒才回應 | `slowserver` | `GenerationError` | 3 | 9.3 秒 | `request_timeout=3`（為了縮短測試而調低） |
| `while True: pass` | `infiniteloop` | 行程被殺掉 | 1 | 15.0 秒 | 行程層的牆鐘限制（`--wall-clock 15`） |

「耗時」是 log 裡最後一個事件的時間戳，不含行程啟動時間。

另外一種會拖住回合的情況是**巢狀呼叫**：cell 用 `await self.<另一個生成方法>()` 開始第二個 CodeAct session（qwen2.5 3B 和 7B 各 25 次執行裡，分別有 2 次和 1 次出現，各 8 次呼叫）。`nestedslow` 情境讓巢狀呼叫裡的 cell 等待 30 秒，外層設定 `cell_timeout=1.0`：1.0 秒時外層 cell 回報 `TimeoutError`，巢狀呼叫一起被取消，外層下一回合正常繼續（[nestedslow.log](../results/baseline/nestedslow.log)）。所以 `cell_timeout` 也限制了巢狀呼叫的時間；沒有設定 `cell_timeout` 時，外層只能等巢狀呼叫自己結束。

### 為什麼 `max_iterations` 能限制回合數

`alternating` 情境說明了為什麼其他預算不夠：harness 錯誤會讓 `error_count` 加一，但只要中間成功執行一個 cell 就歸零，所以錯誤和成功 cell 交替出現時，`max_retries` 永遠用不完。同樣地，工具呼叫會讓純文字計數歸零。

只有 `iteration` 不會歸零。每一種模型回覆都會落在下面其中一類：

| 回覆的種類 | 計數方式 |
|---|---|
| 工具呼叫、純文字、被截斷 | `iteration` 加一 |
| 空的工具呼叫回覆 | `error_count` 加一；要執行 cell 才會歸零，而執行 cell 會讓 `iteration` 加一 |
| API 例外 | `api_errors` 加一；要模型有回應才會歸零 |

所以在兩次 `iteration` 增加之間，最多只能有 `max_retries - 1` 個空回覆和 `max_retries - 1` 次連續的 API 錯誤。設了 `max_iterations`，回合總數就有上限。這段推論是讀碼加上上表的執行結果，不是形式化的證明。

## 驗證中發現的問題

### 1. `cell_timeout` 中斷不了不讓出控制權的 cell

`cell_timeout` 用 `asyncio.timeout` 實作，只能在 `await` 處取消。不含 `await` 的 4 秒忙碌迴圈在 `cell_timeout=1.0` 下跑滿 4 秒（[celltimeout.log](../results/baseline/celltimeout.log)）。

### 2. `while True: pass` 不會被擋下

NOOA 有偵測它的檢查（`REPLPolicyValidator`，錯誤碼 E303），但 `UnifiedCodeValidator` 預設 `include_repl_policy=False`，這個 commit 的非測試程式碼沒有任何地方啟用它（讀碼得知）。實際執行時行程卡死（[infiniteloop.log](../results/baseline/infiniteloop.log)）。

即使這項檢查有啟用，也只能擋下字面上的 `while True`。`while x < 10**12` 或大範圍的 `for` 迴圈一樣不會被擋下，所以行程層的限制仍然必要。

### 3. `read_timeout` 沒有切斷安靜等待的連線

`HttpConfig(read_timeout=3)` 有套用到用戶端（httpx 的 `Timeout(read=3.0)`），但伺服器 15 秒不送任何位元組時，請求仍然等到 15 秒後正常回傳（[slowserver-readtimeout.log](../results/termination/slowserver-readtimeout.log)）。`request_timeout=3` 則在 3 秒時生效（[slowserver.log](../results/termination/slowserver.log)）。

這只在 `openai/` 路由、非同步呼叫上測過，其他路由（例如 `ollama_chat/`）沒有測。原因沒有查。實務上的意思是：**不要依賴 `read_timeout`，用 `request_timeout`**。預設的 `request_timeout=600` 仍然有效。

## 沒有驗證的部分

- **模型在 cell 裡自己定義的生成函式**。CodeAct 的說明會教模型在 cell 裡用 `@strategy(CodeActStrategy())` 定義子任務，這些巢狀迴圈用的是預設設定，也就是沒有 `max_iterations`。呼叫 agent 既有的生成方法已經測過（`nestedslow`，外層的 `cell_timeout` 能切斷），但 cell 裡新定義的生成函式沒有測，推測相同。
- **cell 啟動的執行緒或子行程**。殺掉子行程不會連帶殺掉它啟動的其他行程。如果 agent 有 shell 工具，需要用行程群組或容器來清理。
- **端點層的重試**。所有情境都關掉了 `RetryConfig` 的重試。預設值是每次請求先重試 3 次並退避，會讓 API 錯誤情境的耗時變長，但不影響是否終止（讀碼得知）。
- **真實模型只跑過小模型**。四個 1B 到 7B 的模型共 100 次執行，設定是 `max_iterations=20`、`cell_timeout=60`、預設的 loop guard，全部由迴圈自己的機制結束，沒有用到行程層的牆鐘限制（[results/models/](../results/models/README.md)）。也就是說，行程層的限制在真實模型上沒有被觸發過，它的效果只有腳本化情境的證據。
- **殺掉行程的代價**。行程被殺掉後，agent 的記憶體狀態和事件歷史都會消失。要保留就必須在執行過程中另外寫到磁碟，這部分沒有處理。

## 重現

```bash
python fake_llm_server.py --port 8765 &

# 迴圈層的限制
python verify_codeact.py --scenario nonstop --profile recommended

# 模型請求的時間上限
python verify_codeact.py --scenario slowserver --profile recommended --llm-request-timeout 3

# 行程層的限制
python verify_codeact.py --scenario infiniteloop --profile recommended --wall-clock 15
```

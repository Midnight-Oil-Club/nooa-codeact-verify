# nooa-codeact-verify

驗證 [NVIDIA-labs OO Agents (NOOA)](https://github.com/NVIDIA-NeMo/labs-OO-Agents) 的 `CodeActStrategy` 執行迴圈：它在什麼情況下繼續、重試、停止，以及本機 LLM 在這個 harness 下實際表現如何。

這個 repo 是一個 PoC，目的是回答一個問題：**NOOA 的 CodeAct 迴圈搭配本機模型，行為是否可預期、能不能安全地設定終止條件？**

- 驗證計劃：[docs/verification-plan.md](docs/verification-plan.md)
- PoC 計劃與工作拆解：[docs/poc-plan.md](docs/poc-plan.md)
- 保證終止的設定：[docs/termination.md](docs/termination.md)
- 怎麼貢獻：[CONTRIBUTING.md](CONTRIBUTING.md)
- 進度追蹤：[Epic #11](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/11)

## 目前狀態

| 項目 | 狀態 |
|---|---|
| 原始碼分析（commit `158b835`） | 完成 |
| 腳本化假 LLM 的 17 個情境 | 完成，涵蓋表 26 項中 25 項已驗證，紀錄在 [results/baseline/](results/baseline/) |
| 真實本機模型 | **尚未執行**（[#1](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/1)） |
| 保證終止的建議設定 | 完成，見 [docs/termination.md](docs/termination.md) |

## 這個 repo 有什麼

| 檔案 | 用途 |
|---|---|
| `verify_codeact.py` | 執行一次 CodeAct 生成方法，印出迴圈記錄的每個事件，以及計數器（`iteration`、`error_count`、純文字次數、結果驗證錯誤）每次變化的時間點 |
| `fake_llm_server.py` | OpenAI 相容的腳本化伺服器。它不是模型，每個情境是一串固定的回覆，用來穩定地觸發迴圈的各個分支 |
| `guard.py` | 在子行程執行一個函式，超過牆鐘時間就殺掉。只用標準函式庫 |
| `results/baseline/` | 所有腳本化情境的完整輸出 |
| `results/termination/` | 建議設定下，每種「永不回傳」行為的結束紀錄 |
| `docs/` | 驗證計劃與 PoC 計劃 |

## 安裝

需要 Python 3.11 以上。Windows 請用 WSL 2（NOOA 不支援原生 Windows）。

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` 把 NOOA 固定在 commit `158b835`。腳本會 patch NOOA 的內部類別（`CodeActSession`、`EventManager`），換版本可能會壞。

## 執行

### 用真實的本機模型

模型必須支援 tool calling。

```bash
# Ollama
python verify_codeact.py --model ollama_chat/<ollama list 裡的模型名> --api-base http://localhost:11434

# LM Studio / llama.cpp server / vLLM（OpenAI 相容）
python verify_codeact.py --model openai/<模型 id> --api-base http://localhost:1234/v1 --api-key none
```

任務是用 `self.price()` 加總三個價格，正確結果是 `Report(total=60, count=3)`。執行上限是 20 回合。

### 用腳本化假伺服器（不需要模型）

```bash
python fake_llm_server.py --port 8765 &
python verify_codeact.py --scenario branches
```

每次執行都會從該情境的第一個回覆開始，不需要重啟假伺服器。`python verify_codeact.py --help` 會列出所有情境。

| 類別 | 情境 |
|---|---|
| 綜合 | `branches`、`nonstop`、`loopguard` |
| 預算用完而結束 | `textonly`、`retrylimit`、`badresult`、`truncated`、`apierror` |
| 工具呼叫與完成路徑 | `multicall`、`inlinereturn`、`explicitreturn`、`fenced`、`empty` |
| 防護機制 | `repeatok`、`celltimeout`、`astcheck` |
| 會卡死行程 | `infiniteloop`（請加 `--watchdog 10`） |
| 其他永不回傳的行為 | `busywork`、`alternating`、`emptyforever`、`slowcell`、`slowserver`（搭配 `--profile recommended`） |

腳本有一個 watchdog：超過 `--watchdog` 秒（預設 300）沒有任何事件，就強制結束行程。

## 已驗證的結果

以下都來自腳本化假伺服器（真正的 HTTP 請求經過 LiteLLM），不是真實模型。完整輸出在 [results/baseline/](results/baseline/)。

| 情境 | 結果 | 說明 |
|---|---|---|
| `branches` | 7 回合後回傳 `Report(total=60, count=3)` | 每種分支各觸發一次，見下表 |
| `nonstop` | 8 個 cell 全部報錯，`error_count` 始終是 0/3，靠 `max_iterations=8` 才停 | cell 內的例外不計入 `max_retries` |
| `loopguard` | 相同的報錯 cell 第 3 次被擋下不執行，第 4 次丟 `LoopDetectedError` | 指紋會忽略註解；先擋下、再停止 |

`branches` 情境逐回合的計數變化：

| 回合 | 模型的回覆 | 迴圈的反應 |
|---|---|---|
| 1 | cell 丟 `ZeroDivisionError` | 當成 cell 輸出回饋給模型，`error_count` 維持 0 |
| 2 | 工具呼叫被輸出上限截斷 | 不執行，`error_count` 變 1，提示分小步重寫 |
| 3 | 只有純文字 | `text_only` 變 1，要求改用工具呼叫 |
| 4 | 呼叫不存在的工具 | `error_count` 變 2，回覆可用的工具清單 |
| 5 | 成功執行的 cell | `error_count` 歸零 |
| 6 | `return_result` 型別錯誤 | `result_errors` 變 1（獨立預算），`error_count` 不變 |
| 7 | `return_result({"result": "answer"})` | 字串被解析成 session 裡的變數 `answer`，驗證通過 |

### 終止條件

每個情境都讓假伺服器每回合重複同一種回覆，設定用預設值，`max_iterations` 設成 20 以免它先生效。五個情境都在第 3 個回合結束。

| 情境 | 模型每回合的回覆 | 結束時的例外 | 用完的預算 |
|---|---|---|---|
| `textonly` | 純文字，沒有工具呼叫 | `TextOnlyLimitExceeded` | `max_consecutive_text_only=3` |
| `retrylimit` | 呼叫不存在的工具 | `RetryLimitExceeded` | `max_retries=3` |
| `badresult` | `return_result` 型別錯誤 | `ResultValidationLimitExceeded` | `max_result_retries`（預設是 `max_retries - 1`，也就是 2 次重試） |
| `truncated` | 被輸出上限截斷的工具呼叫 | `OutputTokensExhausted` | 截斷修復上限 2 次，同時 `max_retries` 也到 3 |
| `apierror` | HTTP 500 | `GenerationError` | API 錯誤的連續計數（上限是 `max_retries`） |

這五種預算互相獨立：`textonly`、`badresult`、`apierror` 結束時 `error_count` 都還是 0。逐項觀察見[驗證計劃](docs/verification-plan.md)第 5 節。

### 怎麼保證一定會停

需要三層限制：`max_iterations` 限制回合數，`cell_timeout` 和 LLM 用戶端的 `request_timeout` 限制每回合的等待時間，行程層的牆鐘限制（`guard.py`）處理其餘情況。在這組設定下，14 種「永不回傳」的行為全部結束。完整的表格、建議設定和沒有驗證的部分見 [docs/termination.md](docs/termination.md)。

### 重要發現：有些 cell 會讓行程卡死，迴圈層的設定擋不住

| 情境 | cell 內容 | 設定 | 結果 |
|---|---|---|---|
| `celltimeout` | `await asyncio.sleep(30)` | `cell_timeout=1.0` | 1.0 秒時被中斷，回報 `TimeoutError` |
| `celltimeout` | 不含 `await` 的 4 秒忙碌迴圈 | `cell_timeout=1.0` | **跑滿 4 秒，沒有逾時** |
| `infiniteloop` | `while True: pass` | `cell_timeout=1.0` | **沒有被 AST 檢查擋下，行程卡死**，由腳本的 watchdog 在 10 秒後強制結束 |

`cell_timeout` 只能在 `await` 處中斷程式碼。NOOA 原始碼裡有偵測 `while True` 的檢查（E303），但在這個 commit 沒有啟用（讀碼得知）。所以 `max_iterations`、`loop_guard`、`cell_timeout` 都擋不住一個不讓出控制權的 cell，要保證終止必須在行程外面加限制。細節見[驗證計劃](docs/verification-plan.md)第 5 節的 B24、B25。

### 重要發現：預設設定下迴圈可能不會停

`CodeActConfig` 的預設值是 `max_iterations=None`、`loop_guard=None`，而且 cell 內的例外不計入 `max_retries`。所以模型如果一直寫出會報錯的程式碼、又不呼叫 `return_result`，迴圈本身沒有終止條件。`nonstop` 情境證實了前半段（8 個失敗 cell 後 `error_count` 仍是 0）。上面五個終止條件擋的都是別種行為，沒有一個會被「不斷執行失敗的 cell」觸發。使用時請明確設定 `max_iterations`，並考慮開啟 `loop_guard`。

## 安全提醒

CodeAct 會在同一個行程內執行模型產生的 Python 程式碼。NOOA 的 AST 檢查只是防呆，不是安全邊界。用真實模型執行時，請放在容器或 VM 裡。

## 貢獻

最需要的貢獻是**本機模型的執行結果**：用你手邊的模型跑一次 `verify_codeact.py`，用[「本機模型結果回報」issue 範本](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/new?template=model-report.yml)貼上輸出。想認領工作項目，可以從 [Epic #11](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/11) 的清單挑一個。其他貢獻方式（新增情境、新增任務、修正文件）見 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 與 NOOA 的關係

這個 repo 不是 NVIDIA 的專案，也沒有包含 NOOA 的原始碼，只把它當成相依套件安裝。NOOA 以 Apache-2.0 授權釋出。

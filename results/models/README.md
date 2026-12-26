# 真實本機模型的執行紀錄

四個本機模型，各跑 5 個任務、每個任務 5 次，共 100 次執行（[#7](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/7)）。

**結論：7B 的模型答對 25 次中的 20 次（80%），1B 到 3B 的三個模型最多只有 16%。** 差別最明顯的是模型大小：同一個系列的 qwen2.5，3B 答對 4 次，7B 答對 20 次。

80% 剛好在採用門檻上，但 25 次的樣本很小，95% 信賴區間大約是 61% 到 91%。門檻要求至少兩個模型達標，目前只有一個。

這些數字來自沒有 GPU 的 4 核心機器。每格只有 5 次執行，單一任務的數字波動很大（見[限制](#限制)）。

## 結果

| | llama3.2 1B | granite-4.0-micro 3B | qwen2.5 3B | qwen2.5 7B |
|---|---|---|---|---|
| 答對 | 0/25（0%） | 4/25（16%） | 4/25（16%） | 20/25（80%） |
| 回傳了錯誤的答案 | 12 | 21 | 2 | 3 |
| 沒有回傳結果就結束 | 13 | 0 | 19 | 2 |
| 回合數中位數 | 4 | 2 | 11 | 3 |
| 每次執行秒數中位數 | 23.6 | 12.1 | 169.7 | 42.5 |
| 整批耗時（分鐘） | 18.5 | 7.4 | 98.2 | 61.2 |
| 每答對一次花的秒數 | 沒有答對 | 111 | 1473 | 184 |

各任務答對的次數：

| 任務 | llama3.2 1B | granite-4.0-micro 3B | qwen2.5 3B | qwen2.5 7B |
|---|---|---|---|---|
| `lookup` | 0/5 | 0/5 | 3/5 | 3/5 |
| `summarize` | 0/5 | 2/5 | 0/5 | 5/5 |
| `inventory` | 0/5 | 0/5 | 0/5 | 4/5 |
| `order` | 0/5 | 1/5 | 0/5 | 3/5 |
| `tolerant` | 0/5 | 1/5 | 1/5 | 5/5 |

沒有回傳結果的執行是怎麼結束的：

| 結束原因 | llama3.2 1B | granite-4.0-micro 3B | qwen2.5 3B | qwen2.5 7B |
|---|---|---|---|---|
| `LoopDetectedError`（重複同一個 cell，被 loop guard 停下） | 10 | 0 | 9 | 0 |
| `TextOnlyLimitExceeded`（連續 3 次只回文字） | 1 | 0 | 5 | 0 |
| `IterationLimitExceeded`（用完 20 次迭代） | 1 | 0 | 2 | 1 |
| `OutputTokensExhausted`（回覆被 `max_tokens` 截斷後無法繼續） | 1 | 0 | 2 | 1 |
| `RetryLimitExceeded`（連續 3 次 cell 錯誤） | 0 | 0 | 1 | 0 |

100 次執行全部由 NOOA 迴圈自己的機制結束，沒有一次需要行程層的牆鐘限制。

完整的五張表（含每個「模型 × 任務」的回合數中位數、分支次數、NOOA 計數器）在 [summary.md](summary.md)，由 `summarize_results.py` 產生。

## 速度

從 `llama-server` 的 log 算出（`llama_speed.py`）。

| | llama3.2 1B | granite-4.0-micro 3B | qwen2.5 3B | qwen2.5 7B |
|---|---|---|---|---|
| 請求數 | 176 | 47 | 272 | 113 |
| 處理提示的速度（token/s） | 175.9 | 135.9 | 84.7 | 47.3 |
| 產生回覆的速度（token/s） | 23.1 | 13.6 | 10.8 | 5.4 |
| 每次請求產生的 token 中位數 | 81 | 55 | 165 | 84 |
| 每個回合平均秒數 | 7.0 | 8.4 | 21.7 | 32.5 |

qwen2.5 7B 產生回覆的速度是 3B 的一半，但整批反而比較快（61 分鐘對 98 分鐘），因為它用的回合少得多。

granite 的速度只涵蓋 4 個任務（`lookup` 那 5 次的伺服器 log 在批次中斷時被覆寫了，見[限制](#限制)）。「每個回合平均秒數」是整批耗時除以總回合數，涵蓋全部 25 次。

這些數字只能在這四個模型之間互相比較，換一台機器就不同。

## 每個模型怎麼失敗

**llama3.2 1B：寫不出能執行的 cell。** 25 次裡有 92 個 cell 丟出例外，常見的是 `ImportError` 和 `NameError`（想 import 不存在的東西、用了沒定義的名稱）。它會原封不動地重送同一個失敗的 cell，所以 10 次被 loop guard 停下。有 4 次完全沒執行任何 cell 就直接回傳一個答案，全部是錯的。

**granite-4.0-micro 3B：很快回傳，但數值是編的。** 25 次全部有回傳結果，中位數只用 2 個回合，但 21 次是錯的。回傳的值多半不是算出來的：`lookup` 的 5 次回傳了 42、42、37、5、3，正確答案是 20。NOOA 的 `return_result` 只檢查型別，型別對了就接受，所以這些執行在 NOOA 看來都是成功的。

**qwen2.5 3B：願意一直試，但常卡在同樣的錯誤。** 回合數中位數是 11，耗時是前兩個模型的 7 到 14 倍。主要的錯誤有三種：

- 對方法的參數重新賦值（例如 `items = [...]`），被 NOOA 拒絕（`Cannot write or delete reserved runtime global`，約 50 次）。
- 在 cell 裡呼叫正在生成的方法自己（例如在 `inventory` 裡 `await self.inventory(...)`），被 NOOA 拒絕（至少 20 次）。
- 語法錯誤，多半是字串沒有結束。

只回文字不呼叫工具的回合有 43 個，是四個模型中最多的。

**qwen2.5 7B：多數一次就對，出錯時和 3B 是同一類錯誤。** 20 次答對裡有 9 次只用了 1 個回合。同樣的錯誤還在，只是少很多（對參數重新賦值 9 次、呼叫自己 6 次）。答錯的 3 次裡，`lookup` 兩次都回傳 50（正確是 20）；其中一次的 log 顯示它在 cell 出錯之後，沒有執行成功任何 cell 就自己說出這個數字。2 次沒有結果的執行都在 `order`，各花了 17 分鐘和 21 分鐘，佔整批耗時的六成。

### 巢狀呼叫

兩個 qwen2.5 模型都會在 cell 裡用 `await self.lookup(item)` 呼叫 agent 的另一個生成方法。每一次都會在 cell 裡開始一個新的 CodeAct session。

| | qwen2.5 3B | qwen2.5 7B |
|---|---|---|
| 出現巢狀呼叫的執行 | 2 次（都是 `summarize`） | 1 次（`order`） |
| 巢狀呼叫次數 | 8 | 8 |
| 巢狀呼叫用掉的回合 | 21 | 10 |
| 被 `cell_timeout`（60 秒）中斷的 cell | 6 | 5 |

這 3 次執行最後都沒有回傳結果。另外兩個模型的 log 裡沒有巢狀呼叫。這個行為的腳本化驗證見 [docs/verification-plan.md](../../docs/verification-plan.md) 的 B28 到 B30。

## 環境

| 項目 | 內容 |
|---|---|
| 硬體 | 4 個 vCPU（Intel Xeon，支援 AVX2 與 AVX-512）、16 GB 記憶體、沒有 GPU |
| 作業系統 | Ubuntu 24.04.5 LTS，Linux 6.18，雲端容器 |
| Python | 3.13.18 |
| NOOA | commit `158b835105d853fcf909cdecfb8996b0434d2d9d` |
| 後端 | llama.cpp tag `b13719`（commit `525dba5`），用 GCC 13.3.0 從原始碼建置，CPU 版 |
| 建置選項 | `-DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON -DBUILD_SHARED_LIBS=OFF` |
| 伺服器參數 | `llama-server --jinja -c 16384 -np 1 -t 4` |
| 取樣 | llama-server 的預設值。NOOA 的請求不帶 `temperature` |

| 模型 | 來源（Docker Hub） | 量化 | 檔案大小 | sha256 |
|---|---|---|---|---|
| llama3.2 1B | `ai/llama3.2:1B-Q8_0` | Q8_0 | 1.32 GB | `da49f51ced8c15546e7779beb677fb53eb5d0b3b38ac4607ac60d58d77074823` |
| granite-4.0-micro 3B | `ai/granite-4.0-micro:3B-Q4_K_M` | Q4_K_M | 1.94 GB | `c65ae1b255525e2872190853eb5a12a820d9dadf0408c5c01c2d1b5aee80b90f` |
| qwen2.5 3B | `ai/qwen2.5:3B-Q4_K_M` | Q4_K_M | 1.93 GB | `48f4925de3417c3e259c5b460024ec9907458c52c9a7aab81269a4befd473e5e` |
| qwen2.5 7B | `ai/qwen2.5:7B-Q4_K_M` | Q4_K_M | 4.68 GB | `7848e617403f9c800ec80c974126803ec949388869dcd3d6ff6e886de0576b9b` |

NOOA 的設定（四個模型相同）：`max_iterations=20`、`cell_timeout=60`、`loop_guard=LoopGuardConfig()`（預設值）、`max_retries=3`、`max_consecutive_text_only=3`、`max_tokens=1024`。行程層的牆鐘限制是每次執行 600 秒（llama3.2 1B）、900 秒（兩個 3B 模型）或 1800 秒（qwen2.5 7B）。

## 檔案

| 檔案 | 內容 |
|---|---|
| `<模型>/run.jsonl` | 每次執行一筆紀錄，欄位說明在 [README](../../README.md#重複執行與彙整) |
| `<模型>/run.log` | 每次執行的完整事件 log |
| `qwen2.5-3b/smoke.log` | 第一次接上真實模型的執行（[#1](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/1)），`summarize` 任務一次，以 `TextOnlyLimitExceeded` 結束 |
| `summary.md` | `summarize_results.py` 的輸出 |

`llama-server` 自己的 log 沒有放進 repo（檔案大，而且含本機路徑）。

## 重現

```bash
LLAMA_SERVER=/path/to/llama-server PYTHON=.venv/bin/python MAX_TOKENS=1024 \
    ./run_llamacpp.sh qwen2.5-3b /path/to/qwen2.5-3b-q4_k_m.gguf 5 900

python summarize_results.py results/models/*/run.jsonl
python llama_speed.py results/models/*/server.log
```

在有 GPU 的機器上（例如 Apple Silicon 的 Mac），加上 `LLAMA_ARGS="-ngl 99"` 把所有層放到 GPU。

`run_llamacpp.sh` 會自己啟動和關閉 `llama-server`。已經有 5 筆紀錄的任務會跳過，所以中斷後可以直接重跑同一個指令。

## 限制

- **每格只有 5 次。** qwen2.5 3B 整批跑過兩次（原因見下一點）：第一次 `lookup` 答對 1/5、`summarize` 3/5，第二次是 3/5 和 0/5，總數是 6/25 和 4/25。單一任務的數字不能當成穩定的比例。
- **qwen2.5 3B 的第一批紀錄已捨棄。** 那一批有 7 次執行出現巢狀呼叫，當時驗證腳本用 `print` 輸出事件，NOOA 把 cell 執行期間的標準輸出都收集起來回饋給模型，所以模型看到了腳本的 log。腳本修正後整批重跑，repo 裡的是重跑的結果。
- **llama3.2 1B 和 granite 的紀錄是腳本修正前跑的**，所以沒有 `nested_calls`、`nested_turns` 欄位（彙整表裡顯示「–」）。它們的 log 裡沒有巢狀呼叫，上面那個問題不影響這兩批。qwen2.5 7B 是修正後跑的。
- **批次中斷過一次。** 執行環境對背景工作有 2 小時的限制，granite 跑到 `summarize` 的第 1 次時被中斷，之後從 `summarize` 重新開始。granite 的 `run.log` 裡因此有一次沒有對應紀錄的未完成執行，伺服器 log 也只剩後 4 個任務的部分。
- **`max_tokens=1024` 是為了 CPU 而設的。** llama3.2 1B 在 4096 時有一次回覆停不下來，佔掉好幾分鐘。這個值比 NOOA 建議的小很多，有 4 次執行因為回覆被截斷而失敗。
- **沒有在容器隔離下執行**（[#8](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/8)）。執行環境本身是用完即丟的雲端容器。

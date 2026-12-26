# PoC 計劃

## 目標

用最小的投入回答：**NOOA 的 CodeAct 迴圈搭配本機模型，能不能可預期地運作、能不能保證終止？**

PoC 結束時要交出一份有執行紀錄支持的結論，和一個「採用 / 有條件採用 / 不採用」的建議。

詳細的驗證方法和涵蓋表見 [verification-plan.md](verification-plan.md)。

進度在 [Epic #11](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/11) 追蹤。

## 階段

每個階段都有明確的完成條件。前一階段沒完成，不影響後面階段開工，除非「相依」欄有寫。

### 階段 0：基準（已完成）

| 項目 | 內容 |
|---|---|
| 產出 | `verify_codeact.py`、`fake_llm_server.py`、三個腳本化情境、`results/baseline/` |
| 完成條件 | 三個情境的結果和讀碼分析一致 |
| 狀態 | 完成。涵蓋表 B1 到 B9 已驗證 |

### 階段 1：本機模型冒煙測試

Issue：[#1](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/1)

| 項目 | 內容 |
|---|---|
| 目的 | 確認腳本接上真實本機模型能跑，並拿到第一批觀察 |
| 工作 | 用至少一個支援 tool calling 的本機模型跑 `verify_codeact.py`，把完整輸出存進 `results/models/` |
| 完成條件 | 至少一個模型有完整 log；如果腳本或假伺服器的格式和真實後端不合，開 issue 記錄 |
| 狀態 | 完成。qwen2.5 3B（llama.cpp）的第一次執行在 [results/models/qwen2.5-3b/smoke.log](../results/models/qwen2.5-3b/smoke.log)。腳本和真實後端的格式相容；發現的一個問題（腳本的輸出會被模型看到）已修正，見[驗證計劃](verification-plan.md)第 8 節 |
| 相依 | 無 |

### 階段 2：補齊腳本化情境

Issue：[#2](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/2)、[#3](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/3)、[#4](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/4)

| 項目 | 內容 |
|---|---|
| 目的 | 讓涵蓋表 B10 到 B22 都有執行紀錄 |
| 狀態 | 完成。過程中多發現兩個會讓行程卡住的情況（B24、B25），併入階段 3 處理 |
| 工作 | 分三批新增情境：終止條件（B10 到 B14）、工具呼叫與完成路徑（B15 到 B17、B20、B22）、防護機制（B18、B19、B21） |
| 完成條件 | 涵蓋表沒有「讀碼推論」的項目；和預期不符的項目有說明 |
| 相依 | 無 |

### 階段 3：終止保證

Issue：[#5](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/5)

| 項目 | 內容 |
|---|---|
| 目的 | 回答 Q2：哪些設定能保證迴圈一定停 |
| 工作 | 列出所有「永不回傳」的模型行為（不斷報錯、不斷成功但不回傳、不斷純文字、不斷截斷、不斷驗證失敗、不讓出控制權的 cell）；提出建議設定；對每種行為各跑一個腳本化情境。不讓出控制權的 cell 無法靠迴圈層的設定解決，需要評估行程外的限制 |
| 完成條件 | 有一份建議的 `CodeActConfig`，以及每種行為在該設定下結束的紀錄 |
| 狀態 | 完成，見 [termination.md](termination.md)。結論是需要三層限制，其中一層必須在行程外 |
| 相依 | 階段 2 |

### 階段 4：任務集與量測

Issue：[#6](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/6)、[#7](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/7)

| 項目 | 內容 |
|---|---|
| 目的 | 回答 Q3 和 Q4 |
| 工作 | 把任務從 1 個擴充到 5 個左右（單步查詢、多步計算、需要呼叫多個方法、巢狀型別的回傳、需要從錯誤中修正）；加上 `--repeat N` 和 JSON 輸出；用至少 3 個本機模型各跑 5 次 |
| 完成條件 | 有一張「模型 × 任務」的表，列出完成率、回合數中位數、各修復分支的觸發次數 |
| 狀態 | 工具完成（#6）：5 個任務、`--repeat`、`--json`、`summarize_results.py`，用腳本化情境驗證過。真實模型的執行完成（#7）：llama3.2 1B、granite-4.0-micro 3B、qwen2.5 3B、qwen2.5 7B 各 25 次，答對率 0%、16%、16%、80%。只有 qwen2.5 7B 達到 80% 的門檻，門檻要求至少兩個模型，見 [results/models/](../results/models/README.md) |
| 相依 | 階段 1 |

### 階段 5：隔離

Issue：[#8](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/8)

| 項目 | 內容 |
|---|---|
| 目的 | 回答 Q5 |
| 工作 | 提供一個 Dockerfile，在容器內跑驗證（沒有主機檔案系統的寫入權限，網路只能連到模型端點）；記錄 NOOA 的 AST 檢查擋得住和擋不住什麼 |
| 完成條件 | 容器內成功執行一次真實模型的驗證；有書面的隔離建議 |
| 相依 | 階段 1 |

### 階段 6：結論報告

Issue：[#9](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/9)

| 項目 | 內容 |
|---|---|
| 目的 | 交出結論 |
| 工作 | 彙整 Q1 到 Q5 的答案，寫成 `docs/report.md`；更新 README |
| 完成條件 | 報告裡每個結論都對應到一份執行紀錄；有明確的採用建議和建議設定 |
| 相依 | 階段 2 到 5 |

## 結束條件

| 結論 | 條件 |
|---|---|
| **採用** | 涵蓋表全部驗證且無未解釋的差異；有可保證終止的設定；至少 2 個本機模型在任務集的完成率達 80% 以上 |
| **有條件採用** | 迴圈行為可預期、可保證終止，但本機模型的完成率不足。結論要寫明需要什麼等級的模型 |
| **不採用** | 找不到能保證終止的設定，或迴圈行為和分析有無法解釋的差異 |

80% 是暫定門檻，階段 4 開始前可以依實際需求調整。

## 不做的事

- 不重現論文的 benchmark 數字。
- 不修改 NOOA 本身。發現問題就記錄下來，是否回報給上游另外決定。
- 不比較其他 agent 框架。

## 待決定事項

| 事項 | 說明 |
|---|---|
| 授權條款 | 這個 repo 還沒有 LICENSE 檔，需要決定（[#10](https://github.com/Midnight-Oil-Club/nooa-codeact-verify/issues/10)） |
| 要測哪些本機模型 | 取決於參與者手邊的硬體。階段 1 的結果出來後再定 |
| 是否向 NOOA 上游回報「預設不終止」 | 等階段 3 有完整紀錄後再決定 |

## Correct runs out of all runs

| Model | inventory | lookup | order | summarize | tolerant | All tasks |
|---|---|---|---|---|---|---|
| openai/granite-4.0-micro-3b | 0/5 | 0/5 | 1/5 | 2/5 | 1/5 | 4/25 (16%) |
| openai/llama3.2-1b | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/25 (0%) |
| openai/qwen2.5-3b | 0/5 | 3/5 | 0/5 | 0/5 | 1/5 | 4/25 (16%) |
| openai/qwen2.5-7b | 4/5 | 3/5 | 3/5 | 5/5 | 5/5 | 20/25 (80%) |

## Outcomes per model

| Model | Runs | Correct | Wrong answer | Ended without a result | Median turns | Median seconds | Total minutes | Nested calls |
|---|---|---|---|---|---|---|---|---|
| openai/granite-4.0-micro-3b | 25 | 4 (16%) | 21 | – | 2 | 12.1 | 7 | – |
| openai/llama3.2-1b | 25 | 0 (0%) | 12 | IterationLimitExceeded ×1, LoopDetectedError ×10, OutputTokensExhausted ×1, TextOnlyLimitExceeded ×1 | 4 | 23.6 | 19 | – |
| openai/qwen2.5-3b | 25 | 4 (16%) | 2 | IterationLimitExceeded ×2, LoopDetectedError ×9, OutputTokensExhausted ×2, RetryLimitExceeded ×1, TextOnlyLimitExceeded ×5 | 11 | 169.7 | 98 | 8 |
| openai/qwen2.5-7b | 25 | 20 (80%) | 3 | IterationLimitExceeded ×1, OutputTokensExhausted ×1 | 3 | 42.5 | 61 | 8 |

## Outcomes per model and task

| Model | Task | Runs | Correct | Wrong answer | Ended without a result | Median turns | Median seconds | Nested calls |
|---|---|---|---|---|---|---|---|---|
| openai/granite-4.0-micro-3b | inventory | 5 | 0 (0%) | 5 | – | 2 | 9.6 | – |
| openai/granite-4.0-micro-3b | lookup | 5 | 0 (0%) | 5 | – | 1 | 5.5 | – |
| openai/granite-4.0-micro-3b | order | 5 | 1 (20%) | 4 | – | 1 | 19.7 | – |
| openai/granite-4.0-micro-3b | summarize | 5 | 2 (40%) | 3 | – | 2 | 11.7 | – |
| openai/granite-4.0-micro-3b | tolerant | 5 | 1 (20%) | 4 | – | 3 | 21.1 | – |
| openai/llama3.2-1b | inventory | 5 | 0 (0%) | 3 | LoopDetectedError ×2 | 3 | 21.7 | – |
| openai/llama3.2-1b | lookup | 5 | 0 (0%) | 1 | LoopDetectedError ×4 | 8 | 42.4 | – |
| openai/llama3.2-1b | order | 5 | 0 (0%) | 1 | IterationLimitExceeded ×1, LoopDetectedError ×2, OutputTokensExhausted ×1 | 8 | 33.7 | – |
| openai/llama3.2-1b | summarize | 5 | 0 (0%) | 2 | LoopDetectedError ×2, TextOnlyLimitExceeded ×1 | 5 | 10.6 | – |
| openai/llama3.2-1b | tolerant | 5 | 0 (0%) | 5 | – | 2 | 6.5 | – |
| openai/qwen2.5-3b | inventory | 5 | 0 (0%) | 0 | LoopDetectedError ×4, TextOnlyLimitExceeded ×1 | 9 | 169.7 | 0 |
| openai/qwen2.5-3b | lookup | 5 | 3 (60%) | 2 | – | 3 | 44.2 | 0 |
| openai/qwen2.5-3b | order | 5 | 0 (0%) | 0 | IterationLimitExceeded ×1, LoopDetectedError ×2, OutputTokensExhausted ×1, TextOnlyLimitExceeded ×1 | 12 | 250.9 | 0 |
| openai/qwen2.5-3b | summarize | 5 | 0 (0%) | 0 | LoopDetectedError ×2, OutputTokensExhausted ×1, TextOnlyLimitExceeded ×2 | 14 | 288.9 | 8 |
| openai/qwen2.5-3b | tolerant | 5 | 1 (20%) | 0 | IterationLimitExceeded ×1, LoopDetectedError ×1, RetryLimitExceeded ×1, TextOnlyLimitExceeded ×1 | 8 | 127 | 0 |
| openai/qwen2.5-7b | inventory | 5 | 4 (80%) | 1 | – | 5 | 147.7 | 0 |
| openai/qwen2.5-7b | lookup | 5 | 3 (60%) | 2 | – | 5 | 44.5 | 0 |
| openai/qwen2.5-7b | order | 5 | 3 (60%) | 0 | IterationLimitExceeded ×1, OutputTokensExhausted ×1 | 1 | 20.6 | 8 |
| openai/qwen2.5-7b | summarize | 5 | 5 (100%) | 0 | – | 3 | 42.5 | 0 |
| openai/qwen2.5-7b | tolerant | 5 | 5 (100%) | 0 | – | 1 | 14.7 | 0 |

Turns count every LLM turn of a run, those of nested generation calls included.

## Recovery branches taken (total over all runs)

Counted by verify_codeact.py from the events of each run.

|  | openai/granite-4.0-micro-3b | openai/llama3.2-1b | openai/qwen2.5-3b | openai/qwen2.5-7b |
|---|---|---|---|---|
| `cell_exception` | 15 | 92 | 118 | 32 |
| `cell_rejected` | 11 | 1 | 60 | 9 |
| `cell_timeout` | 0 | 0 | 6 | 5 |
| `loop_guard_blocked` | 0 | 10 | 10 | 1 |
| `loop_guard_nudged` | 0 | 1 | 0 | 0 |
| `loop_guard_stopped` | 0 | 10 | 9 | 0 |
| `result_invalid` | 0 | 0 | 2 | 3 |
| `text_only` | 2 | 4 | 43 | 27 |
| `tool_call_not_executed` | 1 | 0 | 1 | 0 |
| `truncated` | 0 | 3 | 6 | 3 |

## NOOA's own counters (total over all runs)

|  | openai/granite-4.0-micro-3b | openai/llama3.2-1b | openai/qwen2.5-3b | openai/qwen2.5-7b |
|---|---|---|---|---|
| `exec_error.count` | 26 | 93 | 181 | 46 |
| `explicit_return_auto_completed` | 1 | 0 | 0 | 0 |
| `implicit_return_transformed` | 39 | 83 | 90 | 95 |
| `length_continuation.count` | 0 | 3 | 6 | 3 |
| `loop_guard_nudges.count` | 0 | 11 | 10 | 1 |
| `loop_guard_stops.count` | 0 | 10 | 9 | 0 |
| `return_result_invalid.count` | 0 | 0 | 2 | 3 |
| `text_only_loop_aborts.count` | 0 | 1 | 5 | 0 |
| `text_only_tool_markup.count` | 0 | 0 | 0 | 11 |
| `tool_call_skipped.count` | 1 | 0 | 1 | 0 |
| `validation_error.count` | 0 | 0 | 2 | 3 |

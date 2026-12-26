## Correct runs out of all runs

| Model | inventory | lookup | order | summarize | tolerant | All tasks |
|---|---|---|---|---|---|---|
| fake-apierror | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-astcheck | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-badresult | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-branches | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-celltimeout | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-empty | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-infiniteloop | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-loopguard | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-multicall | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-nested | – | – | – | 1/1 | – | 1/1 (100%) |
| fake-nonstop | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-solve-inventory | 2/2 | – | – | – | – | 2/2 (100%) |
| fake-solve-lookup | – | 2/2 | – | – | – | 2/2 (100%) |
| fake-solve-order | – | – | 2/2 | – | – | 2/2 (100%) |
| fake-solve-summarize | – | – | – | 2/2 | – | 2/2 (100%) |
| fake-solve-tolerant | – | – | – | – | 2/2 | 2/2 (100%) |
| fake-textonly | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-truncated | – | – | – | 0/1 | – | 0/1 (0%) |
| fake-wronganswer | – | – | – | 0/1 | – | 0/1 (0%) |

## Outcomes per model

| Model | Runs | Correct | Wrong answer | Ended without a result | Median turns | Median seconds | Total minutes | Nested calls |
|---|---|---|---|---|---|---|---|---|
| fake-apierror | 1 | 0 (0%) | 0 | GenerationError ×1 | 3 | 0.1 | 0 | 0 |
| fake-astcheck | 1 | 1 (100%) | 0 | – | 9 | 1.4 | 0 | 0 |
| fake-badresult | 1 | 0 (0%) | 0 | ResultValidationLimitExceeded ×1 | 3 | 0.2 | 0 | 0 |
| fake-branches | 1 | 1 (100%) | 0 | – | 7 | 0.4 | 0 | 0 |
| fake-celltimeout | 1 | 1 (100%) | 0 | – | 3 | 5.2 | 0 | 0 |
| fake-empty | 1 | 1 (100%) | 0 | – | 3 | 0.2 | 0 | 0 |
| fake-infiniteloop | 1 | 0 (0%) | 0 | WallClockExceeded ×1 | – | 8 | 0 | – |
| fake-loopguard | 1 | 0 (0%) | 0 | LoopDetectedError ×1 | 4 | 0.2 | 0 | 0 |
| fake-multicall | 1 | 1 (100%) | 0 | – | 2 | 0.2 | 0 | 0 |
| fake-nested | 1 | 1 (100%) | 0 | – | 4 | 0.2 | 0 | 1 |
| fake-nonstop | 1 | 0 (0%) | 0 | IterationLimitExceeded ×1 | 8 | 0.4 | 0 | 0 |
| fake-solve-inventory | 2 | 2 (100%) | 0 | – | 1 | 0.1 | 0 | 0 |
| fake-solve-lookup | 2 | 2 (100%) | 0 | – | 1 | 0.1 | 0 | 0 |
| fake-solve-order | 2 | 2 (100%) | 0 | – | 1 | 0.0 | 0 | 0 |
| fake-solve-summarize | 2 | 2 (100%) | 0 | – | 1 | 0.0 | 0 | 0 |
| fake-solve-tolerant | 2 | 2 (100%) | 0 | – | 2 | 0.1 | 0 | 0 |
| fake-textonly | 1 | 0 (0%) | 0 | TextOnlyLimitExceeded ×1 | 3 | 0.2 | 0 | 0 |
| fake-truncated | 1 | 0 (0%) | 0 | OutputTokensExhausted ×1 | 3 | 0.2 | 0 | 0 |
| fake-wronganswer | 1 | 0 (0%) | 1 | – | 1 | 0.2 | 0 | 0 |

## Outcomes per model and task

| Model | Task | Runs | Correct | Wrong answer | Ended without a result | Median turns | Median seconds | Nested calls |
|---|---|---|---|---|---|---|---|---|
| fake-apierror | summarize | 1 | 0 (0%) | 0 | GenerationError ×1 | 3 | 0.1 | 0 |
| fake-astcheck | summarize | 1 | 1 (100%) | 0 | – | 9 | 1.4 | 0 |
| fake-badresult | summarize | 1 | 0 (0%) | 0 | ResultValidationLimitExceeded ×1 | 3 | 0.2 | 0 |
| fake-branches | summarize | 1 | 1 (100%) | 0 | – | 7 | 0.4 | 0 |
| fake-celltimeout | summarize | 1 | 1 (100%) | 0 | – | 3 | 5.2 | 0 |
| fake-empty | summarize | 1 | 1 (100%) | 0 | – | 3 | 0.2 | 0 |
| fake-infiniteloop | summarize | 1 | 0 (0%) | 0 | WallClockExceeded ×1 | – | 8 | – |
| fake-loopguard | summarize | 1 | 0 (0%) | 0 | LoopDetectedError ×1 | 4 | 0.2 | 0 |
| fake-multicall | summarize | 1 | 1 (100%) | 0 | – | 2 | 0.2 | 0 |
| fake-nested | summarize | 1 | 1 (100%) | 0 | – | 4 | 0.2 | 1 |
| fake-nonstop | summarize | 1 | 0 (0%) | 0 | IterationLimitExceeded ×1 | 8 | 0.4 | 0 |
| fake-solve-inventory | inventory | 2 | 2 (100%) | 0 | – | 1 | 0.1 | 0 |
| fake-solve-lookup | lookup | 2 | 2 (100%) | 0 | – | 1 | 0.1 | 0 |
| fake-solve-order | order | 2 | 2 (100%) | 0 | – | 1 | 0.0 | 0 |
| fake-solve-summarize | summarize | 2 | 2 (100%) | 0 | – | 1 | 0.0 | 0 |
| fake-solve-tolerant | tolerant | 2 | 2 (100%) | 0 | – | 2 | 0.1 | 0 |
| fake-textonly | summarize | 1 | 0 (0%) | 0 | TextOnlyLimitExceeded ×1 | 3 | 0.2 | 0 |
| fake-truncated | summarize | 1 | 0 (0%) | 0 | OutputTokensExhausted ×1 | 3 | 0.2 | 0 |
| fake-wronganswer | summarize | 1 | 0 (0%) | 1 | – | 1 | 0.2 | 0 |

Turns count every LLM turn of a run, those of nested generation calls included.

## Recovery branches taken (total over all runs)

Counted by verify_codeact.py from the events of each run.

|  | fake-apierror | fake-astcheck | fake-badresult | fake-branches | fake-celltimeout | fake-empty | fake-infiniteloop | fake-loopguard | fake-multicall | fake-nested | fake-nonstop | fake-solve-inventory | fake-solve-lookup | fake-solve-order | fake-solve-summarize | fake-solve-tolerant | fake-textonly | fake-truncated | fake-wronganswer |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `api_error` | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `cell_exception` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 2 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| `cell_rejected` | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `cell_timeout` | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `empty_response` | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `loop_guard_blocked` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `loop_guard_stopped` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `result_invalid` | 0 | 0 | 3 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `text_only` | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| `tool_call_not_executed` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `truncated` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 |
| `unknown_tool` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## NOOA's own counters (total over all runs)

|  | fake-apierror | fake-astcheck | fake-badresult | fake-branches | fake-celltimeout | fake-empty | fake-infiniteloop | fake-loopguard | fake-multicall | fake-nested | fake-nonstop | fake-solve-inventory | fake-solve-lookup | fake-solve-order | fake-solve-summarize | fake-solve-tolerant | fake-textonly | fake-truncated | fake-wronganswer |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `empty_response.count` | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `exec_error.count` | 0 | 6 | 0 | 1 | 1 | 0 | 0 | 2 | 1 | 1 | 8 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| `implicit_return_transformed` | 1 | 3 | 1 | 2 | 3 | 1 | 0 | 1 | 2 | 5 | 1 | 4 | 4 | 4 | 4 | 4 | 1 | 1 | 1 |
| `length_continuation.count` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 |
| `llm_api_error.count` | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `loop_guard_nudges.count` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `loop_guard_stops.count` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `return_result_invalid.count` | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `text_only_loop_aborts.count` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| `tool_call_skipped.count` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `validation_error.count` | 0 | 0 | 3 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `variable_ref_resolved.count` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

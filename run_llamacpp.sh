#!/bin/bash
# Run every task against one GGUF model served by llama.cpp's llama-server.
#
#   LLAMA_SERVER=/path/to/llama-server MAX_TOKENS=1024 \
#       ./run_llamacpp.sh <name> <model.gguf> [repeat] [wall-clock seconds]
#
# LLAMA_ARGS adds llama-server options, for example LLAMA_ARGS="-ngl 99" to put
# every layer on the GPU. LLAMA_THREADS overrides the thread count (default: all
# online CPUs).
#
# Writes results/models/<name>/run.jsonl, run.log and server.log. A task that
# already has <repeat> records is skipped, so an interrupted batch can be
# started again. The server is started and stopped by this script.
set -uo pipefail
name=${1:?name}; gguf=${2:?path to a .gguf file}; repeat=${3:-5}; limit=${4:-900}
server=${LLAMA_SERVER:-llama-server}; port=${LLAMA_PORT:-8080}; python=${PYTHON:-python}
max_tokens=${MAX_TOKENS:-4096}  # on a CPU, a lower value shortens a reply that runs away
threads=${LLAMA_THREADS:-$(getconf _NPROCESSORS_ONLN)}  # nproc is not on macOS
out=results/models/$name; mkdir -p "$out"

"$server" -m "$gguf" --jinja -c 16384 -np 1 -t "$threads" --host 127.0.0.1 --port "$port" \
    --alias "$name" ${LLAMA_ARGS:-} >> "$out/server.log" 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null' EXIT
for _ in $(seq 1 120); do
    curl -s -m 2 "http://127.0.0.1:$port/health" | grep -q ok && break
    kill -0 "$server_pid" 2>/dev/null || { echo "llama-server exited; see $out/server.log" >&2; exit 1; }
    sleep 1
done

for task in lookup summarize inventory order tolerant; do
    have=0
    [ -f "$out/run.jsonl" ] && have=$(grep -c "\"task\": \"$task\"" "$out/run.jsonl")
    if [ "$have" -ge "$repeat" ]; then echo "$task: already has $have records, skipped"; continue; fi
    "$python" verify_codeact.py --model "openai/$name" --api-base "http://127.0.0.1:$port/v1" \
        --api-key none --task "$task" --repeat "$((repeat - have))" --wall-clock "$limit" \
        --watchdog 0 --max-tokens "$max_tokens" --json "$out/run.jsonl" >> "$out/run.log" 2>&1
    echo "$task: exit $? ($(grep -c "\"task\": \"$task\"" "$out/run.jsonl") records)"
done

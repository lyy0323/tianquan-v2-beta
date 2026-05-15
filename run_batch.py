#!/usr/bin/env python3
"""批量跑测试集，6 并发，结果逐条写入 JSONL。

Usage:
    python run_batch.py                          跑 test_prompts_L4L5.md 中的全部题目
    python run_batch.py --max 10                 只跑前 10 条
    python run_batch.py --resume                 跳过已完成的题目（按 prompt 去重）
"""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from agent.client import run

PROMPTS_FILE = os.path.join(os.path.dirname(__file__),
                            sys.argv[sys.argv.index("--file") + 1]
                            if "--file" in sys.argv else "test_prompts_L2L3.md")
RESULTS_FILE = os.path.join(os.path.dirname(__file__), "results",
                            f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl")
CONCURRENCY = 12

_write_lock = threading.Lock()


def load_prompts(path: str) -> list[dict]:
    prompts = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r'^(\d+)\.\s+(.+)$', line.strip())
            if m:
                prompts.append({"id": int(m.group(1)), "prompt": m.group(2)})
    return prompts


def load_done(results_dir: str) -> set[str]:
    done = set()
    if not os.path.isdir(results_dir):
        return done
    for fname in os.listdir(results_dir):
        if not fname.endswith(".jsonl"):
            continue
        with open(os.path.join(results_dir, fname), "r", encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                    done.add(d.get("prompt", ""))
                except json.JSONDecodeError:
                    pass
    return done


def write_result(result: dict):
    with _write_lock:
        with open(RESULTS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")


def run_one(item: dict) -> dict:
    idx = item["id"]
    prompt = item["prompt"]
    print(f"\n{'='*60}")
    print(f"[{idx}/50] 开始: {prompt[:60]}...")
    print(f"{'='*60}")

    try:
        result = run(prompt, no_color=True)
    except Exception as e:
        result = {
            "prompt": prompt, "output": "",
            "rounds": 0, "tool_calls": 0,
            "tokens": 0, "duration_ms": 0,
            "status": f"exception: {e}",
        }

    result["id"] = idx
    result["ts"] = datetime.now().isoformat()
    write_result(result)

    status = result["status"]
    tokens = result["tokens"]
    dur = result["duration_ms"] / 1000
    print(f"\n[{idx}/50] 完成: {status} | {tokens}tk | {dur:.0f}s")
    return result


def main():
    resume = "--resume" in sys.argv
    max_n = None
    for i, arg in enumerate(sys.argv):
        if arg == "--max" and i + 1 < len(sys.argv):
            max_n = int(sys.argv[i + 1])

    os.makedirs(os.path.dirname(RESULTS_FILE), exist_ok=True)

    prompts = load_prompts(PROMPTS_FILE)
    if not prompts:
        print("未找到题目，检查 test_prompts_L4L5.md")
        return

    if resume:
        done = load_done(os.path.dirname(RESULTS_FILE))
        before = len(prompts)
        prompts = [p for p in prompts if p["prompt"] not in done]
        print(f"Resume 模式: {before} 条中已完成 {before - len(prompts)} 条，剩余 {len(prompts)} 条")

    if max_n:
        prompts = prompts[:max_n]

    print(f"\n批量测试: {len(prompts)} 条题目, {CONCURRENCY} 并发, 3 keys 轮换")
    print(f"结果写入: {RESULTS_FILE}\n")

    t0 = time.monotonic()
    ok = err = 0

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        futures = {pool.submit(run_one, p): p for p in prompts}
        for future in as_completed(futures):
            try:
                r = future.result()
                if r["status"] == "ok":
                    ok += 1
                else:
                    err += 1
            except Exception as e:
                err += 1
                print(f"[异常] {e}")

    elapsed = time.monotonic() - t0
    print(f"\n{'='*60}")
    print(f"全部完成: {ok} 成功, {err} 失败/超限, 总耗时 {elapsed/60:.1f} 分钟")
    print(f"结果: {RESULTS_FILE}")


if __name__ == "__main__":
    main()

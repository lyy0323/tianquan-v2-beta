#!/usr/bin/env python3
"""对比 v1（无 hint）和 v2（有 hint）两次批量测试的结果。"""
import json
import sys
import os

V1_FILE = "results/batch_20260421_192932.jsonl"
V2_FILE = None  # auto-detect latest

# find v2 file
for f in sorted(os.listdir("results"), reverse=True):
    if f.startswith("batch_20260423") and f.endswith(".jsonl"):
        V2_FILE = f"results/{f}"
        break

if not V2_FILE:
    print("未找到 v2 结果文件")
    sys.exit(1)

def load(path):
    results = {}
    with open(path) as f:
        for line in f:
            d = json.loads(line)
            # normalize prompt for matching
            p = d["prompt"].strip()
            if p.startswith("已有") or (d.get("output","").startswith("您")):
                continue
            results[p] = d
    return results

v1 = load(V1_FILE)
v2 = load(V2_FILE)

# match by prompt
common = set(v1.keys()) & set(v2.keys())
print(f"v1: {len(v1)} 条 | v2: {len(v2)} 条 | 共同: {len(common)} 条\n")

# overall stats
def stats(data, label):
    ok = sum(1 for d in data.values() if d["status"] == "ok" and d["output"] and not d["output"].startswith("您"))
    fail = len(data) - ok
    total_tk = sum(d["tokens"] for d in data.values())
    total_rounds = sum(d["rounds"] for d in data.values())
    total_dur = sum(d["duration_ms"] for d in data.values())
    ok_data = [d for d in data.values() if d["status"] == "ok" and d["output"] and not d["output"].startswith("您")]
    avg_tk = sum(d["tokens"] for d in ok_data) // len(ok_data) if ok_data else 0
    avg_rd = sum(d["rounds"] for d in ok_data) / len(ok_data) if ok_data else 0
    avg_dur = sum(d["duration_ms"] for d in ok_data) / len(ok_data) / 1000 if ok_data else 0
    print(f"=== {label} ===")
    print(f"  通过: {ok}/{len(data)} ({ok/len(data)*100:.0f}%)")
    print(f"  失败: {fail}")
    print(f"  总 token: {total_tk:,}")
    print(f"  有效平均: {avg_tk:,} tk | {avg_rd:.1f} 轮 | {avg_dur:.0f}s")
    return ok, len(data)

ok1, n1 = stats(v1, "v1 (无 hint)")
print()
ok2, n2 = stats(v2, "v2 (有 hint)")

print(f"\n=== 对比（共同 {len(common)} 条）===")
print(f"{'指标':12s} {'v1':>10s} {'v2':>10s} {'变化':>10s}")
print("-" * 45)

# per-prompt comparison
improved = degraded = unchanged = 0
v1_only_fail = v2_only_fail = 0
token_saved = 0
rounds_saved = 0

for p in common:
    d1, d2 = v1[p], v2[p]
    s1 = d1["status"] == "ok" and d1["output"] and not d1["output"].startswith("您")
    s2 = d2["status"] == "ok" and d2["output"] and not d2["output"].startswith("您")

    if not s1 and s2:
        improved += 1
    elif s1 and not s2:
        degraded += 1
    elif s1 and s2:
        unchanged += 1
        token_saved += d1["tokens"] - d2["tokens"]
        rounds_saved += d1["rounds"] - d2["rounds"]
    else:
        unchanged += 1  # both failed

print(f"{'通过率':12s} {ok1}/{n1:>6s} {ok2}/{n2:>6s}")
print(f"{'v1失败v2成功':12s} {'':>10s} {'':>10s} {'+' + str(improved):>10s}")
print(f"{'v1成功v2失败':12s} {'':>10s} {'':>10s} {'-' + str(degraded):>10s}")
print(f"{'两次都成功':12s} {'':>10s} {'':>10s} {str(unchanged):>10s}")

if unchanged > 0 and token_saved != 0:
    both_ok = [(v1[p], v2[p]) for p in common
               if v1[p]["status"]=="ok" and v2[p]["status"]=="ok"
               and v1[p]["output"] and v2[p]["output"]
               and not v1[p]["output"].startswith("您")
               and not v2[p]["output"].startswith("您")]
    if both_ok:
        avg_tk_v1 = sum(d[0]["tokens"] for d in both_ok) // len(both_ok)
        avg_tk_v2 = sum(d[1]["tokens"] for d in both_ok) // len(both_ok)
        avg_rd_v1 = sum(d[0]["rounds"] for d in both_ok) / len(both_ok)
        avg_rd_v2 = sum(d[1]["rounds"] for d in both_ok) / len(both_ok)
        print(f"\n=== 两次都成功的 {len(both_ok)} 条对比 ===")
        print(f"  平均 token: v1={avg_tk_v1:,} → v2={avg_tk_v2:,} ({(avg_tk_v2-avg_tk_v1)/avg_tk_v1*100:+.0f}%)")
        print(f"  平均轮次:   v1={avg_rd_v1:.1f} → v2={avg_rd_v2:.1f} ({(avg_rd_v2-avg_rd_v1)/avg_rd_v1*100:+.0f}%)")

        # per-item detail
        print(f"\n=== 逐条对比（两次都成功）===")
        print(f"{'#':>3s} {'v1轮':>5s} {'v2轮':>5s} {'v1tk':>8s} {'v2tk':>8s} {'节省tk':>8s} {'题目':30s}")
        for d1, d2 in sorted(both_ok, key=lambda x: x[0]["tokens"]-x[1]["tokens"], reverse=True):
            saved = d1["tokens"] - d2["tokens"]
            pct = saved / d1["tokens"] * 100 if d1["tokens"] > 0 else 0
            print(f"#{d1['id']:2d} {d1['rounds']:5d} {d2['rounds']:5d} {d1['tokens']:8,} {d2['tokens']:8,} {saved:+8,} {d1['prompt'][:30]}...")

#!/usr/bin/env python3
"""从 labels_table.csv 抽取 L2/L3 题目并写入测试文件。"""
import csv
import random
import os

SRC = "/Users/minimax/Downloads/labels_table.csv"
DST = os.path.join(os.path.dirname(__file__), "test_prompts_L2L3.md")
N = 50

prompts = []
with open(SRC, "r") as f:
    reader = csv.reader(f)
    next(reader)  # skip header
    for row in reader:
        if len(row) >= 7 and row[6].strip():
            text = row[6].strip()
            # strip [L2]/[L3] prefix
            if text.startswith("[L"):
                text = text.split("]", 1)[1].strip()
            prompts.append({
                "category": row[0],
                "subcategory": row[1],
                "label": row[2],
                "prompt": text,
            })

random.seed(42)
# stratified sample: proportional by category
from collections import defaultdict
by_cat = defaultdict(list)
for p in prompts:
    by_cat[p["category"]].append(p)

selected = []
total = len(prompts)
for cat, items in by_cat.items():
    k = max(1, round(len(items) / total * N))
    selected.extend(random.sample(items, min(k, len(items))))

random.shuffle(selected)
selected = selected[:N]

with open(DST, "w") as f:
    f.write("# 测试集：50 条 L2/L3 创作题目\n\n")
    f.write(f"> 从 labels_table.csv 随机抽取，seed=42，按类别等比抽样。\n\n---\n\n")
    for i, p in enumerate(selected, 1):
        f.write(f"{i}. {p['prompt']}\n")

print(f"已写入 {len(selected)} 条到 {DST}")
for cat, items in by_cat.items():
    n = sum(1 for s in selected if s["category"] == cat)
    print(f"  {cat}: {n}/{len(items)}")

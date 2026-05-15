#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, re, sys

for line in open("results/guanshu_10.jsonl"):
    d = json.loads(line)
    seq = d.get("seq", "?")
    book = d["prompt"].split("\u3002")[0][12:] if "\u3002" in d["prompt"] else d["prompt"][12:30]

    if d["status"] != "ok" or not d["output"]:
        print(f"\u2717 [{seq}] \u5931\u8d25: {book}")
        print()
        continue

    out = d["output"]
    verse = []
    for l in out.split("\n"):
        l = l.strip()
        if not l:
            continue
        skip_prefixes = [
            "\u683c\u5f8b", "\u9a8c\u8bc1", "---", "##", "**\u8bf4\u660e",
            "**\u683c\u5f8b", "**\u97f5", "**\u4fee\u6539", "**\u91cd\u5b57",
            "\u81ea\u68c0", "- ", "\u97f5\u811a", "\u8bcd\u724c", "\u62bc",
            "\u901a\u8fc7", "\u68c0\u67e5", "\u6839\u636e", "\u8bf4\u660e",
        ]
        if any(l.startswith(x) for x in skip_prefixes):
            continue
        if l.startswith("**") and l.endswith("**"):
            verse.append(l.replace("**", ""))
            continue
        cn = len(re.findall(r"[\u4e00-\u9fff]", l))
        if cn >= 4 and ("\uff0c" in l or "\u3002" in l or "\u516e" in l):
            verse.append(l)

    print(f"\u2500" * 40)
    print(f"[{seq}] \u89c2\u4e66\u6709\u611f\u00b7\u81f4\u656c{book}")
    print(f"    {d['rounds']}\u8f6e | {d['tokens']//1000}K tokens | {d['duration_ms']//1000}s")
    print()
    for v in verse[:10]:
        print(f"  {v}")
    print()

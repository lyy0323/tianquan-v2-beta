#!/usr/bin/env python3
"""天权 · 诗词创作 Agent

Usage:
    python run.py                          交互模式
    python run.py "写一首咏月的七绝"        单次创作
    python run.py --verbose "..."          显示完整工具返回
    python run.py --no-color "..."         关闭颜色
"""
import sys
from agent.client import run


def main():
    verbose = "--verbose" in sys.argv
    no_color = "--no-color" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]

    if args:
        run(" ".join(args), verbose=verbose, no_color=no_color)
    else:
        print("天权 · 诗词创作 Agent")
        print("输入创作需求，输入 q 退出\n")
        while True:
            try:
                prompt = input(">>> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not prompt or prompt.lower() == "q":
                break
            run(prompt, verbose=verbose, no_color=no_color)
            print()


if __name__ == "__main__":
    main()

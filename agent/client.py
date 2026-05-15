import json
import time
import itertools
import threading
from openai import OpenAI
from . import config
from .prompt import SYSTEM_PROMPT
from .tool_defs import TOOL_DEFS
from .tools import execute_tool
from .logger import SessionLogger
from .compact import COMPACT_PROMPT


# ── key rotation ──────────────────────────────────────────

_key_cycle = itertools.cycle(config.LLM_API_KEYS)
_key_lock = threading.Lock()

def _next_key() -> str:
    with _key_lock:
        return next(_key_cycle)


# ── colors ────────────────────────────────────────────────

_NO_COLOR = False

def _c(code: str, text: str) -> str:
    if _NO_COLOR:
        return text
    return f"\033[{code}m{text}\033[0m"

def _dim(t):    return _c("2", t)
def _blue(t):   return _c("34", t)
def _green(t):  return _c("32", t)
def _bold(t):   return _c("1", t)
def _yellow(t): return _c("33", t)
def _cyan(t):   return _c("36", t)


# ── compact ───────────────────────────────────────────────

def _do_compact(client, messages, log, round_num):
    """Ask the model to summarize progress, then restart with fresh context."""
    compact_messages = messages + [{"role": "user", "content": COMPACT_PROMPT}]

    t0 = time.monotonic()
    try:
        resp = client.chat.completions.create(
            model=config.LLM_MODEL,
            messages=compact_messages,
            max_tokens=2048,
            temperature=0.3,
        )
    except Exception:
        return messages  # compact failed, keep going with original

    duration_ms = int((time.monotonic() - t0) * 1000)
    summary = resp.choices[0].message.content or ""

    usage = resp.usage
    log.log_request(
        round_num=round_num, model=config.LLM_MODEL,
        prompt_tokens=usage.prompt_tokens if usage else 0,
        completion_tokens=usage.completion_tokens if usage else 0,
        total_tokens=usage.total_tokens if usage else 0,
        finish_reason="compact", tool_calls=[], duration_ms=duration_ms,
    )

    print(_cyan(f"\n  [COMPACT] 压缩上下文 ({len(messages)} 条消息 → 3 条)"))
    for line in summary.strip().split("\n")[:8]:
        print(_cyan(f"    {line}"))
    if summary.count("\n") > 8:
        print(_cyan(f"    ..."))
    print()

    resume_content = (
        "请继续完成以下创作任务。这是之前的进度摘要：\n\n"
        + summary
        + "\n\n请根据摘要中的待办事项继续创作。"
    )
    new_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": resume_content},
    ]
    return new_messages


# ── agent loop ────────────────────────────────────────────

def run(user_prompt: str, *, verbose: bool = False, no_color: bool = False) -> dict:
    """Returns {"prompt", "output", "rounds", "tool_calls", "tokens", "duration_ms", "status"}"""
    global _NO_COLOR
    _NO_COLOR = no_color

    log = SessionLogger()
    api_key = _next_key()
    client = OpenAI(base_url=config.LLM_BASE_URL, api_key=api_key)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    total_tokens = 0
    tool_call_count = 0
    session_start = time.monotonic()
    rounds_since_compact = 0

    print(_dim(f"\n{'─'*60}"))
    print(_dim(f"模型: {config.LLM_MODEL}  工具: {len(TOOL_DEFS)} 个  key: ...{api_key[-6:]}"))
    print(_dim(f"{'─'*60}\n"))

    for round_num in range(1, config.MAX_ROUNDS + 1):
        # compact check
        if rounds_since_compact >= config.COMPACT_EVERY and tool_call_count > 0:
            messages = _do_compact(client, messages, log, round_num)
            rounds_since_compact = 0

        t0 = time.monotonic()
        try:
            resp = client.chat.completions.create(
                model=config.LLM_MODEL,
                messages=messages,
                tools=TOOL_DEFS,
                max_tokens=config.LLM_MAX_TOKENS,
                temperature=config.LLM_TEMPERATURE,
            )
        except Exception as e:
            duration_ms = int((time.monotonic() - t0) * 1000)
            log.log_request(
                round_num=round_num, model=config.LLM_MODEL,
                prompt_tokens=0, completion_tokens=0, total_tokens=0,
                finish_reason="error", tool_calls=[], duration_ms=duration_ms,
                user_prompt=user_prompt if round_num == 1 else None,
                error=e,
            )
            print(_yellow(f"\n[API 错误] {e}"))
            return {
                "prompt": user_prompt, "output": "",
                "rounds": round_num, "tool_calls": tool_call_count,
                "tokens": total_tokens,
                "duration_ms": int((time.monotonic() - session_start) * 1000),
                "status": f"error: {e}",
            }

        duration_ms = int((time.monotonic() - t0) * 1000)
        choice = resp.choices[0]
        msg = choice.message
        usage = resp.usage

        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        round_total = usage.total_tokens if usage else 0
        total_tokens += round_total

        tc_names = [tc.function.name for tc in (msg.tool_calls or [])]

        log.log_request(
            round_num=round_num, model=config.LLM_MODEL,
            prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
            total_tokens=round_total,
            finish_reason=choice.finish_reason,
            tool_calls=tc_names, duration_ms=duration_ms,
            user_prompt=user_prompt if round_num == 1 else None,
        )

        reasoning = getattr(msg, "reasoning_content", None)
        if not reasoning:
            prov = getattr(msg, "provider_specific_fields", None)
            if isinstance(prov, dict):
                reasoning = prov.get("reasoning_content")

        if reasoning:
            print(_dim(f"[思考 R{round_num}]"))
            for line in reasoning.strip().split("\n"):
                print(_dim(f"  {line}"))
            print()

        if msg.tool_calls:
            assistant_msg = {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name,
                                  "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls
                ],
            }
            messages.append(assistant_msg)

            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}

                tool_call_count += 1
                rounds_since_compact += 1
                args_short = json.dumps(args, ensure_ascii=False)
                if len(args_short) > 80:
                    args_short = args_short[:77] + "..."
                print(_blue(f"  [{name}] {args_short}"))

                result = execute_tool(name, args)

                result_short = result
                if len(result_short) > 120 and not verbose:
                    result_short = result_short[:117] + "..."
                print(_green(f"  → {result_short}"))
                print()

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

            continue

        # no tool calls → final answer
        final = msg.content or ""

        if final.strip():
            print(_dim("─" * 60))
            print(_bold(final.strip()))
            print(_dim("─" * 60))

        total_duration_ms = int((time.monotonic() - session_start) * 1000)
        log.log_session_summary(
            total_rounds=round_num, total_tool_calls=tool_call_count,
            total_tokens=total_tokens, total_duration_ms=total_duration_ms,
            user_prompt=user_prompt,
        )

        print(_dim(f"\n[完成] {round_num} 轮对话, {tool_call_count} 次工具调用, ~{total_tokens} tokens, {total_duration_ms/1000:.1f}s"))
        return {
            "prompt": user_prompt, "output": final.strip(),
            "rounds": round_num, "tool_calls": tool_call_count,
            "tokens": total_tokens, "duration_ms": total_duration_ms,
            "status": "ok",
        }

    total_duration_ms = int((time.monotonic() - session_start) * 1000)
    log.log_session_summary(
        total_rounds=config.MAX_ROUNDS, total_tool_calls=tool_call_count,
        total_tokens=total_tokens, total_duration_ms=total_duration_ms,
        user_prompt=user_prompt,
    )
    print(_yellow(f"\n[警告] 达到最大轮数 {config.MAX_ROUNDS}，强制退出"))
    return {
        "prompt": user_prompt, "output": "",
        "rounds": config.MAX_ROUNDS, "tool_calls": tool_call_count,
        "tokens": total_tokens, "duration_ms": total_duration_ms,
        "status": "max_rounds",
    }

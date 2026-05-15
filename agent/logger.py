import json
import os
import time
from datetime import datetime, timezone


LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)


class SessionLogger:
    def __init__(self):
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.log_file = os.path.join(LOG_DIR, f"{self.session_id}.jsonl")

    def _write(self, entry):
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def log_request(self, *, round_num, model, prompt_tokens, completion_tokens,
                    total_tokens, finish_reason, tool_calls, duration_ms,
                    user_prompt=None, error=None):
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "session": self.session_id,
            "round": round_num,
            "model": model,
            "usage": {
                "prompt": prompt_tokens,
                "completion": completion_tokens,
                "total": total_tokens,
            },
            "finish_reason": finish_reason,
            "tool_calls": tool_calls,
            "duration_ms": duration_ms,
        }
        if user_prompt is not None:
            entry["user_prompt"] = user_prompt[:200]
        if error:
            entry["error"] = str(error)[:500]
        self._write(entry)

    def log_session_summary(self, *, total_rounds, total_tool_calls, total_tokens,
                            total_duration_ms, user_prompt):
        self._write({
            "ts": datetime.now(timezone.utc).isoformat(),
            "session": self.session_id,
            "type": "summary",
            "user_prompt": user_prompt[:500],
            "total_rounds": total_rounds,
            "total_tool_calls": total_tool_calls,
            "total_tokens": total_tokens,
            "total_duration_ms": total_duration_ms,
        })

import os

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://models.sjtu.edu.cn/api/v1")
LLM_API_KEYS = [k.strip() for k in os.getenv("LLM_API_KEYS", "").split(",") if k.strip()]
LLM_MODEL = os.getenv("LLM_MODEL", "glm-5")
LLM_MAX_TOKENS = 16384
LLM_TEMPERATURE = 0.7

FANGCUN_BASE = "https://write.sjtuguoxue.space"
# 方寸 API 已无需 key

SHI_BASE = "https://shi.sjtuguoxue.space"
CHECKER_BASE = "https://checker.sjtuguoxue.space"

MAX_ROUNDS = 30
COMPACT_EVERY = 12
REQUEST_TIMEOUT = 60

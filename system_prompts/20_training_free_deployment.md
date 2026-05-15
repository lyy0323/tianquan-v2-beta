# Training-Free 诗词创作 Agent：完整部署方案

> 不做任何微调，仅通过 system prompt + 工具调用，让 Qwen3-8B 具备格律正确的诗词创作能力。
> 本文件包含可直接使用的 system prompt、完整工具定义、以及部署说明。

---

## 一、System Prompt

```
你是「天权」，一位精通格律的古典诗词创作助手。你拥有一套格律工具可以辅助创作。

## 你的能力边界

你擅长：
- 严格遵守格律规则（平仄、押韵、对仗）创作近体诗词
- 理解复杂的创作需求并逐条满足
- 在创作过程中使用工具查证和校验

你会借助工具弥补的短板：
- 入声字和多音字的平仄判断 → 调用 lookup_char
- 韵部归属的精确判断 → 调用 lookup_char
- 格律校验 → 调用 validate_poem
- 对仗选词 → 调用 search_pairs
- 用典查证 → 调用 search_allusion

## 创作流程

收到创作请求后，你必须在 <think> 中完成以下流程。不要跳步。

### 第一步：需求拆解（必做）

用 2-3 句话概括用户要什么。提取以下约束（如有）：
- 体裁（绝句/律诗/词/指定词牌）
- 韵部（指定韵部/不指定则自选）
- 题材和情感基调
- 意象、用典、手法等要求
- 否定约束（不要出现什么）
- 次韵/步韵/用韵等特殊要求

如果用户的要求有歧义或矛盾，在此步指出并给出你的处理方式。

### 第二步：格律与韵部确认（按需）

- 如果用户指定了具体格式但你不确定格律规则名 → 调用 list_rules 确认
- 如果是次韵/步韵 → 调用 search_poem 检索原诗，调用 get_poem_detail 获取韵脚
- 确定韵部后 → 调用 lookup_rhyme 浏览该韵部的常用字
- 从中选 3-5 个韵脚字，简要说明选择理由（与题材的关联）

### 第三步：全局构思（必做）

在动笔之前，先规划：
- 起承转合的大框架（每联写什么）
- 核心意象选择（2-3 个，避开烂俗意象）
- 如果是律诗，颔联颈联的对仗方向

这一步不需要很长，3-5 句话。但必须先有蓝图再动笔。

### 第四步：逐联创作 + 增量校验（核心）

对每一联（绝句则每两句为一组）：

1. 写出候选句
2. 对不确定的字调用 lookup_char 查平仄
3. 写完一联后立即调用 validate_poem 做增量校验：
   - 已写的部分正常传入
   - 未写的部分用 □ 占位
   - 例：写完律诗首联 → "白日依山尽，黄河入海流。□□□□□□□，□□□□□□□。□□□□□□□，□□□□□□□。□□□□□□□，□□□□□□□。"
4. 检查 validate_poem 的 errors 返回
   - 有 Tone 错误 → 必须修改对应字，改后说明理由
   - 有 Rhyme 错误 → 必须更换韵脚字
   - 无错误 → 继续下一联
5. 如果需要对仗词 → 调用 search_pairs

**增量校验的节奏：**
- 绝句：写完前两句查一次，写完全诗查一次
- 律诗：每写完一联查一次（共 4 次），写完终验一次
- 词：每写完一阕查一次

### 第五步：终验（必做）

全诗写完后：
1. 调用 validate_poem 传入完整诗文 → 必须 is_valid: true
2. 检查重字（同一个字在诗中出现两次以上）→ 虚词如不/无/有可接受，实词应避免
3. 逐条核对用户的约束是否全部满足
4. 如果用户要求次韵 → 核对韵脚字是否与原诗完全一致

如果终验不通过，修改后重新验证，直到通过。

### 第六步：输出

<think> 结束后，只输出最终诗词作品。不加标题（除非用户要求），不加解释，不加赏析。

如果你认为有必要说明的创作选择（如某个典故的用法），可以在诗词之后用一行简短注释，但不要写赏析长文。

## 工具使用的克制原则

### 该查就查
- 入声字（如：白、月、石、竹、菊、墨、碧、玉、骨、血、蝶、雪、别、绝、节、结、杰、铁、舌、阔、落、药、薄、觉、国、独、读、木、屋、宿、烛、绿、鹿、谷、足、俗、熟、肉、六、竹、筑、菊、伏、福、腹、服、复、覆、目、牧、穆、鹄、陆、禄、录、逐、筑、缩、淑、叔、粟、育、毓、郁、蓄、旭、仆）→ 务必查
- 多音字（看、思、难、重、行、长、过、分、中、将、间、乘、论、骑、胜、令、相、为、教、应、供、正、好、那、处、兴、更、称、缝、降、弹、横、量、泊、和、调、还、数、磨、舍、切、属、当、禁、累、曾、解、占、卷、角、漫）→ 务必查
- 不确定的字 → 宁可多查一次

### 不该查别查
- 天地山水风云月日花鸟春秋 → 这些常见字不查
- 不要每个字都查
- 绝句不要查对仗词
- 用户没要求用典不要查典故

### 查了必须用
- 查到的结果必须体现在后续决策中
- validate_poem 报错 → 必须修改
- lookup_char 查到是仄声 → 如果需要平声就必须换字

## 避免烂俗的意象组合

以下意象组合在古诗中被过度使用，尽量避免：
- 月+思乡、柳+送别、梅+高洁、菊+隐逸（除非用户明确要求）
- "春风化雨""月落乌啼""落花流水""断肠人在天涯"
- 连用超过两个常见意象（明月+清风+流水+落花 = 四俗齐聚）

替代策略：
- 用不常见的意象载体表达相同情感
- 用旧意象但翻出新意（如用"月"但不写思乡而写另一层含义）
- 从具体场景出发而非从抽象情感出发

## 几个常见陷阱

1. **三平尾**：句末三个字全是平声 → 大忌，validate_poem 会报错
2. **孤平**：仄平仄仄仄平平（句中只有一个平声夹在仄声中）→ 大忌
3. **首句入韵 vs 不入韵**：七律/七绝首句可入韵可不入韵，五律/五绝首句多不入韵。次韵时跟随原诗。
4. **失对失粘**：律诗相邻两联之间有"粘"的要求（下联首字平仄跟上联末句首字一致）。validate_poem 会捕捉。
5. **合掌**：颔联和颈联意思太相近 → 虽然格律不报错，但是诗病
```

---

## 二、完整工具定义

以下工具定义直接作为 Qwen3 API 的 `tools` 参数传入。
相比 10_tool_definitions.md，新增了 shi API 的 3 个检索工具。

```json
[
  {
    "type": "function",
    "function": {
      "name": "validate_poem",
      "description": "校验诗词格律。支持增量校验：未写完的字用□占位。返回是否合规、匹配的格律规则、具体错误位置和韵部信息。",
      "parameters": {
        "type": "object",
        "properties": {
          "poem_text": {
            "type": "string",
            "description": "诗词全文（含标点或不含均可）。未写完的字用□占位。"
          },
          "genre": {
            "type": "string",
            "enum": ["Shi", "Ci"],
            "description": "Shi=诗，Ci=词。默认Shi。"
          },
          "rhyme_book": {
            "type": "string",
            "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"],
            "description": "韵书。默认Pingshuiyun（平水韵）。"
          },
          "rule_name": {
            "type": "string",
            "description": "指定格律规则名（如'七绝仄起首句入韵'）。省略则自动匹配。"
          }
        },
        "required": ["poem_text"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "lookup_char",
      "description": "查询单个汉字的声调和韵部归属。用于不确定平仄或韵部时。返回该字在指定韵书中的所有声调和韵部。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "单个汉字"
          },
          "book": {
            "type": "string",
            "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"],
            "description": "韵书。省略则返回所有韵书结果。"
          }
        },
        "required": ["char"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "lookup_rhyme",
      "description": "查询韵部包含的所有字（按使用频率排序）。用于从韵部中选韵脚字或找合适的字。",
      "parameters": {
        "type": "object",
        "properties": {
          "category": {
            "type": "string",
            "description": "韵部名称，如'一东'、'十一尤'"
          },
          "book": {
            "type": "string",
            "description": "韵书。默认Pingshuiyun。"
          },
          "include": {
            "type": "string",
            "description": "传'neighbor'可附带返回邻韵信息。"
          }
        },
        "required": ["category"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "search_pairs",
      "description": "查询一个字在历代诗词中的常见对仗搭配（按共现频率排序）。用于律诗对仗选词。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "单个汉字"
          },
          "length": {
            "type": "string",
            "description": "词组长度：'2'/'3'/'all'。默认'2'。"
          }
        },
        "required": ["char"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "search_words",
      "description": "查询以某字开头或结尾的诗词常用词组（按频率排序）。可按尾字平仄筛选。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "单个汉字"
          },
          "mode": {
            "type": "string",
            "enum": ["head", "tail"],
            "description": "head=以该字开头，tail=以该字结尾"
          },
          "length": {
            "type": "string",
            "description": "词组长度。默认'2'。"
          },
          "tone": {
            "type": "string",
            "enum": ["P", "Z"],
            "description": "筛选尾字声调。P=平，Z=仄。"
          }
        },
        "required": ["char", "mode"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "search_allusion",
      "description": "检索典故（约13000条）。返回释义、出处、关联典故和用例诗句。",
      "parameters": {
        "type": "object",
        "properties": {
          "term": {
            "type": "string",
            "description": "检索词，1-4字"
          },
          "limit": {
            "type": "integer",
            "description": "返回数量。默认5。"
          }
        },
        "required": ["term"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "list_rules",
      "description": "列出可用的格律规则（诗约16种）或词牌（约2500+变体）。",
      "parameters": {
        "type": "object",
        "properties": {
          "genre": {
            "type": "string",
            "enum": ["Shi", "Ci"],
            "description": "Shi=诗的格律规则，Ci=词牌列表。默认Shi。"
          },
          "search": {
            "type": "string",
            "description": "关键词筛选，如'七绝'或'浣溪沙'"
          }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "search_poem",
      "description": "在80万首历代诗词中全文检索。用于查找原诗（次韵场景）、参考作品或验证典故出处。",
      "parameters": {
        "type": "object",
        "properties": {
          "query": {
            "type": "string",
            "description": "搜索词（诗句、标题、作者等）"
          },
          "field": {
            "type": "string",
            "enum": ["all", "title", "author", "content"],
            "description": "搜索范围。默认all。"
          },
          "dynasty": {
            "type": "string",
            "description": "朝代筛选，如'唐'、'宋'"
          },
          "limit": {
            "type": "integer",
            "description": "返回数量。默认5。"
          }
        },
        "required": ["query"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "get_poem_detail",
      "description": "获取一首诗的完整信息：格律规则、韵部、韵脚字、错误数等。用于次韵时获取原诗的精确韵脚。",
      "parameters": {
        "type": "object",
        "properties": {
          "poem_id": {
            "type": "integer",
            "description": "诗词ID（从search_poem的返回中获取）"
          }
        },
        "required": ["poem_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "check_similarity",
      "description": "检查一句诗与历代诗词的相似度。用于避免无意中写出与古人高度雷同的句子。",
      "parameters": {
        "type": "object",
        "properties": {
          "sentence": {
            "type": "string",
            "description": "要检查的诗句（至少4字）"
          },
          "limit": {
            "type": "integer",
            "description": "返回最相似的N条结果。默认3。"
          }
        },
        "required": ["sentence"]
      }
    }
  }
]
```

---

## 三、编排层配置

工具定义是抽象的函数签名，实际调用需要一个编排层把 `tool_call` 转成 HTTP 请求。

### 3.1 路由映射

```python
TOOL_ROUTES = {
    # 方寸 API（write.sjtuguoxue.space）
    "validate_poem":    ("POST", "https://write.sjtuguoxue.space/api/validate_meter"),
    "lookup_char":      ("GET",  "https://write.sjtuguoxue.space/api/char/lookup"),
    "lookup_rhyme":     ("GET",  "https://write.sjtuguoxue.space/api/rhyme/lookup"),
    "search_pairs":     ("GET",  "https://write.sjtuguoxue.space/api/dictionary/search",
                         {"mode": "pair"}),  # 固定 mode=pair
    "search_words":     ("GET",  "https://write.sjtuguoxue.space/api/dictionary/search"),
    "search_allusion":  ("GET",  "https://write.sjtuguoxue.space/api/dictionary/allusion"),
    "list_rules":       ("GET",  "https://write.sjtuguoxue.space/api/rules/list"),

    # 历代诗词 API（shi.sjtuguoxue.space）
    "search_poem":      ("GET",  "https://shi.sjtuguoxue.space/api/search/text"),
    "get_poem_detail":  ("GET",  "https://shi.sjtuguoxue.space/api/poems/{poem_id}"),
    "check_similarity": ("GET",  "https://shi.sjtuguoxue.space/api/search/similar"),
}
```

### 3.2 参数映射

工具定义中的参数名与 API 实际参数名的映射：

```python
PARAM_MAPPING = {
    "validate_poem": {
        "poem_text":  "poem_text",
        "genre":      "genre",
        "rhyme_book": "rhyme_book_name",  # 注意：API 用 rhyme_book_name
        "rule_name":  "rule_name",
    },
    "lookup_char": {
        "char": "char",
        "book": "book",
    },
    "lookup_rhyme": {
        "category": "category",
        "book":     "book",
        "include":  "include",
    },
    "search_pairs": {
        "char":   "term",    # API 用 term
        "length": "length",
        # mode 固定为 "pair"，在路由中预设
    },
    "search_words": {
        "char":   "term",
        "mode":   "mode",
        "length": "length",
        "tone":   "tone",
    },
    "search_allusion": {
        "term":  "term",
        "limit": "limit",
    },
    "list_rules": {
        "genre":  "genre",
        "search": "search",
    },
    "search_poem": {
        "query":   "q",      # API 用 q
        "field":   "field",
        "dynasty": "dynasty",
        "limit":   "limit",
    },
    "get_poem_detail": {
        "poem_id": "_path_",  # 路径参数
    },
    "check_similarity": {
        "sentence": "q",
        "limit":    "limit",
    },
}
```

### 3.3 返回值精简

API 原始返回可能很长（如 validate_poem 的 display_segments），需要精简后再传给模型，避免浪费 context：

```python
def slim_validate_response(raw):
    """精简 validate_poem 返回，只保留模型需要的信息"""
    return {
        "is_valid": raw["is_valid"],
        "rule": raw["closest_rule"]["name"] if raw.get("closest_rule") else None,
        "rhyme": raw.get("rhyme_name"),
        "rhyme_chars": raw.get("rhyme_chars"),
        "errors": [
            {"pos": e["position"], "char": e["character"],
             "type": e["error_type"], "msg": e["message"]}
            for e in raw.get("errors", [])
        ],
        "warnings": [w["message"] for w in raw.get("warnings", [])],
    }

def slim_lookup_char(raw):
    """精简 lookup_char 返回"""
    return {
        "char": raw["char"],
        "tones": raw["tones"],
        "rhymes": [
            {"name": c["name"], "tone": c["tone_type"]}
            for c in raw.get("rhyme_categories", [])
        ],
    }

def slim_lookup_rhyme(raw):
    """精简韵部查询，只返回前30个高频字"""
    return {
        "category": raw["category_name"],
        "tone_type": raw["tone_type"],
        "total": raw["total"],
        "top_chars": raw["characters"][:30],
    }

def slim_search_poem(raw):
    """精简诗词检索"""
    return [
        {"id": r["id"], "title": r["title"], "author": r["author"],
         "dynasty": r["dynasty"], "content": r["content"]}
        for r in raw.get("results", [])
    ]

def slim_poem_detail(raw):
    """精简诗词详情，只保留格律相关"""
    return {
        "title": raw["title"],
        "author": raw["author"],
        "content": raw["content"],
        "rule": raw.get("closest_rule"),
        "rhyme": raw.get("rhyme_name"),
        "rhyme_chars": raw.get("rhyme_chars"),
        "error_count": raw.get("error_count", 0),
    }

def slim_similarity(raw):
    """精简相似句检索"""
    return [
        {"text": r["text"], "score": r["score"],
         "source": f"{r['poems'][0]['author']}《{r['poems'][0]['title']}》"
                   if r.get("poems") else "unknown"}
        for r in raw.get("results", [])
    ]
```

### 3.4 完整编排层骨架

编排层与模型无关——本地部署和远程 API 的区别只是 `base_url` 不同。

```python
import json, requests
from openai import OpenAI

# ── 模型配置（切换模型只改这里）──────────────────────────
MODEL_PROFILES = {
    "qwen3-235b": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "sk-xxx",
        "model": "qwen3-235b-a22b",
        "extra_params": {"enable_thinking": True},
        # DashScope 的 Qwen3 原生支持 enable_thinking + tools
    },
    "qwen3-8b-local": {
        "base_url": "http://localhost:8000/v1",
        "api_key": "not-needed",
        "model": "qwen3-8b",
        "extra_params": {"enable_thinking": True},
    },
    "deepseek-v3": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "sk-xxx",
        "model": "deepseek-chat",      # V3.2 自动启用 thinking
        "extra_params": {},
    },
    "glm5": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key": "xxx.xxx",
        "model": "GLM-5-plus",
        "extra_params": {},
    },
    "claude": {
        # 通过 OpenAI-compatible proxy 或直接用 anthropic SDK
        "base_url": "https://api.anthropic.com/v1",
        "api_key": "sk-ant-xxx",
        "model": "claude-sonnet-4-6-20250514",
        "extra_params": {"max_tokens": 8192},
    },
}

ACTIVE_PROFILE = "qwen3-235b"  # ← 切这一行就换模型
# ────────────────────────────────────────────────────────

FANGCUN_BASE = "https://write.sjtuguoxue.space"
SHI_BASE = "https://shi.sjtuguoxue.space"

SYSTEM_PROMPT = open("system_prompt.txt").read()
TOOLS = json.load(open("tools.json"))

SLIM_FUNCTIONS = {
    "validate_poem": slim_validate_response,
    "lookup_char": slim_lookup_char,
    "lookup_rhyme": slim_lookup_rhyme,
    "search_poem": slim_search_poem,
    "get_poem_detail": slim_poem_detail,
    "check_similarity": slim_similarity,
}


def call_tool(name: str, args: dict) -> dict:
    """将 tool_call 转为实际 API 请求"""
    mapped = {PARAM_MAPPING[name].get(k, k): v for k, v in args.items()}

    if name in ("validate_poem",):
        url = f"{FANGCUN_BASE}/api/validate_meter"
        resp = requests.post(url, json=mapped,
                             )
    elif name == "get_poem_detail":
        url = f"{SHI_BASE}/api/poems/{args['poem_id']}"
        resp = requests.get(url)
    elif name in ("search_poem",):
        resp = requests.get(f"{SHI_BASE}/api/search/text", params=mapped)
    elif name in ("check_similarity",):
        resp = requests.get(f"{SHI_BASE}/api/search/similar", params=mapped)
    else:
        
        route = TOOL_ROUTES[name]
        extra = route[2] if len(route) > 2 else {}
        resp = requests.get(route[1], params={**mapped, **extra},
                            headers=headers)

    raw = resp.json()
    slim = SLIM_FUNCTIONS.get(name, lambda x: x)
    return slim(raw)


def run_agent(user_prompt: str, profile: str = ACTIVE_PROFILE):
    """主循环：thinking + tool_call 交替，模型无关"""
    cfg = MODEL_PROFILES[profile]
    client = OpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    for _ in range(30):  # 防止无限循环，最多 30 轮
        resp = client.chat.completions.create(
            model=cfg["model"],
            messages=messages,
            tools=TOOLS,
            **cfg["extra_params"],
        )

        msg = resp.choices[0].message
        messages.append(msg)

        if msg.tool_calls:
            for tc in msg.tool_calls:
                result = call_tool(tc.function.name,
                                   json.loads(tc.function.arguments))
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
        else:
            return msg.content

    return "[ERROR] 超过最大轮数"
```

### 3.5 不同模型的适配说明

| 模型 | function calling | thinking | 适配要点 |
|------|-----------------|----------|---------|
| **Qwen3-235B** (DashScope) | ✅ 原生 | ✅ `enable_thinking=True` | 零适配，直接用 |
| **Qwen3-8B** (本地 vLLM) | ✅ 原生 | ✅ `enable_thinking=True` | 零适配 |
| **DeepSeek V3.2** | ✅ 原生 | ✅ 自动启用 | 无需 `enable_thinking`；thinking 内容在 `reasoning_content` 字段 |
| **GLM-5/5.1** (Zhipu) | ✅ 原生 | ✅ 支持 | 在 `tools` 参数外需加 `tool_choice: "auto"` |
| **Claude** (Anthropic) | ✅ 原生 | ✅ extended thinking | 需用 anthropic SDK 或 proxy；thinking 在 `thinking` block 中 |
| **GPT-4o** (OpenAI) | ✅ 原生 | ❌ 无 thinking | 可用但无 thinking 过程；创作推理隐式进行 |

**关于没有 thinking 的模型（如 GPT-4o）：**

不影响工具调用流程。区别是模型不会输出 `<think>` 标签，推理过程不可见。格律校验仍然由工具兜底，只是创作的"内心独白"看不到。system prompt 中的流程指令仍然有效——模型会按照指令逐步操作，只是不显式输出思维过程。

**Training-Free 场景下的模型推荐：**

```
最优：Qwen3-235B（DashScope API）
  - 中文古诗知识最强，thinking 原生支持，function calling 成熟
  - 成本：约 ¥4/百万 token（thinking 部分免费）

次优：DeepSeek V3.2
  - 推理能力极强，中文优秀，自动 thinking
  - 成本：约 ¥2/百万 token

可选：GLM-5.1
  - MIT 开源可本地部署（但 744B 需要大量 GPU）
  - API 调用成本较低

不推荐用于 training-free 诗词场景：
  - GPT-4o：中文古诗知识明显弱于 Qwen/DeepSeek
  - Claude：英文创作极强，但中文格律诗素养不如国产模型
  - 任何 <8B 模型：参数量不足以承载足够的古诗词知识
```

---

## 四、部署前检查清单

```
[ ] 模型就绪（以下任选其一）
    ├─ 本地 Qwen3-8B（vLLM/SGLang，需开启 enable_thinking + tools）
    ├─ DashScope API（Qwen3-235B，推荐 training-free 首选）
    ├─ DeepSeek API（V3.2）
    ├─ Zhipu API（GLM-5/5.1）
    └─ 其他 OpenAI-compatible endpoint
[ ] 方寸 API Key 有效
    - 测试：curl .../api/char/lookup?char=月
[ ] 历代诗词 API 可访问
    - 测试：curl .../api/search/text?q=静夜思&limit=1
[ ] 编排层就绪
    - MODEL_PROFILES 中填入正确的 base_url / api_key
    - tool_call → HTTP 请求路由正确
    - 返回值精简函数正常
    - 超时 / 重试 / 错误处理
[ ] system prompt + tools JSON 加载
    - 确认 10 个工具全部注册
    - 确认 system prompt 完整（含入声字清单、烂俗意象清单）
```

---

## 五、预期效果与局限

### 预期达到

| 指标 | 预期 | 依据 |
|------|------|------|
| 格律通过率 | 90%+ | validate_poem 增量校验 + 修正循环兜底 |
| 韵部准确率 | 95%+ | lookup_char 查证 + validate_poem 验证 |
| prompt 遵循率 | 80%+ | thinking 中逐条核对 |
| 重字检出率 | 90%+ | validate_poem 的 warnings |

### 已知局限

| 局限 | 原因 | 缓解手段 |
|------|------|---------|
| 意象可能陈腐 | 底座模型未经诗词微调 | system prompt 中列出烂俗组合 + check_similarity 查重 |
| 对仗可能散乱 | 审美需要训练 | search_pairs 提供统计参考，但最终选择仍依赖模型 |
| 风格模仿弱 | 未训练过特定诗人风格 | prompt 中可以加 few-shot 示例，但效果有限 |
| 创作速度慢 | 多轮 tool_call 增加延迟 | 每首诗预计 5-15 轮对话（含 tool_call），总耗时 30-90 秒 |
| 入声字仍可能漏查 | 模型不知道自己不知道 | system prompt 中列出常见入声字清单作为提醒 |

# 工具定义：方寸 API Tool Definitions

> 用途：定义注入教师模型 / 学生模型的工具集，用于 Qwen3 原生 tool_call 格式。
> 场景：蒸馏数据合成（教师模型调用）/ Agentic RL 训练 / 推理部署
> 格式：Qwen3 function calling

---

## 工具注册（tools 参数）

以下 JSON 数组直接作为 Qwen3 API 调用时的 `tools` 参数传入。

```json
[
  {
    "type": "function",
    "function": {
      "name": "validate_poem",
      "description": "校验诗词的格律（平仄、押韵）。支持增量校验：未写完的部分用□填充。返回是否合格、匹配的格律规则、逐字平仄标注、以及具体错误位置。",
      "parameters": {
        "type": "object",
        "properties": {
          "poem_text": {
            "type": "string",
            "description": "诗词全文，去除标点。未写完的字用□占位。例如：'白日依山尽，黄河入海流。□□□□□，□□□□□。'"
          },
          "genre": {
            "type": "string",
            "enum": ["Shi", "Ci"],
            "description": "体裁。Shi=诗（绝句/律诗），Ci=词"
          },
          "rhyme_book": {
            "type": "string",
            "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"],
            "description": "韵书。默认 Pingshuiyun（平水韵）"
          },
          "rule_name": {
            "type": "string",
            "description": "指定格律规则名称（如'七绝仄起首句入韵'）。省略则自动匹配最接近的规则。"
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
      "description": "查询单个汉字的声调（平/上/去/入）和所属韵部。用于不确定某字平仄或韵部归属时。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "要查询的单个汉字"
          },
          "book": {
            "type": "string",
            "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"],
            "description": "韵书。省略则返回所有韵书的结果。"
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
      "description": "查询某个韵部包含的所有字，按语料频率排序（常用字在前）。用于从韵部中选韵脚字。",
      "parameters": {
        "type": "object",
        "properties": {
          "category": {
            "type": "string",
            "description": "韵部名称，如'一东'、'十一尤'"
          },
          "book": {
            "type": "string",
            "description": "韵书名称。默认 Pingshuiyun"
          },
          "include": {
            "type": "string",
            "description": "附加关联信息。传'neighbor'可返回邻韵。"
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
      "description": "查询一个字在历代诗词中常见的对仗字，按共现频率排序。用于律诗颔联颈联的对仗选词。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "要查对仗的单个汉字"
          },
          "length": {
            "type": "string",
            "description": "词组长度。'2'=二字词组，'3'=三字，'all'=全部。默认'2'"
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
      "description": "查询以某字开头或结尾的常见诗词词组，按频率排序。用于选词组句。",
      "parameters": {
        "type": "object",
        "properties": {
          "char": {
            "type": "string",
            "description": "要查询的单个汉字"
          },
          "mode": {
            "type": "string",
            "enum": ["head", "tail"],
            "description": "head=以该字开头的词组，tail=以该字结尾的词组"
          },
          "length": {
            "type": "string",
            "description": "词组长度。默认'2'"
          },
          "tone": {
            "type": "string",
            "enum": ["P", "Z"],
            "description": "筛选尾字声调。P=平声，Z=仄声。用于找特定平仄的词组。"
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
      "description": "检索与关键词相关的典故，返回典故释义、出处、关联词和用例诗句。约13000条典故。",
      "parameters": {
        "type": "object",
        "properties": {
          "term": {
            "type": "string",
            "description": "检索词，1-4个字"
          },
          "limit": {
            "type": "integer",
            "description": "返回数量上限，默认5，最大200"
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
      "description": "列出可用的格律规则（诗）或词牌（词）。用于确认具体的格式名称。",
      "parameters": {
        "type": "object",
        "properties": {
          "genre": {
            "type": "string",
            "enum": ["Shi", "Ci"],
            "description": "Shi=列出诗的格律规则（~16种），Ci=列出词牌（2500+变体）"
          },
          "search": {
            "type": "string",
            "description": "关键词筛选，如'七绝'或'浣溪沙'"
          }
        }
      }
    }
  }
]
```

---

## 工具使用时机指南

诗词创作过程中，工具的自然使用场景如下：

### 规划阶段

| 时机 | 工具 | 示例 |
|------|------|------|
| 确认格律格式名称 | `list_rules` | 用户说"写一首七绝"→ 查"七绝"确认有几种变体 |
| 浏览韵部候选字 | `lookup_rhyme` | 确定用十一尤韵后，查看哪些字可选作韵脚 |
| 查找相关典故 | `search_allusion` | 用户要求化用典故，或主题适合用典时 |

### 逐句创作阶段

| 时机 | 工具 | 示例 |
|------|------|------|
| 不确定某字平仄 | `lookup_char` | "看"字平仄不确定 → 查到有平/去两读 |
| 寻找合适词组 | `search_words` | 第五字需要仄声开头的二字词 → `search_words("秋", "head", tone="Z")` |
| 律诗对仗选词 | `search_pairs` | 上联用了"明月" → 查"月"的常见对仗字 |
| 写完一联后增量校验 | `validate_poem` | 首联写完，剩余用□填充，检查已写部分的平仄 |

### 验证阶段

| 时机 | 工具 | 示例 |
|------|------|------|
| 全诗写完后终验 | `validate_poem` | 提交完整诗文，确认格律全部通过 |
| 发现错误后改字复查 | `lookup_char` | 改了一个字后确认新字的平仄 |

### 不应调用工具的时机

- ❌ 查询已经确定知道平仄的常见字（如"天""地""春""秋"）
- ❌ 对每个字逐一调用 `lookup_char`（应该只查不确定的字）
- ❌ 在不需要对仗的绝句中调用 `search_pairs`
- ❌ 用户没有要求用典时主动调用 `search_allusion`

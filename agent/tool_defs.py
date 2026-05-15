TOOL_DEFS = [
    {
        "type": "function",
        "function": {
            "name": "validate_poem",
            "description": "校验诗词格律。支持增量校验：未写完的字用□占位。返回是否合规、匹配的格律规则、具体错误位置和韵部信息。",
            "parameters": {
                "type": "object",
                "properties": {
                    "poem_text": {"type": "string", "description": "诗词全文（含标点或不含均可）。未写完的字用□占位。"},
                    "genre": {"type": "string", "enum": ["Shi", "Ci"], "description": "Shi=诗，Ci=词。默认Shi。"},
                    "rhyme_book": {"type": "string", "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"], "description": "韵书。默认Pingshuiyun。"},
                    "rule_name": {"type": "string", "description": "指定格律规则名。省略则自动匹配。"},
                },
                "required": ["poem_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_char",
            "description": "查询单个汉字的声调和韵部归属。用于不确定平仄或韵部时。",
            "parameters": {
                "type": "object",
                "properties": {
                    "char": {"type": "string", "description": "单个汉字"},
                    "book": {"type": "string", "enum": ["Pingshuiyun", "Cilinzhengyun", "Zhonghua_Tongyun"], "description": "韵书。省略返回所有。"},
                },
                "required": ["char"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_rhyme",
            "description": "查询韵部包含的所有字（按频率排序）。用于从韵部中选韵脚字。",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "韵部名称，如'一东'"},
                    "book": {"type": "string", "description": "韵书。默认Pingshuiyun。"},
                    "include": {"type": "string", "description": "传'neighbor'返回邻韵。"},
                },
                "required": ["category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_pairs",
            "description": "查询一个字在历代诗词中的常见对仗搭配。用于律诗对仗选词。",
            "parameters": {
                "type": "object",
                "properties": {
                    "char": {"type": "string", "description": "单个汉字"},
                    "length": {"type": "string", "description": "词组长度：'2'/'3'/'all'。默认'2'。"},
                },
                "required": ["char"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_words",
            "description": "查询以某字开头或结尾的诗词常用词组。可按尾字平仄筛选。",
            "parameters": {
                "type": "object",
                "properties": {
                    "char": {"type": "string", "description": "单个汉字"},
                    "mode": {"type": "string", "enum": ["head", "tail"], "description": "head=开头，tail=结尾"},
                    "length": {"type": "string", "description": "词组长度。默认'2'。"},
                    "tone": {"type": "string", "enum": ["P", "Z"], "description": "筛选尾字声调。P=平，Z=仄。"},
                },
                "required": ["char", "mode"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_allusion",
            "description": "检索典故（约13000条）。返回释义、出处、关联典故和用例诗句。",
            "parameters": {
                "type": "object",
                "properties": {
                    "term": {"type": "string", "description": "检索词，1-4字"},
                    "limit": {"type": "integer", "description": "返回数量。默认5。"},
                },
                "required": ["term"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_rules",
            "description": "列出可用的格律规则（诗约16种）或词牌（约2500+变体）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "genre": {"type": "string", "enum": ["Shi", "Ci"], "description": "Shi=诗，Ci=词牌。默认Shi。"},
                    "search": {"type": "string", "description": "关键词筛选"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_poem",
            "description": "在80万首历代诗词中全文检索。用于查找原诗（次韵场景）、参考作品或验证典故出处。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索词"},
                    "field": {"type": "string", "enum": ["all", "title", "author", "content"], "description": "搜索范围。默认all。"},
                    "dynasty": {"type": "string", "description": "朝代筛选"},
                    "limit": {"type": "integer", "description": "返回数量。默认5。"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_poem_detail",
            "description": "获取一首诗的完整信息：格律规则、韵部、韵脚字、错误数等。用于次韵时获取原诗精确韵脚。",
            "parameters": {
                "type": "object",
                "properties": {
                    "poem_id": {"type": "integer", "description": "诗词ID（从search_poem获取）"},
                },
                "required": ["poem_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_similarity",
            "description": "检查一句诗与历代诗词的相似度。用于避免与古人高度雷同。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sentence": {"type": "string", "description": "要检查的诗句（至少4字）"},
                    "limit": {"type": "integer", "description": "返回最相似N条。默认3。"},
                },
                "required": ["sentence"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_template",
            "description": "获取词牌或诗体的完整格律模板：按韵组展示平仄格式和字数。写词之前必须先调用此工具获取词谱结构。",
            "parameters": {
                "type": "object",
                "properties": {
                    "rule_name": {"type": "string", "description": "格律规则名（从 list_rules 获取），如'沁园春_钦谱_格一'、'浣溪沙_钦谱_格一'"},
                },
                "required": ["rule_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_chars",
            "description": "数一个句子或段落有多少个汉字。用于检查填词时某韵组的字数是否正确。不要自己数——调用这个工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要数字数的文本"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_examples",
            "description": "获取某个格律规则（词牌/诗体）下的古人范例作品。用于写词前感受该词牌的语感节奏和句读断法。在调用 get_template 获取词谱后，紧接着调用此工具查看范例。",
            "parameters": {
                "type": "object",
                "properties": {
                    "rule_name": {"type": "string", "description": "格律规则名（与 get_template 相同），如'水调歌头_龙谱_格一'"},
                    "limit": {"type": "integer", "description": "返回范例数量。默认3。"},
                },
                "required": ["rule_name"],
            },
        },
    },
]

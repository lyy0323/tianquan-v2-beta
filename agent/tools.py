import json
import requests
from . import config


def execute_tool(name: str, arguments: dict) -> str:
    try:
        raw = _dispatch(name, arguments)
        slim = _SLIMMERS.get(name, lambda x: x)(raw)
        return json.dumps(slim, ensure_ascii=False)
    except requests.Timeout:
        return json.dumps({"error": f"{name} 请求超时"}, ensure_ascii=False)
    except requests.RequestException as e:
        return json.dumps({"error": f"{name} 请求失败: {e}"}, ensure_ascii=False)
    except (KeyError, json.JSONDecodeError) as e:
        return json.dumps({"error": f"{name} 返回解析失败: {e}"}, ensure_ascii=False)


def _fangcun_get(path: str, params: dict) -> dict:
    r = requests.get(
        f"{config.FANGCUN_BASE}{path}",
        params=params,
        timeout=config.REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def _fangcun_post(path: str, body: dict) -> dict:
    r = requests.post(
        f"{config.FANGCUN_BASE}{path}",
        json=body,
        timeout=config.REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def _shi_get(path: str, params: dict = None) -> dict:
    r = requests.get(
        f"{config.SHI_BASE}{path}",
        params=params,
        timeout=config.REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def _checker_get(path: str, params: dict = None) -> dict:
    r = requests.get(
        f"{config.CHECKER_BASE}{path}",
        params=params,
        timeout=config.REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


# ── dispatch ──────────────────────────────────────────────

def _dispatch(name: str, args: dict) -> dict:
    if name == "count_chars":
        import re
        text = args.get("text", "")
        chars = re.findall(r'[\u4e00-\u9fff\u25a1]', text)
        return {"text": text, "char_count": len(chars)}

    if name == "get_template":
        return _get_template(args["rule_name"])

    if name == "validate_poem":
        import re
        raw_text = args["poem_text"]
        cleaned = re.sub(r'[^\u4e00-\u9fff\u25a1]', '', raw_text)
        body = {"poem_text": cleaned}
        if "genre" in args:
            body["genre"] = args["genre"]
        if "rhyme_book" in args:
            body["rhyme_book_name"] = args["rhyme_book"]
        if "rule_name" in args:
            body["rule_name"] = args["rule_name"]
        resp = _fangcun_post("/api/validate_meter", body)
        resp["_poem_text"] = cleaned
        return resp

    if name == "lookup_char":
        p = {"char": args["char"]}
        if "book" in args:
            p["book"] = args["book"]
        return _fangcun_get("/api/char/lookup", p)

    if name == "lookup_rhyme":
        p = {"category": args["category"]}
        if "book" in args:
            p["book"] = args["book"]
        if "include" in args:
            p["include"] = args["include"]
        return _fangcun_get("/api/rhyme/lookup", p)

    if name == "search_pairs":
        p = {"term": args["char"], "mode": "pair"}
        if "length" in args:
            p["length"] = args["length"]
        return _fangcun_get("/api/dictionary/search", p)

    if name == "search_words":
        p = {"term": args["char"], "mode": args["mode"]}
        if "length" in args:
            p["length"] = args["length"]
        if "tone" in args:
            p["tone"] = args["tone"]
        return _fangcun_get("/api/dictionary/search", p)

    if name == "search_allusion":
        p = {"term": args["term"]}
        if "limit" in args:
            p["limit"] = args["limit"]
        return _fangcun_get("/api/dictionary/allusion", p)

    if name == "list_rules":
        p = {}
        if "genre" in args:
            p["genre"] = args["genre"]
        if "search" in args:
            p["search"] = args["search"]
        return _fangcun_get("/api/rules/list", p)

    if name == "search_poem":
        p = {"q": args["query"]}
        for k in ("field", "dynasty"):
            if k in args:
                p[k] = args[k]
        p["limit"] = args.get("limit", 5)
        return _shi_get("/api/search/text", p)

    if name == "get_poem_detail":
        return _shi_get(f"/api/poems/{args['poem_id']}")

    if name == "check_similarity":
        p = {"q": args["sentence"]}
        if "limit" in args:
            p["limit"] = args["limit"]
        return _shi_get("/api/search/similar", p)

    if name == "get_examples":
        p = {"rule_name": args["rule_name"]}
        p["limit"] = args.get("limit", 3)
        return _checker_get("/api/examples", p)

    return {"error": f"未知工具: {name}"}


# ── slimmers ─────────────────────────────────────────────

def _slim_validate(raw):
    import re as _re

    result = {
        "is_valid": raw["is_valid"],
        "rule": raw["closest_rule"]["name"] if raw.get("closest_rule") else None,
        "rhyme": raw.get("rhyme_name"),
        "rhyme_chars": raw.get("rhyme_chars"),
        "errors": [],
        "warnings": [w["message"] for w in raw.get("warnings", [])],
    }

    if raw["is_valid"] or not raw.get("errors"):
        return result

    poem_text = raw.get("_poem_text", "")
    errors = raw.get("errors", [])

    for e in errors:
        entry = {
            "pos": e["position"],
            "char": e["character"],
            "type": e["error_type"],
            "msg": e["message"],
        }

        try:
            if e["error_type"] == "Rhyme":
                rhyme_name = raw.get("rhyme_name")
                if not rhyme_name and raw.get("rhyme_chars"):
                    first_rhyme = raw["rhyme_chars"][0]
                    try:
                        char_info = _fangcun_get("/api/char/lookup", {
                            "char": first_rhyme, "book": "Pingshuiyun",
                        })
                        cats = char_info.get("rhyme_categories", [])
                        if isinstance(cats, list) and cats:
                            rhyme_name = cats[0].get("name")
                    except Exception:
                        pass

                if rhyme_name:
                    rhyme_data = _fangcun_get("/api/rhyme/lookup", {
                        "category": rhyme_name,
                        "book": "Pingshuiyun",
                    })
                    candidates = rhyme_data.get("characters", [])[:20]
                    entry["hint"] = f"该位置需押{rhyme_name}韵，候选字：{'、'.join(candidates)}"
                else:
                    entry["hint"] = "出韵，请更换韵脚字。"

            elif e["error_type"] == "Tone" and e["position"] >= 0 and poem_text:
                chars = _re.findall(r'[\u4e00-\u9fff]', poem_text)
                pos = e["position"]
                need_ping = "应为平" in e.get("message", "")
                tone_filter = "P" if need_ping else "Z"
                tone_label = "平" if need_ping else "仄"

                suggestions = []

                if pos > 0 and pos < len(chars):
                    prev_char = chars[pos - 1]
                    try:
                        words = _fangcun_get("/api/dictionary/search", {
                            "term": prev_char, "mode": "head",
                            "length": "2", "tone": tone_filter,
                        })
                        if isinstance(words, list):
                            suggestions.extend(
                                w[0] for w in words[:8]
                                if isinstance(w, list) and len(w) >= 1
                            )
                    except Exception:
                        pass

                if pos + 1 < len(chars):
                    next_char = chars[pos + 1]
                    try:
                        words = _fangcun_get("/api/dictionary/search", {
                            "term": next_char, "mode": "tail",
                            "length": "2", "tone": tone_filter,
                        })
                        if isinstance(words, list):
                            suggestions.extend(
                                w[0] for w in words[:8]
                                if isinstance(w, list) and len(w) >= 1
                            )
                    except Exception:
                        pass

                seen = set()
                unique = []
                for s in suggestions:
                    if s not in seen:
                        seen.add(s)
                        unique.append(s)

                if unique:
                    entry["hint"] = f"该位置需{tone_label}声字。可参考词组：{'、'.join(unique[:10])}"
                else:
                    entry["hint"] = f"该位置需{tone_label}声字，请重写整句。"

        except Exception:
            pass

        result["errors"].append(entry)

    return result


def _slim_char(raw):
    cats = raw.get("rhyme_categories", [])
    if isinstance(cats, list):
        rhymes = [{"name": c["name"], "tone": c["tone_type"]} for c in cats]
    else:
        rhymes = cats
    return {"char": raw["char"], "tones": raw["tones"], "rhymes": rhymes}


def _slim_rhyme(raw):
    chars = raw.get("characters", [])
    return {
        "category": raw.get("category_name"),
        "tone_type": raw.get("tone_type"),
        "total": raw.get("total"),
        "top_chars": chars[:30],
    }


def _slim_pairs(raw):
    if isinstance(raw, list):
        return raw[:20]
    return raw


def _slim_allusion(raw):
    if isinstance(raw, list):
        return [
            {"word": a.get("w"), "def": a.get("d"),
             "source": a.get("src"), "related_count": a.get("rc", 0)}
            for a in raw[:8]
        ]
    return raw


def _slim_search_poem(raw):
    return [
        {"id": r["id"], "title": r["title"], "author": r["author"],
         "dynasty": r["dynasty"], "content": r["content"][:200]}
        for r in raw.get("results", [])[:5]
    ]


def _slim_poem_detail(raw):
    return {
        "title": raw.get("title"),
        "author": raw.get("author"),
        "content": raw.get("content"),
        "rule": raw.get("closest_rule"),
        "rhyme": raw.get("rhyme_name"),
        "rhyme_chars": raw.get("rhyme_chars"),
        "errors": raw.get("error_count", 0),
    }


def _slim_similarity(raw):
    return [
        {"text": r["text"], "score": r["score"],
         "source": f"{r['poems'][0]['author']}《{r['poems'][0]['title']}》"
         if r.get("poems") else "?"}
        for r in raw.get("results", [])[:5]
    ]


def _slim_examples(raw):
    return {
        "rule": raw.get("rule"),
        "total": raw.get("total", 0),
        "examples": [
            {"title": r["title"], "author": r["author"],
             "dynasty": r["dynasty"], "content": r["content"][:300]}
            for r in raw.get("results", [])
        ],
    }


_SLIMMERS = {
    "validate_poem": _slim_validate,
    "lookup_char": _slim_char,
    "lookup_rhyme": _slim_rhyme,
    "search_pairs": _slim_pairs,
    "search_words": _slim_pairs,
    "search_allusion": _slim_allusion,
    "search_poem": _slim_search_poem,
    "get_poem_detail": _slim_poem_detail,
    "check_similarity": _slim_similarity,
    "get_template": lambda x: x,
    "get_examples": _slim_examples,
}


def _get_template(rule_name: str) -> dict:
    rules = _fangcun_get("/api/rules/list", {"genre": "Ci", "search": rule_name})
    if isinstance(rules, list):
        match = None
        for r in rules:
            if r["name"] == rule_name:
                match = r
                break
        if not match and rules:
            match = rules[0]
        if not match:
            rules_shi = _fangcun_get("/api/rules/list", {"genre": "Shi", "search": rule_name})
            if isinstance(rules_shi, list) and rules_shi:
                match = rules_shi[0]
        if not match:
            return {"error": f"未找到格律: {rule_name}"}
        char_count = match["char_count"]
        actual_name = match["name"]
        genre = match.get("genre", "Ci")
    else:
        return {"error": "规则查询失败"}

    raw = _fangcun_post("/api/validate_meter", {
        "poem_text": "□" * char_count,
        "genre": genre,
        "rule_name": actual_name,
    })

    display_segments = raw.get("display_segments", [])
    rhyme_positions = set(raw.get("rhyme_positions", []))

    TONE_MAP = {"P": "平", "Z": "仄", "A": "中"}

    all_items = []
    for seg in display_segments:
        for item in seg["rule_items"]:
            all_items.append(item)

    groups = []
    buf = ""
    buf_chars = 0
    for pos, item in enumerate(all_items):
        buf += TONE_MAP.get(item["tone"], "?")
        buf_chars += 1
        if item.get("comment") == "句" and pos not in rhyme_positions:
            buf += "，"
        if pos in rhyme_positions:
            buf += "△"
            groups.append({"pattern": buf, "chars": buf_chars})
            buf = ""
            buf_chars = 0
    if buf:
        groups.append({"pattern": buf, "chars": buf_chars})

    lines = []
    for i, g in enumerate(groups, 1):
        lines.append(f"韵{i}: {g['pattern']}（{g['chars']}字）")

    return {
        "rule": actual_name,
        "total_chars": char_count,
        "rhyme_count": len(rhyme_positions),
        "template": lines,
    }

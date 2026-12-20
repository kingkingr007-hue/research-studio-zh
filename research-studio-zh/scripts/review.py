"""Check explicit manuscript rules. Does not establish the truth of a citation."""

import argparse
import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from paired import digest, load


def norm(x):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", x)).replace("−", "-")


def review(cfg):
    c = load(cfg)
    warnings = []
    hits = []
    facts = {}
    papers = c.get("sources", {})
    seen = set()
    hashes = {}

    def warn(tag, at, msg):
        warnings.append(dict(rule=tag, location=at, message=msg))

    for key, doc in papers.items():
        if not doc.get("title") or not doc.get("locator") or not doc.get("source"):
            warn("source", key, "缺少题名、来源或页码与图表定位")
        if doc.get("status") != "checked":
            warn("pending", key, "待核原文")
    for rel in c["documents"]:
        p = cfg.parent / rel
        hashes[rel] = digest(p)
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        code = False
        math_start = None
        heading = ""
        for i, line in enumerate(lines, 1):
            at = f"{rel}:{i}"
            if line.lstrip().startswith(("~~~", "```")):
                code = not code
                continue
            if code:
                continue
            if line.startswith("#"):
                heading = line.lstrip("# ").strip()
            for alias, term in c.get("terms", {}).items():
                if alias in line:
                    warn("term", at, f"检查“{alias}”，建议统一为“{term}”")
            for word in c.get("flag", []):
                if word in line:
                    warn("scope", at, "核实证据范围 " + word)
            for key in re.findall(
                r"@([\w.-]+)", " ".join(re.findall(r"\[([^\]]*@[\w.-]+[^\]]*)\]", line))
            ):
                if key not in papers:
                    warn("missing", at, "未登记引文 " + key)
                seen.add(key)
            if line.count("$$") % 2:
                math_start = None if math_start else i
            for kind, label in re.findall(r"\\(label|tag)\{([^{}]+)\}", line):
                key = kind + ":" + label
                if key in facts:
                    warn("duplicate", at, "重复编号 " + key)
                facts[key] = at
            for rule in c.get("facts", []):
                if rule.get("section") and rule["section"] not in heading:
                    continue
                for m in re.finditer(rule["pattern"], line):
                    name = rule["name"]
                    value = norm(m.group(1))
                    key = "fact:" + name
                    expected = (
                        norm(str(rule["expected"])) if "expected" in rule else facts.get(key, value)
                    )
                    equal = value == expected
                    if rule.get("numeric"):
                        try:
                            a, b = Decimal(value), Decimal(expected)
                            equal = (
                                a.is_finite()
                                and b.is_finite()
                                and abs(a - b) <= Decimal(str(rule.get("tolerance", 0)))
                            )
                        except InvalidOperation:
                            equal = False
                    if not equal:
                        warn("conflict", at, f"{name} 读到 {value}，预期 {expected}")
                    facts.setdefault(key, expected)
                    hits.append({"name": name, "value": value, "at": at})
        if math_start:
            warn("formula", f"{rel}:{math_start}", "未闭合的独立公式")
        if code:
            warn("markdown", rel, "未闭合的代码段")
        filtered = re.sub(r"(?ms)^~~~.*?^~~~|^```.*?^```", "", "\n".join(lines))
        for item in c.get("formula_checks", []):
            if item.get("document", rel) != rel:
                continue
            parts = re.findall(r"\$\$(.*?)\$\$", filtered, re.S)
            selected = [norm(z) for z in parts if norm(item["anchor"]) in norm(z)]
            if not selected:
                warn("formula", rel, "缺少指定公式 " + item["anchor"])
            for block in selected:
                absent = [x for x in item["contains"] if norm(x) not in block]
                if absent:
                    warn("formula", rel, "公式 " + item["anchor"] + " 请复核 " + ", ".join(absent))
    for item in c.get("facts", []):
        if "fact:" + item["name"] not in facts:
            warn("absent", item["name"], "未读到预设字段")
    return {
        "warnings": warnings,
        "claims": hits,
        "cited": sorted(seen),
        "uncited": sorted(set(papers) - seen),
        "sha256": hashes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    result = review(a.config)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(len(result["claims"]), "个字段，", len(result["warnings"]), "处待核")
    if result["warnings"]:
        raise SystemExit(1)

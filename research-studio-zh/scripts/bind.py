"""Bind named finite numeric fields to author-approved native templates, retaining formatting."""

import argparse
import re
import tempfile
import zipfile
from pathlib import Path

from paired import finite, load, need

TOKEN = re.compile(r"\[\[rs:([A-Za-z][A-Za-z0-9_]*)\]\]")
TEXT_NODE = re.compile(r"(<(?:a|w):t\b[^>]*>)([^<]*)(</(?:a|w):t>)")


def numbers(cfg):
    spec = load(cfg)
    sources = {k: load(cfg.parent / path) for k, path in spec["data"].items()}
    values = {}
    for name, rule in spec["fields"].items():
        v = sources
        for part in rule["path"].split("/"):
            v = v[part]
        need(isinstance(v, (float, int)) and not isinstance(v, bool), f"{name} 不是数值")
        value = finite(v, name)
        if rule.get("abs"):
            value = abs(value)
        fmt = rule["format"]
        need(re.fullmatch(r"\+?\.[0-9]{1,2}[f%]", fmt), name + " 格式无效")
        values[name] = format(value, fmt)
    return values


def fill(cfg, src, dest):
    values = numbers(cfg)
    ext = src.suffix.lower()
    need(
        ext in (".docx", ".pptx", ".html", ".md", ".txt") and ext == dest.suffix.lower(),
        "需保持原格式",
    )
    need(not dest.exists(), "目标已存在，请使用新路径")
    used = set()

    def put(match):
        name = match[1]
        need(name in values, "未定义字段 " + name)
        used.add(name)
        return values[name]

    def update(text, xml):
        if xml:
            text = TEXT_NODE.sub(lambda m: m[1] + TOKEN.sub(put, m[2]) + m[3], text)
            plain = re.sub("<[^>]+>", "", text)
        else:
            text = TOKEN.sub(put, text)
            plain = text
        need("[[rs:" not in plain, "占位符跨文字片段或格式错误，请在一个文字片段内放置完整占位符")
        return text

    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        temp = Path(tmp) / dest.name
        if ext in (".docx", ".pptx"):
            with zipfile.ZipFile(src) as zin, zipfile.ZipFile(temp, "w") as zout:
                need(
                    not any(x.startswith("_xmlsignatures/") for x in zin.namelist()), "不改签名文档"
                )
                for item in zin.infolist():
                    data = zin.read(item)
                    if re.fullmatch(
                        r"(word/(document|header\d+|footer\d+)|ppt/(slides/slide|notesSlides/notesSlide)\d+)\.xml",
                        item.filename,
                    ):
                        data = update(data.decode("utf8"), True).encode("utf8")
                    zout.writestr(item, data)
        else:
            temp.write_text(update(src.read_text(encoding="utf8"), False), encoding="utf8")
        need(used, "没有可用的数字占位符")
        with dest.open("xb") as output:
            output.write(temp.read_bytes())
    return sorted(used)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ("config", "template", "output"):
        ap.add_argument(field, type=Path)
    args = ap.parse_args()
    print(fill(args.config, args.template, args.output))

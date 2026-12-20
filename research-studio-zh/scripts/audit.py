"""Read-only local consistency checks for research deliverables. Checks apply to declared claims only."""

import argparse
import json
import posixpath
import re
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from paired import digest, load, need


def pptx(file):
    pages = []
    details = []
    issues = []
    with zipfile.ZipFile(file) as z:
        need(z.testzip() is None, "PPTX 压缩包损坏")

        def xml(name):
            return ET.fromstring(z.read(name))

        def rels(path):
            base = posixpath.dirname(path)
            rp = posixpath.join(base, "_rels", posixpath.basename(path) + ".rels")
            if rp not in z.namelist():
                return {}
            return {
                r.attrib["Id"]: posixpath.normpath(posixpath.join(base, r.attrib["Target"])).lstrip(
                    "/"
                )
                for r in xml(rp)
                if r.get("TargetMode") != "External"
            }

        root = xml("ppt/presentation.xml")
        dim = root.find("{*}sldSz")
        w, h = [int(dim.get(k)) for k in ("cx", "cy")]
        ids = rels("ppt/presentation.xml")
        for i, idnode in enumerate(root.find("{*}sldIdLst"), 1):
            path = ids[next(v for k, v in idnode.attrib.items() if k.endswith("}id"))]
            slide = xml(path)
            pages.append(" ".join(e.text or "" for e in slide.findall(".//{*}t")))
            ns = [v for v in rels(path).values() if "notesSlides/" in v]
            notes = " ".join(t.text or "" for t in xml(ns[0]).findall(".//{*}t")) if ns else ""
            details.append(
                dict(
                    page=i,
                    texts=sum(bool(x.findall(".//{*}t")) for x in slide.findall(".//{*}sp")),
                    tables=len(slide.findall(".//{*}tbl")),
                    pictures=len(slide.findall(".//{*}pic")),
                    notes_chars=len(notes.strip()),
                )
            )
            for obj in slide.find(".//{*}spTree"):
                x = obj.find("./{*}spPr/{*}xfrm")
                if x is None:
                    x = obj.find("./{*}xfrm")
                if (
                    x is None
                    or x.get("rot")
                    or x.find("{*}off") is None
                    or x.find("{*}ext") is None
                ):
                    continue
                a, b = x.find("{*}off"), x.find("{*}ext")
                left, top = int(a.get("x")), int(a.get("y"))
                if min(left, top, w - left - int(b.get("cx")), h - top - int(b.get("cy"))) < -12700:
                    issues.append(f"第 {i} 页有对象超出版心逾 1 pt，需确认是否有意出血")
    return pages, details, issues


def browser(f, opt):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True, channel=opt.get("channel"))
        pg = br.new_page(viewport={"width": 1280, "height": 720}, offline=True)
        issues = []
        pages = []
        details = []
        pg.on("pageerror", lambda e: issues.append(str(e)[:160]))
        pg.on("requestfailed", lambda r: issues.append("未加载资源 " + r.url[:110]))
        pg.goto(f.resolve().as_uri() + opt.get("fragment", ""))
        pg.evaluate("document.fonts.ready")
        slides = pg.locator(opt.get("selector", "section.slide"))
        current = opt.get("current")

        def check_page(i):
            if current and not slides.nth(i - 1).evaluate("(e,c)=>e.matches(c)", current):
                issues.append(f"未正确切换至第 {i} 页")

        for n in range(slides.count()):
            if n and current:
                key = opt.get("keys", {}).get(str(n + 1), "ArrowRight")
                pg.keyboard.press(key)
            check_page(n + 1)
            e = slides.nth(n)
            pages.append(e.inner_text())
            status = e.evaluate("""s=>({width:s.clientWidth,height:s.clientHeight,
            overflow:s.scrollHeight>s.clientHeight+2||s.scrollWidth>s.clientWidth+2,
            broken:[...s.querySelectorAll('img')].filter(x=>!x.naturalWidth).length})""")
            if status["broken"] or status["overflow"] or not status["width"]:
                issues.append(f"第 {n + 1} 页检查图片加载与页面边界")
            details.append(status)
        for key, index in opt.get("test_keys", []):
            pg.keyboard.press(key)
            check_page(index)
        br.close()
        return pages, details, issues


def extract(f, opt):
    ext = f.suffix.lower()
    if ext == ".pptx":
        return pptx(f)
    if ext == ".html":
        return browser(f, opt)
    if ext == ".pdf":
        import pymupdf

        with pymupdf.open(f) as pdf:
            return [p.get_text() for p in pdf], [], []
    if ext == ".docx":
        with zipfile.ZipFile(f) as z:
            root = ET.fromstring(z.read("word/document.xml"))
            return (
                [
                    "".join(x.text or "" for x in p.findall(".//{*}t"))
                    for p in root.findall(".//{*}p")
                ],
                [],
                [],
            )
    return [f.read_text(encoding="utf-8-sig")], [], []


def normalize(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).replace("−", "-")


def check(cfg):
    spec = load(cfg)
    content = {k: load(cfg.parent / path) for k, path in spec["data"].items()}
    results = {}
    for tag, opt in spec["files"].items():
        file = cfg.parent / opt["file"]
        pages, details, issues = extract(file, opt)
        tests = []
        if "pages" in opt and len(pages) != opt["pages"]:
            issues.append(f"页数不符，实际 {len(pages)}")
        for rule in spec.get("claims", []):
            if tag not in rule["in"]:
                continue
            no = rule.get("page")
            source = (
                pages[no - 1] if no and 0 < no <= len(pages) else ("" if no else "\n".join(pages))
            )
            value = content
            for part in rule["path"].split("/"):
                value = value[part]
            if rule.get("abs"):
                value = abs(value)
            expected = rule["format"].format(value)
            # Keep whitespace at boundaries so adjacent numbers in tables cannot fuse.
            actual = unicodedata.normalize("NFKC", source).replace("−", "-")
            ok = bool(re.search(r"(?<![0-9.+-])" + re.escape(expected) + r"(?![0-9.])", actual))
            if "row" in rule:
                # Bind a declared numeric column to the label of a short result row.
                num = r"[+-]?(?:[0-9]+(?:\.[0-9]+)?)"
                pattern = (
                    re.escape(rule["row"])
                    + r"\s+"
                    + (num + r"\s+") * (rule["column"] - 1)
                    + re.escape(expected)
                    + r"(?![0-9.])"
                )
                ok = ok and bool(re.search(pattern, actual))
            tests.append(dict(key=rule["path"], page=no, expected=expected, found=ok))
            if not ok:
                issues.append(f"第 {no or '全稿'} 页缺少 {rule['path']} 预期值 {expected}")
        for phrase in opt.get("flag", []):
            for n, t in enumerate(pages, 1):
                if normalize(phrase) in normalize(t):
                    issues.append(f"第 {n} 段或页核对「{phrase}」")
        results[tag] = dict(
            file=file.name,
            sha256=digest(file),
            units=len(pages),
            checks=tests,
            issues=issues,
            details=details,
        )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    out = check(a.config)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8")
    for k, v in out.items():
        print(
            k,
            v["units"],
            sum(x["found"] for x in v["checks"]),
            "/",
            len(v["checks"]),
            v["issues"][:12],
        )
    if any(x["issues"] for x in out.values()):
        raise SystemExit(1)

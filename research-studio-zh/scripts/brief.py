"""Offline dual renderer for short research briefs with a deliberately limited JSON schema."""

import argparse
import base64
import html
import io
import json
import unicodedata
from pathlib import Path

from paired import load, need
from PIL import Image


def fit(text, width, height, size, minimum, repairs, where, lines=1):
    need(isinstance(text, str) and text.strip() and "\n" not in text, "请用单段非空文字 " + where)
    units = sum(
        1.03 if unicodedata.east_asian_width(x) in ("F", "W") else 0.64 if x not in "WM" else 1
        for x in text
    )
    for candidate in range(size, minimum - 1, -1):
        if units * candidate <= width * 0.95 * lines and candidate * 1.45 * lines <= height:
            if candidate != size:
                repairs.append([where, size, candidate])
            return candidate
    raise ValueError("请精简或拆页 " + where)


def compile_brief(cfg, out):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Pt

    c = load(cfg)
    need(c.get("pages"), "页稿为空")
    prs = Presentation()
    prs.slide_width = Pt(960)
    prs.slide_height = Pt(540)
    font = c.get("font", "Microsoft YaHei")
    ink = "17253B"
    muted = "47596C"
    blue = "154681"
    fragments = []
    repairs = []
    esc = html.escape

    def run(paragraph, value, fs, color, bold=False):
        t = paragraph.add_run()
        t.text = value
        t.font.name = font
        t.font.size = Pt(fs * 0.75)
        t.font.bold = bold
        t.font.color.rgb = RGBColor.from_string(color)
        ea = OxmlElement("a:ea")
        ea.set("typeface", font)
        t._r.get_or_add_rPr().append(ea)

    def pt(x):
        return Pt(x * 0.75)

    for idx, item in enumerate(c["pages"], 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        frag = []

        def text(value, x, y, w, h, fs, small, color, role, bold=False):
            size = fit(value, w, h, fs, small, repairs, str(idx) + " " + role)
            tf = slide.shapes.add_textbox(pt(x), pt(y), pt(w), pt(h)).text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.word_wrap = False
            tf.auto_size = MSO_AUTO_SIZE.NONE
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            run(tf.paragraphs[0], value, size, color, bold)
            frag.append(
                f'<div style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;font-size:{size}px;color:#{color};font-weight:{700 if bold else 400}">{esc(value)}</div>'
            )

        text(item["title"], 66, 32, 1150, 76, 40, 30, ink, "标题", True)
        text(item["context"], 68, 106, 1140, 46, 23, 18, muted, "工况")
        body = item.get("table")
        pic = item.get("image")
        need(bool(body) != bool(pic), "每页只放一张主图或一张表")
        if body:
            rows = len(body)
            cols = len(body[0])
            need(
                2 <= rows <= 8 and 2 <= cols <= 6 and all(len(a) == cols for a in body),
                "表格维度错误",
            )
            h = min(74, 390 // rows)
            y = 184 + (390 - h * rows) // 2
            tbl = slide.shapes.add_table(rows, cols, pt(70), pt(y), pt(1140), pt(h * rows)).table
            tbl.first_row = False
            tbl.horz_banding = False
            frag.append(f'<table style="top:{y}px">')
            for i, row in enumerate(body):
                frag.append("<tr>")
                for j, cell in enumerate(row):
                    value = str(cell)
                    color = "FFFFFF" if i == 0 else ink
                    bg = blue if i == 0 else "F1F5FA" if i % 2 else "FFFFFF"
                    fs = fit(
                        value, 1140 / cols - 24, h, 24, 17, repairs, f"{idx} 表 {i + 1}/{j + 1}"
                    )
                    ob = tbl.cell(i, j)
                    ob.fill.solid()
                    ob.fill.fore_color.rgb = RGBColor.from_string(bg)
                    ob.vertical_anchor = MSO_ANCHOR.MIDDLE
                    for side in ["L", "R", "T", "B"]:
                        edge = OxmlElement("a:ln" + side)
                        edge.append(OxmlElement("a:noFill"))
                        ob._tc.get_or_add_tcPr().insert(0, edge)
                    tf = ob.text_frame
                    tf.word_wrap = False
                    par = tf.paragraphs[0]
                    par.alignment = PP_ALIGN.CENTER
                    run(par, value, fs, color, i == 0)
                    frag.append(
                        f'<td style="height:{h}px;font-size:{fs}px;color:#{color};background:#{bg};font-weight:{700 if i == 0 else 400}">{esc(value)}</td>'
                    )
                frag.append("</tr>")
            frag.append("</table>")
        else:
            with Image.open(cfg.parent / pic) as im:
                need(im.format in ["PNG", "JPEG"], "图仅支持本地 PNG / JPEG")
                scale = min(1140 / im.width, 434 / im.height)
                w, h = im.width * scale, im.height * scale
                buf = io.BytesIO()
                im.convert("RGBA").save(buf, format="PNG")
            x = (1280 - w) / 2
            y = 166 + (434 - h) / 2
            image = slide.shapes.add_picture(buf, pt(x), pt(y), pt(w), pt(h))
            image.name = item.get("alt", "科研图")
            src = base64.b64encode(buf.getvalue()).decode()
            frag.append(
                f'<img style="left:{x}px;top:{y}px;width:{w}px;height:{h}px" src="data:image/png;base64,{src}" alt="{esc(image.name)}">'
            )
        text(item["finding"], 68, 615, 1090, 60, 27, 21, blue, "结论", True)
        text(str(idx), 1190, 644, 60, 44, 19, 16, muted, "页码")
        slide.notes_slide.notes_text_frame.text = item.get("notes", "")
        fragments.append('<section class="slide">' + "".join(frag) + "</section>")
    out.mkdir(exist_ok=True, parents=True)
    prs.save(out / "brief.pptx")
    (out / "brief.html").write_text(PAGE.replace("__BODY__", "".join(fragments)), encoding="utf8")
    (out / "fit.json").write_text(
        json.dumps(repairs, ensure_ascii=False, indent=2), encoding="utf8"
    )
    return repairs


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>研究简报</title>
<style>*{box-sizing:border-box}body{margin:0;overflow:hidden;background:#151b23;font-family:"Microsoft YaHei","Noto Sans CJK SC",sans-serif}
section{display:none;position:absolute;left:50%;top:50%;width:1280px;height:720px;background:white;transform:translate(-50%,-50%) scale(var(--scale,1))}
section.current{display:block}div,img,table{position:absolute}div{display:flex;align-items:center;white-space:nowrap}table{left:70px;width:1140px;border-collapse:collapse;table-layout:fixed;text-align:center}td{white-space:nowrap}
@page{size:1280px 720px;margin:0}@media print{body{overflow:visible}section{break-after:page;position:relative;display:block;left:0;top:0;transform:none}}</style>
__BODY__<script>let pages=[...document.querySelectorAll('section')],at=0;
function show(n){at=Math.min(pages.length-1,Math.max(0,n));pages.forEach((s,i)=>s.classList.toggle('current',i===at));document.documentElement.style.setProperty('--scale',Math.min(innerWidth/1280,innerHeight/720))}
addEventListener('resize',()=>show(at));addEventListener('keydown',e=>{let i=({ArrowRight:at+1,' ':at+1,PageDown:at+1,ArrowLeft:at-1,PageUp:at-1,Home:0,End:pages.length-1})[e.key];if(Number.isInteger(i)){e.preventDefault();show(i)}});show(0)</script></html>"""


def previews(out, channel):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel or None)
        page = browser.new_page(offline=True, viewport={"width": 1280, "height": 720})
        page.goto((out / "brief.html").resolve().as_uri())
        page.evaluate("document.fonts.ready")
        for i in range(page.locator("section").count()):
            if i:
                page.keyboard.press("ArrowRight")
            bad = page.evaluate(
                """()=>[...document.querySelectorAll('.current div,.current td,.current img')].filter(e=>e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1||e.tagName==='IMG'&&!e.naturalWidth).map(e=>e.textContent)"""
            )
            need(not bad, f"第 {i + 1} 页溢出或图片损坏 {bad}")
            page.screenshot(path=str(out / f"page-{i + 1}.png"))
        browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--channel")
    a = p.parse_args()
    compile_brief(a.config, a.out)
    if a.preview:
        previews(a.out, a.channel)

"""Portable visual reference sheet. Decisions stay local until exported."""

import argparse
import base64
import json
from pathlib import Path

from paired import digest, load, need


def build(cfg, out):
    c = load(cfg)
    ids = set()
    rows = []
    for entry in c["examples"]:
        ident = entry["id"]
        need(isinstance(ident, str) and ident.strip() and ident not in ids, "案例编号为空或重复")
        ids.add(ident)
        file = cfg.parent / entry["image"]
        suffix = file.suffix.lower()
        need(suffix in (".png", ".jpg", ".jpeg"), "案例预览只接受 PNG/JPEG")
        data = base64.b64encode(file.read_bytes()).decode()
        mime = "png" if suffix == ".png" else "jpeg"
        need(entry["status"] in ("candidate", "accepted", "avoid"), "状态无效")
        rows.append(
            {
                **{k: entry[k] for k in ("id", "title", "status", "rule", "type")},
                "image": f"data:image/{mime};base64," + data,
                "sha256": digest(file),
            }
        )
    payload = json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(PAGE.replace("__DATA__", payload), encoding="utf8")


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>科研排版样例</title>
<style>*{box-sizing:border-box}body{margin:auto;padding:3% 5%;max-width:1380px;color:#182536;font:16px/1.65 "Microsoft YaHei",sans-serif;background:#fbfbf9}header{border-top:4px solid #154681}h1{font-size:34px;letter-spacing:.06em;margin:20px 0 4px}p{margin:4px 0 15px;color:#47556b}button,select,textarea{font:inherit;padding:6px 9px;color:inherit;border:1px solid #afbdce;background:white;border-radius:3px}button{background:#154681;color:white;cursor:pointer}article{border-top:1px solid #ced5df;display:grid;grid-template-columns:2fr 1fr;gap:4%;margin:24px 0;padding:22px 0}img{max-width:100%;height:auto;max-height:520px;display:block;margin:auto}textarea{display:block;width:100%;height:128px;resize:vertical;margin:10px 0}h2{font-size:23px;margin:6px 0 12px}small{color:#154681}#state{margin-left:10px}article[hidden]{display:none}@media(max-width:720px){article{display:block}aside{margin-top:15px}}</style>
<header><h1>科研排版样例</h1><p>选择值得沿用的设计，写下适用条件。导出偏好后再关闭页面，本页不会自动保存。</p>
<select id="filter" aria-label="筛选状态"><option value="">全部样例</option></select> <button id="save">导出偏好 JSON</button><span id="state" aria-live="polite"></span></header>
<main></main>
<script>
const rows=__DATA__,labels={candidate:'待评阅',accepted:'沿用',avoid:'避免'},q=s=>document.querySelector(s);
function elem(root,t,s){let x=document.createElement(t);x.textContent=s||'';root.append(x);return x}
function options(s){for(let [k,l] of Object.entries(labels))s.add(new Option(l,k))}
options(q('#filter'));
function filter(){rows.forEach((x,i)=>q('main').children[i].hidden=!!q('#filter').value&&x.status!==q('#filter').value)}
for(let x of rows){
let row=elem(q('main'),'article'),img=elem(row,'img');img.alt=x.title;img.src=x.image;
let side=elem(row,'aside');elem(side,'small',x.type);elem(side,'h2',x.title);
let sel=elem(side,'select');sel.ariaLabel='样例状态';options(sel);sel.value=x.status;
sel.onchange=()=>{x.status=sel.value;filter();q('#state').textContent='有未导出的修改'};
let note=elem(side,'textarea');note.ariaLabel='使用建议';note.value=x.rule;
note.oninput=()=>{x.rule=note.value;q('#state').textContent='有未导出的修改'}
}
q('#filter').onchange=filter;
q('#save').onclick=()=>{const data=rows.map(({image,...other})=>other);const b=new Blob([JSON.stringify({preferences:data},null,2)],{type:'application/json'});let a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='preferences.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);q('#state').textContent='已请求下载，请保留导出的文件'}
</script></html>"""
if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    build(args.config, args.out)

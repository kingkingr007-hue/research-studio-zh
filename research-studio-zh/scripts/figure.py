"""Rebuild measured spectra or other ordered curves for print, projection and offline inspection."""

import argparse
import csv
import html
import json
import math
import statistics
from pathlib import Path

from paired import digest, finite, load, need, read_csv


def curves(cfg):
    c = load(cfg)["curve"]
    path = cfg.parent / c["csv"]
    rs = read_csv(path)
    need(len(rs) >= 2 and len(rs) == c.get("count", len(rs)), "采样点数量不符")
    cols = [c["x"], *c["series"].values()]
    need(3 <= len(cols) <= 6 and len(set(cols)) == len(cols), "需要 2–5 条曲线，列名互异")
    data = [[finite(r[k], f"{k} 第 {i + 1} 点") for k in cols] for i, r in enumerate(rs)]
    xs = [r[0] for r in data]
    need(all(b > a for a, b in zip(xs, xs[1:])), "横轴必须严格递增，请检查波段顺序")
    for col, keys in c.get("replicates", {}).items():
        for i, r in enumerate(rs):
            v = statistics.fmean(finite(r[k], k) for k in keys)
            need(
                math.isclose(v, finite(r[col], col), rel_tol=1e-6, abs_tol=1e-10),
                f"{col} 第 {i + 1} 点与重复均值不符",
            )
    j = min(range(len(xs)), key=lambda i: abs(xs[i] - c["focus"]))
    need(abs(xs[j] - c["focus"]) <= c.get("tolerance", 1e-8), "无符合容差的实测采样点")
    return (
        c,
        data,
        dict(
            index=j,
            x=xs[j],
            values=dict(zip(c["series"], data[j][1:])),
            source=digest(path),
            points=len(xs),
        ),
    )


def render(cfg, out):
    c, data, probe = curves(cfg)
    import matplotlib as mpl

    mpl.use("Agg")
    from matplotlib import font_manager
    from matplotlib import pyplot as plt

    fonts = {t.name for t in font_manager.fontManager.ttflist}
    font = next(
        (
            f
            for f in [
                c.get("font"),
                "Microsoft YaHei",
                "Noto Sans SC",
                "SimHei",
                "PingFang SC",
                "Noto Sans CJK SC",
            ]
            if f in fonts
        ),
        None,
    )
    need(font, "请在 curve.font 设置可用中文字体")
    mpl.rcParams.update(
        {
            "font.family": font,
            "pdf.fonttype": 42,
            "svg.fonttype": "path",
            "axes.unicode_minus": False,
        }
    )
    out.mkdir(parents=True, exist_ok=True)
    probe["font"] = font
    cols = list(zip(*data))
    for name, w, h, size, weight in [("论文", 3.54, 2.5, 7.6, 1.05), ("投影", 10.4, 5.4, 17, 2.5)]:
        fig, ax = plt.subplots(figsize=(w, h))
        fig.subplots_adjust(
            left=0.185 if w < 4 else 0.135, right=0.975, bottom=0.215 if w < 4 else 0.20, top=0.766
        )
        ax.tick_params(labelsize=size, length=2.6, colors="#334359", pad=4)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("bottom", "left"):
            ax.spines[s].set_color("#8493a6")
        ax.grid(axis="y", color="#dfe5ec", lw=0.55)
        ax.set_axisbelow(True)
        colors = ["#202933", "#ac482d", "#123e89", "#226c52", "#724a8f"]
        style = ["-", (0, (4, 2)), "-", ":", "-."]
        mark = probe["x"]
        ax.axvline(mark, ls=":", lw=weight * 0.74, color="#667689")
        for i, (label, ys) in enumerate(zip(c["series"], cols[1:])):
            ax.plot(
                cols[0],
                ys,
                color=colors[i],
                lw=weight,
                ls=style[i],
                label=label,
                marker=["o", "s", "D", "^", "v"][i],
                markevery=[probe["index"]],
                ms=3 * weight,
                mec="white",
                mew=0.45 * weight,
            )
        ax.set_xlabel(c["xlabel"], fontsize=size + 1, labelpad=4)
        ax.set_ylabel(c["ylabel"], fontsize=size + 1, labelpad=5)
        ax.set_xlim(cols[0][0], cols[0][-1])
        ax.margins(y=0.10)
        ax.locator_params(axis="x", nbins=6)
        ax.locator_params(axis="y", nbins=5)
        ax.text(
            mark,
            1.015,
            f"{mark:.2f}",
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="bottom",
            fontsize=size,
            color="#465973",
        )
        ax.legend(
            loc="upper center",
            bbox_to_anchor=(0.5, 1.38 if w < 4 else 1.39),
            ncol=len(c["series"]),
            frameon=False,
            fontsize=size,
            handlelength=1.9,
            handletextpad=0.45,
            columnspacing=1.1,
        )
        fig.canvas.draw()
        bounds = fig.get_tightbbox(fig.canvas.get_renderer())
        extra = bounds.x0 < 0 or bounds.x1 > w or bounds.y0 < 0 or bounds.y1 > h
        probe[name + "自动扩边"] = bool(extra)
        for ext in ["pdf", "svg", "png"]:
            fig.savefig(
                out / (name + "." + ext),
                dpi=240,
                bbox_inches="tight" if extra else None,
                pad_inches=0.08,
            )
        plt.close(fig)
    (out / "probe.json").write_text(
        json.dumps(probe, ensure_ascii=False, indent=2), encoding="utf8"
    )
    with (out / "曲线源数据.csv").open("w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow([c["x"], *c["series"].values()])
        wr.writerows(data)
    esc = html.escape
    svg = (out / "投影.svg").read_text(encoding="utf8")
    svg = svg[svg.index("<svg") :]
    labels = "".join("<th>" + esc(x) + "</th>" for x in [c["xlabel"], *c["series"]])
    markup = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(c["caption"])}</title>
<style>body{{margin:2vh auto;max-width:980px;padding:0 4%;color:#162840;font:17px/1.6 "Microsoft YaHei",sans-serif}}h1{{font-size:1.7em;margin:0}}p{{margin:.2em 0}}svg{{display:block;height:auto;width:100%;max-height:55vh}}table,input{{width:100%;accent-color:#123e89}}table{{border-collapse:collapse;text-align:center;font-variant-numeric:tabular-nums}}th{{font-weight:500;color:#425870}}td{{font-weight:bold;border-top:1px solid #bcc8d9}}label{{color:#123e89;font-size:.9em}}@media(max-width:600px){{body{{font-size:13px}}}}</style>
<h1>{esc(c["caption"])}</h1><p>{esc(c["detail"])}</p>{svg}
<label for="pos">移动滑块查看原始采样值，图中固定标记为 {probe["x"]:.2f}。<span id="idx"></span></label>
<input id="pos" type="range" min="0" max="{len(data) - 1}" value="{probe["index"]}">
<table><thead><tr>{labels}</tr></thead><tbody><tr id="vals"></tr></tbody></table>
<script>const data={json.dumps(data, allow_nan=False)},input=document.querySelector('#pos');
function update(){{let i=+input.value;document.querySelector('#idx').textContent=(i+1)+' / '+data.length;let tr=document.querySelector('#vals');tr.replaceChildren();data[i].forEach((n,j)=>tr.insertCell().textContent=n.toFixed(j?6:2))}}input.oninput=update;update()</script></html>"""
    (out / "曲线读数.html").write_text(markup, encoding="utf8")
    return probe


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    print(render(a.config, a.out))

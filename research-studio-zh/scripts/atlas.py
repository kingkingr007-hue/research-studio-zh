"""Data-driven figure panels. No interpolation, missing-value substitution or inferred experiment labels."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib as mpl
import numpy as np

mpl.use("Agg")
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
from paired import digest, finite, load, need, read_csv

BLUE = "#154681"
RUST = "#b44327"
INK = "#19283d"


def style(c):
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    face = next(
        (
            f
            for f in [
                c.get("font"),
                "Microsoft YaHei",
                "PingFang SC",
                "Noto Sans CJK SC",
                "Source Han Sans SC",
                "SimHei",
                "Noto Sans SC",
            ]
            if f in fonts
        ),
        None,
    )
    need(face, "未找到中文字体，请在配置里指定 font")
    mpl.rcParams.update(
        {
            "font.family": face,
            "axes.unicode_minus": False,
            "text.parse_math": False,
            "pdf.fonttype": 42,
            "font.size": 10,
            "axes.titleweight": "bold",
            "axes.titlepad": 10,
            "axes.titlesize": 11,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.edgecolor": "#9eabba",
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "legend.frameon": False,
            "svg.hashsalt": "research-studio",
        }
    )
    return face


def cube(p, c):
    # Require unambiguous axis order and exact point selection.
    with np.load(p, allow_pickle=False) as data:
        ref, pred, axis = [data[k] for k in ("reference", "prediction", "wavelength")]
    need(
        ref.ndim == 3
        and ref.shape == pred.shape
        and ref.shape[2:] == axis.shape
        and min(ref.shape) > 1,
        "需要两个 H×W×B 数据立方体和长度 B 的波长轴",
    )
    need(
        all(a.dtype.kind in "iuf" and np.isfinite(a).all() for a in (ref, pred, axis)),
        "输入存在非有限数或类型不符",
    )
    axis = axis.astype(float)
    need((np.diff(axis) > 0).all(), "波长须严格递增")
    y, x = c["center"]
    w = c["window"]
    side = c["crop"]
    need(
        all(type(z) is int for z in (y, x, w, side)) and 0 < w <= side and w % 2 == side % 2 == 1,
        "行列为整数，窗口与局部图要求正奇数",
    )

    def roi(d):
        m = d // 2
        need(
            y - m >= 0 and y + m < ref.shape[0] and x - m >= 0 and x + m < ref.shape[1],
            "选区或局部图越界",
        )
        return np.s_[y - m : y + m + 1, x - m : x + m + 1, :]

    zoom = roi(side)
    mask = roi(w)
    b = int(np.argmin(abs(axis - c["focus"])))
    need(abs(axis[b] - c["focus"]) <= c.get("tolerance", 1e-6), "焦点不在采样容差内")
    a, d = (v[:, :, b].astype(float) for v in (ref, pred))
    err = abs(d - a)
    lo, hi = min(a.min(), d.min()), max(a.max(), d.max())
    need(hi > lo, "所选波段为常数，无法呈现亮度差异")
    spectra = [z[mask].mean(axis=(0, 1), dtype=float) for z in (ref, pred)]
    fig = plt.figure(figsize=(10.8, 6.8), layout="constrained")
    grid = fig.add_gridspec(2, 3, height_ratios=[1, 1.03], wspace=0.055, hspace=0.10)
    panel = [fig.add_subplot(grid[0, i]) for i in range(3)]
    for ax, name, z in zip(panel, ["a    参考", "b    重建", "c    绝对误差"], [a, d, err]):
        is_err = ax == panel[2]
        pic = ax.imshow(
            z,
            interpolation="nearest",
            cmap="magma" if is_err else "gray",
            vmin=0 if is_err else lo,
            vmax=max(float(err.max()), 1e-12) if is_err else hi,
        )
        if not is_err:
            gray = pic
        ax.set_title(name, loc="left")
        ax.set_axis_off()
        ax.add_patch(
            Rectangle((x - side / 2, y - side / 2), side, side, fill=False, lw=1.4, color="#49dcff")
        )
    fig.colorbar(gray, ax=panel[:2], shrink=0.87, pad=0.015)
    fig.colorbar(pic, ax=panel[2], shrink=0.87, pad=0.018)
    ax = fig.add_subplot(grid[1, 0])
    local = err[zoom[:2]]
    ax.imshow(local, cmap="magma", vmin=0, vmax=pic.norm.vmax, interpolation="nearest")
    ax.add_patch(Rectangle(((side - w) / 2 - 0.5,) * 2, w, w, fill=False, lw=1.45, color="#49dcff"))
    ax.set_axis_off()
    ax.set_title(f"d    误差局部放大（{side} × {side}）", loc="left")
    ax = fig.add_subplot(grid[1, 1:])
    ax.set_title(f"e    中心 {w} × {w} 区域的平均光谱", loc="left")
    for i, (series, label, col) in enumerate(zip(spectra, ["参考", "重建"], [INK, BLUE])):
        ax.plot(axis, series, ls="--" if i == 0 else "-", label=label, color=col, lw=1.7)
        ax.scatter(axis[b], series[b], color=col, s=23, zorder=4)
    ax.axvline(axis[b], lw=1, ls=":", color=RUST)
    ax.legend(ncol=2, loc="lower right", bbox_to_anchor=(1, 1.002), borderaxespad=0)
    ax.set(xlabel="波长（nm）", ylabel=c["unit"], xlim=(axis[0], axis[-1]))
    ax.grid(axis="y", color="#dfe5ed")
    ax.margins(y=0.14)
    fig.suptitle(
        f"{c['title']}    /    {axis[b]:g} nm", x=0.013, ha="left", fontsize=14, fontweight="bold"
    )
    return (
        fig,
        {
            "band": b,
            "wavelength": axis[b],
            "center": [y, x],
            "window": w,
            "crop": side,
            "shape": list(ref.shape),
            "mae": float(err.mean()),
            "max_error": float(err.max()),
            "intensity_range": [float(lo), float(hi)],
        },
        ["nm", "reference", "prediction"],
        list(zip(axis, *spectra)),
    )


def comparison(p, c):
    r = load(p)
    keys = c["metrics"]
    need(1 <= len(keys) <= 3, "每次展示一至三个指标")
    metrics = [r["metrics"][k] for k in keys]
    order = sorted(
        metrics[0]["by_scene"], key=lambda s: metrics[0]["by_scene"][s]["gain"], reverse=True
    )
    need(
        len(order) == r["scenes"] and all(set(m["by_scene"]) == set(order) for m in metrics),
        "场景不一致",
    )
    need(bool(order), "场景为空")
    rows = [[s] + [finite(m["by_scene"][s]["gain"], s) for m in metrics] for s in order]
    fig, axes = plt.subplots(
        1,
        len(keys),
        figsize=(4.85 * len(keys) + 1.4, max(3.4, 1.55 + 0.265 * len(order))),
        sharey=True,
        squeeze=False,
        layout="constrained",
    )
    for i, (ax, m, k) in enumerate(zip(axes[0], metrics, keys)):
        need(m["better"] in ("low", "high"), "未知的改善方向")
        for scene, z in m["by_scene"].items():
            expected = (z["new"] - z["base"]) * (1 if m["better"] == "high" else -1)
            need(
                np.isclose(z["gain"], expected, rtol=1e-8, atol=1e-12),
                f"{scene} {k} 改进方向或数值错误",
            )
        v = np.array([row[i + 1] for row in rows])
        colors = np.where(v < 0, RUST, BLUE)
        y = np.arange(len(order))
        ax.axvline(0, lw=1, color=INK)
        ax.hlines(y, 0, v, colors=colors, lw=1.65)
        for mask, sym, color in [(v >= 0, "o", BLUE), (v < 0, "D", RUST)]:
            ax.scatter(v[mask], y[mask], marker=sym, s=27, color=color, zorder=4)
        ax.set_yticks(y, order, fontsize=9)
        ax.tick_params(axis="y", length=0)
        ax.set_ylim(len(order) - 0.5, -0.5)
        ax.spines["left"].set_visible(False)
        ax.set_title(f"{keys[k]}    {int((v > 0).sum())} / {len(order)} 景改善", loc="left")
        ax.set_xlabel("改进量" + (f"（{m['unit']}）" if m["unit"] else ""))
        ax.grid(axis="x", color="#e3e9f1")
        ax.set_axisbelow(True)
        ax.margins(x=0.12)
    fig.suptitle(
        c["title"] + "    /    正值表示改善", x=0.012, ha="left", fontsize=14, fontweight="bold"
    )
    return (
        fig,
        {"order": order, "scope": r["scope"], "methods": r["methods"]},
        ["scene", *keys],
        rows,
    )


def ablation(p, c):
    # Rows are independent units (e.g. seeds) within a fixed protocol.
    values = {}
    for row in read_csv(p):
        k = (row["variant"], row["unit"])
        need(k not in values and all(v.strip() for v in k), "重复或空白分组")
        values[k] = finite(row["value"], str(k))
    labels = c["variants"]
    units = sorted(set(k[1] for k in values))
    need(
        len(set(labels)) == len(labels) >= 2
        and len(units) >= 2
        and set(values) == {(k, u) for k in labels for u in units},
        "消融组别或重复不完整",
    )
    a = np.array([[values[k, u] for k in labels] for u in units])
    fig, ax = plt.subplots(figsize=(max(6, len(labels) * 1.65), 3.8), layout="constrained")
    for row in a:
        ax.plot(labels, row, "o-", ms=4, lw=1, color="#97abbf")
    ax.plot(labels, a.mean(0), "D-", color=BLUE, lw=2, ms=6)
    ax.set_title(c["title"], loc="left")
    ax.set_ylabel(c["ylabel"])
    ax.set_xlabel(f"每条浅色线代表同一重复单元，深色菱形为均值（n = {len(units)}）")
    ax.grid(axis="y", color="#e3e9f1")
    ax.set_axisbelow(True)
    ax.margins(y=0.15, x=0.15)
    return (
        fig,
        {"means": dict(zip(labels, a.mean(0))), "n": len(units)},
        ["unit", *labels],
        [[u, *row] for u, row in zip(units, a)],
    )


def build(cfg, out):
    c = load(cfg)
    font = style(c)
    path = cfg.parent / c["input"]
    fn = {"cube": cube, "paired": comparison, "ablation": ablation}[c["kind"]]
    fig, meta, fields, rows = fn(path, c)
    meta.update(font=font, source_sha256=digest(path), config_sha256=digest(cfg), kind=c["kind"])
    out.mkdir(exist_ok=True, parents=True)
    for ext in ["png", "svg", "pdf"]:
        fig.savefig(out / f"panel.{ext}", dpi=200, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    with (out / "panel.csv").open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(fields)
        wr.writerows(rows)
    (out / "panel.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    return meta


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    build(args.config, args.out)

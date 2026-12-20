# ruff: noqa: E402  # Standalone checkout, imports follow local path setup.
"""Build a local, deterministic demonstration from generated arrays. No user data or network."""

import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "research-studio-zh" / "scripts"))
from atlas import build
from paired import paired


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def demo(root):
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(182)
    y, x = np.mgrid[-1:1:128j, -1:1:144j]
    wavelength = np.arange(440, 901, 5)
    field = np.exp(-((x + 0.26) ** 2 + (y - 0.06) ** 2) * 2.2)
    rings = (np.cos(35 * np.hypot(x + 0.3, y - 0.1)) * 0.12 + 0.9) * field
    spot = np.exp(-((x - 0.34) ** 2 + (y + 0.15) ** 2) * 33)
    spectrum = (
        0.9
        - 0.5 * np.exp(-(((wavelength - 665) / 26) ** 2))
        + 0.38 * np.exp(-(((wavelength - 730) / 40) ** 2))
    )
    ref = (
        0.08
        + rings[:, :, None] * spectrum
        + spot[:, :, None] * (0.17 + 0.39 * np.exp(-(((wavelength - 635) / 45) ** 2)))
    )
    pred = (
        ref
        + spot[:, :, None] * 0.15 * np.exp(-(((wavelength - 665) / 31) ** 2))
        + rng.normal(scale=0.018, size=ref.shape)
    )
    np.savez_compressed(root / "sample.npz", reference=ref, prediction=pred, wavelength=wavelength)
    save(
        root / "cube.json",
        {
            "kind": "cube",
            "title": "合成数据示例    波段误差与局部光谱",
            "unit": "相对强度",
            "center": [54, 96],
            "window": 9,
            "crop": 31,
            "focus": 665,
            "input": "sample.npz",
        },
    )
    with (root / "ablation.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["variant", "unit", "value"])
        for k, avg in zip(
            ["基线", "仅加模块 A", "仅加模块 B", "同时加入 A、B"], [0.7, 0.78, 0.76, 0.814]
        ):
            for i in range(5):
                wr.writerow([k, i, avg + 0.008 * i + rng.normal(scale=0.012)])
    save(
        root / "ablation.json",
        dict(
            kind="ablation",
            input="ablation.csv",
            title="合成数据示例    模块消融",
            ylabel="模拟评分",
            variants=["基线", "仅加模块 A", "仅加模块 B", "同时加入 A、B"],
        ),
    )
    with (root / "obs.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["method", "scene", "seed", "noise_rep", "angle", "psnr", "obs"])
        for i in range(12):
            for seed in (17, 28):
                for rep in (0, 1):
                    x = 5 + rng.normal(0, 0.15)
                    for k in [0, 1]:
                        wr.writerow(
                            [
                                ["base", "trial"][k],
                                f"S{i + 1:02}",
                                seed,
                                rep,
                                x - k * (1 - 0.087 * i),
                                28 + x + k * (0.22 + 0.43 * np.cos(i)),
                                f"{i}-{rep}-{seed}",
                            ]
                        )
    save(
        root / "study.json",
        dict(
            csv="obs.csv",
            scope="合成数据，仅用于测试",
            methods=["base", "trial"],
            seeds=[17, 28],
            reps=[0, 1],
            n_scenes=12,
            observation_id="obs",
            metrics={"angle": dict(better="low", unit="°"), "psnr": dict(better="high", unit="dB")},
        ),
    )
    save(root / "paired.json", paired(root / "study.json"))
    save(
        root / "compare.json",
        dict(
            kind="paired",
            input="paired.json",
            title="合成数据示例    逐景差异",
            metrics={"angle": "光谱角", "psnr": "PSNR"},
        ),
    )
    for k in ["cube", "compare", "ablation"]:
        build(root / (k + ".json"), root / k)

    from brief import compile_brief
    from gallery import build as gallery
    from paired import load
    from review import review
    from schematic import graph

    graph(load(HERE / "flow.json")).write(
        root / "pipeline.drawio", encoding="utf-8", xml_declaration=True
    )
    save(root / "reviewed.json", review(HERE / "review.json"))
    save(
        root / "gallery.json",
        {
            "examples": [
                {
                    "id": k,
                    "title": name,
                    "image": k + "/panel.png",
                    "type": "合成数据示例",
                    "status": "candidate",
                    "rule": rule,
                }
                for k, name, rule in [
                    ("cube", "局部误差与光谱", "两幅强度图共用亮度范围。两幅误差图共用另一范围。"),
                    ("compare", "逐景配对结果", "用相同场景顺序识别指标间的取舍。"),
                    ("ablation", "消融实验", "同一重复单元跨组连线，保留各次重复。"),
                ]
            ]
        },
    )
    gallery(root / "gallery.json", root / "gallery.html")
    result = load(root / "paired.json")
    metrics = result["metrics"]
    table = [["方法", "光谱角（°）", "PSNR（dB）"]]
    for name, field in [("基线", "base"), ("对照方法", "new")]:
        table.append([name] + [f"{metrics[k][field]:.3f}" for k in ["angle", "psnr"]])
    n = result["scenes"]
    save(
        root / "brief.json",
        {
            "pages": [
                {
                    "title": "模拟场景中两种方法的比较",
                    "context": f"合成数据演示，共 {n} 个场景，每个场景包含两个种子和两次观测。",
                    "table": table,
                    "finding": f"光谱角在 {metrics['angle']['improved']} 个场景下降，PSNR 在 {metrics['psnr']['improved']} 个场景提高。",
                    "notes": "先看均值，再看逐景变化。数据为程序生成。",
                },
                {
                    "title": "逐景比较能看出两个指标的差别",
                    "context": "合成数据按光谱角改进量排序，两个面板中的场景顺序相同。",
                    "image": "compare/panel.png",
                    "finding": "菱形标记表示相应指标出现退化。",
                    "notes": "请注意右图中位于零线左侧的点。",
                },
            ]
        },
    )
    compile_brief(root / "brief.json", root / "slides")


if __name__ == "__main__":
    demo(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "build")

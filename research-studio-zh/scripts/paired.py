"""Recompute balanced paired experiments from declared CSV fields, without model inference."""

import argparse
import csv
import hashlib
import json
import math
import re
import statistics
from itertools import product
from pathlib import Path


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def valid_sha(v):
    return isinstance(v, str) and bool(re.fullmatch(r"[a-fA-F0-9]{64}", v))


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        need(
            rd.fieldnames and len(set(rd.fieldnames)) == len(rd.fieldnames),
            f"重复或缺失列名 {path.name}",
        )
        return list(rd)


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def finite(x, context):
    try:
        v = float(x)
    except (ValueError, TypeError):
        raise ValueError(f"{context} 缺值或非数字 {x!r}")
    need(math.isfinite(v), f"{context} 非有限值")
    return v


def paired(cfg):
    c = load(cfg)
    base = cfg.parent
    paths = [cfg, base / c["csv"]]
    methods = c["methods"]
    need(len(methods) == 2 and len(set(methods)) == 2, "需要两种不同方法，基线在前")
    need(type(c["n_scenes"]) is int and c["n_scenes"] > 0, "场景数必须为正整数")
    seeds = list(map(str, c["seeds"]))
    reps = list(map(str, c["reps"]))
    need(
        seeds and reps and len(set(seeds)) == len(seeds) and len(set(reps)) == len(reps),
        "种子或重复编号为空或重复",
    )
    f = dict(scene="scene", seed="seed", rep="noise_rep", method="method")
    f.update(c.get("fields", {}))
    specs = c["metrics"]
    need(specs and all(m["better"] in ["low", "high"] for m in specs.values()), "指标需要声明方向")
    conditions = c.get("where", {})
    models = {}
    if c.get("checkpoints"):
        paths.append(base / c["checkpoints"])
        ck = load(paths[-1])
        need(ck["status"] == "verified", "检查点未通过原始归档验证")
        for m in ck["models"]:
            if m["condition"] != conditions["condition"] or m["method"] not in methods:
                continue
            key = m["method"], str(m["seed"])
            need(key not in models, f"重复检查点 {key}")
            need(
                type(m["best_step"]) is int
                and type(c["budget"]) is int
                and 0 < m["best_step"] <= c["budget"],
                f"检查点超过预算 {key}",
            )
            for col, val in c.get("parameters", {}).get(m["method"], {}).items():
                need(m[col] == val, f"{key} {col}={m[col]} 应为 {val}")
            for field in ("sha256", "initial_state_sha256"):
                need(valid_sha(m[field]), f"{key} {field} 格式错误")
            models[key] = m
        for seed in seeds:
            need(all((m, seed) in models for m in methods), f"{seed} 缺少已声明模型的检查点")
            init = [models[m, seed]["initial_state_sha256"] for m in methods]
            need(init[0] and init[0] == init[1], f"{seed} 初始化不一致")
    records = {}
    for n, r in enumerate(read_csv(paths[1]), 2):
        if any(r[k] != str(v) for k, v in conditions.items()) or r[f["method"]] not in methods:
            continue
        scene, seed, rep, m = (r[f[k]] for k in ["scene", "seed", "rep", "method"])
        key = scene, seed, rep, m
        ctx = f"{paths[1].name} 第 {n} 条记录（含表头） {key}"
        need(
            scene and scene.strip() and scene == scene.strip() and seed in seeds and rep in reps,
            ctx + " 未声明的场景、种子或重复",
        )
        need(key not in records, ctx + " 重复配对键")
        if models:
            ckpt = models[m, seed]["sha256"]
            need(ckpt and ckpt == r["checkpoint_sha256"], ctx + " 检查点与归档不符")
        records[key] = (
            {k: finite(r[k], ctx + " " + k) for k in specs},
            r.get(c.get("observation_id")),
            n,
        )
    scenes = sorted({k[0] for k in records})
    need(len(scenes) == c["n_scenes"], f"场景数 {len(scenes)} 与预期 {c['n_scenes']} 不符")
    if "scenes" in c:
        need(scenes == sorted(c["scenes"]), "场景列表发生变化")
    for key in product(scenes, seeds, reps):
        for m in methods:
            need((*key, m) in records, f"缺少配对记录 {key} {m}")
        if c.get("observation_id"):
            a, b = (records[(*key, m)] for m in methods)
            need(
                a[1] and a[1].strip() and a[1] == a[1].strip() and a[1] == b[1],
                f"{key} 两组观测标识不同或缺失，记录 {a[2]}、{b[2]}",
            )
            if c["observation_id"].lower().endswith("sha256"):
                need(valid_sha(a[1]), f"{key} 观测摘要格式错误")
    mean = statistics.fmean
    result = {
        "methods": methods,
        "selection": conditions,
        "pairs": len(records) // 2,
        "scenes": len(scenes),
        "seeds": seeds,
        "reps": reps,
        "metrics": {},
        "scope": c["scope"],
        "files": {p.name: digest(p) for p in paths},
        "observations_checked": bool(c.get("observation_id")),
        "best_steps": {m + "@" + s: x["best_step"] for (m, s), x in models.items()},
    }
    for k, spec in specs.items():

        def compare(sc, sd):
            a, b = [
                mean(mean(mean(records[x, y, z, m][0][k] for z in reps) for x in sc) for y in sd)
                for m in methods
            ]
            gain = (b - a) * (1 if spec["better"] == "high" else -1)
            return dict(
                base=a,
                new=b,
                delta=b - a,
                gain=gain,
                relative_pct=(100 * gain / a if a > 0 and spec.get("ratio") else None),
            )

        by_seed = {s: compare(scenes, [s]) for s in seeds}
        by_scene = {x: compare([x], seeds) for x in scenes}
        obj = dict(
            **compare(scenes, seeds),
            by_seed=by_seed,
            by_scene=by_scene,
            unit=spec["unit"],
            better=spec["better"],
            improved=sum(x["gain"] > 0 for x in by_scene.values()),
            worse=[x for x in scenes if by_scene[x]["gain"] < 0],
        )
        if "min_gain" in spec:
            obj["failed_seeds"] = [
                s
                for s, v in by_seed.items()
                if v["gain"] < spec["min_gain"]
                or (spec.get("strict") and v["gain"] == spec["min_gain"])
            ]
        result["metrics"][k] = obj
    return result


def report(r):
    rows = [
        "# 配对复算记录",
        "",
        r["scope"],
        "",
        f"{r['methods'][0]} → {r['methods'][1]}，{r['scenes']} 景，共 {r['pairs']} 对。先平均场景内重复，再平均场景和种子。",
        "",
        "|指标|范围|基线|改进组|改进组减基线|",
        "|---|---|---:|---:|---:|",
    ]
    for k, m in r["metrics"].items():
        for seed, v in [("总体", m), *m["by_seed"].items()]:
            rows.append(
                f"|{k} {m['unit']}|{seed}|{v['base']:.6f}|{v['new']:.6f}|{v['delta']:+.6f}|"
            )
    for k, m in r["metrics"].items():
        rows += [
            "",
            f"{k} 有 {m['improved']} 景改善。"
            + ("退化场景为" + "、".join(m["worse"]) + "。" if m["worse"] else "没有场景退化。"),
        ]
        if "failed_seeds" in m:
            rows.append(
                "未达标的种子为" + "、".join(m["failed_seeds"]) + "。"
                if m["failed_seeds"]
                else "各训练种子均达到预设条件。"
            )
    if not r["observations_checked"]:
        rows += ["", "未提供观测标识，仅核对配对键。"]
    if not r["best_steps"]:
        rows += ["", "未提供检查点清单，未核对初始化。"]
    return "\n".join(rows) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    r = paired(a.config)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "paired.json").write_text(
        json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    (a.out / "配对复算.md").write_text(report(r), encoding="utf8")
    if any(v.get("failed_seeds") for v in r["metrics"].values()):
        raise SystemExit("存在未达标种子，请查看报告")


if __name__ == "__main__":
    main()

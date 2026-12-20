# ruff: noqa: E402  # Standalone checkout, imports follow local path setup.
"""Offline end-to-end tests using only generated data."""

import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "research-studio-zh" / "scripts"))
import atlas
import audit
import bind
import brief
import figure
import gallery
import paired
import review
import schematic
from demo import HERE, demo, save
from paired import load


class Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        demo(cls.d)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_summary(self):
        result = load(self.d / "paired.json")
        self.assertEqual(result["pairs"], 48)
        self.assertEqual(result["metrics"]["psnr"]["improved"], 8)
        self.assertEqual(result["metrics"]["angle"]["improved"], 12)

    def test_pair_gap(self):
        cfg = load(self.d / "study.json")
        cfg["reps"].append(2)
        save(self.d / "bad.json", cfg)
        with self.assertRaisesRegex(ValueError, "缺少配对"):
            paired.paired(self.d / "bad.json")

    def test_spectrum(self):
        with np.load(self.d / "sample.npz") as z:
            y = z["prediction"][50:59, 92:101].mean(axis=(0, 1))
            b = load(self.d / "cube/panel.json")["band"]
            self.assertEqual(z["wavelength"][b], 665)
        dat = paired.read_csv(self.d / "cube/panel.csv")
        np.testing.assert_allclose(y, [float(r["prediction"]) for r in dat])

    def test_window(self):
        cfg = load(self.d / "cube.json")
        for changes in [{"center": [0, 0]}, {"focus": 666}, {"window": 8}]:
            with self.assertRaises(ValueError):
                atlas.cube(self.d / "sample.npz", {**cfg, **changes})

    def test_mismatched_shapes(self):
        np.savez(
            self.d / "bad.npz",
            reference=np.ones((4, 3, 3)),
            prediction=np.ones((4, 3, 4)),
            wavelength=np.arange(3),
        )
        with self.assertRaises(ValueError):
            atlas.cube(self.d / "bad.npz", {})

    def test_negative_sign(self):
        r = load(self.d / "paired.json")
        r["metrics"]["angle"]["by_scene"]["S01"]["gain"] *= -1
        save(self.d / "wrong.json", r)
        with self.assertRaisesRegex(ValueError, "方向"):
            atlas.comparison(self.d / "wrong.json", load(self.d / "compare.json"))
        atlas.plt.close("all")

    def test_ablation(self):
        cfg = load(self.d / "ablation.json")
        cfg["variants"].pop()
        with self.assertRaisesRegex(ValueError, "不完整"):
            atlas.ablation(self.d / "ablation.csv", cfg)

    def test_review_clean(self):
        x = review.review(HERE / "review.json")
        self.assertFalse(x["warnings"])
        self.assertEqual(len(x["claims"]), 2)

    def test_review_conflict(self):
        cfg = load(HERE / "review.json")
        note = (HERE / "note.md").read_text(encoding="utf8")
        (self.d / "note.md").write_text(
            note.replace("共含 12", "共含 14").replace("G =", "F =") + " [@unknown]",
            encoding="utf8",
        )
        save(self.d / "review.json", cfg)
        self.assertEqual(
            {r["rule"] for r in review.review(self.d / "review.json")["warnings"]},
            {"formula", "conflict", "missing"},
        )

    def test_native(self):
        pages, details, issues = audit.pptx(self.d / "slides/brief.pptx")
        self.assertEqual(issues, [])
        self.assertEqual(len(pages), 2)
        self.assertEqual(details[0]["tables"], 1)
        self.assertTrue(all(i["notes_chars"] for i in details))
        web = (self.d / "slides/brief.html").read_text(encoding="utf8")
        for row in load(self.d / "brief.json")["pages"][0]["table"]:
            for cell in row:
                self.assertIn(cell, pages[0])
                self.assertIn(cell, web)

    def test_shrink(self):
        log = []
        self.assertLess(brief.fit("测" * 29, 1150, 76, 40, 30, log, "标题"), 40)
        self.assertEqual(len(log), 1)
        with self.assertRaisesRegex(ValueError, "拆页"):
            brief.fit("测" * 60, 1150, 76, 40, 30, log, "标题")

    def test_diagram(self):
        c = load(HERE / "flow.json")
        self.assertEqual(
            len(ET.parse(self.d / "pipeline.drawio").findall('.//mxCell[@edge="1"]')),
            len(c["edges"]),
        )
        c["nodes"][1]["position"] = c["nodes"][0]["position"]
        with self.assertRaisesRegex(ValueError, "重叠"):
            schematic.graph(c)

    def test_gallery(self):
        cfg = load(self.d / "gallery.json")
        cfg["examples"][0]["title"] = "</script><script>alert(1)</script>"
        save(self.d / "escape.json", cfg)
        gallery.build(self.d / "escape.json", self.d / "escape.html")
        self.assertNotIn("</script><script>", (self.d / "escape.html").read_text(encoding="utf8"))

    def test_bind(self):
        save(
            self.d / "fields.json",
            {
                "data": {"r": "paired.json"},
                "fields": {"x": {"path": "r/metrics/angle/gain", "format": ".4f"}},
            },
        )
        src = self.d / "raw.md"
        src.write_text("[[rs:x]]", encoding="utf8")
        out = self.d / "bound.md"
        bind.fill(self.d / "fields.json", src, out)
        self.assertEqual(
            out.read_text(), format(load(self.d / "paired.json")["metrics"]["angle"]["gain"], ".4f")
        )
        with self.assertRaises(ValueError):
            bind.fill(self.d / "fields.json", src, out)

    def test_curve_readout(self):
        cfg = {
            "curve": dict(
                csv="cube/panel.csv",
                x="nm",
                series={"参考": "reference", "重建": "prediction"},
                count=93,
                focus=665,
            )
        }
        save(self.d / "readout.json", cfg)
        _, _, pr = figure.curves(self.d / "readout.json")
        self.assertEqual(pr["index"], 45)


if __name__ == "__main__":
    unittest.main()

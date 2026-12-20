"""Make editable draw.io diagrams from declared positions, directions and logical channels."""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

from paired import load, need


def graph(c):
    root = ET.Element("mxfile", host="app.diagrams.net")
    page = ET.SubElement(root, "diagram", name=c["title"], id="main")
    model = ET.SubElement(
        page, "mxGraphModel", grid="1", gridSize="10", pageWidth="1200", pageHeight="760"
    )
    tree = ET.SubElement(model, "root")
    ET.SubElement(tree, "mxCell", id="0")
    ET.SubElement(tree, "mxCell", id="1", parent="0")
    boxes = {}
    ids = {}
    seen = set()
    for i, n in enumerate(c["nodes"]):
        name = n["id"]
        w, h = n.get("size", [170, 64])
        x, y = n["position"]
        need(name and name not in ids and n["label"].strip(), "节点编号或标签有误")
        need(
            w > 0 and h > 0 and min(x, y) >= 0 and x + w <= 1200 and y + h <= 760,
            "节点越界 " + name,
        )
        for a, b, d, e in boxes.values():
            need(x + w <= a or y + h <= b or x >= a + d or y >= b + e, "节点重叠 " + name)
        boxes[name] = (x, y, w, h)
        ids[name] = "n" + str(i)
        style = "rounded=0;whiteSpace=wrap;html=0;strokeWidth=1.6;fontSize=16;strokeColor=#154681;fillColor=#ffffff;fontColor=#182536;"
        if n.get("shape") == "lens":
            style += "shape=ellipse;"
        v = ET.SubElement(
            tree, "mxCell", id=ids[name], parent="1", vertex="1", value=n["label"], style=style
        )
        ET.SubElement(
            v,
            "mxGeometry",
            {"as": "geometry", "x": str(x), "y": str(y), "width": str(w), "height": str(h)},
        )
    channels = {"light": "#ae4d24", "data": "#154681", "train": "#555e72"}
    for j, e in enumerate(c["edges"]):
        a, b, k = e["from"], e["to"], e["kind"]
        need(
            a in ids and b in ids and a != b and k in channels and (a, b, k) not in seen,
            "非法或重复连线",
        )
        seen.add((a, b, k))
        style = (
            "edgeStyle=orthogonalEdgeStyle;html=0;endArrow=block;strokeWidth=2;fontSize=14;labelBackgroundColor=#FFFFFF;strokeColor="
            + channels[k]
            + ";"
        )
        if k == "train":
            style += "dashed=1;"
        v = ET.SubElement(
            tree,
            "mxCell",
            id="e" + str(j),
            parent="1",
            edge="1",
            source=ids[a],
            target=ids[b],
            value=e.get("label", ""),
            style=style,
        )
        ET.SubElement(v, "mxGeometry", {"as": "geometry", "relative": "1"})
    need(boxes and seen, "图不能为空")
    return ET.ElementTree(root)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    graph(load(args.config)).write(args.out, encoding="utf-8", xml_declaration=True)

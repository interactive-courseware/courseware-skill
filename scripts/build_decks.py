"""Build editable lesson decks and an offline viewer from course.json and slides.json."""

import argparse
import json
import math
import os
import re
import shutil
import unicodedata
from html import escape
from pathlib import Path

from lecture_pages import URL, lecture_pages
from lesson_activity import activity_markup
from lesson_view import ACCENT_PALETTE, viewer
from course_math import (
    EA_FONT,
    LATIN_FONT,
    MEASURE,
    display,
    measurement_page,
    mixed_block,
    pieces,
    plain_label,
    prepare,
    style_run,
)
from PIL import Image
from pptx import Presentation
from pptx.chart.data import XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ASSETS = Path(__file__).resolve().parents[1] / "assets"
INK, PAPER, WHITE = "172126", "F4F7F7", "FFFFFF"
DARK, DARK_PANEL, MINT = "192328", "202A2E", "82D5C9"
MUTED, LINE = "5E6D73", "D7E0E2"
BLUE, TEAL, TEAL_SOFT = "3268AD", "087F73", "DFF1ED"
GOLD, GOLD_SOFT = "C58A17", "FBF1D8"
ACCENT_CYCLE = (
    ("B7433F", "FBF0EF"),  # Crimson (T01)
    ("3268AD", "E5EDF8"),  # Academic Blue (T02)
    ("087F73", "DFF1ED"),  # Teal
    ("C58A17", "FBF1D8"),  # Ochre Gold
    ("465D68", "EAEFF1"),  # Slate
)
W, H = 13.6, 8.5
COMPAT_IMPRESS = False

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"


def color(value):
    return RGBColor.from_string(value)


def box(slide, x, y, w, h, shade, border=None, border_pt=0.75, rounded=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        shape.adjustments[0] = 0.03
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(shade)
    if border:
        shape.line.color.rgb = color(border)
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    effect_refs = shape._element.xpath("./p:style/a:effectRef")
    if effect_refs:
        effect_refs[0].set("idx", "0")
    return shape


def circle(slide, x, y, d, shade):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(shade)
    shape.line.fill.background()
    effect_refs = shape._element.xpath("./p:style/a:effectRef")
    if effect_refs:
        effect_refs[0].set("idx", "0")
    return shape


def width_units(value):
    return sum(1 if unicodedata.east_asian_width(c) in "WFA" else 0.57 for c in value)


def text_block(slide, x, y, w, h, paragraphs, size, shade=INK, bold=False, link=None):
    if any(r"\(" in t for t in paragraphs):
        return mixed_block(slide, x, y, w, h, paragraphs, size, shade, bold, compat_impress=COMPAT_IMPRESS)
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    while size > 12:
        lines = sum(
            max(1, math.ceil(width_units(t) * size / (w * 69))) for t in paragraphs
        )
        if lines * size * 1.36 + (len(paragraphs) - 1) * size * 0.45 <= h * 72:
            break
        size -= 1
    for index, value in enumerate(paragraphs):
        p = frame.add_paragraph() if index else frame.paragraphs[0]
        p.space_after = Pt(size * 0.45 if index + 1 < len(paragraphs) else 0)
        p.line_spacing = 1.24
        run = p.add_run()
        run.text = value
        style_run(run, size, shade, bold)
        if link:
            run.hyperlink.address = link
    return shape


def natural_height(paragraphs, width, size, bold=False):
    if not paragraphs:
        return 0
    spec = {
        "paragraphs": [list(pieces(t)) for t in paragraphs],
        "width": width * 96,
        "height": 2400,
        "size": size,
        "color": "#" + INK,
        "bold": bold,
    }
    return measurement_page().evaluate(MEASURE, spec)["used"] / 96


def _set_shape_rect(sp, x, y, w, h):
    xfrm = sp.find(f"{{{P_NS}}}spPr/{{{A_NS}}}xfrm")
    if xfrm is None:
        return
    off = xfrm.find(f"{{{A_NS}}}off")
    ext = xfrm.find(f"{{{A_NS}}}ext")
    if off is not None:
        off.set("x", str(int(Inches(x))))
        off.set("y", str(int(Inches(y))))
    if ext is not None:
        ext.set("cx", str(int(Inches(w))))
        ext.set("cy", str(int(Inches(h))))


def _make_rect_xml(shape_id, name, x, y, w, h, shade):
    from lxml import etree as ET

    sp = ET.Element(f"{{{P_NS}}}sp")
    nv = ET.SubElement(sp, f"{{{P_NS}}}nvSpPr")
    ET.SubElement(nv, f"{{{P_NS}}}cNvPr", id=str(shape_id), name=name)
    ET.SubElement(nv, f"{{{P_NS}}}cNvSpPr")
    ET.SubElement(nv, f"{{{P_NS}}}nvPr")
    spPr = ET.SubElement(sp, f"{{{P_NS}}}spPr")
    xfrm = ET.SubElement(spPr, f"{{{A_NS}}}xfrm")
    ET.SubElement(xfrm, f"{{{A_NS}}}off", x=str(int(Inches(x))), y=str(int(Inches(y))))
    ET.SubElement(xfrm, f"{{{A_NS}}}ext", cx=str(int(Inches(w))), cy=str(int(Inches(h))))
    prst = ET.SubElement(spPr, f"{{{A_NS}}}prstGeom", prst="rect")
    ET.SubElement(prst, f"{{{A_NS}}}avLst")
    fill = ET.SubElement(spPr, f"{{{A_NS}}}solidFill")
    ET.SubElement(fill, f"{{{A_NS}}}srgbClr", val=shade)
    ln = ET.SubElement(spPr, f"{{{A_NS}}}ln")
    ET.SubElement(ln, f"{{{A_NS}}}noFill")
    return sp


def configure_master_chrome(prs, accent):
    """Put static paper canvas, header/footer bands, and theme fonts on the Slide Master."""
    from lxml import etree as ET

    theme_part = None
    for rel in prs.slide_masters[0].part.rels.values():
        if "theme" in rel.reltype:
            theme_part = rel.target_part
            break
    if theme_part is not None:
        theme = ET.fromstring(theme_part.blob)
        clr = theme.find(f".//{{{A_NS}}}clrScheme")
        if clr is not None:
            accent1 = clr.find(f"{{{A_NS}}}accent1/{{{A_NS}}}srgbClr")
            if accent1 is not None:
                accent1.set("val", accent)
        for tag in ("majorFont", "minorFont"):
            node = theme.find(f".//{{{A_NS}}}fontScheme/{{{A_NS}}}{tag}")
            if node is None:
                continue
            latin = node.find(f"{{{A_NS}}}latin")
            ea = node.find(f"{{{A_NS}}}ea")
            if latin is not None:
                latin.set("typeface", LATIN_FONT)
            if ea is not None:
                ea.set("typeface", EA_FONT)
            for script in node.findall(f"{{{A_NS}}}font"):
                if script.attrib.get("script") == "Hans":
                    script.set("typeface", EA_FONT)
        theme_part._blob = ET.tostring(theme, xml_declaration=True, encoding="UTF-8", standalone=True)

    master = prs.slide_masters[0]
    bg = master.background.fill
    bg.solid()
    bg.fore_color.rgb = color(PAPER)

    sp_tree = master.shapes._spTree
    for sp in list(sp_tree.findall(f"{{{P_NS}}}sp")):
        cnv = sp.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr")
        if cnv is not None and cnv.attrib.get("name", "").startswith("CWChrome_"):
            sp_tree.remove(sp)

    chrome_shapes = [
        (901, "CWChrome_TopBar", 0, 0, W, 0.56, WHITE),
        (902, "CWChrome_TopRule", 0, 0.55, W, 0.014, LINE),
        (903, "CWChrome_BookMark", 0.34, 0.14, 0.09, 0.28, accent),
        (904, "CWChrome_FooterBar", 0, 7.98, W, 0.52, WHITE),
        (905, "CWChrome_FooterRule", 0, 7.98, W, 0.014, LINE),
    ]
    insert_at = 2
    for sid, name, cx, cy, cw, ch, shade in chrome_shapes:
        sp_tree.insert(insert_at, _make_rect_xml(sid, name, cx, cy, cw, ch, shade))
        insert_at += 1

    layouts = prs.slide_layouts
    layout_names = {
        0: "课程 · 问题封面",
        1: "课程 · 标题与正文",
        2: "课程 · 深色章节过渡",
        3: "课程 · 双栏对比",
        5: "课程 · 仅标题",
        6: "课程 · 空白画布",
    }
    for idx, label in layout_names.items():
        if idx < len(layouts):
            layouts[idx].name = label
            ltree = layouts[idx].shapes._spTree
            for sp in list(ltree.findall(f"{{{P_NS}}}sp")):
                cnv = sp.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}cNvPr")
                if cnv is not None and cnv.attrib.get("name") in {"页脚分隔线", "章节标记"}:
                    ltree.remove(sp)
            for sp in ltree.findall(f"{{{P_NS}}}sp"):
                ph = sp.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}nvPr/{{{P_NS}}}ph")
                if ph is None:
                    continue
                ptype = ph.attrib.get("type", "")
                if idx == 0 and ptype == "ctrTitle":
                    _set_shape_rect(sp, 0.64, 1.85, 6.7, 2.0)
                elif idx == 0 and ptype == "subTitle":
                    _set_shape_rect(sp, 0.64, 4.05, 6.7, 1.5)
                elif idx == 1 and ptype == "title":
                    _set_shape_rect(sp, 0.56, 1.05, 12.48, 0.85)
                elif idx == 1 and ptype == "":
                    _set_shape_rect(sp, 0.56, 2.05, 12.48, 5.55)
                elif ptype == "dt":
                    _set_shape_rect(sp, 0.34, 8.08, 3.0, 0.32)
                elif ptype == "ftr":
                    _set_shape_rect(sp, 3.5, 8.08, 7.6, 0.32)
                elif ptype == "sldNum":
                    _set_shape_rect(sp, 11.9, 8.08, 1.35, 0.32)


def chart(slide, data, x, y, w, h, accent):
    xy = XyChartData()
    series = xy.add_series(plain_label(data["y"]))
    for px, py in data["points"]:
        series.add_data_point(px, py)
    math_labels = [
        f"{direction}　{data[key]}"
        for key, direction in (("x", "横轴"), ("y", "纵轴"))
        if any(is_math for is_math, _ in pieces(data[key]))
    ]
    label_h = min(0.75, natural_height(math_labels, w, 13)) if math_labels else 0
    obj = slide.shapes.add_chart(
        XL_CHART_TYPE.XY_SCATTER_LINES,
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h - label_h),
        xy,
    ).chart
    obj.has_legend = obj.has_title = False
    chart_style = OxmlElement("c:spPr")
    chart_style.append(OxmlElement("a:noFill"))
    obj._chartSpace.insert_element_before(chart_style, "c:txPr", "c:externalData")
    obj.font.name, obj.font.size, obj.font.color.rgb = EA_FONT, Pt(13), color(MUTED)
    for axis, label in ((obj.category_axis, data["x"]), (obj.value_axis, data["y"])):
        axis.has_title = not any(is_math for is_math, _ in pieces(label))
        axis.format.line.color.rgb = color("A8B7BB")
        axis.tick_labels.font.size = Pt(12)
        if axis.has_title:
            axis.axis_title.text_frame.text = label
            axis.axis_title.text_frame.paragraphs[0].font.size = Pt(13)
            axis.axis_title.text_frame.paragraphs[0].font.name = EA_FONT
    for axis in (obj.category_axis, obj.value_axis):
        axis.has_major_gridlines = True
        axis.major_gridlines.format.line.color.rgb = color("DCE4E5")
        axis.major_gridlines.format.line.width = Pt(0.6)
    line = obj.series[0]
    line.smooth = False
    line.format.line.color.rgb = color(accent)
    line.format.line.width = Pt(2.6)
    line.marker.style = XL_MARKER_STYLE.CIRCLE
    line.marker.size = 5
    line.marker.format.fill.solid()
    line.marker.format.fill.fore_color.rgb = color(accent)
    line.marker.format.line.color.rgb = color(WHITE)
    if math_labels:
        text_block(slide, x, y + h - label_h, w, label_h, math_labels, 13, MUTED)


def sample_table(slide, data, x, y, w):
    points = data["points"]
    if not points:
        return
    indices = sorted({0, len(points) // 2, len(points) - 1})
    rows = [[plain_label(data["x"]), plain_label(data["y"])]] + [
        [f"{v:.5g}" for v in points[i]] for i in indices
    ]
    table = slide.shapes.add_table(
        len(rows), 2, Inches(x), Inches(y), Inches(w), Inches(0.35 * len(rows))
    ).table
    for i, values in enumerate(rows):
        for j, value in enumerate(values):
            cell = table.cell(i, j)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.margin_left = cell.margin_right = Inches(0.10)
            cell.fill.solid()
            cell.fill.fore_color.rgb = color("EAF0F1" if i == 0 else WHITE)
            cell.text = value
            p = cell.text_frame.paragraphs[0]
            style_run(p.runs[0], 13, INK, i == 0)
            p.space_before = p.space_after = Pt(0)


def slide_chrome(slide, course, lesson, number, total, section, accent):
    box(slide, 0, 0.545, W * number / total, 0.032, accent)
    course_width = min(5.4, max(1.2, width_units(course["title"]) * 0.19 + 0.22))
    text_block(slide, 0.52, 0.13, course_width, 0.34, [course["title"]], 14, INK, True)
    text_block(
        slide,
        0.58 + course_width,
        0.14,
        W - course_width - 1.0,
        0.34,
        [plain_label(lesson["title"])],
        13,
        MUTED,
    )
    text_block(slide, 0.36, 8.10, 11.4, 0.30, [plain_label(section)], 12, MUTED)
    text_block(
        slide, 11.95, 8.10, 1.30, 0.30, [f"{number:02d} / {total:02d}"], 12, MUTED, True
    )


def section_heading(slide, number, section, title, top, title_h, accent):
    box(slide, 0.56, top + 0.12, 0.42, 0.04, accent)
    text_block(slide, 1.08, top, 11.80, 0.34, [f"{number:02d} · {section}"], 14, MUTED, True)
    text_block(slide, 0.56, top + 0.40, 12.48, title_h, [title], 32, INK, True)


def section_divider_page(slide, page, ordinal):
    """Dark charcoal section divider matching numerical-methods .section-slide."""
    box(slide, 0, 0.56, W, 7.42, DARK)
    sec_num = page.get("section_number", "01")
    # Giant subtle watermark number in bottom-right
    text_block(slide, 9.6, 4.15, 3.6, 3.4, [sec_num], 160, "263339", True)

    text_block(
        slide,
        0.72,
        1.55,
        10.0,
        0.38,
        [f"{page['section']}  ·  第 {ordinal} 讲"],
        15,
        MINT,
        True,
    )
    title_h = min(1.80, max(0.80, natural_height([page["title"]], 10.6, 44, True)))
    text_block(slide, 0.72, 2.02, 10.6, title_h, [page["title"]], 44, WHITE, True)
    desc_y = 2.15 + title_h
    if page.get("body"):
        text_block(slide, 0.72, desc_y, 9.6, 0.95, page["body"], 18, "C2CDD0")

    route = page.get("route") or []
    if route:
        ry = max(5.15, desc_y + 1.15)
        box(slide, 0.72, ry, 12.16, 0.015, "43535A")
        col_w = 12.16 / len(route)
        for idx, item in enumerate(route, 1):
            rx = 0.72 + (idx - 1) * col_w
            circle(slide, rx, ry - 0.06, 0.13, MINT)
            text_block(slide, rx, ry + 0.20, col_w - 0.25, 0.28, [f"{idx:02d}"], 12, MINT, True)
            text_block(slide, rx, ry + 0.50, col_w - 0.25, 1.35, [item], 15, WHITE, True)


def cover_page(slide, page, cover, ordinal, course, accent):
    title = page["title"]
    title_h = min(2.30, max(0.95, natural_height([title], 6.60, 40, True)))
    body_h = min(1.55, max(0.50, natural_height(page["body"], 6.45, 20)))
    block_h = 0.52 + title_h + 0.24 + body_h + 1.20
    top = 0.72 + (7.10 - block_h) / 2
    text_block(
        slide,
        0.64,
        top,
        6.60,
        0.36,
        [f"第 {ordinal} 讲  ·  " + page["section"]],
        15,
        accent,
        True,
    )
    text_block(slide, 0.64, top + 0.48, 6.60, title_h, [title], 40, INK, True)
    body_top = top + 0.54 + title_h
    text_block(slide, 0.64, body_top, 6.50, body_h + 0.12, page["body"], 20, "3C4B52")
    meta = body_top + body_h + 0.30
    box(slide, 0.64, meta, 6.45, 0.015, LINE)
    creators = "、".join(c["name"] for c in course.get("creators", []))
    text_block(slide, 0.64, meta + 0.16, 0.75, 0.32, ["教材"], 13, INK, True)
    text_block(slide, 1.42, meta + 0.15, 5.70, 0.62, [page["book"]], 14, MUTED)
    if creators:
        text_block(slide, 0.64, meta + 0.76, 0.95, 0.32, ["课程团队"], 13, INK, True)
        text_block(slide, 1.62, meta + 0.75, 5.45, 0.34, [creators], 14, MUTED)

    hero = page.get("hero")
    box(slide, 7.45, 1.50, 5.55, 5.40, WHITE, border=LINE, border_pt=0.75, rounded=True)
    box(slide, 7.45, 1.50, 5.55, 0.06, accent)
    if hero and hero.get("points"):
        if hero.get("title"):
            text_block(slide, 7.70, 1.74, 5.05, 0.42, [hero["title"]], 15, INK, True)
        chart(slide, hero, 7.62, 2.22, 5.20, 4.45, accent)
    else:
        with Image.open(cover) as img:
            scale = min(5.10 / img.width, 4.50 / img.height)
            w, h = img.width * scale, img.height * scale
        slide.shapes.add_picture(
            str(cover),
            Inches(10.22 - w / 2),
            Inches(4.22 - h / 2),
            width=Inches(w),
            height=Inches(h),
        )


def band(slide, x, y, w, h, paragraphs, size, accent, kind="callout"):
    if kind == "equation":
        box(slide, x, y, w, h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, 0.08, h, accent)
        text_block(slide, x + 0.28, y + 0.12, w - 0.50, h - 0.24, paragraphs, size, INK)
    elif kind == "result":
        box(slide, x, y, w, h, TEAL_SOFT)
        box(slide, x, y, 0.08, h, TEAL)
        label_w = 1.05
        text_block(slide, x + 0.24, y + 0.14, label_w, 0.36, ["核心结论"], 14, "113833", True)
        text_block(slide, x + 0.24 + label_w, y + 0.12, w - 0.48 - label_w, h - 0.24, paragraphs, size, "1F4D47")
    else:
        box(slide, x, y, w, h, GOLD_SOFT)
        box(slide, x, y, 0.08, h, GOLD)
        label_w = 0.80
        text_block(slide, x + 0.24, y + 0.14, label_w, 0.36, ["要点"], 15, INK, True)
        text_block(
            slide,
            x + 0.24 + label_w,
            y + 0.13,
            w - 0.48 - label_w,
            h - 0.26,
            paragraphs,
            size,
            "4F3A0C",
        )


def theorem_or_definition_page(slide, number, page, accent):
    """Two-column Theorem / Definition + Conditions/Corollary layout matching numerical-methods T02."""
    is_thm = bool(page.get("theorem"))
    data = page["theorem"] if is_thm else page["definition"]
    bar_color = accent if is_thm else BLUE
    badge = "定理" if is_thm else "定义"
    body = [data["statement"], *page.get("body", [])]
    eq = data.get("equation") or page.get("equation")
    conds = data.get("conditions") or []
    cor = data.get("corollary")
    remark = data.get("remark")

    x, width = 0.56, 12.48
    title_h = min(1.02, max(0.56, natural_height([page["title"]], width, 32, True)))
    header_h = 0.40 + title_h + 0.18
    footer_h = min(1.20, max(0.68, natural_height([remark], width - 1.4, 17) + 0.24)) if remark else 0
    gap = 0.20 if footer_h else 0
    remaining = 7.04 - header_h - gap - footer_h

    content_h = min(remaining, 4.90)
    top = 0.78 + (remaining - content_h) / 2
    section_heading(slide, number, page["section"], page["title"], top, title_h, accent)
    y = top + header_h

    if conds:
        col_gap = 0.30
        col_w = (width - col_gap) / 2
        # Left Theorem/Definition box
        box(slide, x, y, col_w, content_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, 0.08, content_h, bar_color)
        text_block(slide, x + 0.30, y + 0.22, 1.2, 0.28, [badge], 12, bar_color, True)
        text_block(slide, x + 0.30, y + 0.52, col_w - 0.54, 0.48, [data["name"]], 21, bar_color, True)
        eq_h = min(1.25, max(0.72, natural_height([display(eq)], col_w - 0.80, 19) + 0.22)) if eq else 0
        stmt_h = max(0.80, content_h - 1.28 - (eq_h + 0.20 if eq else 0))
        text_block(slide, x + 0.30, y + 1.06, col_w - 0.54, stmt_h, body, 18, INK)
        if eq:
            ey = y + content_h - eq_h - 0.22
            box(slide, x + 0.30, ey, col_w - 0.54, eq_h, PAPER)
            box(slide, x + 0.30, ey, 0.06, eq_h, bar_color)
            text_block(slide, x + 0.48, ey + 0.10, col_w - 0.82, eq_h - 0.18, [display(eq)], 19, INK)

        # Right Conditions & Corollary panel
        rx = x + col_w + col_gap
        box(slide, rx, y, col_w, content_h, WHITE, border=LINE, border_pt=0.75, rounded=True)
        cond_title = data.get("conditions_title") or ("成立条件与推论" if is_thm else "关键要点与判据")
        text_block(slide, rx + 0.28, y + 0.26, col_w - 0.56, 0.44, [cond_title], 20, INK, True)
        cor_h = min(1.15, max(0.68, natural_height([display(cor)], col_w - 0.80, 18) + 0.20)) if cor else 0
        list_h = max(1.0, content_h - 1.02 - (cor_h + 0.24 if cor else 0))
        row_h = list_h / len(conds)
        cy = y + 0.82
        for idx, cond in enumerate(conds, 1):
            circle(slide, rx + 0.28, cy + 0.04, 0.28, bar_color)
            text_block(slide, rx + 0.28, cy + 0.05, 0.28, 0.26, ["✓" if is_thm else str(idx)], 12, WHITE, True)
            text_block(slide, rx + 0.68, cy, col_w - 0.96, max(0.36, row_h - 0.06), [cond], 17, INK)
            cy += row_h
        if cor:
            cy_cor = y + content_h - cor_h - 0.22
            box(slide, rx + 0.28, cy_cor, col_w - 0.56, cor_h, PAPER)
            box(slide, rx + 0.28, cy_cor, 0.06, cor_h, bar_color)
            text_block(slide, rx + 0.46, cy_cor + 0.10, col_w - 0.82, cor_h - 0.18, [display(cor)], 18, INK)
    else:
        box(slide, x, y, width, content_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, 0.08, content_h, bar_color)
        text_block(slide, x + 0.34, y + 0.24, 1.2, 0.28, [badge], 12, bar_color, True)
        text_block(slide, x + 0.34, y + 0.54, width - 0.68, 0.48, [data["name"]], 22, bar_color, True)
        eq_h = min(1.30, max(0.75, natural_height([display(eq)], width - 0.90, 21) + 0.24)) if eq else 0
        text_block(slide, x + 0.34, y + 1.10, width - 0.68, max(0.80, content_h - 1.32 - eq_h), body, 19, INK)
        if eq:
            ey = y + content_h - eq_h - 0.22
            box(slide, x + 0.34, ey, width - 0.68, eq_h, PAPER)
            box(slide, x + 0.34, ey, 0.07, eq_h, bar_color)
            text_block(slide, x + 0.54, ey + 0.10, width - 0.98, eq_h - 0.18, [display(eq)], 21, INK)

    if remark:
        band(slide, x, y + content_h + gap, width, footer_h, [remark], 17, accent, kind="result")


def proof_page(slide, number, page, accent):
    """Structured Proof Flow slide matching numerical-methods T02 .proof-flow."""
    proof = page["proof"]
    steps = proof.get("steps", []) if isinstance(proof, dict) else proof
    qed = proof.get("qed", "") if isinstance(proof, dict) else ""
    body = list(page.get("body", []))
    eq = page.get("equation")

    x, width = 0.56, 12.48
    title_h = min(1.02, max(0.56, natural_height([page["title"]], width, 32, True)))
    header_h = 0.40 + title_h + 0.18
    footer_text = display(eq) if eq else qed
    footer_h = min(1.30, max(0.70, natural_height([footer_text], width - 1.4, 19) + 0.26)) if footer_text else 0
    gap = 0.20 if footer_h else 0
    remaining = 7.04 - header_h - gap - footer_h

    intro_h = min(natural_height(body, width, 18) + 0.12, remaining * 0.24) if body else 0
    content_h = remaining
    top = 0.78
    section_heading(slide, number, page["section"], page["title"], top, title_h, accent)
    y = top + header_h
    if body:
        text_block(slide, x, y, width, intro_h, body, 18, "36454B")
    draw_steps(slide, steps, x, y + intro_h, width, content_h - intro_h, accent)
    if footer_text:
        band(slide, x, y + content_h + gap, width, footer_h, [footer_text], 19, accent, kind="result")


def example_page(slide, number, page, accent):
    """Structured Worked Example slide: warm gold problem card + iterative steps + teal check strip."""
    ex = page["example"]
    ex_name = ex.get("name") or "典型例题"
    ex_problem = ex.get("problem") or ""
    steps = ex.get("steps") or []
    answer = ex.get("answer") or ""
    body = [p for p in [ex_problem, *page.get("body", [])] if p]
    eq = page.get("equation")

    x, width = 0.56, 12.48
    title_h = min(0.92, max(0.54, natural_height([page["title"]], width, 30, True)))
    header_h = 0.36 + title_h + 0.14
    footer_text = answer if answer else (display(eq) if eq else "")
    footer_h = min(1.05, max(0.62, natural_height([footer_text], width - 1.5, 16) + 0.22)) if footer_text else 0
    gap = 0.16 if footer_h else 0
    remaining = 7.04 - header_h - gap - footer_h

    prob_text_h = natural_height(body, width - 0.60, 16) if body else 0
    prob_h = min(max(0.88, prob_text_h + 0.48), remaining * 0.34)
    steps_gap = 0.14
    steps_h = max(1.80, remaining - prob_h - steps_gap)

    top = 0.78
    section_heading(slide, number, page["section"], page["title"], top, title_h, accent)
    y = top + header_h

    # Warm gold problem header card
    box(slide, x, y, width, prob_h, GOLD_SOFT, border="E6D5A7", border_pt=0.75)
    box(slide, x, y, 0.08, prob_h, GOLD)
    text_block(slide, x + 0.26, y + 0.10, width - 0.52, 0.30, [f"典型例题 · {ex_name}"], 14, "8C5E08", True)
    if body:
        text_block(slide, x + 0.26, y + 0.40, width - 0.52, max(0.38, prob_h - 0.46), body, 16, "48350C")

    if steps:
        draw_steps(slide, steps, x, y + prob_h + steps_gap, width, steps_h, GOLD)

    if footer_text:
        fy = y + prob_h + steps_gap + steps_h + gap
        box(slide, x, fy, width, footer_h, TEAL_SOFT)
        box(slide, x, fy, 0.08, footer_h, TEAL)
        label_w = 1.25
        text_block(slide, x + 0.24, fy + 0.14, label_w, 0.34, ["结论与核验"], 14, "113833", True)
        text_block(slide, x + 0.24 + label_w, fy + 0.11, width - 0.48 - label_w, footer_h - 0.20, [footer_text], 16, "1F4D47")


def make_deck(path, course, lesson, content, book, cover, ordinal):
    accent, _ = ACCENT_CYCLE[(ordinal - 1) % len(ACCENT_CYCLE)]
    prs = Presentation(ASSETS / "lecture-template.pptx")
    for item in list(prs.slides._sldIdLst):
        prs.part.drop_rel(item.rId)
        prs.slides._sldIdLst.remove(item)
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs._element.sldSz.set("type", "custom")
    prs.core_properties.title = lesson["title"]
    prs.core_properties.author = "、".join(p["name"] for p in course["creators"])
    configure_master_chrome(prs, accent)

    pages = lecture_pages(course, lesson, content, book)
    for number, page in enumerate(pages, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide_chrome(slide, course, lesson, number, len(pages), page["section"], accent)
        if page["layout"] == "cover":
            cover_page(slide, page, cover, ordinal, course, accent)
        elif page["layout"] == "section":
            section_divider_page(slide, page, ordinal)
        elif page["layout"] in {"theorem", "definition"}:
            theorem_or_definition_page(slide, number, page, accent)
        elif page["layout"] == "proof":
            proof_page(slide, number, page, accent)
        elif page["layout"] == "example":
            example_page(slide, number, page, accent)
        else:
            teaching_page(slide, number, page, content["checkpoint"], accent)
        notes = [page.get("notes", ""), *page.get("links", [])]
        if any(notes):
            slide.notes_slide.notes_text_frame.text = "\n".join(filter(None, notes))
    prs.save(path)
    return pages


def teaching_page(slide, number, page, checkpoint, accent):
    kind = page["layout"]
    diagram, eq = page.get("diagram"), page.get("equation")
    panels, steps = page.get("panels", []), page.get("steps", [])
    body = list(page["body"])
    if panels and (diagram or steps):
        body.extend(p["title"] + "　" + p["text"] for p in panels)
        panels = []

    callout = []
    if kind == "checkpoint":
        callout = [checkpoint["prompt"] + "（" + checkpoint["unit"] + "）"]
    elif kind in {"experiment", "text", "comparison"} and not eq and len(body) > 1:
        callout = [body.pop()]

    # Statement-board mode for equation-focused slides (2+ body paragraphs, no diagram/steps/panels)
    use_statement_board = bool(eq and not diagram and not steps and not panels and kind == "equation" and len(body) >= 2)

    x, width = 0.56, 12.48
    narrative_w = 6.30 if diagram else width
    title_h = min(1.02, max(0.56, natural_height([page["title"]], width, 32, True)))
    header_h = 0.40 + title_h + 0.18

    footer_h = 0.54 if page.get("links") else 0
    if eq and not use_statement_board:
        footer_h = min(
            1.90, max(0.76, natural_height([display(eq)], width - 1.40, 22) + 0.28)
        )
    elif callout:
        footer_h = min(
            1.80, max(0.72, natural_height(callout, width - 1.35, 19) + 0.26)
        )
    gap = 0.22 if footer_h else 0
    remaining = 7.04 - header_h - gap - footer_h

    if panels:
        panel_w = (width / len(panels)) - 0.52
        panel_h = max(
            0.34
            + natural_height([p["title"]], panel_w, 20, True)
            + natural_height([p["text"]], panel_w, 17)
            + 0.48
            for p in panels
        )
    else:
        panel_h = 0

    if eq and callout:
        body.extend(callout)
    narrative = body.copy()
    for step in steps:
        narrative.append(step["label"] + "　" + step["text"])
        if step.get("equation"):
            narrative.append(display(step["equation"]))
    text_h = natural_height(narrative, narrative_w - 0.55, 20)
    natural = max(text_h + 0.55, 4.30 if diagram else 2.80 if use_statement_board else 0) + panel_h
    content_h = min(remaining, max(1.45, natural))
    top = 0.78 + (remaining - content_h) / 2
    section_heading(slide, number, page["section"], page["title"], top, title_h, accent)
    y = top + header_h

    if panels:
        # Hairline editorial story-grid (matching numerical-methods T01 .story-grid)
        panel_h = min(panel_h, content_h * 0.80) if body else content_h
        body_h = content_h - panel_h
        if body:
            text_block(slide, x, y, width, max(0.32, body_h - 0.14), body, 20)
        py = y + body_h
        box(slide, x, py, width, 0.015, LINE)
        box(slide, x, py + panel_h, width, 0.015, LINE)
        col_w = width / len(panels)
        for idx, panel in enumerate(panels):
            px = x + idx * col_w
            if idx > 0:
                box(slide, px, py + 0.08, 0.014, panel_h - 0.16, LINE)
            pad_l = 0.28 if idx > 0 else 0.04
            text_block(slide, px + pad_l, py + 0.22, col_w - pad_l - 0.24, 0.28, [f"{idx + 1:02d}"], 13, accent, True)
            head_h = min(panel_h * 0.38, natural_height([panel["title"]], col_w - pad_l - 0.24, 20, True))
            text_block(slide, px + pad_l, py + 0.54, col_w - pad_l - 0.24, head_h, [panel["title"]], 20, INK, True)
            text_block(
                slide,
                px + pad_l,
                py + 0.62 + head_h,
                col_w - pad_l - 0.24,
                max(0.32, panel_h - head_h - 0.78),
                [panel["text"]],
                17,
                MUTED,
            )
    elif use_statement_board:
        # Dark-left / White-right statement board matching numerical-methods .statement-board
        # Expand left column slightly when the formula is long so it never overflows vertically
        eq_display = display(eq)
        left_w = 5.45 if len(eq) > 28 else 4.75
        eq_h_needed = natural_height([eq_display], left_w - 0.86, 20)
        board_h = min(remaining, max(content_h, eq_h_needed + 1.35))
        box(slide, x, y, width, board_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, left_w, board_h, DARK_PANEL)
        text_block(slide, x + 0.34, y + 0.34, left_w - 0.68, 0.32, ["核心关系"], 13, MINT, True)
        eq_y = y + 0.85
        eq_h = max(0.85, board_h - 1.15)
        box(slide, x + 0.34, eq_y, 0.07, min(1.35, eq_h), MINT)
        text_block(slide, x + 0.56, eq_y + 0.06, left_w - 0.86, eq_h, [eq_display], 20, WHITE)
        text_block(
            slide,
            x + left_w + 0.42,
            y + 0.36,
            width - left_w - 0.80,
            board_h - 0.70,
            body,
            20,
            INK,
        )
    elif diagram:
        # Left definition-box (blue bar) + right chart card (accent top bar)
        box(slide, x, y, narrative_w, content_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, 0.08, content_h, BLUE)
        text_block(
            slide, x + 0.30, y + 0.24, narrative_w - 0.54, content_h - 0.44, narrative, 19, INK
        )
        cx, cw = 7.16, 5.88
        box(slide, cx, y, cw, content_h, WHITE, border=LINE, border_pt=0.75, rounded=True)
        box(slide, cx, y, cw, 0.06, accent)
        table_h = 0.35 * (min(3, len(diagram["points"])) + 1)
        chart(slide, diagram, cx + 0.14, y + 0.14, cw - 0.28, max(1.60, content_h - table_h - 0.32), accent)
        sample_table(slide, diagram, cx + 0.16, y + content_h - table_h - 0.10, cw - 0.32)
    elif steps:
        intro_h = (
            min(natural_height(body, width, 19) + 0.14, content_h * 0.34) if body else 0
        )
        if body:
            text_block(slide, x, y, width, intro_h, body, 19, "36454B")
        draw_steps(slide, steps, x, y + intro_h, width, content_h - intro_h, accent)
    elif kind == "reading":
        left_w = 4.40
        box(slide, x, y, width, content_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, left_w, content_h, DARK_PANEL)
        text_block(slide, x + 0.32, y + 0.32, left_w - 0.64, 0.30, ["本讲教材"], 13, MINT, True)
        book_head = body[0] if body else ""
        text_block(slide, x + 0.32, y + 0.72, left_w - 0.64, content_h - 1.0, [book_head], 20, WHITE, True)
        text_block(
            slide,
            x + left_w + 0.40,
            y + 0.34,
            width - left_w - 0.76,
            content_h - 0.66,
            body[1:] or [book_head],
            19,
            INK,
        )
    else:
        # Clean definition/theorem box with crisp 5pt left accent bar
        bar_color = accent if eq else BLUE
        box(slide, x, y, width, content_h, WHITE, border=LINE, border_pt=0.75)
        box(slide, x, y, 0.08, content_h, bar_color)
        text_block(slide, x + 0.34, y + 0.28, width - 0.68, content_h - 0.52, body, 20, INK)

    after = y + content_h + gap
    if eq and not use_statement_board:
        band(slide, x, after, width, footer_h, [display(eq)], 22, accent, kind="result" if steps else "equation")
    elif callout:
        band(slide, x, after, width, footer_h, callout, 19, accent, kind="callout")
    elif page.get("links"):
        links = page["links"]
        cell = width / len(links)
        for i, link in enumerate(links):
            text_block(
                slide,
                x + cell * i,
                after,
                cell - 0.10,
                0.50,
                [f"教材来源 {i + 1} ↗"],
                15,
                accent,
                True,
                link,
            )


def draw_steps(slide, steps, x, y, width, height, accent):
    box(slide, x, y, width, height, WHITE, border=LINE, border_pt=0.75)
    pad_x, pad_y = 0.28, 0.10
    inner_w = width - pad_x * 2
    inner_h = height - pad_y * 2
    label_w = 2.60
    # Detect tall matrix/array formulas in steps and use a tighter base size + 2x2 grid if 4 matrix steps
    has_tall_matrix = any(
        any(tok in (s.get("equation") or "") for tok in (r"\begin{vmatrix}", r"\begin{bmatrix}", r"\begin{pmatrix}", r"\begin{array}"))
        for s in steps
    )
    if has_tall_matrix and len(steps) >= 4:
        # 2x2 structured grid so 4 matrix transformation iterations each get ~2.2 in vertical height without overflow
        cols = 2
        rows = math.ceil(len(steps) / cols)
        cell_w = inner_w / cols
        cell_h = inner_h / rows
        for idx, step in enumerate(steps, 1):
            r = (idx - 1) // cols
            c = (idx - 1) % cols
            cx = x + pad_x + c * cell_w
            cy = y + pad_y + r * cell_h
            if c > 0:
                box(slide, cx - 0.08, cy + 0.06, 0.012, cell_h - 0.12, LINE)
            if r > 0 and c == 0:
                box(slide, x + pad_x, cy, inner_w, 0.012, LINE)
            pad_l = 0.12 if c > 0 else 0.04
            cw = cell_w - pad_l - 0.14
            text_block(slide, cx + pad_l, cy + 0.08, cw, 0.30, [f"{idx:02d}  {step['label']}"], 13, accent, True)
            lines = [step["text"], *([display(step["equation"])] if step.get("equation") else [])]
            text_block(slide, cx + pad_l, cy + 0.38, cw, max(0.80, cell_h - 0.44), lines, 14)
        return
    base_pt = 15 if has_tall_matrix else 18
    values = [
        [s["text"], *([display(s["equation"])] if s.get("equation") else [])]
        for s in steps
    ]
    weights = [
        max(
            natural_height([f"01  {s['label']}"], label_w, 14, True),
            natural_height(lines, inner_w - label_w - 0.35, base_pt),
        )
        + 0.14
        for s, lines in zip(steps, values)
    ]
    cy = y + pad_y
    for idx, (step, lines, weight) in enumerate(zip(steps, values, weights), 1):
        row_h = inner_h * weight / sum(weights)
        if idx > 1:
            box(slide, x + pad_x, cy, inner_w, 0.012, LINE)
        text_block(
            slide,
            x + pad_x,
            cy + 0.08,
            label_w,
            row_h - 0.10,
            [f"{idx:02d}   {step['label']}"],
            14,
            accent,
            True,
        )
        text_block(
            slide,
            x + pad_x + label_w + 0.24,
            cy + 0.06,
            inner_w - label_w - 0.28,
            row_h - 0.08,
            lines,
            base_pt,
        )
        cy += row_h


def render_course_home(root, course, source, book, lessons, page_numbers):
    """Render a numerical-methods-style two-column editorial course home page."""
    home = root / course["entry"]
    home_dir = home.parent
    shared = root / "web/presentation"
    rel_shared = os.path.relpath(shared, home_dir)
    cover_img = next((i for i in course.get("images", []) if i.get("role") == "cover"), None)
    cover_rel = os.path.relpath(root / cover_img["path"], home_dir) if cover_img else ""

    creators = course.get("creators", [])
    creator_names = "、".join(c["name"] for c in creators) or "课程团队"
    creator_orgs = " · ".join(dict.fromkeys(c.get("organization", "") for c in creators if c.get("organization")))

    first_lesson = lessons[0]
    first_target = os.path.relpath(root / first_lesson["entry"], home_dir)
    all_lessons = course.get("lessons", [])
    chapters = course.get("chapters", [])
    chapter_map = {c["id"]: c["title"] for c in chapters}

    # Chapter index items (3-column hairline index like numerical-methods)
    chapter_items = "".join(
        f'<li><span>第 {idx:02d} 章</span><strong>{escape(ch["title"])}</strong></li>'
        for idx, ch in enumerate(chapters, 1)
    )

    # Lesson cards (2-column cards with rotating accent top bar)
    lesson_cards = []
    published_ordinal = 0
    for item in all_lessons:
        status = item.get("status", "published")
        ch_titles = " · ".join(chapter_map.get(cid, "") for cid in item.get("chapter_ids", []) if cid in chapter_map)
        if status == "published":
            published_ordinal += 1
            accent, _ = ACCENT_PALETTE[(published_ordinal - 1) % len(ACCENT_PALETTE)]
            target = os.path.relpath(root / item["entry"], home_dir)
            kind_label = "实验课" if item.get("kind") == "lab" else "理论课"
            lesson_cards.append(
                f'<a class="theory-item theory-item--ready" style="--item-color:{accent}" href="{escape(target)}">'
                f'<span>第 {published_ordinal:02d} 讲</span>'
                f'<div><h3>{escape(item["title"])}</h3>'
                f'<p>{escape(item.get("summary", ""))}</p></div>'
                f'<small>{kind_label}{(" · " + escape(ch_titles)) if ch_titles else ""} →</small></a>'
            )
        else:
            lesson_cards.append(
                f'<article class="theory-item">'
                f'<span>计划中</span>'
                f'<div><h3>{escape(item["title"])}</h3>'
                f'<p>{escape(item.get("summary", ""))}</p></div>'
                f'<small>筹备中</small></article>'
            )

    # Textbook readings & slide coverage mapping cards
    reading_cards = []
    for idx, lesson in enumerate(lessons, 1):
        content = source["lessons"][lesson["id"]]
        reading = content["reading"]
        target = os.path.relpath(root / lesson["entry"], home_dir)
        links = list(
            dict.fromkeys(
                filter(
                    None,
                    [content.get("reading_url"), *URL.findall(reading)],
                )
            )
        )
        refs = " · ".join(
            f'<a href="{escape(url)}" target="_blank" rel="noopener">教材来源 {i} ↗</a>'
            for i, url in enumerate(links, 1)
        )
        topics = []
        slide_numbers = page_numbers[lesson["id"]]
        for group in content.get("coverage", []):
            anchors = "、".join(
                f'<a href="{escape(target)}#{slide_numbers[t]}">{escape(t)}</a>'
                for t in group["titles"]
                if t in slide_numbers
            )
            topics.append(
                f'<li><strong>{escape(group["topic"])}</strong> · {escape(group["reference"])}<br>{anchors}</li>'
            )
        mapping = (
            "<details><summary>本讲教学内容与教材对照</summary><ul>"
            + "".join(topics)
            + "</ul></details>"
            if topics
            else ""
        )
        reading_text = " ".join(line.strip() for line in URL.sub("", reading).splitlines() if line.strip())
        reading_cards.append(
            f'<li class="reading-card">'
            f'<div class="reading-card-head">'
            f'<a href="{escape(target)}">第 {idx:02d} 讲 · {escape(lesson["title"])}</a>'
            f'<span class="reading-refs">{refs}</span></div>'
            f'<p class="reading-scope">{escape(reading_text)}</p>'
            f"{mapping}</li>"
        )

    cover_html = (
        f'<figure class="book-cover-thumb"><img src="{escape(cover_rel)}" alt="{escape(cover_img.get("alt", course["title"]))}"></figure>'
        if cover_rel
        else ""
    )

    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(course["title"])}</title>
  <link rel="icon" href="data:,">
  <link rel="stylesheet" href="{escape(rel_shared)}/catalog.css">
  <link rel="stylesheet" href="{escape(rel_shared)}/katex/katex.min.css">
  <script defer src="{escape(rel_shared)}/katex/katex.min.js"></script>
  <script defer src="{escape(rel_shared)}/lesson-math.js"></script>
</head>
<body>
  <header class="book-header">
    <a class="brand" href="index.html"><span aria-hidden="true"></span>{escape(course["title"])}</a>
    <span class="edition">{escape(creator_orgs or "交互式课程 · 网页课件与可编辑 PPT")}</span>
  </header>

  <main class="book-layout">
    <aside class="book-intro">
      <p class="eyebrow">COURSE OVERVIEW</p>
      <h1>{escape(course["title"])}</h1>
      <p>{escape(course.get("description") or course.get("summary", ""))}</p>
      {cover_html}
      <dl class="book-facts">
        <div><dt>课程章节</dt><dd>{len(chapters)}</dd></div>
        <div><dt>已上线课时</dt><dd>{len(lessons)}</dd></div>
        <div><dt>参考教材</dt><dd><a href="{escape(book["url"])}" target="_blank" rel="noopener">{escape(book["title"])}</a></dd></div>
      </dl>
      <a class="start-btn" href="{escape(first_target)}">开始第一讲 →</a>
      <div class="course-credit">
        <span>课程团队</span>
        <strong>{escape(creator_names)}</strong>
        <small>{escape(creator_orgs or "交互式静态课程仓库")}</small>
      </div>
    </aside>

    <div class="contents">
      <div class="contents-heading">
        <div>
          <p class="eyebrow">COURSE CONTENTS</p>
          <h2>课程目录</h2>
        </div>
        <span class="status"><i aria-hidden="true"></i>{len(lessons)} 个已发布课时 · 含可编辑 PPT</span>
      </div>

      <nav class="track-nav" aria-label="目录跳转">
        <a href="#chapters">章节结构</a>
        <a href="#lectures">课程讲次</a>
        <a href="#textbook-readings">教材与阅读范围</a>
      </nav>

      <section class="track-section" id="chapters">
        <div class="track-heading">
          <div>
            <p class="track-kicker track-kicker--chapter">COURSE CHAPTERS</p>
            <h2>章节结构</h2>
          </div>
          <p>{escape(course.get("summary", ""))}</p>
        </div>
        <ol class="chapter-index-list">{chapter_items}</ol>
      </section>

      <section class="track-section" id="lectures">
        <div class="track-heading">
          <div>
            <p class="track-kicker">INTERACTIVE LESSONS</p>
            <h2>课程讲次</h2>
          </div>
          <p>每讲包含全屏网页交互课件、分步公式推导、随堂自测与可下载编辑的 PowerPoint。</p>
        </div>
        <div class="theory-grid">{"".join(lesson_cards)}</div>
      </section>

      <section class="track-section" id="textbook-readings">
        <div class="track-heading">
          <div>
            <p class="track-kicker track-kicker--reading">TEXTBOOK MAPPING</p>
            <h2>教材与各讲阅读范围</h2>
          </div>
          <p><a href="{escape(book["url"])}" target="_blank" rel="noopener">{escape(book["title"])}</a></p>
        </div>
        <ol class="reading-list">{"".join(reading_cards)}</ol>
      </section>
    </div>
  </main>

  <footer class="book-footer">
    <span>{escape(course["title"])} · {escape(creator_names)}</span>
    <span>支持键盘翻页、缩略概览与 PowerPoint 导出</span>
  </footer>
</body>
</html>
'''


def build(root, compat_impress=False, rebuild_home=True):
    global COMPAT_IMPRESS
    COMPAT_IMPRESS = compat_impress
    course_path = root / "course.json"
    course = json.loads(course_path.read_text())
    source = json.loads((root / "slides.json").read_text())
    book = source["book"]
    lessons = [item for item in course["lessons"] if item["status"] == "published"]
    if set(source["lessons"]) != {item["id"] for item in lessons}:
        raise ValueError("slides.json must match published lesson IDs")
    for lesson_id, content in source["lessons"].items():
        titles = [page["title"] for page in content["slides"]]
        if "coverage" in content:
            mapped = {
                title for group in content["coverage"] for title in group["titles"]
            }
            if len(set(titles)) != len(titles) or mapped != set(titles):
                raise ValueError(
                    f"{lesson_id}: textbook map needs unique slide titles covering all pages. "
                    f"Missing: {sorted(set(titles) - mapped)}. Unknown: {sorted(mapped - set(titles))}."
                )

    shared = root / "web/presentation"
    shared.mkdir(parents=True, exist_ok=True)
    prepare(source, course)
    shutil.copytree(ASSETS / "katex", shared / "katex", dirs_exist_ok=True)
    for name in ("presentation.css", "presentation.js", "lesson-math.js", "catalog.css"):
        shutil.copyfile(ASSETS / name, shared / name)
    include = course["publish"]["include"]
    page_numbers = {}
    for ordinal, lesson in enumerate(lessons, 1):
        entry = root / lesson["entry"]
        folder = entry.parent
        folder.mkdir(parents=True, exist_ok=True)
        activity = folder / "activity.html"
        content = source["lessons"][lesson["id"]]
        if (
            not activity.exists()
            and entry.is_file()
            and 'class="lesson-deck"' not in entry.read_text()
            and 'id="page-text"' not in entry.read_text()
        ):
            shutil.copyfile(entry, activity)
        if activity.exists():
            activity_text = activity.read_text()
            if 'id="presentation-return"' not in activity_text:
                back = '<p id="presentation-return"><a href="index.html">返回互动课件</a></p>'
                activity.write_text(
                    re.sub(
                        r"(<main\b[^>]*>)",
                        lambda m: m[0] + back,
                        activity_text,
                        count=1,
                    )
                )

        if (
            not content["slides"]
            or not content["reading"]
            or not book["url"].startswith("https://")
        ):
            raise ValueError(f"Incomplete lesson {lesson['id']}")
        cover = root / next(i["path"] for i in course["images"] if i["role"] == "cover")
        deck = folder / (lesson["id"] + ".pptx")
        pages = make_deck(deck, course, lesson, content, book, cover, ordinal)
        # Map each teaching slide title to its exact final page number (accounting for section dividers)
        page_numbers[lesson["id"]] = {
            page["title"]: idx
            for idx, page in enumerate(pages, 1)
            if page.get("layout") not in {"cover", "section", "reading"}
        }

        legacy = folder / "slides"
        if legacy.is_dir() and all(
            re.fullmatch(r"[0-9]+\.webp", f.name) for f in legacy.iterdir()
        ):
            shutil.rmtree(legacy)
        legacy_include = str(legacy.relative_to(root)) + "/"
        if legacy_include in include:
            include.remove(legacy_include)
        exercise, scripts = activity_markup(activity)

        def relative(path):
            return os.path.relpath(path, folder)

        entry.write_text(
            viewer(
                course,
                lesson,
                pages,
                content,
                relative(shared),
                relative(root / course["entry"]),
                relative(cover),
                deck.name,
                exercise,
                scripts,
                ordinal,
            )
        )
        for rel in (
            str(shared.relative_to(root)) + "/",
            entry.relative_to(root).as_posix(),
            str(deck.relative_to(root)),
            *([str(activity.relative_to(root))] if activity.exists() else []),
        ):
            if not any(
                rel == item or item.endswith("/") and rel.startswith(item)
                for item in include
            ):
                include.append(rel)
        resource = {
            "id": lesson["id"] + "-pptx",
            "title": lesson["title"] + " · PowerPoint",
            "kind": "document",
            "path": str(deck.relative_to(root)),
            "lesson_ids": [lesson["id"]],
        }
        course["resources"] = [
            r for r in course["resources"] if r["id"] != resource["id"]
        ] + [resource]
    course_path.write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n")

    home = root / course["entry"]
    if rebuild_home:
        home.write_text(render_course_home(root, course, source, book, lessons, page_numbers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course", type=Path)
    parser.add_argument(
        "--compat-impress",
        action="store_true",
        help="Split inline-math paragraphs into measured textboxes for LibreOffice Impress compatibility",
    )
    parser.add_argument(
        "--keep-home",
        action="store_true",
        help="Do not replace the course web/index.html layout",
    )
    args = parser.parse_args()
    build(args.course.resolve(), compat_impress=args.compat_impress, rebuild_home=not args.keep_home)

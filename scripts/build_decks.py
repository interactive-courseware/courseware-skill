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
from lesson_view import viewer
from course_math import (
    MEASURE,
    display,
    measurement_page,
    mixed_block,
    pieces,
    plain_label,
    prepare,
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
INK, RED, PAPER, WHITE = "172126", "B7433F", "F4F7F7", "FFFFFF"
MUTED, LINE = "637177", "D7E0E2"
FONT = "Arial Unicode MS"
W, H = 13.6, 8.5


def color(value):
    return RGBColor.from_string(value)


def box(slide, x, y, w, h, shade):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(shade)
    shape.line.fill.background()
    shape._element.xpath("./p:style/a:effectRef")[0].set("idx", "0")


def width_units(value):
    return sum(1 if unicodedata.east_asian_width(c) in "WFA" else 0.57 for c in value)


def text_block(slide, x, y, w, h, paragraphs, size, shade=INK, bold=False, link=None):
    if any(r"\(" in t for t in paragraphs):
        return mixed_block(slide, x, y, w, h, paragraphs, size, shade, bold)
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    while size > 12:
        lines = sum(
            max(1, math.ceil(width_units(t) * size / (w * 69))) for t in paragraphs
        )
        if lines * size * 1.36 + (len(paragraphs) - 1) * size * 0.46 <= h * 72:
            break
        size -= 1
    for index, value in enumerate(paragraphs):
        p = frame.add_paragraph() if index else frame.paragraphs[0]
        p.space_after = Pt(size * 0.46 if index + 1 < len(paragraphs) else 0)
        p.line_spacing = 1.22
        run = p.add_run()
        run.text = value
        run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
        if link:
            run.hyperlink.address = link
        run.font.color.rgb = color(shade)
        ea = OxmlElement("a:ea")
        ea.set("typeface", FONT)
        run._r.get_or_add_rPr().append(ea)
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


def chart(slide, data, x, y, w, h):
    xy = XyChartData()
    series = xy.add_series(plain_label(data["y"]))
    for px, py in data["points"]:
        series.add_data_point(px, py)
    # Office chart title runs cannot carry an editable OMML expression. Reserve
    # an ordinary slide-math textbox below the graph for each such axis.
    math_labels = [
        f"{direction}　{data[key]}"
        for key, direction in (("x", "横轴"), ("y", "纵轴"))
        if any(is_math for is_math, _ in pieces(data[key]))
    ]
    label_h = min(0.75, natural_height(math_labels, w, 12)) if math_labels else 0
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
    obj.font.name, obj.font.size, obj.font.color.rgb = FONT, Pt(11), color(MUTED)
    for axis, label in ((obj.category_axis, data["x"]), (obj.value_axis, data["y"])):
        axis.has_title = not any(is_math for is_math, _ in pieces(label))
        axis.format.line.color.rgb = color("B7C4C7")
        axis.tick_labels.font.size = Pt(10)
        if axis.has_title:
            axis.axis_title.text_frame.text = label
            axis.axis_title.text_frame.paragraphs[0].font.size = Pt(11)
    for axis in (obj.category_axis, obj.value_axis):
        axis.has_major_gridlines = True
        axis.major_gridlines.format.line.color.rgb = color("DCE4E5")
        axis.major_gridlines.format.line.width = Pt(0.6)
    line = obj.series[0]
    line.smooth = False
    line.format.line.color.rgb = color(RED)
    line.format.line.width = Pt(2.4)
    line.marker.style = XL_MARKER_STYLE.CIRCLE
    line.marker.size = 4
    line.marker.format.fill.solid()
    line.marker.format.fill.fore_color.rgb = color(RED)
    line.marker.format.line.color.rgb = color(RED)
    if math_labels:
        text_block(slide, x, y + h - label_h, w, label_h, math_labels, 12, MUTED)


def sample_table(slide, data, x, y, w):
    points = data["points"]
    if not points:
        return
    indices = sorted({0, len(points) // 2, len(points) - 1})
    # The complete series remains editable in the adjacent chart workbook.
    rows = [[plain_label(data["x"]), plain_label(data["y"])]] + [
        [f"{v:.5g}" for v in points[i]] for i in indices
    ]
    table = slide.shapes.add_table(
        len(rows), 2, Inches(x), Inches(y), Inches(w), Inches(0.32 * len(rows))
    ).table
    for i, values in enumerate(rows):
        for j, value in enumerate(values):
            cell = table.cell(i, j)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.fill.solid()
            cell.fill.fore_color.rgb = color("EAF0F1" if i == 0 else WHITE)
            cell.text = value
            p = cell.text_frame.paragraphs[0]
            p.font.name, p.font.size, p.font.bold = FONT, Pt(11), i == 0
            p.font.color.rgb = color(INK)
            p.space_before = p.space_after = Pt(0)


def slide_chrome(slide, course, lesson, number, total, section):
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = color(PAPER)
    box(slide, 0, 0, W, 0.55, WHITE)
    box(slide, 0, 0.54, W, 0.012, LINE)
    box(slide, 0, 0.54, W * number / total, 0.024, RED)
    box(slide, 0.32, 0.13, 0.07, 0.28, RED)
    course_width = min(5.8, max(1.1, width_units(course["title"]) * 0.184 + 0.20))
    text_block(slide, 0.48, 0.11, course_width, 0.34, [course["title"]], 13, INK, True)
    text_block(
        slide,
        0.52 + course_width,
        0.12,
        W - course_width - 1.0,
        0.34,
        [plain_label(lesson["title"])],
        12,
        MUTED,
    )
    box(slide, 0, 8.00, W, 0.50, WHITE)
    box(slide, 0, 8.00, W, 0.012, LINE)
    text_block(slide, 0.34, 8.10, 11.65, 0.28, [plain_label(section)], 10, MUTED)
    text_block(
        slide, 12.1, 8.10, 1.10, 0.28, [f"{number:02d} / {total:02d}"], 11, MUTED, True
    )


def section_heading(slide, section, title, top, title_h):
    box(slide, 0.52, top + 0.11, 0.38, 0.035, RED)
    text_block(slide, 1.00, top, 11.88, 0.32, [section], 13, MUTED, True)
    text_block(slide, 0.52, top + 0.40, 12.50, title_h, [title], 32, INK, True)


def cover_page(slide, page, cover, ordinal):
    title = page["title"]
    title_h = min(2.22, max(0.88, natural_height([title], 6.8, 39, True)))
    body_h = min(1.60, max(0.50, natural_height(page["body"], 6.7, 20)))
    block_h = 0.50 + title_h + 0.22 + body_h + 1.05
    top = 0.64 + (7.26 - block_h) / 2
    text_block(
        slide,
        0.64,
        top,
        6.80,
        0.34,
        [f"第 {ordinal} 讲　·　" + page["section"]],
        14,
        RED,
        True,
    )
    text_block(slide, 0.64, top + 0.48, 6.80, title_h, [title], 39, INK, True)
    body_top = top + 0.52 + title_h
    text_block(slide, 0.65, body_top, 6.70, body_h + 0.10, page["body"], 20, "3F4D52")
    meta = body_top + body_h + 0.27
    box(slide, 0.65, meta, 6.52, 0.012, LINE)
    text_block(slide, 0.65, meta + 0.16, 0.65, 0.32, ["教材"], 13, INK, True)
    text_block(slide, 1.36, meta + 0.15, 5.86, 0.80, [page["book"]], 14, MUTED)
    hero = page.get("hero")
    if hero and hero.get("points"):
        chart(slide, hero, 7.58, 2.00, 5.40, 3.73)
        if hero.get("title"):
            text_block(slide, 7.75, 5.85, 5.02, 0.70, [hero["title"]], 14, MUTED)
    else:
        with Image.open(cover) as img:
            scale = min(5.24 / img.width, 3.86 / img.height)
            w, h = img.width * scale, img.height * scale
        slide.shapes.add_picture(
            str(cover),
            Inches(10.32 - w / 2),
            Inches(4.18 - h / 2),
            width=Inches(w),
            height=Inches(h),
        )


def band(slide, x, y, w, h, paragraphs, size, equation=False):
    # Impress renders native OMML glyphs in black even when Office color is set.
    # A light writing surface keeps radicals and fraction rules visible in both.
    box(slide, x, y, w, h, WHITE if equation else "F7EAE8")
    box(slide, x, y, 0.07, h, RED)
    if equation:
        label_w = 1.02
        box(slide, x + 0.07, y, label_w, h, "202A2E")
        text_block(
            slide,
            x + 0.22,
            y + (h - 0.34) / 2,
            label_w - 0.22,
            0.34,
            ["公式"],
            15,
            WHITE,
            True,
        )
    else:
        label_w = 0
    text_block(
        slide,
        x + 0.24 + label_w,
        y + 0.12,
        w - 0.49 - label_w,
        h - 0.24,
        paragraphs,
        size,
        INK,
    )


def make_deck(path, course, lesson, content, book, cover, ordinal):
    prs = Presentation(ASSETS / "lecture-template.pptx")
    for item in list(prs.slides._sldIdLst):
        prs.part.drop_rel(item.rId)
        prs.slides._sldIdLst.remove(item)
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs._element.sldSz.set("type", "custom")
    prs.core_properties.title = lesson["title"]
    prs.core_properties.author = "、".join(p["name"] for p in course["creators"])
    pages = lecture_pages(course, lesson, content, book)
    for number, page in enumerate(pages, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide_chrome(slide, course, lesson, number, len(pages), page["section"])
        if page["layout"] == "cover":
            cover_page(slide, page, cover, ordinal)
        else:
            teaching_page(slide, page, content["checkpoint"])
        notes = [page.get("notes", ""), *page.get("links", [])]
        if any(notes):
            slide.notes_slide.notes_text_frame.text = "\n".join(filter(None, notes))
    prs.save(path)
    return pages


def teaching_page(slide, page, checkpoint):
    kind = page["layout"]
    diagram, eq = page.get("diagram"), page.get("equation")
    panels, steps = page.get("panels", []), page.get("steps", [])
    body = list(page["body"])
    if panels and (diagram or steps):
        # A mixed page keeps its panel text beside the chart or above the proof.
        body.extend(p["title"] + "　" + p["text"] for p in panels)
        panels = []
    # A closing paragraph on a prose page occupies the same takeaway strip as in T01.
    callout = []
    if kind == "checkpoint":
        callout = [checkpoint["prompt"] + "（" + checkpoint["unit"] + "）"]
    elif kind in {"experiment", "text"} and len(body) > 1:
        callout = [body.pop()]
    x, width = 0.52, 12.55
    narrative_w = 6.72 if diagram else width
    title_h = min(1.04, max(0.57, natural_height([page["title"]], width, 32, True)))
    header_h = 0.40 + title_h + 0.18
    footer_h = 0.54 if page.get("links") else 0
    if eq:
        footer_h = min(
            2.14, max(0.77, natural_height([display(eq)], width - 1.54, 22) + 0.24)
        )
    elif callout:
        footer_h = min(
            2.18, max(0.72, natural_height(callout, width - 0.52, 20) + 0.24)
        )
    gap = 0.18 if footer_h else 0
    remaining = 7.16 - header_h - gap - footer_h
    if panels:
        panel_w = width / len(panels) - 0.36
        panel_h = max(
            natural_height([p["title"]], panel_w, 19, True)
            + natural_height([p["text"]], panel_w, 17)
            + 0.33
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
    text_h = natural_height(narrative, narrative_w - 0.36, 22)
    natural = max(text_h + 0.32, 4.06 if diagram else 0) + panel_h
    content_h = min(remaining, max(1.10, natural))
    top = 0.72 + (remaining - content_h) / 2
    section_heading(slide, page["section"], page["title"], top, title_h)
    y = top + header_h
    if panels:
        # Keep all authored prose even when a page combines an introduction with panels.
        panel_h = min(panel_h, content_h * 0.82) if body else content_h
        body_h = content_h - panel_h
        if body:
            text_block(slide, x, y, width, max(0.28, body_h - 0.12), body, 20)
        py = y + body_h
        box(slide, x, py, width, 0.015, LINE)
        box(slide, x, py + panel_h - 0.02, width, 0.015, LINE)
        for idx, panel in enumerate(panels):
            px = x + idx * width / len(panels)
            if idx:
                box(slide, px, py, 0.015, panel_h, LINE)
            head_h = min(
                panel_h * 0.42, natural_height([panel["title"]], panel_w, 19, True)
            )
            text_block(
                slide,
                px + 0.12,
                py + 0.12,
                panel_w,
                head_h,
                [panel["title"]],
                19,
                RED,
                True,
            )
            text_block(
                slide,
                px + 0.12,
                py + 0.20 + head_h,
                panel_w,
                max(0.29, panel_h - head_h - 0.30),
                [panel["text"]],
                17,
                INK,
            )
    elif diagram:
        text_block(
            slide, x, y + 0.07, narrative_w - 0.14, content_h - 0.12, narrative, 21
        )
        cx, cw = 7.50, 5.48
        box(slide, cx - 0.08, y, 0.014, content_h, LINE)
        table_h = 0.32 * (min(3, len(diagram["points"])) + 1)
        chart(slide, diagram, cx, y, cw, max(1.50, content_h - table_h - 0.18))
        sample_table(slide, diagram, cx + 0.10, y + content_h - table_h, cw - 0.20)
    elif steps:
        intro_h = (
            min(natural_height(body, width, 20) + 0.12, content_h * 0.42) if body else 0
        )
        if body:
            text_block(slide, x, y, width, intro_h, body, 20)
        draw_steps(slide, steps, x, y + intro_h, width, content_h - intro_h)
    elif kind == "reading":
        text_block(slide, x, y, width, content_h - 0.05, body, 21, INK)
    else:
        box(slide, x, y, width, 0.016, LINE)
        text_block(slide, x, y + 0.16, width - 0.15, content_h - 0.21, body, 22, INK)
    after = y + content_h + gap
    if eq:
        band(slide, x, after, width, footer_h, [display(eq)], 22, equation=True)
    elif callout:
        band(slide, x, after, width, footer_h, callout, 20)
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
                RED,
                True,
                link,
            )


def draw_steps(slide, steps, x, y, width, height):
    label_w = 2.30
    values = [
        [s["text"], *([display(s["equation"])] if s.get("equation") else [])]
        for s in steps
    ]
    weights = [
        max(
            natural_height([s["label"]], label_w, 15, True),
            natural_height(lines, width - label_w - 0.40, 18),
        )
        + 0.13
        for s, lines in zip(steps, values)
    ]
    for step, lines, weight in zip(steps, values, weights):
        row_h = height * weight / sum(weights)
        box(slide, x, y, width, 0.014, LINE)
        text_block(
            slide,
            x + 0.03,
            y + 0.055,
            label_w,
            row_h - 0.075,
            [step["label"]],
            15,
            RED,
            True,
        )
        text_block(
            slide,
            x + label_w + 0.25,
            y + 0.035,
            width - label_w - 0.30,
            row_h - 0.055,
            lines,
            18,
        )
        y += row_h


def build(root):
    course_path = root / "course.json"
    course = json.loads(course_path.read_text())
    source = json.loads((root / "slides.json").read_text())
    book = source["book"]
    lessons = [item for item in course["lessons"] if item["status"] == "published"]
    if set(source["lessons"]) != {item["id"] for item in lessons}:
        raise ValueError("slides.json must match published lesson IDs")
    # An existing course may predate textbook maps. Check every supplied map
    # before writing the first generated file so a bad title cannot misdirect a link.
    page_numbers = {}
    for lesson_id, content in source["lessons"].items():
        titles = [page["title"] for page in content["slides"]]
        numbers = {title: index for index, title in enumerate(titles, 2)}
        page_numbers[lesson_id] = numbers
        if "coverage" in content:
            mapped = {
                title for group in content["coverage"] for title in group["titles"]
            }
            if len(numbers) != len(titles) or mapped != set(titles):
                raise ValueError(
                    f"{lesson_id}: textbook map needs unique slide titles covering all pages. "
                    f"Missing: {sorted(set(titles) - mapped)}. Unknown: {sorted(mapped - set(titles))}."
                )
    shared = root / "web/presentation"
    shared.mkdir(parents=True, exist_ok=True)
    prepare(source, course)
    shutil.copytree(ASSETS / "katex", shared / "katex", dirs_exist_ok=True)
    for name in ("presentation.css", "presentation.js", "lesson-math.js"):
        shutil.copyfile(ASSETS / name, shared / name)
    include = course["publish"]["include"]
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
        # Remove only images produced by the previous raster viewer.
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
    section = (
        '<section id="textbook-readings"><h2>教材与各讲阅读范围</h2><p><a href="'
        + escape(book["url"])
        + '">'
        + escape(book["title"])
        + "</a></p><ol>"
    )
    for lesson in lessons:
        reading = source["lessons"][lesson["id"]]["reading"]
        target = os.path.relpath(root / lesson["entry"], home.parent)
        links = list(
            dict.fromkeys(
                filter(
                    None,
                    [
                        source["lessons"][lesson["id"]].get("reading_url"),
                        *URL.findall(reading),
                    ],
                )
            )
        )
        refs = " · ".join(
            f'<a href="{escape(url)}">章节来源 {i}</a>'
            for i, url in enumerate(links, 1)
        )
        topics = []
        content = source["lessons"][lesson["id"]]
        for group in content.get("coverage", []):
            slide_numbers = page_numbers[lesson["id"]]
            anchors = "、".join(
                f'<a href="{target}#{slide_numbers[t]}">{escape(t)}</a>'
                for t in group["titles"]
            )
            topics.append(
                f"<li><strong>{escape(group['topic'])}</strong> · {escape(group['reference'])}<br>{anchors}</li>"
            )
        mapping = (
            "<details><summary>本讲教学内容与教材对照</summary><ul>"
            + "".join(topics)
            + "</ul></details>"
            if topics
            else ""
        )
        reading_text = "\n".join(line.rstrip() for line in URL.sub("", reading).splitlines())
        section += f'<li><p><a href="{target}">{escape(lesson["title"])}</a><br>{escape(reading_text)} {refs}</p>{mapping}</li>'

    section += "</ol></section>"
    original = re.sub(
        r'<section id="textbook-readings">.*?</section>',
        "",
        home.read_text(),
        flags=re.S,
    )
    if "</main>" not in original:
        raise ValueError("Course home needs a main element")
    home.write_text(original.replace("</main>", section + "</main>", 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course", type=Path)
    args = parser.parse_args()
    build(args.course.resolve())

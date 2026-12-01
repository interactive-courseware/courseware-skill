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

from lesson_activity import activity_markup
from lesson_view import viewer
from course_math import display, mixed_block, pieces, plain_label, prepare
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
INK, GREEN, PAPER, WHITE = "18383C", "0C6A5B", "FAF9F3", "FFFFFF"
FONT = "Arial Unicode MS"
URL = re.compile(r"https://[^\s，。；、）)】<>]+")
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


def chart(slide, data):
    xy = XyChartData()
    series = xy.add_series(plain_label(data["y"]))
    for x, y in data["points"]:
        series.add_data_point(x, y)
    obj = slide.shapes.add_chart(
        XL_CHART_TYPE.XY_SCATTER_LINES,
        Inches(7.94),
        Inches(2.16),
        Inches(4.73),
        Inches(3.38),
        xy,
    ).chart
    obj.has_legend = False
    obj.has_title = False
    math_labels = []
    for axis, label, direction in [
        (obj.category_axis, data["x"], "横轴"),
        (obj.value_axis, data["y"], "纵轴"),
    ]:
        # Chart title runs lose native Office equations in common readers.
        # Give mathematical axis labels their own editable line below the plot.
        if any(is_math for is_math, _ in pieces(label)):
            axis.has_title = False
            math_labels.append(f"{direction}　{label}")
        else:
            axis.has_title = True
            axis.axis_title.text_frame.text = label
            axis.axis_title.text_frame.paragraphs[0].font.size = Pt(12)
        axis.tick_labels.font.size = Pt(10)
    if math_labels:
        text_block(slide, 7.94, 5.58, 4.73, 0.72, math_labels, 14, INK)
    line = obj.series[0]
    line.format.line.color.rgb = color(GREEN)
    line.format.line.width = Pt(2)
    line.marker.style = XL_MARKER_STYLE.CIRCLE
    line.marker.size = 4


def make_deck(path, course, lesson, content, book, cover, ordinal):
    template = ASSETS / "lecture-template.pptx"
    prs = Presentation(template)
    # Keep the template master and theme, remove its worked-example slides.
    for item in list(prs.slides._sldIdLst):
        prs.part.drop_rel(item.rId)
        prs.slides._sldIdLst.remove(item)
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs._element.sldSz.set("type", "custom")
    prs.core_properties.title = lesson["title"]
    prs.core_properties.author = "、".join(
        person["name"] for person in course["creators"]
    )
    reading = content["reading"]
    reading_lines = [
        line.strip() for line in URL.sub("", reading).splitlines() if line.strip()
    ]
    reading_links = list(
        dict.fromkeys(
            filter(
                None, [content.get("reading_url"), *URL.findall(reading), book["url"]]
            )
        )
    )
    pages = [
        {"title": lesson["title"], "body": [lesson["summary"]]},
        *content["slides"],
        {
            "title": "本讲教材与阅读范围",
            "body": [book["title"], *reading_lines],
            "links": reading_links,
        },
    ]
    for number, page in enumerate(pages, 1):
        lines = list(page["body"])
        for step in page.get("steps", []):
            lines.append(f"{step['label']}　{step['text']}")
            if step.get("equation"):
                lines.append(display(step["equation"]))
        if page.get("role") == "question":
            check = content["checkpoint"]
            lines.append("课堂作答　" + check["prompt"] + "（" + check["unit"] + "）")
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        background = slide.background.fill
        background.solid()
        background.fore_color.rgb = color(PAPER)
        text_block(
            slide,
            0.7,
            0.33,
            11,
            0.36,
            [course["title"] + f"   /   第 {ordinal} 讲"],
            15,
            GREEN,
            True,
        )
        box(slide, 0.7, 0.94, 11.92, 0.025, "ADC6BC")
        if number == 1:
            text_block(slide, 0.73, 1.48, 7.1, 2.15, [page["title"]], 42, INK, True)
            text_block(slide, 0.76, 4.05, 6.75, 1.94, page["body"], 23)
            with Image.open(cover) as image:
                image_h = 4.39 * image.height / image.width
            slide.shapes.add_picture(
                str(cover), Inches(8.12), Inches(3.43 - image_h / 2), width=Inches(4.39)
            )
        else:
            text_block(slide, 0.71, 1.11, 11.88, 1.04, [page["title"]], 32, INK, True)
            body_width = 6.87 if page.get("diagram") else 11.62
            equation = page.get("equation")
            body_h = 4.0 if equation else 5.22
            if page.get("links"):
                body_h = 4.05
            text_block(slide, 0.78, 2.24, body_width, body_h, lines, 23)
            if page.get("diagram"):
                chart(slide, page["diagram"])
            if equation:
                strip_height = 1.85 if r"\begin{cases}" in equation else 1.05
                top = 7.49 - strip_height
                box(slide, 0.73, top, 12.15, strip_height, "E0EFE7")
                text_block(
                    slide,
                    0.95,
                    top + 0.07,
                    11.68,
                    strip_height - 0.12,
                    [display(equation)],
                    22,
                    GREEN,
                    True,
                )
            if page.get("links"):
                for idx, link in enumerate(page["links"][:4]):
                    cell = 11.75 / min(len(page["links"]), 4)
                    text_block(
                        slide,
                        0.8 + idx * cell,
                        6.72,
                        cell - 0.12,
                        0.55,
                        [f"教材来源 {idx + 1} ↗"],
                        17,
                        GREEN,
                        True,
                        link,
                    )
        box(slide, 0.7, 7.91, 11.92, 0.014, "B7C8BF")
        text_block(slide, 0.73, 8.02, 11, 0.3, [lesson["title"]], 12)
        text_block(
            slide, 11.79, 8.0, 1.15, 0.34, [f"{number} / {len(pages)}"], 13, GREEN
        )
        notes = [page.get("notes", ""), *page.get("links", [])]
        if any(notes):
            slide.notes_slide.notes_text_frame.text = "\n".join(filter(None, notes))
    prs.save(path)
    return pages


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
        section += f'<li><p><a href="{target}">{escape(lesson["title"])}</a><br>{escape(URL.sub("", reading))} {refs}</p>{mapping}</li>'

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

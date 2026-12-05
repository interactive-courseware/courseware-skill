"""Render selectable lesson text and classroom controls into a standalone course page."""

import json
from html import escape
from course_math import display, plain_label

# Chapter accent cycle harmonized with numerical-methods T01/T02.
ACCENT_PALETTE = (
    ("#b7433f", "#fbf0ef"),  # Crimson (T01)
    ("#3268ad", "#e5edf8"),  # Academic Blue (T02)
    ("#087f73", "#e2f2ef"),  # Teal
    ("#b97d10", "#fbf1d8"),  # Ochre Gold
    ("#465d68", "#eaeff1"),  # Slate
)

ICON_OVERVIEW = (
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">'
    '<rect x="2.5" y="3" width="6" height="5.5" rx="1"/>'
    '<rect x="11.5" y="3" width="6" height="5.5" rx="1"/>'
    '<rect x="2.5" y="11.5" width="6" height="5.5" rx="1"/>'
    '<rect x="11.5" y="11.5" width="6" height="5.5" rx="1"/>'
    "</svg>"
)
ICON_FULLSCREEN = (
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">'
    '<path d="M3 7.5V3h4.5M12.5 3H17v4.5M17 12.5V17h-4.5M7.5 17H3v-4.5"/>'
    "</svg>"
)


def paragraphs(items):
    return "".join(f"<p>{escape(item)}</p>" for item in items if item)


def cover_curve(data):
    """Draw the actual lesson data as a print-friendly cover figure."""
    points = data["points"]
    xs, ys = zip(*points)
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)

    def position(v, low, high):
        return (v - low) / (high - low) if low != high else 0.5

    coords = [(48 + 380 * position(x, xmin, xmax), 194 - 152 * position(y, ymin, ymax)) for x, y in points]
    line = " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)
    grid = "".join(f'<path d="M48 {y}H428"/>' for y in (42, 80, 118, 156, 194))
    dots = "".join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.6"/>' for x, y in coords)
    return f'''<figure class="hero-curve">
    <figcaption>{escape(data.get("title") or data["y"])}</figcaption>
    <svg viewBox="0 0 456 223" role="img" aria-label="{escape(plain_label(data["y"]))} 随 {escape(plain_label(data["x"]))} 的变化">
      <g class="curve-grid">{grid}</g><path class="curve-axis" d="M48 38V194H432"/>
      <polyline class="curve-line" points="{line}"/>
      <g class="curve-points">{dots}</g>
      <g class="curve-ticks"><text x="41" y="46" text-anchor="end">{ymax:.3g}</text>
      <text x="41" y="198" text-anchor="end">{ymin:.3g}</text>
      <text x="48" y="214">{xmin:.3g}</text><text x="428" y="214" text-anchor="end">{xmax:.3g}</text></g>
    </svg><div class="curve-labels"><span>纵轴　{escape(data["y"])}</span><span>横轴　{escape(data["x"])}</span></div></figure>'''


def chart(data):
    x, y = escape(data["x"]), escape(data["y"])
    rows = "".join(f"<tr><td>{a:g}</td><td>{b:g}</td></tr>" for a, b in data["points"])
    return f'''<figure class="data-plot" data-points="{escape(json.dumps(data["points"]))}">
    <figcaption>{y} 与 {x}</figcaption><div class="plot-area"><canvas role="img" aria-label="数据曲线，数值见下方数据表"></canvas><span class="axis-y" aria-hidden="true">{y}</span><span class="axis-x" aria-hidden="true">{x}</span></div>
    <label>选取数据点 <input type="range" min="0" max="{len(data["points"]) - 1}" value="0" step="1"></label>
    <output aria-live="polite"></output><details><summary>查看数据表</summary>
    <table><thead><tr><th scope="col" data-label="{x}">{x}</th><th scope="col" data-label="{y}">{y}</th></tr></thead><tbody>{rows}</tbody></table></details></figure>'''


def derivation(steps):
    items = []
    for index, step in enumerate(steps):
        formula = (
            f'<p class="math">{escape(display(step["equation"]))}</p>'
            if step.get("equation")
            else ""
        )
        items.append(
            f"<li{'' if index == 0 else ' hidden'}>"
            f'<span class="step-head">{escape(step["label"])}</span>'
            f'<div class="step-body"><p>{escape(step["text"])}</p>{formula}</div></li>'
        )
    return (
        '<div class="derivation"><ol>'
        + "".join(items)
        + '</ol><div class="derivation-actions">'
        + '<button type="button" data-step>展开下一步推导</button>'
        + '<button type="button" data-all>显示全部</button>'
        + '<button type="button" data-rewind>从头推导</button>'
        + "</div></div>"
    )


def test_form(check):
    return f'''<form class="knowledge-check" data-answer="{check["answer"]}" data-tolerance="{check["tolerance"]}"
        data-hint="{escape(check["hint"])}" data-explanation="{escape(check["explanation"])}">
    <label for="class-answer">{escape(check["prompt"])}</label><div class="answer-row">
    <input id="class-answer" name="value" type="text" inputmode="decimal" autocomplete="off" aria-describedby="answer-rule" required>
    <span>{escape(check["unit"])}</span><button type="submit">核对答案</button></div>
    <small id="answer-rule">允许绝对误差 ±{check["tolerance"]:g} {escape(check["unit"])}</small>
    <p role="status" aria-live="polite"></p></form>'''


def viewer(
    course,
    lesson,
    pages,
    content,
    shared,
    home,
    cover,
    deck,
    exercise,
    scripts,
    ordinal,
):
    accent, accent_soft = ACCENT_PALETTE[(ordinal - 1) % len(ACCENT_PALETTE)]
    links = pages[-1]["links"]
    sections, options, thumbnails = [], [], []
    for i, page in enumerate(pages, 1):
        role = page.get("role", "")
        layout = page.get("layout", "")
        section = page.get("section") or ("教材阅读" if i == len(pages) else f"第 {ordinal} 讲")
        title = escape(page["title"])
        options.append(
            f'<option value="{i}">{i}　{escape(plain_label(page["title"]))}</option>'
        )
        body_list = list(page["body"])
        callout_text = ""
        if layout in {"text", "comparison"} and not page.get("equation") and len(body_list) > 1:
            callout_text = body_list.pop()
        body = paragraphs(body_list)
        if page.get("panels"):
            body += '<div class="story-grid">' + "".join(
                f'<article><span class="panel-index">{idx:02d}</span><h3>{escape(panel["title"])}</h3><p>{escape(panel["text"])}</p></article>'
                for idx, panel in enumerate(page["panels"], 1)
            ) + "</div>"
        if page.get("equation"):
            body += f'<p class="math">{escape(display(page["equation"]))}</p>'
        if page.get("steps"):
            body += derivation(page["steps"])
        if callout_text:
            body += f'<div class="callout"><strong>要点</strong><span>{escape(callout_text)}</span></div>'
        if page.get("notes"):
            body += f'<details class="notes"><summary>讲授提示</summary>{paragraphs([page["notes"]])}</details>'
        if page.get("links"):
            body += (
                '<ul class="reading">'
                + "".join(
                    f'<li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(url)}</a></li>'
                    for url in page["links"]
                )
                + "</ul>"
            )
        aside = ""
        if i == 1:
            hero = page.get("hero") or {}
            if hero.get("points"):
                aside = cover_curve(hero)
            else:
                aside = f'<img class="cover" src="{cover}" alt="{escape(next(img["alt"] for img in course["images"] if img["role"] == "cover"))}">'
            if page.get("book"):
                creators = "、".join(c["name"] for c in course.get("creators", []))
                creator_meta = f"<dt>课程团队</dt><dd>{escape(creators)}</dd>" if creators else ""
                body += f'<dl class="cover-book"><dt>教材</dt><dd>{escape(page["book"])}</dd>{creator_meta}</dl>'
        if page.get("diagram"):
            aside = chart(page["diagram"])
        if role == "activity":
            if not exercise:
                raise ValueError(f"Missing classroom model in {lesson['id']}")
            if aside:
                body += aside
            aside = '<div class="workbench">' + exercise + "</div>"
        if role == "question":
            if aside:
                body += aside
            aside = test_form(content["checkpoint"])
        heading = "h1" if i == 1 else "h2"
        class_name = "slide slide-cover" if i == 1 else "slide"
        thumbnails.append(
            f'<button type="button" class="thumbnail" data-jump="{i}" aria-label="第 {i} 页　{escape(plain_label(page["title"]))}">'
            f'<span class="thumb-folio">{i:02d}　{escape(plain_label(section))}</span>'
            f'<strong>{title}</strong>'
            f'<span class="thumb-text">{escape(plain_label(next(iter(page["body"]), "")))}</span></button>'
        )
        sections.append(f'''<section class="{class_name}" data-page="{i}" data-role="{escape(role)}" data-layout="{escape(layout)}"
            aria-labelledby="title-{i}" {"" if i == 1 else "hidden"}>
            <p class="section-label">{escape(section)}</p>
            <{heading} id="title-{i}">{title}</{heading}>
            <div class="spread{" paired" if aside else ""}"><div class="prose">{body}</div>{aside}</div>
            </section>''')
    shortcuts = []
    for role, label in [("activity", "课堂实验"), ("question", "随堂自测")]:
        first = next(
            (n for n, page in enumerate(pages, 1) if page.get("role") == role), None
        )
        if first is not None:
            shortcuts.append(f'<a href="#{first}">{label}</a>')
    deck_link = f'<a class="nav-download" href="{deck}" download>下载 PowerPoint</a>' if deck else ""
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{escape(lesson["title"])} · {escape(course["title"])}</title><link rel="icon" href="data:,">
    <meta name="theme-color" content="{accent}">
    <link rel="stylesheet" href="{shared}/katex/katex.min.css"><link rel="stylesheet" href="{shared}/presentation.css"><script defer src="{shared}/katex/katex.min.js"></script><script defer src="{shared}/lesson-math.js"></script></head><body>
    <main class="lesson-deck" style="--accent:{accent};--accent-soft:{accent_soft}"><header class="mast"><a class="book" href="{home}">{escape(course["title"])}</a>
    <span class="lecture">第 {ordinal} 讲 · {escape(lesson["title"])}</span><nav aria-label="课件工具">
    {"".join(shortcuts)}<a href="{escape(links[0])}" target="_blank" rel="noopener">教材 ↗</a>
    {deck_link}
    <button class="icon-button" type="button" id="overview" aria-haspopup="dialog" aria-label="缩略概览" title="缩略概览">{ICON_OVERVIEW}</button>
    <button class="icon-button" type="button" id="fullscreen" aria-label="全屏" title="全屏">{ICON_FULLSCREEN}</button></nav></header>
    <progress aria-label="课时进度" value="1" max="{len(pages)}"></progress>
    <div class="stage">{"".join(sections)}</div><footer><label class="chapter-menu"><span>本讲目录</span>
    <select aria-label="跳到幻灯片">{"".join(options)}</select></label>
    <div class="paging"><button type="button" id="previous">上一页</button><output id="counter" aria-live="polite">1 / {len(pages)}</output>
    <button type="button" id="next">下一页</button></div></footer>
    <noscript>启用 JavaScript 可操作模型和作答，也可下载 PowerPoint 阅读。</noscript></main>
    <dialog id="slide-overview" aria-labelledby="overview-heading"><header><h2 id="overview-heading">本讲概览</h2><button type="button" data-close>关闭</button></header><div class="thumb-grid">{"".join(thumbnails)}</div></dialog>
    {scripts}<script defer src="{shared}/presentation.js"></script></body></html>'''

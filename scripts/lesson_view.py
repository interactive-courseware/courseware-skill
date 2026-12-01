"""Render selectable lesson text and classroom controls into a standalone course page."""

import json
from html import escape
from course_math import display, plain_label


def paragraphs(items):
    return "".join(f"<p>{escape(item)}</p>" for item in items if item)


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
            f"<li{'' if index == 0 else ' hidden'}><strong>{escape(step['label'])}</strong><p>{escape(step['text'])}</p>{formula}</li>"
        )
    return (
        '<div class="derivation"><ol>'
        + "".join(items)
        + '</ol><button type="button" data-step>展开下一步推导</button><button type="button" data-rewind>从头推导</button></div>'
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
    links = pages[-1]["links"]
    sections, options = [], []
    for i, page in enumerate(pages, 1):
        role = page.get("role", "")
        title = escape(page["title"])
        options.append(
            f'<option value="{i}">{i}　{escape(plain_label(page["title"]))}</option>'
        )
        body = paragraphs(page["body"])
        if page.get("equation"):
            body += f'<p class="math">{escape(display(page["equation"]))}</p>'
        if page.get("steps"):
            body += derivation(page["steps"])
        if page.get("notes"):
            body += f'<details class="notes"><summary>讲授提示</summary>{paragraphs([page["notes"]])}</details>'
        if page.get("links"):
            body += (
                '<ul class="reading">'
                + "".join(
                    f'<li><a href="{escape(url)}">{escape(url)}</a></li>'
                    for url in page["links"]
                )
                + "</ul>"
            )
        aside = ""
        if i == 1:
            aside = f'<img class="cover" src="{cover}" alt="{escape(next(img["alt"] for img in course["images"] if img["role"] == "cover"))}">'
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
        sections.append(f'''<section class="{class_name}" data-page="{i}" data-role="{escape(role)}"
            aria-labelledby="title-{i}" {"" if i == 1 else "hidden"}>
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
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{escape(lesson["title"])} · {escape(course["title"])}</title><link rel="icon" href="data:,">
    <link rel="stylesheet" href="{shared}/katex/katex.min.css"><link rel="stylesheet" href="{shared}/presentation.css"><script defer src="{shared}/katex/katex.min.js"></script><script defer src="{shared}/lesson-math.js"></script></head><body>
    <main class="lesson-deck"><header class="mast"><a class="book" href="{home}">{escape(course["title"])}</a>
    <span class="lecture">第 {ordinal} 讲</span><nav aria-label="课件工具">
    {"".join(shortcuts)}<a href="{escape(links[0])}">教材</a>
    <a href="{deck}" download>下载 PowerPoint</a><button type="button" id="fullscreen">全屏</button></nav></header>
    <progress aria-label="课时进度" value="1" max="{len(pages)}"></progress>
    <div class="stage">{"".join(sections)}</div><footer><label class="chapter-menu"><span>本讲目录</span>
    <select aria-label="跳到幻灯片">{"".join(options)}</select></label>
    <div class="paging"><button type="button" id="previous">上一页</button><output id="counter" aria-live="polite">1 / {len(pages)}</output>
    <button type="button" id="next">下一页</button></div></footer>
    <noscript>启用 JavaScript 可操作模型和作答，也可下载 PowerPoint 阅读。</noscript></main>
    {scripts}<script defer src="{shared}/presentation.js"></script></body></html>'''

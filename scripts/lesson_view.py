"""Render selectable lesson text and classroom controls into a standalone course page."""

import json
from html import escape
from course_math import display, plain_label

# Chapter accent cycle directly aligned with numerical-methods T01/T02.
ACCENT_PALETTE = (
    ("#b7433f", "#fbf0ef"),  # Crimson (T01)
    ("#3268ad", "#e5edf8"),  # Academic Blue (T02)
    ("#087f73", "#dff1ed"),  # Teal
    ("#c58a17", "#fbf1d8"),  # Ochre Gold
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
    """Draw the lesson's real quantitative curve cleanly on the cover."""
    points = data["points"]
    xs, ys = zip(*points)
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)

    def position(v, low, high):
        return (v - low) / (high - low) if low != high else 0.5

    coords = [(54 + 390 * position(x, xmin, xmax), 210 - 166 * position(y, ymin, ymax)) for x, y in points]
    line = " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)
    area = f"{coords[0][0]:.2f},210 " + line + f" {coords[-1][0]:.2f},210"
    grid = "".join(f'<path d="M54 {y}H444"/>' for y in (44, 86, 128, 169, 210))
    vgrid = "".join(f'<path d="M{x} 44V210"/>' for x in (152, 249, 347, 444))
    dots = "".join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.2"/>' for x, y in coords)
    return f'''<figure class="hero-curve">
    <figcaption>{escape(data.get("title") or data["y"])}</figcaption>
    <svg viewBox="0 0 472 242" role="img" aria-label="{escape(plain_label(data["y"]))} 随 {escape(plain_label(data["x"]))} 的变化">
      <g class="curve-grid">{grid}{vgrid}</g><path class="curve-axis" d="M54 38V210H450"/>
      <polygon class="curve-area" points="{area}"/>
      <polyline class="curve-line" points="{line}"/>
      <g class="curve-points">{dots}</g>
      <g class="curve-ticks"><text x="46" y="48" text-anchor="end">{ymax:.3g}</text>
      <text x="46" y="214" text-anchor="end">{ymin:.3g}</text>
      <text x="54" y="232">{xmin:.3g}</text><text x="444" y="232" text-anchor="end">{xmax:.3g}</text></g>
    </svg><div class="curve-labels"><span>纵轴　{escape(data["y"])}</span><span>横轴　{escape(data["x"])}</span></div></figure>'''


def chart(data):
    x, y = escape(data["x"]), escape(data["y"])
    rows = "".join(f"<tr><td>{a:g}</td><td>{b:g}</td></tr>" for a, b in data["points"])
    return f'''<figure class="data-plot" data-points="{escape(json.dumps(data["points"]))}">
    <figcaption>{y} 与 {x}</figcaption><div class="plot-area"><canvas role="img" aria-label="数据曲线，数值见下方数据表"></canvas><span class="axis-y" aria-hidden="true">{y}</span><span class="axis-x" aria-hidden="true">{x}</span></div>
    <label>选取数据点 <input type="range" min="0" max="{len(data["points"]) - 1}" value="0" step="1"></label>
    <output aria-live="polite"></output><details><summary>查看数据表</summary>
    <table><thead><tr><th scope="col" data-label="{x}">{x}</th><th scope="col" data-label="{y}">{y}</th></tr></thead><tbody>{rows}</tbody></table></details></figure>'''


def derivation(steps, rewind_label="重新推导"):
    """Render numerical-methods equation-stage progressive derivation."""
    items = []
    for index, step in enumerate(steps, 1):
        formula = (
            f'<div class="step-formula">{escape(display(step["equation"]))}</div>'
            if step.get("equation")
            else ""
        )
        cls = "equation-line is-visible" if index == 1 else "equation-line"
        items.append(
            f'<li class="{cls}" data-step-index="{index}">'
            f'<span class="step-num">{index:02d}</span>'
            f'<div class="step-content">'
            f'<div class="step-head">{escape(step["label"])}</div>'
            f'<p class="step-desc">{escape(step["text"])}</p>'
            f"{formula}</div></li>"
        )
    return (
        '<div class="derivation">'
        '<div class="equation-stage"><ol>'
        + "".join(items)
        + "</ol></div>"
        + '<div class="derivation-actions">'
        + '<button type="button" class="action-primary" data-step>显示下一步</button>'
        + '<button type="button" data-all>显示全部</button>'
        + f'<button type="button" data-rewind>{escape(rewind_label)}</button>'
        + f'<span class="step-progress" data-progress-text>1 / {len(steps)}</span>'
        + "</div></div>"
    )


def test_form(check):
    return f'''<form class="knowledge-check" data-answer="{check["answer"]}" data-tolerance="{check["tolerance"]}"
        data-hint="{escape(check["hint"])}" data-explanation="{escape(check["explanation"])}">
    <span class="check-kicker">随堂自测 · 数值核验</span>
    <label for="class-answer">{escape(check["prompt"])}</label><div class="answer-row">
    <input id="class-answer" name="value" type="text" inputmode="decimal" autocomplete="off" aria-describedby="answer-rule" required>
    <span class="answer-unit">{escape(check["unit"])}</span><button type="submit">核对答案</button></div>
    <small id="answer-rule">允许绝对误差 ±{check["tolerance"]:g} {escape(check["unit"])}</small>
    <p role="status" aria-live="polite"></p></form>'''


def _short_book_label(book_title, creators):
    label = book_title.split("·")[0].strip()
    if len(label) > 26:
        label = label[:25] + "…"
    if creators:
        return f"{label} · {creators}"
    return label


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
    creators = "、".join(c["name"] for c in course.get("creators", []))
    book_title = pages[0].get("book", "")
    ref_badge = _short_book_label(book_title, creators)

    sections, options, thumbnails = [], [], []
    for i, page in enumerate(pages, 1):
        role = page.get("role", "")
        layout = page.get("layout", "")
        section = page.get("section") or ("教材阅读" if i == len(pages) else f"第 {ordinal} 讲")
        title = escape(page["title"])
        plain_title = plain_label(page["title"])
        prefix_tag = ""
        if layout == "theorem":
            prefix_tag = "【定理】"
        elif layout == "definition":
            prefix_tag = "【定义】"
        elif layout == "proof":
            prefix_tag = "【证明】"
        elif layout == "example":
            prefix_tag = "【例题】"
        elif layout == "derivation":
            prefix_tag = "【推导】"
        elif layout == "section":
            prefix_tag = "▸ "
        options.append(f'<option value="{i}">{i:02d}　{prefix_tag}{escape(plain_title)}</option>')

        thumb_badge = (
            '<span class="thumb-tag thumb-tag--thm">定理</span>' if layout == "theorem"
            else '<span class="thumb-tag thumb-tag--def">定义</span>' if layout == "definition"
            else '<span class="thumb-tag thumb-tag--prf">证明</span>' if layout == "proof"
            else '<span class="thumb-tag thumb-tag--ex">例题</span>' if layout == "example"
            else '<span class="thumb-tag thumb-tag--drv">推导</span>' if layout == "derivation"
            else ""
        )
        thumb_summary = (
            next(iter(page["body"]), "")
            or (page.get("theorem") or page.get("definition") or page.get("example") or {}).get("name", "")
            or (page.get("example") or {}).get("problem", "")
        )
        thumbnails.append(
            f'<button type="button" class="thumbnail{" is-section" if layout == "section" else ""}" data-jump="{i}" aria-label="第 {i} 页　{prefix_tag}{escape(plain_title)}">'
            f'<span class="thumb-folio">{i:02d}　{escape(plain_label(section))}{thumb_badge}</span>'
            f"<strong>{title}</strong>"
            f'<span class="thumb-text">{escape(plain_label(thumb_summary))}</span></button>'
        )

        # 1. Dark Section Divider slide (numerical-methods .section-slide)
        if layout == "section":
            sec_num = escape(page.get("section_number", f"{i:02d}"))
            route_items = "".join(
                f'<div><span>{idx:02d}</span><strong>{escape(item)}</strong></div>'
                for idx, item in enumerate(page.get("route", []), 1)
            )
            route_html = f'<div class="lecture-route">{route_items}</div>' if route_items else ""
            sections.append(
                f'<section class="slide section-slide" data-page="{i}" data-role="section" data-layout="section" '
                f'data-section-number="{sec_num}" data-topic="{escape(plain_title)}" aria-labelledby="title-{i}" hidden>'
                f'<div class="slide__content">'
                f'<p class="eyebrow">{escape(section)} · 第 {ordinal} 讲</p>'
                f'<h2 id="title-{i}">{title}</h2>'
                f'{paragraphs(page["body"])}'
                f"{route_html}"
                f"</div></section>"
            )
            continue

        # 2. Cover slide (numerical-methods .hero-slide)
        if layout == "cover":
            hero = page.get("hero") or {}
            if hero.get("points"):
                visual = cover_curve(hero)
            else:
                alt = next(img["alt"] for img in course["images"] if img["role"] == "cover")
                visual = f'<div class="hero-cover-wrap"><img class="cover" src="{cover}" alt="{escape(alt)}"></div>'
            meta_items = []
            if page.get("book"):
                meta_items.append(f'<span><strong>教材</strong>{escape(page["book"])}</span>')
            if creators:
                meta_items.append(f'<span><strong>课程团队</strong>{escape(creators)}</span>')
            meta_items.append(f'<span><strong>章节</strong>{escape(section)}</span>')
            meta_html = f'<div class="lecture-meta">{"".join(meta_items)}</div>'
            sections.append(
                f'<section class="slide slide-cover" data-page="{i}" data-role="cover" data-layout="cover" '
                f'data-topic="{escape(plain_title)}" aria-labelledby="title-{i}">'
                f'<div class="slide__content"><div class="hero-grid">'
                f'<div class="hero-copy">'
                f'<p class="eyebrow">第 {ordinal} 讲 · {escape(section)}</p>'
                f'<h1 id="title-{i}">{title}</h1>'
                f'<div class="lead">{paragraphs(page["body"])}</div>'
                f"{meta_html}"
                f"</div>"
                f'<div class="hero-visual">{visual}</div>'
                f"</div></div></section>"
            )
            continue

        # 3. Reading / Closing slide
        if layout == "reading":
            body_lines = list(page["body"])
            book_name = body_lines[0] if body_lines else ""
            scope_lines = body_lines[1:]
            link_items = "".join(
                f'<li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(url)}</a></li>'
                for url in page.get("links", [])
            )
            sections.append(
                f'<section class="slide" data-page="{i}" data-role="reading" data-layout="reading" '
                f'data-topic="{escape(plain_title)}" aria-labelledby="title-{i}" hidden>'
                f'<div class="slide__content">'
                f'<div class="slide-number">{escape(section)} · 教材阅读</div>'
                f'<h2 id="title-{i}">{title}</h2>'
                f'<div class="statement-board">'
                f'<div class="statement-board__label"><span>本讲教材</span><h3>{escape(book_name)}</h3>'
                f'<p>对照教材原文复核定义、假设条件与算例推导。</p></div>'
                f'<div class="statement-board__body">'
                f'{paragraphs(scope_lines)}'
                f'<ul class="reading">{link_items}</ul>'
                f"</div></div>"
                f"</div></section>"
            )
            continue

        # 4. Teaching slides: map structured content cleanly into numerical-methods layouts
        body_list = list(page["body"])
        panels = page.get("panels") or []
        steps = page.get("steps") or []
        eq = page.get("equation")
        diagram = page.get("diagram")
        notes_html = (
            f'<details class="notes"><summary>讲授提示</summary>{paragraphs([page["notes"]])}</details>'
            if page.get("notes")
            else ""
        )

        # Extract takeaway strip when appropriate
        callout_text = ""
        if layout in {"text", "comparison"} and not eq and not steps and not diagram and len(body_list) > 1:
            callout_text = body_list.pop()

        content_html = ""
        if page.get("theorem") or page.get("definition"):
            is_thm = bool(page.get("theorem"))
            box_data = page["theorem"] if is_thm else page["definition"]
            box_cls = "theorem-box" if is_thm else "definition-box"
            badge_text = "定理" if is_thm else "定义"
            stmt_eq = (
                f'<p class="math">{escape(display(box_data["equation"]))}</p>'
                if box_data.get("equation")
                else (f'<p class="math">{escape(display(eq))}</p>' if eq else "")
            )
            left_box = (
                f'<article class="{box_cls}">'
                f'<span class="box-kicker">{badge_text}</span>'
                f'<h3>{escape(box_data["name"])}</h3>'
                f'<div class="prose">{paragraphs([box_data["statement"], *body_list])}</div>'
                f"{stmt_eq}</article>"
            )
            conds = box_data.get("conditions") or []
            cor_eq = (
                f'<p class="math math--compact">{escape(display(box_data["corollary"]))}</p>'
                if box_data.get("corollary")
                else ""
            )
            if conds:
                cond_title = box_data.get("conditions_title") or ("成立条件与推论" if is_thm else "关键要点与判据")
                list_cls = "condition-list" if is_thm else "step-list"
                cond_items = "".join(f"<li><span>{escape(c)}</span></li>" for c in conds)
                right_box = (
                    '<article class="panel">'
                    f'<h3>{escape(cond_title)}</h3>'
                    f'<ul class="{list_cls}">{cond_items}</ul>'
                    f"{cor_eq}</article>"
                )
                content_html = f'<div class="two-column two-column--equal">{left_box}{right_box}</div>'
            else:
                content_html = left_box
            if box_data.get("remark"):
                content_html += f'<div class="result-strip"><strong>说明</strong><span>{escape(box_data["remark"])}</span></div>'
            content_html += notes_html
        elif page.get("proof"):
            proof = page["proof"]
            intro_html = f'<div class="prose slide-intro">{paragraphs(body_list)}</div>' if body_list else ""
            if isinstance(proof, dict):
                proof_steps = proof.get("steps", [])
                qed_text = proof.get("qed", "")
                proof_mode = proof.get("mode", "flow")
            else:
                proof_steps = proof
                qed_text = ""
                proof_mode = "flow"
            if proof_mode == "stage":
                # Interactive step-by-step equation-stage proof
                content_html = f"{intro_html}{derivation(proof_steps)}"
            else:
                # Numerical-methods T02 .proof-flow layout
                rows = []
                for step in proof_steps:
                    eq_line = (
                        f'<div class="proof-math">{escape(display(step["equation"]))}</div>'
                        if step.get("equation")
                        else ""
                    )
                    rows.append(
                        '<div class="proof-step">'
                        f'<span>{escape(step["label"])}</span>'
                        f'<div>{eq_line}<p>{escape(step["text"])}</p></div>'
                        "</div>"
                    )
                content_html = f'{intro_html}<div class="proof-flow">{"".join(rows)}</div>'
            if eq:
                content_html += f'<div class="result-strip"><strong>证毕结论</strong><span>{escape(display(eq))}</span></div>'
            elif qed_text:
                content_html += f'<div class="result-strip"><strong>证毕 · Q.E.D.</strong><span>{escape(qed_text)}</span></div>'
            content_html += notes_html
        elif page.get("example"):
            ex = page["example"]
            ex_name = ex.get("name") or "典型例题"
            ex_problem = ex.get("problem") or ""
            ex_steps = ex.get("steps") or []
            ex_answer = ex.get("answer") or ""
            ex_mode = ex.get("mode", "stage")
            prob_paras = [p for p in [ex_problem, *body_list] if p]
            prob_html = (
                '<article class="example-problem">'
                '<div class="example-problem__head">'
                '<span class="box-kicker">典型例题</span>'
                f'<h3>{escape(ex_name)}</h3>'
                '</div>'
                f'<div class="example-problem__body prose">{paragraphs(prob_paras)}</div>'
                '</article>'
            )
            if ex_mode == "flow":
                rows = []
                for step in ex_steps:
                    eq_line = (
                        f'<div class="proof-math">{escape(display(step["equation"]))}</div>'
                        if step.get("equation")
                        else ""
                    )
                    rows.append(
                        '<div class="proof-step">'
                        f'<span>{escape(step["label"])}</span>'
                        f'<div>{eq_line}<p>{escape(step["text"])}</p></div>'
                        "</div>"
                    )
                steps_html = f'<div class="proof-flow example-flow">{"".join(rows)}</div>'
            else:
                steps_html = f'<div class="example-stage" data-step-count="{len(ex_steps)}">{derivation(ex_steps, rewind_label="重新演算")}</div>'
            ans_html = ""
            if ex_answer:
                ans_html = f'<div class="result-strip"><strong>结论与核验</strong><span>{escape(ex_answer)}</span></div>'
            elif eq:
                ans_html = f'<div class="result-strip"><strong>结论与核验</strong><span class="math-inline-wrap">{escape(display(eq))}</span></div>'
            content_html = f"{prob_html}{steps_html}{ans_html}{notes_html}"
        elif role == "activity":
            if not exercise:
                raise ValueError(f"Missing classroom model in {lesson['id']}")
            left_parts = [paragraphs(body_list)]
            if eq:
                left_parts.append(f'<p class="math">{escape(display(eq))}</p>')
            if diagram:
                left_parts.append(chart(diagram))
            left_parts.append(notes_html)
            content_html = (
                '<div class="two-column">'
                f'<div class="panel prose">{"".join(left_parts)}</div>'
                f'<div class="workbench">{exercise}</div>'
                "</div>"
            )
        elif role == "question":
            left_parts = [paragraphs(body_list)]
            if eq:
                left_parts.append(f'<p class="math">{escape(display(eq))}</p>')
            if diagram:
                left_parts.append(chart(diagram))
            left_parts.append(notes_html)
            content_html = (
                '<div class="two-column">'
                f'<div class="panel panel--gold prose"><span class="panel-kicker">题目条件与思考</span>{"".join(left_parts)}</div>'
                f'{test_form(content["checkpoint"])}'
                "</div>"
            )
        elif diagram:
            left_parts = [paragraphs(body_list)]
            if eq:
                left_parts.append(f'<p class="math">{escape(display(eq))}</p>')
            if steps:
                left_parts.append(derivation(steps))
            if panels:
                left_parts.append(
                    '<div class="story-grid">'
                    + "".join(
                        f'<article class="story-item"><span>{idx:02d}</span><h3>{escape(p["title"])}</h3><p>{escape(p["text"])}</p></article>'
                        for idx, p in enumerate(panels, 1)
                    )
                    + "</div>"
                )
            left_parts.append(notes_html)
            content_html = (
                '<div class="two-column">'
                f'<div class="definition-box prose">{"".join(left_parts)}</div>'
                f"{chart(diagram)}"
                "</div>"
            )
        elif steps:
            intro_html = f'<div class="prose slide-intro">{paragraphs(body_list)}</div>' if body_list else ""
            eq_strip = (
                f'<div class="result-strip"><strong>核心结论</strong><span class="math-inline-wrap">{escape(display(eq))}</span></div>'
                if eq
                else ""
            )
            content_html = f"{intro_html}{derivation(steps)}{eq_strip}{notes_html}"
        elif panels:
            intro_html = f'<div class="prose slide-intro">{paragraphs(body_list)}</div>' if body_list else ""
            cols = min(3, max(2, len(panels)))
            grid = (
                f'<div class="story-grid story-grid--{cols}">'
                + "".join(
                    f'<article class="story-item"><span>{idx:02d}</span><h3>{escape(p["title"])}</h3><p>{escape(p["text"])}</p></article>'
                    for idx, p in enumerate(panels, 1)
                )
                + "</div>"
            )
            eq_html = f'<p class="math">{escape(display(eq))}</p>' if eq else ""
            callout_html = (
                f'<div class="callout"><strong>要点</strong><span>{escape(callout_text)}</span></div>'
                if callout_text
                else ""
            )
            content_html = f"{intro_html}{grid}{eq_html}{callout_html}{notes_html}"
        elif eq:
            # Split statement-board or theorem-box layout so equation slides look designed, not raw text
            if len(body_list) >= 2:
                lead_p = body_list[0]
                rest_p = body_list[1:]
                content_html = (
                    '<div class="statement-board">'
                    f'<div class="statement-board__label"><span>核心关系</span>'
                    f'<div class="board-equation">{escape(display(eq))}</div></div>'
                    f'<div class="statement-board__body prose">'
                    f'<p class="board-lead">{escape(lead_p)}</p>'
                    f'{paragraphs(rest_p)}'
                    f"{notes_html}"
                    "</div></div>"
                )
            else:
                content_html = (
                    '<div class="theorem-box prose">'
                    f'<p class="math">{escape(display(eq))}</p>'
                    f"{paragraphs(body_list)}"
                    f"{notes_html}"
                    "</div>"
                )
        else:
            # Pure text / conceptual slide -> crisp theorem-box + warm gold callout strip
            callout_html = (
                f'<div class="callout"><strong>要点</strong><span>{escape(callout_text)}</span></div>'
                if callout_text
                else ""
            )
            content_html = (
                '<div class="definition-box prose">'
                f"{paragraphs(body_list)}"
                f"{notes_html}"
                "</div>"
                f"{callout_html}"
            )

        kicker_suffix = (
            " · 核心定理" if layout == "theorem"
            else " · 严格定义" if layout == "definition"
            else " · 定理证明" if layout == "proof"
            else " · 典型例题" if layout == "example"
            else " · 逐步推导" if layout == "derivation"
            else ""
        )
        sections.append(
            f'<section class="slide" data-page="{i}" data-role="{escape(role)}" data-layout="{escape(layout)}" '
            f'data-topic="{escape(plain_title)}" aria-labelledby="title-{i}" hidden>'
            f'<div class="slide__content">'
            f'<div class="slide-number">{i:02d} · {escape(section)}{kicker_suffix}</div>'
            f'<h2 id="title-{i}">{title}</h2>'
            f"{content_html}"
            f"</div></section>"
        )

    shortcuts = []
    first_thm = next((n for n, page in enumerate(pages, 1) if page.get("layout") in {"theorem", "definition"}), None)
    if first_thm is not None:
        shortcuts.append(f'<a href="#{first_thm}">核心定理</a>')
    first_prf = next((n for n, page in enumerate(pages, 1) if page.get("layout") in {"proof", "derivation"}), None)
    if first_prf is not None:
        shortcuts.append(f'<a href="#{first_prf}">证明与推导</a>')
    first_ex = next((n for n, page in enumerate(pages, 1) if page.get("layout") == "example"), None)
    if first_ex is not None:
        shortcuts.append(f'<a href="#{first_ex}">典型例题</a>')
    for role_key, label in [("activity", "课堂实验"), ("question", "随堂自测")]:
        first = next((n for n, page in enumerate(pages, 1) if page.get("role") == role_key), None)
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
    <button class="icon-button" type="button" id="fullscreen" aria-label="全屏" title="全屏">{ICON_FULLSCREEN}</button></nav>
    <progress aria-label="课时进度" value="1" max="{len(pages)}"></progress></header>
    <div class="stage">{"".join(sections)}</div><footer><label class="chapter-menu"><span>本讲目录</span>
    <select aria-label="跳到幻灯片">{"".join(options)}</select></label>
    <span class="lesson-reference">{escape(ref_badge)}</span>
    <div class="paging"><button type="button" id="previous">上一页</button><output id="counter" aria-live="polite">1 / {len(pages)}</output>
    <button type="button" id="next">下一页</button></div></footer>
    <noscript>启用 JavaScript 可操作模型和作答，也可下载 PowerPoint 阅读。</noscript></main>
    <dialog id="slide-overview" aria-labelledby="overview-heading"><header><h2 id="overview-heading">本讲概览</h2><button type="button" data-close>关闭</button></header><div class="thumb-grid">{"".join(thumbnails)}</div></dialog>
    {scripts}<script defer src="{shared}/presentation.js"></script></body></html>'''

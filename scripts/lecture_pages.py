"""Prepare one sequence of teaching pages for the website and PowerPoint."""

import re


URL = re.compile(r"https://[^\s，。；、）)<>]+")


def page_layout(page):
    if page.get("role") == "activity":
        return "experiment"
    if page.get("role") == "question":
        return "checkpoint"
    if page.get("theorem"):
        return "theorem"
    if page.get("definition"):
        return "definition"
    if page.get("proof"):
        return "proof"
    if page.get("example"):
        return "example"
    for field, layout in (
        ("panels", "comparison"),
        ("steps", "derivation"),
        ("diagram", "chart"),
        ("equation", "equation"),
    ):
        if page.get(field):
            return layout
    return "text"


def lecture_pages(course, lesson, content, book):
    chapter_ids = lesson.get("chapter_ids", [])
    chapter = " · ".join(c["title"] for c in course["chapters"] if c["id"] in chapter_ids)
    coverage = content.get("coverage", [])
    topics = {}
    group_by_topic = {}
    for group in coverage:
        topic = group["topic"]
        group_by_topic.setdefault(topic, group)
        for title in group["titles"]:
            topics.setdefault(title, topic)

    raw_slides = [
        dict(page, layout=page_layout(page), section=topics.get(page["title"], chapter))
        for page in content["slides"]
    ]

    # Insert dark section-divider slides when a lecture has multiple distinct
    # substantial coverage sections (matching numerical-methods T01/T02 pacing).
    ordered_topics = []
    topic_counts = {}
    for s in raw_slides:
        sec = s["section"]
        topic_counts[sec] = topic_counts.get(sec, 0) + 1
        if sec not in ordered_topics:
            ordered_topics.append(sec)

    substantial_topics = [t for t in ordered_topics if topic_counts[t] >= 2]
    insert_dividers = len(substantial_topics) >= 2 and len(raw_slides) >= 8

    slides = []
    seen_dividers = set()
    section_index = 0
    for s in raw_slides:
        sec = s["section"]
        if insert_dividers and sec in substantial_topics and sec not in seen_dividers:
            seen_dividers.add(sec)
            section_index += 1
            group = group_by_topic.get(sec, {})
            route = [
                p["title"]
                for p in raw_slides
                if p["section"] == sec
            ][:4]
            ref = group.get("reference", "")
            slides.append(
                {
                    "layout": "section",
                    "section": f"第 {section_index:02d} 部分",
                    "section_number": f"{section_index:02d}",
                    "title": sec,
                    "body": [ref] if ref else [f"本节围绕「{sec}」展开推导、例题与课堂检验。"],
                    "route": route,
                }
            )
        slides.append(s)

    hero = content.get("hero")
    if not hero:
        for page in raw_slides:
            if page.get("diagram"):
                hero = {"title": page["title"], **page["diagram"]}
                break
    opening = {
        "layout": "cover",
        "section": chapter,
        "title": content.get("headline", lesson["title"]),
        "body": [lesson["summary"]],
        "book": book["title"],
        "hero": hero,
    }
    reading = content["reading"]
    links = dict.fromkeys([content.get("reading_url"), *URL.findall(reading), book["url"]])
    closing = {
        "layout": "reading",
        "section": chapter,
        "title": "本讲教材与阅读范围",
        "body": [book["title"], *(s.strip() for s in URL.sub("", reading).splitlines() if s.strip())],
        "links": [link for link in links if link],
    }
    return [opening, *slides, closing]

"""Prepare one sequence of teaching pages for the website and PowerPoint."""

import re


URL = re.compile(r"https://[^\s，。；、）)】<>]+")


def page_layout(page):
    if page.get("role") == "activity":
        return "experiment"
    if page.get("role") == "question":
        return "checkpoint"
    for field, layout in (("panels", "comparison"), ("steps", "derivation"),
                          ("diagram", "chart"), ("equation", "equation")):
        if page.get(field):
            return layout
    return "text"


def lecture_pages(course, lesson, content, book):
    chapter_ids = lesson.get("chapter_ids", [])
    chapter = " · ".join(c["title"] for c in course["chapters"] if c["id"] in chapter_ids)
    topics = {}
    for group in content.get("coverage", []):
        for title in group["titles"]:
            topics.setdefault(title, group["topic"])

    slides = [
        dict(page, layout=page_layout(page), section=topics.get(page["title"], chapter))
        for page in content["slides"]
    ]
    hero = content.get("hero")
    if not hero:
        for page in slides:
            if page.get("diagram"):
                hero = {"title": page["title"], **page["diagram"]}
                break
    opening = {
        "layout": "cover", "section": chapter, "title": content.get("headline", lesson["title"]),
        "body": [lesson["summary"]], "book": book["title"], "hero": hero,
    }
    reading = content["reading"]
    links = dict.fromkeys([content.get("reading_url"), *URL.findall(reading), book["url"]])
    closing = {
        "layout": "reading", "section": chapter, "title": "本讲教材与阅读范围",
        "body": [book["title"], *(s.strip() for s in URL.sub("", reading).splitlines() if s.strip())],
        "links": [link for link in links if link],
    }
    return [opening, *slides, closing]

"""Extract the interactive portion of a lesson for its native slide."""

from pathlib import Path

from lxml import html


LAB_CLASSES = {
    "experiment",
    "intro-experiment",
    "lesson-lab",
    "numeric-experiment",
    "study-lab",
    "lab",
    "quiz",
}


def markup(element):
    return html.tostring(element, encoding="unicode", method="html", with_tail=False)


def experiment_nodes(control):
    """Prefer the author's lab container; older lessons use an h2-delimited block."""
    for parent in control.iterancestors():
        if (
            LAB_CLASSES.intersection(parent.classes)
            or "data-slide-activity" in parent.attrib
        ):
            return [parent]

    for row in (control, *control.iterancestors()):
        container = row.getparent()
        if container is None or container.tag not in {"main", "article"}:
            continue
        heading = next(
            (el for el in row.itersiblings(preceding=True) if el.tag == "h2"), None
        )
        if heading is None:
            break
        nodes = [heading]
        for sibling in heading.itersiblings():
            if sibling.tag in {"h2", "nav", "footer", "section", "script"}:
                break
            nodes.append(sibling)
        return nodes
    raise ValueError("Interactive controls need a lab container or a section heading")


def activity_markup(path: Path) -> tuple[str, str]:
    """Return an experiment fragment and its ordered scripts, relative to activity.html."""
    if not path.is_file():
        return "", ""
    document = html.document_fromstring(path.read_text(encoding="utf-8"))
    controls = document.xpath('//input[@type="range"] | //button[@data-answer]')
    if not controls:
        return "", ""
    nodes = experiment_nodes(controls[0])
    parts = "\n".join(markup(node) for node in nodes)

    # Preserve lesson-specific representations such as the water tank and its probes.
    # Scope their original CSS so rules for a label or table never affect other slides.
    css = "\n".join(document.xpath("//head/style/text()"))
    styles = "<style>@scope (.native-activity) {\n" + css + "\n}</style>" if css else ""
    if any(node.xpath('.//canvas[@id="plot"]') for node in nodes):
        styles += "<style>.native-activity .plot canvas{display:block;width:100%;height:15rem}</style>"

    fragments = f'<div class="native-activity">{styles}\n{parts}\n</div>'
    # The assessment form is a separate activity below the experiment.
    scripts = [
        markup(script)
        for script in document.xpath("//script")
        if Path(script.get("src", "")).name != "checkpoint.js"
    ]
    if any(node.xpath(".//canvas") for node in nodes):
        # Many lessons initially draw while their slide is hidden. Repaint with its
        # actual width on first display and after a responsive layout change.
        scripts.append("""<script>
(() => {
  const lab = document.querySelector('.native-activity');
  const slider = lab.querySelector('input[type="range"]');
  let lastWidth = 0;
  new ResizeObserver(([entry]) => {
    const width = entry.contentRect.width;
    if (width > 0 && lastWidth !== width && slider) {
      slider.dispatchEvent(new Event('input', { bubbles: true }));
    }
    lastWidth = width;
  }).observe(lab);
})();
</script>""")
    return "\n".join(line.rstrip() for line in fragments.splitlines()), "\n".join(scripts)

"""Typeset explicit LaTeX once and reuse its MathML tree for editable Office equations."""

from copy import deepcopy
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess

from lxml import etree as ET

INLINE = re.compile(r"\\\((.+?)\\\)", re.S)
ASSETS = Path(__file__).resolve().parents[1] / "assets"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
OFFICE_MATH = {}
LATIN_FONT = "Inter"
EA_FONT = "Microsoft YaHei"


def formulas(obj, field=None):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from formulas(value, key)
    elif isinstance(obj, list):
        for value in obj:
            yield from formulas(value, field)
    elif isinstance(obj, str):
        if field in {"equation", "corollary"}:
            yield obj
        else:
            yield from INLINE.findall(obj)


def group_nary_operands(math):
    """Supply the operand mrow that Office's XSLT expects after a bounded operator."""
    ns = "{http://www.w3.org/1998/Math/MathML}"
    scripts = {ns + name for name in ("msub", "msup", "msubsup", "munder", "mover", "munderover")}
    operators = {"∑", "∏", "∐", "∫", "∬", "∭", "∮", "∯", "∰", "⋃", "⋂", "⋀", "⋁"}
    closing = {"(": ")", "[": "]", "{": "}", "⟨": "⟩", "⌊": "⌋", "⌈": "⌉"}
    for node in reversed(list(math.iter())):
        if node.tag not in scripts or node[0].tag != ns + "mo" or node[0].text not in operators:
            continue
        if node.getparent().tag not in {ns + "mrow", ns + "mstyle"}:
            continue
        stop_at, term = [], []
        for sibling in node.itersiblings():
            # A closing parenthesis may carry an exponent, as in (x-y)^2.
            base = sibling[0] if sibling.tag in scripts else sibling
            token = base.text if base.tag in {ns + "mo", ns + "mi"} else None
            if stop_at and token == stop_at[-1]:
                stop_at.pop()
            elif token in closing:
                stop_at.append(closing[token])
            elif token in {"|", "∣", "‖"}:
                stop_at.append(token)
            elif not stop_at and token:
                if token in closing.values() or token in "=<>≤≥≠≈≃∼≡≅∝≔→⇒⇔,;:":
                    break
                if term and token in {"+", "−", "±", "∓"}:
                    break
            term.append(sibling)
        if term:
            operand = ET.Element(ns + "mrow")
            node.addnext(operand)
            operand.extend(term)


def prepare(*sources):
    values = sorted(
        {formula for src in sources for formula in formulas(src)} - OFFICE_MATH.keys()
    )
    if not values:
        return
    script = """
const katex=require(process.argv[1]);
const fs=require("node:fs");
const result=JSON.parse(fs.readFileSync(0,"utf8")).map(tex=>{
  try { return katex.renderToString(tex,{output:"mathml",throwOnError:true,strict:"ignore"}); }
  catch(err){throw new Error(tex+" : "+err.message);}
});
process.stdout.write(JSON.stringify(result));
"""
    run = subprocess.run(
        ["node", "-e", script, str(ASSETS / "katex/katex.min.js")],
        input=json.dumps(values),
        text=True,
        capture_output=True,
    )
    if run.returncode:
        raise ValueError(run.stderr[-1800:])
    xsl = Path(
        os.environ.get(
            "COURSEWARE_MML2OMML",
            "/Applications/Microsoft Word.app/Contents/Resources/mathml2omml.xsl",
        )
    )
    if not xsl.is_file():
        raise FileNotFoundError(
            "Set COURSEWARE_MML2OMML to the Office MML2OMML.XSL stylesheet"
        )
    transform = ET.XSLT(ET.parse(str(xsl)))
    for tex, markup in zip(values, json.loads(run.stdout), strict=True):
        math = ET.fromstring(markup.encode())[0]
        group_nary_operands(math)
        OFFICE_MATH[tex] = transform(math).getroot()


def append_equation(paragraph, tex, size, tone):
    wrapper = ET.SubElement(paragraph._p, "{%s}m" % A14, nsmap={"a14": A14})
    equation = deepcopy(OFFICE_MATH[tex])
    for run in equation.iter("{%s}r" % M):
        prop = ET.Element("{%s}rPr" % A, sz=str(round(size * 100)))
        fill = ET.SubElement(prop, "{%s}solidFill" % A)
        ET.SubElement(fill, "{%s}srgbClr" % A, val=tone)
        ET.SubElement(prop, "{%s}latin" % A, typeface="Cambria Math")
        at = 1 if len(run) and run[0].tag == "{%s}rPr" % M else 0
        run.insert(at, prop)
    wrapper.append(equation)


def pieces(text):
    end = 0
    for match in INLINE.finditer(text):
        if match.start() > end:
            yield False, text[end : match.start()]
        yield True, match[1]
        end = match.end()
    if end < len(text):
        yield False, text[end:]


def display(tex):
    return r"\(" + tex + r"\)"


@lru_cache(maxsize=1)
def measurement_page():
    import atexit
    from playwright.sync_api import sync_playwright

    service = sync_playwright().start()
    browser = service.chromium.launch(
        channel=os.environ.get("COURSEWARE_CHROME_CHANNEL", "chrome")
    )
    page = browser.new_page(viewport={"width": 1800, "height": 1300})
    page.goto((ASSETS / "katex/katex.min.css").as_uri())
    page.set_content("<main></main>")
    page.add_style_tag(url=(ASSETS / "katex/katex.min.css").as_uri())
    page.add_script_tag(path=str(ASSETS / "katex/katex.min.js"))
    page.evaluate("""async()=>{const s=document.createElement('span'); document.body.append(s);
      katex.render('\\\\frac{x^2}{\\\\sqrt{y}}+\\\\int_0^1 f(t)\\\\,dt',s);
      await document.fonts.ready; s.remove()}""")
    atexit.register(service.stop)
    atexit.register(browser.close)
    return page


MEASURE = Path(__file__).with_name("measure_math.js").read_text()


def style_run(run, size, tone, bold):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    run.font.name = LATIN_FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(tone)
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find("{%s}ea" % A)
    if ea is None:
        ea = ET.SubElement(rpr, "{%s}ea" % A)
    ea.set("typeface", EA_FONT)


def mixed_block(slide, x, y, w, h, paragraphs, size, tone, bold, compat_impress=False):
    from pptx.util import Pt, Inches
    from pptx.enum.text import MSO_AUTO_SIZE

    spec = {
        "paragraphs": [list(pieces(t)) for t in paragraphs],
        "width": w * 96,
        "height": h * 96,
        "size": size,
        "color": "#" + tone,
        "bold": bold,
    }
    layout = measurement_page().evaluate(MEASURE, spec)
    if layout["pt"] < min(size, 15) or layout["used"] > h * 96 + 2:
        print(
            "Typesetting review",
            slide.name,
            f"{layout['pt']} pt",
            round(layout["used"] - h * 96),
            paragraphs[0][:56],
            flush=True,
        )

    if not compat_impress:
        # Native Office / WPS single-textbox flow: paragraphs keep inline text and
        # editable OMML equations together so teachers can edit copy without overlapping boxes.
        shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = shape.text_frame
        frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = 0
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.word_wrap = True
        pt = layout["pt"]
        for index, raw in enumerate(paragraphs):
            p = frame.add_paragraph() if index else frame.paragraphs[0]
            parts = list(pieces(raw))
            next_parts = list(pieces(paragraphs[index + 1])) if index + 1 < len(paragraphs) else []
            before_eq = len(next_parts) == 1 and next_parts[0][0]
            p.space_after = Pt(0 if index + 1 == len(paragraphs) else (pt * 0.18 if before_eq else pt * 0.45))
            p.line_spacing = 1.24
            for is_math, seg in parts:
                if is_math:
                    append_equation(p, seg, pt, tone)
                elif seg:
                    run = p.add_run()
                    run.text = seg
                    style_run(run, pt, tone, bold)
        return shape

    # Legacy Impress-compatibility mode: split each measured span into its own textbox.
    for row in layout["lines"]:
        if not row.get("math") and not row.get("str", "").strip():
            continue
        shape = slide.shapes.add_textbox(
            Inches(x + row["x"] / 96),
            Inches(y + row["y"] / 96),
            Inches((row["w"] + (0 if "math" in row else 6)) / 96),
            Inches(max(row["h"], 1) / 96),
        )
        frame = shape.text_frame
        frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = 0
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.word_wrap = False
        paragraph = frame.paragraphs[0]
        if "math" in row:
            append_equation(paragraph, row["math"], layout["pt"], tone)
            shape._element.nvSpPr.cNvPr.set("descr", row["math"])
        else:
            run = paragraph.add_run()
            run.text = row["str"]
            style_run(run, layout["pt"], tone, bold)


def plain_label(text):
    """Native select controls only support text, so use a linear reading of the math."""

    def linear(node):
        name = ET.QName(node).localname
        if name == "t":
            return node.text or ""
        children = {ET.QName(el).localname: el for el in node}
        if name == "f":
            return "(" + linear(children["num"]) + ")/(" + linear(children["den"]) + ")"
        if name == "rad":
            return "√(" + linear(children["e"]) + ")"
        if name in {"sSup", "sSub", "sSubSup"}:
            base = linear(children["e"])
            if "sub" in children:
                base += "_" + linear(children["sub"])
            if "sup" in children:
                base += "^" + linear(children["sup"])
            return base
        return "".join(linear(el) for el in node)

    return "".join(
        linear(OFFICE_MATH[s]) if ismath else s for ismath, s in pieces(text)
    )

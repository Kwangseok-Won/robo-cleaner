"""Print docs/sensor_installation.md as static/sensor_installation.pdf, A4.

Every part of the guide gets a page of its own, so the text and the numbers are written
in one place only. markdown-it-py reads the Markdown by the rules that GitHub has, so
the paper has the same words. Only HTML is an error: GitHub shows some of it and hides
the rest. A link keeps its words, because a sheet of paper cannot follow it.

Chromium draws the pages. On a new computer it has to be fetched once:
    uv run --locked playwright install chromium

The PDF has a comment with a hash of everything that was printed, and one of itself.
With them, tests/integration/test_installation_guide.py notices a guide that was changed
and not printed again, and a PDF that was damaged.

Usage (from the repository root). A file that is there is never replaced, because
somebody may have written on it. Delete the stored PDF before you print it again:
    uv run --locked python scripts/print_installation.py
    uv run --locked python scripts/print_installation.py --out results/guide.pdf \
        --css fonts.css
"""

import argparse
import base64
import hashlib
import html
import os
import re
import tempfile
from itertools import pairwise
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

import cv2
import new_file
import numpy as np
from markdown_it import MarkdownIt
from markdown_it.token import Token

from robo_cleaner.config import ROOT

GUIDE = ROOT / "docs/sensor_installation.md"
STYLE = """
@page { size: A4; margin: 0 }
* { box-sizing: border-box }
body {
  margin: 0; color: #143344; font: 10.4pt/1.6 "Noto Sans CJK KR", "Noto Sans KR",
    "Malgun Gothic", "Apple SD Gothic Neo", sans-serif; word-break: keep-all;
  -webkit-print-color-adjust: exact;
}
section {
  width: 210mm; height: 297mm; padding: 11mm 14mm 9mm; break-after: page;
  display: flex; flex-direction: column;
}
section > main { flex: 1; overflow: hidden }
header, footer { display: flex; justify-content: space-between; align-items: center }
header { border-bottom: 1.5pt solid #143344; padding-bottom: 3mm; font-size: 8.5pt }
header b { font-size: 12.5pt }
footer { border-top: .5pt solid #9db0b9; padding-top: 2.5mm; font-size: 7.8pt }
header, footer { color: #47616f }
header b, footer b { color: #00766a }
h2 { margin: 6mm 0 3mm; font-size: 20.5pt; line-height: 1.2 }
h2 i { color: #00766a; font-style: normal; margin-right: 2mm }
h3 { margin: 5mm 0 2mm; font-size: 12.5pt; line-height: 1.3 }
p, ul, ol { margin: 0 0 2.6mm }
ul, ol { padding-left: 6mm }
li { margin-bottom: 1.3mm; padding-left: 1mm }
li::marker { color: #00766a; font-weight: 700 }
li:has(i) { list-style: none; margin-left: -6mm }
li i {
  display: inline-block; width: 3.6mm; height: 3.6mm; margin-right: 3mm;
  border: .8pt solid #143344; border-radius: .6mm; vertical-align: -.5mm;
}
figure { margin: 0 0 3mm; text-align: center; contain: paint }
svg { width: auto; height: auto; max-width: 100%; max-height: 92mm }
td img { display: block; width: 100% }
table { width: 100%; border-collapse: collapse; margin-bottom: 3mm; font-size: 9.4pt }
th { background: #143344; color: #fff; text-align: left; padding: 1.6mm 2.2mm }
td { border-bottom: .5pt solid #cfdbe0; padding: 1.7mm 2.2mm }
td:empty { width: 38mm; border-left: .5pt solid #cfdbe0 }
:where(td:first-child) { font-weight: 700 }
tr:nth-child(even) td { background: #f3f7f9 }
table:has(img) :is(td, th) { text-align: center; font-weight: 400 }
td:has(img) { padding: 0 1px }
table:not(:has(td:not(:empty))) td {
  width: auto; height: 8mm; border: .5pt solid #cfdbe0; background: none;
}
blockquote {
  margin: 3mm 0 0; padding: 2.4mm 4mm; border-left: 1.2mm solid #00766a;
  background: #e9f5f1; font-size: 9.6pt;
}
blockquote p:last-child { margin: 0 }
code { font-family: "DejaVu Sans Mono", Consolas, monospace; font-size: 8.6pt }
"""


SHAPES = {"svg", "g", "defs", "title", "desc", "text", "tspan", "path", "rect", "line"}
SHAPES |= {"circle", "ellipse", "polyline", "polygon", "marker"}
ElementTree.register_namespace("", "http://www.w3.org/2000/svg")


def shows(image):
    """Whether a picture leaves anything on white paper. It may be all transparent."""
    image = np.atleast_3d(image)
    ink = np.iinfo(image.dtype).max - image[..., :3]
    return bool((ink * (image[..., 3:] > 0) if image.shape[2] == 4 else ink).any())


MARKDOWN = MarkdownIt("commonmark").enable(["table", "strikethrough"])
BOX = "[ ] "  # to tick, at the beginning of an item


def photograph(path):
    """An address that has all of its bytes."""
    data = path.read_bytes()
    # The browser would print half a picture without a word.
    image = data and cv2.imdecode(np.frombuffer(data, np.uint8), -1)
    if image is None or not len(image):
        raise ValueError(f"Damaged picture: {path}")
    if not shows(image):
        raise ValueError(f"Nothing to see in the picture: {path}")
    # The page has the picture itself, so the hash is of what was printed.
    return f"data:image/png;base64,{base64.b64encode(data).decode()}"


def drawn(path):
    """A drawing as text. The browser would show half of one without a word."""
    try:
        drawing = ElementTree.fromstring(path.read_text("utf-8"))
    except ElementTree.ParseError as broken:
        raise ValueError(f"Damaged picture: {path} ({broken})") from None
    if more := {part.tag.split("}")[-1] for part in drawing.iter()} - SHAPES:
        raise ValueError(f"More than a drawing: {path} has {', '.join(sorted(more))}")
    return ElementTree.tostring(drawing, encoding="unicode")


def prepare(tokens):
    """Put the pictures and the boxes to tick into the text, and take the links away."""
    for token in tokens:
        for part in (token, *(token.children or ())):
            if part.type.startswith("html"):
                raise ValueError(f"GitHub may hide this: {part.content}")
    for number, words in enumerate(tokens):
        if words.type != "inline":
            continue
        parts = [part for part in words.children if not part.type.startswith("link_")]
        words.children = parts
        for part in parts:
            if part.type != "image":
                continue
            name = unquote(part.attrs["src"])
            if name.endswith(".svg"):
                before, after = tokens[number - 1], tokens[number + 1]
                if len(parts) > 1 or before.type != "paragraph_open":
                    raise ValueError(f"A drawing has to stand alone: {name}")
                for side in before, after:
                    side.tag, side.hidden = "figure", False
                before.attrSet("title", name)
                data = html.escape(drawn(GUIDE.parent / name))
                parts[:] = [made(f'<div data-svg="{data}"></div>')]
            else:
                part.attrs |= {"src": photograph(GUIDE.parent / name), "title": name}
        begins_item = tokens[number - 2].type == "list_item_open"
        if begins_item and parts and parts[0].content.startswith(BOX):
            parts[0].content = parts[0].content.removeprefix(BOX)
            parts.insert(0, made("<i></i>"))


def made(content):
    """HTML of this script."""
    return Token("html_inline", "", 0, content=content)


def pages(text):
    """Title and version of the guide, and a page for every heading of the 2nd level."""
    tokens = MARKDOWN.parse(text)
    prepare(tokens)
    heads = [i for i, one in enumerate(tokens) if (one.tag, one.level) == ("h2", 0)]
    heads = heads[::2]  # without their ends
    if not heads:
        raise ValueError("There is no heading of the 2nd level, so there is no page")
    # Who works with the paper does not need what is above them: who wrote it, links and
    # how to print it. Anything else would be missing without a word.
    above = "\n".join(text.split("\n")[: tokens[heads[0]].map[0]])
    links = r"(\[[^]]*\]\([^)]*\)( · )?)+"
    known = rf"# .+|.*· v\d+\.\d+\b.*|{links}|.*/print_installation\.py`.*"
    for part in re.split(r"\n{2,}", above.strip()):
        if not re.fullmatch(known, part):
            raise ValueError(f"This is not printed. It has to stand below: {part}")
    if not (version := re.search(r"· (v\d+\.\d+)\b", above)):
        raise ValueError("The guide has no version")

    def show(first, last):
        return MARKDOWN.renderer.render(tokens[first:last], MARKDOWN.options, {})

    title, sheets = show(1, 2), []  # a heading has three tokens, with its words between
    for number, (head, end) in enumerate(pairwise([*heads, None]), 1):
        name, inner = show(head + 1, head + 2), show(head + 3, end)
        sheets.append(
            f"<section><header><b>robo-cleaner</b><span>{title}</span></header>"
            f"<main><h2><i>{number:02}</i>{name}</h2>{inner}</main>"
            f"<footer><span>AM7T-106MP · {version[1]}</span>"
            f"<b>{number} / {len(heads)}</b></footer></section>"
        )
    return f"{html.unescape(title)} {version[1]}", "".join(sheets)


def fingerprint(sheets):
    """A hash of what the guide prints: the words, their look and the pictures."""
    return hashlib.sha256((STYLE + sheets).encode()).hexdigest()


def document(title, sheets, css=None):
    # The addresses in the added style begin at its own folder. There are no others.
    base = css and f'<base href="{css.resolve(strict=True).as_uri()}">'
    return (
        '<!doctype html><html lang="ko"><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title>{base or ''}<style>{STYLE}</style>"
        f"{sheets}</html>"
    )


# Every drawing gets a room of its own, with the fonts of the page. Its names and styles
# count only there. It is not read as HTML either, in which a comment or a title may end
# elsewhere and take the words behind the drawing away.
ADD_DRAWINGS = """(places, style) => places.forEach(place => {
  const file = new DOMParser().parseFromString(place.dataset.svg, "image/svg+xml");
  const room = place.attachShadow({mode: "open"});
  room.innerHTML = `<style>${style}</style>`;
  room.append(file.documentElement);
})"""
LOST_FONTS = """document.fonts.ready.then(all =>
  [...all].filter(font => font.status === "error").map(font => font.family))"""
# The signs of the page that no font has, each with the fonts and the weight of its own
# place: a drawing, code and bold words have others. The browser draws them all alike,
# as it does with a number that no sign has.
NO_FONT = r"""(async () => {
  const rooms = [...document.querySelectorAll("figure > div")];
  const parts = [document.body, ...rooms.map(room => room.shadowRoot)];
  const fonts = new Map();
  for (const part of parts) {
    const words = document.createTreeWalker(part, NodeFilter.SHOW_TEXT);
    while (words.nextNode()) {
      const { data, parentElement: place } = words.currentNode;
      if (!place || place.closest("style, title, desc")) continue;
      const { fontWeight, fontFamily } = getComputedStyle(place);
      const font = `${fontWeight} 32px ${fontFamily}`;
      if (!fonts.has(font)) fonts.set(font, new Set());
      const signs = data.match(/[^\s\p{Cc}\p{Cf}]/gu) ?? [];
      signs.forEach(sign => fonts.get(font).add(sign));
    }
  }
  const size = 50, lost = new Set();
  const pen = new OffscreenCanvas(size, size).getContext("2d");
  const look = sign => {
    pen.clearRect(0, 0, size, size);
    pen.fillText(sign, 5, 38);
    return pen.getImageData(0, 0, size, size).data.join();
  };
  for (const [font, signs] of fonts) {
    pen.font = font;
    await document.fonts.load(font, [...signs].join("")).catch(() => {});
    const none = look("\u{3FFFD}");
    for (const sign of signs) if (look(sign) === none) lost.add(sign);
  }
  return [...lost];
})()"""
ADD_FONTS = """css => {
  const style = document.createElement("style");
  style.textContent = css;
  document.head.append(style);
  return [...style.sheet.cssRules].every(rule => rule instanceof CSSFontFaceRule);
}"""


def draw(text, css=None):
    """The PDF: one sheet for every part, or an error. Nothing may be missing."""
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        page_file = Path(folder).resolve() / "guide.html"
        page_file.write_text(text, encoding="utf-8")
        browser = playwright.chromium.launch(
            executable_path=os.getenv("PLAYWRIGHT_MCP_EXECUTABLE_PATH")
        )
        page = browser.new_page(java_script_enabled=False)  # but not for evaluate()
        page.emulate_media(media="print")  # a style may be another one on paper
        page.goto(page_file.as_uri())
        page.eval_on_selector_all("figure > div", ADD_DRAWINGS, STYLE)
        # Any other rule could hide words, and the mark in the PDF knows nothing of it.
        # The browser itself tells what it has read.
        if css and not page.evaluate(ADD_FONTS, css.read_text(encoding="utf-8")):
            raise SystemExit(f"--css {css} may only have @font-face rules")
        unknown = page.evaluate(NO_FONT)
        if lost := page.evaluate(LOST_FONTS):  # another one may have no Korean letters
            raise SystemExit(f"The browser does not find the font {', '.join(lost)}")
        if unknown:  # it would print empty boxes
            words = f"No font here has {' '.join(unknown[:9])}"
            raise SystemExit(f"{words}. Install one, or name its file with --css")
        absent = page.eval_on_selector_all(
            "img", "all => all.filter(p => !p.naturalWidth).map(p => p.title)"
        )
        for figure in page.locator("figure").all():
            seen = np.frombuffer(figure.screenshot(), np.uint8)
            if not shows(cv2.imdecode(seen, cv2.IMREAD_UNCHANGED)):
                absent.append(figure.get_attribute("title"))
        if absent:
            raise SystemExit(f"The browser does not show {', '.join(absent)}")
        full = page.eval_on_selector_all(
            "main",
            "all => all.map(p => [p.scrollHeight - p.clientHeight,"
            " p.scrollWidth - p.clientWidth])",
        )
        if max(map(max, full)) > 0:
            raise SystemExit(f"Too much for a page, in px down and across: {full}")
        pdf = page.pdf(prefer_css_page_size=True, print_background=True)
        browser.close()
    return pdf


def signed(pdf, mark):
    """The PDF with a comment in front of its last lines, where it moves nothing.

    It tells what was printed, and the hash of the PDF without this comment.
    """
    head, end = pdf.rsplit(b"startxref", 1)
    whole = hashlib.sha256(pdf).hexdigest()
    return head + f"% Printed from {mark} as {whole}\n".encode() + b"startxref" + end


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out", type=Path, default=ROOT / "static/sensor_installation.pdf"
    )
    parser.add_argument(
        "--css",
        type=Path,
        help="@font-face rules for a font that is not installed, and nothing else",
    )
    args = parser.parse_args()
    if args.out.suffix.lower() != ".pdf":  # so it is none of the files it is made from
        parser.error("--out has to end in .pdf")
    if new_file.is_taken(args.out):
        words = "Delete it first, or give a new name with --out"
        parser.error(f"{args.out} is there, and it stays. {words}")
    # Read once. Somebody may change the guide or a drawing while the browser prints.
    try:
        title, sheets = pages(GUIDE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as fault:
        parser.exit(1, f"{fault}\n")
    pdf = draw(document(title, sheets, args.css), args.css)
    new_file.save(args.out, signed(pdf, fingerprint(sheets)))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()

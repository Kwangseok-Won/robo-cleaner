"""Print docs/sensor_installation.md as static/sensor_installation.pdf, A4.

Every part of the guide gets a page of its own, so the text and the numbers are written
in one place only. This reads just the Markdown that the guide has: headings, lists,
tables, notes, pictures, bold words and code. A link keeps its words, because a sheet of
paper cannot follow it.

Chromium draws the pages. On a new computer it has to be fetched once:
    uv run --locked playwright install chromium

The PDF has a comment with a hash of everything that was printed, and one of itself.
With them, tests/integration/test_installation_guide.py notices a guide that was changed
and not printed again, and a PDF that was damaged.

Usage (from the repository root):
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
from pathlib import Path
from xml.etree import ElementTree

import cv2
import numpy as np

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
ul.boxes { list-style: none; padding-left: 0 }
ul.boxes i {
  display: inline-block; width: 3.6mm; height: 3.6mm; margin-right: 3mm;
  border: .8pt solid #143344; border-radius: .6mm; vertical-align: -.5mm;
}
figure { margin: 0 0 3mm; text-align: center; contain: paint }
svg { width: auto; height: auto; max-width: 100%; max-height: 92mm }
td img { display: block; width: 100% }
table { width: 100%; border-collapse: collapse; margin-bottom: 3mm; font-size: 9.4pt }
th { background: #143344; color: #fff; text-align: left; padding: 1.6mm 2.2mm }
td { border-bottom: .5pt solid #cfdbe0; padding: 1.7mm 2.2mm }
.write { width: 38mm }
td.write { border-left: .5pt solid #cfdbe0 }
td:first-child { font-weight: 700 }
tr:nth-child(even) td { background: #f3f7f9 }
table.pictures td, table.pictures th { text-align: center; font-weight: 400 }
table.pictures td:has(img) { padding: 0 1px }
table.blank td { height: 8mm; border: .5pt solid #cfdbe0; background: none }
blockquote {
  margin: 3mm 0 0; padding: 2.4mm 4mm; border-left: 1.2mm solid #00766a;
  background: #e9f5f1; font-size: 9.6pt;
}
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


# Signs with which Markdown does more than the guide needs. On GitHub they would look
# otherwise than on paper, so they are an error. Below are those of whole lines: also
# the line below a heading or below the head of a table, and one that has to end there.
UNKNOWN = re.compile(r"[\\*`~\[\]]|<(?=[A-Za-z/!?])|&#?\w+;|(?<!\w)_|_(?!\w)")
BLOCKS = r"#+ |> |\||- |\d+\. "
OTHERS = r"\s|#{4}|## |# |[+*] |\d+\) |```|~~~|>(?! )|(?!\|)[-:| ]*-[-:| ]*$|=+$"
OTHERS += r"|.*  $|#+ .* #+$"
ADDRESS = r"\(((?:[^()]|\([^()]*\))+)\)"  # of a link. It may have one pair of brackets


def inline(text):
    """Bold words, code and pictures. Of a link only the words stay."""
    ready = []

    def keep(match):
        """What looks like Markdown in here is none, so it waits for the rest."""
        words, name, code = match.groups()
        code = code and f"<code>{html.escape(code, quote=False)}</code>"
        ready.append(code or picture(words, name))
        return "\0"

    def picture(words, name):
        path = GUIDE.parent / name
        data = path.read_bytes()
        # The browser would print half a picture without a word.
        image = data and cv2.imdecode(np.frombuffer(data, np.uint8), -1)
        if image is None or not len(image):
            raise ValueError(f"Damaged picture: {path}")
        if not shows(image):
            raise ValueError(f"Nothing to see in the picture: {path}")
        words, name = html.escape(words), html.escape(name)
        # The page has the picture itself, so the hash is of what was printed.
        data = base64.b64encode(data).decode()
        return f'<img src="data:image/png;base64,{data}" alt="{words}" title="{name}">'

    text, bold = text.strip(), re.compile(r"\*\*(.+?)\*\*")
    left = re.sub(rf"!\[([^]]*)\]{ADDRESS}|`([^`]+)`", keep, text)
    left = re.sub(rf"\[([^]]*)\]{ADDRESS}", r"\1", left)
    if sign := UNKNOWN.search(bold.sub(r"\1", left)):
        raise ValueError(f"The printer does not know what {sign[0]} means here: {text}")
    left = bold.sub(r"<b>\1</b>", html.escape(left, quote=False))
    return re.sub("\0", lambda _: ready.pop(0), left)


def listed(lines):
    """A list with numbers, points or boxes to tick."""
    kinds = {"ol": r"\d+\. ", "ul class=boxes": r"- \[ \] ", "ul": "- "}
    for kind, mark in kinds.items():
        if all(re.match(mark, line) for line in lines):
            box = "<i></i>" if "boxes" in kind else ""
            items = [re.sub(f"^{mark}", "", line) for line in lines]
            if more := [one for one in items if re.match(f"{BLOCKS}|{OTHERS}", one)]:
                raise ValueError(f"An item has more than words: {more[0]}")
            rows = "".join(f"<li>{box}{inline(item)}</li>" for item in items)
            first = int(lines[0].partition(".")[0]) if kind == "ol" else 1
            start = f" start={first}" * (first != 1)
            return f"<{kind}{start}>{rows}</{kind.split()[0]}>"
    raise ValueError(f"Unknown list: {lines[0]}")


def tabled(lines):
    bare = [line.strip().removeprefix("|").removesuffix("|") for line in lines]
    rows = [[cell.strip() for cell in line.split("|")] for line in bare]
    head, rule, *body = rows
    if not all(re.fullmatch(r":?-+:?", cell) for cell in rule):
        raise ValueError(f"No table: {lines[0]}")
    if any(len(row) != len(head) for row in body):
        raise ValueError(f"A row has another number of cells: {lines[0]}")
    kind = "blank" if not any(map("".join, body)) else ""
    kind = "pictures" if "![" in lines[2] else kind
    # A column without words is there to write in.
    use = [
        "" if any(column) else ' class="write"' for column in zip(*body, strict=True)
    ]

    def cells(row, tag):
        pairs = zip(row, [""] * len(row) if kind else use, strict=True)
        return "".join(f"<{tag}{own}>{inline(cell)}</{tag}>" for cell, own in pairs)

    rows = "".join(f"<tr>{cells(row, 'td')}</tr>" for row in body)
    head = f"<thead><tr>{cells(head, 'th')}</tr></thead>"
    return f'<table class="{kind}">{head}{rows}</table>'


def drawn(path):
    """A drawing as text. The browser would show half of one without a word."""
    try:
        drawing = ElementTree.fromstring(path.read_text("utf-8"))
    except ElementTree.ParseError as broken:
        raise ValueError(f"Damaged picture: {path} ({broken})") from None
    if more := {part.tag.split("}")[-1] for part in drawing.iter()} - SHAPES:
        raise ValueError(f"More than a drawing: {path} has {', '.join(sorted(more))}")
    return ElementTree.tostring(drawing, encoding="unicode")


def block(text):
    """One paragraph, or what stands in the place of one. No word may get lost."""
    lines = text.splitlines()
    first = lines[0]
    if other := [line for line in lines if re.match(OTHERS, line)]:
        raise ValueError(f"The printer does not know such a line: {other[0]}")
    if first.startswith("### "):
        rest = block("\n".join(lines[1:])) if lines[1:] else ""
        return f"<h3>{inline(first[4:])}</h3>{rest}"
    if first.startswith("> "):
        if not all(line.startswith("> ") for line in lines):
            raise ValueError(f"A note goes on without its mark: {first}")
        words = [line[2:] for line in lines]
        if any(re.match(f"{BLOCKS}|{OTHERS}", line) for line in words):
            raise ValueError(f"A note has more than words: {first}")
        return f"<blockquote>{inline(' '.join(words))}</blockquote>"
    if first.startswith("|"):
        return tabled(lines)
    if re.match(r"- |\d+\. ", first):
        return listed(lines)
    drawing = re.fullmatch(rf"!\[[^]]*\]{ADDRESS}", text)
    if drawing and drawing[1].endswith(".svg"):
        name, data = map(html.escape, (drawing[1], drawn(GUIDE.parent / drawing[1])))
        return f'<figure title="{name}"><div data-svg="{data}"></div></figure>'
    for line in lines[1:]:
        if re.match(BLOCKS, line):
            raise ValueError(f"No empty line before: {line}")
    return f"<p>{inline(' '.join(lines))}</p>"


def pages(text):
    """Title and version of the guide, and a page for every heading of the 2nd level."""
    head, *parts = re.split(r"^## ", text, flags=re.MULTILINE)
    title = re.search(r"^# (.+)$", head, re.MULTILINE)[1]
    version = re.search(r"· (v\d+\.\d+)\b", head)[1]
    # Who works with the paper does not need the rest of the head: who wrote it, links
    # and how to print it. Anything else would be missing without a word.
    links = rf"(\[[^]]*\]{ADDRESS}( · )?)+"
    known = rf"# .+|.*· v\d+\.\d+\b.*|{links}|.*/print_installation\.py`.*"
    for part in re.split(r"\n{2,}", head.strip()):
        if not re.fullmatch(known, part):
            raise ValueError(f"This is not printed. It has to stand below: {part}")
    sheets = []
    for number, part in enumerate(parts, 1):
        name, _, rest = part.partition("\n")
        # A list with numbers goes on after an empty line, as on GitHub.
        rest = re.sub(r"^(\d+\. .*)\n{2,}(?=\d+\. )", r"\1\n", rest, flags=re.MULTILINE)
        inner = "\n".join(map(block, re.split(r"\n{2,}", rest.strip())))
        sheets.append(
            f"<section><header><b>robo-cleaner</b><span>{inline(title)}</span></header>"
            f"<main><h2><i>{number:02}</i>{inline(name)}</h2>{inner}</main>"
            f"<footer><span>AM7T-106MP · {version}</span>"
            f"<b>{number} / {len(parts)}</b></footer></section>"
        )
    return f"{title} {version}", "".join(sheets)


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


MARK = re.compile(rb"^% Printed from \w{64} as (\w{64})\n", re.MULTILINE)


def untouched(path):
    """Whether this script printed the file and nobody has written on it since. A reader
    of PDFs keeps the comment when it adds notes, but then the hash does not fit."""
    before, *rest = MARK.split(path.read_bytes())
    if len(rest) != 2:
        return False
    whole, after = rest
    return hashlib.sha256(before + after).hexdigest().encode() == whole


def save(pdf, out):
    """Write the guide in the place of an older one, but of no other file.

    If the disk is full, the older one stays whole.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    new = not os.path.lexists(out)
    ready = out if new else out.with_name(f"{out.name}.{os.getpid()}.part")
    stream = ready.open("xb")
    try:
        with stream:
            stream.write(pdf)
        if not new:
            if out.exists() and not untouched(out):
                raise FileExistsError(f"{out} was changed meanwhile. It stays")
            ready.replace(out)
    except BaseException:
        ready.unlink()
        raise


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
    if args.out.exists() and not untouched(args.out):
        words = "and this script did not print it, or somebody has written on it"
        parser.error(f"{args.out} is there, {words}. It stays")
    # Read once. Somebody may change the guide or a drawing while the browser prints.
    title, sheets = pages(GUIDE.read_text(encoding="utf-8"))
    pdf = draw(document(title, sheets, args.css), args.css)
    save(signed(pdf, fingerprint(sheets)), args.out)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()

"""The guide for the three phones, the settings and the printed guide say the same."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.request import url2pathname
from xml.etree import ElementTree

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

DOCS = ROOT / "docs"
GUIDE = (DOCS / "sensor_installation.md").read_text(encoding="utf-8")
VIEWS = (DOCS / "bin_views.md").read_text(encoding="utf-8")
SETUP = load_config()["bin_views"]
PHONES = {"s8": "Galaxy S8+", "s7": "Galaxy S7 edge", "grand": "Galaxy Grand Max"}
TABLE_MM = 720  # height of the table, docs/setup.md


@pytest.fixture
def printer(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import print_installation

    return print_installation


def place(name):
    """U, V and H of a lens in mm, its distance from P and how far down it looks."""
    x, y, z = SETUP[name]["position_m"]
    away = np.subtract(SETUP[name]["position_m"], SETUP["aim_m"])
    down = np.rad2deg(np.arctan2(away[2], np.hypot(*away[:2])))
    lens = round(500 - 1000 * y), round(100 + 1000 * x), round(1000 * z)
    return *lens, round(1000 * np.linalg.norm(away)), f"{down:.1f}".removesuffix(".0")


@pytest.mark.parametrize(("name", "phone"), PHONES.items())
def test_both_guides_have_the_places_of_the_settings(name, phone):
    u, v, h, _, down = place(name)
    (row,) = re.findall(rf"^\| .. · {re.escape(phone)} \|(.+)\|$", GUIDE, re.MULTILINE)
    assert [cell.strip() for cell in row.split("|")] == [
        f"{u:,}, {v}",
        f"{h}",
        f"{h + TABLE_MM:,}",
        f"{down}°",
    ]
    (row,) = re.findall(rf"^\| \d대 · .*{re.escape(phone)}.*$", VIEWS, re.MULTILINE)
    lens, angles = row.split("|")[2:4]
    assert lens.strip() == f"({u}, {v}, {h})mm"
    assert angles.strip() == f"{down}° / {SETUP[name]['fovy_deg']}°"


def test_the_distances_and_angles_of_view_are_those_of_the_settings():
    top, front, side = (place(name)[3] for name in PHONES)
    assert f"상부 {top}mm, 정면 약 {front}mm, 측면 약 {side:,}mm" in GUIDE
    # Two phones of one kind may still see different angles, once they are measured.
    top, front, side = (SETUP[name]["fovy_deg"] for name in PHONES)
    assert f"세로 화각은 상부 {top}°, 정면 {front}°, 측면 {side}°로" in GUIDE


def words_of(drawing):
    """Every text of a drawing."""
    parts = ElementTree.parse(DOCS / f"img/{drawing}.svg").iter()
    texts = (part for part in parts if part.tag.endswith("}text"))
    return [" ".join("".join(text.itertext()).split()) for text in texts]


def test_the_drawings_and_the_steps_have_the_places_of_the_settings():
    """They are printed as well. The drawings once had the name of another phone."""
    plan, side = words_of("sensor_plan"), words_of("sensor_side")
    p = place("s8")[:2]  # the lens above hangs over the point where all of them look
    for name, where in {"s8": "상부", "s7": "정면", "grand": "오른쪽"}.items():
        u, v, h, _, down = place(name)
        assert f"{where} {PHONES[name].removeprefix('Galaxy ')}" in plan
        assert {f"{h}", f"{down}°"} <= {*side}
        if name != "s8":
            assert f"({u:,}, {v})" in plan
            across = f"{round(np.hypot(u - p[0], v - p[1]))}"  # on the table
            assert across in side
            assert f"수평거리 {across}mm에 높이 {h}mm" in GUIDE
            assert f"{90 - float(down):.1f}° 기울입니다" in GUIDE
    assert {f"P ({p[0]}, {p[1]})", "B (500, 100)"} <= {*plan}
    phones = {phone.removeprefix("Galaxy ") for phone in PHONES.values()}
    assert {word for word in side if re.match(r"S\d|Grand|Galaxy", word)} == phones


class Words(HTMLParser):
    """The words of a page without its head and foot, so with the small print."""

    def __init__(self, page):
        super().__init__()
        self.inside, self.words = False, []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.inside |= tag in ("main", "aside", "svg")
        self.drawing = tag == "svg"

    def handle_endtag(self, tag):
        self.inside &= tag not in ("main", "aside")

    def handle_data(self, data):
        self.words += data.split() if self.inside else []


def test_the_printed_guide_has_every_word_of_the_text(printer):
    """In the same order, and nothing of the Markdown around them."""
    title, sheets = printer.pages(GUIDE)
    drawings = re.compile(r"<figure .*?</figure>", re.DOTALL)
    assert len(drawings.findall(sheets)) == 3
    printed = " ".join(Words(drawings.sub("", sheets)).words)
    text = GUIDE.partition("\n")[2]  # the title is in the head of every page
    text = re.sub(r"!\[[^]]*\]\(\S+\)", "", text)  # pictures and drawings
    text = re.sub(r"\[([^] ][^]]*)\]\([^)\s]+\)", r"\1", text)
    text = re.sub(r"^\|[-:| ]+\|$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^(#+|>|- \[ \]|-|\d+\.) ", "", text, flags=re.MULTILINE)
    # The signs in code stay. They are no Markdown.
    text = re.sub(r"`([^`]+)`|\*\*|\|", lambda sign: sign[1] or " ", text)
    numbers = [f"0{number}" for number in range(1, 6)]
    heads = [line[3:] for line in GUIDE.splitlines() if line.startswith("## ")]
    for number, head in zip(numbers, heads, strict=True):
        printed = printed.replace(f"{number} {head}", head, 1)
        assert f"<i>{number}</i>{head}</h2>" in sheets
    assert "".join(printed.split()) == "".join(text.split())
    assert "<a " not in sheets  # paper cannot follow it
    version = re.search(r"· (v\d+\.\d+) ·", GUIDE)[1]
    assert title == f"카메라 센서 설치 가이드 {version}"


def printed_as(printer, text):
    """The mark in the PDF of this text."""
    _, sheets = printer.pages(text)
    return printer.fingerprint(sheets)


def test_the_stored_guide_was_printed_from_this_text(printer):
    """And with this look and these pictures. A comment in the PDF has their hash, and
    that of the PDF: a damaged page may be white without any other sign of it."""
    title, _ = printer.pages(GUIDE)
    stored = (ROOT / "static/sensor_installation.pdf").read_bytes()
    (written,) = re.findall(rb"/Title <([0-9A-F]+)>", stored)
    assert bytes.fromhex(written.decode()).decode("utf-16") == title
    assert len(re.findall(rb"/Type /Page\b", stored)) == GUIDE.count("\n## ")
    line = re.compile(rb"^% Printed from (\w{64}) as (\w{64})\n", re.MULTILINE)
    before, mark, whole, after = line.split(stored)
    assert mark.decode() == printed_as(printer, GUIDE)
    assert whole.decode() == hashlib.sha256(before + after).hexdigest()
    for words in ("안전 끈", "전원"):
        assert words in GUIDE
        changed = GUIDE.replace(words, "", 1)
        assert printed_as(printer, changed) != printed_as(printer, GUIDE)


@pytest.fixture
def own_guide(printer, monkeypatch, tmp_path):
    """A short guide with one picture, in a folder of its own."""
    _, png = cv2.imencode(".png", np.arange(48, dtype=np.uint8).reshape(4, 4, 3))
    (tmp_path / "look.png").write_bytes(png)
    guide = tmp_path / "guide.md"
    text = "# Title\n\n· v0.1 ·\n\n## Part\n\n| a |\n| --- |\n| ![b](look.png) |\n"
    guide.write_text(text, encoding="utf-8")
    monkeypatch.setattr(printer, "GUIDE", guide)
    return guide


def test_a_picture_that_is_missing_or_damaged_is_an_error(printer, own_guide):
    text, look = own_guide.read_text("utf-8"), own_guide.with_name("look.png")
    whole, first = look.read_bytes(), printed_as(printer, text)
    assert base64.b64encode(whole).decode() in printer.document(*printer.pages(text))
    for data in (whole[:-20], whole[: len(whole) // 2], b"no picture", b""):
        look.write_bytes(data)
        with pytest.raises(ValueError, match=r"Damaged picture.*look\.png"):
            printer.pages(text)
    clear, white = np.zeros((4, 4, 4), np.uint8), np.full((4, 4, 3), 255, np.uint8)
    for picture in (clear, white, white[..., 0], white.astype(np.uint16) * 257):
        look.write_bytes(cv2.imencode(".png", picture)[1])
        with pytest.raises(ValueError, match=r"Nothing to see.*look\.png"):
            printer.pages(text)
    clear[0, 0] = 0, 0, 255, 255
    look.write_bytes(cv2.imencode(".png", clear)[1])
    assert "look.png" in printer.pages(text)[1]
    _, other = cv2.imencode(".png", np.zeros((4, 4, 3), np.uint8))
    look.write_bytes(other)
    assert printed_as(printer, text) != first
    look.unlink()
    with pytest.raises(FileNotFoundError, match=r"look\.png"):
        printer.pages(text)


SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9">{}</svg>'
HEAD = "# Title\n\n· v0.1 ·\n\n## Part\n\n"


def body(printer, text):
    """What stands below the heading of a page."""
    _, sheets = printer.pages(HEAD + text)
    return sheets.partition("</h2>")[2].partition("</main>")[0]


@pytest.mark.parametrize(
    ("data", "fault"),
    [
        ("", "Damaged picture"),
        ("<svg><g></svg>", "Damaged picture"),
        ("<svg><path d=", "Damaged picture"),
        (SVG.replace("{}", "<style>path { display: none }</style>"), "has style"),
        (SVG.format("<foreignObject/>"), "has foreignObject"),
        (SVG.format("<script>document.body.remove()</script>"), "has script"),
    ],
)
def test_a_drawing_is_whole_and_brings_nothing_but_shapes(
    printer, own_guide, data, fault
):
    side = own_guide.with_name("side.svg")
    side.write_text(data, encoding="utf-8")
    with pytest.raises(ValueError, match=fault) as told:
        body(printer, "![side](side.svg)")
    assert "side.svg" in str(told.value)


def test_a_drawing_stands_alone(printer, own_guide):
    """Otherwise there is no place of its own for it, and nobody would see it."""
    own_guide.with_name("side.svg").write_text(SVG.format("<g/>"), encoding="utf-8")
    drawing = "![side](side.svg)"
    figure = '<figure title="side.svg"><div data-svg="&lt;svg '
    for text in (drawing, f"- {drawing}", f"> {drawing}", f"1. a\n\n   {drawing}"):
        assert body(printer, text).count(figure) == 1, text
    for text in (
        f"a {drawing}",
        f"{drawing} {drawing}",
        f"| a |\n| - |\n| {drawing} |",
    ):
        with pytest.raises(ValueError, match=r"has to stand alone: side\.svg"):
            body(printer, text)


def test_the_ends_of_the_lines_change_nothing(printer, own_guide):
    """Git may give a drawing other ones on Windows, and the same is printed."""
    text = f"{HEAD}![side](side.svg)\n"
    side, marks = own_guide.with_name("side.svg"), set()
    for end in ("\n", "\r\n"):
        side.write_bytes(SVG.format(f'<path{end} d="M0 0H9"/>').encode())
        marks.add(printed_as(printer, text))
    assert len(marks) == 1


def printed(guide, *options, act="printer.main()"):
    """Print another guide with the real browser, in a process of its own: only one part
    of a process may use Playwright at a time, and other tests do."""
    guide.with_name("a.pdf").unlink(missing_ok=True)
    code = "import os, sys, pathlib, print_installation as printer\n"
    code += f"printer.GUIDE = pathlib.Path(sys.argv.pop(1))\n{act}"
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            guide,
            "--out",
            guide.with_name("a.pdf"),
            *options,
        ],
        cwd=ROOT / "scripts",
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    if "playwright install" in done.stderr:  # nobody would see that in CI
        miss = pytest.fail if os.getenv("CI") else pytest.skip
        miss("Requires uv run --locked playwright install chromium")
    return done


@pytest.mark.parametrize(
    ("inside", "seen"),
    [
        ('<path d="M0 0H9V9Z"/>', True),
        ("<text y='9'>AM7T</text>", True),
        ("", False),
        ('<defs><rect width="9" height="9"/></defs>', False),
        ('<rect width="9" height="9" fill="none"/>', False),
        ('<rect width="9" height="9" fill="white"/>', False),
    ],
)
def test_a_drawing_that_shows_nothing_is_not_printed(own_guide, inside, seen):
    """The page would have an empty place, and the PDF as many sheets as before."""
    text = f"{HEAD}![side](side.svg)\n"
    own_guide.write_text(text, encoding="utf-8")
    side = own_guide.with_name("side.svg")
    side.write_text(SVG.format(inside), encoding="utf-8")
    done = printed(own_guide)
    assert (done.returncode == 0) == seen, done.stderr
    assert own_guide.with_name("a.pdf").exists() == seen
    assert ("does not show side.svg" in done.stderr) == (not seen)


LOOK = """
from playwright.sync_api import Page


def look(page, **_):
    for number, part in enumerate(page.locator("h2, figure, li").all()):
        part.screenshot(path=printer.GUIDE.with_name(f"{number}.png"))
    return b"startxref"


Page.pdf = look
printer.main()
"""


def looked(guide, *drawings):
    """Pictures of the heading, the drawings and the list of a page, at the moment when
    it would be printed."""
    text = HEAD
    for number, drawing in enumerate(drawings):
        guide.with_name(f"{number}.svg").write_text(drawing, encoding="utf-8")
        text += f"![side]({number}.svg)\n\n"
    guide.write_text(f"{text}- last\n", encoding="utf-8")
    done = printed(guide, act=LOOK)
    assert done.returncode == 0, done.stderr
    return [cv2.imread(str(name)) for name in sorted(guide.parent.glob("?.png"))]


def test_a_drawing_covers_nothing_around_it(own_guide):
    """Its shapes may reach out of it. They end where its own place does."""
    side = '<rect x="-999" y="-999" width="1999" height="1999"/>'
    wide = SVG.replace(">{}", ' overflow="visible">{}').format(side)
    head, _, last = looked(own_guide, wide)
    for words in (head, last):
        assert np.median(words) == 255 and words.min() < 100  # paper and its words


def test_a_drawing_changes_nothing_but_itself(own_guide):
    """Two may use one name for different things. And HTML has other ends for a comment,
    an instruction and a title: what follows would count for the page."""
    hidden = "><style>li { display: none }</style>"
    ahead = f"<?a {hidden} ?><!--{hidden} -->"
    arrow = """<desc>a<title/></desc>
        <defs><marker id="arrow" markerWidth="9" markerHeight="9"><path
        d="M0 0H9V9H0Z" fill="{}"/></marker></defs>
        <path d="M0 0H4" marker-end="url(#arrow)"/>"""
    head, *arrows, last = looked(
        own_guide, *(ahead + SVG.format(arrow.format(c)) for c in ("red", "blue"))
    )
    assert max(head.min(), last.min()) < 100  # their words
    red, blue = (0, 0, 255), (255, 0, 0)
    seen = [[(one == c).all(axis=2).any() for c in (red, blue)] for one in arrows]
    assert seen == [[True, False], [False, True]]


@pytest.mark.parametrize(
    ("css", "fine"),
    [
        ('/* a */ @font-face { font-family: "A"; src: url(a.woff2) }\n/* b */', True),
        ("section:last-child { display: none }", False),
        ("@media print { @font-face { src: url(a) } }", False),
        ('@import "other.css";', False),
        # Who takes away what is between the signs of a comment takes the rule as well.
        (
            """@font-face { font-family: "/*"; src: url(a) } td { display: none }
            @font-face { font-family: "*/"; src: url(b) }""",
            False,
        ),
    ],
)
def test_the_added_style_brings_nothing_but_fonts(own_guide, css, fine):
    """The mark in the PDF knows nothing of it, so it must not hide a word."""
    file = own_guide.with_name("more.css")
    file.write_text(css, encoding="utf-8")
    done = printed(own_guide, "--css", file)
    assert (done.returncode == 0) == fine, done.stderr
    assert own_guide.with_name("a.pdf").exists() == fine
    assert ("may only have @font-face rules" in done.stderr) == (not fine)


def test_a_font_that_is_not_there_is_an_error(own_guide):
    """The browser would take another one, which may have no Korean letters."""
    file = own_guide.with_name("more.css")
    css = '@font-face { font-family: "Noto Sans CJK KR"; src: url(gone.woff2) }'
    file.write_text(css, encoding="utf-8")
    done = printed(own_guide, "--css", file)
    assert done.returncode and "does not find the font" in done.stderr
    assert "Noto Sans CJK KR" in done.stderr
    assert not own_guide.with_name("a.pdf").exists()


def test_a_sign_that_no_font_has_is_an_error(own_guide):
    """Without a Korean font the whole guide would be printed as empty boxes."""
    text = own_guide.read_text("utf-8")
    unknown = "\U0003fffc"  # nobody has given this number a sign
    drawing = SVG.format(f'<text y="9">9{unknown}</text>')
    own_guide.with_name("side.svg").write_text(drawing, encoding="utf-8")
    for more, fine in (
        ("가°", True),
        (f"가{unknown}", False),
        ("![side](side.svg)", False),
    ):
        own_guide.write_text(f"{text}\n{more}\n", encoding="utf-8")
        done = printed(own_guide)
        assert (done.returncode == 0) == fine, done.stderr
        assert (f"No font here has {unknown}. Install" in done.stderr) == (not fine)


TRIED = """
import json
from playwright.sync_api import Page

real = Page.evaluate


def evaluate(page, script, *more):
    if script != printer.NO_FONT:
        return real(page, script, *more)
    real(page, '''() => {
      window.tried = [];
      window.OffscreenCanvas = class {
        getContext() { return this; }
        clearRect() {}
        fillText(sign) { this.sign = sign; tried.push([this.font, sign]); }
        getImageData() { return {data: [this.sign]}; }
      };
    }''')
    real(page, script)
    print(json.dumps(real(page, "tried")))
    return []


Page.evaluate = evaluate
printer.main()
"""


def test_every_sign_is_tried_in_the_font_of_its_own_place(own_guide):
    """A drawing and code have other fonts, and bold words have another file. One of
    them may miss a sign that the text around it has."""
    drawing = (
        '<title>마</title><text y="9" font-family="Arial" font-weight="700">라</text>'
    )
    own_guide.with_name("side.svg").write_text(SVG.format(drawing), encoding="utf-8")
    text = f"{HEAD}가 **나** `다`\n\n![side](side.svg)\n"
    own_guide.write_text(text, encoding="utf-8")
    done = printed(own_guide, act=TRIED)
    assert done.returncode == 0, done.stderr
    tried = {sign: font for font, sign in json.loads(done.stdout.splitlines()[0])}
    assert "마" not in tried  # nobody sees the title of a drawing
    fonts = {sign: tried[sign].replace('"', "").split(" 32px ") for sign in "가나다라"}
    page = "Noto Sans CJK KR, Noto Sans KR"
    for sign, weight, family in (
        ("가", "400", page),
        ("나", "700", page),
        ("다", "400", "DejaVu Sans Mono"),
        ("라", "700", "Arial"),
    ):
        assert fonts[sign][0] == weight and fonts[sign][1].startswith(family), sign


def test_the_added_style_finds_its_fonts(printer, own_guide):
    """Their addresses begin at the style, and the page is in another folder."""
    file = own_guide.with_name("more.css")
    file.write_text("", encoding="utf-8")
    page = printer.document("", "", file)
    assert f'<base href="{file.as_uri()}">' in page


@pytest.mark.parametrize("fault", [None, "start", "picture", "length", "width"])
def test_only_the_pdf_is_written(printer, own_guide, monkeypatch, fault):
    """With a browser that is only played. If a guide does not get ready, nothing is."""
    opened = []
    absent = ["look.png"] if fault == "picture" else []
    mark = printed_as(printer, own_guide.read_text("utf-8"))
    much = {"length": [7, 0], "width": [0, 7]}.get(fault, [0, 0])
    answers, paper = {"img": absent, "main": [[0, 0], much]}, []
    empty = b"%PDF\nstartxref\n0\n%%EOF\n"

    def goto(address):
        assert paper == ["print"]  # the look on a screen may be another one
        opened.append(Path(url2pathname(address.removeprefix("file:"))))
        html = opened[0].read_text("utf-8")
        assert 'title="look.png"' in html and "· v0.1</span>" in html
        # Somebody changes the guide while the browser prints.
        own_guide.write_text("# Other\n\n· v0.2 ·\n\n## Part\n\na\n", encoding="utf-8")

    page = SimpleNamespace(
        emulate_media=lambda media: paper.append(media),
        goto=goto,
        evaluate=lambda _: [],
        eval_on_selector_all=lambda selector, *_: answers.get(selector),
        locator=lambda _: SimpleNamespace(all=list),
        pdf=lambda **_: empty,
    )

    def launch(**_):
        if fault == "start":
            raise RuntimeError("no browser")
        return SimpleNamespace(new_page=lambda **_: page, close=lambda: None)

    @contextmanager
    def played():
        yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))

    monkeypatch.setattr("playwright.sync_api.sync_playwright", played)
    out = own_guide.parent / "out/guide.pdf"
    monkeypatch.setattr(sys, "argv", ["print_installation.py", "--out", str(out)])
    if fault:
        faults = r"look\.png|7|no browser"
        with pytest.raises((SystemExit, RuntimeError), match=faults):
            printer.main()
        assert not out.parent.exists()
    else:
        printer.main()
        first, line, *rest = out.read_text("utf-8").splitlines(keepends=True)
        assert "".join((first, *rest)).encode() == empty
        whole = hashlib.sha256(empty).hexdigest()
        assert line == f"% Printed from {mark} as {whole}\n"
        assert list(out.parent.iterdir()) == [out]
    assert not any(path.exists() for path in opened)


@pytest.mark.parametrize("name", ["guide.md", "notes.pdf"])
def test_no_file_is_replaced(printer, own_guide, monkeypatch, capsys, name):
    """Neither the text nor an older guide: its last page is a list to fill in."""
    path = own_guide.with_name(name)
    path.write_bytes(own_guide.read_bytes())
    monkeypatch.setattr(sys, "argv", ["print_installation.py", "--out", str(path)])
    with pytest.raises(SystemExit) as stop:
        printer.main()
    assert stop.value.code == 2 and path.read_bytes() == own_guide.read_bytes()
    words = "Delete it first, or give a new name" if name == "notes.pdf" else "in .pdf"
    assert words in capsys.readouterr().err


def test_a_guide_that_cannot_be_printed_is_told(
    printer, own_guide, monkeypatch, capsys
):
    own_guide.with_name("look.png").unlink()
    out = own_guide.with_name("a.pdf")
    monkeypatch.setattr(sys, "argv", ["print_installation.py", "--out", str(out)])
    with pytest.raises(SystemExit) as stop:
        printer.main()
    told = capsys.readouterr().err
    assert stop.value.code == 1 and "look.png" in told and told.count("\n") == 1


def test_the_first_page_has_what_stands_above_the_parts(printer):
    """A warning may stand there, in any kind of line. Nobody would hear of it if it
    were left out."""
    for warning in ("Mind the battery.", "# Mind", "- [a](b.md) · mind", "Mind\n==="):
        text = HEAD.replace("\n\n##", f"\n\n{warning}\n\n##") + "a\n\n## Last\n\nb"
        first, last = printer.pages(text)[1].split("</section>")[:2]
        small = re.search("<aside>(.*)</aside>", first, re.DOTALL)[1]
        assert "<p>· v0.1 ·</p>" in small and "ind" in small and "[" not in small
        assert "aside" not in last
    # This is a heading of the 2nd level as well, so it gets a page.
    _, sheets = printer.pages(HEAD.replace("\n\n##", "\n\nMind it\n---\na\n\n##"))
    assert "<h2><i>01</i>Mind it</h2><p>a</p>" in sheets and "<i>02</i>Part" in sheets


@pytest.mark.parametrize("lost", ["# Title\n\n", "v0.1", "## Part"])
def test_a_guide_without_its_beginning_is_an_error(printer, lost):
    with pytest.raises(ValueError, match=r"does not begin with|no heading"):
        printer.pages(HEAD.replace(lost, ""))


def test_a_picture_may_have_any_name(printer, own_guide):
    """Some signs in it have a meaning in HTML or in an address."""
    own_guide.with_name("look.png").rename(own_guide.with_name("s7&'앞 1'.png"))
    page = body(printer, "![a & \"b\"](<s7&'앞 1'.png>)")
    assert page.startswith('<p><img src="data:image/png;base64,')
    ends = 'alt="a &amp; &quot;b&quot;" title="s7&amp;\'앞 1\'.png" /></p>\n'
    assert page.endswith(ends)


@pytest.mark.parametrize(
    ("text", "seen"),
    [
        ("[a](b.md)와 **c** `d`", "a와 c d"),
        ("[a](b(c)(d))e(f)", "ae(f)"),  # an address may have brackets
        (
            "[주의](팔 전원을 먼저 끄세요)",
            "[주의](팔 전원을 먼저 끄세요)",
        ),  # no address
        ("[a][b]\n\n[b]: c.md", "a"),
        ("[a][b]", "[a][b]"),
        ("`x**2 + y**2` `[a](b)` `<c>` `&d;`", "x**2 + y**2 [a](b) <c> &d;"),
        ("1 < 2 & 3, a_b \\* 4~6, 7~9", "1 < 2 & 3, a_b * 4~6, 7~9"),
        ("a *b* _c_ ~~d~~ &amp;", "a b c d &"),
        ("one\ntwo  \nthree", "one two three"),
        ("### one\ntwo\n- three\n  - four\n\n* five", "one two three four five"),
        ("> a\nb\n> - c\n> > d", "a b c d"),
        ("> ## a\n\nb", "a b"),  # this heading begins no page
        ("| a | b |\n| --- | ---: |\n| 1 | |\n| 2 |", "a b 1 2"),
        ("a | b\n--- | ---\n1 | 2", "a b 1 2"),
        ("```\n**a**\n```\n\n    b", "**a** b"),
        ("a\n---\n#### b ####\n***\nc\n===", "02 a b c"),
        ("- [ ] a\n- [x] b\n\n[ ] c", "a [x] b [ ] c"),
        ("1. a\n\n1. b\n\n\n2. c\n\nd\n\n4. e", "a b c d e"),
    ],
)
def test_the_paper_has_the_words_that_github_shows(printer, text, seen):
    """And no sign of the Markdown around them."""
    page = f"<main>{printer.pages(HEAD + text)[1].partition('</h2>')[2]}"
    assert " ".join(Words(page).words) == seen


def test_a_list_keeps_its_numbers_and_its_boxes(printer):
    page = body(printer, "- [ ] a\n- b\n\nc\n\n4. **[ ] d**\n5. e")
    assert page == (
        "<ul>\n<li><i></i>a</li>\n<li>b</li>\n</ul>\n<p>c</p>\n"
        '<ol start="4">\n<li><strong>[ ] d</strong></li>\n<li>e</li>\n</ol>\n'
    )


@pytest.mark.parametrize("text", ["a<br>b", "a <!-- b -->", "<p>\na\n</p>", "- <b>a"])
def test_html_in_the_text_is_an_error(printer, text):
    """GitHub shows some of it, and hides a comment for example."""
    with pytest.raises(ValueError, match="GitHub may hide this: <"):
        body(printer, text)

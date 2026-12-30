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
    """The words between <main> and </main>, so without the head and foot of a page."""

    def __init__(self, page):
        super().__init__()
        self.inside, self.words = False, []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.inside |= tag in ("main", "svg")
        self.drawing = tag == "svg"

    def handle_endtag(self, tag):
        self.inside &= tag != "main"

    def handle_data(self, data):
        self.words += data.split() if self.inside else []


def test_the_printed_guide_has_every_word_of_the_text(printer):
    """In the same order, and nothing of the Markdown around them."""
    title, sheets = printer.pages(GUIDE)
    drawings = re.compile(r"<figure .*?</figure>", re.DOTALL)
    assert len(drawings.findall(sheets)) == 3
    printed = " ".join(Words(drawings.sub("", sheets)).words)
    text = GUIDE[GUIDE.index("\n## ") :]
    text = re.sub(r"!\[[^]]*\]\([^)]+\)", "", text)  # pictures and drawings
    text = re.sub(r"\[([^] ][^]]*)\]\([^)]+\)", r"\1", text)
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
        printer.block("![side](side.svg)")
    assert "side.svg" in str(told.value)


def test_the_ends_of_the_lines_change_nothing(printer, own_guide):
    """Git may give a drawing other ones on Windows, and the same is printed."""
    text = "# Title\n\n· v0.1 ·\n\n## Part\n\n![side](side.svg)\n"
    side, marks = own_guide.with_name("side.svg"), set()
    for end in ("\n", "\r\n"):
        side.write_bytes(SVG.format(f'<path{end} d="M0 0H9"/>').encode())
        marks.add(printed_as(printer, text))
    assert len(marks) == 1


def printed(guide, *options, act="printer.main()"):
    """Print another guide with the real browser, in a process of its own: only one part
    of a process may use Playwright at a time, and other tests do."""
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
    text = "# Title\n\n· v0.1 ·\n\n## Part\n\n![side](side.svg)\n"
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
    text = "# Title\n\n· v0.1 ·\n\n## Part\n\n"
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
    text = "# Title\n\n· v0.1 ·\n\n## Part\n\n가 **나** `다`\n\n![side](side.svg)\n"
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


@pytest.mark.parametrize("fault", [None, "start", "picture", "length", "width", "disk"])
def test_only_the_pdf_is_written(printer, own_guide, monkeypatch, fault):
    """With a browser that is only played. Another file of that name stays as it is, and
    so does the guide that was printed before, if this one does not get ready."""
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
    folder = own_guide.parent / "out"
    folder.mkdir()
    out, other = folder / "guide.pdf", folder / "guide.html"
    old = printer.signed(empty.replace(b"0", b"9"), "0" * 64)
    out.write_bytes(old)
    other.write_text("mine", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["print_installation.py", "--out", str(out)])

    look = Path.open

    def fill(path, mode="r", *more, **rest):
        stream = look(path, mode, *more, **rest)
        if "x" in mode:
            stream.write(b"%PDF")  # and then there is no more room
            stream.close()
        return stream

    if fault == "disk":
        monkeypatch.setattr(Path, "open", fill)
    if fault:
        faults = r"look\.png|7|no browser|closed file"
        with pytest.raises((SystemExit, RuntimeError, ValueError), match=faults):
            printer.main()
        assert out.read_bytes() == old
    else:
        printer.main()
        first, line, *rest = out.read_text("utf-8").splitlines(keepends=True)
        assert "".join((first, *rest)).encode() == empty
        whole = hashlib.sha256(empty).hexdigest()
        assert line == f"% Printed from {mark} as {whole}\n"
    assert other.read_text("utf-8") == "mine"
    assert sorted(folder.iterdir()) == [other, out]
    assert not any(path.exists() for path in opened)


OLDER = b"%PDF\nstartxref\n9\n%%EOF\n"


@pytest.mark.parametrize("name", ["guide.md", "markers.pdf", "notes.pdf"])
def test_only_an_older_guide_is_replaced(printer, own_guide, monkeypatch, name):
    """Neither the text that it is made from nor any other PDF. Its last page is a list
    to fill in, and a reader of PDFs writes the notes behind what is there."""
    path = own_guide.with_name(name)
    notes = (
        printer.signed(OLDER, "0" * 64) + b"5 0 obj\n(L01 ok)\nstartxref\n30\n%%EOF\n"
    )
    if name != own_guide.name:
        path.write_bytes(notes if name == "notes.pdf" else b"%PDF\nsomething else")
    monkeypatch.setattr(sys, "argv", ["print_installation.py", "--out", str(path)])
    before = path.read_bytes()
    with pytest.raises(SystemExit) as stop:
        printer.main()
    assert stop.value.code == 2 and path.read_bytes() == before


def test_what_somebody_writes_while_the_guide_is_printed_stays(printer, tmp_path):
    """On the older guide, or in its place."""
    out, own = tmp_path / "new/guide.pdf", printer.signed(OLDER, "0" * 64)
    printer.save(own, out)
    assert printer.untouched(out)
    printer.save(own.replace(b"9", b"8"), out)
    out.write_bytes(own + b"notes")
    with pytest.raises(FileExistsError, match="It stays"):
        printer.save(own, out)
    assert out.read_bytes() == own + b"notes"
    assert list(out.parent.iterdir()) == [out]


def test_the_head_of_the_guide_has_nothing_that_is_not_printed(printer, own_guide):
    """A warning there would be missing on paper, and nobody would hear of it."""
    text = own_guide.read_text("utf-8")
    printer.pages(text.replace("\n\n##", "\n\n[a](b.md) · [c](d.md)\n\n##"))
    for warning in ("Mind the battery.", "[a](b.md) · mind the battery"):
        with pytest.raises(ValueError, match=r"not printed.*the battery"):
            printer.pages(text.replace("\n\n##", f"\n\n{warning}\n\n##"))


def test_a_picture_may_have_any_name(printer, own_guide):
    """Some signs in it have a meaning in HTML."""
    look = own_guide.with_name("look.png")
    look.rename(look.with_name('s7&"front".png'))
    page = printer.block('![a & "b"](s7&"front".png)')
    assert page.endswith(
        ' alt="a &amp; &quot;b&quot;" title="s7&amp;&quot;front&quot;.png"></p>'
    )


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ("| a | b |\n| --- | --- |\n| 1 |", "another number of cells"),
        ("| a | b |\n| 1 | 2 |", "No table"),
        ("- a\n1. b", "Unknown list"),
        ("> a\nb", "goes on without its mark"),
        ("a\n- b", "No empty line before: - b"),
        ("a\n| b |", "No empty line before"),
        ("a\n### b", "No empty line before"),
        ("### a\nb\n1. c", "No empty line before"),
        # GitHub would show all of these in another way than the PDF.
        ("> - a", "A note has more than words"),
        ("- a\n  - b", "such a line:   - b"),
        ("#### a", "such a line"),
        ("a\n---", "such a line: ---"),
        ("a\n===", "such a line"),
        ("- - -", "such a line"),
        ("* a", "such a line"),
        ("+ a", "such a line"),
        ("1) a", "such a line"),
        ("```\na\n```", "such a line"),
        ("a *b* c", r"what \* means"),
        ("**a", r"what \* means"),
        ("a _b_ c", "what _ means"),
        ("~~a~~", "what ~ means"),
        ("~a~", "what ~ means"),  # struck out as well, and so are two ranges
        ("a 1~4, b 5~8", "what ~ means"),
        ("a | b\n--- | ---\n1 | 2", "such a line: --- |"),  # a table
        ("a\n:-: | -", "such a line: :-:"),
        ("a\n--", "such a line: --"),  # a heading
        ("a\n-", "such a line: -"),
        ("### a ###", "such a line: ### a ###"),
        (">a", "such a line: >a"),
        ("- > a", "An item has more than words: > a"),
        ("1. - a", "An item has more than words: - a"),
        ("- >a", "An item has more than words: >a"),
        ("a  \nb", "such a line: a  "),  # a new line begins there
        ("[a](b(c(d)))", r"what \[ means"),
        ("a\\* b", r"what \\ means"),
        ("- [x] a", r"what \[ means"),
        ("[a][b]", r"what \[ means"),
        ("a<br>b", "what < means"),
        ("a <!-- b -->", "what < means"),
        ("a&nbsp;b", "what &nbsp; means"),
        ("`a", "what ` means"),
    ],
)
def test_text_that_the_printer_does_not_know_is_an_error(printer, text, fault):
    with pytest.raises(ValueError, match=fault):
        printer.block(text)


def test_the_numbers_go_on_after_an_empty_line(printer):
    """As on GitHub. Three lists would all begin with 1."""
    text = "# T\n\n· v0.1 ·\n\n## P\n\n1. a\n\n1. b\n\n\n2. c\n\nd\n\n4. e\n"
    _, sheets = printer.pages(text)
    lists = (
        "<ol><li>a</li><li>b</li><li>c</li></ol>\n<p>d</p>\n<ol start=4><li>e</li></ol>"
    )
    assert lists in sheets


@pytest.mark.parametrize(
    ("text", "page"),
    [
        ("[a](b.md)와 **c** `d`", "<p>a와 <b>c</b> <code>d</code></p>"),
        ("`x**2 + y**2` **c**", "<p><code>x**2 + y**2</code> <b>c</b></p>"),
        ("`[a](b)` `![c](d)`", "<p><code>[a](b)</code> <code>![c](d)</code></p>"),
        ("**`a`** [`b`](c)", "<p><b><code>a</code></b> <code>b</code></p>"),
        ("1 < 2 & 3", "<p>1 &lt; 2 &amp; 3</p>"),
        ("[a](b(c)(d))e(f)", "<p>ae(f)</p>"),  # an address may have brackets
        ("a_b `<c>` `&d;`", "<p>a_b <code>&lt;c&gt;</code> <code>&amp;d;</code></p>"),
        ("one\ntwo", "<p>one two</p>"),
        ("### one", "<h3>one</h3>"),
        ("### one\ntwo\nthree", "<h3>one</h3><p>two three</p>"),
        ("### one\n- two", "<h3>one</h3><ul><li>two</li></ul>"),
        ("> a\n> b", "<blockquote>a b</blockquote>"),
        ("1. a\n2. b", "<ol><li>a</li><li>b</li></ol>"),
        ("3. a\n4. b", "<ol start=3><li>a</li><li>b</li></ol>"),
        ("- a\n- b", "<ul><li>a</li><li>b</li></ul>"),
        ("- [ ] a", "<ul class=boxes><li><i></i>a</li></ul>"),
        (
            "| a | b |\n| --- | --- |\n| 1 | |\n| 2 | |",
            (
                '<table class=""><thead><tr><th>a</th><th class="write">b</th></tr>'
                '</thead><tr><td>1</td><td class="write"></td></tr>'
                '<tr><td>2</td><td class="write"></td></tr></table>'
            ),
        ),
        *(
            (
                f"| a | b |\n| --- | --- |\n{row}",
                (
                    '<table class="blank"><thead><tr><th>a</th><th>b</th></tr></thead>'
                    "<tr><td></td><td></td></tr></table>"
                ),
            )
            for row in ("| | |", "|||")
        ),
    ],
)
def test_every_kind_of_text_gets_its_own_form(printer, text, page):
    assert printer.block(text) == page

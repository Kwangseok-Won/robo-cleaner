"""The guide for the three phones, the settings and the printed guide say the same."""

import re
from html.parser import HTMLParser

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
    wide = [SETUP[name]["fovy_deg"] for name in PHONES]
    assert wide[0] == wide[1]  # the same lens and pixels in both phones
    assert f"세로 화각은 상부와 정면 {wide[0]}°, 측면 {wide[2]}°로" in GUIDE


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
    drawings = re.compile(r"<figure>.*?</figure>", re.DOTALL)
    assert len(drawings.findall(sheets)) == 3
    printed = " ".join(Words(drawings.sub("", sheets)).words)
    text = GUIDE[GUIDE.index("\n## ") :]
    text = re.sub(r"!\[[^]]*\]\([^)]+\)", "", text)  # pictures and drawings
    text = re.sub(r"\[([^] ][^]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\|[-:| ]+\|$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^(#+|>|- \[ \]|-|\d+\.) ", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*|`|\|", " ", text)
    numbers = [f"0{number}" for number in range(1, 6)]
    heads = [line[3:] for line in GUIDE.splitlines() if line.startswith("## ")]
    for number, head in zip(numbers, heads, strict=True):
        printed = printed.replace(f"{number} {head}", head, 1)
        assert f"<i>{number}</i>{head}</h2>" in sheets
    assert "".join(printed.split()) == "".join(text.split())
    version = re.search(r"· (v\d+\.\d+) ·", GUIDE)[1]
    assert title == f"카메라 센서 설치 가이드 {version}"


def test_the_stored_guide_was_printed_from_this_version(printer):
    """Its title has the version, and the version changes with the text."""
    title, _ = printer.pages(GUIDE)
    stored = (ROOT / "static/sensor_installation.pdf").read_bytes()
    (written,) = re.findall(rb"/Title <([0-9A-F]+)>", stored)
    assert bytes.fromhex(written.decode()).decode("utf-16") == title
    assert len(re.findall(rb"/Type /Page\b", stored)) == GUIDE.count("\n## ")


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ("| a | b |\n| --- | --- |\n| 1 |", "another number of cells"),
        ("| a | b |\n| 1 | 2 |", "No table"),
        ("- a\n1. b", "Unknown list"),
    ],
)
def test_text_that_the_printer_does_not_know_is_an_error(printer, text, fault):
    with pytest.raises(ValueError, match=fault):
        printer.block(text)


@pytest.mark.parametrize(
    ("text", "page"),
    [
        ("[a](b.md)와 **c** `d`", "<p>a와 <b>c</b> <code>d</code></p>"),
        ("1 < 2 & 3", "<p>1 &lt; 2 &amp; 3</p>"),
        ("one\ntwo", "<p>one two</p>"),
        ("> a\n> b", "<blockquote>a b</blockquote>"),
        ("1. a\n2. b", "<ol><li>a</li><li>b</li></ol>"),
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
        (
            "| a |\n| --- |\n| |",
            (
                '<table class="blank"><thead><tr><th>a</th></tr></thead>'
                "<tr><td></td></tr></table>"
            ),
        ),
    ],
)
def test_every_kind_of_text_gets_its_own_form(printer, text, page):
    assert printer.block(text) == page

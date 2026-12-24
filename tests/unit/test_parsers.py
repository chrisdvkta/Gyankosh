import re
import zipfile

import docx
import pypdfium2 as pdfium
import pytest
from docx.oxml.ns import qn

from learnlib import parsers
from learnlib.config import IngestConfig
from learnlib.parsers import parse_file, parse_here, pdf
from learnlib.parsers.base import ParseError, ParseOptions
from learnlib.parsers.legacy import convert_preeti
from learnlib.text import clean
from tests.conftest import CORPUS, FIXTURES

OPTIONS = ParseOptions(preeti_fonts=("preeti",), legacy_fonts=("kantipur",))


def read(path):
    return parse_here(path, path.suffix, OPTIONS)


def all_text(parsed):
    return clean("\n".join(b.text for b in parsed.blocks))


def hand_made_pdf(font: str, *pages: str) -> bytes:
    """The smallest PDF with text in a font of the given name."""
    kids = " ".join(f"{4 + 2 * n} 0 R" for n in range(len(pages)))
    objects = [
        "<</Type/Catalog/Pages 2 0 R>>",
        f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>",
        f"<</Type/Font/Subtype/TrueType/BaseFont/{font}/Encoding/WinAnsiEncoding>>",
    ]
    for n, text in enumerate(pages):
        shown = "".join(
            f"({line.replace(chr(92), chr(92) * 2).replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj T* "
            for line in text.split("\n")
        )
        stream = f"BT /F1 12 Tf 14 TL 50 700 Td {shown}ET"
        objects.append(
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Resources<</Font<</F1 3 0 R>>>>"
            f"/Contents {5 + 2 * n} 0 R>>"
        )
        objects.append(f"<</Length {len(stream)}>>stream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{content}\nendobj\n".encode("latin-1")
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010} 00000 n \n".encode() for o in offsets)
    return out + f"trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{table}\n%%EOF".encode()


@pytest.fixture
def make_pdf(tmp_path):
    def make(font, *pages, name="test.pdf"):
        path = tmp_path / name
        path.write_bytes(hand_made_pdf(font, *pages))
        return path

    return make


def test_nepali_pdf_from_chromium_is_read_word_for_word():
    source = re.sub(r"^#+ ", "", (CORPUS / "ne-science.md").read_text(encoding="utf-8"), flags=re.MULTILINE)
    parsed = read(FIXTURES / "ne-science-chromium.pdf")
    assert all_text(parsed).split() == source.split()
    assert "जलचक्र" in [b.text for b in parsed.blocks if b.heading]
    assert parsed.page_count == 1 and {b.page for b in parsed.blocks} == {1}


def test_nepali_pdf_from_libreoffice():
    text = all_text(read(FIXTURES / "ne-geography-libreoffice.pdf"))
    assert "संसारको सबैभन्दा अग्लो हिमाल सगरमाथा सोलुखुम्बु जिल्लामा पर्छ।" in text
    assert "कोशी, गण्डकी र कर्णाली नेपालका तीन ठूला नदी प्रणाली हुन्।" in text


def test_preeti_is_converted(make_pdf):
    parsed = read(make_pdf("ABCDEF+Preeti", "g]kfn ;/sf/\nljBfno sIff"))
    assert all_text(parsed).split() == ["नेपाल", "सरकार", "विद्यालय", "कक्षा"]
    assert "Preeti" in parsed.warnings[0]


def test_other_old_fonts_are_refused_not_indexed(make_pdf):
    with pytest.raises(ParseError, match="Kantipur"):
        read(make_pdf("Kantipur", "g]kfn ;/sf/"))
    with pytest.raises(ParseError, match="not Unicode"):  # an unknown font name, recognised by its text
        read(
            make_pdf(
                "Font1", "g]kfn ;/sf/ lzIff dGqfno kf7\\oqmd ljsf; s]Gb| ;fgf]l7dL eQmk'/ lj1fg ljBfyL{ k':ts k|sfzg"
            )
        )


def test_convert_preeti():
    assert convert_preeti("k|sfz ;+Zn]if0f\n\nsfo{qmd") == "प्रकाश संश्लेषण\n\nकार्यक्रम"


def test_running_headers_and_page_numbers_are_dropped(make_pdf):
    pages = [f"My Science Book\nText of page {word} is here.\n{n}" for n, word in enumerate("abcdef", start=1)]
    text = all_text(read(make_pdf("Helvetica", *pages)))
    assert "My Science Book" not in text
    assert all(f"page {word} is" in text for word in "abcdef")
    assert not re.search(r"\d", text)


def test_pdf_without_text(tmp_path):
    document = pdfium.PdfDocument.new()
    document.new_page(200, 200)
    document.save(tmp_path / "scan.pdf")
    with pytest.raises(ParseError, match="scan"):
        read(tmp_path / "scan.pdf")


def test_paragraphs_from_lines():
    lines = ["Water in nature", "Water moves between the sea, the sky and the land all the time. This", "is a cycle.",
             "It never stops, and the amount of water stays about the same for ever."]  # fmt: skip
    blocks = pdf._blocks(lines, 3)
    assert [(b.text[:18], b.heading, b.page) for b in blocks] == [
        ("Water in nature", True, 3), ("Water moves betwee", False, 3), ("It never stops, an", False, 3),
    ]  # fmt: skip
    assert pdf._tidy("photosyn\xad\nthesis and well-\nknown") == "photosynthesis and wellknown"


def test_docx_text_in_every_place(tmp_path):
    document = docx.Document()
    document.add_heading("Title here", level=1)
    paragraph = document.add_paragraph("Visible ")
    paragraph._p.append(
        docx.oxml.parse_xml(
            '<w:ins xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1" w:author="a">'
            "<w:r><w:t>inserted</w:t></w:r></w:ins>"
        )
    )
    paragraph._p.append(
        docx.oxml.parse_xml(
            '<w:del xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="2" w:author="a">'
            "<w:r><w:delText>deleted</w:delText></w:r></w:del>"
        )
    )
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "left cell", "right cell"
    table.cell(0, 1).add_table(rows=1, cols=1).cell(0, 0).text = "nested"
    document.save(str(tmp_path / "a.docx"))
    parsed = read(tmp_path / "a.docx")
    texts = [b.text for b in parsed.blocks]
    assert texts == ["Title here", "Visible inserted", "left cell | right cell nested"]
    assert parsed.blocks[0].heading and parsed.title == "Title here" and parsed.page_count is None


def test_docx_in_old_fonts(tmp_path):
    def make(font, text, on_style=False):
        document = docx.Document()
        run = document.add_paragraph().add_run(text)
        if on_style:
            document.styles["Normal"].element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), font)
        else:
            run.font.name = font
        document.add_paragraph("Plain English")
        document.save(str(tmp_path / "f.docx"))
        return tmp_path / "f.docx"

    for on_style in (False, True):
        parsed = read(make("Preeti", "g]kfn", on_style))
        assert parsed.blocks[0].text == "नेपाल"
        assert parsed.warnings
    assert read(make("Preeti", "नेपाल")).blocks[0].text == "नेपाल"  # already Unicode
    with pytest.raises(ParseError, match="Kantipur"):
        read(make("Kantipur", "g]kfn"))


def test_names_and_content_are_both_checked(tmp_path):
    assert parsers.unsupported_reason("Book.PDF") is None
    assert "save it as .docx" in parsers.unsupported_reason("old.doc")
    assert "PDF and DOCX" in parsers.unsupported_reason("a.exe")
    for name, content, message in [
        ("a.pdf", b"", "empty"),
        ("a.pdf", b"hello", "not a PDF"),
        ("a.docx", b"hello", "not a Word"),
        ("a.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100, "password"),
        ("a.pdf", b"%PDF-1.7 broken", "damaged"),
        ("a.docx", b"PK\x03\x04broken", "damaged"),
    ]:
        (tmp_path / name).write_bytes(content)
        with pytest.raises(ParseError, match=message):
            read(tmp_path / name)
    with zipfile.ZipFile(tmp_path / "z.docx", "w") as archive:
        archive.writestr("other.txt", "x")
    with pytest.raises(ParseError, match="not a Word"):
        read(tmp_path / "z.docx")


async def test_the_child_process(tmp_path, make_docx, monkeypatch):
    parsed = await parse_file(make_docx("a.docx", "नेपाल सुन्दर छ।"), ".docx", IngestConfig())
    assert parsed.blocks[0].text == "नेपाल सुन्दर छ।"
    (tmp_path / "bad.pdf").write_bytes(b"%PDF-1.7 broken")
    with pytest.raises(ParseError, match="damaged"):
        await parse_file(tmp_path / "bad.pdf", ".pdf", IngestConfig())
    with pytest.raises(ParseError, match="too long"):
        await parse_file(tmp_path / "bad.pdf", ".pdf", IngestConfig(parse_timeout_seconds=0.001))
    monkeypatch.setattr(parsers.sys, "executable", "/bin/false")  # as if the parser had crashed
    with pytest.raises(ParseError, match="could not be read"):
        await parse_file(tmp_path / "bad.pdf", ".pdf", IngestConfig())

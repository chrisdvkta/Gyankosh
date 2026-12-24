import httpx
import pytest

from learnlib.errors import InvalidInput
from learnlib.sources import arxiv
from learnlib.sources.base import SourceContext

ENTRY = """<entry><id>http://arxiv.org/abs/{id}</id><published>2024-01-31T10:00:00Z</published>
<title>A
  title</title><summary> The abstract. </summary><author><name>A. Rai</name></author><category term="cs.CL"/></entry>"""
FEED = '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{}</feed>'


def feed(*ids):
    return FEED.format("".join(ENTRY.format(id=i) for i in ids)).encode()


def test_feed():
    new, old = arxiv.parse_feed(feed("2401.12345v3", "hep-th/9901001v1"))
    assert (new["id"], new["version"], new["title"], new["published"]) == ("2401.12345", "v3", "A title", "2024-01-31")
    assert new["authors"] == ["A. Rai"] and new["categories"] == ["cs.CL"]
    assert old["id"] == "hep-th/9901001"  # the slash belongs to the number
    assert arxiv.parse_feed(FEED.format("<entry><id>http://arxiv.org/api/errors#x</id></entry>").encode()) == []


def test_query():
    assert arxiv.build_query("solar energy", ["physics.ed-ph"]) == "all:solar AND all:energy AND (cat:physics.ed-ph)"
    assert arxiv.build_query("a) OR (b", []) == "all:a AND all:OR AND all:b"
    for words, categories in [("", []), ("x", ["cs.AI) OR all:y"])]:
        with pytest.raises(InvalidInput):
            arxiv.build_query(words, categories)


async def test_a_paper_without_a_usable_pdf_keeps_its_abstract(tmp_path, monkeypatch):
    def handler(request):
        if "api/query" in request.url.path:
            return httpx.Response(200, content=feed("2401.1v1", "2401.2v1"))
        return httpx.Response(404)

    monkeypatch.setattr(arxiv, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    source = arxiv.ArxivSource(seconds_between_requests=0)
    context = SourceContext(parse=None, temp_dir=tmp_path, max_file_bytes=1000)
    items = [i async for i in source.items(source.read_params({"query": "x", "max_results": "2"}), context)]
    assert [i.external_id for i in items] == ["2401.1", "2401.2"]
    parsed = await items[0].load()
    assert parsed.blocks[0].text == "The abstract."
    assert "Only the abstract" in parsed.warnings[0]
    assert not parsed.incomplete  # there is no PDF: asking again will not help
    assert await items[0].content_hash() != await items[1].content_hash()


@pytest.mark.parametrize("failure", [503, 429, httpx.ConnectError("down")])
async def test_a_passing_failure_is_marked_to_be_tried_again(tmp_path, monkeypatch, failure):
    def handler(request):
        if "api/query" in request.url.path:
            return httpx.Response(200, content=feed("2401.1v1"))
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure)

    monkeypatch.setattr(arxiv, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    source = arxiv.ArxivSource(seconds_between_requests=0)
    context = SourceContext(parse=None, temp_dir=tmp_path, max_file_bytes=1000)
    items = [i async for i in source.items(source.read_params({"query": "x", "max_results": 1}), context)]
    assert (await items[0].load()).incomplete


def test_parameters_are_checked():
    source = arxiv.ArxivSource(max_results=50)
    assert source.read_params({"categories": "a, b"}) == {"query": None, "categories": ["a", "b"], "max_results": 10}
    for bad in ({"max_results": 51}, {"max_results": "x"}, {"max_results": True}, {"other": 1}, {"query": 5},
                {"categories": [1]}):  # fmt: skip
        with pytest.raises(InvalidInput):
            source.read_params(bad)

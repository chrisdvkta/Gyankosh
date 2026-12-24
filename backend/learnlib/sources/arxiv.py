"""Open-access papers from arXiv.org. A paper whose PDF cannot be read is kept with its abstract only.

If the PDF could not be downloaded for a reason that may pass, the next import tries again.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import tempfile
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from lxml import etree

from learnlib.errors import InvalidInput, LibraryError
from learnlib.parsers.base import Block, ParsedFile, ParseError
from learnlib.sources.base import Item, Param, Source, SourceContext

_ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
_PAGE_SIZE = 100
_USER_AGENT = "learning-library/1.0 (open-source study tool)"


class ArxivSource(Source):
    id = "arxiv"
    name = "arXiv"
    description = "Open-access research papers from arXiv.org."
    needs_network = True

    def __init__(
        self,
        api_url: str = "https://export.arxiv.org/api/query",
        pdf_url: str = "https://arxiv.org/pdf/{id}",
        max_results: int = 200,
        seconds_between_requests: float = 3,  # asked for by arXiv's terms of use
    ):
        self.api_url = api_url
        self.pdf_url = pdf_url
        self.delay = seconds_between_requests
        self._next_request = 0.0
        self.params = (
            Param("query", "Search words", help="For example: solar energy"),
            Param("categories", "Categories", "string_list", help="arXiv codes such as physics.ed-ph or math.HO"),
            Param("max_results", "Number of papers", "integer", default=10, minimum=1, maximum=max_results),
        )

    def read_params(self, given: dict[str, Any]) -> dict[str, Any]:
        params = super().read_params(given)
        build_query(params["query"] or "", params["categories"] or [])  # refused now, not later in a job
        return params

    async def items(self, params: dict[str, Any], context: SourceContext) -> AsyncIterator[Item]:
        search = build_query(params["query"] or "", params["categories"] or [])
        wanted, start = params["max_results"], 0
        async with _client() as client:
            while start < wanted:
                size = min(_PAGE_SIZE, wanted - start)
                query = {"search_query": search, "start": start, "max_results": size}
                if not params["query"]:
                    query |= {"sortBy": "submittedDate", "sortOrder": "descending"}
                try:
                    response = await self._get(client, self.api_url, params=query)
                    papers = parse_feed(response.content)
                except (httpx.HTTPError, etree.XMLSyntaxError) as error:
                    if start:
                        return  # keep what was already listed
                    raise SourceUnavailable("arXiv could not be reached. Check the internet connection.") from error
                for paper in papers:
                    yield self._item(paper, context)
                if len(papers) < size:
                    return
                start += size

    def _item(self, paper: dict[str, Any], context: SourceContext) -> Item:
        async def content_hash() -> str:
            # The version number changes when the authors replace the paper, so the PDF need not be fetched to know.
            return hashlib.sha256(f"arxiv:{paper['id']}:{paper['version']}".encode()).hexdigest()

        async def load() -> ParsedFile:
            try:
                parsed = await self._full_text(paper, context)
            except (httpx.HTTPError, ParseError) as error:
                reason = str(error) if isinstance(error, ParseError) else "The PDF could not be downloaded."
                return ParsedFile(
                    blocks=[Block(paper["abstract"])],
                    warnings=[f"Only the abstract was added. {reason}"],
                    incomplete=_may_pass(error),
                )
            return parsed

        return Item(
            external_id=paper["id"],
            label=f"{paper['id']}: {paper['title']}",
            content_hash=content_hash,
            load=load,
            title=paper["title"],
            metadata={k: paper[k] for k in ("authors", "published", "url", "categories") if paper[k]},
        )

    async def _full_text(self, paper: dict[str, Any], context: SourceContext) -> ParsedFile:
        with tempfile.TemporaryDirectory(dir=context.temp_dir) as folder:
            target = Path(folder) / "paper.pdf"
            await self._wait()
            url = self.pdf_url.format(id=paper["id"] + paper["version"])
            async with _client() as client, client.stream("GET", url) as response:
                response.raise_for_status()
                size = 0
                with target.open("wb") as file:
                    async for part in response.aiter_bytes():
                        size += len(part)
                        if size > context.max_file_bytes:
                            raise ParseError("The PDF is too large.")
                        file.write(part)
            return await context.parse(target, ".pdf")

    async def _wait(self) -> None:
        now = time.monotonic()
        self._next_request = max(now, self._next_request) + self.delay
        await asyncio.sleep(max(0.0, self._next_request - self.delay - now))

    async def _get(self, client: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        for attempt in range(3):
            await self._wait()
            response = await client.get(url, **kwargs)
            if response.status_code not in {429, 500, 502, 503} or attempt == 2:
                break
            await asyncio.sleep(self.delay * 2 * (attempt + 1))
        response.raise_for_status()
        return response


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=60, follow_redirects=True, headers={"User-Agent": _USER_AGENT})


def _may_pass(error: Exception) -> bool:
    """Whether a later download can succeed. Anything unclear is tried again: arXiv answers 403 to busy addresses."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code not in {404, 410}
    return isinstance(error, httpx.HTTPError)


class SourceUnavailable(LibraryError):
    status, code = 503, "source_unavailable"


def build_query(words: str, categories: list[str]) -> str:
    """arXiv query syntax: the words must all occur, in any of the categories."""
    for category in categories:
        if not re.fullmatch(r"[a-z-]+(\.[A-Za-z-]+)?", category):
            raise InvalidInput(f"{category} is not an arXiv category.")
    terms = [f"all:{word}" for word in re.findall(r"\w+", words)]
    parts = [" AND ".join(terms)] if terms else []
    if categories:
        parts.append("(" + " OR ".join(f"cat:{c}" for c in categories) + ")")
    if not parts:
        raise InvalidInput("Give search words or at least one category.")
    return " AND ".join(parts)


def parse_feed(data: bytes) -> list[dict[str, Any]]:
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    papers = []
    for entry in root.iterfind("a:entry", _ATOM):

        def text(path: str, entry: Any = entry) -> str:
            return " ".join((entry.findtext(path, "", _ATOM) or "").split())

        # ".../abs/2301.12345v2", or for papers before 2007 ".../abs/hep-th/9901001v1"
        match = re.search(r"/abs/(.+?)(v\d+)?$", text("a:id"))
        if not match or not text("a:title"):
            continue  # arXiv reports a bad query as an entry of its own
        papers.append(
            {
                "id": match[1],
                "version": match[2] or "",
                "title": text("a:title"),
                "abstract": text("a:summary"),
                "authors": [" ".join(a.split()) for a in entry.xpath("a:author/a:name/text()", namespaces=_ATOM)],
                "published": text("a:published")[:10],
                "url": f"https://arxiv.org/abs/{match[1]}",
                "categories": entry.xpath("a:category/@term", namespaces=_ATOM),
            }
        )
    return papers

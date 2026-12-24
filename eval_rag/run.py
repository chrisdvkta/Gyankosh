"""Measure retrieval and answers on the small bilingual corpus in this folder.

    uv run python eval_rag/run.py               # everything
    uv run python eval_rag/run.py --no-answers  # retrieval only: seconds instead of minutes

Uses the configured database and models. The documents go into a temporary collection, which is removed at the
end; nothing else in the database is read or changed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import docx
import yaml
from sqlalchemy import delete

from learnlib import languages
from learnlib.answer.ask import Question, ask
from learnlib.config import get_settings
from learnlib.db.models import Collection
from learnlib.declared import ensure
from learnlib.ingest.pipeline import Progress, ingest
from learnlib.library import Library
from learnlib.retrieval.search import Scope, find_excerpts

HERE = Path(__file__).parent


def write_docx(source: Path, folder: Path) -> None:
    document = docx.Document()
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            document.core_properties.title = line[2:]
            document.add_heading(line[2:], level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=2)
        elif line.strip():
            document.add_paragraph(line)
    document.save(str(folder / f"{source.stem}.docx"))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-answers", action="store_true", help="measure retrieval only")
    parser.add_argument("--only", help="only questions whose text contains this")
    parser.add_argument("--json", type=Path, help="also write all details to this file")
    arguments = parser.parse_args()
    questions = yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))
    cases = [{**q, "kind": kind} for kind, group in questions.items() for q in group]
    if arguments.only:
        cases = [c for c in cases if arguments.only.lower() in c["q"].lower()]

    library = Library(get_settings())
    await library.db.setup()
    collection_id = await ensure(library, f"eval_rag {uuid.uuid4()}")
    try:
        await load_corpus(library, collection_id)
        scope = Scope(collection_id=collection_id)
        if not arguments.no_answers:  # so that loading the model does not count for the first question
            async for _ in library.chat.stream([{"role": "user", "content": "Hi"}], 1, {}):
                pass
        for case in cases:
            await (measure_retrieval if arguments.no_answers else measure_answer)(library, scope, case)
    finally:
        async with library.db.session.begin() as session:
            await session.execute(delete(Collection).where(Collection.id == collection_id))
        await library.close()
    report(library, cases, answers=not arguments.no_answers)
    if arguments.json:
        arguments.json.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")


async def load_corpus(library: Library, collection_id: uuid.UUID) -> None:
    source = library.sources["folder"]
    with tempfile.TemporaryDirectory() as folder:
        for path in sorted((HERE / "corpus").glob("*.md")):
            write_docx(path, Path(folder))
        items = [i async for i in source.items({"path": folder}, library.source_context())]
        progress = Progress()
        started = time.perf_counter()
        await ingest(library, collection_id, "folder", items, progress)
    if progress.errors:
        raise SystemExit(f"could not load the corpus: {progress.errors}")
    print(f"{progress.added} documents added in {time.perf_counter() - started:.1f} s")


async def _names(library: Library) -> dict[str, str]:
    """Titles as stored, back to the corpus file names."""
    return {p.read_text(encoding="utf-8").splitlines()[0][2:]: p.stem for p in (HERE / "corpus").glob("*.md")}


async def measure_retrieval(library: Library, scope: Scope, case: dict[str, Any]) -> None:
    names = await _names(library)
    async with library.db.session() as session:
        hits = await find_excerpts(library, session, case["q"], scope)
    case["found"] = [names[h.title] for h in hits]
    case["best"] = round(max((h.similarity for h in hits), default=0.0), 3)


async def measure_answer(library: Library, scope: Scope, case: dict[str, Any]) -> None:
    names = await _names(library)
    started = time.perf_counter()
    place = library.generation.reserve()
    async for name, data in ask(library, Question(case["q"], scope), place):
        now = time.perf_counter() - started
        if name == "sources":
            case["found"] = [names[s["title"]] for s in data["sources"]]
            case["best"] = max((s["score"] for s in data["sources"]), default=0.0)
        elif name == "token":
            case.setdefault("first_token_s", round(now, 2))
        elif name == "done":
            case |= {"answer": data["answer"], "reason": data["reason"], "total_s": round(now, 2)}
            case["cited"] = [case["found"][n - 1] for n in data["citations"]]
        else:
            raise SystemExit(f"answering failed: {data}")
    place.release()


def share(cases: list[dict[str, Any]], test: Any) -> str:
    good = sum(1 for c in cases if test(c))
    return f"{good}/{len(cases)}" if cases else "-"


def report(library: Library, cases: list[dict[str, Any]], answers: bool) -> None:
    print(f"\nchat {library.chat.model}, embedding {library.embedder.model}")
    known = [c for c in cases if c["kind"] != "unanswerable"]
    unknown = [c for c in cases if c["kind"] == "unanswerable"]
    diverse = [c for c in cases if c["kind"] == "diverse"]

    def row(label: str, group: list[dict[str, Any]], test: Any) -> None:
        by_language = "".join(f"{share([c for c in group if c['lang'] == code], test):>10}" for code in ("en", "ne"))
        print(f"{label:<46}{by_language}")

    def is_cross(case: dict[str, Any]) -> bool:
        return not any(name.startswith(case["lang"]) for name in case["from"])

    print(f"{'question in':<46}{'English':>10}{'Nepali':>10}")
    row("right document among the excerpts", known, lambda c: set(c["found"]) & set(c["from"]))
    row("  when only the other language covers it", [c for c in known if is_cross(c)],
        lambda c: set(c["found"]) & set(c["from"]))  # fmt: skip
    row("right document first", known, lambda c: c["found"][:1] and c["found"][0] in c["from"])
    row("two or more documents, where several cover it", diverse, lambda c: len(set(c["found"]) & set(c["from"])) > 1)
    row("no match reported for unanswerable questions", unknown, lambda c: not c["found"])
    if not answers:
        for case in known:
            if not set(case["found"]) & set(case["from"]):
                print(f"  missed: {case['q']} -> {case['found']}")
        return
    row("unanswerable: abstained, by either check", unknown, lambda c: c["reason"])
    row("answerable: wrongly abstained", known, lambda c: c["reason"])
    row("answer has the expected fact", known, lambda c: not c["reason"] and has_facts(c))
    row("answer cites a right document", known, lambda c: set(c["cited"]) & set(c["from"]))
    row("answer is in the language of the question", [c for c in known if not c["reason"]],
        lambda c: languages.detect(c["answer"], ("en", "ne")) == c["lang"])  # fmt: skip
    for code in ("en", "ne"):
        timed = [c for c in known if c["lang"] == code and "first_token_s" in c]
        if timed:
            print(
                f"{code}: median {statistics.median(c['first_token_s'] for c in timed):.1f} s to the first word, "
                f"{statistics.median(c['total_s'] for c in timed):.1f} s in total"
            )
    for case in cases:
        bad = (case["kind"] == "unanswerable" and not case["reason"]) or (
            case["kind"] != "unanswerable" and (case["reason"] or not has_facts(case))
        )
        if bad:
            print(f"  check: {case['q']}\n     -> {case['reason'] or ''} {' '.join(case['answer'].split())}")


def has_facts(case: dict[str, Any]) -> bool:
    answer = case["answer"].lower()
    return all(any(str(option).lower() in answer for option in options) for options in case["expect"])


if __name__ == "__main__":
    asyncio.run(main())

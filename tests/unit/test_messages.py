"""Every sentence the program shows to people must have a translation in the web interface."""

import ast
import json
import re
from pathlib import Path

import pytest

import learnlib

ROOT = Path(__file__).parents[2]
TRANSLATIONS = ROOT / "frontend/src/locales/server.ne.json"
SHOWN = {"warn", "error", "_problem"}  # calls that report a problem with a document or job
INTERNAL = {
    "providers/__init__.py",
    "sources/__init__.py",
    "languages/__init__.py",
    "config.py",
    "cli.py",
    "declared.py",
}


def sentence(node: ast.expr, constants: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for part in node.values:
            known = isinstance(part, ast.FormattedValue) and sentence(part.value, constants)
            parts.append(known or (part.value if isinstance(part, ast.Constant) else "7"))
        return "".join(parts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        text = sentence(node.func.value, constants)
        return text and re.sub(r"\{\w+\}", "7", text)
    if isinstance(node, ast.Attribute):
        return constants.get(node.attr)
    return None


def shown_sentences() -> set[str]:
    package = Path(learnlib.__file__).parent
    trees = {p.relative_to(package).as_posix(): ast.parse(p.read_text()) for p in package.rglob("*.py")}
    constants, errors = {}, {"LibraryError", "ParseError"}
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                if text := sentence(node.value, {}):
                    constants[node.targets[0].id] = text
    for _ in range(3):  # subclasses of subclasses
        for tree in trees.values():
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and any(
                    isinstance(b, ast.Name) and b.id in errors for b in node.bases
                ):
                    errors.add(node.name)
    found = set()
    for name, tree in trees.items():
        if name in INTERNAL:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and node.args:
                called = getattr(node.func, "id", getattr(node.func, "attr", ""))
                owner = getattr(getattr(node.func, "value", None), "id", "")
                if called in errors or (called in SHOWN and owner != "log"):
                    found.add(sentence(node.args[-1] if called in {"warn", "error"} else node.args[0], constants))
                elif called == "append" and getattr(node.func.value, "id", "") in {"warnings", "problems"}:
                    found.add(sentence(node.args[0], constants))
            elif isinstance(node, ast.Dict):  # {"error": "..."} from the parser process
                found.update(
                    sentence(v, constants)
                    for k, v in zip(node.keys, node.values, strict=True)
                    if isinstance(k, ast.Constant) and k.value == "error"
                )
    return {s for s in found if s and " " in s}


@pytest.mark.skipif(not TRANSLATIONS.is_file(), reason="the web interface is not here")
def test_every_sentence_is_translated():
    known = [re.sub(r"\\\{\w+\\\}", "(.+)", re.escape(k)) for k in json.loads(TRANSLATIONS.read_text(encoding="utf-8"))]
    sentences = shown_sentences()
    assert len(sentences) > 60
    missing = sorted(s for s in sentences if not any(re.fullmatch(k, s) for k in known))
    assert missing == []

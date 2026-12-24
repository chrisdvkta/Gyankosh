"""Languages are data: one YAML file each, chosen by `languages:` in the configuration."""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

_DIR = Path(__file__).parent


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    prompt_name: str
    script: str
    messages: dict[str, str]
    suffixes: tuple[str, ...] = ()
    folds: dict[str, str] = field(default_factory=dict, hash=False)
    stopwords: frozenset[str] = frozenset()
    abbreviations: tuple[str, ...] = ()


def available() -> list[str]:
    return sorted(p.stem for p in _DIR.glob("*.yaml"))


@lru_cache(maxsize=64)
def load(code: str) -> Language:
    if code not in available():
        raise ValueError(f"unknown language {code!r}; available: {', '.join(available())}")
    # BaseLoader keeps every value a string: otherwise the word "No" would become False.
    raw = yaml.load((_DIR / f"{code}.yaml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)  # noqa: S506

    def nfc(text: str) -> str:
        return unicodedata.normalize("NFC", text)

    return Language(
        code=raw["code"],
        name=raw["name"],
        prompt_name=raw["prompt_name"],
        script=raw["script"].upper(),
        messages=raw["messages"],
        suffixes=tuple(sorted((nfc(s) for s in raw.get("suffixes") or []), key=len, reverse=True)),
        folds={nfc(k): nfc(v) for k, v in (raw.get("folds") or {}).items()},
        stopwords=frozenset(nfc(w) for w in (raw.get("stopwords") or "").split()),
        abbreviations=tuple(nfc(a) for a in raw.get("abbreviations") or []),
    )


@lru_cache(maxsize=4096)
def _script_of(char: str) -> str:
    # "DEVANAGARI LETTER KA" -> "DEVANAGARI". Good enough for every script this is used with.
    return unicodedata.name(char, "").split(" ")[0]


def script_of_word(word: str) -> str | None:
    return next((_script_of(c) for c in word if c.isalpha()), None)


def detect(text: str, codes: list[str] | tuple[str, ...], hint: str | None = None) -> str | None:
    """The configured language most of `text` is written in, or None if there are no words of any of them.

    Words are counted, not letters, and everyday words count more: "photosynthesis भनेको के हो?" is Nepali. Languages
    sharing a script are told apart by their everyday words; `hint` wins a draw, then the listed order.
    """
    tokens = [unicodedata.normalize("NFC", t.strip("।॥.,;:!?()[]\"'“”‘’")).lower() for t in text[:20_000].split()]
    scripts = Counter(script_of_word(t) for t in tokens)
    candidates = [lang for lang in map(load, codes) if scripts[lang.script]]
    if not candidates:
        return None

    def score(lang: Language) -> tuple[int, bool]:
        return scripts[lang.script] + 2 * sum(t in lang.stopwords for t in tokens), lang.code == hint

    return max(candidates, key=score).code

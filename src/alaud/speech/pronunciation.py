"""Turn written technical text into text the voice reads correctly, in any language.

All linguistic data (respellings, letter names, symbols, spoken words) comes from the
language pack (`languages/<code>/language.toml`); this module only applies it. English
words are not rewritten here: they are marked and turned into phonemes later (`phonemes`).
"""

from __future__ import annotations

import re
import string
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

WORD_START = r"(?<!\w)"
WORD_END = r"(?!\w)"
# Words, identifiers, file names and versions: letter or digit runs joined by . _ -
TOKEN = r"[^\W_]+(?:[._\-][^\W_]+)*"
SEPARATOR = re.compile(r"([._\-])")
VERSION = re.compile(r"(v)?(\d+(?:\.\d+)+)", re.IGNORECASE)
THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+")
CAMEL_PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
VOWELS = frozenset("aeiouyAEIOUY")
SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
SPACES = re.compile(r"[ \t]+")
# Private-use characters around English words; never present in normal text.
ENGLISH_START = "\ue000"
ENGLISH_END = "\ue001"
ENGLISH_WORD = re.compile(f"{ENGLISH_START}(.*?){ENGLISH_END}")
# Dictionary value meaning "read this word (or phrase) as English" (D-014).
ENGLISH_DIRECTIVE = "@en"
# A word followed by an apostrophe is an elision of the voice's language (Italian all'endpoint).
APOSTROPHES = frozenset("'’")


class PronunciationError(ValueError):
    """Raised when the pronunciation file is missing or malformed."""


class EnglishDetector(Protocol):
    def is_english(self, word: str, identifier: bool) -> bool: ...


class Lexicon:
    """Whole-word replacements.

    Lowercase keys match any case; keys with capitals match only as written.
    Longer keys win, so "pull request" takes precedence over "pull".
    """

    def __init__(self, words: dict[str, str]) -> None:
        self._exact = {_normalize(k): v for k, v in words.items() if k != k.lower()}
        self._folded = {_normalize(k): v for k, v in words.items() if k == k.lower()}
        self._pattern = _compile(list(words)) if words else None
        multiword = [k for k in words if len(k.split()) > 1]
        self.multiword_pattern = _alternatives(multiword) if multiword else None

    def __len__(self) -> int:
        return len(self._exact) + len(self._folded)

    def apply(self, text: str) -> str:
        if self._pattern is None:
            return text
        return self._pattern.sub(lambda m: self.lookup(m.group()) or m.group(), text)

    def lookup(self, words: str) -> str | None:
        found = _normalize(words)
        if found in self._exact:
            return self._exact[found]
        return self._folded.get(found.lower())


@dataclass(frozen=True)
class SpokenWords:
    dot: str
    version: str
    max_spelled_length: int


class SpeechNormalizer:
    """Symbols, then one pass over the text: dictionary, technical tokens, English words.

    A single pass guarantees that a respelling is never processed again (the
    respelling "bag" for "bug" must not be read as the English word "bag").
    """

    def __init__(
        self,
        lexicon: Lexicon,
        letters: dict[str, str],
        symbols: dict[str, str],
        spoken: SpokenWords,
        english: EnglishDetector | None = None,
    ) -> None:
        self.lexicon = lexicon
        self._letters = letters
        self._symbols = sorted(symbols.items(), key=lambda item: len(item[0]), reverse=True)
        self._spoken = spoken
        self._english = english
        multi = lexicon.multiword_pattern
        alternatives = f"(?P<multi>{WORD_START}(?:{multi}){WORD_END})|" if multi else ""
        self._pattern = re.compile(f"{alternatives}(?P<token>{TOKEN})", re.IGNORECASE)

    @classmethod
    def load(cls, path: Path, english: EnglishDetector | None = None) -> SpeechNormalizer:
        try:
            with path.open("rb") as handle:
                data = tomllib.load(handle)
        except (FileNotFoundError, tomllib.TOMLDecodeError) as exc:
            raise PronunciationError(f"cannot read {path}: {exc}") from exc
        words = _string_table(data, "words", path)
        letters = _string_table(data, "letters", path)
        symbols = _string_table(data, "symbols", path, allow_blank=True)
        missing = set(string.ascii_uppercase) - set(letters)
        if missing:
            raise PronunciationError(f"{path}: [letters] misses {sorted(missing)}")
        spoken = data.get("spoken", {})
        try:
            spoken_words = SpokenWords(**spoken)
        except TypeError as exc:
            raise PronunciationError(f"{path}: invalid [spoken]: {exc}") from exc
        if not isinstance(spoken_words.max_spelled_length, int):
            raise PronunciationError(f"{path}: spoken.max_spelled_length must be an integer")
        return cls(Lexicon(words), letters, symbols, spoken_words, english)

    def apply(self, text: str) -> str:
        for symbol, spoken in self._symbols:
            text = text.replace(symbol, spoken)
        text = self._pattern.sub(self._replace, text)
        text = SPACE_BEFORE_PUNCT.sub(r"\1", text)
        return SPACES.sub(" ", text).strip()

    def spell(self, letters: str) -> str:
        return " ".join(self._letters.get(c.upper(), c) for c in letters)

    def _replace(self, match: re.Match[str]) -> str:
        if match.lastgroup == "multi":
            words = match.group()
            return self._resolve(words, self.lexicon.lookup(words) or words)
        end = match.end()
        if end < len(match.string) and match.string[end] in APOSTROPHES:
            known = self.lexicon.lookup(match.group())
            return match.group() if known is None else self._resolve(match.group(), known)
        return self._token(match.group())

    def _resolve(self, words: str, value: str) -> str:
        """A dictionary value: a respelling, or the directive to read `words` as English."""
        if value != ENGLISH_DIRECTIVE:
            return value
        return " ".join(f"{ENGLISH_START}{word}{ENGLISH_END}" for word in words.split())

    def _token(self, token: str) -> str:
        known = self.lexicon.lookup(token)
        if known is not None:
            return self._resolve(token, known)
        if THOUSANDS.fullmatch(token):
            return token
        version = VERSION.fullmatch(token)
        if version:
            spoken = f" {self._spoken.dot} ".join(version.group(2).split("."))
            return f"{self._spoken.version} {spoken}" if version.group(1) else spoken
        if SEPARATOR.search(token):
            return "".join(
                (f" {self._spoken.dot} " if part == "." else " ")
                if SEPARATOR.fullmatch(part)
                else self._word(part, identifier=True)
                for part in SEPARATOR.split(token)
            )
        return self._word(token, identifier=False)

    def _word(self, word: str, identifier: bool) -> str:
        known = self.lexicon.lookup(word)
        if known is not None:
            return self._resolve(word, known)
        if word.isdigit() or not word.isascii():
            return word
        pieces = CAMEL_PART.findall(word)
        if len(pieces) > 1:
            return " ".join(self._word(piece, identifier=True) for piece in pieces)
        letters = sum(c.isalpha() for c in word)
        acronym = word.isupper() and 2 <= letters <= self._spoken.max_spelled_length
        unpronounceable = 2 <= letters <= 4 and not VOWELS.intersection(word)
        if acronym or unpronounceable:
            return self.spell(word)
        if self._english is not None and self._english.is_english(word, identifier):
            return f"{ENGLISH_START}{word}{ENGLISH_END}"
        return word


def render(text: str) -> str:
    """Readable form of normalized text: English words shown as ‹word›."""
    return ENGLISH_WORD.sub(r"‹\1›", text)


def _string_table(
    data: dict[str, Any], name: str, path: Path, allow_blank: bool = False
) -> dict[str, str]:
    table = data.get(name, {})
    if not isinstance(table, dict):
        raise PronunciationError(f"{path}: [{name}] must be a table")
    for key, value in table.items():
        blank = isinstance(value, str) and not value.strip() and not allow_blank
        if not key.strip() or not isinstance(value, str) or blank:
            raise PronunciationError(f"{path}: invalid entry in [{name}]: {key!r} = {value!r}")
    return table


def _normalize(words: str) -> str:
    return " ".join(words.split())


def _alternatives(keys: list[str]) -> str:
    ordered = sorted(keys, key=len, reverse=True)
    return "|".join(r"\s+".join(map(re.escape, key.split())) for key in ordered)


def _compile(keys: list[str]) -> re.Pattern[str]:
    return re.compile(f"{WORD_START}(?:{_alternatives(keys)}){WORD_END}", re.IGNORECASE)

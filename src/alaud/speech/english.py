"""English words for a voice in another language: CMU pronunciations adapted to it.

The adaptation (phoneme table, schwa letters, thresholds) comes from the `[english]` section
of the language pack; the suffixes are shared English rules (`languages/core.toml`).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alaud.speech.language import Language
from alaud.speech.pronunciation import PronunciationError

# The 39 phonemes of the CMU Pronouncing Dictionary (ARPAbet, without stress digits).
ARPABET = frozenset(
    {
        "AA",
        "AE",
        "AH",
        "AO",
        "AW",
        "AY",
        "B",
        "CH",
        "D",
        "DH",
        "EH",
        "ER",
        "EY",
        "F",
        "G",
        "HH",
        "IH",
        "IY",
        "JH",
        "K",
        "L",
        "M",
        "N",
        "NG",
        "OW",
        "OY",
        "P",
        "R",
        "S",
        "SH",
        "T",
        "TH",
        "UH",
        "UW",
        "V",
        "W",
        "Y",
        "Z",
        "ZH",
    }
)
STRESS_MARK = "ˈ"
PRIMARY_STRESS = 1
SCHWA = ("AH", 0)
VOWEL_GROUPS = re.compile(r"[aeiouy]+")
MIN_BASE_LENGTH = 3
MIN_COMPOUND_PART = 3

Pronunciations = Mapping[str, Sequence[Sequence[str]]]
Frequency = Callable[[str, str], float]


@dataclass(frozen=True)
class EnglishRules:
    """How English words are read in one language: pack adaptation + shared core suffixes."""

    phonemes: dict[tuple[str, ...], str]
    schwa: dict[str, str]
    suffixes: dict[str, list[str]]
    min_zipf_en: float
    prose_margin: float

    @classmethod
    def load(cls, language_path: Path, core_path: Path) -> EnglishRules:
        pack = _english_section(language_path)
        core = _english_section(core_path)
        try:
            phonemes = {tuple(k.split()): v for k, v in pack["phonemes"].items()}
            suffixes = {k: v.split() for k, v in core["suffixes"].items()}
            rules = cls(
                phonemes=phonemes,
                schwa=dict(pack["schwa"]),
                suffixes=suffixes,
                min_zipf_en=float(pack["min_zipf_en"]),
                prose_margin=float(pack["prose_margin"]),
            )
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            raise PronunciationError(f"{language_path}: invalid [english] rules: {exc}") from exc
        rules.validate(language_path)
        return rules

    def validate(self, path: Path) -> None:
        missing = ARPABET - {key[0] for key in self.phonemes if len(key) == 1}
        if missing:
            raise PronunciationError(f"{path}: [english.phonemes] misses {sorted(missing)}")
        unknown = {p for key in self.phonemes for p in key} - ARPABET
        unknown |= {p.rstrip("012") for v in self.suffixes.values() for p in v} - ARPABET
        if unknown:
            raise PronunciationError(f"{path}: unknown ARPAbet phonemes {sorted(unknown)}")
        if "default" not in self.schwa:
            raise PronunciationError(f"{path}: [english.schwa] needs a 'default' entry")


def _english_section(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            section: Any = tomllib.load(handle).get("english")
    except (FileNotFoundError, tomllib.TOMLDecodeError) as exc:
        raise PronunciationError(f"cannot read {path}: {exc}") from exc
    if not isinstance(section, dict):
        raise PronunciationError(f"{path}: missing [english] section")
    return section


class EnglishPronouncer:
    """Decides whether a word is English and gives its IPA adapted to the voice's language."""

    def __init__(
        self,
        rules: EnglishRules,
        pronunciations: Pronunciations,
        frequency: Frequency,
        language_code: str,
    ) -> None:
        self._rules = rules
        self._pronunciations = pronunciations
        self._frequency = frequency
        self._language_code = language_code
        self._suffixes = sorted(rules.suffixes.items(), key=lambda item: -len(item[0]))
        self._longest_key = max(len(key) for key in rules.phonemes)

    @classmethod
    def load(cls, language: Language) -> EnglishPronouncer:
        """English rules for `language`; only for packs that adapt English (not English itself)."""
        import cmudict
        from wordfreq import zipf_frequency

        rules = EnglishRules.load(language.path, language.core_path)
        return cls(rules, cmudict.dict(), zipf_frequency, language.code)

    def arpabet(self, word: str) -> list[str] | None:
        """CMU phonemes of `word`; if missing, from base form + suffix or from two words."""
        word = word.lower()
        if word in self._pronunciations:
            return list(self._pronunciations[word][0])
        for suffix, extra in self._suffixes:
            base = word[: -len(suffix)]
            if not word.endswith(suffix) or len(base) < MIN_BASE_LENGTH:
                continue
            candidates = [base, base + "e"]
            if base[-1] == base[-2]:
                candidates.append(base[:-1])
            for candidate in candidates:
                if candidate in self._pronunciations:
                    return [*self._pronunciations[candidate][0], *extra]
        return self._compound(word)

    def _compound(self, word: str) -> list[str] | None:
        """Two CMU words joined (backend = back + end), longest first part first."""
        for split in range(len(word) - MIN_COMPOUND_PART, MIN_COMPOUND_PART - 1, -1):
            head, tail = word[:split], word[split:]
            if head in self._pronunciations and tail in self._pronunciations:
                tail_phones = [_secondary(p) for p in self._pronunciations[tail][0]]
                return [*self._pronunciations[head][0], *tail_phones]
        return None

    def is_english(self, word: str, identifier: bool) -> bool:
        """Identifiers: any CMU word. Prose: clearly more frequent in English than natively."""
        if self.arpabet(word) is None:
            return False
        if identifier:
            return True
        english = self._frequency(word.lower(), "en")
        native = self._frequency(word.lower(), self._language_code)
        return english >= self._rules.min_zipf_en and english - native >= self._rules.prose_margin

    def ipa(self, word: str) -> str | None:
        phones = self.arpabet(word)
        if phones is None:
            return None
        parsed = [_parse(phone) for phone in phones]
        vowels = sum(stress is not None for _, stress in parsed)
        letters = self._schwa_letters(word, vowels)
        out: list[str] = []
        vowel_index = 0
        i = 0
        while i < len(parsed):
            base, stress = parsed[i]
            if stress == PRIMARY_STRESS:
                out.append(STRESS_MARK)
            if (base, stress) == SCHWA:
                out.append(letters[vowel_index] if letters else self._rules.schwa["default"])
                vowel_index += 1
                i += 1
                continue
            size = self._match(parsed, i)
            consumed = parsed[i : i + size]
            out.append(self._rules.phonemes[tuple(b for b, _ in consumed)])
            vowel_index += sum(s is not None for _, s in consumed)
            i += size
        return "".join(out)

    def _match(self, parsed: list[tuple[str, int | None]], start: int) -> int:
        """Length of the longest phoneme sequence at `start` with an entry in the table."""
        for size in range(self._longest_key, 0, -1):
            window = parsed[start : start + size]
            later_stress = any(s == PRIMARY_STRESS for _, s in window[1:])
            key = tuple(b for b, _ in window)
            if len(window) == size and not later_stress and key in self._rules.phonemes:
                return size
        raise PronunciationError(f"no rule for ARPAbet phoneme {parsed[start][0]}")

    def _schwa_letters(self, word: str, vowels: int) -> list[str] | None:
        """One vowel letter per pronounced vowel, taken from the spelling, when the counts line
        up: used for the weak vowels (schwa) that the voice's language spells out."""
        groups = VOWEL_GROUPS.findall(word.lower())
        if len(groups) == vowels + 1 and word.lower().endswith("e"):
            groups = groups[:-1]
        if len(groups) != vowels:
            return None
        default = self._rules.schwa["default"]
        return [self._rules.schwa.get(group[0], default) for group in groups]


def _parse(phone: str) -> tuple[str, int | None]:
    if phone[-1].isdigit():
        return phone[:-1], int(phone[-1])
    return phone, None


def _secondary(phone: str) -> str:
    """Primary stress becomes secondary: a compound keeps one main stress."""
    return phone[:-1] + "2" if phone.endswith("1") else phone

"""The text to speak from an LLM reply, for any adapter.

The LLM is asked (only while the voice is on) to end its reply with one line starting with the
language pack's `[summary] marker`; that line is what gets spoken. Without it, the beginning of
the reply is spoken as plain prose (no markdown, code, tables or URLs), cut at a sentence end.
"""

from __future__ import annotations

import re
from pathlib import Path

from alaud.speech.language import LanguageError, read_pack

SECTION = "summary"
ELLIPSIS = "…"

FENCED_CODE = re.compile(r"^\s*(```|~~~).*?^\s*\1[^\n]*$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"<?https?://\S+>?")
INLINE_CODE = re.compile(r"`+([^`]*)`+")
EMPHASIS = re.compile(r"(\*\*|__|\*|~~)(?=\S)(.+?)(?<=\S)\1")
LINE_PREFIX = re.compile(
    r"^\s*(?:#{1,6}\s+(?:\d+[.)]\s+)?|>\s*|[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)"
)
TABLE_LINE = re.compile(r"^\s*\|")
RULE_LINE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
SPACES = re.compile(r"\s+")
SENTENCE_END = re.compile(r"[.!?…](?=\s)")


def plain_line(line: str) -> str:
    """One line of markdown as plain text: links → their text, no code marks, no emphasis."""
    line = LINK.sub(r"\1", line)
    line = URL.sub("", line)
    line = INLINE_CODE.sub(r"\1", line)
    line = EMPHASIS.sub(r"\2", line)
    return LINE_PREFIX.sub("", line).strip()


def plain_text(markdown: str) -> str:
    """The prose of a markdown reply: code blocks, tables and rules are dropped."""
    lines = []
    for line in FENCED_CODE.sub("", markdown).splitlines():
        if TABLE_LINE.match(line) or RULE_LINE.match(line):
            continue
        text = plain_line(line)
        if text:
            if text[-1].isalnum():
                text += "."
            lines.append(text)
    return SPACES.sub(" ", " ".join(lines)).strip()


def shorten(text: str, max_chars: int) -> str:
    """At most `max_chars`, cut at the end of a sentence if possible, else at a word."""
    if len(text) <= max_chars:
        return text
    head = text[: max_chars + 1]
    ends = [m.end() for m in SENTENCE_END.finditer(head)]
    if ends:
        return head[: ends[-1]].strip()
    cut = head.rfind(" ", 0, max_chars)
    return head[: cut if cut > 0 else max_chars].rstrip(" ,;:") + ELLIPSIS


def voice_summary(message: str, marker: str, max_chars: int) -> str:
    """The text of the last "<marker> ..." line, else the beginning of the reply as prose."""
    for line in reversed(message.splitlines()):
        text = plain_line(line)
        if text.startswith(marker) and (summary := text[len(marker) :].strip()):
            return shorten(summary, max_chars)
    return shorten(plain_text(message), max_chars)


def pack_text(languages_dir: Path, code: str, key: str) -> str:
    """`[summary] <key>` of the language pack, a non-empty string."""
    value = read_pack(languages_dir, code)[SECTION][key]
    if not isinstance(value, str) or not value:
        raise ValueError(f"{code}: [{SECTION}] {key} must be a non-empty string")
    return value


def summary_marker(languages_dir: Path, code: str) -> str:
    return pack_text(languages_dir, code, "marker")


def with_project(languages_dir: Path, code: str, name: str, text: str) -> str:
    """`text` introduced by its project, in the pack's words ("Project alaud. ...")."""
    try:
        intro = pack_text(languages_dir, code, "project").replace("{name}", name)
    except (LanguageError, KeyError, ValueError):  # a pack without the phrase
        intro = f"{name}."
    return f"{intro} {text}"


def summary_instruction(languages_dir: Path, code: str) -> str:
    return pack_text(languages_dir, code, "instruction")

"""Phonemes for the voice: espeak-ng for its language, adapted CMU phonemes for English words.

sherpa-onnx 2.x no longer bundles espeak-ng (D-010, D-014): we call the library shipped
by `espeakng-loader` through ctypes and pass IPA phonemes to the voice.
"""

from __future__ import annotations

import ctypes
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from alaud.speech.pronunciation import ENGLISH_WORD
from alaud.speech.tts import TtsError

# espeak-ng API constants (speak_lib.h).
AUDIO_OUTPUT_SYNCHRONOUS = 2
CHARS_UTF8 = 1
PHONEMES_IPA = 0x02
EE_OK = 0

# espeak_TextToPhonemes drops punctuation; it is put back to keep the intonation.
CLAUSE_PUNCTUATION = re.compile(r"([,.;:!?]+)")

Phonemizer = Callable[[str], str]
EnglishIpa = Callable[[str], str | None]


class _Espeak:
    """The espeak-ng library, initialized once per process.

    espeak-ng keeps one global state: initializing it again in the same process (as a voice
    reload would) corrupts its phoneme tables and crashes ("Invalid instruction ... for
    phoneme"). So the library is loaded and initialized only once, every call holds the same
    lock, and the espeak voice is switched only when it changes.
    """

    _instance: _Espeak | None = None
    _create_lock = threading.Lock()

    def __init__(self) -> None:
        try:
            import espeakng_loader

            library = ctypes.cdll.LoadLibrary(str(espeakng_loader.get_library_path()))
            data_dir = Path(espeakng_loader.get_data_path())
        except (ImportError, OSError) as exc:
            raise TtsError(f"espeak-ng library unavailable: {exc}") from exc
        library.espeak_Initialize.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
        ]
        library.espeak_Initialize.restype = ctypes.c_int
        library.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        library.espeak_SetVoiceByName.restype = ctypes.c_int
        library.espeak_TextToPhonemes.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_int,
            ctypes.c_int,
        ]
        library.espeak_TextToPhonemes.restype = ctypes.c_char_p
        data_path = str(data_dir.parent).encode()
        if library.espeak_Initialize(AUDIO_OUTPUT_SYNCHRONOUS, 0, data_path, 0) < 0:
            raise TtsError(f"espeak-ng initialization failed (data: {data_dir})")
        self.library: Any = library
        self.lock = threading.Lock()
        self._voice = ""

    @classmethod
    def shared(cls) -> _Espeak:
        with cls._create_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def use_voice(self, voice: str) -> None:
        """Select `voice`; the caller holds `lock`."""
        if voice != self._voice:
            if self.library.espeak_SetVoiceByName(voice.encode()) != EE_OK:
                raise TtsError(f"espeak-ng voice not found: {voice}")
            self._voice = voice


class EspeakPhonemizer:
    """Text to IPA with the espeak-ng library (one voice, thread-safe)."""

    def __init__(self, voice: str) -> None:
        self._espeak = _Espeak.shared()
        self._voice = voice
        with self._espeak.lock:
            self._espeak.use_voice(voice)  # fails now if the voice does not exist

    def __call__(self, text: str) -> str:
        buffer = ctypes.create_string_buffer(text.encode("utf-8"))
        pointer = ctypes.c_void_p(ctypes.addressof(buffer))
        clauses: list[str] = []
        with self._espeak.lock:
            self._espeak.use_voice(self._voice)
            while pointer.value:
                result = self._espeak.library.espeak_TextToPhonemes(
                    ctypes.byref(pointer), CHARS_UTF8, PHONEMES_IPA
                )
                if result:
                    clauses.append(result.decode("utf-8").strip())
        return " ".join(clause for clause in clauses if clause)


class SpeechPhonemizer:
    """Normalized text (English words marked) to one IPA string for the voice.

    Native text next to an English word is phonemized with the pack's filler word on that
    side, then the filler is removed: alone, "in" before "speaker" would be read as the end
    of a clause (stressed and lengthened).
    """

    def __init__(
        self, native: Phonemizer, english: EnglishIpa | None = None, filler_word: str = ""
    ) -> None:
        self._native = native
        self._filler = filler_word
        self._english = english

    def __call__(self, text: str) -> str:
        segments = ENGLISH_WORD.split(text)
        parts: list[str] = []
        for index, segment in enumerate(segments):
            is_english = index % 2 == 1
            ipa = self._english(segment) if is_english and self._english else None
            if ipa is None:
                after_english = index > 0
                before_english = index < len(segments) - 1
                ipa = self._with_punctuation(segment, after_english, before_english)
            if not ipa:
                continue
            if parts and CLAUSE_PUNCTUATION.match(ipa):
                parts[-1] += ipa
            else:
                parts.append(ipa)
        return " ".join(parts)

    def _with_punctuation(self, text: str, after_english: bool, before_english: bool) -> str:
        pieces = [p.strip() for p in CLAUSE_PUNCTUATION.split(text) if p.strip()]
        words = [i for i, p in enumerate(pieces) if not CLAUSE_PUNCTUATION.fullmatch(p)]
        out: list[str] = []
        for index, piece in enumerate(pieces):
            if CLAUSE_PUNCTUATION.fullmatch(piece):
                if out:
                    out[-1] += piece
                else:
                    out.append(piece)
                continue
            # Context only where no punctuation separates the piece from the English word.
            joined_before = after_english and index == words[0] == 0
            joined_after = before_english and index == words[-1] == len(pieces) - 1
            out.append(self._in_context(piece, joined_before, joined_after))
        return " ".join(out)

    def _in_context(self, text: str, filler_before: bool, filler_after: bool) -> str:
        if not self._filler or not (filler_before or filler_after):
            return self._native(text)
        before = [self._filler] if filler_before else []
        after = [self._filler] if filler_after else []
        words = self._native(" ".join([*before, text, *after])).split(" ")
        start = 1 if filler_before else 0
        end = len(words) - 1 if filler_after else len(words)
        if end - start != len(text.split()):
            return self._native(text)  # espeak merged or split words: no context
        return " ".join(words[start:end])

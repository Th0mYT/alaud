"""Yes/no questions in the terminal, for commands that change files or download models."""

from __future__ import annotations


def ask(question: str, assume_yes: bool = False) -> bool:
    """True only if the user types `y`; no answer (not a terminal) means no."""
    if assume_yes:
        print(f"{question} [y/N] y")
        return True
    try:
        return input(f"{question} [y/N] ").strip().lower() == "y"
    except EOFError:
        print("\nno answer (run it in a terminal to confirm)")
        return False

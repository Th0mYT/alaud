"""The spoken project name: repository, else folder."""

from __future__ import annotations

from pathlib import Path

import pytest

from alaud.adapters.project import name_of


def repository(root: Path, config: str) -> Path:
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "config").write_text(config, encoding="utf-8")
    return root


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/Th0mYT/alaud.git",
        "https://github.com/Th0mYT/alaud/",
        "git@github.com:Th0mYT/alaud.git",
        "git@host:alaud",
    ],
)
def test_name_of_the_origin_repository(tmp_path: Path, url: str) -> None:
    config = (
        '[core]\n\tbare = false\n[remote "other"]\n\turl = x/no.git\n'
        f'[remote "origin"]\n\tfetch = +refs/heads/*\n\turl = {url}\n'
    )
    root = repository(tmp_path / "local-folder", config)
    (root / "src").mkdir()
    assert name_of(root) == "alaud"
    assert name_of(root / "src") == "alaud"  # a session in a subfolder is the same project


def test_repository_without_origin_uses_its_folder(tmp_path: Path) -> None:
    root = repository(tmp_path / "proj", '[remote "other"]\n\turl = x/no.git\n')
    (root / "docs").mkdir()
    assert name_of(root / "docs") == "proj"


def test_worktree_uses_its_folder(tmp_path: Path) -> None:
    root = tmp_path / "feature"
    root.mkdir()
    (root / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
    assert name_of(root) == "feature"


def test_no_repository_uses_the_directory() -> None:
    assert name_of(Path("/no-such-root/proj")) == "proj"

"""Download the models listed in `models.toml` into the models directory."""

from __future__ import annotations

import argparse
import sys

from alaud.config import load_config, resolve_path
from alaud.models import ModelError, ModelSpec, download, load_manifest
from alaud.progress import TerminalProgress, format_bytes


def print_list(specs: list[ModelSpec], models_dir_exists: dict[str, bool]) -> None:
    for spec in specs:
        installed = "installed" if models_dir_exists[spec.name] else "missing"
        pinned = "pinned" if spec.sha256 else "unpinned"
        size = format_bytes(spec.size_bytes) if spec.size_bytes else "?"
        print(f"{spec.name:28} {spec.purpose:4} {size:>9} {pinned:8} {installed}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list models and exit")
    parser.add_argument("--only", action="append", metavar="NAME", help="download only NAME")
    parser.add_argument("--force", action="store_true", help="download again even if present")
    args = parser.parse_args(argv)

    config = load_config()
    models_dir = resolve_path(config.paths.models_dir)
    try:
        specs = load_manifest(resolve_path(config.paths.models_manifest))
    except ModelError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.list:
        print_list(specs, {spec.name: (models_dir / spec.name).exists() for spec in specs})
        return 0

    if args.only:
        unknown = set(args.only) - {spec.name for spec in specs}
        if unknown:
            print(f"error: unknown models {sorted(unknown)}", file=sys.stderr)
            return 1
        specs = [spec for spec in specs if spec.name in args.only]

    counts = {"downloaded": 0, "skipped": 0, "failed": 0}
    unpinned: list[tuple[str, str]] = []
    for index, spec in enumerate(specs, start=1):
        progress = TerminalProgress(f"[{index}/{len(specs)}] {spec.name}")
        try:
            result = download(spec, models_dir, force=args.force, progress=progress)
        except ModelError as exc:
            progress.fail(str(exc))
            counts["failed"] += 1
            continue
        if result.skipped:
            progress.finish("already present", stats=False)
            counts["skipped"] += 1
        else:
            progress.finish("downloaded")
            counts["downloaded"] += 1
        if not spec.sha256:
            unpinned.append((spec.name, result.sha256))

    print(
        f"\n{counts['downloaded']} downloaded, {counts['skipped']} already present, "
        f"{counts['failed']} failed -> {models_dir}",
        file=sys.stderr,
    )
    if unpinned:
        print("\nsha256 not pinned yet; after checking the models, add to models.toml:")
        for name, digest in unpinned:
            print(f'  {name}: sha256 = "{digest}"')
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())

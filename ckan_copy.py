#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "ckanapi>=4.7",
#     "questionary>=2.0",
#     "rich>=13.7",
# ]
# ///
"""Copy a single dataset's metadata from one CKAN 2.11 instance to another.

See docs/design.md for the full design.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

console = Console()
err_console = Console(stderr=True, style="bold red")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@dataclass
class Config:
    source_url: str
    target_url: str
    target_api_token: str


def load_config(path: Path) -> Config:
    """Read and validate the TOML config file."""
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("rb") as f:
        data = tomllib.load(f)

    try:
        source_url = data["source"]["url"]
        target_url = data["target"]["url"]
        target_token = data["target"]["api_token"]
    except KeyError as e:
        raise ValueError(
            f"Config is missing required key: {e.args[0]!r}. "
            f"See config.example.toml for the expected layout."
        ) from None

    if not target_token or target_token == "REPLACE_WITH_TARGET_API_TOKEN":
        raise ValueError("target.api_token is not set in the config file.")

    return Config(
        source_url=source_url.rstrip("/"),
        target_url=target_url.rstrip("/"),
        target_api_token=target_token,
    )


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy a CKAN 2.11 dataset from a source instance to a target instance."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.toml"),
        help="Path to the TOML config file (default: ./config.toml).",
    )
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as e:
        err_console.print(f"Config error: {e}")
        return 1

    console.print(
        f"[green]Config loaded.[/green] Source: {config.source_url}, "
        f"Target: {config.target_url}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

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

import questionary
from ckanapi import RemoteCKAN
from ckanapi.errors import (
    CKANAPIError,
    NotAuthorized,
    NotFound,
    SearchIndexError,
    ValidationError,
)
from rich.console import Console

console = Console()
err_console = Console(stderr=True, style="bold red")

USER_AGENT = "ckan-copy-script/0.1"


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@dataclass
class Config:
    source_url: str
    target_url: str
    target_api_token: str
    source_verify_tls: bool = True
    target_verify_tls: bool = True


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

    source_verify_tls = data["source"].get("verify_tls", True)
    target_verify_tls = data["target"].get("verify_tls", True)

    return Config(
        source_url=source_url.rstrip("/"),
        target_url=target_url.rstrip("/"),
        target_api_token=target_token,
        source_verify_tls=bool(source_verify_tls),
        target_verify_tls=bool(target_verify_tls),
    )


# ---------------------------------------------------------------------------
# Source operations
# ---------------------------------------------------------------------------


def list_source_datasets(source: RemoteCKAN) -> list[dict]:
    """Return a list of {'name': ..., 'title': ...} dicts for all source datasets.

    Assumes the source has fewer than ~1000 datasets (rows cap).
    """
    result = source.action.package_search(rows=1000)
    return [
        {"name": pkg["name"], "title": pkg.get("title") or pkg["name"]}
        for pkg in result["results"]
    ]


# ---------------------------------------------------------------------------
# Target operations
# ---------------------------------------------------------------------------


def target_dataset_exists(target: RemoteCKAN, name: str) -> bool:
    """Return True if a dataset with the given name already exists on target."""
    try:
        target.action.package_show(id=name)
        return True
    except NotFound:
        return False


def ensure_organization(source: RemoteCKAN, target: RemoteCKAN, name: str) -> None:
    """Create the organization on target if missing, copying metadata from source."""
    try:
        target.action.organization_show(id=name)
        return
    except NotFound:
        pass

    console.print(f"Organization [bold]{name}[/bold] not on target; creating ...")
    src_org = source.action.organization_show(id=name)
    payload = strip_org_or_group(src_org)
    payload.pop("packages", None)
    target.action.organization_create(**payload)
    console.print(f"  [green]created[/green] organization '{name}'")


def ensure_group(source: RemoteCKAN, target: RemoteCKAN, name: str) -> None:
    """Create the group on target if missing, copying metadata from source."""
    try:
        target.action.group_show(id=name)
        return
    except NotFound:
        pass

    console.print(f"Group [bold]{name}[/bold] not on target; creating ...")
    src_group = source.action.group_show(id=name)
    payload = strip_org_or_group(src_group)
    payload.pop("packages", None)
    target.action.group_create(**payload)
    console.print(f"  [green]created[/green] group '{name}'")


# ---------------------------------------------------------------------------
# Field stripping
# ---------------------------------------------------------------------------


PACKAGE_STRIP_FIELDS = frozenset({
    "id",
    "revision_id",
    "creator_user_id",
    "metadata_created",
    "metadata_modified",
    "organization",
    "relationships_as_subject",
    "relationships_as_object",
    "tracking_summary",
    "num_resources",
    "num_tags",
    "isopen",
    "license_url",
    "license_title",
    "state",
})

RESOURCE_STRIP_FIELDS = frozenset({
    "id",
    "package_id",
    "revision_id",
    "created",
    "last_modified",
    "metadata_modified",
    "position",
    "datastore_active",
    "hash",
    "mimetype_inner",
    "cache_url",
    "cache_last_updated",
    "url_type",
})

ORG_GROUP_STRIP_FIELDS = frozenset({
    "id",
    "revision_id",
    "created",
    "users",
    "package_count",
    "num_followers",
    "display_name",
})


def strip_resource(resource: dict) -> dict:
    """Return a copy of `resource` without server-managed fields."""
    return {k: v for k, v in resource.items() if k not in RESOURCE_STRIP_FIELDS}


def normalize_tags(tags: list[dict]) -> list[dict]:
    """Reduce tag dicts to just {'name': ...}, preserving vocabulary_id when set."""
    out = []
    for t in tags:
        entry = {"name": t["name"]}
        if t.get("vocabulary_id"):
            entry["vocabulary_id"] = t["vocabulary_id"]
        out.append(entry)
    return out


def build_package_payload(source_pkg: dict) -> dict:
    """Build a payload suitable for package_create / package_update on the target."""
    payload = {k: v for k, v in source_pkg.items() if k not in PACKAGE_STRIP_FIELDS}
    payload["resources"] = [strip_resource(r) for r in source_pkg.get("resources", [])]
    payload["tags"] = normalize_tags(source_pkg.get("tags", []))
    # `groups` come back from package_show as full dicts; target only needs names.
    payload["groups"] = [{"name": g["name"]} for g in source_pkg.get("groups", [])]
    return payload


def strip_org_or_group(entity: dict) -> dict:
    """Strip server-managed fields from an organization or group dict."""
    return {k: v for k, v in entity.items() if k not in ORG_GROUP_STRIP_FIELDS}


# ---------------------------------------------------------------------------
# TUI
# ---------------------------------------------------------------------------


def pick_dataset(datasets: list[dict]) -> str | None:
    """Show a select prompt and return the chosen dataset's name, or None on abort."""
    if not datasets:
        return None
    choices = [
        questionary.Choice(title=f"{d['title']} ({d['name']})", value=d["name"])
        for d in datasets
    ]
    console.print("[dim]Use arrow keys to navigate, Enter to select, Ctrl-C to exit.[/dim]")
    return questionary.select(
        "Pick a dataset to copy:",
        choices=choices,
    ).ask()


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def disable_tls_verification(client: RemoteCKAN) -> None:
    """Replace `client.session` with one that does not verify TLS certs.

    Used for source/target CKAN instances behind self-signed certificates.
    """
    import requests
    import urllib3

    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    client.session = requests.Session()
    client.session.verify = False


def run_copy(config: Config) -> int:
    """Run one source-to-target copy. Returns exit code (0 on success / clean abort)."""
    with RemoteCKAN(config.source_url, user_agent=USER_AGENT) as source:
        if not config.source_verify_tls:
            disable_tls_verification(source)

        console.print(f"Fetching dataset list from {config.source_url} ...")
        datasets = list_source_datasets(source)

        console.print(f"Found [bold]{len(datasets)}[/bold] datasets.")
        selected_name = pick_dataset(datasets)
        if selected_name is None:
            console.print("[yellow]Aborted.[/yellow]")
            return 0

        console.print(f"Fetching [bold]{selected_name}[/bold] from source ...")
        source_pkg = source.action.package_show(id=selected_name)

        with RemoteCKAN(
            config.target_url, apikey=config.target_api_token, user_agent=USER_AGENT
        ) as target:
            if not config.target_verify_tls:
                disable_tls_verification(target)

            mode = "create"
            if target_dataset_exists(target, selected_name):
                overwrite = questionary.confirm(
                    f"Dataset '{selected_name}' already exists on target. Overwrite?",
                    default=False,
                ).ask()
                if not overwrite:
                    console.print("[yellow]Aborted by user.[/yellow]")
                    return 0
                mode = "update"

            # The package's `owner_org` field is the source CKAN's internal UUID,
            # which is meaningless on the target. Use the slug from the nested
            # `organization` object instead, and rewrite owner_org so that when
            # we send the package later it references the target's org by slug.
            org_obj = source_pkg.get("organization")
            if org_obj:
                org_slug = org_obj["name"]
                ensure_organization(source, target, org_slug)
                source_pkg["owner_org"] = org_slug

            for g in source_pkg.get("groups", []):
                ensure_group(source, target, g["name"])

            payload = build_package_payload(source_pkg)
            if mode == "create":
                created = target.action.package_create(**payload)
            else:
                # `package_update` resolves by name when id is absent in 2.11,
                # but if the target ever rejects that, look the id up explicitly.
                created = target.action.package_update(**payload)

            target_dataset_url = f"{config.target_url}/dataset/{created['name']}"
            console.print(
                f"[green]Done.[/green] Dataset {mode}d on target: {target_dataset_url}"
            )
    return 0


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

    console.print("[green]Config loaded.[/green]")

    try:
        return run_copy(config)
    except NotAuthorized as e:
        err_console.print(f"Not authorized: {e}")
        err_console.print(
            "Check that target.api_token is correct and has the required permissions."
        )
        return 2
    except ValidationError as e:
        err_console.print(f"CKAN validation error: {e.error_dict}")
        return 3
    except NotFound as e:
        err_console.print(f"Resource not found on CKAN: {e}")
        return 4
    except (CKANAPIError, SearchIndexError) as e:
        err_console.print(f"CKAN API error: {e}")
        return 5
    except KeyboardInterrupt:
        err_console.print("Interrupted.")
        return 130
    except Exception as e:
        # Network errors, SSL errors etc.
        err_console.print(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

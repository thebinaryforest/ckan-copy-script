# ckan-copy-script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a single-file Python CLI tool that copies one dataset's metadata
from a public CKAN 2.11 source to an authenticated CKAN 2.11 target, including
auto-creating the dataset's organization and groups on the target.

**Architecture:** A single `ckan_copy.py` script runnable via `uv run` (PEP 723
inline dependencies). It loads a TOML config, connects to source and target via
`ckanapi`, presents a `questionary` picker, and copies the chosen dataset's
metadata after stripping server-managed fields and ensuring referenced orgs and
groups exist on the target.

**Tech Stack:** Python 3.11+, `uv` (PEP 723), `ckanapi`, `questionary`, `rich`,
`tomllib` (stdlib).

**Reference:** See [docs/design.md](design.md) for the full design.

## Project conventions for this plan

- **Commits:** never run `git commit` without the user's explicit approval.
  Each task's commit step is "show the diff and ask the user". Do NOT chain
  ahead.
- **Validation:** v1 has no automated tests (see design - tool is almost
  entirely external-HTTP wrapping). Each task has a manual validation step
  to run before asking to commit. For end-to-end tasks the user must
  provide working source and target CKAN URLs and a valid target token.
- **Branching:** all work goes on a feature branch, never on `main`. Create
  the branch immediately after `git init` (Task 0 below).

## File structure

```
ckan-copy-script/
├── ckan_copy.py          # the entire CLI tool
├── config.example.toml   # template for users to copy
├── .gitignore
├── README.md
└── docs/
    ├── design.md         # exists
    └── plan.md           # this file
```

Single-file script keeps deployment trivial (`uv run ckan_copy.py`). Within
the file, code is grouped by responsibility (config, source ops, target ops,
field stripping, orchestrator, CLI entrypoint), separated by comment banners.

---

## Task 0: Initialize git repo and feature branch

**Files:**
- Create: `.gitignore`

- [ ] **Step 1: Initialize git and verify clean state**

```bash
cd /Users/nnoe/code/ckan-copy-script
git init
git status
```

Expected: empty repo, `docs/design.md` and `docs/plan.md` shown as untracked.

- [ ] **Step 2: Create `.gitignore`**

Create `/Users/nnoe/code/ckan-copy-script/.gitignore`:

```gitignore
# Local config with secrets
config.toml

# Python
__pycache__/
*.pyc
.venv/
.python-version

# uv
uv.lock

# Editor / OS
.DS_Store
.idea/
.vscode/
```

- [ ] **Step 3: Create the feature branch**

```bash
git checkout -b feat/initial-implementation
```

Expected: switched to new branch `feat/initial-implementation`.

- [ ] **Step 4: Stage everything and show diff to user**

```bash
git add .gitignore docs/
git status
git diff --cached
```

Ask user: "Ready to make the initial commit on `feat/initial-implementation`?"

- [ ] **Step 5: Commit (only after user approves)**

```bash
git commit -m "chore: initial repo setup with design and plan"
```

---

## Task 1: Script scaffolding, config loading, CLI entrypoint

**Files:**
- Create: `ckan_copy.py`
- Create: `config.example.toml`

- [ ] **Step 1: Create `config.example.toml`**

```toml
# Copy this file to config.toml and fill in real values.
# config.toml is gitignored - never commit secrets.

[source]
url = "https://source.example.org"

[target]
url = "https://staging.example.org"
api_token = "REPLACE_WITH_TARGET_API_TOKEN"
```

- [ ] **Step 2: Create `ckan_copy.py` with PEP 723 header and config loader**

```python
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
```

- [ ] **Step 3: Make the script executable**

```bash
chmod +x ckan_copy.py
```

- [ ] **Step 4: Validate `--help`**

```bash
uv run ckan_copy.py --help
```

Expected: argparse help message listing the `--config` option. (`uv` will
solve and cache the dependencies the first time; this can take a few seconds.)

- [ ] **Step 5: Validate config loading**

```bash
cp config.example.toml config.toml
# Edit config.toml: replace the api_token placeholder with any non-empty string for now
uv run ckan_copy.py
```

Expected: green "Config loaded." line with both URLs printed.

Also test the error paths:

```bash
uv run ckan_copy.py --config does_not_exist.toml
```

Expected: red "Config error: Config file not found: ..." and exit code 1.

- [ ] **Step 6: Show diff and ask to commit**

```bash
git status
git diff
```

Ask user: "Ready to commit `feat: scaffold script with config loader and CLI`?"
After approval: `git add ckan_copy.py config.example.toml && git commit -m "feat: scaffold script with config loader and CLI"`

---

## Task 2: List datasets from the source

**Files:**
- Modify: `ckan_copy.py` (add source connection + dataset listing)

- [ ] **Step 1: Add `ckanapi` import and source-listing function**

Add near the other imports:

```python
from ckanapi import RemoteCKAN
```

Add a new section after the Config block:

```python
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
```

- [ ] **Step 2: Wire it into `main()`**

Replace the body of `main()` after `load_config(...)` so it reads:

```python
    console.print(f"[green]Config loaded.[/green]")

    with RemoteCKAN(config.source_url, user_agent="ckan-copy-script/0.1") as source:
        console.print(f"Fetching dataset list from {config.source_url} ...")
        datasets = list_source_datasets(source)

    console.print(f"Found [bold]{len(datasets)}[/bold] datasets:")
    for d in datasets:
        console.print(f"  - {d['title']} ({d['name']})")
    return 0
```

- [ ] **Step 3: Validate against a real public CKAN**

User must supply a public CKAN URL in `config.toml` (e.g.
`https://demo.ckan.org` or any production CKAN). Run:

```bash
uv run ckan_copy.py
```

Expected: a list of dataset titles + names from the source instance. If the
source is unreachable, the script will raise a network exception (we'll add
clean handling in Task 9).

- [ ] **Step 4: Show diff and ask to commit**

Ask user: "Ready to commit `feat: list datasets from the source CKAN`?"
After approval: commit with that message.

---

## Task 3: Interactive TUI picker

**Files:**
- Modify: `ckan_copy.py` (add picker)

- [ ] **Step 1: Add the picker function**

Add `import questionary` near the other imports.

Add a new section after Source operations:

```python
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
    return questionary.select(
        "Pick a dataset to copy:",
        choices=choices,
    ).ask()
```

- [ ] **Step 2: Wire the picker into `main()`**

Replace the dataset-printing loop with:

```python
    selected_name = pick_dataset(datasets)
    if selected_name is None:
        console.print("[yellow]Aborted.[/yellow]")
        return 0

    console.print(f"You picked: [bold]{selected_name}[/bold]")
    return 0
```

- [ ] **Step 3: Validate**

```bash
uv run ckan_copy.py
```

Expected: arrow-key picker. Pick one - should print the chosen dataset name.
Cancel with Ctrl-C / Esc - should print "Aborted." and exit 0.

- [ ] **Step 4: Show diff and ask to commit**

Ask: "Ready to commit `feat: add interactive dataset picker`?"

---

## Task 4: Field stripping helpers (pure functions)

**Files:**
- Modify: `ckan_copy.py` (add stripping helpers)

These are pure data transforms. We add them now so they're available for the
later orchestration tasks.

- [ ] **Step 1: Add the helpers**

Add a new section after the TUI block:

```python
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
```

- [ ] **Step 2: Smoke-test the helpers manually**

Drop a quick interactive check in a Python REPL or `python -c`:

```bash
uv run python - <<'PY'
import importlib.util
spec = importlib.util.spec_from_file_location("ckan_copy", "ckan_copy.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

sample = {
    "id": "abc", "name": "ds-1", "title": "DS 1", "owner_org": "myorg",
    "metadata_created": "2024-01-01", "tags": [{"name": "foo", "vocabulary_id": None}],
    "groups": [{"name": "g1", "id": "xyz"}],
    "resources": [{"id": "r1", "package_id": "abc", "url": "http://x/y", "url_type": "upload"}],
    "license_id": "cc-by", "license_url": "http://...",
}
out = m.build_package_payload(sample)
assert "id" not in out, out
assert out["tags"] == [{"name": "foo"}]
assert out["resources"][0] == {"url": "http://x/y"}
assert out["groups"] == [{"name": "g1"}]
print("OK")
PY
```

Expected: prints `OK`.

- [ ] **Step 3: Show diff and ask to commit**

Ask: "Ready to commit `feat: add field stripping helpers`?"

---

## Task 5: Connect to target and detect conflicts

**Files:**
- Modify: `ckan_copy.py` (add target connection + conflict prompt)

- [ ] **Step 1: Add target operations section with conflict check**

Add a new section after Source operations:

```python
# ---------------------------------------------------------------------------
# Target operations
# ---------------------------------------------------------------------------


from ckanapi.errors import NotFound  # placed here to keep ckanapi import grouped


def target_dataset_exists(target: RemoteCKAN, name: str) -> bool:
    try:
        target.action.package_show(id=name)
        return True
    except NotFound:
        return False
```

(Move the `from ckanapi.errors import NotFound` to the top imports block - the
inline placement above is just to keep the diff readable; the engineer should
hoist it.)

- [ ] **Step 2: Update `main()` to fetch source dataset, connect to target, prompt on conflict**

Replace the trailing portion of `main()` (after the picker) with:

```python
    user_agent = "ckan-copy-script/0.1"

    with RemoteCKAN(config.source_url, user_agent=user_agent) as source:
        datasets = list_source_datasets(source)
        selected_name = pick_dataset(datasets)
        if selected_name is None:
            console.print("[yellow]Aborted.[/yellow]")
            return 0

        console.print(f"Fetching [bold]{selected_name}[/bold] from source ...")
        source_pkg = source.action.package_show(id=selected_name)

        with RemoteCKAN(
            config.target_url, apikey=config.target_api_token, user_agent=user_agent
        ) as target:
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

            console.print(f"Mode: [bold]{mode}[/bold] (placeholder; actual copy in next tasks)")
    return 0
```

Note: the source-listing now happens inside the `with RemoteCKAN(source)` block
because subsequent `package_show` calls also use the same source connection.

- [ ] **Step 3: Validate**

Pick a dataset name that does not exist on target -> should print "Mode: create".
Pick (or rename in source) a dataset that does exist on target -> should prompt
to overwrite. Try both Yes (-> "Mode: update") and No (-> "Aborted by user.").

Note: this requires a real target with a valid token. The user should set
`target.api_token` in `config.toml` before running.

- [ ] **Step 4: Show diff and ask to commit**

Ask: "Ready to commit `feat: detect target conflicts and prompt to overwrite`?"

---

## Task 6: Ensure organization exists on target

**Files:**
- Modify: `ckan_copy.py` (add `ensure_organization`)

- [ ] **Step 1: Add the helper**

In the Target operations section, add:

```python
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
    # organization_show returns nested users/packages we don't want either
    payload.pop("packages", None)
    target.action.organization_create(**payload)
    console.print(f"  [green]created[/green] organization '{name}'")
```

- [ ] **Step 2: Wire it into `main()`**

After determining `mode`, before the placeholder log line:

```python
            owner_org = source_pkg.get("owner_org")
            if owner_org:
                ensure_organization(source, target, owner_org)
```

- [ ] **Step 3: Validate**

Pick a dataset whose `owner_org` does NOT exist on target. Run.

Expected: "Organization X not on target; creating ..." then "created
organization X". Verify on the target's web UI that the org now exists with
title and description copied across.

Then re-run for the same dataset - this time the target lookup succeeds, no
"creating" message printed.

- [ ] **Step 4: Show diff and ask to commit**

Ask: "Ready to commit `feat: auto-create organization on target if missing`?"

---

## Task 7: Ensure groups exist on target

**Files:**
- Modify: `ckan_copy.py` (add `ensure_group`)

- [ ] **Step 1: Add the helper**

```python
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
```

- [ ] **Step 2: Wire it into `main()`**

After the `ensure_organization(...)` block:

```python
            for g in source_pkg.get("groups", []):
                ensure_group(source, target, g["name"])
```

- [ ] **Step 3: Validate**

Pick a dataset that belongs to one or more groups not present on target.

Expected: "Group X not on target; creating ..." for each missing group, then
"created group X". Verify on target UI.

Re-run - groups now exist, no creation messages.

- [ ] **Step 4: Show diff and ask to commit**

Ask: "Ready to commit `feat: auto-create groups on target if missing`?"

---

## Task 8: Perform the actual create / update

**Files:**
- Modify: `ckan_copy.py` (call `package_create` / `package_update`)

- [ ] **Step 1: Replace the placeholder log with real action**

Replace:

```python
            console.print(f"Mode: [bold]{mode}[/bold] (placeholder; actual copy in next tasks)")
```

with:

```python
            payload = build_package_payload(source_pkg)
            if mode == "create":
                created = target.action.package_create(**payload)
            else:
                created = target.action.package_update(**payload)

            target_url = f"{config.target_url}/dataset/{created['name']}"
            console.print(
                f"[green]Done.[/green] Dataset {mode}d on target: {target_url}"
            )
```

Note: `mode == "update"` requires the payload to include the existing target
dataset's `id`. `package_update` resolves by `name` when `id` is absent (CKAN
behavior in 2.11), so the stripped payload (which has no `id`) is correct
here. If a 2.11 server requires the id, a quick fix is to look it up via
`target.action.package_show(id=selected_name)["id"]` before update; verify
during validation.

- [ ] **Step 2: Validate end-to-end (create path)**

Pick a dataset that does NOT exist on target.

Expected: ensure-org (if needed), ensure-groups (if needed), then "Done.
Dataset created on target: <URL>". Open the URL on target and verify:

- Title, notes, license, author/maintainer fields copied
- Custom scheming fields copied
- Tags copied
- Resources visible, with URLs pointing back to the SOURCE server (resources
  should have a "Go to resource" link, not a "Download" - because we stripped
  `url_type`)

- [ ] **Step 3: Validate end-to-end (update path)**

Re-run the same dataset; answer "yes" to overwrite.

Expected: "Dataset updated on target". Reload target page; metadata still
correct. Check that re-running with no source changes is idempotent.

- [ ] **Step 4: If `package_update` complains about missing id, apply the fix mentioned in Step 1.**

If validation passed first try, skip this. Otherwise patch `main()`:

```python
            if mode == "update":
                existing = target.action.package_show(id=selected_name)
                payload["id"] = existing["id"]
                created = target.action.package_update(**payload)
            else:
                created = target.action.package_create(**payload)
```

Re-validate.

- [ ] **Step 5: Show diff and ask to commit**

Ask: "Ready to commit `feat: perform package_create or package_update on target`?"

---

## Task 9: Error handling polish

**Files:**
- Modify: `ckan_copy.py` (wrap the orchestrator in try/except)

- [ ] **Step 1: Import the exception classes**

Update the `from ckanapi.errors import NotFound` line to:

```python
from ckanapi.errors import (
    CKANAPIError,
    NotAuthorized,
    NotFound,
    SearchIndexError,
    ValidationError,
)
```

- [ ] **Step 2: Wrap the work in `main()`**

Wrap the `with RemoteCKAN(source) as source:` block (and everything inside)
in a try/except:

```python
    try:
        with RemoteCKAN(config.source_url, user_agent=user_agent) as source:
            # ... all the existing flow ...
            pass
    except NotAuthorized as e:
        err_console.print(f"Not authorized: {e}")
        err_console.print("Check that target.api_token is correct and has the right permissions.")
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
    except Exception as e:  # network errors etc.
        err_console.print(f"Unexpected error: {e}")
        return 1
    return 0
```

(The `pass` is just illustrative; the real body is the existing code that was
already inside `with RemoteCKAN(...) as source:` - move it under the `try`.)

- [ ] **Step 3: Validate the error paths**

Run with each broken-on-purpose configuration:

- Wrong target token (`config.toml` -> garbage token): expect "Not authorized".
- Source URL unreachable (e.g. `https://invalid.invalid`): expect
  "Unexpected error: ...".
- Pick a dataset whose org you cannot create (try a non-sysadmin token whose
  user is not an admin of the org): expect either "Not authorized" or a CKAN
  validation error - whichever, the message should be clean (no traceback).
- A dataset with vocabulary tags whose vocab is not on target: expect "CKAN
  validation error: ..." mentioning tags.

- [ ] **Step 4: Show diff and ask to commit**

Ask: "Ready to commit `feat: clean error handling for ckanapi exceptions`?"

---

## Task 10: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write the README**

Create `/Users/nnoe/code/ckan-copy-script/README.md`:

````markdown
# ckan-copy-script

A small CLI tool that copies a single dataset's metadata from one CKAN 2.11
instance to another. Intended for populating a staging server so that it
"looks like" a production server.

## What it does

- Reads source and target URLs (and a target API token) from a TOML config.
- Fetches the dataset list from the source instance (publicly readable).
- Lets you pick one dataset interactively.
- Auto-creates the dataset's organization and groups on the target if missing.
- Copies the dataset's metadata (including custom `ckanext-scheming` fields)
  to the target via `package_create` or `package_update`.

Resource files are NOT transferred. Resource URLs continue to point at the
source server.

## Requirements

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) (the script declares its dependencies inline)
- A target user with permission to create datasets, organizations, and groups
- Both instances running CKAN 2.11 with the same `ckanext-scheming`
  configuration

## Usage

1. Copy `config.example.toml` to `config.toml` and fill in real values:

```toml
[source]
url = "https://source.example.org"

[target]
url = "https://staging.example.org"
api_token = "eyJ0eXAi..."
```

`config.toml` is gitignored - keep it out of version control.

2. Run:

```bash
uv run ckan_copy.py
```

You'll see an interactive picker. Choose a dataset; if it already exists on
the target you'll be asked whether to overwrite it.

Use `--config PATH` to point at an alternative config file.

## Known limitations (v1)

- Resource files stay on the source server (we copy URLs, not bytes).
- Tag vocabularies are not auto-created. If the source dataset uses
  vocabulary tags whose vocabulary isn't on the target, the copy fails with
  a validation error - pre-create the vocabulary manually on the target.
- Resource views, activity history, followers, dataset relationships, and
  ratings are not copied.
- Private datasets are not supported (the source must be publicly readable).
- One dataset per run.

## Design

See [docs/design.md](docs/design.md) for the full design and
[docs/plan.md](docs/plan.md) for the implementation plan.
````

- [ ] **Step 2: Validate**

```bash
cat README.md
```

Eyeball it - all sections render as expected, no broken links.

- [ ] **Step 3: Show diff and ask to commit**

Ask: "Ready to commit `docs: add README`?"

---

## Task 11: Final smoke test and wrap-up

- [ ] **Step 1: Full smoke test**

With a fresh `config.toml` pointing at real source and target:

1. Pick a dataset whose org and groups don't exist on target -> verify
   org and groups are created and dataset is created.
2. Re-run for the same dataset -> verify overwrite prompt -> say no -> aborts
   cleanly.
3. Re-run for the same dataset -> say yes -> verify dataset is updated, no
   org/group recreation messages.
4. Pick a dataset with custom scheming fields -> verify those fields land
   on target.
5. Pick a dataset with resources -> verify resource URLs on target point
   back at source.

- [ ] **Step 2: Confirm branch readiness**

```bash
git log --oneline
git status
```

Expected: a clean working tree, all task commits present, all on
`feat/initial-implementation`.

- [ ] **Step 3: Hand back to user**

Tell the user: "All tasks complete. Branch `feat/initial-implementation` has
N commits ahead of `main`. Ready for whatever comes next - merge, PR, or
leave it for further work."

---

## Self-review notes (for the plan author)

Spec coverage check:
- Config loading + TOML format -> Task 1
- `uv run` PEP 723 single-file -> Task 1
- Source listing + dataset picker -> Tasks 2 + 3
- Conflict detection + overwrite prompt -> Task 5
- Auto-create organization -> Task 6
- Auto-create groups -> Task 7
- Field stripping (package + resources + tags) -> Task 4 + 8
- `package_create` / `package_update` -> Task 8
- Error handling -> Task 9
- README documenting limitations (resource files, vocabularies, etc.) -> Task 10

Type / signature consistency:
- `RemoteCKAN` used the same way throughout (context manager, with
  `apikey=` only for target).
- `strip_org_or_group` used by both `ensure_organization` and `ensure_group`.
- `build_package_payload` used by Task 8 only, but defined in Task 4.

No placeholders found. Each step has either complete code or a specific
manual command. Validation steps describe exactly what the user should see.

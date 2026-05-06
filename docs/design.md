# ckan-copy-script - Design

Date: 2026-05-06

## Purpose

A small Python CLI tool that copies a single dataset at a time from a public
source CKAN 2.11 instance to an authenticated target CKAN 2.11 instance. The
primary use case is populating a staging server so that it "looks like" a
production server. The tool does not need to be perfect or complete - it just
needs to copy enough metadata to make the staging server useful for testing.

Both source and target are assumed to use `ckanext-scheming` with the same
schema, so custom/extra metadata fields can round-trip transparently.

## Scope

**In scope:**

- Copy a single dataset's metadata from source to target.
- Copy resource metadata; resource URLs continue to point at the source server
  (no file transfer).
- Auto-create the dataset's organization and groups on the target if missing.
- Interactive TUI to pick the dataset to copy.
- Handle name conflicts (dataset with the same name already exists on target).

**Out of scope (documented limitations):**

- Resource files are not transferred; URLs point back to the source.
- Tag vocabularies are not auto-created. Vocabulary tags will fail with a
  clear validation error from CKAN; the user is expected to pre-create the
  vocabulary on target if needed.
- Resource views, activity history, followers, dataset relationships, ratings.
- Private datasets (source is assumed publicly readable, no source auth).
- Bulk copy of multiple datasets in one run.

## Project layout

```
ckan-copy-script/
├── ckan_copy.py          # the script itself (PEP 723 inline deps, run with uv)
├── config.example.toml   # commented config template
├── .gitignore            # ignores config.toml and other local secrets
├── README.md             # quick usage instructions
└── docs/
    └── design.md         # this document
```

Single-file script keeps the project lightweight and copy-pasteable.

## Runtime

- Python 3.11+ (for stdlib `tomllib`).
- Run with `uv run ckan_copy.py`. Inline PEP 723 dependency declarations
  handle environment setup automatically.

### Dependencies

Declared inline in `ckan_copy.py`:

- `ckanapi` - canonical CKAN action API client.
- `questionary` - interactive arrow-key picker and confirm prompt.
- `rich` - pretty console output and error formatting.
- `tomllib` - stdlib, used to parse the config file.

## CLI

```
uv run ckan_copy.py [--config PATH]
```

- `--config PATH`: optional, defaults to `./config.toml`.
- No other flags in v1.

## Configuration file

Format: TOML. Default path: `./config.toml`.

```toml
[source]
url = "https://source.example.org"

[target]
url = "https://staging.example.org"
api_token = "eyJ0eXAi..."   # CKAN API token; do NOT commit this file
```

The repo's `.gitignore` excludes `config.toml`. A committed
`config.example.toml` documents the structure.

The API token is stored directly in the config file for simplicity. The
README will warn the user to keep this file out of version control. Token
must belong to a target user with permission to create organizations,
groups, and datasets.

## End-to-end flow

1. Parse `--config` flag, load and validate the TOML config (both URLs
   present, target token present).
2. Connect to source via `ckanapi.RemoteCKAN` (anonymous).
3. Fetch dataset list:
   - `package_search(rows=1000)` and pluck `name` and `title` from each
     result. Sufficient given the assumption of <50 datasets.
4. Show a `questionary.select` prompt with `Title (name)` lines. User picks
   one.
5. Fetch full source dataset with `package_show(id=name)`.
6. Connect to target via `ckanapi.RemoteCKAN(apikey=...)`.
7. Check for name conflict on target via `package_show`:
   - If found: `questionary.confirm` "Dataset `<name>` already exists on
     target. Overwrite?" - on No, exit cleanly; on Yes, mark for update.
   - If not found: mark for create.
8. Ensure organization exists on target:
   - `organization_show(id=owner_org_name)` on target.
   - If 404, fetch the org from source via `organization_show`, strip
     server-managed fields, and `organization_create` on target.
9. Ensure each group exists on target (same pattern with
   `group_show` / `group_create`).
10. Build the package payload by stripping target-managed/derived fields
    from the source dataset dict (see "Field stripping rules" below).
11. Call `package_create` (new) or `package_update` (overwrite) on target.
12. Print a green success line via `rich`, including the new dataset URL on
    the target.

## Field stripping rules

### Package level - strip before sending

These fields are server-managed, derived, or otherwise inappropriate to copy
verbatim:

- `id`, `revision_id`
- `creator_user_id`
- `metadata_created`, `metadata_modified`
- `organization` (object form; we keep `owner_org` which holds the name)
- `relationships_as_subject`, `relationships_as_object`
- `tracking_summary`
- `num_resources`, `num_tags`
- `isopen`, `license_url`, `license_title` (derived from `license_id`)
- `state`

### Per-resource - strip before sending

- `id`, `package_id`, `revision_id`
- `created`, `last_modified`, `metadata_modified`
- `position`
- `datastore_active`
- `hash`
- `mimetype_inner`
- `cache_url`, `cache_last_updated`
- `url_type` (so the target treats the URL as a link rather than expecting
  a local upload)

### Tags

Rewritten to a list of `{"name": tag["name"]}` dicts. Vocabulary tags
(those with `vocabulary_id` set) are kept as-is; if the vocabulary doesn't
exist on the target, CKAN will reject the request with a validation error
and the script will surface that error.

### Extras and scheming custom fields

Passed through unmodified. Both servers are assumed to share the same
scheming schema, so custom fields appearing as top-level keys in the
source's package dict transfer transparently.

## Organization / group ensure logic

For both organizations and groups, the helper function:

1. Calls `<entity>_show(id=name)` on the target.
2. On `NotFound`, calls `<entity>_show(id=name)` on the source, strips
   server-managed fields (similar list to package: `id`, `revision_id`,
   `created`, `users`, `package_count`, etc.), and calls `<entity>_create`
   on the target.
3. Other exceptions propagate.

The image_url, title, description, and extras are copied. Members (users)
are not.

## Error handling

Each network call is wrapped in a try/except for `ckanapi` exceptions:
`NotFound`, `NotAuthorized`, `ValidationError`, `CKANAPIError`,
`SearchIndexError`. On unexpected failure the tool prints a red error
panel via `rich` and exits with a non-zero status. No retries.

Validation errors from CKAN (e.g. missing required field on target,
unknown vocabulary tag) are surfaced verbatim so the user can act on them.

## Testing

Manual testing only for v1. The tool is almost entirely a wrapper around
external HTTP services; meaningful automated tests would require a CKAN
fixture, which is disproportionate for the scope here. If the tool grows
beyond v1, a smoke test against a disposable CKAN container could be added.

## Future work (not in v1)

- Vocabulary auto-create (requires sysadmin token on target).
- Resource file transfer (download from source, upload to target).
- Bulk copy with filters (by organization, by tag, etc.).
- Dry-run mode showing the diff that would be applied.

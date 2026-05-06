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
   # verify_tls = false   # uncomment if the target uses a self-signed cert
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

## License

MIT - see [LICENSE](LICENSE).

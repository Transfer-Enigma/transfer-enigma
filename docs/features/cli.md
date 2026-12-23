# CLI Tools

Debugging CLI over the HTTP APIs, mainly for AI-assisted route debugging.
All output is JSON by default.

Entry point: `cd Python && uv run python -m cli <command>`. Built on
`click` (transitive via uvicorn; no explicit dependency).

## Auth and configuration

- `cli login` reads credentials from `.env.cli` (`ADMIN_USER`,
  `ADMIN_PASSWORD`) or `--username`/`--password` (higher priority); no
  interactive prompt. The token is stored in `~/.opencode-token` and sent
  as `Cookie: access_token_cookie=<token>`.
- Alternatively `cli login --api-key <key>` (or `API_KEY` in `.env.cli`)
  validates the key against `GET /me` and stores it in the same token file;
  requests then send `X-API-Key` instead of the cookie. The two options
  cannot be combined.
- Settings (`cli/config.py`, `CLISettings`): `API_BASE_URL`,
  `ADMIN_API_BASE_URL`, auth URL. Sheets commands also need `GSHEETS_URL`
  and `GOOGLE_SERVICE_ACCOUNT_JSON` (single-line service account JSON in env
  or `.env.cli`, see `.env.cli.example`).

## Commands

```
python -m cli login                         # Authenticate from .env.cli or --args
python -m cli login --api-key <key>         # Authenticate with an API key
python -m cli logout                        # Clear saved credentials
python -m cli route-query                   # Query route calculator API
python -m cli db list <resource>            # List resources via Admin API
python -m cli db get <resource>/<id>        # Get single resource
python -m cli db create <resource>          # Create resource (--data JSON)
python -m cli db update <resource>/<id>     # Full update PUT (--data JSON)
python -m cli db patch <resource>/<id>      # Partial update PATCH (--data JSON)
python -m cli db delete <resource>/<id>     # Delete resource
python -m cli db stats route-segments       # Bulk segment stats (type, through, owner, top companies)
python -m cli sheets worksheets             # List worksheets
python -m cli sheets columns <ws>           # List column names + 0-based indices
python -m cli sheets show <ws>              # Show data (--filter, --search, --columns, --csv, --output, --count)
python -m cli sheets search <ws>            # Search (--column optional, --columns, --limit)
python -m cli sheets find <company>         # Cross-worksheet company search (--columns, --csv, --output, --count)
```

Modules: `cli/main.py` (command group), `cli/auth.py` (login, token
storage), `cli/route_query.py`, `cli/db_explorer.py`, `cli/sheets_reader.py`.

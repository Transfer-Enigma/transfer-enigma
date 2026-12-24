# Agent Pipeline

Canonical process for agent work in this repository: from the first edit to a
merged pull request. The root [`AGENTS.md`](../../AGENTS.md) is the index of
hard rules; this document owns the details.

Before editing, read the architecture of the modules you are about to touch:

- Backend: [`docs/backend-architecture.md`](../backend-architecture.md)
- Frontend: [`docs/frontend-architecture.md`](../frontend-architecture.md)
- Infrastructure (nginx, Docker, database, migrations): [`docs/infrastructure-architecture.md`](../infrastructure-architecture.md)
- Feature you are changing, under [`docs/features/`](../features/routes-calculation.md): routes, caching, point synonyms, CLI, admin CRUD, data import
- Termux port: [`docs/termux/guide.md`](../termux/guide.md) (practice) and [`docs/termux/workarounds.md`](../termux/workarounds.md) (technical decisions)

---

## 1. Before editing

- Read the current code of the modules you are about to edit. Reuse existing
  utilities and patterns; do not duplicate what already exists.
- Look at how similar things are implemented nearby and stay consistent with
  them: the same error handling, session usage, naming, and file layout. Do
  not invent a new pattern where an established one exists.
- Start from a fresh `master` on your own branch (see Section 6). Never build
  on top of unrelated work in the tree, and do not touch untracked files that
  are not yours.

---

## 2. Atomic commits

One commit = one independent behavior change, together with the tests and
documentation that belong to it. Any independent change, however small, gets
its own commit.

Rules:

- A commit that changes behavior and an adjacent small fix are two commits,
  never one. The subject must describe everything the commit actually does.
- Refactoring without a behavior change is a separate commit from the
  behavior change it prepares.
- Tests and docs for *this* change belong in the same commit; tests or fixes
  for anything else do not.
- Every commit is fully working on its own: imports resolve, called functions
  exist, linters and the full test suite pass (Section 4). A commit must be
  revertible or cherry-pickable alone.
- Do not commit dead code "for the future". A class or function lands in the
  same commit as its first use, not one commit earlier. Splitting by layers
  is acceptable only for large multi-module features, and only when every
  intermediate commit still stands alone as working code.
- The one exception is a new table: commit the ORM model and the migration
  first, then the code that uses the table in following commits. Code that
  uses a table before its migration exists would break, not work.
- Implement cleanly from the start. No temporary scaffolding, no "clean up
  later" leftovers in a commit.
- A bug born in the current branch is fixed by amending it into the commit
  that introduced it (`--fixup` + interactive rebase autosquash), never by a
  separate fix commit on top. History stays linear; no fixup noise is left
  behind.
- A pre-existing bug found in `master` is fixed by separate commits placed
  *before* the feature commits of the current branch: first fix the old,
  then add the new. Never hide a `master` fix inside a feature commit.

Examples:

```
Bad (two independent changes in one commit):
  User Backend: Fix grouping and strip point names

Good:
  User Backend: Strip point names before grouping
  User Backend: Fix grouping dropping duplicated companies

Bad (refactoring mixed with behavior):
  Python: Rename synonym merge helpers and fix synonym matching

Good:
  Python: Rename synonym merge helpers for clarity
  User Backend: Fix synonym matching after bracketed port

Bad (dead code committed ahead of its use):
  Python: Add SynonymMerger class
  User Backend: Use SynonymMerger in v3 points

Good (exception for a new table):
  Database: Add point synonyms table
  Admin Backend: Add point synonym CRUD
```

---

## 3. Naming, comments, and consistency

### Naming

- Give functions, variables, classes, and modules maximally clear names. A
  good name makes a comment unnecessary.
- Prefer names that say what the thing is and where it comes from over short
  or positional ones.

```
Bad:  tmp, data2, process(), do_fix(), get_points()
Good: grouped_points, merge_points_by_synonyms(), load_merge_synonyms(), ensure_unique_pin()
```

### Comments

- By default, write no comment at all. If a comment is unavoidable, it is at
  most one line and explains *why*, never *what*.
- Comments and commit messages are English and ASCII only. (String data such
  as worksheet names in domain data is not a comment.)
- Never reference the frontend from the backend or the backend from the
  frontend in a comment.
- Cross-module references in comments are undesirable. Reverse references are
  forbidden: a comment or docstring must not point at code that *uses* it. A
  reference may only point downward, at code the commented code itself uses.
- These rules apply to code you write or modify now. Do not rewrite other
  people's existing comments as part of an unrelated change.

```
Bad (reverse reference, in services/points/merge.py):
  # Called by the v3 points handler

Bad (frontend reference from the backend, also non-English):
  # [non-English comment] PointsSelect.vue

Good (one line, downward, explains why):
  # Loads rules lazily: grouping runs before this call
```

### Consistency

- Match the neighboring code: same idioms for sessions, errors, naming, and
  file layout. Copy the pattern of the closest similar implementation.
- Follow the project code style; formatters and linters enforce the basics,
  consistency is your job on top of them.

```
Bad:  a new CRUD endpoint with its own session scheme
Good: a new CRUD built on CRUDBase in services/crud/, like companies.py
```

---

## 4. Verify before commit

Before **every** commit, with no exceptions:

- Run the linters for the touched area: `make lint-backend` for Python,
  `make lint-frontend` for the frontends (`make lint` runs both).
- Run the full test suite: `make test`.

A commit made on a red suite is not a working commit (Section 2).

### Testing conventions

- Tests live in `Python/tests/` and run via `make test` (Docker, profile
  `test`; a plain `docker compose up` does not start the test runner). On
  Termux, where Docker cannot run, use `make -C termux test` instead.
- Tests are grouped by entrypoint (`admin`, `user`, `auth`, `initializer`)
  and by feature inside each entrypoint.
- Live tests live in `live-tests/` and run against a started stack; they are
  separate from `make test` and run in CI on non-draft pull requests only
  for the stages selected by the `needs:live-tests:*` labels (see
  [`live-testing.md`](./live-testing.md)).
- The test database is SQLite in memory (`sqlite+aiosqlite`). Tables are
  created via `Base.metadata.create_all()`, never via Alembic migrations
  (migrations contain MySQL-specific code).
- Build test data with the factory functions in `Python/tests/factories.py`.
- Auth mocks: patch `get_demo_guest_by_uid`, `get_database`, and
  `request_auth` directly.
- FESCO API mocks: `unittest.mock.patch` on `data.fesco.api_client`
  directly. Functions that now use Redis caching (`get_containers`,
  `get_departure_points_by_date`, `get_destination_points_by_date`,
  `find_all_paths`) must also mock their cache path:
  - `data.fesco.api_client.points.aiohttp.ClientSession` for points
  - `data.fesco.api_client.containers.get_containers_backend` for containers
  - `data.fesco.api_client.routes.get_routes_backend` and
    `data.fesco.api_client.routes.aiohttp.ClientSession` for `find_all_paths`
- Tests use RUB-relative currency rates `{"USD": 90.0, "RUB": 1.0}`; the
  conversion formula is `amount * rates[from] / rates[to]`.
- Keep conventions here, not a catalog of individual tests: such lists rot
  immediately. Discover tests by running the suite.

---

## 5. Commit messages

Format:

```
<Module>: <Description in English>
```

Module prefixes (canonical list):

| Prefix | Scope |
|---|---|
| `Auth Backend:` | `entrypoints/auth` only |
| `User Backend:` | `entrypoints/user` only |
| `Admin Backend:` | `entrypoints/admin` only |
| `Python:` | crosses multiple Python modules (e.g. shared code) |
| `User Frontend:` | Vue app only |
| `Admin Frontend:` | React app only |
| `Database:` | Alembic migrations, SQL scripts |
| `Nginx:` | nginx config changes |
| `Docker:` | docker-compose changes |
| `Termux:` | the `termux/` port |
| `Docs:` | documentation only |
| `CI:` | CI/CD workflow changes |
| `Live Tests Data:` | `live-tests/data/` only |
| `Live Tests API:` | `live-tests/api/` only |
| `Live Tests UI:` | `live-tests/ui/` only |
| `Live Tests Quality:` | `live-tests/quality/` only |

Rules:

- The subject is one ASCII English sentence describing the action. It must
  describe everything the commit does; see Section 2 for splits.
- The message answers two questions only: *what* changed and *why*, as
  briefly as possible. Do not name files and do not restate anything already
  visible in the diff (file names, line-level mechanics, obvious steps).
- When a name must be mentioned, name the function, variable, or class
  instead of its file, always in single quotes, in the subject and the body
  alike.
- A body is allowed only in really exceptional cases, when the *why* is not
  obvious from the subject and the diff. Even then it is only small
  sentences or short lists.
- Never wrap body lines "to fit a square". Write each sentence on one line,
  however long.

```
Good:
  User Backend: Fix grouping dropping duplicated companies

Good (exceptional body: non-obvious why, one line per sentence):
  User Backend: Fix grouping dropping duplicated companies
  Duplicates came from the port union in '_extend_grouped_point_with_port'; single-port points are unaffected

Good (identifier in single quotes, why without file names):
  Admin Backend: Reject brackets in 'origin' and 'synonyms'

Bad (file name and diff restated instead of why):
  User Backend: Fix grouping dropping duplicated companies
  group.py: deduplicate companies in _extend_grouped_point_with_port by id
```

---

## 6. Branches and pull requests

- Branch names: `feature/<short-description>`, `fix/<short-description>`,
  `docs/<short-description>`, always from `master`.
- Keep the branch current by rebasing onto `master`, never by merging.
- Pull requests go **only to `master`** and are opened **only as draft**.
- There are no merge commits outside a pull request and no direct pushes to
  `master`.

> **Never merge a pull request yourself.** Merging is a human decision.
> An agent opens the draft PR, fixes review comments, and waits.

---

## 7. After a commit and after merge

- Update the documentation that owns your topic in the same commit as the
  change (see the document map at the top). If you noticed a documentation
  gap mid-branch, add it before the PR, not after the merge.
- User-visible capability changes are also reflected in the product
  [`README.md`](../../README.md).
- After a human merges the PR, start new work from an updated `master`.

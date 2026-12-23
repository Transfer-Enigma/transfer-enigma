# Transfer Enigma

Transfer Enigma calculates container shipping routes and prices for rail
and sea freight. Given a departure point, a destination, a date, and a
container, it returns workable routes with prices and additional services,
combining the company's own price database with live carrier data.

## What it does

- Finds direct rail and direct sea routes, combined sea+rail routes, and
  routes with truck legs at either end.
- Prices every route per container (20/40 ft, cargo weight), including
  additional services and equipment drop-off fees where they apply.
- Respects route validity dates and flags expired offers.
- Converts prices between currencies at current central-bank rates.
- Searches points in Russian and English, tolerating name variants
  (synonyms, port suffixes, abbreviations).

## For partners: demo access

Partners can be given a demo link instead of an account. Demo mode hides
carrier company names and applies the partner's profit margin to prices,
so partners can quote end-to-end rates without seeing the cost base or
needing credentials.

## For operators: admin panel

Operators maintain the data behind the calculator:

- Import route price lists from Google Sheets or Excel files, with
  validation warnings instead of silent failures.
- Manage points (including name synonyms), companies, containers,
  services, and drop-off charges.
- Create and tune partner demo links, feature flags, and cache policies.
- Manage user accounts, customizable roles, and API keys.

## Architecture in brief

Three FastAPI services (calculator, auth, admin) serve a Vue calculator
frontend and a React admin frontend behind nginx. Route and reference
data come from MariaDB plus the external FESCO shipping API; Redis
(Valkey) caches rates, settings, and FESCO responses. The whole stack
runs in Docker and can also run natively on Android via Termux.

## Documentation

- Contributors and coding agents: start with [`AGENTS.md`](./AGENTS.md)
  and [`docs/development/agents-pipeline.md`](./docs/development/agents-pipeline.md).
- System design: [`docs/backend-architecture.md`](./docs/backend-architecture.md),
  [`docs/frontend-architecture.md`](./docs/frontend-architecture.md),
  [`docs/infrastructure-architecture.md`](./docs/infrastructure-architecture.md).
- Feature details: [`docs/features/`](./docs/features/routes-calculation.md)
  (routes, points synonyms, caching, CLI, admin CRUD and import).
- Running on Termux/Android: [`docs/termux/guide.md`](./docs/termux/guide.md).

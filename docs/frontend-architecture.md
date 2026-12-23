# Frontend Architecture

Where frontend code lives and where new code belongs. Feature details live
under [`docs/features/`](./features/routes-calculation.md).

## Admin frontend (React)

Stack: React 19 + Vite + TypeScript + Bootstrap 5, Axios for API calls,
React Router for routing.

### Layers

Data flows in one direction; each layer has exactly one job:

| Layer | Job | Must not |
|---|---|---|
| `api/` | raw backend requests, URLs from `ApiConfig.ts` | process data |
| `services/` | process API responses for widgets | send requests |
| `widgets/` | specialized blocks built from components; get data from services | use raw API clients |
| `components/` | small, universal, reusable building blocks | know about pages |
| `pages/` | compose independent widgets on a layout | manage data |
| `layouts/` | page shells | fetch data |
| `interfaces/` | shared TypeScript types | duplicate an existing type |

Rules:

- A widget used by only one page keeps its dedicated components in a folder
  named after that widget or page.
- Widgets are specialized but may be reused; pages only place widgets, or
  are a layout themselves (avoid the second case).
- An interface goes to `interfaces/` only when it is used in more than one
  place; a type local to one component, widget, or page stays local.

### Source map

| Directory | Holds |
|---|---|
| `api/` | Axios clients: `Auth.ts`, `Data.ts`, `DemoGuests.ts`, `Settings.ts`, `CachePolicies.ts`, `PointSynonyms.ts`, `Users.ts`, `Roles.ts` |
| `services/` | auth service and data processing above the API layer |
| `widgets/` | `LoginForm`, `Sidebar` |
| `components/` | reusable UI components |
| `pages/` | route screens (see below) |
| `layouts/` | `MainLayout`, `EmptyLayout` |
| `interfaces/` | shared types: `Auth`, `Setting`, `DemoGuest`, `CachePolicy`, `PointSynonym`, `Data`, `User`, `Role` |
| `providers/` | `RequireAuth` route guard (login + effective permissions from `/me`; the backend re-checks every permission, the guard only drives UX) |
| `resources/` | static resources |

### Pages

| Page | Role |
|---|---|
| `Login` | operator sign-in |
| `Dashboard` | landing overview |
| `DataImport` | import routes from Google Sheets / XLSX: see [`features/admin/data-import.md`](./features/admin/data-import.md) |
| `DemoGuests` | CRUD for demo guests (UID + profit overrides) |
| `PointSynonyms` | CRUD for point synonym rules: see [`features/point-synonyms.md`](./features/point-synonyms.md) |
| `Settings` | settings CRUD |
| `CachePolicies` | cache policy management: see [`features/caching.md`](./features/caching.md) |
| `Users` | user accounts and API-key lifecycle (key shown once on create/rotate) |
| `Roles` | customizable roles: permission checkboxes from the backend catalog |

New admin functionality: types to `interfaces/`, raw calls to `api/`,
processing to `services/`, screen composition to `pages/` over `widgets/`
and `components/`.

## User frontend (Vue)

Stack: Vue 3 (Composition API, `<script setup>`) + Vite + Pinia + Vue Router,
TypeScript + Bootstrap 5.

### Source map

| Directory | Holds |
|---|---|
| `pages/` | `CalculatorPage`, `LoginPage`, `Error404Page` |
| `widgets/` | `CalculatorForm`, `PointsSelect`, `ResultsWidget`, `CurrencySelect`, `LoginForm`, `ThemeSwitcher` |
| `components/` | reusable components (`SelectWithFilter`, `BlurredText`, route/service views) |
| `composables/` | `useBlurredFields`, `useCalculationStatus`, `useToast` |
| `stores/` | Pinia stores: `user`, `router`, `lang`, `points`, `rates`, `routes`, `demoAuth`, `featureFlags`, `synonyms` |
| `services/` | business logic: auth, calculator, points, rates, synonyms, redirects, theme |
| `api_helpers/` | fetch wrappers: `user`, `routes`, `points`, `rates` (all point fetchers call `/api/v3/points/...`) |
| `helpers/` | `requests.ts` (`fetchAsJSON` + demo headers), `currency.ts`, `lang.ts` |
| `interfaces/` | shared TypeScript interfaces |
| `providers/` | `auth.ts` (demo/feature-flag wiring, see below) |
| `router/`, `styles/` | routing setup; global styles |
| `public/` | static files incl. `favicon.svg` site icon |

### Pinia timing constraints (critical)

- `useStore()` calls `inject(piniaSymbol)` and requires a component context
  (`getCurrentInstance()`).
- Never use Pinia in route `beforeEnter` guards: there is no component
  context there. Use plain `fetch()` with try/catch.
- Pinia top-level in `<script setup>` is fine: the current instance is set
  during setup.
- `onMounted` fires children-first in Vue 3: a parent's `onMounted` runs
  after its children's. State that children need must be set at
  `<script setup>` level, not in `onMounted`.
- `fetchAsJSON()` reads the demo-auth store synchronously before `await`;
  it works from setup, lifecycle hooks, and event handlers.

### Auth flow (frontend)

- `providers/auth.ts` sends a logged-in user without the
  `calculator.access` permission back to the login form (and logs them out);
  older `/me` responses without a permissions list are treated as allowed.
  The demo route bypasses this entirely, as before.

### Demo flow (frontend)

- `helpers/requests.ts`: `demoHeaders()` reads `useDemoAuth()` and injects
  `X-Demo-User-UID` into every `fetchAsJSON()` call.
- `providers/auth.ts` watches `useDemoAuth().demoUid` (with `immediate:
  true`), fetches `/demo/feature-flags` with or without the header, and sets
  `useFeatureFlags().blurredFields`. Flags are not cleared explicitly: a
  `demoUid` change refetches and an empty UID yields empty blurred fields.
- Blurred company names are applied via the `useBlurredFields` composable.

### Typing gotchas

- `defineModel` (Vue >= 3.5.44): object-typed optional models must be
  `defineModel<T | undefined>({ required: false })`: no `default` option
  (it was removed from the model options type and fails compilation). Scalar
  models may still pass `default: ""` / `default: false`.
- Option lists built from props for `SelectWithFilter`: declare a local
  interface (e.g. `PointOption`) and use `computed<PointOption[]>` with an
  explicit type-predicate filter. Never annotate a `find`/`map` callback
  parameter as `Ref<...>`: option items are plain objects and a wrong
  annotation fails `npm run type-check`.

### Currency normalization

Currency codes are UPPERCASE everywhere. The frontend normalizes at lookup
points (stored data is left as-is):

- `stores/rates.ts`: `setRates` uppercases rate keys; `setCurrentRate`
  uppercases the incoming code before lookup.
- `services/rates.ts`: `convertToCurrentRate` and `isConversationNeeded`
  uppercase their argument.
- `helpers/currency.ts`: `getCurrencySymbol` uppercases the symbol key.

### Points and synonyms

Point grouping, the synonym filter in `PointsSelect`, and search-language
detection are covered in [`features/point-synonyms.md`](./features/point-synonyms.md).

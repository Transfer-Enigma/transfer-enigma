# Route Calculation

How internal routes are assembled, matched, and returned. Orchestration
lives in `services/routes/calculation.py`; the search itself is
`find_all_paths()` in `data/internal/aggregators/routes.py`, built with the
Query Domain (last section).

## Route types

1. **Rail**: direct rail between two points.
2. **Sea**: direct sea between two ports.
3. **Sea+Rail**: sea leg to a transshipment port, then a rail leg to the
   destination.

TRUCK legs can be prepended/appended (see Feature flags and Truck rules).

## Direct routes

A direct route (SEA or RAIL) must match the requested type, start point,
end point, and contain the requested date in its validity range. Routes
with an embedded drop-off are excluded here: they are assembled only as
part of combined routes.

## Sea+Rail assembly

The system pairs a sea segment (departure point to transshipment port)
with a rail segment (same port to destination), both valid on the
requested date. If the sea route has a drop-off point, the rail leg must
end exactly there.

Example: Shanghai to Moscow on 15.06.2026 pairs Shanghai to Vladivostok by
sea with Vladivostok to Moscow by rail, when both are valid on that date.

### Container owner compatibility (COC / SOC)

COC is a carrier-owned container; SOC is a shipper-owned container. The
pair is compatible only if:

| Sea company | Rail company | Rail `container_owner` | Compatible |
|---|---|---|---|
| FESCO | FESCO | COC | yes: same company |
| FESCO | other | COC | no: different companies, COC not allowed |
| FESCO | other | SOC | yes: SOC allowed |
| FESCO | FESCO | SOC | yes: SOC matches any company |

### Through routes (`is_through`)

`is_through` marks a segment sold under one company's through tariff:

- Both segments not through: companies may differ (assembled route).
- At least one segment through: the companies must match.

## Drop-off

A combined Sea+Rail route is shown **only if** either:

1. Embedded: `dropp_off_point_id` is set on the sea route (the drop-off is
   included in the sea tariff), or
2. Found in the `drop` table **with the container type chosen for the
   route** (bugs #131, #132).

Neither: the combined route is not returned at all. A route whose only
drop-off rows are bound to another container type is not returned for
the requested type; when that other type covers every segment, the
route is returned as its substituted copy instead.

A `drop` row matches when: its company is the sea carrier, its points are
the rail leg's start and end, its container is the priced container, and
the requested date falls inside `effective_from` to `effective_to` (the
drop need not cover the whole validity of the routes).

The loader currently creates drop-off rows only for the 20DC buckets and
40HC, so exact-40DC Sea+Rail routes will appear only after a 40DC
drop-off column is added to the sheet (substituted HC copies are
unaffected).

## Container filtering

The user picks a free-form container designation (size plus a suffix of
up to six letters/digits, e.g. `20DC`, `20HC` or `45RF`; size-only values
`20`/`40` are not accepted) and a cargo weight.
Containers whose size matches and whose weight range contains
the weight are candidates. Prices are looked up per container; a route
without a price for the requested container still returns, with an
empty price list on the segment — the UI marks it as having no base
price instead of hiding it.

For any request, containers of the requested size with any type
suffix are candidates, so a route priced only for another same-size
type still matches after the requested type enters the catalog (and
its alternative-type guard service and drop-off stay matched). The
container type is chosen once per route, not per segment: if any
segment has no exact-type price but has same-size prices of another
type, the route survives only when an alternative type is present on
every segment that has same-size prices — then a separate substituted copy is emitted for each
such alternative type (copies are ordered alphabetically by suffix
only for deterministic output), keeping only that type's prices on
every segment (exact prices are discarded) and marking every segment
`container_substituted` so the card (and the letter) can show the
requested and actual types separately; if no alternative type covers
every such segment, the whole route is dropped. A segment with no
same-size price (priceless, or priced only for another size) does not
block a type: it stays priceless in every copy. Services and the drop-off
follow the chosen type: general services stay, while services and a
drop-off bound to another container type are dropped. When no segment
needs an alternative, exact-type prices win on each segment and the route
carries no substitution label; a fully exact copy also suppresses
alternative copies of the same route while it is viable (its required
drop-off, if any, matches the requested type). The substitution label is only
set for this same-size alternative fallback. FESCO fetches each
container type separately, so duplicate offers for the same segments
are collapsed there per alternative type, keeping the copy with the
most exact-type legs.

## Services

Each route collects extra services (security, insurance, etc.), either
general (all containers) or container-specific. Filtering happens after
the DB query: only general services and services for the container type
chosen for the route (the exact requested type, or the selected
alternative type) survive.

Service price states are distinct and never collapsed into each other:

- an explicit `0` is a real zero price and stays on the route;
- a missing price or currency stays unknown (`None`) — no value is
  invented at load time or on the card, and the service is not added
  to the total;
- a service included in the main tariff (`included`, from FESCO
  `InclMainServicePrice`) is shown but never charged again.

At the shared boundary of two weight buckets (20DC at exactly 24t) the
closing bucket wins, so a bucketed service such as guard is charged
once. A service in roubles carries the same `conversation_percents` as
its leg.

### Service analogues

When a service price is unknown, the calculator may fill it from an
analogous route already in the loaded tables (internal source only,
never for FESCO). A candidate must match the minimal conditions: the
same leg (segment type and start/end points — the terminal is part of
the point), the same service, the same container binding (general or
the exact container), a validity period containing the dispatch date,
the same currency when the target currency is known, and the same VAT
treatment (`vat_included`, `None` included). Among candidates the
freshest period wins. The filled price joins the total but is marked
`estimated` with the source segment and a label; it is never persisted
and never overwrites a confirmed price, so estimates cannot chain.
Switching the service off removes the estimate from the total, and an
estimated price keeps the route out of the `complete` group.

## Deduplication and expired routes

- The same route can be produced many times (price x service combinations);
  results collapse by route key. Within a key, viable fully exact copies
  win over alternative copies: if any exist (a required drop-off counts
  as part of viability), the single best exact copy survives, otherwise
  the best viable copy for each alternative suffix survives. Best is
  ranked by a drop-off matching the chosen container type, then by the
  number of exact-priced segments, then by earliest occurrence.
  Passthrough copies without any same-size price survive only when no
  viable exact or alternative copy of the same route exists.
- A route whose validity already ended is still returned, flagged as
  possibly invalid; if any segment of a combined route is expired, the
  whole route is flagged.

## Parallel flows

Direct rail, direct sea, and combined sea+rail searches run in parallel
(with TRUCK variants when the flags below allow). A flow that fails is
ignored; the others still return results.

## Result shape

Each route carries: segments (carrier, type, dates, points, prices per
container, transshipment/loading conditions), a flat services list (name,
description, price, currency, mandatory, default-selected), the drop-off
when found, and the expired flag.

## Completeness and ordering

The calculator classifies every route before sorting:

1. `complete` — every segment has a base price and every charged
   service has a known price and currency;
2. `incomplete` — the base price is known, but at least one charged
   service is unknown (switching that service off completes the route);
3. `no_base_price` — at least one segment has no price for the
   requested container.

Results sort by that group first and by the with-conversion total
within each group. The known part of an incomplete total is still
shown; the card names exactly what is missing. Toggling a service
recomputes the classification.

## Grouping similar routes

The results list can fold similar options into one card: routes with
the same segments, leg prices, drop-off, validity, completeness and
total (differing only in secondary conditions such as services) form a
group. The first option in the sorted list represents the group; the
rest sit behind an "Ещё похожие" toggle. Selection state lives on the
route itself, so collapsing a group never loses a selection.
Grouping is on by default and can be switched off in the results
header (persisted in `localStorage`).

## Alternative ports

With `viaAlternativePorts` enabled, internal destinations expand with
the neighbouring ports linked in the `alternative_ports` table
(maintained through the admin `/db/alternative-ports` CRUD). An
alternative port stays a separate point — it is never folded into the
requested port by synonyms. Routes arriving through one are marked
`arrived_via_alternative_port` on the arrival segment; the onward
transfer to the requested port has no price in the tables, so such
routes are incomplete rather than silently assuming free transfer.

## Door-to-door (tail truck)

With `tailTruck` enabled, each internal destination is calculated
twice: once direct into the final city and once with a tail TRUCK leg
into it. The door variant's truck leg can start at any port or station
with a truck tariff to the final city, so direct arrivals and
arrivals via a neighbouring port plus trucking (for example Saint
Petersburg to Moscow) land in one result list and compare by total.
No truck leg is invented for an arbitrary address: a price exists only
where a truck tariff to that city exists. With `tailTruck` off,
behaviour is unchanged (no truck leg). Head truck keeps its previous
single-variant behaviour.

## Result export

From the results screen, signed-in users can export the shown options
as CSV (one row per option: route, legs with prices, selected
services, drop-off, both totals, completeness group and what is
missing) and save the selected routes as PDF through the print
stylesheet (unselected routes and unchecked services are omitted,
service details are expanded). Demo mode shows neither button, as
before.

## Cargo codes (TN VED)

The form accepts one or more cargo codes (digits, leading zeros
preserved; spaces and dots are stripped) plus a sanctions mode
(`by_code`, `sanctioned`, `not_sanctioned`, `all`).

Reference data lives in three tables maintained through the admin
CRUD: `cargo_sanctions` (code prefix, sanctioned flag, optional price
threshold above which the restriction applies), `cargo_guards` (code
prefix, guard required flag) and `cargo_code_mappings` (code prefix to
display name). Matching is by longest code prefix.

Sanctions status: `by_code` resolves each code against the table — a
plain sanctioned match wins; a sanctioned match that only restricts
prices above a threshold yields `needs_verification` with the
assumption that the price is below the threshold; explicit
not-sanctioned matches yield `not_sanctioned`; no match is never
clearance, it is `needs_verification`. The manual modes
(`sanctioned`/`not_sanctioned`) set the status directly and are
labelled manual; `all` skips the check.

Guard status: any code requiring guard (and none explicitly not
requiring it) makes guard `required` — the guard service is then
auto-checked on every route with a rail leg, at that route's own
guard price (an unknown guard price keeps the route incomplete).
Disagreeing codes, or no guard data at all, yield
`needs_clarification` and nothing is auto-added. `GET /v2/cargo/check`
returns the same computation for the form display without calculating
routes.

## SOC container rental

With `containerRental` enabled, internal routes that carry a sea leg
(direct SEA or SEA+RAIL) or a direct international RAIL leg (start and
end countries differ) get one synthetic rental charge; domestic rail
never gets one automatically. The rate is matched from
`rental_rates` (admin CRUD `/db/rental-rates`) by the actual pickup
point (sea departure, else the rail start), the return point (embedded
drop-off point, else the last core segment end), the container used by
the route and a validity period containing the dispatch date; the
freshest period wins. The deposit is shown separately and never joins
the total. With `rentalUsageDays` given, days beyond `free_days` add
the daily rate as its own line (unknown when the row lacks free-day or
daily data). A missing conversion percentage falls back to the agreed
3% rule, labelled as the owner's assumption; an explicit percentage
(including 0%) is kept. No matching rate leaves an unknown rental
charge, so the route stays incomplete.

## Client letter

Selected routes (the КП selection) can be turned into one editable
client letter through `POST /v2/routes/letter`. The backend renders,
per option: the route chain, each leg and the drop-off in original
currencies with conversion notes, checked services (estimates and
rental deposits labelled, tariff-included services listed separately
and never charged), terms and schedule, and the option total in USD.
Unknown amounts are named and keep the total explicitly incomplete —
they are never turned into zero. One payment line for the whole
letter states payment in roubles at the Central Bank rate on the
invoice date (the rates service date actually used is shown).

Profit by article (sea, rail, drop-off, truck; amount and currency)
applies only to the letter copy: procurement inputs are unchanged and
no profit line is shown to the client. Counterparty (company) names
can be hidden without changing totals. Cargo sanctions/guard statuses
and the below-threshold assumption, when the form has them, are
carried into the letter. The letter is never sent automatically —
the user copies the returned text.

## VK bot

The VK bot (`entrypoints.vk_bot`, webhook at `/vk/callback`) runs the
same calculation from a text dialogue: origin, destination, container,
weight, date and cargo codes are parsed from free text or asked for
step by step (optional values can be skipped); the assembled request
is shown for confirmation before calculating. Results are grouped
like the web list (best option per group first, totals in USD with
completeness), and replying with option numbers produces one client
letter (see Client letter) using the user's saved per-article profit
(`/profit sea=100usd rail=50rub ...`, persisted per VK user).
Access is limited to the allowlist in `VK_BOT_ALLOWED_USER_IDS` and to
private messages only — group chats are ignored. Dialogue state lives
in Redis for one hour. Door delivery, alternative-port search and SOC
rental (with usage days) are dialogue options switched by phrases
(«до двери», «через альтернативные порты», «аренда soc … дней») and
defaults stay off.

## Feature flags

DB-backed settings in group `feature-flag`, read in `find_all_paths()` via
`_flags` and `get_setting_cached`. Definitions live in
`shared/setting_definitions.py` and are seeded by the initializer; a
missing setting or unavailable cache falls back to the default.

| Setting | Type | Default | Effect |
|---|---|---|---|
| `hide-sea-soc` | BOOL | `false` | Exclude sea segments with `container_owner == SOC` from SQL (direct SEA and sea+rail) |
| `rail-direct` | BOOL | `true` | Enable direct RAIL |
| `sea-direct` | BOOL | `true` | Enable direct SEA |
| `sea-rail` | BOOL | `true` | Enable SEA to RAIL combined |
| `rail-sea` | BOOL | `false` | Enable RAIL to SEA combined (not production-ready) |
| `head-truck` | BOOL | `true` | Prepend a TRUCK leg via `truck_start_point_id` |
| `tail-truck` | BOOL | `true` | Append a TRUCK leg via `truck_end_point_id` |
| `demo-excluded-fields` | JSON | `["company"]` | Fields blurred for demo users (read outside route search) |

## Truck connection rules

In `data/internal/aggregators/routes.py`:

- `_connect_segments(prev, curr)`: `prev.end_point == curr.start_point`.
- `_connect_segments_reversed(curr, next)`: `curr.end_point == next.start_point`,
  via `prepend_segment()`.
- Head truck: `_attach_head_trucks` prepends via the reversed rule; tail
  truck: `_attach_tail_trucks` appends via the forward rule.
- `_connect_rail` requires an SOC rail leg or matching company + COC.
- "Without delivery" button: `build_queries` copies base queries before
  attaching trucks and returns base + truck variants; the frontend hides
  TRUCK segments to show base routes.

## Query Domain

Declarative SQLAlchemy `Select` builder for multi-segment route queries,
wired into `aggregators/routes.py` (replaced raw SQL builders). Package:
`Python/apps/data/internal/query_domain/`.

| File | Exports |
|---|---|
| `__init__.py` | `RouteBuilder`, `Segment`, `DropOff` |
| `expr.py` | `ColumnRef`, `Condition`, `Connector` |
| `segment.py` | `Segment` |
| `drop_off.py` | `DropOff` |
| `builder.py` | `RouteBuilder` |

### Concepts

- `ColumnRef`: a column reference. Created implicitly by attribute access
  on `Segment`/`DropOff` via `__getattr__` and `_COLUMN_MAP` (domain name
  to DB column). `_id` columns are hidden behind relationship names
  (`company` means `company_id`). Methods return `Condition` nodes:
  `equals`, `not_equals`, `not_`, `not_null`, `null`, `in_`, `lte`, `gte`.
- `Condition`: AST node (`op`, `left`, `right`, `operand`, `operands`):
  unary (`not`, `is_not_null`, `is_null`), binary (`eq`, `in`, `lte`,
  `gte`), n-ary (`and`, `or`). Compose with `Connector.and_` / `or_`.
- `Segment`: a route-table segment. Constructor accepts a `RouteType`
  enum or a string (`Segment(_type="SEA")`); `auto_services` defaults to
  `False`. All route columns are reachable by domain name.
- `DropOff`: a `drop` table row. `exists()` is `id.not_null()`: asserts
  the joined drop row exists.


### RouteBuilder API

```python
builder = RouteBuilder(date)  # date for range filtering
```

Chainable setters (singular and plural variants): `set_containers` /
`set_container`, `set_start_point(s)`, `set_end_point(s)`,
`set_companies` / `set_company`.

Segment management:

- `set_base_segment(segment, copy=True)`: set the first segment.
- `add_segment(segment, conditions=[...])`: append with edge conditions
  (the JOIN to the previous segment); `prepend_segment` inserts at the
  front. With no previous segment, conditions become global WHERE.
- `add_condition(cond)`: global WHERE condition.
- `add_drop_off(drop, conditions=[...])`: LEFT JOIN the drop table.
- `copy()`: shallow clone; segments, conditions, and drops copied by value.

`build()` takes no arguments: every call creates fresh aliases (no
pre-compilation), resolves conditions to SQL, joins segments, LEFT
JOINs drops, applies type/date/point/company filters plus a
per-segment EXISTS filter requiring a price in the container pool (or
any price when no pool is set), orders by `effective_to DESC`, and
eager-loads `start_point`/`end_point`/`company` with joinedload and
`prices -> container`/`services -> service/container` with
selectinload, so price rows never multiply route rows.

### Usage sketch

```python
def _connect_sea_rail(q, prev, curr):  # prev: sea, curr: rail
    q.add_segment(curr, conditions=[
        prev.end_point.equals(curr.start_point),
        Connector.or_(
            Connector.and_(curr.is_through.not_(), prev.is_through.not_()),
            prev.company.equals(curr.company)),
        Connector.or_(
            curr.container_owner.equals(ContainerOwner.SOC),
            Connector.and_(prev.company.equals(curr.company),
                           curr.container_owner.equals(ContainerOwner.COC))),
    ])
```

Tests: `tests/user/routes/test_query_domain_*.py`.

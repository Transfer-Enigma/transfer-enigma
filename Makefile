ARGS = $(filter-out $@,$(MAKECMDGOALS))

# Preset for the generic stack-* targets below; the preset list lives in
# PRESETS (tools/stackgen/stackgen.py). Only the three docker presets have
# a compose file - the termux-* presets render an nginx config instead.
PRESET ?= prod
# Rendered compose file for $(PRESET): prod is the unsuffixed default, every
# other preset appends .<preset> (the naming rule stated in stackgen.py).
STACK_GEN = docker-compose.generated$(if $(filter prod,$(PRESET)),,.$(PRESET)).yml
# Tracked reference file for $(PRESET). Stopping goes through references:
# they always exist and describe the same compose project (the directory
# names it), so a stop never depends on the generator. hot-dev-backend is
# the one preset whose reference puts a dot before "backend".
STACK_REF = docker-compose$(if $(filter hot-dev-backend,$(PRESET)),.hot-dev.backend,$(if $(filter prod,$(PRESET)),,.$(PRESET))).yml

.PHONY: build prod dev stop-prod stop-dev stack-up stack-down stack-check test lint lint-frontend lint-backend update alembic migrate

build:
	docker buildx bake $(ARGS);

build-dev:
	docker buildx bake $(ARGS) && docker compose -f docker-compose.hot-dev.yml build $(ARGS);

# prod/dev render the configuration first (scripts/stack-up.sh ->
# tools/stackgen) and only then start docker compose. The trap must stay on
# the same recipe line: every recipe line runs in its own shell, so a
# separate trap line would fire before `up` even starts. The rendered files
# stay on disk after Ctrl+C - they are the runtime configuration.
prod:
	@trap 'docker compose -f docker-compose.generated.yml down' EXIT; ./scripts/stack-up.sh --preset prod $(ARGS);

dev:
	@trap 'docker compose -f docker-compose.generated.hot-dev.yml down' EXIT; ./scripts/stack-up.sh --preset hot-dev $(ARGS);

stop-prod:
	docker compose down $(ARGS);

stop-dev:
	docker compose -f docker-compose.hot-dev.yml down $(ARGS);

# Generic service-set targets, e.g.
#   make stack-up PRESET=hot-dev calculator auth
#   make stack-down PRESET=hot-dev
# stack-up behaves like prod/dev for its preset (same Ctrl+C trap),
# stack-down stops that project against its reference file, stack-check
# runs the golden template/reference comparison of tools/stackgen.
stack-up:
	@trap 'docker compose -f $(STACK_GEN) down' EXIT; ./scripts/stack-up.sh --preset $(PRESET) $(ARGS);

stack-down:
	docker compose -f $(STACK_REF) down $(ARGS);

stack-check:
	python3 tools/stackgen/stackgen.py check;

test:
	docker compose -f docker-compose.test.yml run --rm test-runner $(ARGS);

lint:
	uv run --frozen --directory Python --group dev pre-commit run --all-files $(ARGS);
	cd Node/apps/user-frontend && npm run lint && npm run build;
	cd Node/apps/admin-frontend && npm run lint;

lint-frontend:
	cd Node/apps/user-frontend && npm run lint && npm run build;
	cd Node/apps/admin-frontend && npm run lint;

lint-backend:
	uv run --frozen --directory Python --group dev pre-commit run --all-files $(ARGS);

alembic:
	uv run --frozen --directory Python alembic $(ARGS);

%:
	@true

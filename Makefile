ARGS = $(filter-out $@,$(MAKECMDGOALS))

# Platform dispatch: desktop = docker compose + uv/npm (the classic
# workflow), termux = runit + the native scripts under termux/scripts/.
# `auto` (the default) detects Android through uname - Termux always runs
# there - pass PLATFORM=desktop|termux to force one. A target that exists
# on only one platform fails with a hint instead of a missing-binary error.
PLATFORM ?= auto
ifeq ($(PLATFORM),auto)
override PLATFORM := $(if $(findstring Android,$(shell uname -o 2>/dev/null)),termux,desktop)
endif
ifeq ($(filter $(PLATFORM),desktop termux),)
$(error PLATFORM must be desktop or termux or auto (got '$(PLATFORM)'))
endif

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

.PHONY: build build-dev prod dev stop-prod stop-dev stack-up stack-down stack-check
.PHONY: test lint lint-frontend lint-backend update alembic migrate
.PHONY: install install-dev setup start stop status build-front

build:
ifeq ($(PLATFORM),termux)
	$(error build is desktop-only: docker does not run on Termux (use 'make build-front'))
else
	docker buildx bake $(ARGS);
endif

build-dev:
ifeq ($(PLATFORM),termux)
	$(error build-dev is desktop-only: docker does not run on Termux (use 'make build-front'))
else
	docker buildx bake $(ARGS) && docker compose -f docker-compose.hot-dev.yml build $(ARGS);
endif

# prod/dev render the configuration first (scripts/stack-up.sh ->
# tools/stackgen) and only then start docker compose. The trap must stay on
# the same recipe line: every recipe line runs in its own shell, so a
# separate trap line would fire before `up` even starts. The rendered files
# stay on disk after Ctrl+C - they are the runtime configuration.
# On Termux the runit stack takes over (start.sh reproduces the compose
# dependency order natively).
prod:
ifeq ($(PLATFORM),termux)
	termux/scripts/start.sh --prod $(ARGS);
else
	@trap 'docker compose -f docker-compose.generated.yml down' EXIT; ./scripts/stack-up.sh --preset prod $(ARGS);
endif

dev:
ifeq ($(PLATFORM),termux)
	termux/scripts/start.sh --dev $(ARGS);
else
	@trap 'docker compose -f docker-compose.generated.hot-dev.yml down' EXIT; ./scripts/stack-up.sh --preset hot-dev $(ARGS);
endif

# stop-* read the tracked reference files on desktop: they describe the
# same compose project and always exist, so stopping does not depend on
# the generator. Termux keeps one stack at a time, so stop.sh covers both.
stop-prod:
ifeq ($(PLATFORM),termux)
	termux/scripts/stop.sh $(ARGS);
else
	docker compose down $(ARGS);
endif

stop-dev:
ifeq ($(PLATFORM),termux)
	termux/scripts/stop.sh $(ARGS);
else
	docker compose -f docker-compose.hot-dev.yml down $(ARGS);
endif

# Generic service-set targets, e.g.
#   make stack-up PRESET=hot-dev calculator auth
#   make stack-down PRESET=hot-dev
# stack-up behaves like prod/dev for its preset (same Ctrl+C trap),
# stack-down stops that project against its reference file, stack-check
# runs the golden template/reference comparison of tools/stackgen.
stack-up:
ifeq ($(PLATFORM),termux)
	$(error stack-up is docker-only (on Termux use 'make prod' or 'make dev'))
else
	@trap 'docker compose -f $(STACK_GEN) down' EXIT; ./scripts/stack-up.sh --preset $(PRESET) $(ARGS);
endif

stack-down:
ifeq ($(PLATFORM),termux)
	$(error stack-down is docker-only (on Termux use 'make stop-prod' or 'make stop-dev'))
else
	docker compose -f $(STACK_REF) down $(ARGS);
endif

# Pure Python stdlib: works on both platforms.
stack-check:
	python3 tools/stackgen/stackgen.py check;

test:
ifeq ($(PLATFORM),termux)
	termux/scripts/test.sh $(ARGS);
else
	docker compose -f docker-compose.test.yml run --rm test-runner $(ARGS);
endif

lint:
ifeq ($(PLATFORM),termux)
	termux/scripts/lint.sh $(ARGS);
else
	uv run --frozen --directory Python --group dev pre-commit run --all-files $(ARGS);
	cd Node/apps/user-frontend && npm run lint && npm run build;
	cd Node/apps/admin-frontend && npm run lint;
endif

lint-frontend:
	cd Node/apps/user-frontend && npm run lint && npm run build;
	cd Node/apps/admin-frontend && npm run lint;

lint-backend:
ifeq ($(PLATFORM),termux)
	termux/scripts/lint.sh $(ARGS);
else
	uv run --frozen --directory Python --group dev pre-commit run --all-files $(ARGS);
endif

alembic:
ifeq ($(PLATFORM),termux)
	termux/scripts/migrate.sh $(ARGS);
else
	uv run --frozen --directory Python alembic $(ARGS);
endif

# --- Termux-only targets (the termux/Makefile set, dispatched from root) ---

install:
ifeq ($(PLATFORM),desktop)
	$(error install is Termux-only (on desktop run 'make build' then 'make prod'))
else
	termux/scripts/install.sh $(ARGS);
endif

install-dev:
ifeq ($(PLATFORM),desktop)
	$(error install-dev is Termux-only (on desktop the dev group installs through uv run))
else
	termux/scripts/install-dev.sh $(ARGS);
endif

setup:
ifeq ($(PLATFORM),desktop)
	$(error setup is Termux-only (on desktop docker compose creates the services))
else
	termux/scripts/setup-services.sh $(ARGS);
endif

start:
ifeq ($(PLATFORM),desktop)
	$(error start is Termux-only (on desktop use 'make prod' or 'make dev'))
else
	termux/scripts/start.sh $(ARGS);
endif

stop:
ifeq ($(PLATFORM),desktop)
	$(error stop is Termux-only (on desktop use 'make stop-prod' or 'make stop-dev'))
else
	termux/scripts/stop.sh $(ARGS);
endif

status:
ifeq ($(PLATFORM),desktop)
	$(error status is Termux-only (on desktop use 'docker compose ps'))
else
	termux/scripts/status.sh $(ARGS);
endif

migrate:
ifeq ($(PLATFORM),desktop)
	$(error migrate is Termux-only (on desktop use 'make alembic'))
else
	termux/scripts/migrate.sh $(ARGS);
endif

build-front:
ifeq ($(PLATFORM),desktop)
	$(error build-front is Termux-only (on desktop frontends build through 'make build-dev'))
else
	termux/scripts/build-front.sh $(ARGS);
endif

%:
	@true

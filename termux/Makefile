# Termux (Android) workflow — the docker-free counterpart of the root Makefile.
#
# Invoked from the repository root as `make -C termux <target> [ARGS=...]`,
# or directly from this directory as `make <target>`.
# Docs: docs/termux/guide.md, docs/termux/workarounds.md.

ARGS = $(filter-out $@,$(MAKECMDGOALS))

.PHONY: install install-dev setup start stop status migrate build-front test lint

install:
	scripts/install.sh $(ARGS);

# The root `lint-backend` pulls the whole dev group through `uv run --group dev`
# and dies on psutil (Android is unsupported upstream); this installs the
# group package by package with an explicit exclusion set instead.
install-dev:
	scripts/install-dev.sh $(ARGS);

setup:
	scripts/setup-services.sh $(ARGS);

start:
	scripts/start.sh $(ARGS);

stop:
	scripts/stop.sh $(ARGS);

status:
	scripts/status.sh $(ARGS);

migrate:
	scripts/migrate.sh $(ARGS);

build-front:
	scripts/build-front.sh $(ARGS);

# Native equivalent of the root `test` target (which needs docker): pytest in
# the Termux venv, SQLite in-memory just like CI. Running it while the stack is
# up is enough to invite the OOM killer, so the script warns (and can stop the
# stack first with ARGS=--stop-stack).
test:
	scripts/test.sh $(ARGS);

# Local replacement for the root `lint-backend`: isort + flake8 run straight
# from the venv (pre-commit's isolated hook envs and uv's dev-group install
# both fail on Termux - see scripts/lint.sh). mypy/black are not run here;
# the first is unavailable on Android, the second is not part of the
# project's checks at all.
lint:
	scripts/lint.sh $(ARGS);

%:
	@true

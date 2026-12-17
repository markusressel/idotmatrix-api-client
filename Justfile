uv_test_core := "uv run --no-project --python 3.13 --with-editable .. --with pytest --with pytest-asyncio --with pytest-cov --with pytest-xdist --with pytest-mock --with mock --with asyncmock"
uv_test := uv_test_core + " --with textual --with textual-image"

# Zensical builds the documentation site (zensical.toml), pinned like the one of .github/workflows/docs.yml, with
# mkdocstrings for the API reference
ZENSICAL := "uvx --with mkdocstrings==1.0.8 --with mkdocstrings-python==2.0.11 zensical@0.1.7"
DOCS_PORT := "8002"

[default]
default:
    @just --list

# run tests in parallel (from tests/, like CI); extra args go to pytest and run them in one process
test *args:
    #!/usr/bin/env bash
    set -euxo pipefail
    cd tests
    {{uv_test}} python -m pytest {{ if args == "" { "-n auto" } else { "" } }} {{args}}

# run tests without the `tui` extra (textual), like the main CI job: the API client must not need it
test-core *args:
    #!/usr/bin/env bash
    set -euxo pipefail
    cd tests
    {{uv_test_core}} python -m pytest {{ if args == "" { "-n auto" } else { "" } }} {{args}}

# run the terminal UI, extra args go to it, f.e. `just tui ~/pictures --choose`
tui *args:
    uv run --no-project --python 3.13 --with-editable . --with textual --with textual-image python -m idotmatrix.tui {{args}}

coverage:
    #!/usr/bin/env bash
    set -euxo pipefail
    cd tests
    {{uv_test}} python -m pytest -n auto --cov=../idotmatrix --cov-report=term-missing:skip-covered

lint:
    #!/usr/bin/env bash
    set -euxo pipefail
    uvx flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics --exclude .venv
    uvx flake8 . --count --exit-zero --max-complexity=10 --max-line-length=127 --statistics --exclude .venv

build:
    #!/usr/bin/env bash
    poetry build

# Build the documentation site into site/ (a broken link or anchor fails)
docs:
    {{ZENSICAL}} build --clean --strict
    python3 scripts/check-terms.py site

# Serve the documentation on http://localhost:8002, rebuilt on changes
docs-serve:
    {{ZENSICAL}} serve --dev-addr localhost:{{DOCS_PORT}}

# Development

How to build, test and document the library and the terminal UI. The rules of the code base (layout, conventions,
tests, how to write these pages) are in
[AGENTS.md](https://github.com/markusressel/idotmatrix-api-client/blob/main/AGENTS.md); what is known about the
displays is in the [device protocol notes](../DEVICE-PROTOCOL.md).

## Setup

Python 3.12 to 3.14, [Poetry](https://python-poetry.org/), [`just`](https://github.com/casey/just) and
[uv](https://docs.astral.sh/uv/) are needed.

```sh
git clone https://github.com/markusressel/idotmatrix-api-client.git
cd idotmatrix-api-client/
poetry install --with test
```

The Poetry environment (`.venv`) is for your editor, for `just build` and for running the tests without `just`. To
work on the terminal UI, install it with `poetry install --with test --extras tui`; without the extra, its tests that
need textual are skipped.

## Commands

[`just`](https://github.com/casey/just) runs the common tasks (`make <target>` proxies to `just <target>`). Most
recipes run in a throwaway environment of [uv](https://docs.astral.sh/uv/) (`uv run --no-project`, `uvx`; the tests
and the terminal UI on Python 3.13), independent of the Poetry environment, so they need `uv` installed. `just build`
uses Poetry:

```sh
just test         # all tests, in parallel; with extra arguments (passed to pytest) in one process
just test-core    # the tests without textual (the `tui` extra), like the main CI job
just coverage     # line coverage with missing lines
just lint         # the same flake8 checks as CI
just build        # poetry build
just tui          # run the terminal UI, extra arguments go to it: just tui ~/pictures --choose
just docs         # build the documentation site into site/
just docs-serve   # serve the documentation site on http://localhost:8002, rebuilt on changes
```

A single test: `just test clock_module_test.py::TestClockModule::test_show`. The tests run from `tests/`, like in CI,
and need no hardware or Bluetooth. Without `just`, run `cd tests && pytest` in the Poetry environment, and start the
terminal UI with `poetry run idotmatrix-tui` (or install it as in
[Install](../getting-started/install.md#from-a-checkout)).

The examples in `examples/` talk to a real display: run them by hand from the root of the repository, never in an
automated check.

## Continuous integration

`.github/workflows/pythonpackage.yml` installs with Poetry and runs flake8, `poetry build` and the tests on Python
3.12, 3.13 and 3.14 without the `tui` extra, and once more on 3.13 with it. Keep the code compatible with all three.

## Documentation

The site is built with [Zensical](https://zensical.org/) from `docs/` and `zensical.toml`, which also holds the
navigation. The API reference (`docs/reference/api/`) is rendered from the docstrings by mkdocstrings, so a docstring
is documentation.

- `just docs` builds the site strictly: a broken link or anchor fails the build. It then checks the term links
  (`scripts/check-terms.py`): `docs/javascripts/terms.js` links the first mention of a term on a page, like "slot",
  to the place that explains it, and the check makes sure that each of these targets exists.
- `just docs-serve` shows it on http://localhost:8002 while you write.

`.github/workflows/docs.yml` builds the site for every pull request that touches it or the code, only to check it.
Pushes to `main` and release tags publish it to GitHub Pages: `dev` from `main`, and a version per release tag (also
as `latest`, except for a pre-release like `1.0.0-rc.1`). Which page holds what, and how to write a page:
"Documentation" and "Writing docs" in AGENTS.md.

# Developer guide

## Setup

The repository ships a [dev container](https://containers.dev) (`.devcontainer/`) usable locally or in a
GitHub Codespace. Otherwise:

```console
pip install -e ".[test]"
pre-commit install
```

## Tests

```console
pytest                      # unit and spec tests
pytest -m integration       # tests on real datasets (e.g. spine-generic), slower
tox                         # tests in an isolated environment
```

- `tests/spec/` holds the tests tied to the behavior requirements in `openspec/specs/`;
- `tests/test_readme.py` validates the usage block of the README, and the schema example and `optional` rule table of these docs
  (`schema.md`, `optional-rules.md`), so keep them in sync with the code.

## Specifications

Behavior is specified with [OpenSpec](https://github.com/Fission-AI/OpenSpec) in `openspec/`: `openspec/specs/`
holds the current requirements (CLI, protocol init, protocol schema, instrument grouping, sidecar constraints,
session validation), and behavior changes go through a change in `openspec/changes/`.

## Code quality

Formatting and linting (black, flake8, pylint, bandit) are configured in `pyproject.toml` and run by
pre-commit and by the CI workflow (`.github/workflows/CI.yml`).

## Documentation

These pages are built with [Sphinx](https://www.sphinx-doc.org) (Markdown through MyST, API reference through
autodoc) and deployed to GitHub Pages from `main` by `.github/workflows/sphinx.yml`.

```console
pip install -r docs/requirements.txt -e .
make -C docs html     # output in docs/_build/html
```

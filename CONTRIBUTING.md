# Contributing to nodus-circuit-breaker

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-circuit-breaker.git
cd nodus-circuit-breaker
pip install -e ".[dev]"
```

## Running tests

```bash
pytest tests/ -q
```

## Code style

- Python 3.11+
- No required external dependencies (stdlib only)
- Type hints on all public functions and methods
- `LLMClient` is a structural protocol — new clients satisfy it by structure,
  not inheritance

## Changing the breaker's API or behaviour

nodus-lang imports `CircuitBreaker` and `CircuitOpenError` from
`nodus_circuit_breaker.breaker` and doesn't declare this package, so breaking
it raises nothing there: the language just reports the package as missing. Keep
`nodus_circuit_breaker.breaker` as a module path. Read
[Compatibility](README.md#compatibility) in the README before changing the
constructor, `call`, `reset`, `state`, the exceptions, or when the breaker
opens and closes. In the PR, say what existing code will see.

## Submitting changes

`main` is protected. Every change goes through a pull request, including the
maintainer's.

1. Fork the repo, or create a branch from `main`.
2. Add tests for any new behaviour.
3. Add an entry under `## [Unreleased]` in `CHANGELOG.md`, in the same PR.
4. Open a pull request saying what changes and why.
5. CI (`.github/workflows/ci.yml`) runs two jobs:
   - **`test`**:
     - pytest on Python 3.11, 3.12 and 3.13;
     - builds the wheel and sdist and checks them with `twine check`;
     - installs the wheel in a clean venv and checks the `breaker` module path
       and that the breaker opens after its threshold.
   - **`dependents`**: nodus-lang's `std:circuit_breaker` tests against your
     branch. It fails if they skip.

   The PR can merge only when `test` passes and the branch is up to date with
   `main`. Use "Update branch" on the PR if it falls behind. `dependents` isn't
   required, but a failure there usually means nodus-lang's binding broke.

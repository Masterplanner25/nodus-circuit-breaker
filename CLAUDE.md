# nodus-circuit-breaker — Claude instructions

## What this is, and where it sits

A three-state circuit breaker (`CircuitBreaker`: closed → open → half-open, with `call`
and `async_call`) plus `CircuitBreakerLLMClient`, which wraps any object with a
`chat(messages, **kwargs)` method. Pure stdlib; `[metrics]` installs `prometheus-client` (see below).
Published to **PyPI** as `nodus-circuit-breaker`.

It does **not** depend on `nodus-lang`, and it is **not** a registered dependent
(it is absent from `tools/nodus_lang_dependents.json` in `C:\dev\Coding Language`), so
nodus-lang's release Gate 10a never runs this suite. But the dependency runs the other
way, and that is what to know before changing anything:

- **nodus-lang imports this package.** `std:circuit_breaker` is
  `src/nodus/builtins/circuit_breaker_module.py` in the language repo, and it does
  `from nodus_circuit_breaker.breaker import CircuitBreaker, CircuitOpenError` inside
  `try/except ImportError`, then uses `CircuitBreaker(name, failure_threshold=...,
  recovery_timeout_secs=...)`, `.call()`, `.reset()` and `.state`. nodus-lang does not
  declare this package (its guide, `docs/guide/ecosystem.md`, says to install it on its
  own), so a rename here raises nothing: `std:circuit_breaker` just answers
  `kind: "dependency_error"` as if the package were not installed. The language's tests
  (`tests/test_retry_cb_stdlib.py`) `importorskip` it.
- Declared by `nodus-http` (extra `circuit-breaker`), `nodus-sdk` (extras `agent` and
  `llm`) and `claw`. `nodus-llm` imports `LLMClient` from here under `TYPE_CHECKING` only.

## Running and testing

```powershell
cd C:\dev\nodus-circuit-breaker
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
```

The language repo's `.venv` has this package installed editable, with `pytest-asyncio`
(the async tests use `asyncio_mode = "auto"`). Ruff is not configured here and
`ruff check .` reports unused imports in `tests/test_breaker.py`.

**CI** (`.github/workflows/ci.yml`, since 2026-12-06) has two jobs:
- **`test`**, the required status check on `main` (branches up to date, applied to
  admins). It runs pytest on Python 3.11, 3.12 and 3.13, the versions the classifiers
  list; a new classifier needs a matching version in the job. It builds the wheel and
  sdist and runs `twine check`. From `/tmp`, it installs the wheel and checks that it
  ships `py.typed` and `LICENSE`, that `nodus_circuit_breaker.breaker` imports, and that
  the breaker opens, rejects and resets. If the job is renamed, the protection rule has
  to change with it.
- **`dependents`**, not required. It clones the language repo (`Masterplanner25/Nodus`,
  depth 1) and runs `tests/test_retry_cb_stdlib.py -k "test_cb_ or
  test_std_circuit_breaker"` against this checkout with `PYTHONPATH=src`. The prefix
  form matters: `-k cb` also matches the module name and selects the nodus-retry tests,
  which skip. It fails if any selected test skips, since those `importorskip` this
  package.

The `[metrics]` extra installs `prometheus-client`, which no code here imports; it is
for the README's `on_state_change` recipe.

Before changing the constructor, `call`, `reset`, `state` or `CircuitOpenError`, also
run the language's binding tests:

```powershell
cd "C:\dev\Coding Language"
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/test_retry_cb_stdlib.py -q
```

## Rules

- **Keep `nodus_circuit_breaker.breaker` as a module path**, not just the top-level
  names: nodus-lang imports from it directly (above).
- `recovery_timeout_secs` is converted with `int()`, so it has whole-second resolution.
  nodus-lang converts its `recovery_timeout_ms` map form to `max(1, int(ms / 1000))`
  for that reason.

## Version: one place

`pyproject.toml` (`version =`). There is no `__version__` in the package. The README's
**Status** line and `llms.txt` repeat it in prose.

## Release

Published on PyPI (0.1.0, 0.2.0). There is **no git tag and no GitHub release** for
0.1.0; `CHANGELOG.md` links 0.1.0 to its PyPI page. `v0.2.0` has both.

1. `CHANGELOG.md` `[Unreleased]` → `[X.Y.Z] - date`; bump `pyproject.toml`, the README
   Status line and `llms.txt`.
2. Run the suite. PR to `main` and merge it (`main` requires a PR).
3. Clear `dist/` (it holds the 0.1.0 build), then `python -m build` from a clean tree and
   `python -m twine check dist/*`.
4. `python -m twine upload dist/*` (account-scoped token in `~/.pypirc`).
   **Never write a token into any file in any repo.**
5. Tag `vX.Y.Z` and create the GitHub release **only after** the upload succeeds.
6. `pip install nodus-circuit-breaker==X.Y.Z` in a fresh venv to confirm. PyPI's JSON
   API and simple index lag for minutes after an upload; that is not a failed upload.

## Repo mechanics

- **Default branch is `main`.** Branch, PR, the user merges. Commit with the
  `Co-Authored-By: Claude <model you are running> <noreply@anthropic.com>` trailer.
- A commit or PR body with `fix`/`close`/`resolve` before `#N` closes issue N on merge,
  even after "not". Only use them for issues the change resolves.
- `CHANGELOG.md` entries go in `[Unreleased]` in the same PR as the change.
- `Session Handoff Summary.md` at the root is gitignored: local notes on where work
  stopped, replaced each session, never committed.
- Write files containing backslashes with the editor tools, not shell heredocs.

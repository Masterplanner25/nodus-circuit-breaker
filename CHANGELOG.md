# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.2.0] — 2026-12-06

**When the breaker opens and closes can change for the same calls.** An interrupted
half-open probe now re-opens the circuit (#3). The recovery timeout ignores
system clock changes (#4). Under the README's Compatibility rules, changes to
when the breaker opens or closes make this a minor release, although each one
makes the breaker do what its docs already said. The API is unchanged.

### Fixed

- **#3: an interrupted half-open probe wedged the breaker.** `call()` and
  `async_call()` recorded an outcome only for `Exception`. A probe ended by
  `asyncio.CancelledError` (a timeout, a cancelled task group, shutdown),
  `KeyboardInterrupt` or `SystemExit` recorded nothing and kept the probe slot, so
  every later call was rejected ("probe already in flight") until `reset()`.
  - **The fix.** An interrupted probe now counts as a failure: the circuit re-opens,
    the recovery timer restarts, and the exception is re-raised. Releasing the slot
    without a verdict was the other option, but then, against a hanging dependency,
    every later call would become a probe and wait out the timeout in turn.
  - **Closed calls.** An interrupted call while closed is still not counted.
  - **Shared logic.** Both paths use one helper, `_record_interrupted`.

- **#4: three smaller defects.**
  - **`reset()` of a closed breaker fired `on_state_change` with `closed → closed`.**
    A hook counting or alerting on transitions saw a phantom one. The callback now
    fires only when the state changes. `reset()` still clears the failure count of
    a closed breaker; it skips only the callback, not the side effects.
  - **The recovery timeout used the wall clock.** A backward clock step after the
    circuit opened kept it open for the step plus the timeout, and a forward step
    closed it early. Elapsed time is now measured with `time.monotonic()`.
    `opened_at` is still the wall-clock `datetime`, for display.
  - **The LLM adapter's main error path was marked `# pragma: no cover`.** Every
    provider error that isn't already an `LLMCallError` goes through it. The
    pragma is gone, and a test checks that a provider `ConnectionError` comes back
    as `LLMCallError` with the original as `__cause__`.
  - **Also newly tested:** the rejection of a second call while a probe is in
    flight, which the README documented but no test covered.

### Added

- **`py.typed`.** The package already had type hints, but without this marker mypy
  and other type checkers ignored them in an installed copy.
- **PyPI metadata.** Adds Python 3.13, `Framework :: AsyncIO`, `Typing :: Typed` and
  `3 :: Only` classifiers, and Changelog and Issues links. `license` is now the SPDX
  expression `"MIT"` rather than the deprecated `{ text = ... }` table.
- **README: "Compatibility".** Lists what nodus-lang's `std:circuit_breaker` imports
  and uses, and which changes break it or other callers.

### Changed

- **README: what `[metrics]` is.** It said "Optional Prometheus metrics via the
  `[metrics]` extra", but the package exports no metrics and imports nothing from
  `prometheus-client`. The extra only installs the client for the
  `on_state_change` recipe, and the README now says so.

---

## [0.1.0] — 2026-05-30

Initial release.

### Added

- **`CircuitBreaker`** — three-state machine (`CLOSED → OPEN → HALF_OPEN`).
  Constructor: `name`, `failure_threshold` (default 3),
  `recovery_timeout_secs` (default 60), `on_state_change` callback.
  `call(fn, *args, **kwargs)` — sync call with state enforcement.
  `async_call(fn, *args, **kwargs)` — async variant.
  `reset()` — force-close the circuit.
  `state`, `failure_count`, `opened_at` properties and `name` attribute.

- **`CircuitState`** — `CLOSED`, `OPEN`, `HALF_OPEN` enum values.

- **`CircuitOpenError`** — raised when a call is rejected because the
  circuit is open (or half-open with a probe in flight). A plain exception
  with a message; it carries no extra attributes.

- **`LLMClient`** — `@runtime_checkable` structural protocol:
  `chat(messages, model=None, temperature=0.7, max_tokens=None) -> str` and
  `is_available() -> bool`.

- **`CircuitBreakerLLMClient`** — wraps any `LLMClient` with a
  `CircuitBreaker`. Constructor: `client`, keyword-only `provider` (name
  string), optional `breaker` (default: `failure_threshold=5`,
  `recovery_timeout_secs=60`). `chat(messages, model, temperature,
  max_tokens)` — delegates to client; raises `LLMCircuitOpenError` when the
  circuit is open. `call_method(name, ...)`, `is_available()`, `breaker`.

- **`LLMCallError`** — normalized provider error; a plain exception, with
  the provider's exception as `__cause__`.

*(This entry was corrected on 2026-12-05 against the 0.1.0 code, which the
current modules still match. It had given `CircuitOpenError` `name` / `state`
and `LLMCallError` `provider` / `message` / `original` attributes, and an
`LLMClient` with only `chat`.)*

- **`LLMCircuitOpenError`** — subclass of `LLMCallError` raised when
  the circuit rejects the call.

- **24 tests** across two test files (breaker, llm_adapter).

- **No required dependencies** — pure stdlib. Optional `[metrics]` extra
  for `prometheus-client`.

[0.2.0]: https://github.com/Masterplanner25/nodus-circuit-breaker/releases/tag/v0.2.0
[0.1.0]: https://pypi.org/project/nodus-circuit-breaker/0.1.0/

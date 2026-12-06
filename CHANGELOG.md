# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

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

[0.1.0]: https://pypi.org/project/nodus-circuit-breaker/0.1.0/

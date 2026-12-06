# nodus-circuit-breaker

**Three-state circuit breaker (closed → open → half-open) with async support
and an optional LLM provider adapter.**

Zero required dependencies — pure Python standard library. The package exports
no metrics itself: `on_state_change` lets you publish your own, and the
`[metrics]` extra only installs `prometheus-client` for the Prometheus recipe
below.

> **Status:** v0.1.0 — published on [PyPI](https://pypi.org/project/nodus-circuit-breaker/).

---

## Install

```bash
pip install nodus-circuit-breaker

# With optional Prometheus metrics:
pip install "nodus-circuit-breaker[metrics]"
```

---

## What it provides

| Component | Purpose |
|---|---|
| `CircuitBreaker` | Three-state machine with sync and async call wrappers |
| `CircuitState` | `CLOSED` / `OPEN` / `HALF_OPEN` enum |
| `CircuitOpenError` | Raised when the circuit rejects a call |
| `LLMClient` | Structural protocol for LLM provider clients |
| `CircuitBreakerLLMClient` | Wraps any `LLMClient` with a `CircuitBreaker` |
| `LLMCallError` / `LLMCircuitOpenError` | Normalized LLM error types |

---

## Basic usage

```python
from nodus_circuit_breaker import CircuitBreaker, CircuitOpenError

cb = CircuitBreaker(
    "my-service",
    failure_threshold=3,      # open after 3 consecutive failures
    recovery_timeout_secs=60, # wait 60s before trying half-open (whole seconds)
)

def fetch(x, y):
    return x + y

try:
    result = cb.call(fetch, 1, 2)   # fetch(1, 2) -> 3
except CircuitOpenError:
    result = None                   # fallback
```

`call()` re-raises whatever `fetch` raises; any `Exception` counts as a failure,
and a success resets the count.

### Async

```python
import asyncio

async def fetch_async(x):
    return x * 2

result = asyncio.run(cb.async_call(fetch_async, 21))   # 42
```

---

## State machine

```
CLOSED ──(failures ≥ threshold)──► OPEN
OPEN   ──(timeout elapsed)───────► HALF_OPEN
HALF_OPEN ──(success)────────────► CLOSED
HALF_OPEN ──(failure, or probe interrupted)──► OPEN
```

- **CLOSED** — normal operation; failures are counted.
- **OPEN** — all calls immediately raise `CircuitOpenError`; no upstream calls made.
- **HALF_OPEN** — one probe call allowed; success closes, failure reopens. A
  second call while the probe is in flight raises `CircuitOpenError`.

**An interrupted probe counts as a failure.** If the probe is cancelled
(`asyncio.CancelledError`, for example from a timeout in `asyncio.wait_for`) or
interrupted (`KeyboardInterrupt`, `SystemExit`), the circuit re-opens and the
recovery timer restarts. The exception is re-raised. A cancellation usually means
the dependency was too slow. If the probe slot were released without a verdict,
every later call would become a probe and wait out the same timeout. An
interrupted call while the circuit is **closed** is not counted. Through 0.1.0
an interrupted probe recorded nothing and kept the probe slot: every later call
was rejected with "probe already in flight" until `reset()` (#3).

The OPEN → HALF_OPEN move happens lazily, on the first call after the timeout,
not on a timer.

---

## State change callback

```python
def on_change(name: str, previous: str, new: str) -> None:
    print(f"{name}: {previous} → {new}")

cb = CircuitBreaker("svc", on_state_change=on_change)
```

`previous` and `new` are the state values (`"closed"`, `"open"`, `"half_open"`).
Exceptions raised by the callback are swallowed. It fires only on a real
transition: `reset()` of a breaker that is already closed fires nothing, though
it still clears the failure count. Through 0.1.0 it fired `closed → closed`
(#4).

### Prometheus integration via callback

```python
from prometheus_client import CollectorRegistry, Gauge

registry = CollectorRegistry()
cb_gauge = Gauge("cb_state", "Circuit breaker state", ["name"], registry=registry)

def prometheus_hook(name: str, prev: str, new: str) -> None:
    value = {"closed": 0, "half_open": 1, "open": 2}.get(new, -1)
    cb_gauge.labels(name=name).set(value)

cb = CircuitBreaker("my-service", on_state_change=prometheus_hook)
```

Requires `pip install "nodus-circuit-breaker[metrics]"`.

---

## LLM provider adapter

```python
from nodus_circuit_breaker import (
    CircuitBreakerLLMClient, LLMCallError, LLMCircuitOpenError,
)

class MyProvider:                       # your OpenAI/Anthropic/... wrapper
    def chat(self, messages, model=None, temperature=0.7, max_tokens=None) -> str:
        return "hi"

    def is_available(self) -> bool:
        return True

client = CircuitBreakerLLMClient(MyProvider(), provider="openai")

try:
    reply = client.chat([{"role": "user", "content": "hello"}])   # "hi"
except LLMCircuitOpenError:
    reply = "Service temporarily unavailable."
except LLMCallError:
    reply = "Provider error."
```

`LLMClient` is a `@runtime_checkable` structural protocol requiring **both**
`chat(messages, model=None, temperature=0.7, max_tokens=None)` and
`is_available()`. The constructor raises `TypeError` for a client missing either.

- `provider` is keyword-only. Without `breaker=`, a default
  `CircuitBreaker(provider, failure_threshold=5, recovery_timeout_secs=60)` is
  made; `client.breaker` returns it.
- `chat()` passes `model`, `temperature` and `max_tokens` to the client as
  keywords. `call_method(name, *args, **kwargs)` routes any other client method
  through the breaker; `is_available()` is passed straight through.
- A rejected call raises `LLMCircuitOpenError` (a subclass of both
  `CircuitOpenError` and `LLMCallError`). Any other exception from the client is
  re-raised as `LLMCallError("<provider> call failed")`, with the original as
  `__cause__`.

---

## Inspecting state

```python
cb.state          # CircuitState.CLOSED / OPEN / HALF_OPEN
cb.failure_count  # int
cb.name           # str
cb.opened_at      # datetime (UTC) of the last opening, or None
cb.reset()        # force-close the circuit
```

`opened_at` is wall-clock time, for display. The recovery timeout is measured on
the monotonic clock (`time.monotonic()`), so a system clock change (an NTP step,
a manual change) neither keeps the circuit open longer nor closes it early.
Through 0.1.0 it used the wall clock (#4).

---

## Compatibility

**nodus-lang depends on this package** without declaring it. Its
`std:circuit_breaker` module does
`from nodus_circuit_breaker.breaker import CircuitBreaker, CircuitOpenError`,
then uses:
- `CircuitBreaker(name, failure_threshold=..., recovery_timeout_secs=...)`;
- `.call()`, `.reset()` and `.state`.

If any of those changes, nothing raises: the language answers
`kind: "dependency_error"`, as if this package weren't installed. CI's
`dependents` job runs nodus-lang's binding tests against every change here.
nodus-http, nodus-sdk and claw declare it too, and nodus-llm imports
`LLMClient` from it for type checking.

**What counts as breaking:**

| Change | Effect on existing code | Kind |
|---|---|---|
| `nodus_circuit_breaker.breaker` moved or renamed (even with the names still exported from the top level) | nodus-lang's import fails, and `std:circuit_breaker` reports the package missing | Breaking |
| `CircuitBreaker` constructor arguments, `call`, `async_call`, `reset`, `state`, `CircuitOpenError` or `CircuitState` renamed or changed | Callers break; nodus-lang silently | Breaking |
| When the breaker opens, half-opens or closes (thresholds, timing, what counts as a failure) | Calls that went through are rejected, or the reverse | Breaking (behaviour) |
| `LLMClient` gains a required method, or `CircuitBreakerLLMClient` calls a new one | Existing clients stop satisfying it | Breaking |
| New optional argument, callback or method | None | Compatible |

Before 1.0, a compatible change takes a patch release and a breaking change a
minor release (0.x → 0.x+1). A breaking change's CHANGELOG entry opens by saying
what breaks.

---

## Design

- **No required dependencies.** Core breaker and LLM adapter are pure stdlib.
  The `[metrics]` extra installs `prometheus-client` and nothing else. No code
  here imports it; it's for the `on_state_change` recipe.
- **Thread-safe.** State transitions use `threading.Lock`.
- **Callback-driven observability.** `on_state_change` decouples metrics from
  the breaker itself.

---

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -q
```

---

## License

MIT — see [LICENSE](LICENSE).

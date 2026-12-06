"""#4: reset() of a closed breaker fires no callback; the LLM adapter's provider
error path is tested; the recovery timeout uses the monotonic clock."""
from datetime import datetime, timedelta, timezone

import pytest

from nodus_circuit_breaker import (
    CircuitBreaker, CircuitBreakerLLMClient, CircuitOpenError, CircuitState,
)
from nodus_circuit_breaker.llm import LLMCallError


# ── 1. no callback without a transition ───────────────────────────────────────

def test_reset_of_a_closed_breaker_fires_nothing():
    events = []
    b = CircuitBreaker("svc", on_state_change=lambda n, p, s: events.append((p, s)))
    b.reset()
    # Through 0.1.0: [("closed", "closed")].
    assert events == []


def test_reset_of_a_closed_breaker_still_clears_its_failure_count():
    b = CircuitBreaker("svc", failure_threshold=3)
    for _ in range(2):
        with pytest.raises(ZeroDivisionError):
            b.call(lambda: 1 / 0)
    assert b.failure_count == 2
    b.reset()
    assert (b.state, b.failure_count) == (CircuitState.CLOSED, 0)


def test_reset_of_an_open_breaker_fires_once():
    events = []
    b = CircuitBreaker("svc", failure_threshold=1,
                       on_state_change=lambda n, p, s: events.append((p, s)))
    with pytest.raises(ZeroDivisionError):
        b.call(lambda: 1 / 0)
    b.reset()
    assert events == [("closed", "open"), ("open", "closed")]


# ── 2. the LLM adapter's provider-error path ──────────────────────────────────

class _Client:
    def __init__(self, error):
        self.error = error

    def chat(self, messages, model=None, temperature=0.7, max_tokens=None):
        raise self.error

    def is_available(self):
        return True


def test_a_provider_error_comes_back_as_llm_call_error_with_its_cause():
    original = ConnectionError("provider down")
    client = CircuitBreakerLLMClient(_Client(original), provider="p")
    with pytest.raises(LLMCallError, match="p call failed") as info:
        client.chat([{"role": "user", "content": "hi"}])
    assert info.value.__cause__ is original
    assert client.breaker.failure_count == 1          # and the breaker counted it


def test_an_llm_call_error_from_the_provider_passes_through_unchanged():
    original = LLMCallError("already normalised")
    client = CircuitBreakerLLMClient(_Client(original), provider="p")
    with pytest.raises(LLMCallError) as info:
        client.chat([])
    assert info.value is original


async def test_a_second_call_during_the_probe_is_rejected():
    # Documented in the README, and uncovered until now.
    import asyncio

    b = CircuitBreaker("svc", failure_threshold=1, recovery_timeout_secs=0)
    with pytest.raises(ZeroDivisionError):
        b.call(lambda: 1 / 0)
    release = asyncio.Event()

    async def probe():
        await release.wait()
        return "probed"

    task = asyncio.ensure_future(b.async_call(probe))
    await asyncio.sleep(0.01)
    with pytest.raises(CircuitOpenError, match="probe already in flight"):
        b.call(lambda: "second")
    release.set()
    assert await task == "probed"
    assert b.state is CircuitState.CLOSED


# ── 3. the recovery timeout uses the monotonic clock ──────────────────────────

class _Clocks(CircuitBreaker):
    """A breaker whose wall clock and monotonic clock are set by the test."""

    def __init__(self, *args, **kwargs):
        self.wall = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        self.mono = 1000.0
        super().__init__(*args, **kwargs)

    def _now(self):
        return self.wall

    def _monotonic(self):
        return self.mono


def _opened_with_clocks(recovery_timeout_secs=1):
    b = _Clocks("svc", failure_threshold=1, recovery_timeout_secs=recovery_timeout_secs)
    with pytest.raises(ZeroDivisionError):
        b.call(lambda: 1 / 0)
    return b


def test_a_wall_clock_step_back_does_not_keep_the_circuit_open():
    b = _opened_with_clocks()
    b.wall -= timedelta(hours=1)        # NTP correction / manual change
    b.mono += 1.5                       # 1.5 s actually passed
    # Through 0.1.0: still open, for the hour plus the timeout.
    assert b.call(lambda: "ok") == "ok"
    assert b.state is CircuitState.CLOSED


def test_a_wall_clock_step_forward_does_not_close_the_circuit_early():
    b = _opened_with_clocks()
    b.wall += timedelta(hours=1)
    b.mono += 0.1                       # only 0.1 s actually passed
    with pytest.raises(CircuitOpenError, match="is open"):
        b.call(lambda: "ok")


def test_opened_at_is_still_the_wall_clock_time():
    b = _opened_with_clocks()
    assert b.opened_at == datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    b.reset()
    assert b.opened_at is None

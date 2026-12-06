"""#3: an interrupted half-open probe re-opens the circuit instead of leaving
the probe slot taken forever."""
import asyncio

import pytest

from nodus_circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState


def _opened(recovery_timeout_secs=0, **kwargs):
    """A breaker that has just opened; with a 0 s timeout the next call probes."""
    b = CircuitBreaker("svc", failure_threshold=1, recovery_timeout_secs=recovery_timeout_secs, **kwargs)
    with pytest.raises(ZeroDivisionError):
        b.call(lambda: 1 / 0)
    assert b.state is CircuitState.OPEN
    return b


async def _hang():
    await asyncio.sleep(10)


async def test_a_cancelled_async_probe_reopens_the_circuit():
    b = _opened()
    task = asyncio.ensure_future(b.async_call(_hang))
    await asyncio.sleep(0.01)
    assert b.state is CircuitState.HALF_OPEN
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # Through 0.1.0: HALF_OPEN, and every later call "probe already in flight".
    assert b.state is CircuitState.OPEN
    assert b.call(lambda: "ok") == "ok"          # the next call probes, and closes it
    assert b.state is CircuitState.CLOSED


async def test_a_probe_that_times_out_in_wait_for_reopens_the_circuit():
    b = _opened()
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(b.async_call(_hang), timeout=0.01)
    assert b.state is CircuitState.OPEN


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
def test_an_interrupted_sync_probe_reopens_the_circuit(interrupt):
    b = _opened()

    def probe():
        raise interrupt

    with pytest.raises(interrupt):
        b.call(probe)
    assert b.state is CircuitState.OPEN
    assert b.call(lambda: "ok") == "ok"
    assert b.state is CircuitState.CLOSED


def test_an_interrupted_probe_restarts_the_recovery_timer():
    b = _opened(recovery_timeout_secs=0)
    first_opened_at = b.opened_at

    def probe():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        b.call(probe)
    assert b.opened_at >= first_opened_at        # re-opened just now
    b.recovery_timeout_secs = 60
    # Within the new timeout the call is rejected as open, not "probe in flight".
    with pytest.raises(CircuitOpenError, match="is open"):
        b.call(lambda: "ok")


def test_the_interrupted_probe_is_reported_as_half_open_to_open():
    seen = []
    b = _opened(on_state_change=lambda name, prev, new: seen.append((prev, new)))
    seen.clear()

    def probe():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        b.call(probe)
    assert seen == [("open", "half_open"), ("half_open", "open")]


def test_an_interrupted_call_while_closed_is_not_counted():
    b = CircuitBreaker("svc", failure_threshold=1, recovery_timeout_secs=60)

    def interrupted():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        b.call(interrupted)
    assert (b.state, b.failure_count) == (CircuitState.CLOSED, 0)
    assert b.call(lambda: "ok") == "ok"


async def test_a_cancelled_call_while_closed_is_not_counted():
    b = CircuitBreaker("svc", failure_threshold=1, recovery_timeout_secs=60)
    task = asyncio.ensure_future(b.async_call(_hang))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (b.state, b.failure_count) == (CircuitState.CLOSED, 0)

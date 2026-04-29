from pathlib import Path

from ynab_agent.rate_limit import YnabRateLimiter


def test_rate_limiter_persists_successful_request(tmp_path: Path) -> None:
    state_path = tmp_path / "rate-limit.json"
    limiter = YnabRateLimiter(max_requests=2, reserve_requests=0, state_path=state_path)

    result = limiter.run(lambda: "ok")

    assert result == "ok"
    assert state_path.exists()
    assert len(limiter._active_timestamps()) == 1


def test_rate_limiter_ignores_expired_requests(tmp_path: Path) -> None:
    state_path = tmp_path / "rate-limit.json"
    state_path.write_text("[-1]")
    limiter = YnabRateLimiter(max_requests=2, reserve_requests=0, state_path=state_path)

    limiter.wait_for_slot()

    assert len(limiter._active_timestamps()) == 1


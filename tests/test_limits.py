"""Les essais d'une adresse : comptés sur une fenêtre glissante, sans parcourir ceux des autres."""
import pytest
from fastapi import HTTPException

from yah import limits


@pytest.fixture
def clock(monkeypatch):
    at = [1000.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: at[0])
    return at


def test_only_the_address_that_insists_waits(clock):
    tries = limits.Tries(2, 6, 60.0)
    for _ in range(2):
        assert not tries.is_over("192.0.2.1")
        tries.count("192.0.2.1")
    assert tries.is_over("192.0.2.1") and not tries.is_over("192.0.2.2")
    with pytest.raises(HTTPException):
        tries.count("192.0.2.1")
    clock[0] += 61
    assert not tries.is_over("192.0.2.1")
    tries.count("192.0.2.1")


def test_a_forgiven_try_does_not_count(clock):
    tries = limits.Tries(1, 3, 60.0)
    tries.count("192.0.2.1")
    tries.forgive("192.0.2.1")
    tries.count("192.0.2.1")


def test_a_network_counts_as_one_address(clock):
    tries = limits.Tries(1, 3, 60.0)
    tries.count("2001:db8:0:1::1")
    assert tries.is_over("2001:db8:0:1::2") and not tries.is_over("2001:db8:0:2::1")


def test_gone_addresses_are_forgotten_once_per_window(clock):
    tries = limits.Tries(5, 15, 60.0)
    for last in range(100):
        tries.count(f"192.0.2.{last}")
    clock[0] += 30
    tries.count("198.51.100.1")
    assert len(tries.seen) == 101
    clock[0] += 31
    tries.count("198.51.100.1")
    assert list(tries.seen) == ["198.51.100.1"]

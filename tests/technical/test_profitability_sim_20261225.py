"""The research simulator's fills on hand-made quotes (research/profitability/sim.py). Arithmetic only: no market result comes from these prices."""
import pytest

np = pytest.importorskip("numpy")
from research.profitability.sim import exit_  # noqa: E402

T = np.arange(0., 20.)
END = (18., "END_OF_DAY")


def out(px, d=1, stop=15, target=20, lock=(15, 10)):
    j, x, why = exit_(T, np.array(px + [px[-1]] * (20 - len(px)), float), d, 0, 100., stop, target, lock, END)
    return j, float(x), why


def test_a_stop_fills_at_the_first_quote_past_it():
    assert out([100, 90, 83, 82]) == (2, 83., "STOP")


def test_a_target_fills_at_its_own_price():
    assert out([100, 110, 125]) == (2, 120., "TARGET")


def test_the_lock_closes_one_second_after_the_price_is_back():
    assert out([100, 116, 109, 108]) == (3, 108., "PROFIT_LOCK")


def test_a_stop_during_the_lock_delay_comes_first():
    assert out([100, 116, 109, 80]) == (3, 80., "STOP")


def test_a_sell_is_the_mirror():
    assert out([100, 110, 117], d=-1) == (2, 117., "STOP")


def test_the_clock_closes_what_nothing_else_did():
    assert out([100, 101]) == (19, 101., "END_OF_DAY")

import math
import os

import pytest

from hunt.calibration import CalibrationStore
from hunt.proximity import RSSI_AT_1M, PATH_LOSS_EXPONENT, IN_RANGE_RSSI


def make_store(tmp_path):
    return CalibrationStore(path=os.path.join(tmp_path, "calibration.json"))


def test_uncalibrated_node_uses_proximity_defaults(tmp_path):
    cal = make_store(tmp_path)
    assert cal.model_for("A") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)
    # the default in-range distance (implied by today's IN_RANGE_RSSI under
    # the default model) should round-trip back to that same rssi
    assert cal.in_range_rssi_for("A") == pytest.approx(IN_RANGE_RSSI)


def test_single_sample_solves_for_rssi_at_1m_with_default_exponent(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=10, rssi=-55)

    rssi_at_1m, path_loss_exponent = cal.model_for("A")
    assert path_loss_exponent == PATH_LOSS_EXPONENT
    # rssi = rssi_at_1m - 10*n*log10(d)  =>  rssi_at_1m = rssi + 10*n*log10(d)
    expected = -55 + 10 * PATH_LOSS_EXPONENT * math.log10(10)
    assert rssi_at_1m == pytest.approx(expected)


def test_two_distinct_samples_fit_the_exact_line_through_them(tmp_path):
    cal = make_store(tmp_path)
    # rssi_at_1m=-30, n=2 -> rssi(5m) ~ -30 - 20*log10(5) ~= -43.98
    #                        rssi(20m) ~ -30 - 20*log10(20) ~= -56.02
    cal.add_sample("A", distance_m=5, rssi=-30 - 20 * math.log10(5))
    cal.add_sample("A", distance_m=20, rssi=-30 - 20 * math.log10(20))

    rssi_at_1m, path_loss_exponent = cal.model_for("A")
    assert rssi_at_1m == pytest.approx(-30)
    assert path_loss_exponent == pytest.approx(2)


def test_same_distance_samples_fall_back_to_single_sample_math(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=10, rssi=-50)
    cal.add_sample("A", distance_m=10, rssi=-54)

    rssi_at_1m, path_loss_exponent = cal.model_for("A")
    assert path_loss_exponent == PATH_LOSS_EXPONENT
    expected = -52 + 10 * PATH_LOSS_EXPONENT * math.log10(10)  # mean rssi
    assert rssi_at_1m == pytest.approx(expected)


def test_nodes_are_independent(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=10, rssi=-55)

    assert cal.model_for("B") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)


def test_set_in_range_distance_changes_in_range_rssi(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=5, rssi=-30 - 20 * math.log10(5))
    cal.add_sample("A", distance_m=20, rssi=-30 - 20 * math.log10(20))

    cal.set_in_range_distance("A", 2)
    expected = -30 - 20 * math.log10(2)
    assert cal.in_range_rssi_for("A") == pytest.approx(expected)


def test_reset_clears_node_back_to_defaults(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=10, rssi=-55)
    cal.set_in_range_distance("A", 2)

    cal.reset("A")

    assert cal.model_for("A") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)
    view = cal.view("A")
    assert view["calibrated"] is False
    assert view["samples"] == []


def test_view_reports_calibrated_flag_and_samples(tmp_path):
    cal = make_store(tmp_path)
    assert cal.view("A")["calibrated"] is False

    cal.add_sample("A", distance_m=10, rssi=-55)
    view = cal.view("A")
    assert view["calibrated"] is True
    assert view["samples"] == [{"distance_m": 10, "rssi": -55}]


def test_persists_to_disk_across_instances(tmp_path):
    path = os.path.join(tmp_path, "calibration.json")
    cal = CalibrationStore(path=path)
    cal.add_sample("A", distance_m=10, rssi=-55)
    cal.set_in_range_distance("A", 3)

    reloaded = CalibrationStore(path=path)
    assert reloaded.view("A")["samples"] == [{"distance_m": 10, "rssi": -55}]
    assert reloaded.view("A")["in_range_distance_m"] == 3

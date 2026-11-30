import math
import os

import pytest

from hunt.calibration import CalibrationStore
from hunt.proximity import RSSI_AT_1M, PATH_LOSS_EXPONENT, DEFAULT_BANDS


def make_store(tmp_path):
    return CalibrationStore(path=os.path.join(tmp_path, "calibration.json"))


def test_uncalibrated_node_uses_proximity_defaults(tmp_path):
    cal = make_store(tmp_path)
    assert cal.model_for("A") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)
    assert cal.bands_for("A") == DEFAULT_BANDS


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
    cal.set_bands("A", {"at_node": -10, "hot": -20, "warm": -30, "cool": -40})

    assert cal.model_for("B") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)
    assert cal.bands_for("B") == DEFAULT_BANDS


def test_set_bands_stores_the_captured_cutoffs(tmp_path):
    cal = make_store(tmp_path)
    bands = {"at_node": -25, "hot": -40, "warm": -55, "cool": -70}
    cal.set_bands("A", bands)

    assert cal.bands_for("A") == bands


def test_set_bands_rejects_out_of_order_capture(tmp_path):
    cal = make_store(tmp_path)
    # "warm" is stronger than "hot" -- walker didn't move far enough
    bad_bands = {"at_node": -25, "hot": -40, "warm": -35, "cool": -70}

    with pytest.raises(ValueError):
        cal.set_bands("A", bad_bands)

    # the rejected attempt must not have partially applied
    assert cal.bands_for("A") == DEFAULT_BANDS


def test_reset_clears_node_back_to_defaults(tmp_path):
    cal = make_store(tmp_path)
    cal.add_sample("A", distance_m=10, rssi=-55)
    cal.set_bands("A", {"at_node": -25, "hot": -40, "warm": -55, "cool": -70})

    cal.reset("A")

    assert cal.model_for("A") == (RSSI_AT_1M, PATH_LOSS_EXPONENT)
    view = cal.view("A")
    assert view["calibrated"] is False
    assert view["samples"] == []
    assert view["bands"] == DEFAULT_BANDS


def test_view_reports_calibrated_flag_and_samples(tmp_path):
    cal = make_store(tmp_path)
    assert cal.view("A")["calibrated"] is False

    cal.add_sample("A", distance_m=10, rssi=-55)
    view = cal.view("A")
    assert view["calibrated"] is True
    assert view["samples"] == [{"distance_m": 10, "rssi": -55}]
    assert view["bands"] == DEFAULT_BANDS


def test_view_reports_calibrated_when_only_bands_are_set(tmp_path):
    cal = make_store(tmp_path)
    cal.set_bands("A", {"at_node": -25, "hot": -40, "warm": -55, "cool": -70})

    view = cal.view("A")
    assert view["calibrated"] is True
    assert view["samples"] == []


def test_persists_to_disk_across_instances(tmp_path):
    path = os.path.join(tmp_path, "calibration.json")
    cal = CalibrationStore(path=path)
    cal.add_sample("A", distance_m=10, rssi=-55)
    bands = {"at_node": -25, "hot": -40, "warm": -55, "cool": -70}
    cal.set_bands("A", bands)

    reloaded = CalibrationStore(path=path)
    assert reloaded.view("A")["samples"] == [{"distance_m": 10, "rssi": -55}]
    assert reloaded.bands_for("A") == bands

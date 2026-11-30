import time

from hunt.challenges.dist_threshold import DistThreshold

MAC = "aa:bb:cc:dd:ee:ff"
RSSI = -50  # DEFAULT_BANDS -> "warm"; the shifted bands below -> "at node"
NOW = 1000.0


class FakeStore:
    """Just enough of GameStore for DistThreshold._reading()."""

    def __init__(self, mac, rssi):
        self._mac = mac
        self._rssi = rssi

    def get_team(self, token):
        return {"name": "team", "mac": self._mac}

    def get_readings(self, node):
        return {self._mac: {"rssi": self._rssi, "received_at": NOW}}


class FakeCalibration:
    """Just enough of CalibrationStore.view() for DistThreshold."""

    def __init__(self, bands):
        self._bands = bands

    def view(self, node):
        return {"calibrated": True, "bands": self._bands,
                "rssi_at_1m": -30, "path_loss_exponent": 2, "samples": []}


def make(calibration=None):
    return DistThreshold({}, "B", FakeStore(MAC, RSSI), calibration=calibration)


def test_without_calibration_uses_proximity_defaults():
    game = make()
    result = game.start("t1", now=NOW)
    assert result["level"] == "warm"


def test_calibration_changes_the_reported_level_for_the_same_raw_rssi():
    # shifted far weaker than the real defaults -- the same -50 dBm reading
    # now reads as "at node" instead of "warm"
    shifted_bands = {"at_node": -70, "hot": -85, "warm": -100, "cool": -115}
    game = make(calibration=FakeCalibration(shifted_bands))

    result = game.start("t1", now=NOW)
    assert result["level"] == "at node"


def test_calibration_is_looked_up_fresh_on_every_call_not_cached():
    cal = FakeCalibration({"at_node": -30, "hot": -45, "warm": -60, "cool": -75})
    game = make(calibration=cal)
    assert game.start("t1", now=NOW)["level"] == "warm"

    # admin recalibrates mid-game -- next call should see the new bands
    cal._bands = {"at_node": -10, "hot": -20, "warm": -30, "cool": -40}
    assert game.start("t1", now=NOW + 1)["level"] == "cold"

"""
End-to-end check of the admin calibration routes through the real Flask
routes, with no Pi and no ESP32: tests/fake.leases maps 127.0.0.1 (the
test client's IP) to a fake MAC so POST /api/team works.
"""
import os

import pytest

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEAM_MAC = "aa:bb:cc:dd:ee:ff"  # matches tests/fake.leases


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LEASES_PATH", os.path.join(SERVER_DIR, "tests", "fake.leases"))
    # isolate calibration.json per test -- the default path is relative to
    # cwd (same convention as config.json), which would otherwise write
    # into the real server/ directory and leak state between test runs
    monkeypatch.setenv("CALIBRATION_PATH", os.path.join(tmp_path, "calibration.json"))
    monkeypatch.chdir(SERVER_DIR)  # load_config() reads config.json from cwd
    from app import create_app

    app = create_app()
    app.testing = True
    return app


def register(app, name):
    c = app.test_client()
    r = c.post("/api/team", json={"name": name})
    assert r.status_code == 200, r.get_json()
    return c


def report(app, node, mac, rssi):
    c = app.test_client()
    r = c.post("/api/report", json={"node": node, "readings": {mac: {"rssi": rssi, "n": 5}}})
    assert r.status_code == 200, r.get_json()


def test_capture_sample_uses_live_rssi_not_a_typed_value(client):
    register(client, "team0")
    report(client, "A", TEAM_MAC, rssi=-55)

    c = client.test_client()
    r = c.post("/admin/A/calibrate/sample", json={"mac": TEAM_MAC, "distance_m": 10})
    assert r.status_code == 200, r.get_json()

    body = r.get_json()
    assert body["calibrated"] is True
    assert body["samples"] == [{"distance_m": 10, "rssi": -55}]


def test_capture_sample_without_a_live_reading_is_404(client):
    register(client, "team0")

    c = client.test_client()
    r = c.post("/admin/A/calibrate/sample", json={"mac": TEAM_MAC, "distance_m": 10})
    assert r.status_code == 404
    assert r.get_json() == {"error": "no_signal"}


def test_capture_sample_rejects_bad_distance(client):
    register(client, "team0")
    report(client, "A", TEAM_MAC, rssi=-55)

    c = client.test_client()
    r = c.post("/admin/A/calibrate/sample", json={"mac": TEAM_MAC, "distance_m": -5})
    assert r.status_code == 400
    assert r.get_json() == {"error": "bad_distance"}


def test_set_bands_stores_the_captured_cutoffs(client):
    c = client.test_client()
    bands = {"at_node": -25, "hot": -40, "warm": -55, "cool": -70}
    r = c.post("/admin/A/calibrate/bands", json=bands)
    assert r.status_code == 200, r.get_json()

    body = r.get_json()
    assert body["calibrated"] is True
    assert body["bands"] == bands


def test_set_bands_rejects_non_numeric_values(client):
    c = client.test_client()
    r = c.post("/admin/A/calibrate/bands", json={"at_node": -25, "hot": "warm?", "warm": -55, "cool": -70})
    assert r.status_code == 400
    assert r.get_json() == {"error": "bad_bands"}


def test_set_bands_rejects_out_of_order_capture(client):
    c = client.test_client()
    # "warm" is stronger than "hot" -- the walk wasn't far enough apart
    bad_bands = {"at_node": -25, "hot": -40, "warm": -35, "cool": -70}
    r = c.post("/admin/A/calibrate/bands", json=bad_bands)
    assert r.status_code == 400
    assert r.get_json()["error"] == "bad_order"


def test_reset_clears_calibration(client):
    register(client, "team0")
    report(client, "A", TEAM_MAC, rssi=-55)

    c = client.test_client()
    c.post("/admin/A/calibrate/sample", json={"mac": TEAM_MAC, "distance_m": 10})

    r = c.post("/admin/A/calibrate/reset")
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["calibrated"] is False
    assert body["samples"] == []


def test_admin_status_includes_calibration_for_every_node(client):
    register(client, "team0")
    report(client, "A", TEAM_MAC, rssi=-55)

    c = client.test_client()
    c.post("/admin/A/calibrate/sample", json={"mac": TEAM_MAC, "distance_m": 10})

    status = c.get("/admin/status").get_json()
    assert set(status["calibration"].keys()) == {"A", "B", "C"}
    assert status["calibration"]["A"]["calibrated"] is True
    assert status["calibration"]["B"]["calibrated"] is False

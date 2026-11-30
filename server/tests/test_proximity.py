from hunt.proximity import describe, rssi_to_meters, RSSI_AT_1M, PATH_LOSS_EXPONENT, DEFAULT_BANDS, STALE_AFTER_S


def test_no_reading_is_no_signal():
    assert describe(None) == {"status": "no_signal"}


def test_stale_reading_is_no_signal():
    reading = {"rssi": -40, "received_at": 0}
    assert describe(reading, now=STALE_AFTER_S + 1) == {"status": "no_signal"}


def test_default_model_matches_module_constants():
    reading = {"rssi": -40, "received_at": 100}
    result = describe(reading, now=100)

    assert result["status"] == "ok"
    assert result["meters"] == round(rssi_to_meters(-40, RSSI_AT_1M, PATH_LOSS_EXPONENT))
    assert result["level"] == "hot"
    assert result["in_range"] == (-40 > DEFAULT_BANDS["hot"])


def test_model_override_changes_meters_level_and_in_range():
    reading = {"rssi": -40, "received_at": 100}

    default = describe(reading, now=100)
    calibrated = describe(
        reading,
        model={
            "rssi_at_1m": -30,
            "path_loss_exponent": 4,
            "bands": {"at_node": -20, "hot": -35, "warm": -60, "cool": -75},
        },
        now=100,
    )

    # a steeper path-loss exponent means the same rssi maps to a shorter
    # distance than the default model would give
    assert calibrated["meters"] < default["meters"]
    # -40 is weaker than the calibrated hot cutoff of -35 -- drops to warm
    assert calibrated["level"] == "warm"
    assert calibrated["in_range"] is False


def test_at_node_is_the_closest_band():
    reading = {"rssi": -10, "received_at": 100}
    assert describe(reading, now=100)["level"] == "at node"


def test_cold_is_below_every_band():
    reading = {"rssi": -90, "received_at": 100}
    result = describe(reading, now=100)
    assert result["level"] == "cold"
    assert result["in_range"] is False

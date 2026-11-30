import time

# NOTE: numbers to be recalibrated when testing with hardware
RSSI_AT_1M = -30 # threshold to bieing close to a node, made into meters
STALE_AFTER_S = 15 # after this amount of time, singal reported as lost
PATH_LOSS_EXPONENT = 2 # apparently this varies depending if you are in or outdoors

# Band order, closest to farthest. A reading is "hot" (and so on) if its
# rssi is still stronger than that band's cutoff. "in_range" (close enough
# to press "I'm here!") is rssi > BANDS["hot"] -- i.e. hot or at_node.
BAND_ORDER = ["at_node", "hot", "warm", "cool"]
DEFAULT_BANDS = {"at_node": -30, "hot": -45, "warm": -60, "cool": -75}

def rssi_to_meters(rssi, rssi_at_1m=RSSI_AT_1M, path_loss_exponent=PATH_LOSS_EXPONENT):
    return 10 ** ((rssi_at_1m - rssi) / (10 * path_loss_exponent)) # got this formula from google :D

def describe(reading, model = None, now = None):
    # reading is {"rssi", "n", "received_at"} from state.py, or None"""
    # model is an optional {"rssi_at_1m", "path_loss_exponent", "bands"}
    # override (e.g. a per-node fit/calibration from hunt.calibration) --
    # falls back to the module defaults above when not given.
    if now is None:
        now = time.time()

    if reading is None or now - reading["received_at"] > STALE_AFTER_S:
        return {"status": "no_signal"}

    rssi_at_1m = model["rssi_at_1m"] if model else RSSI_AT_1M
    path_loss_exponent = model["path_loss_exponent"] if model else PATH_LOSS_EXPONENT
    bands = model["bands"] if model else DEFAULT_BANDS

    rssi = reading["rssi"]
    level = "cold"
    for band in BAND_ORDER:
        if rssi > bands[band]:
            level = {"at_node": "at node"}.get(band, band)
            break

    return {
        "status": "ok",
        "level": level,
        "meters": round(rssi_to_meters(rssi, rssi_at_1m, path_loss_exponent)),
        "rssi": round(rssi),   # remove this later
        "in_range": rssi > bands["hot"],
    }
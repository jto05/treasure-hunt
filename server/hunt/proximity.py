import time

# NOTE: numbers to be recalibrated when testing with hardware
RSSI_AT_1M = -30 # threshold to bieing close to a node, made into meters
STALE_AFTER_S = 15 # after this amount of time, singal reported as lost
PATH_LOSS_EXPONENT = 2 # apparently this varies depending if you are in or outdoors
IN_RANGE_RSSI = -45 # needs to be calibrated when testing

def rssi_to_meters(rssi, rssi_at_1m=RSSI_AT_1M, path_loss_exponent=PATH_LOSS_EXPONENT):
    return 10 ** ((rssi_at_1m - rssi) / (10 * path_loss_exponent)) # got this formula from google :D

def describe(reading, model = None, now = None):
    # reading is {"rssi", "n", "received_at"} from state.py, or None"""
    # model is an optional {"rssi_at_1m", "path_loss_exponent", "in_range_rssi"}
    # override (e.g. a per-node fit from hunt.calibration) -- falls back to
    # the module defaults above when not given.
    if now is None:
        now = time.time()

    if reading is None or now - reading["received_at"] > STALE_AFTER_S:
        return {"status": "no_signal"}

    rssi_at_1m = model["rssi_at_1m"] if model else RSSI_AT_1M
    path_loss_exponent = model["path_loss_exponent"] if model else PATH_LOSS_EXPONENT
    in_range_rssi = model["in_range_rssi"] if model else IN_RANGE_RSSI

    rssi = reading["rssi"]
    if rssi > -30:
        level = "at node"
    elif rssi > -45:
        level = "hot"
    elif rssi > -60:
        level = "warm"
    elif rssi > -75:
        level = "cool"
    else:
        level = "cold"

    return {
        "status": "ok",
        "level": level,
        "meters": round(rssi_to_meters(rssi, rssi_at_1m, path_loss_exponent)),
        "rssi": round(rssi),   # remove this later
        "in_range": rssi > in_range_rssi,
    }
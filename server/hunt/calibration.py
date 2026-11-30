import json
import math
import os
import threading

from .proximity import RSSI_AT_1M, PATH_LOSS_EXPONENT, BAND_ORDER, DEFAULT_BANDS


class CalibrationStore:
    """
    Per-node RSSI calibration. Same shape as hunt.state.GameStore: one
    lock, atomic save-on-every-change. Two independent, optional knobs
    per node:

    - "bands": {"at_node", "hot", "warm", "cool"} RSSI cutoffs, captured
      directly from a guided walk (hunt.proximity.describe's level/
      in_range). No distance measuring involved.
    - "samples": [{"distance_m", "rssi"}, ...] -- optional, improves the
      "meters" estimate via a fitted rssi-vs-log(distance) curve.
    """

    def __init__(self, path="calibration.json"):
        self._path = path
        self._lock = threading.Lock()
        self._nodes = {}
        self._load()

    # ---- persistence -----------------------------------------------

    def _load(self):
        if not os.path.exists(self._path):
            return
        with open(self._path) as f:
            self._nodes = json.load(f)

    def _save(self):
        tmp_path = self._path + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(self._nodes, f)
        os.replace(tmp_path, self._path)

    # ---- mutation -----------------------------------------------------

    def add_sample(self, node, distance_m, rssi):
        with self._lock:
            entry = self._nodes.setdefault(node, {"samples": [], "bands": None})
            entry["samples"].append({"distance_m": distance_m, "rssi": rssi})
            self._save()

    def set_bands(self, node, bands):
        """
        bands: {"at_node", "hot", "warm", "cool"} RSSI cutoffs, captured
        one per guided-walk step. Must be strictly descending (closest
        band strongest) or this raises ValueError -- the walk wasn't far
        enough apart between two consecutive steps.
        """
        for warmer, colder in zip(BAND_ORDER, BAND_ORDER[1:]):
            if bands[warmer] <= bands[colder]:
                raise ValueError(
                    f"'{colder}' ({bands[colder]} dBm) must be weaker than "
                    f"'{warmer}' ({bands[warmer]} dBm) -- walk further apart "
                    "between those two steps and recapture."
                )

        with self._lock:
            entry = self._nodes.setdefault(node, {"samples": [], "bands": None})
            entry["bands"] = dict(bands)
            self._save()

    def reset(self, node):
        with self._lock:
            self._nodes.pop(node, None)
            self._save()

    # ---- reading --------------------------------------------------------

    def model_for(self, node):
        """(rssi_at_1m, path_loss_exponent) best-fit curve for this node."""
        with self._lock:
            samples = self._nodes.get(node, {}).get("samples", [])
        return self._fit(samples)

    def bands_for(self, node):
        with self._lock:
            bands = self._nodes.get(node, {}).get("bands")
        return dict(bands) if bands else dict(DEFAULT_BANDS)

    def view(self, node):
        with self._lock:
            entry = self._nodes.get(node, {})
            samples = list(entry.get("samples", []))
            bands = entry.get("bands")

        rssi_at_1m, path_loss_exponent = self._fit(samples)
        return {
            "calibrated": len(samples) > 0 or bands is not None,
            "rssi_at_1m": rssi_at_1m,
            "path_loss_exponent": path_loss_exponent,
            "bands": dict(bands) if bands else dict(DEFAULT_BANDS),
            "samples": samples,
        }

    # ---- curve fitting --------------------------------------------------

    def _fit(self, samples):
        if not samples:
            return RSSI_AT_1M, PATH_LOSS_EXPONENT

        xs = [math.log10(s["distance_m"]) for s in samples]
        ys = [s["rssi"] for s in samples]

        x_mean = sum(xs) / len(xs)
        y_mean = sum(ys) / len(ys)
        denominator = sum((x - x_mean) ** 2 for x in xs)

        if denominator == 0:
            # every sample at (effectively) the same distance -- one
            # equation, one unknown: solve for rssi_at_1m with the
            # default exponent, same as a single-sample fit.
            rssi_at_1m = y_mean + 10 * PATH_LOSS_EXPONENT * x_mean
            return rssi_at_1m, PATH_LOSS_EXPONENT

        slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denominator
        intercept = y_mean - slope * x_mean

        # rssi = rssi_at_1m - 10*n*log10(d)  <=>  rssi = intercept + slope*log10(d)
        return intercept, -slope / 10

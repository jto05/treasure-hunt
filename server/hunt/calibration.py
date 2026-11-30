import json
import math
import os
import threading

from .proximity import RSSI_AT_1M, PATH_LOSS_EXPONENT, IN_RANGE_RSSI, rssi_to_meters

# Distance implied by today's hardcoded IN_RANGE_RSSI under the default
# model -- used as the in-range distance until an admin sets one
# explicitly, so uncalibrated behavior matches what describe() has always
# done.
DEFAULT_IN_RANGE_DISTANCE_M = rssi_to_meters(IN_RANGE_RSSI, RSSI_AT_1M, PATH_LOSS_EXPONENT)


class CalibrationStore:
    """
    Per-node RSSI-to-distance calibration, fit from admin-captured
    (distance_m, rssi) samples. Same shape as hunt.state.GameStore: one
    lock, atomic save-on-every-change.

    node -> {"samples": [{"distance_m", "rssi"}, ...], "in_range_distance_m": float|None}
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
            entry = self._nodes.setdefault(node, {"samples": [], "in_range_distance_m": None})
            entry["samples"].append({"distance_m": distance_m, "rssi": rssi})
            self._save()

    def set_in_range_distance(self, node, distance_m):
        with self._lock:
            entry = self._nodes.setdefault(node, {"samples": [], "in_range_distance_m": None})
            entry["in_range_distance_m"] = distance_m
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

    def in_range_rssi_for(self, node):
        with self._lock:
            in_range_distance_m = self._nodes.get(node, {}).get("in_range_distance_m")
        if in_range_distance_m is None:
            in_range_distance_m = DEFAULT_IN_RANGE_DISTANCE_M

        rssi_at_1m, path_loss_exponent = self.model_for(node)
        return rssi_at_1m - 10 * path_loss_exponent * math.log10(in_range_distance_m)

    def view(self, node):
        with self._lock:
            entry = self._nodes.get(node, {})
            samples = list(entry.get("samples", []))

        rssi_at_1m, path_loss_exponent = self._fit(samples)
        return {
            "calibrated": len(samples) > 0,
            "rssi_at_1m": rssi_at_1m,
            "path_loss_exponent": path_loss_exponent,
            "in_range_distance_m": entry.get("in_range_distance_m", None) or DEFAULT_IN_RANGE_DISTANCE_M,
            "in_range_rssi": self.in_range_rssi_for(node),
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

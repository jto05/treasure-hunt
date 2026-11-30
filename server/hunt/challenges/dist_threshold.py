import random
import time
import threading

from .base import Challenge
from ..state import GameStore
from ..proximity import describe

class DistThreshold(Challenge):
    """
    Dist Threshold: In this minigame, the team is told to either get
    further from or closer to the node by reaching a random "band"
    within 7 seconds. The thresholds for these bands are in proximity.py

    For the first and third round, the target band is either "cold" or 
    "cool". For the second round, the target band is either "warm",
    "hot", or "at_node".

    When this threshold is reached, the button to progress to the next
    round becomes available. If the team is unable to complete the task,
    they must wait 5 seconds as a penalty before they can try again.
    """

    FAR_BANDS = ["cold", "cool"] # Rounds 1 and 3.
    NEAR_BANDS = ["warm", "hot", "at node"]

    def __init__(self, config: dict, node, store: GameStore, calibration=None):
        self.config = config
        self.node = node
        self.store = store
        # optional per-node CalibrationStore -- same fallback-to-defaults
        # shape describe() already has when no model is given
        self.calibration = calibration

        # Check if received node or team mac addrs and rssi strengths.
        if self.node is None or self.store is None:
            raise ValueError("dist_threshold: needs node and store")

        # Set rounds.
        self.rounds = int(self.config.get("rounds", 3))

        if self.rounds != 3:
            raise ValueError("dist_threshold: rounds must be 3")

        # Set time limit to 7s and penalty to 5s.
        self.time_limit = float(self.config.get("time_limit", 7))
        self.penalty = float(self.config.get("penalty", 5))
        if self.time_limit <= 0:
            raise ValueError("dist_threshold: time_limit must be > 0")
        if self.penalty < 0:
            raise ValueError("dist_threshold: penalty must be >= 0")

        # token = {"state", "started_at", "penalty_until", "latest"}
        # state changes between "running", "reached", "penalty", "done"
        self._teams = {}
        self._lock = threading.Lock()

    # ---- helpers -------------------------------------------------------

    # Check if threshold has been reached.
    def _is_met(self, level, t):
        return level == t["target"]

    # Get node rssi readings to phone.
    def _reading(self, token):
        team = self.store.get_team(token)

        if team is None or not team.get("mac"):
            return None
        
        return self.store.get_readings(self.node).get(team["mac"])

    # Dist Threshold Game
    def _game_loop(self, t, token, now):
        model = self.calibration.view(self.node) if self.calibration else None
        info = describe(self._reading(token), model, now=now)

        fresh = info["status"] == "ok"
        level = info.get("level")
        met = fresh and self._is_met(level, t)

        # Update status.
        t["latest"] = {
            "signal": "ok" if fresh else "no_signal",
            "level": level,
            "met": met,
        }

        # Wait for penalty to end.
        if t["state"] == "penalty":
            if now < t["penalty_until"]:
                return

            # Penalty finished.
            self._start_round(t, now)
            return

        # Do nothing if challenge is not running.
        if t["state"] != "running":
            return

        # Set deadline to be 7s after round start.
        deadline = t["started_at"] + self.time_limit

        # Team reached threshold before time expired.
        if met and now <= deadline:
            t["state"] = "reached"
            return

        # Team missed deadline.
        if now > deadline:
            t["state"] = "penalty"
            t["penalty_until"] = now + self.penalty


    # Team game info.
    def _view(self, t, now):
        state = t["state"]
        signal = t["latest"]

        view = {
            "type": "dist_threshold",
            "round": t["round"],
            "rounds": self.rounds,
            "done": state == "done",
            "state": state,
            "can_press": state == "reached",
            "direction": t["direction"],  # Far or near node.
            "target": t["target"],        # Level name.
            "instruction": ("Time to move!"),
            "signal": signal["signal"],
            "level": signal["level"],
        }

        # Reset times.
        if state != "done":
            remaining = 0.0
            penalty_remaining = 0.0

            # Set threshold time.
            if state == "running":
                deadline = t["started_at"] + self.time_limit
                remaining = max(0.0, deadline - now)

            # Set penalty time.
            if state == "penalty":
                penalty_remaining = max(0.0, t["penalty_until"] - now)

            # Update.
            view.update({
                "met": signal["met"],
                "time_limit": self.time_limit,
                "remaining": round(remaining, 1),
                "penalty_remaining": round(penalty_remaining, 1),
            })

        return view

    def _start_round(self, t, now):
        if t["round"] == 2:
            direction = "near"
            target = random.choice(self.NEAR_BANDS)
        else:
            direction = "far"
            target = random.choice(self.FAR_BANDS)

        t["direction"] = direction
        t["target"] = target
        t["state"] = "running"
        t["started_at"] = now
        t["penalty_until"] = None
        t["latest"] = {
            "signal": "no_signal",
            "level": None,
            "met": False,
        }


    # ---- Challenge interface ------------------------------------------

    # Run the challenge.
    def start(self, token, now=None) -> dict:
        # Set curr time.
        now = time.time() if now is None else now

        # Stop teams from being updated out of order/twice.
        with self._lock:
            t = self._teams.get(token)

            # Give team challenge info.
            if t is None:
                t = {
                    "round": 1,
                    "state": "running",
                    "started_at": now,
                    "penalty_until": None,
                    "target": None,
                    "direction": None,
                    "latest": {
                        "signal": "no_signal", 
                        "level": None,
                        "met": False
                    },
                }
                self._teams[token] = t
                self._start_round(t, now)

            # Run game loop if not done.
            if t["state"] != "done":
                self._game_loop(t, token, now)

            return self._view(t, now)

    # Button press.
    def submit(self, token=None, answer=None, now=None) -> dict:
        # Set time.
        now = time.time() if now is None else now

        # Stop teams from being updated out of order/twice.
        with self._lock:
            t = self._teams.get(token)
            if t is None:
                return {"error": "not_started"}

            # "Correct" means press was successful.
            if t["state"] == "done":
                return {"correct": True, **self._view(t, now)}

            self._game_loop(t, token, now)

            if t["state"] == "penalty":
                return {"error": "locked"}
            
            if t["state"] != "reached":
                return {"error": "not_reached"}

            if t["round"] >= self.rounds:
                t["state"] = "done"

                return {
                    "correct": True,
                    ** self._view(t,now),
                }

            # Next round.
            t["round"] += 1
            self._start_round(t, now)

            return { 
                "correct": True,
                **self._view(t, now),
            }

    # Checks.

    def is_done(self, token):
        with self._lock:
            t = self._teams.get(token)
            return bool(t and t["state"] == "done")
        
    def reset(self, token):
        with self._lock:
            self._teams.pop(token, None)

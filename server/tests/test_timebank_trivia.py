import random

import pytest

from hunt.challenges import CHALLENGES, build
from hunt.challenges.timebank_trivia import TimebankTrivia

QUESTIONS = [
    {"question": "2 + 2?", "choices": ["3", "4", "5"], "answer": "4"},
    {"question": "Capital of France?", "answer": "Paris"},
]
CFG = {"initial_time_s": 10, "bonus_s": 5, "required_correct": 1, "retry_cooldown_s": 10}


def make(cfg=None, seed=1, now=0.0):
    clock = [now]
    game = TimebankTrivia(dict(cfg or CFG), node="A", store=None,
                           rng=random.Random(seed), clock=lambda: clock[0])
    return game, clock


def fail_team(game, clock, token="t1"):
    game.start(token)
    clock[0] += CFG["initial_time_s"] + 0.01  # push past the deadline
    return game.submit(token, None)


# ---- registry / config validation ----------------------------------------

def test_registered_in_challenges():
    assert CHALLENGES["timebank_trivia"] is TimebankTrivia


def test_build_from_config_entry():
    game = build({"type": "timebank_trivia", "questions": QUESTIONS})
    assert isinstance(game, TimebankTrivia)
    assert game.retry_cooldown_s == 10


def test_negative_retry_cooldown_rejected():
    with pytest.raises(ValueError):
        TimebankTrivia({**CFG, "questions": QUESTIONS, "retry_cooldown_s": -1})


# ---- retry cooldown --------------------------------------------------------

def test_timeout_sets_failed_status_and_full_retry_remaining():
    game, clock = make({**CFG, "questions": QUESTIONS})
    result = fail_team(game, clock)

    assert result["status"] == "failed"
    assert result["retry_remaining_s"] == pytest.approx(CFG["retry_cooldown_s"])


def test_start_during_cooldown_stays_failed_and_keeps_counting_down():
    game, clock = make({**CFG, "questions": QUESTIONS})
    fail_team(game, clock)

    clock[0] += 4  # still well inside the 10s cooldown
    result = game.start("t1")

    assert result["status"] == "failed"
    assert result["correct_count"] == 0
    assert result["retry_remaining_s"] == pytest.approx(CFG["retry_cooldown_s"] - 4)


def test_start_after_cooldown_begins_a_fresh_attempt():
    game, clock = make({**CFG, "questions": QUESTIONS})
    fail_team(game, clock)

    clock[0] += CFG["retry_cooldown_s"]  # cooldown just elapsed
    result = game.start("t1")

    assert result["status"] == "active"
    assert result["correct_count"] == 0
    assert "retry_remaining_s" not in result
    assert "question" in result


def test_other_teams_are_unaffected_by_one_teams_cooldown():
    game, clock = make({**CFG, "questions": QUESTIONS})
    fail_team(game, clock, token="t1")

    result = game.start("t2")
    assert result["status"] == "active"
